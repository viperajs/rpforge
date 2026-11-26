"""Abuse guard (2026-11-15): what stands between a request and a model call.

Spec: docs/superpowers/specs/2026-11-15-abuse-guard-design.md. Every
threshold is in abuse_config. Nothing here charges, refunds or moves a credit:
the guard only refuses requests, before the hold.

Every model endpoint gets an `Admission` from main.model_admission:

  1. `check_inputs(endpoint, sizes)` first — a capped input over its cap is a
     413; over STRIKE_OVERSIZE_FACTOR times it, a strike as well.
  2. `admit(endpoint, kind)` right before the hold — the cancel limit and the
     budgets, then concurrency and the 10-minute window (429s); a request the
     window turns away is logged, and every STRIKE_RATE_LIMITED-th one in
     STRIKE_RATE_WINDOW is a strike.
  3. main.model_admission ends the call when the response has ended, or gives
     it back when the route refused with a 4xx after admitting it; a paid
     stream takes the call over (`run_hold`) and ends it with its run.

Suspension is checked earlier, in main.require_verified (active_block).
Admins skip everything but the 413. All state is in the database (models:
ModelCall, AbuseStrike, AccountSuspension, AbuseAlert), so it holds across
restarts. An admission locks the account's row first (_account_lock), so an
account's own limits hold across workers and instances on Postgres too; the
per-network ones are exact within one process only.
"""
from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from math import ceil
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

import abuse_config as cfg
import email_sender
import fix_input
from chat_store import PLAN_GENERATION_TYPE
from admin_metrics import USD_TO_EUR
from model_tiers import usage_cost_usd
from models import AbuseAlert, AbuseStrike, AccountSuspension, AdminAction, Generation, ModelCall, Purchase, User
from security import client_ip, network_key

logger = logging.getLogger("rpforge.abuse")

PLAN_TYPE = PLAN_GENERATION_TYPE  # the free Plan step's generations
# main._CANCELLED_FAILURE's category (main can't be imported here; a test keeps them equal).
CANCELLED = "cancelled"
# A running call says it is alive every HEARTBEAT_SECONDS (`seen_at`), from
# the process that runs it; one not heard from for SILENT_AFTER died with its
# process (a deploy's SIGKILL, an out-of-memory kill) and stops counting as
# running — it had held the account's one paid slot for RUN_TTL.
HEARTBEAT_SECONDS = 60
SILENT_AFTER = timedelta(minutes=5)
# No call counts as running after this however alive it says it is:
# main.RUN_MAX_SECONDS (45 minutes, the longest a run may go) plus a margin.
# tests/test_abuse_guard.py keeps it above main's ceiling.
RUN_TTL = timedelta(minutes=50)

BLOCK_CODES = {"suspended": "account_suspended", "banned_pending_review": "account_under_review",
               "banned": "account_banned"}
STRIKE_OVERSIZED = "oversized_input"
STRIKE_RATE = "rate_limited"


def utcnow() -> datetime:
    return datetime.utcnow()


def _iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() + "Z" if dt else None


def _when(dt: datetime) -> str:
    return f"{dt:%d %b, %H:%M} UTC"


def _wait_text(seconds: float) -> str:
    """'in 12 minutes', 'in about 3 hours'."""
    seconds = max(1, int(ceil(seconds)))
    if seconds < 60:
        return "in a minute"
    minutes = ceil(seconds / 60)
    if minutes < 60:
        return f"in {minutes} minute{'s' if minutes != 1 else ''}"
    hours = round(minutes / 60)
    return f"in about {hours} hour{'s' if hours != 1 else ''}"


# ── Spend (rolling window, from generations.token_usage) ─────────────────────

@dataclass
class Spend:
    """What a user's runs that charged 0 credits cost in the budget window.
    free: every one (plans, failed and cancelled runs, free Design edits);
    plans: the Plan step's alone; refunded: the paid-type ones (failed and
    cancelled); cancels: the paid-type ones a client left before their code
    was written. Each list is [(created_at, amount)], oldest first, for when
    the window frees up."""
    free: list = field(default_factory=list)
    plans: list = field(default_factory=list)
    refunded: list = field(default_factory=list)
    cancels: list = field(default_factory=list)

    @property
    def free_eur(self) -> float:
        return sum(a for _, a in self.free)

    def free_counted(self, paying: bool) -> list:
        """The rows the free budget counts: for an account that never paid,
        everything it got for free; for a paying one only its plans — its
        failed and cancelled runs are refunded paid runs, held to the
        refunded budget instead (one expensive failure, usually ours, had
        paused its Plan step for a day)."""
        return self.plans if paying else self.free

    @property
    def refunded_eur(self) -> float:
        return sum(a for _, a in self.refunded)

    @property
    def cancel_count(self) -> int:
        return len(self.cancels)


def _eur(model: Optional[str], usage_json: Optional[str]) -> float:
    try:
        usage = json.loads(usage_json) if usage_json else None
    except ValueError:
        return 0.0
    return usage_cost_usd(model, usage) * USD_TO_EUR


def window() -> timedelta:
    return timedelta(hours=cfg.BUDGET_WINDOW_HOURS.value)


