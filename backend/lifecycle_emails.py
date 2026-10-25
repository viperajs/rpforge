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
