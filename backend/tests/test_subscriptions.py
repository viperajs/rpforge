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
from models import (Base, CreditHold, CreditLedger, Generation, LaunchBonus, Lead, Purchase, StripeEvent,
                    Subscription, User, get_db, _migrate_subscriptions)
from subscriptions import SubHold
from test_credits import make_session, make_user, checkout_event
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)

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
        self.assertEqual(main._reserve_credits(self.db, user, 2).bucket, "paid")
        self.assertEqual(balance(self.db, user), (0, 0, 1))

    def test_carry_then_this_month_then_packs(self):
        user = make_user(self.db, credits=10)
        give_sub(self.db, user, fresh=5, carry=2)
        hold = main._reserve_credits(self.db, user, 1)
        self.assertEqual(hold.sub, SubHold(1, 0, 0))
        self.assertEqual(balance(self.db, user), (1, 5, 10))
        hold = main._reserve_credits(self.db, user, 4, tier="advanced")
        self.assertEqual(hold.sub, SubHold(1, 3, 0))
        self.assertEqual(balance(self.db, user), (0, 2, 10))
        hold = main._reserve_credits(self.db, user, 8, tier="pro")
        self.assertEqual(hold.sub, SubHold(0, 2, 6))
        self.assertEqual(balance(self.db, user), (0, 0, 4))
        # The bucket is empty: back on the paid-only path.
        self.assertEqual(main._reserve_credits(self.db, user, 1).bucket, "paid")
        self.assertEqual(balance(self.db, user), (0, 0, 3))

    def test_the_trial_still_pays_first_on_standard(self):
        user = make_user(self.db, credits=10, trial_credits=2,
                         trial_expires_at=datetime.utcnow() + timedelta(days=3))
        give_sub(self.db, user, fresh=5)
        self.assertEqual(main._reserve_credits(self.db, user, 1, tier="standard").bucket, "trial")
        self.assertEqual(balance(self.db, user), (0, 5, 10))
        # Not on a tier the trial can't pay for.
        self.assertEqual(main._reserve_credits(self.db, user, 4, tier="advanced").sub, SubHold(0, 4, 0))

    def test_expired_subscription_credits_are_not_spent(self):
        user = make_user(self.db, credits=1)
        give_sub(self.db, user, fresh=50, carry=10, expires=datetime.utcnow() - timedelta(seconds=1))
        self.assertEqual(main._reserve_credits(self.db, user, 1).bucket, "paid")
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


class LegacyGeneratorRefundTest(unittest.TestCase):
    """The untiered generators (lore, mission, npc, business, from-prompt,
    expand-prompt) hand their hold back too: a failure returns a subscription
    credit to the subscription bucket, never to pack credits that don't
    expire (that would launder expiring credits into permanent ones)."""

    def setUp(self):
        self.db, self.engine = make_session()
        self.user = make_user(self.db, credits=0, email_verified=True)
        give_sub(self.db, self.user, fresh=5, carry=1)
        self.client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: self.db
        main.app.dependency_overrides[main.require_verified] = lambda: self.user
        rate_limit.api_limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def test_every_untiered_generator_refunds_into_the_bucket_it_took(self):
        cases = [
            ("/generate/lore", "generate_gang_lore", {"name": "Ballas", "zone": "Grove", "style": "street", "tone": "dark"}),
            ("/generate/mission", "generate_mission", {"mission_type": "heist", "difficulty": "hard", "players": "4", "setting": "bank"}),
            ("/generate/npc", "generate_npc", {"role": "dealer", "personality": "calm", "backstory_depth": "short"}),
            ("/generate/business", "generate_business", {"business_type": "bar", "is_front": False}),
            ("/generate/from-prompt", "generate_from_prompt", {"prompt": "a gang story", "content_type": "lore", "length": "short"}),
            ("/generate/expand-prompt", "expand_script_prompt", {"idea": "a drug lab", "framework": "QBCore"}),
        ]
        for path, fn, body in cases:
            with self.subTest(path=path), patch(f"main.{fn}", side_effect=RuntimeError("model down")):
                r = self.client.post(path, json=body)
                self.assertEqual(r.status_code, 500, r.text)
                self.assertEqual(balance(self.db, self.user), (1, 5, 0), path)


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


# ─── Stripe payloads ──────────────────────────────────────────────────────────

def invoice_event(user_id, sub_ref, credits, amount, start, end, event_id="evt_inv_1", invoice_id="in_1",
                  sub_id="sub_1", reason="subscription_create", currency="eur", shape="dahlia",
                  created=None, event_type="invoice.paid", status="paid"):
    """invoice.paid as the account's API version (2026-03-25.dahlia) renders it,
    or as the library's (2024-04-10) — the webhook reads both."""
    meta = {"user_id": str(user_id), "sub_ref": sub_ref, "credits": str(credits)}
    inv = {
        "id": invoice_id, "object": "invoice", "status": status, "billing_reason": reason,
        "customer": "cus_1", "currency": currency, "subtotal": amount, "total": amount, "amount_paid": amount,
        "hosted_invoice_url": "https://invoice.stripe.com/i/test",
        "lines": {"data": [{"amount": amount, "period": {"start": ts(start), "end": ts(end)}}]},
        # A renewal invoice's own period is the month before — never what it pays for.
        "period_start": ts(start - timedelta(days=30)), "period_end": ts(start),
    }
    if shape == "dahlia":
        inv["parent"] = {"type": "subscription_details",
                         "subscription_details": {"subscription": sub_id, "metadata": meta}}
        inv["payments"] = {"data": [{"payment": {"type": "payment_intent", "payment_intent": "pi_" + invoice_id}}]}
    else:
        inv["subscription"] = sub_id
        inv["subscription_details"] = {"metadata": meta}
        inv["payment_intent"] = "pi_" + invoice_id
    return {"id": event_id, "type": event_type, "created": created or ts(datetime.utcnow()),
            "data": {"object": inv}}


def subscription_event(sub_ref, credits, amount, start, end, event_id="evt_sub_1", sub_id="sub_1",
                       status="active", cancel_at_period_end=False, created=None,
                       event_type="customer.subscription.updated", user_id=1):
    sub = {"id": sub_id, "object": "subscription", "status": status, "customer": "cus_1",
           "cancel_at_period_end": cancel_at_period_end, "cancel_at": None,
           "metadata": {"user_id": str(user_id), "sub_ref": sub_ref, "credits": str(credits)},
           "items": {"data": [{"id": "si_1", "price": {"unit_amount": amount},
                               "current_period_start": ts(start), "current_period_end": ts(end)}]}}
    return {"id": event_id, "type": event_type, "created": created or ts(datetime.utcnow()),
            "data": {"object": sub}}


def apply(db, event):
    return __import__("asyncio").run(main._apply_stripe_event(db, event))


def make_row(db, user, credits=20, status="pending", sub_id=None, **kw):
    amount = pricing.subscription_price_cents(credits)
    row = Subscription(id=kw.pop("id", f"ref{user.id}{credits}{status}"), user_id=user.id, status=status,
                       credits_per_month=credits, amount_cents=amount, currency="eur",
                       allowed_plans=json.dumps([[credits, amount]]), stripe_subscription_id=sub_id,
                       terms_version=TERMS_VERSION, refund_policy_version=REFUND_POLICY_VERSION,
                       consent_text="consent", accepted_at=datetime.utcnow(), **kw)
    db.add(row)
    db.commit()
    return row


