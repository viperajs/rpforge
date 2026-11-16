"""Retention (2026-11-10, retention.py): visit records — the admin panel's
time-on-site rows and visit journeys — are deleted 180 days after the visit.
A user's generations and Design mode versions are their history and are kept
while the account exists; the Privacy Policy says both.

Covers:
  - a visit whose last activity is older than VISIT_RETENTION goes with its
    events; a younger one stays whole, as does one still going; the edge; a
    step left without its visit goes by its own age; twice is once
  - generations and generation versions of any age are never touched
  - the daily pass and its loop; the app starts it
  - the Privacy Policy states the 180 days and how long generations are kept

Run directly:  python3 tests/test_retention.py
"""
import asyncio
import inspect
import os
import re
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
import retention
from models import Base, Generation, GenerationVersion, SiteEvent, SiteSession, User

NOW = datetime(2026, 11, 10, 12, 0, 0)
LEGAL_PAGE = Path(__file__).resolve().parents[2] / "frontend-react/src/pages/Legal.tsx"


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def legal_section(heading: str) -> str:
    src = LEGAL_PAGE.read_text(encoding="utf-8")
    m = re.search(r"\['" + re.escape(heading) + r"', [`'](.*?)[`']\],?\n", src)
    return m.group(1).replace("\\'", "'") if m else ""


class PurgeVisitsTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()

    def visit(self, sid, last_seen, events=2, user_id=None):
        started = last_seen - timedelta(minutes=10)
        self.db.add(SiteSession(id=sid, user_id=user_id, started_at=started, last_seen_at=last_seen,
                                active_seconds=600))
        for i in range(events):
            self.db.add(SiteEvent(session_id=sid, kind="page", label=f"/page-{i}", seconds=30,
                                  created_at=started + timedelta(minutes=i)))
        self.db.commit()

    def left(self):
        self.db.expire_all()
        return (sorted(s.id for s in self.db.query(SiteSession)),
                sorted({e.session_id for e in self.db.query(SiteEvent)}))

    def test_the_period_is_180_days(self):
        self.assertEqual(retention.VISIT_RETENTION, timedelta(days=180))

    def test_an_old_visit_goes_with_its_events_and_a_recent_one_stays(self):
        self.visit("old", NOW - timedelta(days=181))
        self.visit("recent", NOW - timedelta(days=30))
        self.visit("signed-in-old", NOW - timedelta(days=400), user_id=7)
        self.assertEqual(retention.purge_visits(self.db, NOW), {"visits": 2, "events": 4})
        self.assertEqual(self.left(), (["recent"], ["recent"]))
        self.assertEqual(self.db.query(SiteEvent).count(), 2, "the recent visit keeps every step")

    def test_the_edge_is_the_visits_last_activity(self):
        self.visit("just-inside", NOW - retention.VISIT_RETENTION + timedelta(minutes=1))
        self.visit("just-outside", NOW - retention.VISIT_RETENTION - timedelta(minutes=1))
        retention.purge_visits(self.db, NOW)
        self.assertEqual(self.left(), (["just-inside"], ["just-inside"]))

    def test_a_visit_that_is_still_going_stays_whole(self):
        self.db.add(SiteSession(id="long", started_at=NOW - timedelta(days=200), last_seen_at=NOW,
                                active_seconds=10))
        self.db.add(SiteEvent(session_id="long", kind="page", label="/", created_at=NOW - timedelta(days=200)))
        self.db.add(SiteEvent(session_id="long", kind="page", label="/pricing", created_at=NOW))
        self.db.commit()
        self.assertEqual(retention.purge_visits(self.db, NOW), {"visits": 0, "events": 0})
        self.assertEqual([e.label for e in self.db.query(SiteEvent).order_by(SiteEvent.id)], ["/", "/pricing"])
        self.assertEqual(self.left()[0], ["long"])

    def test_an_event_left_without_its_visit_goes_by_its_own_age(self):
        self.db.add(SiteEvent(session_id="gone", kind="error", label="x", created_at=NOW - timedelta(days=181)))
        self.db.add(SiteEvent(session_id="gone", kind="error", label="y", created_at=NOW - timedelta(days=5)))
        self.db.commit()
        self.assertEqual(retention.purge_visits(self.db, NOW), {"visits": 0, "events": 1})
        self.assertEqual([e.label for e in self.db.query(SiteEvent)], ["y"])

    def test_twice_is_once_and_nothing_to_do_is_fine(self):
        self.assertEqual(retention.purge_visits(self.db, NOW), {"visits": 0, "events": 0})
        self.visit("old", NOW - timedelta(days=200))
        self.assertEqual(retention.purge_visits(self.db, NOW), {"visits": 1, "events": 2})
        self.assertEqual(retention.purge_visits(self.db, NOW), {"visits": 0, "events": 0})

    def test_generations_and_design_versions_of_any_age_are_never_touched(self):
        ancient = NOW - timedelta(days=900)
        self.db.add(User(id=1, email="kept@test.io", password_hash="x", credits=0))
        self.db.add(Generation(id=1, user_id=1, type="script", input_params="{}", output='{"files": []}',
                               credits_charged=1, created_at=ancient))
        self.db.add(Generation(id=2, user_id=1, type="script", input_params="{}", output=None,
                               credits_charged=0, created_at=ancient))
        self.db.add(GenerationVersion(generation_id=1, user_id=1, version=2, base_version=1, kind="ui_edit",
                                      files="[]", created_at=ancient))
        self.db.commit()
        self.visit("old", ancient)
        retention.purge_visits(self.db, NOW)
        self.db.expire_all()
        self.assertEqual(self.db.query(Generation).count(), 2)
        self.assertIsNotNone(self.db.get(Generation, 1).output)
        self.assertEqual(self.db.query(GenerationVersion).count(), 1)


