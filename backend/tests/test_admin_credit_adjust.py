"""Admin → Users → Review → Adjust credits (2026-11-21).

`POST /admin/users/{id}/adjust-credits` moves an account's paid balance by a
signed delta with a required reason, never below 0, and writes the audit row
(admin, user, the delta applied, reason, time) in the same transaction;
`GET /admin/users/{id}/credit-adjustments` lists the last 20.

Covers:
  - a positive and a negative delta, and their audit rows
  - the floor: a removal larger than the balance takes it to 0 and records
    what was applied and what was asked; a removal from 0 is refused
  - the request: reason required (missing, blank, too short), delta never 0,
    bounded, a real integer (no "5", 5.0 or true); an unknown user is a 404
  - non-admins get 403 on both routes
  - the history: newest first, at most 20, who made each, only this user's
    adjustments, none from a deleted account whose id SQLite gave again
  - a generation charging the account between the read and the write: the
    charge is never overwritten and the record says what changed; a balance
    that never holds still is refused with nothing changed
  - the audit action's name, which abuse_guard.has_paid reads

(Re-authentication before the change is in test_admin_2fa.)

Run directly:  python3 tests/test_admin_credit_adjust.py
"""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
from admin_session import trust_admin_session  # noqa: E402  (tests/ is on sys.path when run directly)

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import abuse_guard
import rate_limit
from auth import get_current_user
from models import AdminAction, Base, User, get_db
import main


class _Case(unittest.TestCase):
    def setUp(self):
        # A file, not :memory: — the race tests need a second connection that
        # really commits between the endpoint's read and its write.
        self.dir = tempfile.TemporaryDirectory()
        self.engine = create_engine(f"sqlite:///{self.dir.name}/adjust.db",
                                    connect_args={"check_same_thread": False, "timeout": 30})
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        with self.Session() as db:
            admin = User(email="owner@rpforge.co", password_hash="x", credits=0, email_verified=True, is_admin=True)
            player = User(email="player@gmail.com", password_hash="x", credits=5, email_verified=True)
            other = User(email="other@gmail.com", password_hash="x", credits=7, email_verified=True)
            db.add_all([admin, player, other])
            db.commit()
            self.admin_id, self.user_id, self.other_id = admin.id, player.id, other.id
        # Called before each UPDATE the endpoint's session runs (race tests).
        self.before_update = None

        def override_db():
            db = self.Session()

            @event.listens_for(db, "do_orm_execute")
            def _hook(state):
                if state.is_update and self.before_update is not None:
                    self.before_update()
            try:
                yield db
            finally:
                db.close()

        main.app.dependency_overrides[get_db] = override_db
        self.act_as(self.admin_id)
        trust_admin_session(main)
        rate_limit.api_limiter.reset()
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.clear()
        self.engine.dispose()
        self.dir.cleanup()

    def act_as(self, user_id):
        with self.Session() as db:
            u = db.get(User, user_id)
            db.expunge(u)
        main.app.dependency_overrides[get_current_user] = lambda: u

    def adjust(self, delta, reason="refund for a broken build #123", user_id=None, **extra):
        body = {"delta": delta, "reason": reason, **extra}
        return self.client.post(f"/admin/users/{user_id or self.user_id}/adjust-credits", json=body)

    def history(self, user_id=None):
        return self.client.get(f"/admin/users/{user_id or self.user_id}/credit-adjustments")

    def balance(self, user_id=None):
        with self.Session() as db:
            return db.get(User, user_id or self.user_id).credits

    def audit(self):
        with self.Session() as db:
            rows = (db.query(AdminAction).filter(AdminAction.action == main.CREDIT_ADJUST_ACTION)
                    .order_by(AdminAction.id).all())
            for r in rows:
                db.expunge(r)
            return rows

    def charge(self, credits=1):
        """A generation's hold on the same account, from another connection."""
        with self.Session() as db:
            db.query(User).filter(User.id == self.user_id, User.credits >= credits).update(
                {User.credits: User.credits - credits}, synchronize_session=False)
            db.commit()


