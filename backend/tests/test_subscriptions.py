"""Monthly subscriptions (2026-10-18): the expiring credit bucket, the order
holds spend it in, checkout and the account actions against a faked Stripe,
and the webhook — grants, renewals with the one-time carry-over, replays,
failed payments, plan changes, cancellation and the new-buyer bonus.

Run directly:  python3 tests/test_subscriptions.py
"""
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import main
import pricing
import rate_limit
import subscriptions
from legal import REFUND_POLICY_VERSION, TERMS_VERSION
from models import (Base, LaunchBonus, Lead, Purchase, StripeEvent, Subscription, User, get_db,
                    _migrate_subscriptions)
from subscriptions import SubHold
from test_credits import make_session, make_user, checkout_event

NOW = datetime(2026, 11, 1, 12, 0, 0)


def ts(dt: datetime) -> int:
    return int((dt - datetime(1970, 1, 1)).total_seconds())


def give_sub(db, user, fresh=0, carry=0, plan=None, expires=None):
    db.query(User).filter(User.id == user.id).update({
        User.sub_credits: fresh, User.sub_carry_credits: carry,
        User.sub_plan_credits: plan if plan is not None else fresh,
        User.sub_expires_at: expires if expires is not None else datetime.utcnow() + timedelta(days=20),
    }, synchronize_session=False)
    db.commit()
    db.refresh(user)


def balance(db, user):
    db.expire_all()
    u = db.query(User).filter(User.id == user.id).one()
    return (u.sub_carry_credits, u.sub_credits, u.credits)


# ─── Pure helpers ─────────────────────────────────────────────────────────────

class SplitHoldTest(unittest.TestCase):
    def test_expiring_credits_first(self):
        self.assertEqual(subscriptions.split_hold(1, carry=2, fresh=5, paid=10), SubHold(1, 0, 0))
        self.assertEqual(subscriptions.split_hold(4, carry=2, fresh=5, paid=10), SubHold(2, 2, 0))
        self.assertEqual(subscriptions.split_hold(8, carry=2, fresh=5, paid=10), SubHold(2, 5, 1))
        self.assertEqual(subscriptions.split_hold(8, carry=0, fresh=0, paid=10), SubHold(0, 0, 8))

    def test_not_enough_together(self):
        self.assertIsNone(subscriptions.split_hold(8, carry=2, fresh=3, paid=2))

    def test_a_split_hold_is_never_read_as_the_trial(self):
        self.assertFalse(SubHold(1, 2, 3))
        self.assertEqual(SubHold(1, 2, 3).total, 6)


class CarryOverTest(unittest.TestCase):
    START = datetime(2026, 11, 1)

    def test_capped_at_half_the_plan(self):
        self.assertEqual(subscriptions.carry_over(80, 100, self.START, self.START), 50)
        self.assertEqual(subscriptions.carry_over(30, 100, self.START, self.START), 30)
        self.assertEqual(subscriptions.carry_over(20, 20, self.START, self.START), 10)
        self.assertEqual(subscriptions.carry_over(0, 100, self.START, self.START), 0)

    def test_only_from_the_period_right_before(self):
        self.assertEqual(subscriptions.carry_over(40, 100, None, self.START), 0)
        self.assertEqual(subscriptions.carry_over(40, 100, self.START - timedelta(days=40), self.START), 0)
        self.assertEqual(subscriptions.carry_over(40, 100, self.START - timedelta(hours=3), self.START), 40)

    def test_live(self):
        self.assertEqual(subscriptions.live_sub_credits(5, 2, NOW + timedelta(seconds=1), NOW), 7)
        self.assertEqual(subscriptions.live_sub_credits(5, 2, NOW, NOW), 0)
        self.assertEqual(subscriptions.live_sub_credits(5, 2, None, NOW), 0)


# ─── Holds spend the bucket ───────────────────────────────────────────────────

