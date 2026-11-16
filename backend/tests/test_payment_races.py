"""Payments and credits under pressure (2026-10-06): the Stripe webhook's
signature and idempotency, and atomic credit deduction with real threads on a
real (file) database — never a credit too many, never one too few.

Covers:
  - webhook signature: missing header, wrong secret, tampered body, stale
    timestamp and an unset STRIPE_WEBHOOK_SECRET are all refused — and never
    grant (tests/test_credits.py covers a valid signature and a replay)
  - the same event delivered many times at once grants once
  - many generations started at once on a small balance: exactly as many as
    the balance pays for go through, the rest get 402, the balance ends at 0
  - _reserve_credits from many threads; trial credits spent before paid ones
  - an admin credit change racing a generation's charge loses neither

Run directly:  python3 tests/test_payment_races.py
"""
import asyncio
import concurrent.futures
import hashlib
import hmac
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
from admin_session import trust_admin_session  # noqa: E402  (tests/ is on sys.path when run directly)

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import rate_limit
from auth import get_current_user
from models import Base, Generation, Purchase, StripeEvent, User, get_db
import main

SECRET = "whsec_race_test_secret"


class FileDb:
    """A throwaway SQLite file: separate connections, real locking, like prod."""

    def __enter__(self):
        self.dir = tempfile.TemporaryDirectory()
        self.engine = create_engine(f"sqlite:///{self.dir.name}/race.db",
                                    connect_args={"check_same_thread": False, "timeout": 30})
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        return self

    def __exit__(self, *exc):
        self.engine.dispose()
        self.dir.cleanup()

    def user(self, **kw):
        with self.Session() as db:
            u = User(email=kw.pop("email", "race@gmail.com"), password_hash="x", email_verified=True, **kw)
            db.add(u)
            db.commit()
            return u.id

    def get(self, model, ident):
        with self.Session() as db:
            row = db.get(model, ident)
            db.expunge(row)
            return row


def run_together(n, fn):
    """Call fn(i) from n threads released at the same instant."""
    barrier = threading.Barrier(n)

    def go(i):
        barrier.wait()
        return fn(i)
    with concurrent.futures.ThreadPoolExecutor(max_workers=n) as pool:
        return list(pool.map(go, range(n)))


def signed(payload: bytes, secret=SECRET, ts=None):
    ts = int(time.time()) if ts is None else ts
    v1 = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return {"stripe-signature": f"t={ts},v1={v1}"}


def checkout_payload(user_id, event_id="evt_race", session_id="cs_race", purchase_id=None):
    meta = {"user_id": str(user_id), "pack": "starter", "credits": "10"}
    if purchase_id:
        meta["purchase_id"] = purchase_id
    return json.dumps({"id": event_id, "object": "event", "type": "checkout.session.completed",
                       "created": int(time.time()),
                       "data": {"object": {"object": "checkout.session", "id": session_id,
                                           "payment_status": "paid", "mode": "payment",
                                           "payment_intent": "pi_" + event_id, "amount_total": 499,
                                           "currency": "eur", "customer": "cus_race", "metadata": meta}}}).encode()


class _AppCase(unittest.TestCase):
    def setUp(self):
        self.files = FileDb().__enter__()

        def override_db():
            db = self.files.Session()
            try:
                yield db
            finally:
                db.close()
        main.app.dependency_overrides[get_db] = override_db
        self.env = mock.patch.dict(os.environ, {"STRIPE_WEBHOOK_SECRET": SECRET})
        self.env.start()
        self.old_bonus = main.LAUNCH_BONUS_LIMIT
        main.LAUNCH_BONUS_LIMIT = 0
        for rl in (rate_limit.api_limiter, rate_limit.generate_user_limiter, rate_limit.generate_ip_limiter):
            rl.reset()

    def tearDown(self):
        main.LAUNCH_BONUS_LIMIT = self.old_bonus
        self.env.stop()
        main.app.dependency_overrides.clear()
        self.files.__exit__(None, None, None)


class WebhookSignatureTest(_AppCase):
    def refused(self, payload, headers):
        uid = json.loads(payload)["data"]["object"]["metadata"]["user_id"]
        r = TestClient(main.app).post("/stripe/webhook", content=payload, headers=headers)
        self.assertEqual(r.status_code, 400, r.text)
        self.assertEqual(self.files.get(User, int(uid)).credits, 0)
        with self.files.Session() as db:
            self.assertEqual(db.query(StripeEvent).count(), 0)

    def test_missing_signature(self):
        self.refused(checkout_payload(self.files.user(credits=0)), {})

    def test_wrong_secret(self):
        p = checkout_payload(self.files.user(credits=0))
        self.refused(p, signed(p, secret="whsec_attacker"))

    def test_tampered_body(self):
        uid = self.files.user(credits=0)
        good = checkout_payload(uid)
        evil = good.replace(b'"credits": "10"', b'"credits": "1000"')
        self.refused(evil, signed(good))

    def test_stale_timestamp(self):
        p = checkout_payload(self.files.user(credits=0))
        self.refused(p, signed(p, ts=int(time.time()) - 3600))

    def test_unset_secret_processes_nothing(self):
        p = checkout_payload(self.files.user(credits=0))
        with mock.patch.dict(os.environ, {"STRIPE_WEBHOOK_SECRET": ""}):
            self.refused(p, signed(p))


