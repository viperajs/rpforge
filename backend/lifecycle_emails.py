"""Automatic emails to registered users (2026-10-25; spec
docs/superpowers/specs/2026-10-25-lifecycle-emails-design.md).

Four kinds, each due from what the database says, each sent once per key:
  plan_expiring  3 days (down to 12 h) before the monthly plan's credits expire,
                 while some are left; says what the renewal carries over
  credits_out    a paying customer whose balance reached 0 on a charge 1-14 days
                 ago, with no plan that renews: the current prices
  first_script   2-14 days after the first usable script: the one-time survey
                 (a product_surveys row, so the admin's manual send never repeats
                 it) and what to try next
  inactive       21 days without a script, a signed-in visit or signup, while
                 credits are left; 60 days apart, once per stretch
Only to verified, non-admin users who haven't opted out, and only with
LIFECYCLE_EMAILS_ENABLED=1. At most one per user every GAP (72 h), lead emails
to the same address included. A send is claimed by INSERTing its user_emails
row (unique user, kind, key) and committing BEFORE the email goes out; a failed
send deletes it again (`claim` / `release`), so a later pass can try again.

The unsubscribe link is an HMAC (leads.sign), never stored and never expiring.
Opting out also unsubscribes the address's lead (and main marks the Resend
contact unsubscribed); a lead's unsubscribe opts the account out (leads.py).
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
from subscriptions import LIVE_STATUSES, bucket_live, carry_over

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
    head, _, mac = (token or "").partition(".")
    if not head.isdigit() or len(head) > 12 or len(mac) != 32:
        return None
    user = db.query(User).filter(User.id == int(head)).first()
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
    # A NULL is_admin is not an admin (as in feedback_store).
    return [User.email_verified.is_(True), User.is_admin.isnot(True), User.email_opt_out_at.is_(None)]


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