class PositiveDeltaTest(_Case):
    def test_adds_credits_and_records_who_what_why_and_when(self):
        r = self.adjust(10, "goodwill after an outage")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual((body["delta"], body["requested"], body["credits"]), (10, 10, 15))
        self.assertEqual(self.balance(), 15)
        [row] = self.audit()
        self.assertEqual((row.actor_id, row.target_user_id, row.amount, row.reason),
                         (self.admin_id, self.user_id, 10, "goodwill after an outage"))
        self.assertIsNotNone(row.created_at)
        self.assertEqual(row.ip, "testclient")
        self.assertEqual(body["adjustment"], {
            "id": row.id, "delta": 10, "reason": "goodwill after an outage", "admin_id": self.admin_id,
            "admin_email": "owner@rpforge.co", "created_at": row.created_at.isoformat()})

    def test_the_reason_is_saved_trimmed(self):
        self.assertEqual(self.adjust(1, "   bug bounty   ").status_code, 200)
        self.assertEqual(self.audit()[0].reason, "bug bounty")

    def test_other_accounts_are_untouched(self):
        self.adjust(3)
        self.assertEqual(self.balance(self.other_id), 7)


class NegativeDeltaTest(_Case):
    def test_removes_credits(self):
        r = self.adjust(-2, "duplicate grant")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["delta"], r.json()["credits"]), (-2, 3))
        self.assertEqual(self.balance(), 3)
        [row] = self.audit()
        self.assertEqual((row.amount, row.reason), (-2, "duplicate grant"))

    def test_removing_the_whole_balance_is_not_a_floor(self):
        r = self.adjust(-5, "chargeback")
        self.assertEqual((r.json()["delta"], r.json()["credits"]), (-5, 0))
        self.assertEqual(self.audit()[0].reason, "chargeback")


class FloorTest(_Case):
    def test_a_larger_removal_stops_at_zero_and_says_so(self):
        r = self.adjust(-10, "refund reversal")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual((body["delta"], body["requested"], body["credits"]), (-5, -10, 0))
        self.assertEqual(self.balance(), 0)
        [row] = self.audit()
        # What changed, not what was asked: the rows add up to the balance.
        self.assertEqual(row.amount, -5)
        self.assertEqual(row.reason, "asked -10, the balance was 5 — refund reversal")

    def test_a_removal_from_zero_is_refused_and_writes_nothing(self):
        self.adjust(-5)
        r = self.adjust(-1, "again")
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(r.json()["detail"]["error"], "nothing_to_remove")
        self.assertEqual(self.balance(), 0)
        self.assertEqual(len(self.audit()), 1)

    def test_adding_to_zero_still_works(self):
        self.adjust(-5)
        self.assertEqual(self.adjust(2).json()["credits"], 2)


class RequestTest(_Case):
    def test_a_reason_is_required(self):
        for body in ({"delta": 5}, {"delta": 5, "reason": ""}, {"delta": 5, "reason": "    "},
                     {"delta": 5, "reason": " ab "}, {"delta": 5, "reason": None}, {"delta": 5, "reason": "x" * 501}):
            r = self.client.post(f"/admin/users/{self.user_id}/adjust-credits", json=body)
            self.assertEqual(r.status_code, 422, body)
        self.assertEqual(self.balance(), 5)
        self.assertEqual(self.audit(), [])

    def test_the_delta_is_a_bounded_whole_number_other_than_zero(self):
        for delta in (0, 10_001, -10_001, "5", 5.0, 5.5, True, None):
            self.assertEqual(self.adjust(delta).status_code, 422, delta)
        self.assertEqual(self.client.post(f"/admin/users/{self.user_id}/adjust-credits",
                                          json={"reason": "no delta"}).status_code, 422)
        for delta in (10_000, -10_000):
            self.assertEqual(self.adjust(delta).status_code, 200, delta)
        self.assertEqual(self.balance(), 5)

    def test_an_unknown_user_is_a_404(self):
        self.assertEqual(self.adjust(5, user_id=999_999).status_code, 404)
        self.assertEqual(self.history(999_999).status_code, 404)
        self.assertEqual(self.audit(), [])


class NonAdminTest(_Case):
    def test_both_routes_answer_403(self):
        self.act_as(self.user_id)
        r = self.adjust(100, "free credits for me")
        self.assertEqual(r.status_code, 403, r.text)
        self.assertEqual(self.balance(), 5)
        self.assertEqual(self.audit(), [])
        self.assertEqual(self.history().status_code, 403)
        self.assertEqual(self.history(self.other_id).status_code, 403)


