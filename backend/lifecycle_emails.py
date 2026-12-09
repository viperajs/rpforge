"""Automatic emails to registered users (2026-10-25; spec
docs/superpowers/specs/2026-10-25-lifecycle-emails-design.md).

Four kinds, each due from what the database says, each sent once per key:
  plan_expiring  3 days (down to 12 h) before the monthly plan's credits expire,
                 while some are left; says what the renewal carries over
  credits_out    a paying customer whose balance reached 0 on a charge 1-14 days
                 ago, with no plan that renews: the current prices
  first_script   2-14 days after the first usable generation (a script, a
                 conversion or a fix, so the copy never says which): the
                 one-time survey (a product_surveys row, so the admin's manual
                 send never repeats it) and what to try next
  inactive       21 days without a script, a signed-in visit or signup, while
                 credits are left; 60 days apart, once per stretch
Only to verified, non-admin users who haven't opted out, and only with
LIFECYCLE_EMAILS_ENABLED=1. At most one per user every GAP (72 h), lead emails
to the same address included (and the lead job waits as long after one of
these, leads.ACCOUNT_EMAIL_GAP). A send is claimed by INSERTing its user_emails
row (unique user, kind, key) and committing BEFORE the email goes out; a failed
send deletes it again (`claim` / `release`), so a later pass can try again.
MAX_FAILURES_IN_A_ROW failed sends end the pass.

One more kind is not the job's: `crypto_approved` (send_crypto_approved,
2026-12-09) goes out when an admin approves a payment made in USDC, once per
order, through the same claim, footer and sender. It answers the user's own
payment, so it waits neither for LIFECYCLE_EMAILS_ENABLED nor for GAP; it goes
only to a verified address whose owner has not turned these emails off.

The unsubscribe link is an HMAC (leads.sign), never stored and never expiring.
Opting out also unsubscribes the address's lead (and main marks the Resend
contact unsubscribed); a lead's unsubscribe, earlier or later, opts the account
out (leads.unsubscribe, leads.link_signup, models._migrate_lifecycle_emails).
"""
from __future__ import annotations

import asyncio
import hmac
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Optional

from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import feedback_store
import leads
from models import Generation, Lead, ProductSurvey, Purchase, SiteSession, Subscription, User, UserEmail
from subscriptions import LIVE_STATUSES, bucket_live, carry_over, rollover_pct

logger = logging.getLogger("rpforge")

KINDS = ("plan_expiring", "credits_out", "first_script", "inactive")   # the time-bound ones first

GAP = timedelta(hours=72)
PLAN_WARN_BEFORE = timedelta(days=3)
PLAN_WARN_UNTIL = timedelta(hours=12)
CREDITS_OUT_AFTER = timedelta(days=1)
FIRST_SCRIPT_AFTER = timedelta(days=2)
# credits_out and first_script look back this far, so turning the job on doesn't
# mail people about a purchase or a script from weeks ago.
RECENT_WINDOW = timedelta(days=14)
INACTIVE_AFTER = timedelta(days=21)
INACTIVE_REPEAT = timedelta(days=60)
BATCH_LIMIT = 50
# Resend's 10 requests/s is per team and shared with the verification emails.
SEND_SPACING_SECONDS = 0.5
# This many failed sends in a row end the pass (an outage or a hit rate limit);
# one bad address resets nothing but its own claim.
MAX_FAILURES_IN_A_ROW = 3
JOB_INTERVAL_SECONDS = 600

TOKEN_PURPOSE = "account-emails-off"


def enabled() -> bool:
    """The job sends nothing unless the owner turns it on (LIFECYCLE_EMAILS_ENABLED=1)."""
    return (os.getenv("LIFECYCLE_EMAILS_ENABLED") or "").strip().lower() in ("1", "true", "yes")


# ─── Unsubscribing ───────────────────────────────────────────────────────────

