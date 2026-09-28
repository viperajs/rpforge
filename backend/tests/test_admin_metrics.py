"""Tests for the admin panel's time-on-site and profit figures.

Covers:
  - admin_metrics.credit_heartbeat (gaps count, hidden/idle gaps don't, cap)
  - POST /analytics/heartbeat (signed out, linking a signed-in visit, bad ids)
  - GET /admin/engagement (periods, averages, admins excluded, admin only)
  - admin_metrics.profit_summary + GET /admin/profit (revenue − Stripe − AI cost)

Run directly:  python3 tests/test_admin_metrics.py
"""
import os
import sys
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User, Generation, Purchase, SiteSession, get_db
from auth import get_current_user, create_access_token, create_email_token
import admin_metrics
import rate_limit
import main

SID = "a" * 32


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


class CreditHeartbeatTest(unittest.TestCase):
    t0 = datetime(2026, 9, 28, 12, 0, 0)

    def test_gap_within_limit_counts(self):
        self.assertEqual(admin_metrics.credit_heartbeat(60, self.t0, self.t0 + timedelta(seconds=30)), 90)

    def test_long_gap_is_hidden_or_idle_time(self):
        later = self.t0 + timedelta(seconds=admin_metrics.MAX_GAP_SECONDS + 1)
        self.assertEqual(admin_metrics.credit_heartbeat(60, self.t0, later), 60)

    def test_clock_going_backwards_adds_nothing(self):
        self.assertEqual(admin_metrics.credit_heartbeat(60, self.t0, self.t0 - timedelta(seconds=5)), 60)

    def test_capped(self):
        cap = admin_metrics.MAX_SESSION_SECONDS
        self.assertEqual(admin_metrics.credit_heartbeat(cap, self.t0, self.t0 + timedelta(seconds=30)), cap)


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.admin = self._user("admin@test.io", is_admin=True)
        self.user = self._user("u@test.io")

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        self.client = TestClient(main.app)
        rate_limit.heartbeat_limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def _user(self, email, **kw):
        u = User(email=email, password_hash="x", credits=0, email_verified=True, **kw)
        self.db.add(u)
        self.db.commit()
        self.db.refresh(u)
        return u

    def as_admin(self):
        main.app.dependency_overrides[get_current_user] = lambda: self.admin


class HeartbeatEndpointTest(ApiTestCase):
    def beat(self, sid=SID, token=None):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return self.client.post("/analytics/heartbeat", json={"session_id": sid}, headers=headers)

    def test_signed_out_visit_is_recorded(self):
        self.assertEqual(self.beat().status_code, 204)
        row = self.db.get(SiteSession, SID)
        self.assertIsNone(row.user_id)
        self.assertEqual(row.active_seconds, 0)

    def test_second_beat_adds_the_gap(self):
        self.beat()
        row = self.db.get(SiteSession, SID)
        row.last_seen_at -= timedelta(seconds=30)
        self.db.commit()
        self.beat()
        self.db.refresh(row)
        self.assertAlmostEqual(row.active_seconds, 30, delta=1)

    def test_resume_restarts_the_clock_without_counting(self):
        self.beat()
        row = self.db.get(SiteSession, SID)
        row.last_seen_at -= timedelta(seconds=60)     # tab was hidden for a minute
        self.db.commit()
        self.client.post("/analytics/heartbeat", json={"session_id": SID, "resume": True})
        self.db.refresh(row)
        self.assertEqual(row.active_seconds, 0)
        self.assertLess((datetime.utcnow() - row.last_seen_at).total_seconds(), 5)

    def test_signing_in_links_the_visit(self):
        self.beat()
        self.beat(token=create_access_token({"sub": self.user.id}))
        self.assertEqual(self.db.get(SiteSession, SID).user_id, self.user.id)

    def test_email_link_token_is_not_an_identity(self):
        self.beat(token=create_email_token(self.user.id))
        self.assertIsNone(self.db.get(SiteSession, SID).user_id)

    def test_bad_token_still_records_signed_out(self):
        self.assertEqual(self.beat(token="garbage").status_code, 204)
        self.assertIsNone(self.db.get(SiteSession, SID).user_id)

    def test_rejects_bad_session_ids(self):
        for sid in ("short", "x" * 65, "a" * 20 + "/../" + "b" * 10):
            self.assertEqual(self.beat(sid).status_code, 422, sid)
        self.assertEqual(self.db.query(SiteSession).count(), 0)

    def test_deleting_a_user_deletes_their_visits(self):
        self.beat(token=create_access_token({"sub": self.user.id}))
        self.as_admin()
        self.assertEqual(self.client.delete(f"/admin/users/{self.user.id}").status_code, 200)
        self.assertEqual(self.db.query(SiteSession).count(), 0)