class WebhookIdempotencyTest(_AppCase):
    def test_same_event_delivered_eight_times_at_once_grants_once(self):
        uid = self.files.user(credits=0)
        with self.files.Session() as db:
            db.add(Purchase(id="pr_race", user_id=uid, pack="starter", credits_purchased=10, amount=499,
                            currency="eur", stripe_session_id="cs_race"))
            db.commit()
        payload = checkout_payload(uid, purchase_id="pr_race")
        headers = signed(payload)
        codes = run_together(8, lambda i: TestClient(main.app).post(
            "/stripe/webhook", content=payload, headers=headers).status_code)
        # Every delivery is answered (a 500 would only make Stripe retry — and a
        # retry is refused as already granted); the balance moves exactly once.
        self.assertTrue(all(c in (200, 500) for c in codes), codes)
        self.assertEqual(self.files.get(User, uid).credits, 10)
        with self.files.Session() as db:
            self.assertEqual(db.query(StripeEvent).count(), 1)
            self.assertEqual(db.query(Purchase).one().credits_granted, 10)
        r = TestClient(main.app).post("/stripe/webhook", content=payload, headers=signed(payload))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.files.get(User, uid).credits, 10)


class ConcurrentGenerationTest(_AppCase):
    """Eight generations started at the same instant on a 3-credit balance."""

    def setUp(self):
        super().setUp()
        self.uid = self.files.user(credits=3)
        main.app.dependency_overrides[get_current_user] = lambda: self.files.get(User, self.uid)
        # The balance is what is raced here, not the abuse guard's one paid run
        # at a time (tests/test_abuse_guard.py covers that).
        self.guard = mock.patch.dict(os.environ, {"RL_PAID_CONCURRENT": "100", "RL_MODEL_CONCURRENT": "100",
                                                  "RL_MODEL_MAX": "100"})
        self.guard.start()
        self.addCleanup(self.guard.stop)

        async def fake_generate(description, framework, features, model=None):
            await asyncio.sleep(0.05)          # hold the request open while the others arrive
            return {"files": [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'"}],
                    "model": model, "usage": {"output_tokens": 10}}
        self.patch = mock.patch.object(main, "generate_script", fake_generate)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        super().tearDown()

    def test_only_what_the_balance_pays_for_goes_through(self):
        codes = run_together(8, lambda i: TestClient(main.app).post(
            "/generate/script", json={"description": f"a drug lab {i}", "framework": "QBCore"}).status_code)
        self.assertEqual(sorted(codes), [200] * 3 + [402] * 5)
        self.assertEqual(self.files.get(User, self.uid).credits, 0)
        with self.files.Session() as db:
            charged = db.query(Generation).filter(Generation.credits_charged > 0).count()
        self.assertEqual(charged, 3)


class ReserveRaceTest(unittest.TestCase):
    def reserve_all(self, files, uid, n, tier=None, cost=1):
        def attempt(i):
            with files.Session() as db:
                user = db.get(User, uid)
                try:
                    return "trial" if main._reserve_credits(db, user, cost, tier=tier) else "paid"
                except HTTPException as e:
                    return e.status_code
        return run_together(n, attempt)

    def test_twenty_holds_on_seven_credits(self):
        with FileDb() as files:
            uid = files.user(credits=7)
            out = self.reserve_all(files, uid, 20)
            self.assertEqual(out.count("paid"), 7)
            self.assertEqual(out.count(402), 13)
            self.assertEqual(files.get(User, uid).credits, 0)

    def test_tier_price_holds_never_overdraw(self):
        with FileDb() as files:
            uid = files.user(credits=17)
            out = self.reserve_all(files, uid, 10, tier="pro", cost=8)
            self.assertEqual(out.count("paid"), 2)
            self.assertEqual(files.get(User, uid).credits, 1)

    def test_trial_first_then_paid_exactly(self):
        with FileDb() as files:
            uid = files.user(credits=2, trial_credits=3,
                             trial_expires_at=datetime.utcnow() + timedelta(days=1))
            out = self.reserve_all(files, uid, 10, tier="standard")
            self.assertEqual((out.count("trial"), out.count("paid"), out.count(402)), (3, 2, 5))
            u = files.get(User, uid)
            self.assertEqual((u.trial_credits, u.credits), (0, 0))


class AdminGrantRaceTest(_AppCase):
    def test_grant_and_charge_at_once_both_count(self):
        uid = self.files.user(credits=10)
        admin_id = self.files.user(email="owner@rpforge.co", is_admin=True)
        main.app.dependency_overrides[get_current_user] = lambda: self.files.get(User, admin_id)
        trust_admin_session(main)
        charged = threading.Event()
        real_log = main._log_admin_action

        def charge_meanwhile():
            with self.files.Session() as db:
                main._reserve_credits(db, db.get(User, uid), 1)
            charged.set()

        def log_while_a_generation_charges(*args, **kwargs):
            # The admin request is between reading the user and committing its
            # change: a generation charges the same account right now.
            threading.Thread(target=charge_meanwhile).start()
            charged.wait(0.5)
            return real_log(*args, **kwargs)

        with mock.patch.object(main, "_log_admin_action", log_while_a_generation_charges):
            r = TestClient(main.app).post("/admin/add-credits",
                                          json={"user_id": uid, "credits": 5, "reason": "race"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(charged.wait(10))
        self.assertEqual(self.files.get(User, uid).credits, 14)     # 10 + 5 − 1, nothing lost


if __name__ == "__main__":
    unittest.main(verbosity=2)