def make_token(user: User) -> str:
    return f"{user.id}.{leads.sign(TOKEN_PURPOSE, user.id, user.email)}"


def user_for_token(db: Session, token: str) -> Optional[User]:
    """The user an unsubscribe token was made for, or None for a forged or mangled one."""
    parts = leads.token_parts(token)
    if parts is None:
        return None
    user_id, mac = parts
    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not hmac.compare_digest(mac, leads.sign(TOKEN_PURPOSE, user.id, user.email)):
        return None
    return user


def opt_out(db: Session, user_id: int, now: datetime) -> Optional[str]:
    """Stop the account emails, and the lead emails to the same address. The
    first date stays. Returns the address (for the Resend contact), or None
    when there is no such user."""
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        return None
    db.query(User).filter(User.id == user_id, User.email_opt_out_at.is_(None)).update(
        {User.email_opt_out_at: now}, synchronize_session=False)
    leads.unsubscribe_address(db, user.email, now)
    db.commit()
    return user.email


def opt_in(db: Session, user_id: int) -> None:
    """The Account switch turned back on. Never resubscribes a lead or the Resend
    contact: an unsubscribe made there stays the user's to undo."""
    db.query(User).filter(User.id == user_id).update({User.email_opt_out_at: None}, synchronize_session=False)
    db.commit()


# ─── Who is due what ─────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Due:
    user_id: int
    kind: str
    key: str


def _stamp(dt: Optional[datetime]) -> str:
    return dt.replace(microsecond=0).isoformat() if dt else ""


def _eligible() -> list:
    # A NULL is_admin is not an admin (as in feedback_store). A banned account
    # (main.admin_ban_user) can't sign in, so nothing here is for it.
    return [User.email_verified.is_(True), User.is_admin.isnot(True), User.email_opt_out_at.is_(None),
            User.banned_at.is_(None)]


def _balance(now: datetime):
    """What the navbar shows: pack credits + live plan credits + a live trial."""
    return (User.credits
            + case((User.sub_expires_at > now, User.sub_credits + User.sub_carry_credits), else_=0)
            + case((User.trial_expires_at > now, User.trial_credits), else_=0))


def _sent_since(kind: str, since):
    return exists().where(and_(UserEmail.user_id == User.id, UserEmail.kind == kind, UserEmail.sent_at > since))


def _plan_expiring(db: Session, now: datetime):
    q = (db.query(User.id, User.sub_expires_at)
         .filter(*_eligible(),
                 User.sub_expires_at > now + PLAN_WARN_UNTIL,
                 User.sub_expires_at <= now + PLAN_WARN_BEFORE,
                 User.sub_credits + User.sub_carry_credits > 0,
                 # A failed payment: the Account page already shows its link.
                 ~exists().where(and_(Subscription.user_id == User.id,
                                      Subscription.status.in_(("past_due", "unpaid")))),
                 ~_sent_since("plan_expiring", now - PLAN_WARN_BEFORE)))
    return q, lambda row: _stamp(row[1])


def _credits_out(db: Session, now: datetime):
    bought = (db.query(Purchase.user_id.label("user_id"),
                       func.max(func.coalesce(Purchase.purchased_at, Purchase.created_at)).label("at"))
              .filter(Purchase.payment_status == "paid").group_by(Purchase.user_id).subquery())
    spent = (db.query(Generation.user_id.label("user_id"), func.max(Generation.created_at).label("at"))
             .filter(Generation.credits_charged > 0).group_by(Generation.user_id).subquery())
    # A plan that renews brings credits by itself.
    renewing = exists().where(and_(Subscription.user_id == User.id,
                                   Subscription.status.in_(tuple(LIVE_STATUSES)),
                                   Subscription.cancel_at_period_end.is_(False)))
    q = (db.query(User.id, bought.c.at)
         .join(bought, bought.c.user_id == User.id)
         .join(spent, spent.c.user_id == User.id)
         .filter(*_eligible(), _balance(now) <= 0, ~renewing,
                 spent.c.at > bought.c.at,
                 spent.c.at <= now - CREDITS_OUT_AFTER,
                 spent.c.at > now - RECENT_WINDOW,
                 ~_sent_since("credits_out", bought.c.at)))
    return q, lambda row: _stamp(row[1])