def spend(db: Session, user_id: int, now: datetime) -> Spend:
    """The user's 0-credit generations in the budget window, priced like
    /admin/costs prices them. Every outcome records its spend (failed, left
    and cancelled runs included), so this needs no tracking of its own."""
    out = Spend()
    rows = (db.query(Generation.created_at, Generation.type, Generation.model, Generation.token_usage,
                     Generation.failure)
            .filter(Generation.user_id == user_id, Generation.created_at >= now - window(),
                    Generation.credits_charged == 0)
            .order_by(Generation.created_at, Generation.id).all())
    for created_at, gen_type, model, usage_json, failure in rows:
        eur = _eur(model, usage_json)
        out.free.append((created_at, eur))
        if gen_type == PLAN_TYPE:
            out.plans.append((created_at, eur))
        else:
            out.refunded.append((created_at, eur))
            if (failure or "").startswith(CANCELLED):
                out.cancels.append((created_at, 1))
    return out


def frees_at(rows: list, limit: float) -> Optional[datetime]:
    """When the rolling window's total drops under `limit` again: the oldest
    rows leave it one by one, each a window after it was written. None when
    it never does (a limit of 0)."""
    total = sum(a for _, a in rows)
    for at, amount in rows:
        total -= amount
        if total < limit:
            return at + window()
    return None


def has_paid(db: Session, user: User) -> bool:
    """An account that paid — a paid pack or plan invoice — or that an admin
    gave credits to or a tester trial. One that never did is held to the free
    budget on paid-type runs too (the owner's rule, 2026-11-15)."""
    if user.trial_granted_at is not None:
        return True
    if db.query(Purchase.id).filter(Purchase.user_id == user.id, Purchase.payment_status == "paid").first():
        return True
    return db.query(AdminAction.id).filter(
        AdminAction.target_user_id == user.id, AdminAction.action == "add_credits",
        AdminAction.amount > 0).first() is not None


def paid_accounts(db: Session, user_ids: list, users: dict) -> set:
    """has_paid for many accounts at once (Admin → Abuse): the ids in
    `users` that paid, had a trial or got credits from an admin."""
    ids = [uid for uid in user_ids if uid in users]
    if not ids:
        return set()
    paid = {uid for uid in ids if users[uid].trial_granted_at is not None}
    paid |= {uid for (uid,) in db.query(Purchase.user_id).filter(Purchase.user_id.in_(ids),
                                                                 Purchase.payment_status == "paid").distinct()}
    paid |= {uid for (uid,) in db.query(AdminAction.target_user_id).filter(
        AdminAction.target_user_id.in_(ids), AdminAction.action == "add_credits", AdminAction.amount > 0).distinct()}
    return paid


# ── Suspensions ──────────────────────────────────────────────────────────────

def active_block(db: Session, user_id: int, now: datetime) -> Optional[AccountSuspension]:
    """The suspension in force: not lifted, and with no end or one ahead."""
    return (db.query(AccountSuspension)
            .filter(AccountSuspension.user_id == user_id, AccountSuspension.lifted_at.is_(None),
                    or_(AccountSuspension.ends_at.is_(None), AccountSuspension.ends_at > now))
            .order_by(AccountSuspension.id.desc()).first())


_WHY = ("because it sent requests the site's own pages never send (input far over the size limit, or many "
        "requests in a row after being asked to wait)")


def block_detail(row: AccountSuspension) -> dict:
    """The 403 a blocked account gets from every model endpoint."""
    contact = cfg.ABUSE_CONTACT_URL.value
    address = cfg.contact_address(contact)
    if row.status == "suspended":
        message = (f"Generating is paused on this account until {_when(row.ends_at)}, {_WHY}. You can still "
                   f"sign in, see your scripts and buy credits, and your credits are kept. If this is a "
                   f"mistake, write to {address}.")
    elif row.status == "banned_pending_review":
        message = (f"Generating is paused on this account until we have reviewed it, {_WHY}. Your credits "
                   f"are kept. Write to {address} and we'll look at it.")
    else:
        message = (f"Generating is turned off on this account. Your credits are kept. Write to {address} "
                   "if you have questions.")
    return {"error": BLOCK_CODES.get(row.status, "account_suspended"), "message": message,
            "until": _iso(row.ends_at), "contact": contact}


def _suspend(db: Session, user: User, strikes: "list[AbuseStrike]", now: datetime) -> AccountSuspension:
    """Strikes enough: 24 hours, or — a second suspension within
    REPEAT_SUSPENSION_DAYS — until an admin decides. The strikes are spent
    on it, so the account starts again from none once it is over."""
    since = now - timedelta(days=cfg.REPEAT_SUSPENSION_DAYS.value)
    before = db.query(AccountSuspension.id).filter(AccountSuspension.user_id == user.id,
                                                   AccountSuspension.created_at >= since).first()
    reasons: dict = {}
    for s in strikes:
        key = f"{s.reason} on {s.endpoint}"
        reasons[key] = reasons.get(key, 0) + 1
    reason = f"{len(strikes)} strikes in {cfg.STRIKE_WINDOW_HOURS.value} h: " + ", ".join(
        f"{k} ×{n}" for k, n in reasons.items())
    if before is not None:
        row = AccountSuspension(user_id=user.id, status="banned_pending_review", created_at=now,
                                reason=reason + "; a second suspension within "
                                f"{cfg.REPEAT_SUSPENSION_DAYS.value} days")
    else:
        row = AccountSuspension(user_id=user.id, status="suspended", created_at=now, reason=reason,
                                ends_at=now + timedelta(hours=cfg.SUSPEND_HOURS.value))
    db.add(row)
    db.flush()
    for s in strikes:
        s.suspension_id = row.id
    logger.warning("abuse.suspended user=%s status=%s until=%s reason=%s", user.id, row.status,
                   _iso(row.ends_at), reason)
    return row