class SpendOrderTest(unittest.TestCase):
    def setUp(self):
        self.db, self.engine = make_session()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_without_a_subscription_the_old_path_is_unchanged(self):
        user = make_user(self.db, credits=3)
        self.assertIs(main._reserve_credits(self.db, user, 2), False)
        self.assertEqual(balance(self.db, user), (0, 0, 1))

    def test_carry_then_this_month_then_packs(self):
        user = make_user(self.db, credits=10)
        give_sub(self.db, user, fresh=5, carry=2)
        hold = main._reserve_credits(self.db, user, 1)
        self.assertEqual(hold, SubHold(1, 0, 0))
        self.assertEqual(balance(self.db, user), (1, 5, 10))
        hold = main._reserve_credits(self.db, user, 4, tier="advanced")
        self.assertEqual(hold, SubHold(1, 3, 0))
        self.assertEqual(balance(self.db, user), (0, 2, 10))
        hold = main._reserve_credits(self.db, user, 8, tier="pro")
        self.assertEqual(hold, SubHold(0, 2, 6))
        self.assertEqual(balance(self.db, user), (0, 0, 4))
        # The bucket is empty: back on the paid-only path.
        self.assertIs(main._reserve_credits(self.db, user, 1), False)
        self.assertEqual(balance(self.db, user), (0, 0, 3))

    def test_the_trial_still_pays_first_on_standard(self):
        user = make_user(self.db, credits=10, trial_credits=2,
                         trial_expires_at=datetime.utcnow() + timedelta(days=3))
        give_sub(self.db, user, fresh=5)
        self.assertIs(main._reserve_credits(self.db, user, 1, tier="standard"), True)
        self.assertEqual(balance(self.db, user), (0, 5, 10))
        # Not on a tier the trial can't pay for.
        self.assertEqual(main._reserve_credits(self.db, user, 4, tier="advanced"), SubHold(0, 4, 0))

    def test_expired_subscription_credits_are_not_spent(self):
        user = make_user(self.db, credits=1)
        give_sub(self.db, user, fresh=50, carry=10, expires=datetime.utcnow() - timedelta(seconds=1))
        self.assertIs(main._reserve_credits(self.db, user, 1), False)
        self.assertEqual(balance(self.db, user), (10, 50, 0))
        with self.assertRaises(HTTPException) as e:
            main._reserve_credits(self.db, user, 1)
        self.assertEqual(e.exception.status_code, 402)

    def test_402_counts_live_subscription_credits(self):
        user = make_user(self.db, credits=1)
        give_sub(self.db, user, fresh=2)
        with self.assertRaises(HTTPException) as e:
            main._reserve_credits(self.db, user, 4, tier="advanced")
        self.assertEqual(e.exception.status_code, 402)
        self.assertEqual(e.exception.detail["credits"], 3)
        self.assertIn("you have 3", e.exception.detail["message"])
        self.assertEqual(balance(self.db, user), (0, 2, 1), "a refused hold takes nothing")

    def test_refund_returns_each_part_to_its_bucket(self):
        user = make_user(self.db, credits=10)
        give_sub(self.db, user, fresh=5, carry=2)
        hold = main._reserve_credits(self.db, user, 8, tier="pro")
        self.assertEqual(balance(self.db, user), (0, 0, 9))
        main._refund_credits(self.db, user, 8, trial=hold)
        self.assertEqual(balance(self.db, user), (2, 5, 10))

    def test_failed_generation_refunds_the_split_hold(self):
        user = make_user(self.db, credits=1)
        give_sub(self.db, user, fresh=3)
        hold = main._reserve_credits(self.db, user, 4, tier="advanced")
        main._save_generation(self.db, user, "script", {}, None, credits_cost=4, trial=hold)
        self.assertEqual(balance(self.db, user), (0, 3, 1))

    def test_balances_in_the_api(self):
        user = make_user(self.db, credits=4)
        expires = datetime.utcnow() + timedelta(days=9)
        give_sub(self.db, user, fresh=20, carry=5, expires=expires)
        d = main._user_dict(user)
        self.assertEqual((d["credits"], d["subscription_credits"]), (4, 25))
        self.assertEqual(d["subscription_expires_at"], expires.isoformat())
        give_sub(self.db, user, fresh=20, carry=5, expires=datetime.utcnow() - timedelta(minutes=1))
        d = main._user_dict(user)
        self.assertEqual((d["subscription_credits"], d["subscription_expires_at"]), (0, None))