def _first_script(db: Session, now: datetime):
    # The survey's own rule for a script the user received (no failed builds, no free plans).
    first = (feedback_store._usable(db.query(Generation.user_id.label("user_id"),
                                             func.min(Generation.created_at).label("at")))
             .group_by(Generation.user_id).subquery())
    q = (db.query(User.id)
         .join(first, first.c.user_id == User.id)
         .filter(*_eligible(),
                 first.c.at <= now - FIRST_SCRIPT_AFTER,
                 first.c.at > now - RECENT_WINDOW,
                 User.id.notin_(select(ProductSurvey.user_id))))
    return q, lambda row: "once"


def _inactive(db: Session, now: datetime):
    cutoff = now - INACTIVE_AFTER
    made = (db.query(Generation.user_id.label("user_id"), func.max(Generation.created_at).label("at"))
            .group_by(Generation.user_id).subquery())
    seen = (db.query(SiteSession.user_id.label("user_id"), func.max(SiteSession.last_seen_at).label("at"))
            .filter(SiteSession.user_id.isnot(None)).group_by(SiteSession.user_id).subquery())
    mailed = (db.query(UserEmail.user_id.label("user_id"), func.max(UserEmail.sent_at).label("at"))
              .filter(UserEmail.kind == "inactive").group_by(UserEmail.user_id).subquery())
    q = (db.query(User.id, User.created_at, made.c.at, seen.c.at)
         .outerjoin(made, made.c.user_id == User.id)
         .outerjoin(seen, seen.c.user_id == User.id)
         .outerjoin(mailed, mailed.c.user_id == User.id)
         .filter(*_eligible(), _balance(now) > 0,
                 # The newest of signup, a generation and a visit is at least INACTIVE_AFTER ago.
                 or_(User.created_at.is_(None), User.created_at <= cutoff),
                 or_(made.c.at.is_(None), made.c.at <= cutoff),
                 or_(seen.c.at.is_(None), seen.c.at <= cutoff),
                 # Never one before, or the last one INACTIVE_REPEAT ago with activity since.
                 or_(mailed.c.at.is_(None),
                     and_(mailed.c.at <= now - INACTIVE_REPEAT,
                          or_(User.created_at > mailed.c.at, made.c.at > mailed.c.at,
                              seen.c.at > mailed.c.at)))))
    return q, lambda row: _stamp(max((t for t in row[1:] if t is not None), default=None))


_QUERIES = {"plan_expiring": _plan_expiring, "credits_out": _credits_out,
            "first_script": _first_script, "inactive": _inactive}


def _candidates(db: Session, kind: str, now: datetime, *, user_id: Optional[int] = None,
                exclude=(), limit: Optional[int] = None) -> "list[Due]":
    q, key = _QUERIES[kind](db, now)
    if user_id is not None:
        q = q.filter(User.id == user_id)
    if exclude:
        q = q.filter(User.id.notin_(list(exclude)))
    q = q.order_by(User.id)
    if limit is not None:
        q = q.limit(limit)
    return [Due(row[0], kind, key(row)) for row in q.all()]


def _recently_emailed(db: Session, now: datetime, user_id: Optional[int] = None) -> "set[int]":
    """Users who got one of these, or a lead email to their address, in the last GAP."""
    since = now - GAP
    ours = db.query(UserEmail.user_id).filter(UserEmail.sent_at > since)
    lead = db.query(User.id).join(Lead, Lead.email == User.email).filter(Lead.last_email_at > since)
    if user_id is not None:
        ours = ours.filter(UserEmail.user_id == user_id)
        lead = lead.filter(User.id == user_id)
    return {u for (u,) in ours.distinct()} | {u for (u,) in lead.distinct()}


