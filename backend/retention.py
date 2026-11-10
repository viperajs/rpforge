"""What the database stops keeping on a schedule (2026-11-10).

Visit records — `site_sessions` and `site_events`, the admin panel's
time-on-site numbers and visit journeys — are deleted VISIT_RETENTION after
the visit: nothing in the panel looks further back than a few weeks, and
until now they were kept for ever.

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

from models import SiteEvent, SiteSession

VISIT_RETENTION = timedelta(days=180)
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
