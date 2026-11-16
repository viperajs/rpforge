"""What the database stops keeping on a schedule (2026-11-10).

Visit records — `site_sessions` and `site_events`, the admin panel's
time-on-site numbers and visit journeys — are deleted VISIT_RETENTION after
the visit: nothing in the panel looks further back than a few weeks, and
until now they were kept for ever.

The abuse guard's records (abuse_guard.py, 2026-11-15): the request log it
counts rate limits from (`model_calls`: time, endpoint, user and IP of every
request that ran a model) is deleted MODEL_CALL_RETENTION after the request;
strikes, alerts and ended suspensions ABUSE_RECORD_RETENTION after them. A
suspension still in force is never deleted.

Deliberately not here:
  - a user's generations (`generations`, inputs and outputs) and the versions
    Design mode saves (`generation_versions`): they are the user's history —
    My scripts, Deploy, updates, undo — and are kept for as long as the
    account exists; deleting the account deletes them (main.admin_delete_user);
  - what already has a rule of its own: leads (leads.RETENTION), screenshots
    (image_store), failed sign-ins (lockout.KEEP_DAYS), credit holds
    (credit_holds), payment and consent records (kept, see the Privacy Policy).

The Privacy Policy states both (pages/Legal.tsx, "Browser storage and
analytics" and "Retention and security"); tests/test_retention.py ties its
numbers to the constants here — change the copy with them. A plain constant,
not an environment variable, because the policy promises the number.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from models import AbuseAlert, AbuseStrike, AccountSuspension, ModelCall, SiteEvent, SiteSession

VISIT_RETENTION = timedelta(days=180)
MODEL_CALL_RETENTION = timedelta(days=30)
ABUSE_RECORD_RETENTION = timedelta(days=365)
JOB_INTERVAL_SECONDS = 24 * 3600


def purge_visits(db: Session, now: datetime) -> dict:
    """Delete the visits whose last activity is older than VISIT_RETENTION,
    each whole: the visit and every step of it. A visit inside the period
    keeps all its steps, however early they were. A step whose visit row no
    longer exists goes by its own age, so nothing is kept for ever. One
    commit. Returns how many of each were deleted."""
    cutoff = now - VISIT_RETENTION
    old_visits = db.query(SiteSession.id).filter(SiteSession.last_seen_at < cutoff)
    events = db.query(SiteEvent).filter(SiteEvent.session_id.in_(old_visits)).delete(synchronize_session=False)
    visits = db.query(SiteSession).filter(SiteSession.last_seen_at < cutoff).delete(synchronize_session=False)
    events += (db.query(SiteEvent)
               .filter(SiteEvent.created_at < cutoff, SiteEvent.session_id.notin_(db.query(SiteSession.id)))
               .delete(synchronize_session=False))
    db.commit()
    return {"visits": visits, "events": events}


def purge_abuse_records(db: Session, now: datetime) -> dict:
    """Delete the abuse guard's request log older than MODEL_CALL_RETENTION,
    and strikes, alerts and ended suspensions older than
    ABUSE_RECORD_RETENTION. A suspension in force — not lifted, and with no
    end or one still ahead — stays however old it is. One commit."""
    calls = (db.query(ModelCall).filter(ModelCall.started_at < now - MODEL_CALL_RETENTION)
             .delete(synchronize_session=False))
    cutoff = now - ABUSE_RECORD_RETENTION
    strikes = db.query(AbuseStrike).filter(AbuseStrike.created_at < cutoff).delete(synchronize_session=False)
    alerts = db.query(AbuseAlert).filter(AbuseAlert.created_at < cutoff).delete(synchronize_session=False)
    ended = ((AccountSuspension.lifted_at.isnot(None) & (AccountSuspension.lifted_at < cutoff))
             | (AccountSuspension.lifted_at.is_(None) & AccountSuspension.ends_at.isnot(None)
                & (AccountSuspension.ends_at < cutoff)))
    suspensions = db.query(AccountSuspension).filter(ended).delete(synchronize_session=False)
    db.commit()
    return {"model_calls": calls, "strikes": strikes, "alerts": alerts, "suspensions": suspensions}