def record_strike(db: Session, user: User, ip: Optional[str], endpoint: str, reason: str,
                  field_name: Optional[str] = None, size: Optional[int] = None, limit: Optional[int] = None,
                  now: Optional[datetime] = None) -> Optional[AccountSuspension]:
    """Log one strike (row + `abuse.strike` line) and suspend the account when
    STRIKES_TO_SUSPEND unspent ones fall in STRIKE_WINDOW_HOURS. Commits.
    Returns the suspension it caused, if any. Admins never get one."""
    if user.is_admin:
        return None
    now = now or utcnow()
    db.add(AbuseStrike(user_id=user.id, ip=ip, endpoint=endpoint, reason=reason, field=field_name,
                       input_size=size, limit_value=limit, created_at=now))
    db.flush()
    logger.warning("abuse.strike user=%s ip=%s endpoint=%s reason=%s field=%s size=%s limit=%s at=%s",
                   user.id, ip, endpoint, reason, field_name, size, limit, _iso(now))
    suspension = None
    if active_block(db, user.id, now) is None:
        open_strikes = (db.query(AbuseStrike)
                        .filter(AbuseStrike.user_id == user.id, AbuseStrike.cleared_at.is_(None),
                                AbuseStrike.suspension_id.is_(None),
                                AbuseStrike.created_at >= now - timedelta(hours=cfg.STRIKE_WINDOW_HOURS.value))
                        .order_by(AbuseStrike.id).all())
        if len(open_strikes) >= cfg.STRIKES_TO_SUSPEND.value:
            suspension = _suspend(db, user, open_strikes, now)
    db.commit()
    if suspension is not None:
        _alert_suspension(db, user, suspension)
    return suspension


# ── Admin emails ─────────────────────────────────────────────────────────────

_SENDING: "set[asyncio.Task]" = set()


def alert_recipients(db: Session) -> "list[str]":
    listed = [e.strip() for e in cfg.ABUSE_ALERT_EMAILS.value.split(",") if e.strip()]
    if listed:
        return listed
    return [email for (email,) in db.query(User.email).filter(User.is_admin.is_(True)).all() if email]


async def _send(recipients: "list[str]", subject: str, text: str) -> None:
    for to in recipients:
        if not await email_sender.send_admin_alert(to, subject, text):
            logger.error("abuse alert not sent to an admin (%s)", subject)


def send_alert(db: Session, kind: str, user: User, subject: str, text: str) -> None:
    """Record the alert and email every recipient, without making the request
    wait for it. Never raises."""
    try:
        recipients = alert_recipients(db)
        db.add(AbuseAlert(user_id=user.id, kind=kind, detail=subject))
        db.commit()
    except Exception:
        logger.exception("abuse alert not recorded")
        db.rollback()
        return
    if not recipients:
        logger.error("abuse alert (%s) has nobody to go to: set ABUSE_ALERT_EMAILS", subject)
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop is None:
        try:
            asyncio.run(_send(recipients, subject, text))
        except Exception:
            logger.exception("abuse alert send failed")
        return
    task = loop.create_task(_send(recipients, subject, text))
    _SENDING.add(task)
    task.add_done_callback(_SENDING.discard)


def _alert_suspension(db: Session, user: User, row: AccountSuspension) -> None:
    what = ("suspended for %s hours" % cfg.SUSPEND_HOURS.value if row.status == "suspended"
            else "paused until you review it")
    subject = f"RPForge: account #{user.id} {what}"
    text = (f"Account #{user.id} ({user.email}) was {what} by the abuse guard at {_when(row.created_at)}.\n\n"
            f"Why: {row.reason}.\n\n"
            "Its credits are untouched; it can still sign in. Review it, unsuspend or ban it in "
            f"Admin → Abuse: {email_sender.admin_link()}\n")
    send_alert(db, row.status, user, subject, text)


def _alert_refunded(db: Session, user: User, sp: Spend, until: Optional[datetime]) -> None:
    """One email a user per budget window."""
    since = utcnow() - window()
    if db.query(AbuseAlert.id).filter(AbuseAlert.user_id == user.id, AbuseAlert.kind == "refunded_budget",
                                      AbuseAlert.created_at >= since).first():
        return
    budget = cfg.REFUNDED_DAILY_BUDGET_EUR.value
    subject = f"RPForge: refunded runs over budget for account #{user.id}"
    text = (f"Account #{user.id} ({user.email}) is a paying account whose failed and cancelled runs cost "
            f"€{sp.refunded_eur:.2f} of API spend in the last {cfg.BUDGET_WINDOW_HOURS.value} hours "
            f"({len(sp.refunded)} runs, {sp.cancel_count} of them cancelled; the budget is €{budget:.2f}).\n\n"
            f"New paid runs on it are paused until {_when(until) if until else 'the window frees up'}. No strike, "
            "credits untouched. Failures are often ours: check Admin → Generations for this account "
            f"(user:{user.id}). {email_sender.admin_link()}\n")
    send_alert(db, "refunded_budget", user, subject, text)