class EngagementEndpointTest(ApiTestCase):
    def add(self, sid, user_id, seconds, ago):
        now = datetime.utcnow()
        self.db.add(SiteSession(id=sid, user_id=user_id, started_at=now - ago,
                                last_seen_at=now - ago, active_seconds=seconds))
        self.db.commit()

    def test_periods_and_averages(self):
        self.add("s1" * 8, None, 60, timedelta(seconds=10))
        self.add("s2" * 8, self.user.id, 300, timedelta(seconds=10))
        self.add("s3" * 8, None, 120, timedelta(days=3))
        self.add("s4" * 8, self.admin.id, 9999, timedelta(seconds=10))   # excluded
        self.as_admin()
        body = self.client.get("/admin/engagement").json()
        p = {x["key"]: x for x in body["periods"]}
        self.assertEqual(body["online_now"], 2)
        self.assertEqual(p["7d"]["visits"], 3)
        self.assertEqual(p["7d"]["avg_seconds"], 160)
        self.assertEqual(p["7d"]["median_seconds"], 120)
        self.assertEqual(p["7d"]["signed_in_visits"], 1)
        self.assertEqual(p["7d"]["avg_seconds_signed_in"], 300)
        self.assertEqual(p["7d"]["avg_seconds_visitors"], 90)
        self.assertEqual(p["7d"]["total_seconds"], 480)

    def test_admin_only(self):
        main.app.dependency_overrides[get_current_user] = lambda: self.user
        self.assertEqual(self.client.get("/admin/engagement").status_code, 403)
        self.assertEqual(self.client.get("/admin/profit").status_code, 403)


class ProfitTest(ApiTestCase):
    def test_profit_summary_math(self):
        now = datetime(2026, 9, 28, 12)
        purchases = [(now - timedelta(hours=1), 1599, 50)]   # Builder at launch price
        usage = {"input_tokens": 0, "output_tokens": 50_000}  # Opus 5.5: $1.00
        gens = [(now - timedelta(hours=1), "claude-opus-5-5", usage, 8, "script")]
        out = admin_metrics.profit_summary(purchases, gens, now, usd_to_eur=0.9)
        allp = next(p for p in out["periods"] if p["key"] == "all")
        fee = round(1599 * 0.014 + 25) / 100                   # €0.47
        self.assertEqual(allp["revenue_eur"], 15.99)
        self.assertEqual(allp["stripe_fees_eur"], fee)
        self.assertEqual(allp["ai_cost_eur"], 0.9)
        self.assertEqual(allp["profit_eur"], round(15.99 - fee - 0.9, 2))
        net_per_credit = (1599 - 47) / 50 / 100
        self.assertAlmostEqual(out["net_per_credit_eur"], net_per_credit, places=4)
        self.assertEqual(allp["generation_profit_eur"], round(8 * net_per_credit - 0.9, 2))
        pro = out["tiers"][0]
        self.assertEqual((pro["tier"], pro["credits_spent"]), ("pro", 8))

    def test_endpoint_counts_only_paid_and_all_ai_spend(self):
        self.db.add_all([
            Purchase(id="p1", user_id=self.user.id, pack="starter", credits_purchased=10,
                     amount=349, currency="eur", amount_paid=349, payment_status="paid",
                     credits_granted=10, purchased_at=datetime.utcnow()),
            Purchase(id="p2", user_id=self.user.id, pack="studio", credits_purchased=150,
                     amount=4599, currency="eur", payment_status="pending"),
            # A failed generation charged nothing but still cost tokens.
            Generation(user_id=self.user.id, type="script", input_params="{}", output=None,
                       model="claude-sonnet-4-6", credits_charged=0,
                       token_usage='{"input_tokens": 0, "output_tokens": 100000}'),
            Generation(user_id=self.user.id, type="lore", input_params="{}", output="{}"),
        ])
        self.db.commit()
        self.as_admin()
        body = self.client.get("/admin/profit").json()
        allp = next(p for p in body["periods"] if p["key"] == "all")
        self.assertEqual(allp["purchases"], 1)
        self.assertEqual(allp["revenue_eur"], 3.49)
        self.assertAlmostEqual(allp["ai_cost_eur"], 1.5 * body["usd_to_eur"], places=2)
        self.assertEqual(allp["generations"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
