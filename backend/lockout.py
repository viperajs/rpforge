"""Temporary lockouts after repeated failed sign-in steps (2026-10-06).

A failure is one row in auth_failures (kind, subject, ip, when). A subject is
locked while it has at least `max_failures` failures inside the last `window`;
the lock lifts as the oldest of them ages out — there is no separate "locked"
flag to get stuck. Attempts made while locked are refused without being
counted, so a lock always ends `window` after the failure that started it.
A password attempt is counted before bcrypt runs (`count_attempt`) and taken
back if it was right (`forget`), so a burst sent at once gets no extra guesses.

Kept in the database rather than in memory so a restart or a second worker
doesn't forget a lock. Callers pass `now`, so admin 2FA can run on
admin_security's clock and tests can move time.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from models import AuthFailure
from security import network_key

KEEP_DAYS = 2

# /auth/login: wrong passwords per email from one network, and per email from
# anywhere (a distributed guess). Either locks that email for the window.
LOGIN_IP_RULES = [(5, timedelta(minutes=15))]
LOGIN_EMAIL_RULES = [(20, timedelta(minutes=15))]


def now() -> datetime:
    """The clock sign-in lockouts read (tests move it)."""
    return datetime.utcnow()


def login_subject(email: str, ip: str) -> str:
    """Who the per-network lock counts: the email from this network — an
    IPv4 address, an IPv6 /64 (security.network_key). By the whole IPv6
    address, five guesses were five from every address of a /64 (2026-11-18).
    The failure rows themselves keep the address (`ip`)."""
    return f"{email}|{network_key(ip) or ip}"


def clear_login_failures(db: Session, email: str) -> None:
    """A password reset proves the inbox: forget every failed sign-in of that
    email, from every network (the caller commits)."""
    db.query(AuthFailure).filter(
        ((AuthFailure.kind == "login") & (AuthFailure.subject == email))
        | ((AuthFailure.kind == "login_ip") & AuthFailure.subject.startswith(f"{email}|", autoescape=True))
    ).delete(synchronize_session=False)


def retry_after(db: Session, kind: str, subject: str, now: datetime,
                rules: Iterable[Tuple[int, timedelta]]) -> int:
    """Seconds until `subject` may try again (0 = not locked). Each rule is
    (max_failures, window): locked while that many failures fall inside it."""
    wait = 0
    for max_failures, window in rules:
        rows = (db.query(AuthFailure.created_at)
                .filter(AuthFailure.kind == kind, AuthFailure.subject == subject,
                        AuthFailure.created_at > now - window)
                .order_by(AuthFailure.created_at.desc())
                .limit(max_failures).all())
        if len(rows) >= max_failures:
            oldest = rows[-1].created_at
            wait = max(wait, int((oldest + window - now).total_seconds()) + 1)
    return wait


def record_failure(db: Session, kind: str, subject: str, ip: Optional[str], now: datetime) -> AuthFailure:
    """Add one failure (the caller commits) and drop rows too old to matter."""
    db.query(AuthFailure).filter(AuthFailure.created_at < now - timedelta(days=KEEP_DAYS)) \
        .delete(synchronize_session=False)
    row = AuthFailure(kind=kind, subject=subject, ip=ip, created_at=now)
    db.add(row)
    return row


def count_attempt(db: Session, subjects: Iterable[Tuple[str, str]], ip: Optional[str],
                  now: datetime) -> List[int]:
    """Count an attempt as failed BEFORE its slow check (bcrypt runs off-thread,
    so other requests are served meanwhile — counted afterwards, a burst would
    all pass the lock check before the first failure landed). Commits, so every
    connection sees it; returns the row ids for `forget` if the check passes.
    `subjects` are (kind, subject) pairs."""
    rows = [record_failure(db, kind, subject, ip, now) for kind, subject in subjects]
    db.flush()
    ids = [row.id for row in rows]
    db.commit()
    return ids


def forget(db: Session, ids: Iterable[int]) -> None:
    """Take back an attempt `count_attempt` counted once its check passed (the
    caller commits). Rows a reset or another success already removed are fine."""
    db.query(AuthFailure).filter(AuthFailure.id.in_(list(ids))).delete(synchronize_session=False)


def clear_failures(db: Session, kind: str, subject: str) -> None:
    """A success wipes the slate for that subject (the caller commits)."""
    db.query(AuthFailure).filter(AuthFailure.kind == kind, AuthFailure.subject == subject) \
        .delete(synchronize_session=False)