# ── Calls (model_calls) ──────────────────────────────────────────────────────

def _calls(db: Session, user_id: Optional[int], ip: Optional[str]):
    q = db.query(ModelCall)
    if user_id is not None:
        q = q.filter(ModelCall.user_id == user_id)
    if ip is not None:
        q = q.filter(ModelCall.ip == ip)
    return q


def running(db: Session, now: datetime, user_id: Optional[int] = None, ip: Optional[str] = None,
            kind: Optional[str] = None) -> int:
    """The calls running at `now`: admitted, not ended, started within RUN_TTL
    and heard from — or, before their first beat, started — within
    SILENT_AFTER."""
    alive = func.coalesce(ModelCall.seen_at, ModelCall.started_at) > now - SILENT_AFTER
    q = _calls(db, user_id, ip).filter(ModelCall.status == "admitted", ModelCall.ended_at.is_(None),
                                       ModelCall.started_at > now - RUN_TTL, alive)
    if kind is not None:
        q = q.filter(ModelCall.kind == kind)
    return q.count()


def started(db: Session, since: datetime, user_id: Optional[int] = None, ip: Optional[str] = None):
    """The calls admitted since `since`, oldest first (their start times)."""
    return [t for (t,) in _calls(db, user_id, ip).with_entities(ModelCall.started_at)
            .filter(ModelCall.status == "admitted", ModelCall.started_at > since)
            .order_by(ModelCall.started_at).all()]


def _end_call(bind, call_id: int, drop: bool = False) -> None:
    """End (or, for a request refused after admission, delete) one call, in a
    session of its own: the request's may be closed or failed by then."""
    s = Session(bind=bind)
    try:
        q = s.query(ModelCall).filter(ModelCall.id == call_id)
        if drop:
            q.delete(synchronize_session=False)
        else:
            q.filter(ModelCall.ended_at.is_(None)).update({ModelCall.ended_at: utcnow()},
                                                           synchronize_session=False)
        s.commit()
    except Exception:
        logger.exception("model call %s not %s", call_id, "given back" if drop else "ended")
        s.rollback()
    finally:
        s.close()


_BEATS: "set[asyncio.Task]" = set()  # strong references: the loop keeps only weak ones


async def _beat(bind, call_id: int, stopped: list, started: datetime) -> None:
    """Tell the database every HEARTBEAT_SECONDS that the call is alive
    (`seen_at`), until it ends in this process (`stopped`), its row is ended,
    or RUN_TTL has passed since it started — past that it no longer counts
    anyway, and a call whose end never came must not beat for ever. When the
    process dies the beats stop with it."""
    while True:
        await asyncio.sleep(HEARTBEAT_SECONDS)
        if stopped or utcnow() - started >= RUN_TTL:
            return
        s = Session(bind=bind)
        try:
            alive = (s.query(ModelCall).filter(ModelCall.id == call_id, ModelCall.ended_at.is_(None))
                     .update({ModelCall.seen_at: utcnow()}, synchronize_session=False))
            s.commit()
        except Exception:
            logger.exception("model call %s: heartbeat not saved", call_id)
            s.rollback()
            alive = 1  # try again at the next beat
        finally:
            s.close()
        if not alive:
            return


# ── Messages ─────────────────────────────────────────────────────────────────

_kb = fix_input._kb  # rounded up, as every refusal's size is


def too_large_detail(field_name: str, size: int, cap: int) -> dict:
    if field_name == "plan":
        text = (f"This plan is {size:,} characters as edited; an edited plan can be at most {cap:,}. Shorten "
                "it, or cancel the edit to use the plan as it was written.")
    elif field_name == "convert_code":
        text = (f"This code is {size:,} characters — a conversion takes at most {cap:,}. Convert the "
                "resource in smaller parts.")
    elif field_name == "fix_code":
        text = f"The code is {_kb(size)} — a fix takes at most {_kb(cap)} of code."
    elif field_name == "fix_error":
        text = (f"The console error is {size:,} characters — paste at most {cap:,}; the first lines are the "
                "ones that matter.")
    elif field_name == "note":
        text = f"The note is {size:,} characters — keep it under {cap:,}."
    elif field_name == "ui_instruction":
        text = f"An instruction is {size:,} characters — keep each one under {cap:,}."
    elif field_name == "ui_instructions":
        text = f"The instructions are {size:,} characters in all — keep them under {cap:,}."
    elif field_name == "chat_history":
        text = f"The conversation is {size:,} characters — at most {cap:,} can be sent."
    elif field_name == "handling_meta":
        text = (f"This handling.meta is {_kb(size)} — the tuner takes at most {_kb(cap)}. Upload the file of the "
                "one vehicle resource you are tuning.")
    elif field_name == "handling_note":
        text = f"The note is {size:,} characters — keep it under {cap:,}."
    else:
        text = f"Your message is {size:,} characters — the limit is {cap:,}. Shorten it and send it again."
    return {"error": "input_too_large", "field": field_name, "size": size, "limit": cap,
            "message": f"{text} Nothing was charged."}