def due(db: Session, now: datetime, limit: int = BATCH_LIMIT) -> "list[Due]":
    """The emails that may go out now: one per user, the time-bound kinds first,
    nobody emailed in the last GAP, at most `limit`. Reads only."""
    taken = _recently_emailed(db, now)
    out: "list[Due]" = []
    for kind in KINDS:
        if len(out) >= limit:
            break
        for d in _candidates(db, kind, now, exclude=taken, limit=limit - len(out)):
            taken.add(d.user_id)
            out.append(d)
    return out


# ─── What an email may say ───────────────────────────────────────────────────

def day(dt: datetime) -> str:
    return f"{dt.day} {dt:%B} {dt.year}"


def _n(count: int, noun: str = "credit") -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _verb(count: int, singular: str, plural: str) -> str:
    return singular if count == 1 else plural


@dataclass
class Account:
    """A user's credits as they stand when the email is written."""
    pack: int
    sub_fresh: int                       # this period's plan credits, while live
    sub_carry: int                       # carried from last period, while live
    sub_plan: Optional[int]              # the plan size that granted sub_fresh
    sub_expires_at: Optional[datetime]
    trial: int
    trial_expires_at: Optional[datetime]
    renews: bool                         # a plan that is active and not cancelling
    carry_pct: int = 50                  # the next renewal's carry-over rule (a Black Friday plan's 100% while its perk lasts)

    @property
    def balance(self) -> int:
        return self.pack + self.sub_fresh + self.sub_carry + self.trial


def account(db: Session, user: User, now: datetime) -> Account:
    sub_live = bucket_live(user.sub_expires_at, now)
    trial_live = bucket_live(user.trial_expires_at, now)
    plan = db.query(Subscription.id, Subscription.full_rollover_months_left, Subscription.plan_key).filter(
        Subscription.user_id == user.id, Subscription.status.in_(("active", "trialing")),
        Subscription.cancel_at_period_end.is_(False)).first()
    renews = plan is not None
    if plan is not None and plan.plan_key:      # a credits v2 plan: one month's amount rolls over, once
        from pricing import CREDITS_V2_ROLLOVER_PCT
        return Account(pack=user.credits or 0,
                       sub_fresh=(user.sub_credits or 0) if sub_live else 0,
                       sub_carry=(user.sub_carry_credits or 0) if sub_live else 0,
                       sub_plan=user.sub_plan_credits,
                       sub_expires_at=user.sub_expires_at if sub_live else None,
                       trial=(user.trial_credits or 0) if trial_live else 0,
                       trial_expires_at=user.trial_expires_at if trial_live else None,
                       renews=True, carry_pct=CREDITS_V2_ROLLOVER_PCT)
    return Account(pack=user.credits or 0,
                   sub_fresh=(user.sub_credits or 0) if sub_live else 0,
                   sub_carry=(user.sub_carry_credits or 0) if sub_live else 0,
                   sub_plan=user.sub_plan_credits,
                   sub_expires_at=user.sub_expires_at if sub_live else None,
                   trial=(user.trial_credits or 0) if trial_live else 0,
                   trial_expires_at=user.trial_expires_at if trial_live else None,
                   renews=renews,
                   carry_pct=rollover_pct(plan.full_rollover_months_left if plan else 0, cancelled=not renews))


def links_for(user: User, frontend: str, backend: str) -> dict:
    token = make_token(user)
    return {"unsubscribe": f"{frontend}/email-updates?stop={token}",
            "one_click": f"{backend}/emails/unsubscribe/one-click?t={token}"}


def _footer(f: leads.Facts, unsubscribe_url: str) -> str:
    who = f"\n{f.operator}" if f.operator else ""
    return ("\n\n--\nYou're getting this because you have an RPForge account. "
            "You can also turn these emails off in your account.\n"
            f"Unsubscribe: {unsubscribe_url}\nRPForge · {f.site}{who}\n")