class StripeStub:
    """Every stripe_handler call the endpoints make, faked and recorded."""

    def __init__(self):
        self.calls = []
        self.fail = set()
        self.perks = []          # (sub_ref, promo, full_rollover_months) of every checkout opened
        self.invoices = {}       # payment intent → the invoice it paid, as Stripe would answer

    def _rec(self, name, *args):
        self.calls.append((name,) + args)
        if name in self.fail:
            raise RuntimeError(f"stripe {name} down")

    def patches(self):
        stub = self

        def ensure_customer(email, user_id, existing):
            stub._rec("ensure_customer", email, user_id, existing)
            return existing or "cus_new"

        def create(customer, credits, amount, user_id, sub_ref, success, cancel, promo=None, full_rollover_months=0):
            stub._rec("create", customer, credits, amount, user_id, sub_ref)
            stub.perks.append((sub_ref, promo, full_rollover_months))
            return {"id": f"cs_{sub_ref}", "url": "https://checkout.stripe.com/c/test"}

        return [patch("stripe_handler.ensure_customer", side_effect=ensure_customer),
                patch("stripe_handler.create_subscription_checkout", side_effect=create),
                patch("stripe_handler.expire_checkout", side_effect=lambda sid: stub._rec("expire", sid) or True),
                patch("stripe_handler.schedule_plan_change",
                      side_effect=lambda sid, c, a: stub._rec("change", sid, c, a)),
                patch("stripe_handler.set_cancel_at_period_end",
                      side_effect=lambda sid, flag: stub._rec("cancel_at_period_end", sid, flag)),
                patch("stripe_handler.cancel_now", side_effect=lambda sid: stub._rec("cancel_now", sid)),
                patch("stripe_handler.payment_intent_invoice",
                      side_effect=lambda pi: stub._rec("invoice_of", pi) or stub.invoices.get(pi)),
                patch("stripe_handler.refund_invoice", side_effect=lambda iid: stub._rec("refund", iid) or "re_1"),
                patch("stripe_handler.delete_customer",
                      side_effect=lambda cid: stub._rec("delete_customer", cid) or True)]

    def names(self):
        return [c[0] for c in self.calls]


class ApiBase(unittest.TestCase):
    def setUp(self):
        self.db, self.engine = make_session()
        self.user = make_user(self.db, email="buyer@test.io")
        self.client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: self.db
        main.app.dependency_overrides[main.get_current_user] = lambda: self.user
        self.stripe = StripeStub()
        self._patches = self.stripe.patches() + [patch.dict(os.environ, {"APP_FRONTEND_URL": "https://example.com"})]
        for p in self._patches:
            p.start()
        self.old_limit = main.LAUNCH_BONUS_LIMIT
        main.LAUNCH_BONUS_LIMIT = 0
        rate_limit.api_limiter.reset()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        main.LAUNCH_BONUS_LIMIT = self.old_limit
        main.app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def checkout(self, credits=100, amount=None, **over):
        body = dict(credits=credits, amount=pricing.subscription_price_cents(credits) if amount is None else amount,
                    currency="eur", terms_accepted=True, terms_version=TERMS_VERSION,
                    refund_policy_version=REFUND_POLICY_VERSION,
                    success_url="https://example.com/pricing?subscribed=1&session_id={CHECKOUT_SESSION_ID}",
                    cancel_url="https://example.com/pricing")
        body.update(over)
        return self.client.post("/subscription/checkout", json=body)


# ─── Checkout ─────────────────────────────────────────────────────────────────

class CheckoutTest(ApiBase):
    def test_opens_checkout_at_the_server_price(self):
        r = self.checkout(100)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json(), {"checkout_url": "https://checkout.stripe.com/c/test"})
        row = self.db.query(Subscription).one()
        self.assertEqual((row.status, row.credits_per_month, row.amount_cents, row.currency),
                         ("pending", 100, 3200, "eur"))
        self.assertEqual(json.loads(row.allowed_plans), [[100, 3200]])
        self.assertEqual(row.stripe_checkout_session_id, f"cs_{row.id}")
        self.assertEqual(row.consent_text, main.SUBSCRIPTION_CONSENT_TEXT)
        self.assertEqual((row.terms_version, row.refund_policy_version), (TERMS_VERSION, REFUND_POLICY_VERSION))
        self.assertIn(("create", "cus_new", 100, 3200, self.user.id, row.id), self.stripe.calls)
        self.db.refresh(self.user)
        self.assertEqual(self.user.stripe_customer_id, "cus_new")

    def test_a_tampered_price_is_refused(self):
        for amount in (100, 3199, 3201, 0):
            r = self.checkout(100, amount=amount)
            self.assertEqual(r.status_code, 409, amount)
            self.assertEqual(r.json()["detail"]["error"], "price_changed")
        r = self.checkout(100, currency="usd")
        self.assertEqual(r.status_code, 409)
        self.assertNotIn("create", self.stripe.names())
        self.assertEqual(self.db.query(Subscription).count(), 0)

    def test_sizes_off_the_slider_are_refused(self):
        for credits in (10, 25, 510, 0):
            r = self.checkout(credits, amount=credits * 35)
            self.assertEqual(r.status_code, 400, credits)
        self.assertEqual(self.db.query(Subscription).count(), 0)

    def test_terms_and_return_urls(self):
        self.assertEqual(self.checkout(terms_accepted=False).status_code, 400)
        self.assertEqual(self.checkout(terms_version="2026-09-08").status_code, 409)
        self.assertEqual(self.checkout(success_url="https://evil.example/x").status_code, 400)
        self.assertEqual(self.db.query(Subscription).count(), 0)

    def test_one_live_plan_per_account(self):
        make_row(self.db, self.user, 50, status="active", sub_id="sub_live")
        r = self.checkout(100)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"]["error"], "subscription_exists")
        self.assertNotIn("create", self.stripe.names())

    def test_an_open_checkout_is_closed_before_a_new_one(self):
        self.assertEqual(self.checkout(100).status_code, 200)
        first = self.db.query(Subscription).one()
        self.assertEqual(self.checkout(200).status_code, 200)
        self.db.refresh(first)
        self.assertEqual(first.status, "expired")
        self.assertIn(("expire", first.stripe_checkout_session_id), self.stripe.calls)
        self.assertEqual(self.db.query(Subscription).filter(Subscription.status == "pending").count(), 1)

    def test_a_stripe_failure_is_a_500_and_leaves_no_open_row(self):
        self.stripe.fail.add("create")
        r = self.checkout(100)
        self.assertEqual(r.status_code, 500)
        self.assertEqual(self.db.query(Subscription).one().status, "expired")

    def test_checkout_status_is_the_buyers_own(self):
        self.checkout(100)
        row = self.db.query(Subscription).one()
        r = self.client.get(f"/subscription/checkout-status?session_id={row.stripe_checkout_session_id}")
        self.assertEqual(r.json(), {"status": "pending", "granted": False, "credits": 100, "bonus_credits": 0,
                                    "amount": 3200, "currency": "eur"})
        other = make_user(self.db, email="other@test.io")
        main.app.dependency_overrides[main.get_current_user] = lambda: other
        r = self.client.get(f"/subscription/checkout-status?session_id={row.stripe_checkout_session_id}")
        self.assertEqual(r.status_code, 404)