def _refuse(code: str, message: str, retry_at: Optional[datetime], now: datetime, **extra):
    retry = max(1, int(ceil((retry_at - now).total_seconds()))) if retry_at else None
    detail = {"error": code, "message": f"{message} Nothing was charged.", "retry_after": retry, **extra}
    raise HTTPException(status_code=429, detail=detail,
                        headers={"Retry-After": str(retry)} if retry else None)


def _again(retry_at: Optional[datetime], now: datetime) -> str:
    return f"again {_wait_text((retry_at - now).total_seconds())}" if retry_at else "again later"


# ── Admission ────────────────────────────────────────────────────────────────

def _account_lock(user_id: int):
    """The account's row, locked until the transaction ends (SELECT … FOR
    UPDATE on Postgres). SQLite has no row locks and SQLAlchemy leaves the
    clause out there; it runs in one process, whose event loop already admits
    one call at a time (admit has no await)."""
    return select(User.id).where(User.id == user_id).with_for_update()


class Admission:
    """One request to a model endpoint (main.model_admission builds it)."""

    def __init__(self, db: Session, request, user: User):
        self.db, self.user = db, user
        self.ip = client_ip(request) if request is not None else None
        if self.ip == "unknown":
            self.ip = None
        # What the per-network window and concurrency count by, and what the
        # call's row stores: an IPv4 address, an IPv6 /64 (a home line can
        # send every request from another address of its /64 — by the whole
        # address each had a window of its own, 2026-11-18). A strike is
        # evidence and keeps the address itself.
        self.net = network_key(self.ip)
        self.exempt = bool(user.is_admin)
        self.call_id: Optional[int] = None
        self.held = False
        self._bind = db.get_bind()
        # A call beats only for main.model_admission, which always ends it
        # (finish, or a paid run's end): one made by hand would leave a beat
        # that nothing stops.
        self.beats = False
        self._beat: Optional[asyncio.Task] = None
        self._stopped: list = []  # set once the call has ended here: its beat stops

    # 1 ── input caps
    def check_inputs(self, endpoint: str, sizes: dict, own_413=(), caps: Optional[dict] = None) -> None:
        """`sizes`: {abuse_config.FIELD_CAPS key: size}. Over a cap → 413 (the
        fields in `own_413` get the endpoint's own 413 instead, which says
        more); the input furthest over, beyond STRIKE_OVERSIZE_FACTOR × its
        cap, is a strike. Admins get the 413 without the strike. `caps` holds
        a field to less than its cap on this endpoint (never more): the legacy
        Prompt Builder's idea keeps the 4,000 characters it had."""
        worst = over = None
        for name, size in sizes.items():
            if not size:
                continue
            cap = cfg.FIELD_CAPS[name].value
            if caps and name in caps:
                cap = min(cap, caps[name])
            if size <= cap:
                continue
            ratio = size / cap
            if worst is None or ratio > worst[0]:
                worst = (ratio, name, size, cap)
            if name not in own_413 and over is None:
                over = (name, size, cap)
        if worst is not None and worst[0] > cfg.STRIKE_OVERSIZE_FACTOR.value and not self.exempt:
            record_strike(self.db, self.user, self.ip, endpoint, STRIKE_OVERSIZED,
                          field_name=worst[1], size=worst[2], limit=worst[3])
        if over is not None:
            logger.info("abuse.too_large user=%s endpoint=%s field=%s size=%s limit=%s",
                        self.user.id, endpoint, *over)
            raise HTTPException(status_code=413, detail=too_large_detail(*over))

    # 2 ── budgets, concurrency, window
    def admit(self, endpoint: str, kind: str) -> None:
        """Right before the hold: refuse with a 429, or record the call.
        `kind` "free" (the Plan step, free tools) or "paid" (a run that holds
        credits). Commits. Every 429 says in `scope` which requests it stops
        until its `retry_after`: "free" (plans), "paid" (the runs that hold
        credits) or "all" — so the page keeps open what still works.

        The account's row is locked first (_account_lock), so on Postgres its
        admissions run one at a time across workers and instances: two at the
        same moment can't both see nothing running and both start. The lock
        ends with this call, whatever its outcome."""
        if self.exempt:
            return
        now = utcnow()
        self.db.execute(_account_lock(self.user.id))
        try:
            self._admit(endpoint, kind, now)
        except BaseException:
            # Never keep the account locked past this call: the request's
            # session lives on until its response has been sent, and in this
            # process the event loop — which runs every request's database
            # calls — would wait on that lock.
            try:
                self.db.rollback()
            except Exception:
                logger.exception("abuse admission: rollback failed")
            raise
        if self.beats:
            self._start_beat(now)

    def _admit(self, endpoint: str, kind: str, now: datetime) -> None:
        """admit's checks and the call's row, with the account locked."""
        db, user = self.db, self.user
        sp = spend(db, user.id, now)
        paying = has_paid(db, user)
        free_budget = cfg.FREE_DAILY_BUDGET_EUR.value
        free_rows = sp.free_counted(paying)
        free_eur = sum(a for _, a in free_rows)
        if kind == "paid":
            cancels = cfg.FREE_CANCELS_PER_DAY.value
            if sp.cancel_count >= cancels:
                at = frees_at(sp.cancels, cancels)
                _refuse("cancel_limit",
                        f"{sp.cancel_count} runs were cancelled in the last {cfg.BUDGET_WINDOW_HOURS.value} hours "
                        "before their code was written (closing the tab or losing the connection cancels one). "
                        f"You can start one {_again(at, now)}.", at, now, scope="paid")
            if not paying:
                if free_eur >= free_budget:
                    at = frees_at(free_rows, free_budget)
                    # Its plans are over the same budget: both are paused.
                    _refuse("free_budget",
                            "Today's free allowance for runs that didn't finish and for plans is used up on "
                            f"this account. You can start one {_again(at, now)} — or buy credits to keep "
                            "building now.", at, now, scope="all")
            elif sp.refunded_eur >= cfg.REFUNDED_DAILY_BUDGET_EUR.value:
                at = frees_at(sp.refunded, cfg.REFUNDED_DAILY_BUDGET_EUR.value)
                _alert_refunded(db, user, sp, at)
                _refuse("refunded_budget",
                        "Several of today's runs didn't finish, which usually means a problem on our side. New "
                        f"runs are paused while we look at it — you can start one {_again(at, now)}. Your "
                        "credits are untouched.", at, now, scope="paid")
        elif free_eur >= free_budget:
            at = frees_at(free_rows, free_budget)
            if paying:
                _refuse("free_budget",
                        "Today's free planning allowance is used up. Turn Plan off to generate straight from your "
                        f"description, or plan {_again(at, now)}.", at, now, scope="free")
            # An account that never paid is held to this budget on paid runs
            # too: turning Plan off would not help it.
            _refuse("free_budget",
                    "Today's free allowance for plans and for runs that didn't finish is used up on this "
                    f"account. You can plan or build {_again(at, now)} — or buy credits to keep building now.",
                    at, now, scope="all")

        concurrent = cfg.RL_MODEL_CONCURRENT.value
        if running(db, now, user_id=user.id) >= concurrent:
            _refuse("too_many_running", f"{concurrent} of your generations are still running. Start another "
                    "when one of them finishes.", now + timedelta(seconds=60), now, scope="all")
        if kind == "paid" and running(db, now, user_id=user.id, kind="paid") >= cfg.RL_PAID_CONCURRENT.value:
            _refuse("one_at_a_time", "Another run is still going on your account. Start this one when it "
                    "finishes.", now + timedelta(seconds=60), now, scope="paid")
        if self.net and running(db, now, ip=self.net) >= concurrent:
            _refuse("too_many_running", f"{concurrent} generations are already running from your network. "
                    "Start another when one of them finishes.", now + timedelta(seconds=60), now, scope="all")

        limit, seconds = cfg.RL_MODEL_MAX.value, cfg.RL_MODEL_WINDOW.value
        since = now - timedelta(seconds=seconds)
        for scope, mine in (("you", started(db, since, user_id=user.id)),
                            ("network", started(db, since, ip=self.net) if self.net else [])):
            if len(mine) >= limit:
                self._refused(endpoint, kind, now)
                at = mine[len(mine) - limit] + timedelta(seconds=seconds)
                who = "You've" if scope == "you" else "Your network has"
                _refuse("rate_limited", f"{who} started {limit} generations in the last {seconds // 60} minutes. "
                        f"Try {_again(at, now)}.", at, now, scope="all")

        row = ModelCall(user_id=user.id, ip=self.net, endpoint=endpoint, kind=kind, status="admitted",
                        started_at=now, seen_at=now)
        db.add(row)
        db.commit()
        self.call_id = row.id

    def _refused(self, endpoint: str, kind: str, now: datetime) -> None:
        """Log a request the window turned away; every STRIKE_RATE_LIMITED-th
        one in STRIKE_RATE_WINDOW since the last such strike is a strike."""
        db, user = self.db, self.user
        db.add(ModelCall(user_id=user.id, ip=self.net, endpoint=endpoint, kind=kind, status="refused",
                         started_at=now, ended_at=now))
        db.commit()
        last = (db.query(AbuseStrike.created_at)
                .filter(AbuseStrike.user_id == user.id, AbuseStrike.reason == STRIKE_RATE)
                .order_by(AbuseStrike.created_at.desc()).first())
        since = now - timedelta(seconds=cfg.STRIKE_RATE_WINDOW.value)
        if last is not None and last[0] > since:
            since = last[0]
        refused = (db.query(ModelCall).filter(ModelCall.user_id == user.id, ModelCall.status == "refused",
                                              ModelCall.started_at > since).count())
        if refused >= cfg.STRIKE_RATE_LIMITED.value:
            record_strike(db, user, self.ip, endpoint, STRIKE_RATE, size=refused,
                          limit=cfg.STRIKE_RATE_LIMITED.value, now=now)

    # 3 ── the end of the call
    def _start_beat(self, started: datetime) -> None:
        """The call says it is alive while it runs (`_beat`). Every route that
        admits a call is async, so a loop is running; called without one, the
        call simply never beats."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        task = loop.create_task(_beat(self._bind, self.call_id, self._stopped, started))
        _BEATS.add(task)
        task.add_done_callback(_BEATS.discard)
        self._beat = task

    def _stop_beat(self) -> None:
        self._stopped.append(True)
        task = self._beat
        if task is None or task.done():
            return
        try:
            task.get_loop().call_soon_threadsafe(task.cancel)
        except RuntimeError:  # its loop is closed: the task went with it
            pass

    def run_hold(self):
        """A paid stream takes the call over (main._sse_response): returns the
        function its run calls once, when it ends."""
        self.held = True
        call_id, bind, done = self.call_id, self._bind, []

        def end() -> None:
            if call_id is None or done:
                return
            done.append(True)
            self._stop_beat()
            _end_call(bind, call_id)
        return end

    def finish(self, outcome: str) -> None:
        """The response has ended (main.model_admission). `outcome`:
        "refused" — the endpoint refused the request after admitting it (a
        4xx), so it never ran and its call is given back; "failed" — the
        route raised, so no response (and no run) exists to end the call;
        "ok" — ended here, unless a paid run took it over (run_hold)."""
        if self.call_id is None:
            return
        if outcome == "refused":
            self._stop_beat()
            _end_call(self._bind, self.call_id, drop=True)
        elif outcome == "failed" or not self.held:
            self._stop_beat()
            _end_call(self._bind, self.call_id)


# ── Multi-account ────────────────────────────────────────────────────────────

def flag_signup(db: Session, user: User, now: Optional[datetime] = None) -> bool:
    """Flag a new account that is at least the SIGNUP_IP_FLAG_ACCOUNTS-th
    created from its signup IP in SIGNUP_IP_FLAG_HOURS, itself counted: no
    signup credit (main._grant_signup_bonus) and a row in Admin → Abuse.
    Never blocks the signup. 'unknown' and missing IPs never match. Call it
    once the new row is flushed (it counts itself); the caller commits."""
    ip = user.signup_ip
    if not ip or ip == "unknown":
        return False
    now = now or utcnow()
    hours = cfg.SIGNUP_IP_FLAG_HOURS.value
    # By network (users.signup_net: an IPv4 address, an IPv6 /64), as every
    # other per-IP count is since 2026-11-18.
    net = user.signup_net or network_key(ip)
    same = User.signup_net == net if net else User.signup_ip == ip
    count = db.query(User.id).filter(same, User.created_at >= now - timedelta(hours=hours)).count()
    if count < cfg.SIGNUP_IP_FLAG_ACCOUNTS.value:
        return False
    user.signup_flagged_at = now
    user.signup_flag_reason = f"{count} accounts created from its signup IP within {hours} hours"
    # Flushed at once: the app's sessions don't autoflush, and the Google
    # signup grants the signup credit in this same transaction — its check
    # (main._grant_signup_bonus) reads the flag from the database.
    db.flush()
    logger.warning("abuse.signup_flagged user=%s accounts_from_ip=%s", user.id, count)
    return True


# ── Admin ────────────────────────────────────────────────────────────────────

REVIEW_DAYS = 30  # how far back Admin → Abuse lists strikes, blocks, flags and alerts


def lift_blocks(db: Session, user_id: int, admin_id: int, now: datetime) -> int:
    """Lift every suspension or ban in force on the account. The caller commits."""
    return (db.query(AccountSuspension)
            .filter(AccountSuspension.user_id == user_id, AccountSuspension.lifted_at.is_(None),
                    or_(AccountSuspension.ends_at.is_(None), AccountSuspension.ends_at > now))
            .update({AccountSuspension.lifted_at: now, AccountSuspension.lifted_by: admin_id},
                    synchronize_session=False))


def ban(db: Session, user_id: int, admin_id: int, reason: str, now: datetime) -> AccountSuspension:
    """An admin's ban, replacing whatever was in force. The caller commits."""
    lift_blocks(db, user_id, admin_id, now)
    row = AccountSuspension(user_id=user_id, status="banned", reason=(reason or "").strip() or "banned by an admin",
                            created_at=now, created_by=admin_id)
    db.add(row)
    logger.warning("abuse.banned user=%s by=%s", user_id, admin_id)
    return row