def _plan_text(a: Account, when: str) -> str:
    left = a.sub_fresh + a.sub_carry
    if not a.renews:
        return (f"Your RPForge monthly plan ends on {when}, and your {_n(left, 'unused plan credit')} "
                f"{_verb(left, 'expires', 'expire')} then. Pack credits never expire.")
    text = (f"You have {_n(left, 'unused credit')} from your RPForge monthly plan. "
            f"Your plan renews on {when}.\n\n")
    # What the renewal will carry over, by the renewal's own rule.
    carry = carry_over(a.sub_fresh, a.sub_plan, a.sub_expires_at, a.sub_expires_at, a.carry_pct)
    them = _verb(left, "it", "them")
    if carry and carry == left:
        return text + (f"If you don't use {them} by then, "
                       f"{_verb(left, 'it carries', f'all {left} carry')} over into the next month.")
    if carry:
        # Credits v2 plans (and a Black Friday plan while its perk lasts) carry
        # every credit of this month, up to one month's amount; what was
        # carried in already cannot carry again.
        cap = (f"at most half of your {a.sub_plan}-credit plan" if a.carry_pct < 100
               else "credits carry over once, up to one month's amount")
        return text + (f"If you don't use them by then, {carry} {_verb(carry, 'carries', 'carry')} over into the next month "
                       f"({cap}) and {left - carry} "
                       f"{_verb(left - carry, 'expires', 'expire')}.")
    if a.sub_fresh > 0:
        return text + f"{_verb(left, 'It expires', 'They expire')} then."
    return text + (f"{_verb(left, 'It was', 'They were')} carried over from last month and "
                   f"{_verb(left, 'expires', 'expire')} then.")