# ─── Account actions ──────────────────────────────────────────────────────────

class AccountActionsTest(ApiBase):
    def setUp(self):
        super().setUp()
        self.end = datetime.utcnow() + timedelta(days=20)
        self.row = make_row(self.db, self.user, 100, status="active", sub_id="sub_1",
                            current_period_end=self.end, first_paid_at=datetime.utcnow())
        give_sub(self.db, self.user, fresh=60, carry=5, plan=100, expires=self.end)

    def test_view(self):
        v = self.client.get("/subscription").json()
        self.assertEqual(v["subscription"]["status"], "active")
        self.assertEqual(v["subscription"]["renews_at"], self.end.isoformat())
        self.assertIsNone(v["subscription"]["ends_at"])
        self.assertEqual(v["credits"], {"this_month": 60, "carried": 5, "total": 65,
                                        "expires_at": self.end.isoformat(), "plan_credits": 100, "carry_cap": 50, "carry_pct": 50})

    def test_change_takes_effect_next_renewal(self):
        r = self.client.post("/subscription/change", json={"credits": 200, "amount": 6200, "currency": "eur"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn(("change", "sub_1", 200, 6200), self.stripe.calls)
        self.db.refresh(self.row)
        self.assertEqual((self.row.credits_per_month, self.row.amount_cents), (200, 6200))
        self.assertEqual(json.loads(self.row.allowed_plans), [[100, 3200], [200, 6200]])
        self.assertTrue(r.json()["subscription"]["changes_next_renewal"])
        self.assertEqual(r.json()["credits"]["this_month"], 60, "this month is untouched")

    def test_change_refusals(self):
        self.assertEqual(self.client.post("/subscription/change",
                                          json={"credits": 200, "amount": 100, "currency": "eur"}).status_code, 409)
        self.assertEqual(self.client.post("/subscription/change",
                                          json={"credits": 100, "amount": 3200, "currency": "eur"}).status_code, 409)
        self.assertEqual(self.client.post("/subscription/change",
                                          json={"credits": 15, "amount": 525, "currency": "eur"}).status_code, 400)
        self.assertNotIn("change", self.stripe.names())

    def test_a_failed_change_changes_nothing_but_the_lock(self):
        self.stripe.fail.add("change")
        r = self.client.post("/subscription/change", json={"credits": 200, "amount": 6200, "currency": "eur"})
        self.assertEqual(r.status_code, 502)
        self.db.refresh(self.row)
        self.assertEqual(self.row.credits_per_month, 100)

    def test_cancel_keeps_the_plan_until_the_period_ends_and_resume_undoes_it(self):
        r = self.client.post("/subscription/cancel")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn(("cancel_at_period_end", "sub_1", True), self.stripe.calls)
        sub = r.json()["subscription"]
        self.assertEqual((sub["renews_at"], sub["ends_at"]), (None, self.end.isoformat()))
        self.assertEqual(r.json()["credits"]["total"], 65, "credits last until the end")
        self.assertEqual(r.json()["credits"]["carry_cap"], 0, "nothing carries: it won't renew")
        self.assertEqual(self.client.post("/subscription/change",
                                          json={"credits": 200, "amount": 6200, "currency": "eur"}).status_code, 409)
        r = self.client.post("/subscription/resume")
        self.assertIn(("cancel_at_period_end", "sub_1", False), self.stripe.calls)
        self.assertEqual(r.json()["subscription"]["renews_at"], self.end.isoformat())

    def test_cancel_twice_calls_stripe_once(self):
        self.client.post("/subscription/cancel")
        self.client.post("/subscription/cancel")
        self.assertEqual(self.stripe.names().count("cancel_at_period_end"), 1)

    def test_nothing_to_act_on_for_another_account(self):
        other = make_user(self.db, email="other@test.io")
        main.app.dependency_overrides[main.get_current_user] = lambda: other
        self.assertEqual(self.client.post("/subscription/cancel").status_code, 404)
        self.assertEqual(self.client.post("/subscription/change",
                                          json={"credits": 200, "amount": 6200, "currency": "eur"}).status_code, 404)
        self.assertEqual(self.client.get("/subscription").json()["subscription"], None)
        self.assertEqual(self.stripe.calls, [])


# ─── Webhook ──────────────────────────────────────────────────────────────────

class WebhookTest(ApiBase):
    def setUp(self):
        super().setUp()
        self.start = datetime.utcnow().replace(microsecond=0) - timedelta(hours=1)
        self.end = self.start + timedelta(days=30)
        self.row = make_row(self.db, self.user, 100, status="pending", id="ref_A",
                            stripe_checkout_session_id="cs_ref_A")

    def first(self, **kw):
        return invoice_event(self.user.id, "ref_A", 100, 3200, self.start, self.end, **kw)

    def state(self):
        self.db.expire_all()
        u = self.db.query(User).filter(User.id == self.user.id).one()
        return (u.sub_carry_credits, u.sub_credits, u.sub_plan_credits, u.sub_expires_at, u.credits)

    def test_first_invoice_grants_the_month_until_it_ends(self):
        self.assertTrue(apply(self.db, self.first()))
        self.assertEqual(self.state(), (0, 100, 100, self.end, 0))
        p = self.db.query(Purchase).one()
        self.assertEqual((p.pack, p.credits_purchased, p.credits_granted, p.amount, p.payment_status,
                          p.stripe_invoice_id, p.stripe_payment_intent_id),
                         ("subscription", 100, 100, 3200, "paid", "in_1", "pi_in_1"))
        self.assertEqual(p.consent_text, "consent")
        self.db.refresh(self.row)
        self.assertEqual((self.row.status, self.row.stripe_subscription_id, self.row.current_period_end),
                         ("active", "sub_1", self.end))
        self.assertIsNotNone(self.row.first_paid_at)

    def test_the_library_api_version_reads_the_same(self):
        self.assertTrue(apply(self.db, self.first(shape="2024-04-10")))
        self.assertEqual(self.state(), (0, 100, 100, self.end, 0))
        self.assertEqual(self.db.query(Purchase).one().stripe_payment_intent_id, "pi_in_1")

    def test_a_replayed_event_grants_once(self):
        evt = self.first()
        self.assertTrue(apply(self.db, evt))
        self.db.query(User).filter(User.id == self.user.id).update({User.sub_credits: 40})
        self.db.commit()
        self.assertFalse(apply(self.db, evt))
        self.assertFalse(apply(self.db, json.loads(json.dumps(evt))))
        self.assertEqual(self.state()[1], 40)
        self.assertEqual(self.db.query(Purchase).count(), 1)

    def test_the_same_invoice_in_another_event_grants_once(self):
        self.assertTrue(apply(self.db, self.first()))
        self.assertFalse(apply(self.db, self.first(event_id="evt_other")))
        self.assertEqual(self.db.query(Purchase).count(), 1)
        self.assertEqual(self.state()[1], 100)

    def test_renewal_carries_over_once_at_most_half_the_plan(self):
        apply(self.db, self.first())
        self.db.query(User).filter(User.id == self.user.id).update({User.sub_credits: 70})  # 30 spent
        self.db.commit()
        second_end = self.end + timedelta(days=31)
        renewal = invoice_event(self.user.id, "ref_A", 100, 3200, self.end, second_end, event_id="evt_r1",
                                invoice_id="in_2", reason="subscription_cycle")
        with patch("main.datetime", wraps=datetime) as clock:
            clock.utcnow.return_value = self.end + timedelta(minutes=5)
            self.assertTrue(apply(self.db, renewal))
        self.assertEqual(self.state(), (50, 100, 100, second_end, 0), "70 unused → 50 carried (half of 100)")
        # Carried credits go first; next month carries this month's leftover only.
        self.db.query(User).filter(User.id == self.user.id).update({User.sub_carry_credits: 10, User.sub_credits: 80})
        self.db.commit()
        third_end = second_end + timedelta(days=30)
        renewal2 = invoice_event(self.user.id, "ref_A", 100, 3200, second_end, third_end, event_id="evt_r2",
                                 invoice_id="in_3", reason="subscription_cycle")
        with patch("main.datetime", wraps=datetime) as clock:
            clock.utcnow.return_value = second_end + timedelta(minutes=5)
            self.assertTrue(apply(self.db, renewal2))
        self.assertEqual(self.state()[:3], (50, 100, 100), "the old 10 carried expire; 80 unused → 50")

    def test_small_leftovers_carry_whole(self):
        apply(self.db, self.first())
        self.db.query(User).filter(User.id == self.user.id).update({User.sub_credits: 12})
        self.db.commit()
        renewal = invoice_event(self.user.id, "ref_A", 100, 3200, self.end, self.end + timedelta(days=30),
                                event_id="evt_r1", invoice_id="in_2", reason="subscription_cycle")
        with patch("main.datetime", wraps=datetime) as clock:
            clock.utcnow.return_value = self.end + timedelta(minutes=5)
            apply(self.db, renewal)
        self.assertEqual(self.state()[:2], (12, 100))

    def test_nothing_carries_across_a_gap(self):
        apply(self.db, self.first())
        later = self.end + timedelta(days=40)
        renewal = invoice_event(self.user.id, "ref_A", 100, 3200, later, later + timedelta(days=30),
                                event_id="evt_r1", invoice_id="in_2", reason="subscription_cycle")
        with patch("main.datetime", wraps=datetime) as clock:
            clock.utcnow.return_value = later + timedelta(minutes=5)
            apply(self.db, renewal)
        self.assertEqual(self.state()[:2], (0, 100))

    def test_a_plan_change_grants_the_new_size_at_renewal(self):
        apply(self.db, self.first())
        self.row.allowed_plans = json.dumps([[100, 3200], [200, 6200]])
        self.db.commit()
        renewal = invoice_event(self.user.id, "ref_A", 200, 6200, self.end, self.end + timedelta(days=30),
                                event_id="evt_r1", invoice_id="in_2", reason="subscription_cycle")
        with patch("main.datetime", wraps=datetime) as clock:
            clock.utcnow.return_value = self.end + timedelta(minutes=5)
            self.assertTrue(apply(self.db, renewal))
        self.assertEqual(self.state()[:3], (50, 200, 200), "carry capped by the 100 plan that granted it")

    def test_a_change_during_the_renewal_draft_grants_what_was_paid(self):
        """Stripe holds a renewal as a draft for about an hour: a plan change
        then can leave the new size in the metadata and the old price on the
        line. The invoice grants what it charged for."""
        apply(self.db, self.first())
        self.row.allowed_plans = json.dumps([[100, 3200], [200, 6200]])
        self.db.commit()
        renewal = invoice_event(self.user.id, "ref_A", 200, 3200, self.end, self.end + timedelta(days=30),
                                event_id="evt_r1", invoice_id="in_2", reason="subscription_cycle")
        with patch("main.datetime", wraps=datetime) as clock:
            clock.utcnow.return_value = self.end + timedelta(minutes=5)
            self.assertTrue(apply(self.db, renewal))
        self.assertEqual(self.state()[1:3], (100, 100), "the 100 that €32.00 pays for")
        odd = invoice_event(self.user.id, "ref_A", 200, 4100, self.end, self.end + timedelta(days=30),
                            event_id="evt_r2", invoice_id="in_3", reason="subscription_cycle")
        with self.assertRaises(RuntimeError):
            apply(self.db, odd)

    def test_an_invoice_for_a_deleted_account_is_refunded_once(self):
        evt = invoice_event(987654, "ref_gone", 100, 3200, self.start, self.end, event_id="evt_gone",
                            invoice_id="in_gone", sub_id="sub_gone")
        self.assertFalse(apply(self.db, evt))
        self.assertIn(("cancel_now", "sub_gone"), self.stripe.calls)
        self.assertIn(("refund", "in_gone"), self.stripe.calls)
        self.assertFalse(apply(self.db, evt))
        self.assertEqual(self.stripe.names().count("refund"), 1, "a replay refunds nothing more")

    def test_a_price_or_plan_this_server_never_set_is_refused(self):
        for kw in ({"amount": 100}, {"credits": 500, "amount": 15000}, {"currency": "usd"}):
            args = {"credits": 100, "amount": 3200, **kw}
            evt = invoice_event(self.user.id, "ref_A", args.pop("credits"), args.pop("amount"),
                                self.start, self.end, event_id=f"evt_{len(kw)}{kw}", **args)
            with self.assertRaises(RuntimeError):
                apply(self.db, evt)
            self.db.rollback()
        self.assertEqual(self.state()[1], 0)
        self.assertEqual(self.db.query(Purchase).count(), 0)

    def test_metadata_naming_another_user_is_refused(self):
        other = make_user(self.db, email="x@test.io")
        evt = invoice_event(other.id, "ref_A", 100, 3200, self.start, self.end)
        with self.assertRaises(RuntimeError):
            apply(self.db, evt)

    def test_invoices_that_are_not_ours(self):
        evt = self.first()
        del evt["data"]["object"]["parent"]["subscription_details"]["metadata"]["sub_ref"]
        self.assertFalse(apply(self.db, evt))
        with self.assertRaises(RuntimeError):
            apply(self.db, invoice_event(self.user.id, "ref_missing", 100, 3200, self.start, self.end))
        self.assertFalse(apply(self.db, self.first(status="open")))

    def test_a_paid_past_period_or_a_proration_grants_nothing(self):
        old = self.start - timedelta(days=60)
        self.assertFalse(apply(self.db, invoice_event(self.user.id, "ref_A", 100, 3200, old, old + timedelta(days=30))))
        self.assertFalse(apply(self.db, self.first(event_id="evt_p", invoice_id="in_p", reason="subscription_update")))
        self.assertEqual(self.state()[1], 0)
        self.assertEqual([(p.payment_status, p.credits_granted) for p in self.db.query(Purchase).all()],
                         [("paid", 0), ("paid", 0)])

    def test_failed_payment_then_paid(self):
        apply(self.db, self.first())
        failed = invoice_event(self.user.id, "ref_A", 100, 3200, self.end, self.end + timedelta(days=30),
                               event_id="evt_f", invoice_id="in_2", reason="subscription_cycle",
                               event_type="invoice.payment_failed", status="open")
        self.assertTrue(apply(self.db, failed))
        self.db.refresh(self.row)
        self.assertEqual((self.row.status, self.row.invoice_url), ("past_due", "https://invoice.stripe.com/i/test"))
        v = self.client.get("/subscription").json()["subscription"]
        self.assertEqual((v["payment_failed"], v["invoice_url"]), (True, "https://invoice.stripe.com/i/test"))
        paid = invoice_event(self.user.id, "ref_A", 100, 3200, self.end, self.end + timedelta(days=30),
                             event_id="evt_ok", invoice_id="in_2", reason="subscription_cycle")
        with patch("main.datetime", wraps=datetime) as clock:
            clock.utcnow.return_value = self.end + timedelta(days=3)
            self.assertTrue(apply(self.db, paid))
        self.db.refresh(self.row)
        self.assertEqual((self.row.status, self.row.payment_failed_at, self.row.invoice_url), ("active", None, None))

    def test_subscription_events_sync_and_older_ones_are_ignored(self):
        apply(self.db, self.first())
        now = ts(datetime.utcnow())
        newer = subscription_event("ref_A", 100, 3200, self.start, self.end, event_id="evt_s2",
                                   cancel_at_period_end=True, created=now + 10)
        older = subscription_event("ref_A", 100, 3200, self.start, self.end, event_id="evt_s1",
                                   cancel_at_period_end=False, created=now + 5)
        self.assertTrue(apply(self.db, newer))
        self.assertFalse(apply(self.db, older))
        self.db.refresh(self.row)
        self.assertTrue(self.row.cancel_at_period_end)

    def test_deleted_ends_renewals_and_the_credits_last_until_the_period_ends(self):
        apply(self.db, self.first())
        self.assertTrue(apply(self.db, subscription_event("ref_A", 100, 3200, self.start, self.end, event_id="evt_d",
                                                          status="canceled", event_type="customer.subscription.deleted")))
        self.db.refresh(self.row)
        self.assertEqual(self.row.status, "canceled")
        self.assertEqual(main._reserve_credits(self.db, self.user, 1).sub, SubHold(0, 1, 0))
        v = self.client.get("/subscription").json()
        self.assertEqual((v["subscription"]["status"], v["subscription"]["renews_at"]), ("canceled", None))
        give_sub(self.db, self.user, fresh=99, plan=100, expires=datetime.utcnow() - timedelta(seconds=1))
        self.assertEqual(self.client.get("/subscription").json()["credits"]["total"], 0)

    def test_checkout_events_link_the_ids(self):
        done = {"id": "evt_cs", "type": "checkout.session.completed", "data": {"object": {
            "id": "cs_ref_A", "mode": "subscription", "subscription": "sub_1", "customer": "cus_1",
            "payment_status": "paid", "metadata": {"user_id": str(self.user.id), "sub_ref": "ref_A", "credits": "100"}}}}
        self.assertTrue(apply(self.db, done))
        self.db.refresh(self.row)
        self.assertEqual((self.row.status, self.row.stripe_subscription_id, self.row.stripe_customer_id),
                         ("incomplete", "sub_1", "cus_1"))
        self.assertEqual(self.state()[1], 0, "credits come with the invoice only")
        other = make_row(self.db, self.user, 20, status="pending", id="ref_B")
        expired = {"id": "evt_cx", "type": "checkout.session.expired", "data": {"object": {
            "id": "cs_ref_B", "mode": "subscription", "metadata": {"sub_ref": "ref_B"}}}}
        self.assertTrue(apply(self.db, expired))
        self.db.refresh(other)
        self.assertEqual(other.status, "expired")

    def test_a_second_plan_paid_from_another_tab_is_refunded_not_granted(self):
        apply(self.db, self.first())
        second = make_row(self.db, self.user, 50, status="expired", id="ref_B")
        dup = invoice_event(self.user.id, "ref_B", 50, 1600, self.start, self.end, event_id="evt_dup",
                            invoice_id="in_dup", sub_id="sub_2")
        self.assertFalse(apply(self.db, dup))
        self.assertIn(("cancel_now", "sub_2"), self.stripe.calls)
        self.assertIn(("refund", "in_dup"), self.stripe.calls)
        self.db.refresh(second)
        self.assertEqual(second.status, "canceled")
        self.assertEqual(self.state()[1], 100, "only the first plan's credits")
        self.assertEqual(self.db.query(Purchase).filter(Purchase.stripe_invoice_id == "in_dup").one().payment_status,
                         "refunded")

    def test_if_the_refund_fails_the_event_is_retried(self):
        apply(self.db, self.first())
        make_row(self.db, self.user, 50, status="pending", id="ref_B")
        self.stripe.fail.add("refund")
        dup = invoice_event(self.user.id, "ref_B", 50, 1600, self.start, self.end, event_id="evt_dup",
                            invoice_id="in_dup", sub_id="sub_2")
        with self.assertRaises(RuntimeError):
            apply(self.db, dup)
        self.db.rollback()
        self.assertFalse(main._seen(self.db, "evt_dup"))
        self.stripe.fail.clear()
        self.assertFalse(apply(self.db, dup))
        self.assertTrue(main._seen(self.db, "evt_dup"))

    def test_a_paid_invoice_marks_the_lead_paid(self):
        self.db.add(Lead(email="buyer@test.io", status="subscribed", emails_sent=1))
        self.db.commit()
        apply(self.db, self.first())
        self.assertIsNotNone(self.db.query(Lead).one().paid_at)


class SignedWebhookTest(ApiBase):
    """Through /stripe/webhook with a real signature, as Stripe sends it."""
    SECRET = "whsec_sub_test"

    def setUp(self):
        super().setUp()
        self._env = patch.dict(os.environ, {"STRIPE_WEBHOOK_SECRET": self.SECRET})
        self._env.start()
        start = datetime.utcnow().replace(microsecond=0)
        self.evt = invoice_event(self.user.id, "ref_A", 20, 700, start, start + timedelta(days=30))
        make_row(self.db, self.user, 20, id="ref_A")

    def tearDown(self):
        self._env.stop()
        super().tearDown()

    def post(self, payload: bytes, secret=None):
        import hashlib, hmac, time
        t = int(time.time())
        sig = hmac.new((secret or self.SECRET).encode(), f"{t}.".encode() + payload, hashlib.sha256).hexdigest()
        return self.client.post("/stripe/webhook", content=payload,
                                headers={"stripe-signature": f"t={t},v1={sig}", "content-type": "application/json"})

    def test_signed_invoice_grants_once(self):
        payload = json.dumps(self.evt).encode()
        self.assertEqual(self.post(payload).status_code, 200)
        self.assertEqual(self.post(payload).status_code, 200)
        self.db.expire_all()
        self.assertEqual(self.db.query(User).filter(User.id == self.user.id).one().sub_credits, 20)
        self.assertEqual(self.db.query(Purchase).count(), 1)

    def test_bad_signature_grants_nothing(self):
        self.assertEqual(self.post(json.dumps(self.evt).encode(), secret="whsec_wrong").status_code, 400)
        self.db.expire_all()
        self.assertEqual(self.db.query(User).filter(User.id == self.user.id).one().sub_credits, 0)


# ─── A plan invoice refunded or disputed ──────────────────────────────────────

class PlanReversalTest(ApiBase):
    """A refunded or disputed plan invoice (security review 2026-11-18,
    finding 5): until then it was only marked, and up to 500 credits — and the
    new-buyer bonus that came with it — stayed spendable until the period
    ended. A reversed invoice of the CURRENT period strips what is left of
    that period's credits; only a dispute also ends the plan."""

    def setUp(self):
        super().setUp()
        self.start = datetime.utcnow().replace(microsecond=0) - timedelta(hours=1)
        self.end = self.start + timedelta(days=30)
        self.row = make_row(self.db, self.user, 100, status="pending", id="ref_A",
                            stripe_checkout_session_id="cs_ref_A")

    def pay(self, **kw):
        self.assertTrue(apply(self.db, invoice_event(self.user.id, "ref_A", 100, 3200, self.start, self.end, **kw)))

    def renew(self):
        """The second month, paid at its start: in_2 is the current period's invoice from here on."""
        self.second_end = self.end + timedelta(days=30)
        event = invoice_event(self.user.id, "ref_A", 100, 3200, self.end, self.second_end, event_id="evt_r1",
                              invoice_id="in_2", reason="subscription_cycle")
        with patch("main.datetime", wraps=datetime) as clock:
            clock.utcnow.return_value = self.end + timedelta(minutes=5)
            self.assertTrue(apply(self.db, event))

    def refund(self, pi="pi_in_1", event_id="evt_refund", refunded=True, **extra):
        return {"id": event_id, "type": "charge.refunded", "data": {"object": {
            "id": "ch_1", "payment_intent": pi, "refunded": refunded, "amount": 3200,
            "amount_refunded": 3200 if refunded else 500, **extra}}}

    def dispute(self, pi="pi_in_1", event_id="evt_dispute"):
        return {"id": event_id, "type": "charge.dispute.created", "data": {"object": {
            "id": "dp_1", "charge": "ch_1", "payment_intent": pi, "amount": 3200}}}

    def left(self, carry=None, fresh=None, credits=None):
        """Set (when given) and read (carried, this month's, pack credits)."""
        changes = {col: v for col, v in ((User.sub_carry_credits, carry), (User.sub_credits, fresh),
                                         (User.credits, credits)) if v is not None}
        if changes:
            self.db.query(User).filter(User.id == self.user.id).update(changes)
            self.db.commit()
        return balance(self.db, self.user)

    def purchase(self, invoice="in_1"):
        self.db.expire_all()
        return self.db.query(Purchase).filter(Purchase.stripe_invoice_id == invoice).one()

    def ledger(self):
        return [(r.delta, r.reason) for r in self.db.query(CreditLedger).order_by(CreditLedger.id)]

    def plan(self):
        self.db.refresh(self.row)
        return self.row

    def test_a_refund_of_this_periods_invoice_strips_what_is_left_of_it(self):
        self.pay()
        self.left(carry=5, fresh=70, credits=4)          # 30 spent; 4 pack credits of the user's own
        self.assertTrue(apply(self.db, self.refund()))
        self.assertEqual(self.left(), (0, 0, 4))         # the period's credits are gone, the pack's are not
        self.assertEqual(self.purchase().payment_status, "refunded")
        self.assertEqual(self.ledger(), [(-75, main.REFUND_REASON)])
        self.assertEqual(main._spendable(self.db.get(User, self.user.id)), 4)
        # A refund leaves the plan itself to Stripe: nothing is cancelled here.
        self.assertEqual(self.plan().status, "active")
        self.assertNotIn("cancel_now", self.stripe.names())
        self.assertNotIn("invoice_of", self.stripe.names())   # found by its payment intent

    def test_the_new_buyer_bonus_that_came_with_the_invoice_goes_back_too(self):
        main.LAUNCH_BONUS_LIMIT = 10
        self.pay()
        self.assertEqual((self.left(), self.purchase().bonus_credits), ((0, 100, 3), 3))
        self.left(credits=2)                              # one of the three bonus credits is spent
        self.assertTrue(apply(self.db, self.refund()))
        self.assertEqual(self.left(), (0, 0, 0))          # what is left of it, never below zero
        self.assertEqual(sorted(self.ledger()), [(-100, main.REFUND_REASON), (-2, main.REFUND_REASON)])

    def test_an_older_invoice_leaves_this_months_credits_alone(self):
        self.pay()
        self.renew()
        before = self.left()
        self.assertEqual(before[1], 100)
        with patch("main.datetime", wraps=datetime) as clock:
            clock.utcnow.return_value = self.end + timedelta(days=1)
            self.assertTrue(apply(self.db, self.refund()))      # last month's invoice
        self.assertEqual(self.left(), before)
        self.assertEqual((self.purchase("in_1").payment_status, self.purchase("in_2").payment_status),
                         ("refunded", "paid"))
        self.assertEqual(self.ledger(), [])
        # This month's own invoice still strips.
        with patch("main.datetime", wraps=datetime) as clock:
            clock.utcnow.return_value = self.end + timedelta(days=1)
            self.assertTrue(apply(self.db, self.refund(pi="pi_in_2", event_id="evt_refund_2")))
        self.assertEqual(self.left()[:2], (0, 0))

    def test_a_period_that_is_over_has_nothing_to_strip(self):
        self.pay()
        with patch("main.datetime", wraps=datetime) as clock:
            clock.utcnow.return_value = self.end + timedelta(days=2)
            self.assertTrue(apply(self.db, self.refund()))
        self.assertEqual(self.left(), (0, 100, 0))        # expired credits, ignored everywhere already
        self.assertEqual(self.ledger(), [])
        self.assertEqual(self.purchase().payment_status, "refunded")

    def test_the_same_event_twice_changes_things_once(self):
        self.pay()
        event = self.refund()
        self.assertTrue(apply(self.db, event))
        self.left(fresh=9)                                 # as if a renewal had granted since
        self.assertFalse(apply(self.db, event))                               # Stripe's retry
        self.assertFalse(apply(self.db, self.refund(event_id="evt_refund_b")))   # another event, same payment
        self.assertFalse(apply(self.db, self.dispute()))                      # a dispute after the refund
        self.assertEqual(self.left(), (0, 9, 0))
        self.assertEqual(self.ledger(), [(-100, main.REFUND_REASON)])
        self.assertNotIn("cancel_now", self.stripe.names())

    def test_a_partial_refund_changes_nothing(self):
        self.pay()
        self.assertFalse(apply(self.db, self.refund(refunded=False)))
        self.assertEqual((self.left(), self.purchase().payment_status), ((0, 100, 0), "paid"))

    def test_a_dispute_also_cancels_the_plan_and_ends_the_perk(self):
        self.pay()
        self.row.full_rollover_months_left = 3
        self.db.commit()
        self.left(fresh=40)
        self.assertTrue(apply(self.db, self.dispute()))
        self.assertEqual(self.left(), (0, 0, 0))
        self.assertEqual(self.purchase().payment_status, "disputed")
        self.assertEqual(self.ledger(), [(-40, main.DISPUTE_REASON)])
        self.assertIn(("cancel_now", "sub_1"), self.stripe.calls)
        plan = self.plan()
        self.assertEqual((plan.status, plan.full_rollover_months_left), ("canceled", 0))
        self.assertIsNotNone(plan.canceled_at)

    def test_a_dispute_of_an_older_invoice_ends_the_plan_and_keeps_the_paid_month(self):
        self.pay()
        self.renew()
        before = self.left()
        with patch("main.datetime", wraps=datetime) as clock:
            clock.utcnow.return_value = self.end + timedelta(days=1)
            self.assertTrue(apply(self.db, self.dispute()))
        self.assertEqual((self.left(), before[1]), (before, 100))
        self.assertIn(("cancel_now", "sub_1"), self.stripe.calls)
        self.assertEqual(self.plan().status, "canceled")

    def test_stripe_failing_to_cancel_never_blocks_the_dispute(self):
        self.pay()
        self.row.full_rollover_months_left = 3
        self.db.commit()
        self.stripe.fail.add("cancel_now")
        with self.assertLogs("rpforge", "ERROR") as logs:
            self.assertTrue(apply(self.db, self.dispute()))
        self.assertTrue(any("sub_1" in line for line in logs.output), logs.output)
        self.assertEqual(self.left(), (0, 0, 0))
        self.assertEqual(self.purchase().payment_status, "disputed")
        plan = self.plan()
        self.assertEqual((plan.status, plan.full_rollover_months_left), ("active", 0))   # Stripe still has it

    def test_an_invoice_stored_without_its_payment_intent_is_found_by_the_invoice(self):
        # invoice.paid in the account's API version names its payment intent
        # only when the payload carries `payments`, which Stripe includes on
        # request; without it the Purchase has none, and a reversal that
        # looked it up by payment intent alone found nothing.
        event = invoice_event(self.user.id, "ref_A", 100, 3200, self.start, self.end)
        del event["data"]["object"]["payments"]
        self.assertTrue(apply(self.db, event))
        self.assertIsNone(self.purchase().stripe_payment_intent_id)

        # The charge names its invoice (the library's API version): no call to Stripe.
        self.assertTrue(apply(self.db, self.refund(pi="pi_live", invoice="in_1")))
        self.assertEqual((self.left(), self.purchase().payment_status), ((0, 0, 0), "refunded"))
        self.assertNotIn("invoice_of", self.stripe.names())

    def test_a_dispute_names_no_invoice_so_stripe_is_asked_which_one_it_paid(self):
        event = invoice_event(self.user.id, "ref_A", 100, 3200, self.start, self.end)
        del event["data"]["object"]["payments"]
        self.assertTrue(apply(self.db, event))
        self.stripe.invoices["pi_live"] = "in_1"
        self.assertTrue(apply(self.db, self.dispute(pi="pi_live")))
        self.assertIn(("invoice_of", "pi_live"), self.stripe.calls)
        self.assertEqual((self.left(), self.purchase().payment_status), ((0, 0, 0), "disputed"))
        self.assertEqual(self.purchase().stripe_payment_intent_id, "pi_live")   # learned for next time

    def test_a_payment_that_is_not_ours_changes_nothing(self):
        self.pay()
        self.assertFalse(apply(self.db, self.refund(pi="pi_someone_else")))
        self.assertIn(("invoice_of", "pi_someone_else"), self.stripe.calls)
        self.assertEqual((self.left(), self.purchase().payment_status), ((0, 100, 0), "paid"))

    def test_if_stripe_cannot_say_which_invoice_the_event_is_retried(self):
        self.pay()
        self.stripe.fail.add("invoice_of")
        with self.assertRaises(RuntimeError):
            apply(self.db, self.dispute(pi="pi_unknown"))
        self.assertEqual(self.db.query(StripeEvent).filter(StripeEvent.id == "evt_dispute").count(), 0)

    def test_credits_a_running_build_holds_at_that_moment(self):
        # What happens, stated: a hold is credits already taken out of the
        # bucket, so the strip does not see them. A build that is delivered
        # keeps its hold — those credits were spent before the reversal. A
        # build that fails gives its hold back to the bucket it came from, so
        # at most one run's price returns after the strip, until the period ends.
        self.pay()
        user = self.db.get(User, self.user.id)
        delivered = main._reserve_credits(self.db, user, 8, tier="pro")
        failed = main._reserve_credits(self.db, user, 8, tier="pro")
        self.assertEqual(self.left(), (0, 84, 0))
        self.assertTrue(apply(self.db, self.refund()))
        self.assertEqual(self.left(), (0, 0, 0))
        self.assertEqual(self.ledger(), [(-84, main.REFUND_REASON)])

        gen = main._save_generation(self.db, user, "script", {}, {"files": [1]}, credits_cost=8, trial=delivered)
        self.assertEqual((gen.credits_charged, self.left()), (8, (0, 0, 0)))
        main._save_generation(self.db, user, "script", {}, None, credits_cost=8, trial=failed)
        self.assertEqual(self.left(), (0, 8, 0))
        self.assertEqual(sorted(h.status for h in self.db.query(CreditHold)), ["kept", "released"])


# ─── New-buyer bonus ──────────────────────────────────────────────────────────

class NewBuyerBonusTest(ApiBase):
    def setUp(self):
        super().setUp()
        main.LAUNCH_BONUS_LIMIT, main.LAUNCH_BONUS_CREDITS = 10, 3
        self.start = datetime.utcnow().replace(microsecond=0) - timedelta(hours=1)

    def tearDown(self):
        main.LAUNCH_BONUS_CREDITS = 3
        super().tearDown()

    def subscribe(self, user, n=0):
        make_row(self.db, user, 20, id=f"ref{user.id}")
        return apply(self.db, invoice_event(user.id, f"ref{user.id}", 20, 700, self.start,
                                            self.start + timedelta(days=30), event_id=f"evt_s{user.id}_{n}",
                                            invoice_id=f"in_{user.id}_{n}", sub_id=f"sub_{user.id}"))

    def buy_pack(self, user, n=0):
        return main._apply_credit_purchase(self.db, checkout_event(user.id, 10, event_id=f"evt_p{user.id}_{n}"))

    def credits(self, user):
        self.db.expire_all()
        u = self.db.query(User).filter(User.id == user.id).one()
        return (u.credits, u.sub_credits)

    def test_a_first_subscription_payment_gets_the_bonus_as_pack_credits(self):
        self.subscribe(self.user)
        self.assertEqual(self.credits(self.user), (3, 20), "the bonus never expires")
        p = self.db.query(Purchase).one()
        self.assertEqual((p.credits_granted, p.bonus_credits), (23, 3))
        row = self.db.query(Subscription).one()
        self.assertEqual(row.first_bonus_credits, 3)
        r = self.client.get(f"/subscription/checkout-status?session_id=x")
        self.assertEqual(r.status_code, 404)

    def test_once_across_packs_and_subscriptions(self):
        self.buy_pack(self.user)
        self.subscribe(self.user)
        self.assertEqual(self.credits(self.user), (13, 20))
        self.assertEqual(self.db.query(LaunchBonus).count(), 1)

    def test_a_customer_who_paid_before_is_not_a_new_buyer(self):
        main.LAUNCH_BONUS_LIMIT = 0
        self.buy_pack(self.user, 1)
        main.LAUNCH_BONUS_LIMIT = 10
        self.subscribe(self.user)
        self.assertEqual(self.credits(self.user), (10, 20))
        self.assertEqual(self.db.query(LaunchBonus).count(), 0)

    def test_buyers_one_to_ten_get_it_eleven_does_not(self):
        buyers = [make_user(self.db, email=f"b{i}@test.io") for i in range(11)]
        for i, u in enumerate(buyers):
            (self.subscribe if i % 2 else self.buy_pack)(u)
        got = [self.credits(u)[0] - (0 if i % 2 else 10) for i, u in enumerate(buyers)]
        self.assertEqual(got, [3] * 10 + [0])
        self.assertEqual(sorted(b.slot for b in self.db.query(LaunchBonus).all()), list(range(1, 11)))
        self.assertFalse(self.client.get("/credits/launch-bonus").json()["active"])


class BonusRaceTest(unittest.TestCase):
    """Real threads on a file SQLite: webhooks of five new buyers race for the
    last free slot; exactly one gets it."""

    def test_the_last_slot_goes_to_one_buyer(self):
        old = main.LAUNCH_BONUS_LIMIT, main.LAUNCH_BONUS_CREDITS
        main.LAUNCH_BONUS_LIMIT, main.LAUNCH_BONUS_CREDITS = 10, 3
        try:
            with tempfile.TemporaryDirectory() as tmp:
                engine = create_engine(f"sqlite:///{tmp}/bonus.db",
                                       connect_args={"check_same_thread": False, "timeout": 30})
                Base.metadata.create_all(engine)
                Session = sessionmaker(bind=engine)
                db = Session()
                for i in range(9):
                    db.add(LaunchBonus(user_id=1000 + i, credits=3, slot=i + 1))
                users = [make_user(db, email=f"r{i}@test.io").id for i in range(5)]
                db.commit()
                db.close()
                barrier = threading.Barrier(5)

                def buy(uid):
                    s = Session()
                    try:
                        barrier.wait()
                        main._apply_credit_purchase(s, checkout_event(uid, 10, event_id=f"evt_race_{uid}"))
                    finally:
                        s.close()

                threads = [threading.Thread(target=buy, args=(u,)) for u in users]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
                db = Session()
                self.assertEqual(db.query(LaunchBonus).count(), 10)
                credits = sorted(db.query(User.credits).filter(User.id.in_(users)).all())
                self.assertEqual([c for (c,) in credits], [10, 10, 10, 10, 13])
                db.close()
                engine.dispose()
        finally:
            main.LAUNCH_BONUS_LIMIT, main.LAUNCH_BONUS_CREDITS = old


# ─── Account deletion ─────────────────────────────────────────────────────────

class DeleteUserTest(ApiBase):
    def setUp(self):
        super().setUp()
        from admin_session import trust_admin_session
        self.admin = make_user(self.db, email="admin@test.io", is_admin=True)
        main.app.dependency_overrides[main.get_current_user] = lambda: self.admin
        trust_admin_session(main)
        make_row(self.db, self.user, 100, status="active", sub_id="sub_live", id="ref_live")
        self.db.add(Lead(email="buyer@test.io", status="subscribed", user_id=self.user.id, emails_sent=1))
        self.db.commit()

    def test_cancels_the_stripe_subscription_before_deleting(self):
        r = self.client.delete(f"/admin/users/{self.user.id}")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn(("cancel_now", "sub_live"), self.stripe.calls)
        self.assertEqual(self.db.query(Subscription).count(), 0)
        self.assertEqual(self.db.query(Lead).count(), 0)

    def test_an_open_checkout_is_closed_too(self):
        make_row(self.db, self.user, 20, status="pending", id="ref_open", stripe_checkout_session_id="cs_open")
        r = self.client.delete(f"/admin/users/{self.user.id}")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn(("expire", "cs_open"), self.stripe.calls)

    def test_nothing_is_deleted_when_stripe_cant_cancel(self):
        self.stripe.fail.add("cancel_now")
        r = self.client.delete(f"/admin/users/{self.user.id}")
        self.assertEqual(r.status_code, 502)
        self.assertIsNotNone(self.db.query(User).filter(User.id == self.user.id).first())
        self.assertEqual(self.db.query(Subscription).count(), 1)
        self.assertNotIn("delete_customer", self.stripe.names())

    def pack_checkout(self, session_id, status="pending", age=timedelta(minutes=5), user=None):
        self.db.add(Purchase(id=f"p_{session_id}", user_id=(user or self.user).id, stripe_session_id=session_id,
                             pack="starter", credits_purchased=10, amount=499, currency="eur",
                             payment_status=status, created_at=datetime.utcnow() - age))
        self.db.commit()

    def test_an_open_pack_checkout_is_closed_too(self):
        # A pack's checkout stayed open for the rest of its 24 hours: paid
        # then, it charged a card for an account that no longer exists
        # (2026-11-18; a ban already closed them).
        self.pack_checkout("cs_pack_open")
        self.pack_checkout("cs_pack_paid", status="paid")
        self.pack_checkout("cs_pack_old", age=timedelta(days=2))          # Stripe closed it a day ago
        self.pack_checkout("cs_someone_elses", user=self.admin)
        r = self.client.delete(f"/admin/users/{self.user.id}")
        self.assertEqual(r.status_code, 200, r.text)
        closed = [c[1] for c in self.stripe.calls if c[0] == "expire"]
        self.assertEqual(closed, ["cs_pack_open"])
        self.assertEqual(self.db.query(Purchase).count(), 4)             # the payment record stays

    def test_the_stripe_customer_goes_after_the_plan_is_cancelled(self):
        self.user.stripe_customer_id = "cus_live"
        self.db.query(Subscription).filter(Subscription.id == "ref_live").update({Subscription.stripe_customer_id: "cus_live"})
        make_row(self.db, self.user, 20, status="canceled", sub_id="sub_old", id="ref_old", stripe_customer_id="cus_old")
        self.db.commit()
        r = self.client.delete(f"/admin/users/{self.user.id}")
        self.assertEqual(r.status_code, 200, r.text)
        names = self.stripe.names()
        self.assertLess(names.index("cancel_now"), names.index("delete_customer"))
        self.assertEqual(sorted(c[1] for c in self.stripe.calls if c[0] == "delete_customer"), ["cus_live", "cus_old"])

    def test_stripe_refusing_those_never_stops_the_deletion(self):
        self.user.stripe_customer_id = "cus_live"
        self.db.commit()
        self.pack_checkout("cs_pack_open")
        self.stripe.fail.update({"delete_customer", "expire"})
        with self.assertLogs("rpforge", "ERROR") as logs:
            r = self.client.delete(f"/admin/users/{self.user.id}")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIsNone(self.db.query(User).filter(User.id == self.user.id).first())
        said = "\n".join(logs.output)
        self.assertIn("cus_live", said)
        self.assertIn("cs_pack_open", said)

    def test_an_account_without_a_stripe_customer_asks_stripe_nothing_about_one(self):
        r = self.client.delete(f"/admin/users/{self.user.id}")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertNotIn("delete_customer", self.stripe.names())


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