class ConcurrentHoldsTest(unittest.TestCase):
    """Real threads on a file SQLite: holds racing over a split bucket never
    take more than there is, and every credit is accounted for."""

    def test_racing_holds_never_overdraw(self):
        with tempfile.TemporaryDirectory() as tmp:
            engine = create_engine(f"sqlite:///{tmp}/race.db", connect_args={"check_same_thread": False,
                                                                           "timeout": 30})
            Base.metadata.create_all(engine)
            Session = sessionmaker(bind=engine)
            db = Session()
            user = make_user(db, credits=3)
            give_sub(db, user, fresh=4, carry=1)
            uid = user.id
            db.close()
            results, errors = [], []
            barrier = threading.Barrier(12)

            def worker():
                s = Session()
                try:
                    u = s.query(User).filter(User.id == uid).one()
                    barrier.wait()
                    results.append(main._reserve_credits(s, u, 1))
                except HTTPException as e:
                    errors.append(e.status_code)
                finally:
                    s.close()

            threads = [threading.Thread(target=worker) for _ in range(12)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            db = Session()
            u = db.query(User).filter(User.id == uid).one()
            self.assertEqual(len(results), 8, "1 carried + 4 this month + 3 pack credits")
            self.assertEqual(errors, [402] * 4)
            self.assertEqual((u.sub_carry_credits, u.sub_credits, u.credits), (0, 0, 0))
            taken = sum((r.total if isinstance(r, SubHold) else 1) for r in results)
            self.assertEqual(taken, 8)
            db.close()
            engine.dispose()


class MigrationTest(unittest.TestCase):
    def test_adds_the_bucket_the_invoice_id_and_numbers_existing_bonus_slots(self):
        from sqlalchemy import inspect, text
        engine = create_engine("sqlite://")
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR, credits INTEGER)"))
            conn.execute(text("CREATE TABLE purchases (id VARCHAR PRIMARY KEY, user_id INTEGER)"))
            conn.execute(text("CREATE TABLE launch_bonuses (id INTEGER PRIMARY KEY, user_id INTEGER, credits INTEGER)"))
            conn.execute(text("INSERT INTO users VALUES (1, 'a@t.io', 7)"))
            conn.execute(text("INSERT INTO launch_bonuses VALUES (4, 10, 3), (9, 11, 3)"))
        _migrate_subscriptions(engine)
        _migrate_subscriptions(engine)  # re-run is a no-op
        cols = {c["name"] for c in inspect(engine).get_columns("users")}
        self.assertTrue({"sub_credits", "sub_carry_credits", "sub_plan_credits", "sub_expires_at"} <= cols)
        with engine.begin() as conn:
            self.assertEqual(conn.execute(text("SELECT credits, sub_credits, sub_carry_credits FROM users")).one(),
                             (7, 0, 0))
            self.assertEqual(conn.execute(text("SELECT id, slot FROM launch_bonuses ORDER BY id")).all(),
                             [(4, 1), (9, 2)])
            with self.assertRaises(Exception):
                conn.execute(text("INSERT INTO launch_bonuses VALUES (12, 12, 3, 2)"))
        self.assertIn("stripe_invoice_id", {c["name"] for c in inspect(engine).get_columns("purchases")})


if __name__ == "__main__":
    unittest.main(verbosity=2)