def compose(kind: str, f: leads.Facts, a: Account, links: dict) -> "tuple[str, str]":
    """(subject, plain-text body). Calm, short, nothing the server can't check."""
    footer = _footer(f, links["unsubscribe"])
    if kind == "plan_expiring":
        when = day(a.sub_expires_at)
        left = a.sub_fresh + a.sub_carry
        body = (f"Hi,\n\n{_plan_text(a, when)}\n\n"
                f"{_verb(left, 'Use it', 'Use them')} in ScriptForge: {f.site}/scriptforge\n"
                f"Your plan: {f.site}/dashboard#subscription" + footer)
        return f"Your monthly credits expire on {when}", body
    if kind == "credits_out":
        packs = ", ".join(f"{c} credits for {p}" for c, p in f.packs)
        until = f" until {f.promo_last_day}" if f.promo_last_day else ""
        body = (
            "Hi,\n\nYou've used all your RPForge credits.\n\n"
            f"- Credit packs: {packs}{until}. Pack credits never expire.\n"
            f"- Monthly plan: from {f.monthly_min_credits} credits for {f.monthly_from} a month. "
            f"{f.rollover} Cancel any time in your account.\n"
            f"- A script costs {_n(f.standard_credits)} on Standard, {f.advanced_credits} on {f.advanced_label} "
            f"and {f.pro_credits} on {f.pro_label}. Planning a script is free and failed builds are not charged.\n\n"
            f"Buy credits: {f.site}/pricing" + footer)
        return "You've used all your RPForge credits", body
    if kind == "first_script":
        # The first usable generation may be a conversion or a fix, so nothing here says "script".
        body = (
            "Hi,\n\nYou first used RPForge a few days ago. How did it go? "
            "Two quick questions, about a minute:\n\n"
            f"{links['survey']}\n\n"
            "We ask this only once.\n\n"
            "If a script shows an error on your server, Fix my script reads the resource and the console error "
            "and returns the files with its changes; a fix that can't be delivered costs nothing: "
            f"{f.site}/scriptforge?mode=fix\n"
            f"To move a resource between ESX, QBCore and Qbox: {f.site}/scriptforge?mode=convert" + footer)
        return "How is RPForge working for you?", body
    if kind == "inactive":
        parts = [f"You still have {_n(a.balance)} in your RPForge account."]
        plan = a.sub_fresh + a.sub_carry
        if plan:
            if a.renews:
                parts.append(f"{_n(plan)} {_verb(plan, 'is', 'are')} from your monthly plan, "
                             f"which renews on {day(a.sub_expires_at)}.")
            else:
                parts.append(f"{_n(plan)} {_verb(plan, 'is', 'are')} from your monthly plan and "
                             f"{_verb(plan, 'expires', 'expire')} on {day(a.sub_expires_at)}.")
        if a.trial:
            parts.append(f"{_n(a.trial, 'trial credit')} for the Standard model "
                         f"{_verb(a.trial, 'expires', 'expire')} on {day(a.trial_expires_at)}.")
        if a.pack:
            # users.credits holds the signup credit too, not only bought packs: never "pack credits".
            if plan or a.trial:
                parts.append(f"The other {_n(a.pack)} {_verb(a.pack, 'never expires', 'never expire')}.")
            else:
                parts.append(_verb(a.pack, "It never expires.", "They never expire."))
        # Most recipients hold only the signup credit: what one credit buys is in the prices.
        body = (
            "Hi,\n\n" + " ".join(parts) + "\n\n"
            f"{_verb(a.balance, 'With it', 'With them')} you can describe a FiveM resource in ScriptForge "
            f"and get its files ({_n(f.standard_credits)} on Standard), fix a script that shows an error "
            "on your server, or convert a script between ESX, QBCore and Qbox "
            # The least a conversion costs: a large one is priced by its size (size_quote.py).
            + (f.convert_text or f"(from {_n(f.standard_credits)} for a single file on Standard, "
                                 f"from {f.advanced_credits} for a whole resource). ")
            + "Planning a script is free.\n\n"
            f"ScriptForge: {f.site}/scriptforge" + footer)
        return f"You still have {a.balance} RPForge {_verb(a.balance, 'credit', 'credits')}", body
    raise ValueError(kind)


# ─── Claiming and sending ────────────────────────────────────────────────────

@dataclass
class Claim:
    row_id: int
    survey_id: Optional[int] = None
    survey_token: Optional[str] = None


def claim(db: Session, d: Due, now: datetime) -> Optional[Claim]:
    """Take the right to send `d` now: still due with the same key, nobody
    emailed in the last GAP, and its row (with first_script's survey row)
    committed before the send. None when not; when two passes race, the unique
    index lets one through."""
    if d not in _candidates(db, d.kind, now, user_id=d.user_id) or _recently_emailed(db, now, d.user_id):
        return None
    row = UserEmail(user_id=d.user_id, kind=d.kind, key=d.key, sent_at=now)
    db.add(row)
    survey, token = None, None
    if d.kind == "first_script":
        token, token_hash = feedback_store.new_survey_token()
        survey = ProductSurvey(user_id=d.user_id, token_hash=token_hash, sent_by=None, sent_at=now)
        db.add(survey)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return None
    return Claim(row.id, survey.id if survey is not None else None, token)


def release(db: Session, c: Claim) -> None:
    """The send failed: delete the claim (and its survey) so a later pass tries again."""
    db.query(UserEmail).filter(UserEmail.id == c.row_id).delete(synchronize_session=False)
    if c.survey_id is not None:
        db.query(ProductSurvey).filter(ProductSurvey.id == c.survey_id).delete(synchronize_session=False)
    db.commit()


# send(to, subject, text, unsubscribe_url, one_click_url) -> delivered?
Sender = Callable[[str, str, str, str, str], Awaitable[bool]]


