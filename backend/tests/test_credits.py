"""Unit tests for the prepaid credit system (TASK 1).

Covers pack pricing, the credit gate, deduction rules (success/failed/
truncated), webhook credit grants with idempotency, and the one-time
subscription→credits grandfathering migration.

Run directly:  python3 tests/test_credits.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from models import Base, User, Generation, StripeEvent, LaunchBonus, _migrate_credits
from stripe_handler import CREDIT_PACKS, CURRENCY
import main


def make_session():
    # StaticPool + check_same_thread=False: TestClient drives the app from a
    # worker thread, and the in-memory DB must be shared with the test thread.
    from sqlalchemy.pool import StaticPool
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)(), engine


def make_user(db, credits=0, **kw):
    user = User(email=kw.pop("email", "u@test.io"), password_hash="x",
                credits=credits, generations_used=0, **kw)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# ─── Pack catalog ─────────────────────────────────────────────────────────────

class CreditPacksTest(unittest.TestCase):
    def test_approved_pricing(self):
        """EUR base. Regular €4.99 / €19.99; launch €3.49 / €15.99 (2026-09-22).
        Credit amounts are fixed at 10 / 50; the 150-credit Studio pack is off
        sale since 2026-10-18."""
        self.assertEqual(CURRENCY, "eur")
        expected = {"starter": (10, 499, 349), "builder": (50, 1999, 1599)}
        self.assertEqual(set(CREDIT_PACKS), set(expected))
        for key, (credits, regular, launch) in expected.items():
            p = CREDIT_PACKS[key]
            self.assertEqual((p["credits"], p["regular_cents"], p["launch_cents"]), (credits, regular, launch), key)

    # The per-credit ladder and cost-floor checks live in tests/test_pricing.py.


# ─── Credit gate = atomic hold (reserve / refund) ─────────────────────────────

class ReserveCreditsTest(unittest.TestCase):
    def test_zero_credits_raises_402(self):
        db, _ = make_session()
        user = make_user(db, credits=0)
        with self.assertRaises(HTTPException) as ctx:
            main._reserve_credits(db, user)
        self.assertEqual(ctx.exception.status_code, 402)
        self.assertEqual(ctx.exception.detail["error"], "insufficient_credits")
        self.assertEqual(user.credits, 0)  # a rejected hold debits nothing

    def test_one_credit_passes_and_debits(self):
        db, _ = make_session()
        user = make_user(db, credits=1)
        main._reserve_credits(db, user)     # must not raise
        self.assertEqual(user.credits, 0)   # the hold is debited atomically at the gate

    def test_insufficient_for_tier_price_holds_nothing(self):
        db, _ = make_session()
        user = make_user(db, credits=5)
        with self.assertRaises(HTTPException):
            main._reserve_credits(db, user, cost=6)   # Pro needs 6
        self.assertEqual(user.credits, 5)             # unchanged

    def test_second_hold_on_exact_balance_is_rejected(self):
        """The exploit fix, deterministic form: two 6-credit holds against a
        6-credit balance. The first debits to 0; the second cannot cover and
        402s. `UPDATE ... WHERE credits >= cost` is what makes the second one
        fail instead of driving the balance negative — the read-then-charge gate
        it replaced let both through."""
        db, _ = make_session()
        user = make_user(db, credits=6)
        main._reserve_credits(db, user, cost=6)
        self.assertEqual(user.credits, 0)
        with self.assertRaises(HTTPException) as ctx:
            main._reserve_credits(db, user, cost=6)
        self.assertEqual(ctx.exception.status_code, 402)
        self.assertEqual(user.credits, 0)             # never negative

    def test_refund_releases_the_hold(self):
        db, _ = make_session()
        user = make_user(db, credits=6)
        main._reserve_credits(db, user, cost=6)   # → 0
        main._refund_credits(db, user, cost=6)    # → 6
        self.assertEqual(user.credits, 6)


# ─── Hold reconciliation in _save_generation ──────────────────────────────────
# The gate (_reserve_credits) already debited the tier price. _save_generation
# does NOT debit again: on success the hold stays, on failure it is refunded.

class DeductionTest(unittest.TestCase):
    def test_success_keeps_the_hold(self):
        db, _ = make_session()
        user = make_user(db, credits=5)
        main._reserve_credits(db, user)                       # gate debits → 4
        main._save_generation(db, user, "script", {"d": 1}, {"files": []})
        self.assertEqual(user.credits, 4)                     # no second decrement

    def test_failure_refunds_the_hold(self):
        db, _ = make_session()
        user = make_user(db, credits=5)
        main._reserve_credits(db, user)                       # gate debits → 4
        main._save_generation(db, user, "script", {"d": 1}, None)
        self.assertEqual(user.credits, 5)                     # hold released
        g = db.query(Generation).one()                        # still recorded for stats
        self.assertEqual(g.credits_charged, 0)

    def test_truncated_output_keeps_the_hold(self):
        db, _ = make_session()
        user = make_user(db, credits=5)
        main._reserve_credits(db, user)                       # → 4
        main._save_generation(db, user, "script", {"d": 1}, {"files": [], "truncated": True})
        self.assertEqual(user.credits, 4)                     # truncated-but-usable still charges

    def test_gate_never_goes_negative(self):
        db, _ = make_session()
        user = make_user(db, credits=0)
        with self.assertRaises(HTTPException):
            main._reserve_credits(db, user)                   # can't hold what isn't there
        self.assertEqual(user.credits, 0)


# ─── Webhook credit grants ────────────────────────────────────────────────────

def checkout_event(user_id, credits, event_id="evt_1", customer="cus_1"):
    return {
        "id": event_id,
        "type": "checkout.session.completed",
        "data": {"object": {
            "id": "cs_" + event_id, "payment_status": "paid", "mode": "payment",
            "payment_intent": "pi_" + event_id,
            "amount_total": next(p["regular_cents"] for p in CREDIT_PACKS.values() if p["credits"] == credits),
            "currency": "eur",
            "customer": customer,
            "metadata": {"user_id": str(user_id), "pack": next(k for k, p in CREDIT_PACKS.items() if p["credits"] == credits), "credits": str(credits)},
        }},
    }


class ApplyCreditPurchaseTest(unittest.TestCase):
    def setUp(self):
        # These assert pack-credit totals in isolation; switch the launch promo
        # off so its bonus doesn't perturb the numbers (LaunchBonusTest covers it).
        self._old_limit = main.LAUNCH_BONUS_LIMIT
        main.LAUNCH_BONUS_LIMIT = 0

    def tearDown(self):
        main.LAUNCH_BONUS_LIMIT = self._old_limit

    def test_grants_credits(self):
        db, _ = make_session()
        user = make_user(db, credits=2)
        granted = main._apply_credit_purchase(db, checkout_event(user.id, 10))
        self.assertTrue(granted)
        self.assertEqual(user.credits, 12)
        self.assertEqual(user.stripe_customer_id, "cus_1")

    def test_a_studio_checkout_opened_before_it_was_retired_is_still_granted(self):
        """The 150-credit pack is off sale, but a checkout started before the
        deploy carries its own locked Purchase row: the webhook honours it."""
        from models import Purchase
        db, _ = make_session()
        user = make_user(db)
        db.add(Purchase(id="p_studio", user_id=user.id, pack="studio", credits_purchased=150,
                        amount=4599, currency="eur", stripe_session_id="cs_studio"))
        db.commit()
        evt = {"id": "evt_studio", "type": "checkout.session.completed", "data": {"object": {
            "id": "cs_studio", "payment_status": "paid", "mode": "payment", "amount_total": 4599,
            "currency": "eur", "metadata": {"user_id": str(user.id), "pack": "studio", "credits": "150",
                                            "purchase_id": "p_studio"}}}}
        self.assertTrue(main._apply_credit_purchase(db, evt))
        db.refresh(user)
        self.assertEqual(user.credits, 150)

    def test_duplicate_event_id_is_idempotent(self):
        db, _ = make_session()
        user = make_user(db, credits=0)
        evt = checkout_event(user.id, 10, event_id="evt_dup")
        self.assertTrue(main._apply_credit_purchase(db, evt))
        self.assertFalse(main._apply_credit_purchase(db, evt))  # Stripe retry
        self.assertEqual(user.credits, 10)
        self.assertEqual(db.query(StripeEvent).count(), 1)

    def test_other_event_types_ignored(self):
        db, _ = make_session()
        user = make_user(db, credits=0)
        evt = checkout_event(user.id, 10)
        evt["type"] = "invoice.paid"
        self.assertFalse(main._apply_credit_purchase(db, evt))
        self.assertEqual(user.credits, 0)

    def test_missing_or_bad_metadata_ignored(self):
        db, _ = make_session()
        make_user(db, credits=0)
        evt = checkout_event(1, 10)
        evt["data"]["object"]["metadata"] = {}
        self.assertFalse(main._apply_credit_purchase(db, evt))
        evt2 = checkout_event(1, 10, event_id="evt_2")
        evt2["data"]["object"]["metadata"]["credits"] = "banana"
        self.assertFalse(main._apply_credit_purchase(db, evt2))

    def test_unknown_user_ignored(self):
        db, _ = make_session()
        with self.assertLogs("rpforge", "ERROR") as logs:
            self.assertFalse(main._apply_credit_purchase(db, checkout_event(999, 10)))
        # A pack paid for an account that is gone (deleted while its checkout
        # was open) granted nothing and said nothing: the money stayed taken
        # with no trace. It is logged for a refund by hand, as a plan's is.
        line, = logs.output
        self.assertIn("deleted account", line)
        self.assertIn("999", line)
        self.assertIn("cs_evt_1", line)
        self.assertIn("pi_evt_1", line)
        self.assertIn("refund", line.lower())

    def test_an_event_that_is_not_a_paid_pack_logs_nothing(self):
        db, _ = make_session()
        unpaid = checkout_event(999, 10)
        unpaid["data"]["object"]["payment_status"] = "unpaid"
        with self.assertNoLogs("rpforge", "ERROR"):
            self.assertFalse(main._apply_credit_purchase(db, unpaid))


class PaymentReversalTest(unittest.TestCase):
    """A refunded or disputed pack takes its credits back (2026-11-09: neither
    event was handled, so a pack could be spent and charged back)."""

    def setUp(self):
        from unittest import mock
        self._old_limit = main.LAUNCH_BONUS_LIMIT
        main.LAUNCH_BONUS_LIMIT = 0
        self.db, _ = make_session()
        self.user = make_user(self.db, credits=3)
        self.assertTrue(main._apply_credit_purchase(self.db, checkout_event(self.user.id, 10, event_id="evt_buy")))
        self.assertEqual(self.credits(), 13)
        # A payment intent no Purchase has is looked up at Stripe (it may be a
        # plan's invoice): answered here, never by the real API.
        self.invoice_of = mock.patch("stripe_handler.payment_intent_invoice", return_value=None)
        self.asked = self.invoice_of.start()
        self.addCleanup(self.invoice_of.stop)

    def tearDown(self):
        main.LAUNCH_BONUS_LIMIT = self._old_limit

    def credits(self):
        self.db.refresh(self.user)
        return self.user.credits

    def purchase(self):
        from models import Purchase
        self.db.expire_all()
        return self.db.query(Purchase).filter_by(stripe_payment_intent_id="pi_evt_buy").one()

    def refund(self, event_id="evt_refund", refunded=True):
        return {"id": event_id, "type": "charge.refunded", "data": {"object": {
            "id": "ch_1", "payment_intent": "pi_evt_buy", "refunded": refunded,
            "amount": 499, "amount_refunded": 499 if refunded else 100}}}

    def dispute(self, event_id="evt_dispute"):
        return {"id": event_id, "type": "charge.dispute.created", "data": {"object": {
            "id": "dp_1", "payment_intent": "pi_evt_buy", "amount": 499}}}

    def run_event(self, event):
        import asyncio
        return asyncio.run(main._apply_stripe_event(self.db, event))

    def test_a_full_refund_removes_the_packs_credits(self):
        from models import CreditLedger
        self.assertTrue(self.run_event(self.refund()))
        self.assertEqual(self.credits(), 3)
        self.assertEqual(self.purchase().payment_status, "refunded")
        row = self.db.query(CreditLedger).filter_by(user_id=self.user.id, reason=main.REFUND_REASON).one()
        self.assertEqual(row.delta, -10)

    def test_the_ledger_row_names_the_purchase_it_reversed(self):
        # Admin → Payments shows the credits a reversal removed (audit 2026-12-09, M4).
        from models import CreditLedger
        self.assertTrue(self.run_event(self.refund()))
        row = self.db.query(CreditLedger).filter_by(user_id=self.user.id, reason=main.REFUND_REASON).one()
        self.assertEqual(row.note, self.purchase().id)

    def test_spent_credits_never_take_the_balance_below_zero(self):
        from models import CreditLedger
        self.db.query(User).filter_by(id=self.user.id).update({User.credits: 4})
        self.db.commit()
        self.assertTrue(self.run_event(self.dispute()))
        self.assertEqual(self.credits(), 0)
        self.assertEqual(self.purchase().payment_status, "disputed")
        self.assertEqual(self.db.query(CreditLedger).filter_by(reason=main.DISPUTE_REASON).one().delta, -4)

    def test_once_per_event_and_once_per_purchase(self):
        self.assertTrue(self.run_event(self.refund()))
        self.assertFalse(self.run_event(self.refund()))                  # Stripe's retry
        self.assertFalse(self.run_event(self.refund("evt_refund_2")))    # another event, same payment
        self.assertFalse(self.run_event(self.dispute()))                 # a dispute after the refund
        self.assertEqual(self.credits(), 3)

    def test_a_partial_refund_changes_nothing(self):
        self.assertFalse(self.run_event(self.refund(refunded=False)))
        self.assertEqual(self.credits(), 13)
        self.assertEqual(self.purchase().payment_status, "paid")

    def test_an_unknown_payment_changes_nothing(self):
        event = self.refund()
        event["data"]["object"]["payment_intent"] = "pi_someone_else"
        self.assertFalse(self.run_event(event))
        self.assertEqual(self.credits(), 13)
        self.asked.assert_called_once_with("pi_someone_else")

    def test_a_packs_reversal_never_asks_stripe(self):
        self.assertTrue(self.run_event(self.refund()))
        self.asked.assert_not_called()


class WebhookEndpointTest(unittest.TestCase):
    """Full-stack webhook test: a Stripe-signed payload POSTed to
    /stripe/webhook must verify, grant credits, and be idempotent.
    Covers the signature layer where the 2026-07-08 outage lived (a
    corrupted STRIPE_WEBHOOK_SECRET rejects every event with 400)."""

    SECRET = "whsec_testsecret_abc123"

    def setUp(self):
        import hashlib, hmac, time
        from fastapi.testclient import TestClient
        from models import get_db

        self._old_secret = os.environ.get("STRIPE_WEBHOOK_SECRET")
        os.environ["STRIPE_WEBHOOK_SECRET"] = self.SECRET
        # Isolate from the launch promo — this class checks the signature/grant
        # path and exact pack totals (LaunchBonusTest covers the bonus itself).
        self._old_limit = main.LAUNCH_BONUS_LIMIT
        main.LAUNCH_BONUS_LIMIT = 0

        self.db, _ = make_session()
        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        self._get_db = get_db
        self.client = TestClient(main.app)

        self._hmac, self._hashlib, self._time = hmac, hashlib, time

    def tearDown(self):
        main.app.dependency_overrides.pop(self._get_db, None)
        main.LAUNCH_BONUS_LIMIT = self._old_limit
        if self._old_secret is None:
            os.environ.pop("STRIPE_WEBHOOK_SECRET", None)
        else:
            os.environ["STRIPE_WEBHOOK_SECRET"] = self._old_secret

    def _signed_headers(self, payload: bytes, secret=None) -> dict:
        ts = int(self._time.time())
        signed = f"{ts}.".encode() + payload
        v1 = self._hmac.new((secret or self.SECRET).encode(), signed,
                            self._hashlib.sha256).hexdigest()
        return {"stripe-signature": f"t={ts},v1={v1}"}

    def _event_payload(self, user_id, credits, event_id="evt_http_1") -> bytes:
        import json
        return json.dumps({
            "id": event_id,
            "object": "event",
            "type": "checkout.session.completed",
            "data": {"object": {
                "object": "checkout.session",
                "id": "cs_" + event_id, "payment_status": "paid", "mode": "payment",
                "payment_intent": "pi_" + event_id,
                "amount_total": 499, "currency": "eur",
                "customer": "cus_http",
                "metadata": {"user_id": str(user_id), "pack": "starter",
                             "credits": str(credits)},
            }},
        }).encode()

    def test_signed_webhook_grants_credits(self):
        user = make_user(self.db, credits=0)
        payload = self._event_payload(user.id, 10)
        res = self.client.post("/stripe/webhook", content=payload,
                               headers=self._signed_headers(payload))
        self.assertEqual(res.status_code, 200, res.text)
        self.db.refresh(user)
        self.assertEqual(user.credits, 10)
        self.assertEqual(self.db.query(StripeEvent).count(), 1)

    def test_replayed_event_grants_once(self):
        user = make_user(self.db, credits=0)
        payload = self._event_payload(user.id, 10, event_id="evt_http_dup")
        for _ in range(2):
            res = self.client.post("/stripe/webhook", content=payload,
                                   headers=self._signed_headers(payload))
            self.assertEqual(res.status_code, 200)
        self.db.refresh(user)
        self.assertEqual(user.credits, 10)

    def test_bad_signature_rejected_and_no_grant(self):
        user = make_user(self.db, credits=0)
        payload = self._event_payload(user.id, 10, event_id="evt_http_bad")
        res = self.client.post("/stripe/webhook", content=payload,
                               headers=self._signed_headers(payload, secret=self.SECRET + "."))
        self.assertEqual(res.status_code, 400)
        self.db.refresh(user)
        self.assertEqual(user.credits, 0)


# ─── Launch bonus (first-N-customers promo) ─────────────────────────────────────

class LaunchBonusTest(unittest.TestCase):
    """First LAUNCH_BONUS_LIMIT distinct paying users get LAUNCH_BONUS_CREDITS
    extra, once per user, counted globally, granted in the webhook transaction."""

    def setUp(self):
        self._old_limit = main.LAUNCH_BONUS_LIMIT
        self._old_bonus = main.LAUNCH_BONUS_CREDITS
        main.LAUNCH_BONUS_LIMIT = 10
        main.LAUNCH_BONUS_CREDITS = 3

    def tearDown(self):
        main.LAUNCH_BONUS_LIMIT = self._old_limit
        main.LAUNCH_BONUS_CREDITS = self._old_bonus

    def test_first_purchase_grants_pack_plus_bonus(self):
        db, _ = make_session()
        user = make_user(db, credits=0)
        self.assertTrue(main._apply_credit_purchase(db, checkout_event(user.id, 10)))
        self.assertEqual(user.credits, 13)              # 10 pack + 3 bonus
        row = db.query(LaunchBonus).filter(LaunchBonus.user_id == user.id).one()
        self.assertEqual(row.credits, 3)               # auditable

    def test_same_user_second_purchase_no_second_bonus(self):
        db, _ = make_session()
        user = make_user(db, credits=0)
        main._apply_credit_purchase(db, checkout_event(user.id, 10, event_id="evt_a"))
        main._apply_credit_purchase(db, checkout_event(user.id, 50, event_id="evt_b"))
        self.assertEqual(user.credits, 63)              # 10 + 3 bonus, then 50 only
        self.assertEqual(db.query(LaunchBonus).filter(LaunchBonus.user_id == user.id).count(), 1)

    def test_bonus_capped_at_limit_nth_plus_one_gets_none(self):
        db, _ = make_session()
        # First 10 distinct customers each get the bonus; the 11th gets pack only.
        users = [make_user(db, credits=0, email=f"c{i}@test.io") for i in range(11)]
        for i, u in enumerate(users):
            main._apply_credit_purchase(db, checkout_event(u.id, 10, event_id=f"evt_{i}"))
        self.assertEqual(db.query(LaunchBonus).count(), 10)
        for u in users[:10]:
            self.assertEqual(u.credits, 13)
        self.assertEqual(users[10].credits, 10)         # 11th: pack only, no bonus

    def test_replayed_event_does_not_double_grant_bonus(self):
        db, _ = make_session()
        user = make_user(db, credits=0)
        evt = checkout_event(user.id, 10, event_id="evt_replay")
        self.assertTrue(main._apply_credit_purchase(db, evt))
        self.assertFalse(main._apply_credit_purchase(db, evt))   # Stripe retry
        self.assertEqual(user.credits, 13)              # pack + bonus exactly once
        self.assertEqual(db.query(LaunchBonus).count(), 1)

    def test_purchase_status_tells_only_the_buyer_about_the_bonus(self):
        from fastapi.testclient import TestClient
        from auth import get_current_user
        from models import get_db
        db, _ = make_session()
        buyer = make_user(db, credits=0, email="buyer@test.io")
        other = make_user(db, credits=0, email="other@test.io")
        main._apply_credit_purchase(db, checkout_event(buyer.id, 10, event_id="evt_st"))
        current = {"user": buyer}
        main.app.dependency_overrides[get_db] = lambda: db
        main.app.dependency_overrides[get_current_user] = lambda: current["user"]
        try:
            client = TestClient(main.app)
            res = client.get("/credits/purchase-status", params={"session_id": "cs_evt_st"})
            self.assertEqual(res.status_code, 200, res.text)
            self.assertEqual(res.json(), {"granted": True, "credits": 10, "bonus_credits": 3,
                                      "promo": None, "promo_bonus_credits": 0,
                                      "amount": 499, "currency": "eur"})
            current["user"] = other                     # someone else's session id
            res = client.get("/credits/purchase-status", params={"session_id": "cs_evt_st"})
            self.assertEqual(res.status_code, 404)
        finally:
            main.app.dependency_overrides.pop(get_db, None)
            main.app.dependency_overrides.pop(get_current_user, None)

    def test_promo_off_grants_pack_only(self):
        db, _ = make_session()
        main.LAUNCH_BONUS_CREDITS = 0                   # switched off via config
        user = make_user(db, credits=0)
        main._apply_credit_purchase(db, checkout_event(user.id, 10))
        self.assertEqual(user.credits, 10)
        self.assertEqual(db.query(LaunchBonus).count(), 0)


# ─── Signup itself grants no credits ────────────────────────────────────────────

class SignupCreditsTest(unittest.TestCase):
    """New accounts start with 0 credits — the free ones come with email
    verification, not signup (tests/test_signup_bonus.py)."""

    def setUp(self):
        from fastapi.testclient import TestClient
        from models import get_db

        self.db, _ = make_session()
        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[main.limit_register] = lambda: None
        self._get_db = get_db

        # Stub the async verification-email send so no provider is hit.
        async def _no_email(*a, **k):
            return False
        self._old_email = main.send_verification_email
        main.send_verification_email = _no_email
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.pop(self._get_db, None)
        main.app.dependency_overrides.pop(main.limit_register, None)
        main.send_verification_email = self._old_email

    def test_register_grants_zero_credits(self):
        res = self.client.post("/auth/register",
                               json={"email": "fresh@gmail.com", "password": "secret123"})
        self.assertEqual(res.status_code, 200, res.text)
        user = self.db.query(User).filter(User.email == "fresh@gmail.com").one()
        self.assertEqual(user.credits, 0)


# ─── Grandfathering migration ─────────────────────────────────────────────────

class MigrationTest(unittest.TestCase):
    def _legacy_engine(self):
        """A pre-credits users table, as it looked under the subscription model."""
        engine = create_engine("sqlite://")
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT, "
                "password_hash TEXT, plan TEXT, generations_used INTEGER, "
                "generations_limit INTEGER, stripe_customer_id TEXT, "
                "is_admin BOOLEAN, created_at DATETIME)"
            ))
            conn.execute(text(
                "INSERT INTO users (id, email, password_hash, plan, generations_used, generations_limit) VALUES "
                "(1, 'free@t.io',    'x', 'free',    2,  3),"        # 1 left
                "(2, 'pro@t.io',     'x', 'pro',     50, 200),"      # 150 left
                "(3, 'studio@t.io',  'x', 'studio',  58, 9999999),"  # ∞ → cap 150
                "(4, 'burned@t.io',  'x', 'starter', 25, 20)"        # over limit → 0
            ))
        return engine

    def test_grandfathers_remaining_quota(self):
        engine = self._legacy_engine()
        _migrate_credits(engine)
        with engine.connect() as conn:
            rows = dict(conn.execute(text("SELECT id, credits FROM users")).fetchall())
        self.assertEqual(rows, {1: 1, 2: 150, 3: 150, 4: 0})

    def test_rerun_is_noop(self):
        engine = self._legacy_engine()
        _migrate_credits(engine)
        with engine.begin() as conn:
            conn.execute(text("UPDATE users SET credits = 7 WHERE id = 1"))
        _migrate_credits(engine)  # must not re-grant
        with engine.connect() as conn:
            val = conn.execute(text("SELECT credits FROM users WHERE id = 1")).scalar()
        self.assertEqual(val, 7)


if __name__ == "__main__":
    unittest.main(verbosity=2)