class HistoryTest(_Case):
    def test_newest_first_at_most_twenty_with_who_made_each(self):
        for i in range(1, 23):
            self.assertEqual(self.adjust(i, f"adjustment {i}").status_code, 200)
        r = self.history()
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["user_id"], self.user_id)
        self.assertEqual(body["credits"], 5 + sum(range(1, 23)))
        rows = body["adjustments"]
        self.assertEqual(len(rows), main.CREDIT_ADJUSTMENTS_SHOWN)
        self.assertEqual(main.CREDIT_ADJUSTMENTS_SHOWN, 20)
        self.assertEqual([a["delta"] for a in rows], list(range(22, 2, -1)))
        self.assertEqual(rows[0]["reason"], "adjustment 22")
        self.assertEqual({(a["admin_id"], a["admin_email"]) for a in rows}, {(self.admin_id, "owner@rpforge.co")})
        self.assertTrue(all(a["created_at"] for a in rows))

    def test_only_this_accounts_adjustments(self):
        self.adjust(2, "mine")
        self.adjust(4, "theirs", user_id=self.other_id)
        with self.Session() as db:
            db.add(AdminAction(actor_id=self.admin_id, target_user_id=self.user_id, action="grant_trial", amount=5))
            db.commit()
        self.assertEqual([a["reason"] for a in self.history().json()["adjustments"]], ["mine"])
        self.assertEqual([a["reason"] for a in self.history(self.other_id).json()["adjustments"]], ["theirs"])

    def test_an_empty_history(self):
        self.assertEqual(self.history().json()["adjustments"], [])

    def test_a_deleted_accounts_rows_never_show_on_the_account_that_reused_its_id(self):
        with self.Session() as db:
            db.add(AdminAction(actor_id=self.admin_id, target_user_id=self.user_id, action=main.CREDIT_ADJUST_ACTION,
                               amount=50, reason="the old account", created_at=datetime.utcnow() - timedelta(days=30)))
            db.get(User, self.user_id).created_at = datetime.utcnow() - timedelta(days=1)
            db.commit()
        self.adjust(1, "the new account")
        self.assertEqual([a["reason"] for a in self.history().json()["adjustments"]], ["the new account"])

    def test_an_admin_who_was_deleted_since(self):
        with self.Session() as db:
            db.add(AdminAction(actor_id=424242, target_user_id=self.user_id, action=main.CREDIT_ADJUST_ACTION,
                               amount=3, reason="by a former admin"))
            db.commit()
        [row] = self.history().json()["adjustments"]
        self.assertEqual((row["admin_id"], row["admin_email"]), (424242, None))


class ConcurrentChargeTest(_Case):
    def test_a_charge_between_the_read_and_the_write_is_kept(self):
        fired = []

        def charge_once():
            if not fired:
                fired.append(1)
                self.charge(1)          # 5 → 4 after the endpoint read 5

        self.before_update = charge_once
        r = self.adjust(3, "race")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.balance(), 7)                 # 5 − 1 + 3, nothing lost
        self.assertEqual((r.json()["delta"], r.json()["credits"]), (3, 7))

    def test_the_floor_is_judged_on_the_balance_after_the_charge(self):
        fired = []

        def charge_once():
            if not fired:
                fired.append(1)
                self.charge(2)          # 5 → 3

        self.before_update = charge_once
        r = self.adjust(-5, "remove all")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.balance(), 0)
        self.assertEqual(r.json()["delta"], -3)
        [row] = self.audit()
        self.assertEqual(row.amount, -3)                    # what was really taken
        self.assertEqual(row.reason, "asked -5, the balance was 3 — remove all")

    def test_a_balance_that_never_holds_still_changes_nothing(self):
        # On SQLite the endpoint holds the write lock from its first missed
        # write on, so no other connection can move the balance again; on
        # Postgres one can. The balance is moved on the endpoint's own
        # connection instead, before every write — and the refusal's rollback
        # takes those moves back too.
        def move_before_every_write():
            self.moves += 1
            self.endpoint_db.connection().exec_driver_sql(
                "UPDATE users SET credits = credits + 1 WHERE id = ?", (self.user_id,))

        self.moves, real_apply = 0, main._apply_credit_change

        def remember_session(db, *args):
            self.endpoint_db = db
            return real_apply(db, *args)

        self.before_update = move_before_every_write
        with mock.patch.object(main, "_apply_credit_change", remember_session):
            r = self.adjust(10, "busy account")
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(r.json()["detail"]["error"], "balance_changing")
        self.assertEqual(self.moves, main._CREDIT_ADJUST_ATTEMPTS)     # bounded
        self.assertEqual(self.balance(), 5)
        self.assertEqual(self.audit(), [])


class PaidRuleTest(_Case):
    """abuse_guard.has_paid counts an admin's grant as paid by this action's
    name and a positive amount; a removal never makes an account paying."""

    def _paid(self):
        with self.Session() as db:
            return abuse_guard.has_paid(db, db.get(User, self.user_id))

    def test_a_grant_counts_as_paid_and_a_removal_does_not(self):
        self.adjust(-1)
        self.assertFalse(self._paid())
        self.adjust(2)
        self.assertTrue(self._paid())


if __name__ == "__main__":
    unittest.main(verbosity=2)