class RetentionJobTest(unittest.TestCase):
    def test_one_pass_purges_through_a_session_of_its_own(self):
        db = make_session()
        db.add(SiteSession(id="old", started_at=datetime.utcnow() - timedelta(days=400),
                           last_seen_at=datetime.utcnow() - timedelta(days=400), active_seconds=5))
        db.add(SiteSession(id="new", active_seconds=5))
        db.commit()
        with mock.patch.object(main, "SessionLocal", sessionmaker(bind=db.get_bind())), \
                self.assertLogs("rpforge", level="INFO") as logs:
            purged = main._retention_once()
        # The abuse guard's records are purged in the same pass (its own keys).
        self.assertEqual({k: purged[k] for k in ("visits", "events")}, {"visits": 1, "events": 0})
        db.expire_all()
        self.assertEqual([s.id for s in db.query(SiteSession)], ["new"])
        self.assertIn("retention.visits_purged visits=1 events=0", "\n".join(logs.output))

    def test_the_loop_keeps_going_after_a_failed_pass(self):
        calls = []

        def once():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("database away")
            return {"visits": 0, "events": 0}

        async def scenario():
            with mock.patch.object(main, "_retention_once", once), \
                    mock.patch.object(retention, "JOB_INTERVAL_SECONDS", 0.01):
                task = asyncio.ensure_future(main._retention_loop())
                for _ in range(200):
                    if len(calls) >= 3:
                        break
                    await asyncio.sleep(0.01)
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        with self.assertLogs("rpforge", level="ERROR"):
            asyncio.run(scenario())
        self.assertGreaterEqual(len(calls), 3)

    def test_the_app_starts_the_loop_and_it_runs_daily(self):
        self.assertIn("_retention_loop()", inspect.getsource(main.lifespan))
        self.assertEqual(retention.JOB_INTERVAL_SECONDS, 24 * 3600)


class PolicyCopyTest(unittest.TestCase):
    """The Privacy Policy says what is kept for how long, as the code does it."""

    def test_visit_records_are_deleted_after_the_period_the_code_uses(self):
        text = legal_section("Browser storage and analytics")
        self.assertTrue(text, "the Privacy Policy has a Browser storage and analytics section")
        self.assertIn(f"These visit records are deleted {retention.VISIT_RETENTION.days} days after the visit.", text)

    def test_generations_are_kept_while_the_account_exists(self):
        text = legal_section("Retention and security")
        self.assertIn("Your generations — their inputs and outputs, including the versions Design mode saves — are "
                      "kept for as long as your account exists", text)
        self.assertIn("closing your account deletes them", text)
        self.assertIn(f"Visit records are deleted after {retention.VISIT_RETENTION.days} days", text)
        # What the other sections already promise stays referenced from here.
        self.assertIn("Screenshots are deleted on the shorter schedule described under Screenshots.", text)

    def test_closing_an_account_really_deletes_them(self):
        """The policy's claim, against the admin delete: generations and their
        Design mode versions are among the rows it removes."""
        src = inspect.getsource(main.admin_delete_user)
        self.assertIn("db.query(Generation).filter(Generation.user_id == user_id).delete(", src)
        self.assertIn("ui_versions.delete_for_user(", src)


if __name__ == "__main__":
    unittest.main()