async def send_one(db: Session, d: Due, now: datetime, facts: leads.Facts, frontend: str, backend: str,
                   send: Sender) -> Optional[bool]:
    """Claim, compose, send; release the claim if the send fails. True when
    sent, False when the send failed, None when it was no longer due."""
    c = claim(db, d, now)
    if c is None:
        return None
    try:
        user = db.query(User).filter(User.id == d.user_id).one()
        links = links_for(user, frontend, backend)
        if c.survey_token:
            # Same link as email_sender.survey_link: the token in the query string, never the path.
            links["survey"] = f"{frontend}/feedback?t={c.survey_token}"
        subject, text = compose(d.kind, facts, account(db, user, now), links)
        ok = await send(user.email, subject, text, links["unsubscribe"], links["one_click"])
    except Exception:
        logger.exception("lifecycle email failed user=%s kind=%s", d.user_id, d.kind)
        ok = False
    if not ok:
        db.rollback()
        release(db, c)
        return False
    logger.info("lifecycle email sent user=%s kind=%s", d.user_id, d.kind)
    return True


# ─── The email an approved crypto payment sends ──────────────────────────────

CRYPTO_APPROVED = "crypto_approved"


def compose_crypto_approved(f: leads.Facts, links: dict, *, credits: int, usdc: str) -> "tuple[str, str]":
    """(subject, plain-text body): the payment arrived and what it added.
    `credits` is everything the payment granted, bonuses included."""
    body = (f"Hi,\n\nWe received your payment of {usdc} USDC and added {_n(credits)} to your RPForge account. "
            "Pack credits never expire.\n\n"
            f"{_verb(credits, 'Use it', 'Use them')} in ScriptForge: {f.site}/scriptforge\n"
            f"Your crypto orders: {f.site}/pay-crypto" + _footer(f, links["unsubscribe"]))
    return "Your USDC payment is confirmed", body


async def send_crypto_approved(db: Session, user: User, order_id: str, *, credits: int, usdc: str, now: datetime,
                               facts: leads.Facts, frontend: str, backend: str, send: Sender) -> str:
    """Tell `user` that their crypto order was approved. Once per order: its
    user_emails row (kind crypto_approved, key = the order) is committed
    before the send and deleted again when the send fails, so approving the
    same order again sends it only if it never went out. Returns "sent",
    "already", "unverified", "opted_out" or "failed"."""
    if not user.email_verified:
        return "unverified"
    if user.email_opt_out_at is not None:
        return "opted_out"
    row = UserEmail(user_id=user.id, kind=CRYPTO_APPROVED, key=order_id, sent_at=now)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return "already"
    c = Claim(row.id)
    try:
        links = links_for(user, frontend, backend)
        subject, text = compose_crypto_approved(facts, links, credits=credits, usdc=usdc)
        ok = await send(user.email, subject, text, links["unsubscribe"], links["one_click"])
    except Exception:
        logger.exception("lifecycle email failed user=%s kind=%s", user.id, CRYPTO_APPROVED)
        ok = False
    if not ok:
        db.rollback()
        release(db, c)
        return "failed"
    logger.info("lifecycle email sent user=%s kind=%s", user.id, CRYPTO_APPROVED)
    return "sent"


async def run_due(db: Session, now: datetime, facts: leads.Facts, frontend: str, backend: str,
                  send: Sender, spacing: float = SEND_SPACING_SECONDS) -> int:
    """One pass of the job: every due email, each claimed on its own, `spacing`
    apart, until MAX_FAILURES_IN_A_ROW sends fail one after the other."""
    sent = failed = 0
    for i, d in enumerate(due(db, now)):
        if i and spacing:
            await asyncio.sleep(spacing)
        ok = await send_one(db, d, now, facts, frontend, backend, send)
        if ok:
            sent += 1
            failed = 0
        elif ok is False:
            failed += 1
            if failed >= MAX_FAILURES_IN_A_ROW:
                logger.warning("lifecycle email pass stopped after %s failed sends in a row; "
                               "the next pass tries again", failed)
                break
    return sent