def clear_strikes(db: Session, user_id: int, admin_id: int, now: datetime) -> int:
    """Clear every strike of the account. The caller commits."""
    return (db.query(AbuseStrike).filter(AbuseStrike.user_id == user_id, AbuseStrike.cleared_at.is_(None))
            .update({AbuseStrike.cleared_at: now, AbuseStrike.cleared_by: admin_id}, synchronize_session=False))


def _row_time(dt: Optional[datetime]) -> Optional[str]:
    return _iso(dt)


def admin_view(db: Session, now: datetime) -> dict:
    """Everything Admin → Abuse shows (main.admin_abuse)."""
    since = now - timedelta(days=REVIEW_DAYS)
    strikes = (db.query(AbuseStrike).filter(AbuseStrike.created_at >= since)
               .order_by(AbuseStrike.id.desc()).limit(200).all())
    in_force = AccountSuspension.lifted_at.is_(None) & or_(AccountSuspension.ends_at.is_(None),
                                                           AccountSuspension.ends_at > now)
    blocks = (db.query(AccountSuspension).filter(or_(AccountSuspension.created_at >= since, in_force))
              .order_by(AccountSuspension.id.desc()).limit(100).all())
    flagged = (db.query(User).filter(User.signup_flagged_at.isnot(None), User.signup_flagged_at >= since)
               .order_by(User.signup_flagged_at.desc()).limit(100).all())
    alerts = (db.query(AbuseAlert).filter(AbuseAlert.created_at >= since)
              .order_by(AbuseAlert.id.desc()).limit(100).all())

    per_user: dict = {}
    rows = (db.query(Generation.user_id, Generation.type, Generation.model, Generation.token_usage,
                     Generation.failure)
            .filter(Generation.created_at >= now - window(), Generation.credits_charged == 0).all())
    for user_id, gen_type, model, usage_json, failure in rows:
        u = per_user.setdefault(user_id, {"free_eur": 0.0, "plans_eur": 0.0, "refunded_eur": 0.0, "plans": 0,
                                          "failed": 0, "cancels": 0})
        eur = _eur(model, usage_json)
        u["free_eur"] += eur
        if gen_type == PLAN_TYPE:
            u["plans"] += 1
            u["plans_eur"] += eur
        else:
            u["refunded_eur"] += eur
            if (failure or "").startswith(CANCELLED):
                u["cancels"] += 1
            else:
                u["failed"] += 1
    top = sorted(per_user.items(), key=lambda kv: kv[1]["free_eur"], reverse=True)[:50]

    ids = ({s.user_id for s in strikes} | {b.user_id for b in blocks} | {u.id for u in flagged}
           | {a.user_id for a in alerts} | {uid for uid, _ in top})
    users = {u.id: u for u in db.query(User).filter(User.id.in_(ids)).all()} if ids else {}
    email = lambda uid: users[uid].email if uid in users else None  # noqa: E731
    # One query each for every account on the page (they had been a few per row).
    block_of: dict = {}
    if ids:
        for uid, status in (db.query(AccountSuspension.user_id, AccountSuspension.status)
                            .filter(AccountSuspension.user_id.in_(ids), in_force)
                            .order_by(AccountSuspension.id.desc()).all()):
            block_of.setdefault(uid, status)  # the newest in force, as active_block reads it
    blocked = block_of.get
    paid_ids = paid_accounts(db, [uid for uid, _ in top], users)
    flagged_ips = {u.signup_ip for u in flagged if u.signup_ip}
    accounts_from_ip = dict(db.query(User.signup_ip, func.count(User.id)).filter(User.signup_ip.in_(flagged_ips))
                            .group_by(User.signup_ip).all()) if flagged_ips else {}

    free_budget, refunded_budget = cfg.FREE_DAILY_BUDGET_EUR.value, cfg.REFUNDED_DAILY_BUDGET_EUR.value
    spend_rows = []
    for uid, u in top:
        paid = uid in paid_ids
        # What the free budget counts, as admit counts it (Spend.free_counted).
        free_eur = u["plans_eur"] if paid else u["free_eur"]
        spend_rows.append({
            "user_id": uid, "email": email(uid), "has_paid": paid,
            "free_eur": round(free_eur, 4), "refunded_eur": round(u["refunded_eur"], 4),
            "plans": u["plans"], "failed": u["failed"], "cancels": u["cancels"],
            "free_over": free_eur >= free_budget,
            "refunded_over": paid and u["refunded_eur"] >= refunded_budget,
            "cancels_over": u["cancels"] >= cfg.FREE_CANCELS_PER_DAY.value,
            "blocked": blocked(uid),
        })
    open_since = now - timedelta(hours=cfg.STRIKE_WINDOW_HOURS.value)
    return {
        "now": _iso(now),
        "settings": cfg.settings(),
        "summary": {
            "open_strikes": sum(1 for s in strikes if s.created_at >= open_since and s.cleared_at is None
                                and s.suspension_id is None),
            "blocked": len({b.user_id for b in blocks if b.lifted_at is None
                            and (b.ends_at is None or b.ends_at > now)}),
            "flagged": len(flagged),
            "over_budget": sum(1 for r in spend_rows if r["free_over"] or r["refunded_over"] or r["cancels_over"]),
        },
        "strikes": [{"id": s.id, "user_id": s.user_id, "email": email(s.user_id), "ip": s.ip,
                     "endpoint": s.endpoint, "reason": s.reason, "field": s.field, "size": s.input_size,
                     "limit": s.limit_value, "created_at": _row_time(s.created_at),
                     "suspension_id": s.suspension_id, "cleared_at": _row_time(s.cleared_at)} for s in strikes],
        "blocks": [{"id": b.id, "user_id": b.user_id, "email": email(b.user_id), "status": b.status,
                    "reason": b.reason, "created_at": _row_time(b.created_at), "ends_at": _row_time(b.ends_at),
                    "automatic": b.created_by is None, "lifted_at": _row_time(b.lifted_at),
                    "active": b.lifted_at is None and (b.ends_at is None or b.ends_at > now)} for b in blocks],
        "flagged": [{"user_id": u.id, "email": u.email, "signup_ip": u.signup_ip,
                     "created_at": _row_time(u.created_at), "flagged_at": _row_time(u.signup_flagged_at),
                     "reason": u.signup_flag_reason, "email_verified": bool(u.email_verified),
                     "credits": u.credits or 0,
                     "accounts_from_ip": accounts_from_ip.get(u.signup_ip, 0),
                     "blocked": blocked(u.id)} for u in flagged],
        "spend": spend_rows,
        "alerts": [{"id": a.id, "user_id": a.user_id, "email": email(a.user_id), "kind": a.kind,
                    "detail": a.detail, "created_at": _row_time(a.created_at)} for a in alerts],
    }
