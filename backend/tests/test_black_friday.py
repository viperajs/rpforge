"""Black Friday 2026 (pricing.BLACK_FRIDAY_*): bonus credits on the one-time
packs at the same prices, off by default, inside one server-decided window;
the checkout locks the bonus in the session's metadata and the webhook grants
it once; the cost floor holds with every bonus; the subscription is untouched."""
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

import main
import models
import pricing
from pricing import BLACK_FRIDAY_BONUS, COST_FLOOR_PER_CREDIT, CREDIT_PACKS
from legal import TERMS_VERSION, REFUND_POLICY_VERSION
from models import Base, Purchase, StripeEvent, get_db
import lifecycle_emails
import subscriptions
from models import Subscription
from admin_session import trust_admin_session
from test_credits import checkout_event, make_session, make_user
from test_subscriptions import ApiBase, apply, invoice_event, make_row, subscription_event
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)

SOFIA = ZoneInfo("Europe/Sofia")
PACKS = ("starter", "builder")
# Christmas (test_christmas.py) is held off here: its window follows this one
# and would grant its own bonus to a test run in December with its flag set.
ON = {"BLACK_FRIDAY_ENABLED": "1", "CHRISTMAS_ENABLED": ""}
OFF = {"BLACK_FRIDAY_ENABLED": "", "CHRISTMAS_ENABLED": ""}


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


class WindowTest(unittest.TestCase):
    """The window is 27 November 00:00 to 30 November 23:59:59 in Bulgaria,
    read on the server's clock; the flag is off unless set."""

    START, END = utc(2026, 11, 26, 22), utc(2026, 11, 30, 22)
    DURING = utc(2026, 11, 28, 12)

    def test_the_defaults_are_the_window_in_sofia(self):
        self.assertEqual(pricing.BLACK_FRIDAY_STARTS_AT, datetime(2026, 11, 27, 0, 0, tzinfo=SOFIA))
        self.assertEqual(pricing.BLACK_FRIDAY_ENDS_AT, datetime(2026, 12, 1, 0, 0, tzinfo=SOFIA))
        # 30 November 23:59:59 in Sofia is still in the window; midnight is not.
        self.assertEqual(pricing.BLACK_FRIDAY_ENDS_AT - timedelta(seconds=1),
                         datetime(2026, 11, 30, 23, 59, 59, tzinfo=SOFIA))
        self.assertEqual((pricing.BLACK_FRIDAY_STARTS_AT, pricing.BLACK_FRIDAY_ENDS_AT), (self.START, self.END))
        self.assertEqual(BLACK_FRIDAY_BONUS, {"starter": 2, "builder": 10})
        self.assertEqual(pricing.BLACK_FRIDAY_PROMO_ID, "black_friday_2026")

    def test_off_by_default_also_inside_the_window(self):
        with patch.dict(os.environ, OFF):
            self.assertFalse(pricing.black_friday_enabled())
            self.assertEqual(pricing.black_friday_status(self.DURING), "off")
            self.assertFalse(pricing.black_friday_active(self.DURING))
            for pack in PACKS:
                self.assertEqual(pricing.pack_bonus_credits(pack, self.DURING), 0)
                self.assertIsNone(pricing.pack_promo_id(pack, self.DURING))
        for raw in ("0", "false", "no", "off"):
            with patch.dict(os.environ, {"BLACK_FRIDAY_ENABLED": raw}):
                self.assertFalse(pricing.black_friday_enabled(), raw)

    def test_before_during_and_after_with_the_flag_on(self):
        with patch.dict(os.environ, ON):
            self.assertTrue(pricing.black_friday_enabled())
            for when, status in ((self.START - timedelta(seconds=1), "scheduled"), (self.START, "live"),
                                 (self.DURING, "live"), (self.END - timedelta(seconds=1), "live"),
                                 (self.END, "ended"), (self.END + timedelta(days=30), "ended")):
                with self.subTest(when=when):
                    self.assertEqual(pricing.black_friday_status(when), status)
                    live = status == "live"
                    self.assertEqual(pricing.black_friday_active(when), live)
                    self.assertEqual(pricing.pack_bonus_credits("starter", when), 2 if live else 0)
                    self.assertEqual(pricing.pack_bonus_credits("builder", when), 10 if live else 0)
                    self.assertEqual(pricing.pack_promo_id("builder", when), "black_friday_2026" if live else None)
            self.assertEqual(pricing.pack_bonus_credits("studio", self.DURING), 0)   # a pack not on sale

    def test_never_on_top_of_the_launch_prices(self):
        # A bonus on a discounted Starter (€3.49 for 15) would be under the
        # floor, so while the launch prices run the packs get no bonus.
        with patch.dict(os.environ, ON), patch.object(pricing, "LAUNCH_PROMO_ENDS_AT", self.END):
            self.assertTrue(pricing.promo_active(self.DURING))
            self.assertEqual(pricing.black_friday_status(self.DURING), "live")    # the window is open…
            self.assertFalse(pricing.black_friday_active(self.DURING))            # …but nothing is granted
            self.assertEqual(pricing.pack_bonus_credits("starter", self.DURING), 0)

    def test_environment_overrides_read_naive_values_in_sofia(self):
        self.assertEqual(pricing._parse_iso("2026-11-27T00:00:00", pricing.SOFIA), self.START)
        self.assertEqual(pricing._parse_iso("2026-11-27T00:00:00+02:00", pricing.SOFIA), self.START)
        self.assertEqual(pricing._parse_iso("2026-11-26T22:00:00Z", pricing.SOFIA), self.START)
        self.assertEqual(pricing._parse_iso("2026-11-26T22:00:00"), self.START)       # the launch rule: naive = UTC

    def test_catalog_carries_the_bonus_only_while_live(self):
        with patch.dict(os.environ, ON):
            live = pricing.catalog(self.DURING)
            self.assertEqual((live["starter"]["credits"], live["starter"]["bonus_credits"], live["starter"]["total_credits"],
                              live["starter"]["promo"], live["starter"]["amount_cents"]),
                             (10, 2, 12, "black_friday_2026", 499))
            self.assertEqual((live["builder"]["credits"], live["builder"]["bonus_credits"], live["builder"]["total_credits"],
                              live["builder"]["amount_cents"]), (50, 10, 60, 1999))
            self.assertEqual(live["black_friday"], {
                "status": "live", "active": True, "starts_at": "2026-11-26T22:00:00Z",
                "ends_at": "2026-11-30T22:00:00Z", "bonus": {"starter": 2, "builder": 10},
                "rollover_months": 3, "rollover_pct": 100, "usual_rollover_pct": 50})
            self.assertFalse(live["promo"]["active"])                              # the launch prices are over
            before = pricing.catalog(self.START - timedelta(hours=1))
            after = pricing.catalog(self.END)
            for cat, status in ((before, "scheduled"), (after, "ended")):
                self.assertEqual(cat["black_friday"]["status"], status)
                self.assertFalse(cat["black_friday"]["active"])
                self.assertEqual(cat["black_friday"]["rollover_months"], 0)
                for pack in PACKS:
                    self.assertEqual(cat[pack]["bonus_credits"], 0)
                    self.assertEqual(cat[pack]["total_credits"], CREDIT_PACKS[pack]["credits"])
                    self.assertIsNone(cat[pack]["promo"])
            # The subscription is not part of it: the same grid either way.
            self.assertEqual(live["subscription"], before["subscription"])
            self.assertEqual(live["subscription"], pricing.subscription_catalog())
        with patch.dict(os.environ, OFF):
            off = pricing.catalog(self.DURING)
            self.assertEqual(off["black_friday"]["status"], "off")
            self.assertEqual(off["starter"]["bonus_credits"], 0)
            self.assertEqual(off["subscription"], pricing.subscription_catalog())

    def test_the_endpoint_serves_it(self):
        with patch.dict(os.environ, ON), \
                patch.object(pricing, "BLACK_FRIDAY_STARTS_AT", datetime.now(timezone.utc) - timedelta(hours=1)), \
                patch.object(pricing, "BLACK_FRIDAY_ENDS_AT", datetime.now(timezone.utc) + timedelta(days=2)):
            data = TestClient(main.app).get("/credits/packs").json()
        self.assertEqual(data["black_friday"]["status"], "live")
        self.assertEqual((data["starter"]["bonus_credits"], data["builder"]["bonus_credits"]), (2, 10))
        self.assertEqual(data["starter"]["amount_cents"], 499)


class CostFloorTest(unittest.TestCase):
    """Every pack, with its Black Friday bonus and the new-buyer bonus on top,
    still nets COST_FLOOR_PER_CREDIT a credit at the price charged in the
    window (the regular one — the launch prices are excluded by rule)."""

    def test_price_over_every_credit_granted_stays_above_the_floor(self):
        with patch.dict(os.environ, ON):
            for when in (WindowTest.START, WindowTest.DURING, WindowTest.END - timedelta(seconds=1)):
                for pack in PACKS:
                    with self.subTest(pack=pack, when=when):
                        price = pricing.current_price_cents(pack, when)
                        credits = CREDIT_PACKS[pack]["credits"] + pricing.pack_bonus_credits(pack, when) + main.LAUNCH_BONUS_CREDITS
                        self.assertEqual(pricing.pack_bonus_credits(pack, when), BLACK_FRIDAY_BONUS[pack])
                        gross = price / 100 / credits
                        self.assertGreaterEqual(gross, COST_FLOOR_PER_CREDIT,
                                                f"{pack}: €{gross:.4f} per credit over {credits} credits")
                        net = pricing.net_per_credit_eur(price, credits)
                        self.assertGreaterEqual(net, COST_FLOOR_PER_CREDIT,
                                                f"{pack}: €{net:.4f} per credit net of Stripe over {credits} credits")

    def test_the_known_figures(self):
        # Starter €4.99 over 10 + 2 + 3 = 15 → €0.3327; Builder €19.99 over
        # 50 + 10 + 3 = 63 → €0.3173. Both above €0.30.
        self.assertAlmostEqual(499 / 100 / 15, 0.3327, places=4)
        self.assertAlmostEqual(1999 / 100 / 63, 0.3173, places=4)
        self.assertEqual(main.LAUNCH_BONUS_CREDITS, 3)

    def test_prices_and_credits_are_unchanged(self):
        self.assertEqual({k: (p["credits"], p["regular_cents"], p["launch_cents"]) for k, p in CREDIT_PACKS.items()},
                         {"starter": (10, 499, 349), "builder": (50, 1999, 1599)})
        self.assertEqual(pricing.SUBSCRIPTION_PLAN["rates"], ((20, 35), (50, 32), (150, 31)))


class CheckoutAndWebhookTest(unittest.TestCase):
    """Through the real endpoints with Stripe faked: the server decides the
    bonus, writes it into the session's metadata and the Purchase row, and the
    webhook grants base + bonus from the metadata — once."""

    def setUp(self):
        self.db, self.engine = make_session()
        self.user = make_user(self.db)
        self.client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: self.db
        main.app.dependency_overrides[main.get_current_user] = lambda: self.user
        self.old_limit = main.LAUNCH_BONUS_LIMIT
        main.LAUNCH_BONUS_LIMIT = 0                       # the new-buyer bonus has its own tests
        self._env = patch.dict(os.environ, {**ON, "APP_FRONTEND_URL": "https://example.com"})
        self._env.start()
        self._window(start=-timedelta(hours=1), end=timedelta(days=2))

    def tearDown(self):
        main.app.dependency_overrides.clear()
        main.LAUNCH_BONUS_LIMIT = self.old_limit
        self._env.stop()
        self._patches.stop() if hasattr(self, "_patches") else None
        self.db.close()
        self.engine.dispose()

    def _window(self, start, end):
        if hasattr(self, "_patches"):
            self._patches.stop()
        now = datetime.now(timezone.utc)
        self._patches = patch.multiple(pricing, BLACK_FRIDAY_STARTS_AT=now + start, BLACK_FRIDAY_ENDS_AT=now + end)
        self._patches.start()

    def _buy(self, pack, bonus):
        body = dict(pack=pack, amount=CREDIT_PACKS[pack]["regular_cents"], credits=CREDIT_PACKS[pack]["credits"],
                    bonus_credits=bonus, currency="eur",
                    terms_accepted=True, terms_version=TERMS_VERSION, refund_policy_version=REFUND_POLICY_VERSION,
                    success_url="https://example.com/pricing?success=1", cancel_url="https://example.com/pricing")
        with patch("stripe_handler.stripe.checkout.Session.create",
                   return_value=SimpleNamespace(id="cs_" + pack, url="https://checkout.stripe.com/test")) as create:
            response = self.client.post("/credits/purchase", json=body)
        return response, create

    def _event(self, create, pack, event_id="evt_bf"):
        """The webhook event for the session `create` made: Stripe echoes the
        session's metadata back."""
        kwargs = create.call_args.kwargs
        event = checkout_event(self.user.id, CREDIT_PACKS[pack]["credits"], event_id=event_id)
        event["data"]["object"].update(id="cs_" + pack, amount_total=kwargs["line_items"][0]["price_data"]["unit_amount"],
                                       metadata=dict(kwargs["metadata"]))
        return event

    def test_checkout_in_the_window_locks_the_bonus(self):
        response, create = self._buy("starter", 2)
        self.assertEqual(response.status_code, 200, response.text)
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["line_items"][0]["price_data"]["unit_amount"], 499)       # the price is the same
        self.assertEqual(kwargs["line_items"][0]["price_data"]["product_data"]["name"],
                         "RPForge Starter — 10 credits + 2 bonus credits")
        meta = kwargs["metadata"]
        self.assertEqual((meta["credits"], meta["base_credits"], meta["bonus_credits"], meta["promo"]),
                         ("10", "10", "2", "black_friday_2026"))
        self.assertEqual(kwargs["payment_intent_data"]["metadata"], meta)
        purchase = self.db.query(Purchase).one()
        self.assertEqual((purchase.credits_purchased, purchase.promo, purchase.promo_bonus_credits, purchase.amount),
                         (10, "black_friday_2026", 2, 499))

    def test_builder_gets_ten(self):
        response, create = self._buy("builder", 10)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(create.call_args.kwargs["metadata"]["bonus_credits"], "10")
        self.assertEqual(create.call_args.kwargs["line_items"][0]["price_data"]["unit_amount"], 1999)

    def test_a_stale_page_is_refused_before_stripe(self):
        # The page showed no bonus (loaded before the start) — or a bonus after
        # the end: either way a 409 before any session is created.
        response, create = self._buy("starter", 0)
        self.assertEqual(response.status_code, 409)
        create.assert_not_called()
        self._window(start=-timedelta(days=5), end=-timedelta(seconds=1))
        response, create = self._buy("starter", 2)
        self.assertEqual(response.status_code, 409)
        create.assert_not_called()
        response, create = self._buy("starter", 0)                                      # the regular pack
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(create.call_args.kwargs["metadata"]["bonus_credits"], "0")
        self.assertEqual(create.call_args.kwargs["metadata"]["promo"], "")
        self.assertIsNone(self.db.query(Purchase).one().promo)

    def test_no_bonus_outside_the_window_or_with_the_flag_off(self):
        for env, window in ((ON, (-timedelta(days=9), -timedelta(days=5))), (ON, (timedelta(days=1), timedelta(days=5))),
                            (OFF, (-timedelta(hours=1), timedelta(days=2)))):
            with self.subTest(env=env, window=window), patch.dict(os.environ, env):
                self._window(*window)
                self.db.query(Purchase).delete()
                self.db.commit()
                response, create = self._buy("builder", 0)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(create.call_args.kwargs["metadata"]["bonus_credits"], "0")
                self.assertTrue(main._apply_credit_purchase(self.db, self._event(create, "builder", f"evt_{len(env)}_{window[0].days}")))
                self.db.refresh(self.user)
                self.assertEqual(self.user.credits, 50)
                self.user.credits = 0
                self.db.commit()
                self.db.query(StripeEvent).delete()

    def test_paid_after_the_end_still_gets_what_was_shown(self):
        response, create = self._buy("starter", 2)
        self.assertEqual(response.status_code, 200, response.text)
        self._window(start=-timedelta(days=5), end=-timedelta(seconds=1))           # the promo ended first
        self.assertEqual(pricing.pack_bonus_credits("starter"), 0)
        event = self._event(create, "starter")
        self.assertTrue(main._apply_credit_purchase(self.db, event))
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 12)
        purchase = self.db.query(Purchase).one()
        self.assertEqual((purchase.credits_granted, purchase.bonus_credits, purchase.promo_bonus_credits, purchase.promo),
                         (12, 2, 2, "black_friday_2026"))
        self.assertEqual(self.client.get("/credits/purchase-status?session_id=cs_starter").json(),
                         {"granted": True, "credits": 10, "bonus_credits": 2, "promo": "black_friday_2026",
                          "promo_bonus_credits": 2, "amount": 499, "currency": "eur"})

    def test_a_webhook_retry_grants_nothing_twice(self):
        _, create = self._buy("builder", 10)
        event = self._event(create, "builder")
        self.assertTrue(main._apply_credit_purchase(self.db, event))
        self.assertFalse(main._apply_credit_purchase(self.db, event))                 # Stripe's retry
        # The same payment under another event id (async_payment_succeeded).
        again = self._event(create, "builder", event_id="evt_bf_again")
        again["type"] = "checkout.session.async_payment_succeeded"
        self.assertFalse(main._apply_credit_purchase(self.db, again))
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 60)
        self.assertEqual(self.db.query(Purchase).count(), 1)

    def test_metadata_that_disagrees_with_the_purchase_is_refused(self):
        _, create = self._buy("starter", 2)
        event = self._event(create, "starter")
        event["data"]["object"]["metadata"]["bonus_credits"] = "10"
        with self.assertRaises(RuntimeError):
            main._apply_credit_purchase(self.db, event)
        self.db.rollback()
        event = self._event(create, "starter")
        event["data"]["object"]["metadata"]["promo"] = ""
        with self.assertRaises(RuntimeError):
            main._apply_credit_purchase(self.db, event)
        self.db.rollback()
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 0)

    def test_a_session_from_before_the_promo_has_no_bonus(self):
        # Older sessions carry no bonus fields: the pack alone, as before.
        event = checkout_event(self.user.id, 10, event_id="evt_old")
        self.assertNotIn("bonus_credits", event["data"]["object"]["metadata"])
        self.assertTrue(main._apply_credit_purchase(self.db, event))
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 10)
        self.assertEqual((self.db.query(Purchase).one().promo, self.db.query(Purchase).one().promo_bonus_credits), (None, 0))

    def test_the_new_buyer_bonus_is_unchanged_and_stacks(self):
        main.LAUNCH_BONUS_LIMIT = 10
        _, create = self._buy("starter", 2)
        self.assertTrue(main._apply_credit_purchase(self.db, self._event(create, "starter")))
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 10 + 3 + 2)
        purchase = self.db.query(Purchase).one()
        self.assertEqual((purchase.credits_granted, purchase.bonus_credits, purchase.promo_bonus_credits), (15, 5, 2))
        self.assertEqual(self.db.query(models.LaunchBonus).count(), 1)
        self.assertEqual(self.client.get("/credits/purchase-status?session_id=cs_starter").json()["bonus_credits"], 5)

    def test_the_subscription_checkout_knows_nothing_of_it(self):
        with patch("stripe_handler.ensure_product", return_value="prod_x"), \
                patch("stripe_handler.ensure_customer", return_value="cus_x"), \
                patch("stripe_handler.create_subscription_checkout",
                      return_value={"id": "cs_sub", "url": "https://checkout.stripe.com/sub"}) as create:
            response = self.client.post("/subscription/checkout", json={
                "credits": 50, "amount": pricing.subscription_price_cents(50), "currency": "eur",
                "terms_accepted": True, "terms_version": TERMS_VERSION, "refund_policy_version": REFUND_POLICY_VERSION,
                "success_url": "https://example.com/pricing?subscribed=1", "cancel_url": "https://example.com/pricing"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn(50, create.call_args.args + tuple(create.call_args.kwargs.values()))   # the plan's credits
        self.assertNotIn("bonus", str(create.call_args))


class AdminBlockTest(unittest.TestCase):
    def setUp(self):
        self.db, self.engine = make_session()
        self.admin = make_user(self.db, email="admin@test.io", is_admin=True, email_verified=True)
        self.buyer = make_user(self.db, email="buyer@test.io", email_verified=True)
        main.app.dependency_overrides[get_db] = lambda: self.db
        main.app.dependency_overrides[main.get_current_user] = lambda: self.admin
        trust_admin_session(main)
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def _paid(self, pack, promo, bonus, status="paid", **kw):
        self.db.add(Purchase(id=os.urandom(8).hex(), user_id=self.buyer.id, pack=pack, credits_purchased=CREDIT_PACKS[pack]["credits"],
                             amount=CREDIT_PACKS[pack]["regular_cents"], currency="eur", payment_status=status,
                             promo=promo, promo_bonus_credits=bonus, bonus_credits=bonus,
                             credits_granted=CREDIT_PACKS[pack]["credits"] + bonus if status == "paid" else 0,
                             granted_at=datetime.utcnow() if status == "paid" else None, **kw))
        self.db.commit()

    def test_status_purchases_and_bonus_credits(self):
        self._paid("starter", "black_friday_2026", 2)
        self._paid("builder", "black_friday_2026", 10)
        self._paid("builder", "black_friday_2026", 10, status="pending")            # opened, never paid
        self._paid("starter", None, 0)                                                # a regular pack
        with patch.dict(os.environ, OFF):
            block = self.client.get("/admin/overview").json()["black_friday"]
        self.assertEqual((block["status"], block["active"], block["enabled"]), ("off", False, False))
        self.assertEqual((block["purchases"], block["bonus_credits"]), (2, 12))
        self.assertEqual((block["starts_at"], block["ends_at"]), ("2026-11-26T22:00:00Z", "2026-11-30T22:00:00Z"))
        self.assertEqual(block["bonus"], {"starter": 2, "builder": 10})
        self.assertEqual((block["subscriptions"], block["rollover_months_total"], block["rollover_pct"]), (0, 3, 100))
        now = datetime.now(timezone.utc)
        for start, end, status in ((timedelta(days=1), timedelta(days=4), "scheduled"),
                                   (-timedelta(days=1), timedelta(days=2), "live"),
                                   (-timedelta(days=5), -timedelta(days=1), "ended")):
            with patch.dict(os.environ, ON), patch.multiple(pricing, BLACK_FRIDAY_STARTS_AT=now + start, BLACK_FRIDAY_ENDS_AT=now + end):
                block = self.client.get("/admin/overview").json()["black_friday"]
            self.assertEqual((block["status"], block["enabled"]), (status, True), status)
        payments = self.client.get("/admin/payments").json()["items"]
        bf = [p for p in payments if p["promo"] == "black_friday_2026" and p["status"] == "paid"]
        self.assertEqual(sorted(p["promo_bonus_credits"] for p in bf), [2, 10])


class SubscriptionPerkTest(ApiBase):
    """The monthly plan's Black Friday perk: a new plan started in the window
    carries unused credits over at 100% of the plan for its first three
    renewals instead of 50% — still once, ended by a cancellation, kept
    through a size change, one per customer. Rates and credits unchanged."""

    PLAN = 100

    @property
    def AMOUNT(self):
        """Read while the test runs, on the suite's own price table — never
        when the file is imported (tests/first_price_table.py)."""
        return pricing.subscription_price_cents(self.PLAN)

    def setUp(self):
        super().setUp()
        self._env = patch.dict(os.environ, ON)
        self._env.start()
        self._window(start=-timedelta(hours=1), end=timedelta(days=2))

    def tearDown(self):
        self._window_patch.stop()
        self._env.stop()
        super().tearDown()

    def _window(self, start, end):
        if hasattr(self, "_window_patch"):
            self._window_patch.stop()
        now = datetime.now(timezone.utc)
        self._window_patch = patch.multiple(pricing, BLACK_FRIDAY_STARTS_AT=now + start, BLACK_FRIDAY_ENDS_AT=now + end)
        self._window_patch.start()

    def _start(self, credits=PLAN):
        """Open the checkout and pay the first invoice: the plan's first month."""
        r = self.checkout(credits)
        self.assertEqual(r.status_code, 200, r.text)
        row = self.db.query(Subscription).filter_by(user_id=self.user.id, status="pending").one()
        self.start = datetime.utcnow().replace(microsecond=0)
        self.end = self.start + timedelta(days=30)
        self.n = 0
        self.assertTrue(apply(self.db, invoice_event(self.user.id, row.id, credits, pricing.subscription_price_cents(credits),
                                                    self.start, self.end, event_id="evt_first", invoice_id="in_first")))
        self.db.refresh(row)
        self.db.refresh(self.user)
        return row

    def _renew(self, row, unused, credits=None):
        """Spend down to `unused` of this month's grant, then pay the renewal."""
        credits = credits or row.credits_per_month
        self.db.query(models.User).filter_by(id=self.user.id).update({models.User.sub_credits: unused})
        self.db.commit()
        self.n += 1
        self.start, self.end = self.end, self.end + timedelta(days=30)
        self.assertTrue(apply(self.db, invoice_event(self.user.id, row.id, credits, pricing.subscription_price_cents(credits),
                                                    self.start, self.end, reason="subscription_cycle",
                                                    event_id=f"evt_r{self.n}", invoice_id=f"in_r{self.n}")))
        self.db.refresh(row)
        self.db.refresh(self.user)
        return self.user.sub_carry_credits, self.user.sub_credits, row.full_rollover_months_left

    def test_a_new_plan_in_the_window_gets_the_perk_and_stripe_is_told(self):
        r = self.checkout(100)
        self.assertEqual(r.status_code, 200, r.text)
        row = self.db.query(Subscription).filter_by(user_id=self.user.id).one()
        self.assertEqual((row.promo, row.full_rollover_months_left), ("black_friday_2026", 3))
        self.assertEqual(self.stripe.perks[-1], (row.id, "black_friday_2026", 3))
        self.assertEqual((row.credits_per_month, row.amount_cents), (100, 3200))      # the plan itself is unchanged

    def test_no_perk_outside_the_window_or_with_the_flag_off(self):
        for env, window in ((ON, (-timedelta(days=9), -timedelta(days=5))), (ON, (timedelta(days=1), timedelta(days=5))),
                            (OFF, (-timedelta(hours=1), timedelta(days=2)))):
            with self.subTest(env=env, window=window), patch.dict(os.environ, env):
                self._window(*window)
                self.assertEqual(self.checkout(100).status_code, 200)
                row = self.db.query(Subscription).filter_by(user_id=self.user.id, status="pending").one()
                self.assertEqual((row.promo, row.full_rollover_months_left), (None, 0))
                self.assertEqual(self.stripe.perks[-1], (row.id, None, 0))
                row.status = "expired"
                self.db.commit()

    def test_one_perk_per_customer_and_existing_subscribers_get_none(self):
        # A customer who had a Black Friday plan before (ended) gets no second perk…
        make_row(self.db, self.user, 100, status="canceled", id="old_bf", sub_id="sub_old",
                 promo="black_friday_2026", full_rollover_months_left=0)
        self.assertEqual(self.checkout(100).status_code, 200)
        row = self.db.query(Subscription).filter_by(user_id=self.user.id, status="pending").one()
        self.assertEqual((row.promo, row.full_rollover_months_left), (None, 0))
        # …while a checkout that was never paid doesn't count as one.
        self.db.query(Subscription).delete()
        self.db.commit()
        make_row(self.db, self.user, 100, status="expired", id="never_paid", promo="black_friday_2026", full_rollover_months_left=3)
        self.assertEqual(self.checkout(100).status_code, 200)
        row = self.db.query(Subscription).filter_by(user_id=self.user.id, status="pending").one()
        self.assertEqual((row.promo, row.full_rollover_months_left), ("black_friday_2026", 3))
        # An existing subscriber can't open a second plan at all (so no perk).
        row.status, row.stripe_subscription_id = "active", "sub_live"
        self.db.commit()
        self.assertEqual(self.checkout(100).status_code, 409)

    def test_full_rollover_for_three_renewals_then_half_and_never_twice(self):
        row = self._start()
        self.assertEqual((self.user.sub_credits, self.user.sub_carry_credits, row.full_rollover_months_left), (100, 0, 3))
        self.assertEqual(self._renew(row, unused=80), (80, 100, 2))       # 100%: all 80 carry (the usual cap is 50)
        self.assertEqual(self._renew(row, unused=100), (100, 100, 1))     # the 80 carried once and expire; this month's 100 carry
        self.assertEqual(self._renew(row, unused=70), (70, 100, 0))       # the third and last perk renewal
        self.assertEqual(self._renew(row, unused=80), (50, 100, 0))       # back to the plan's half
        self.assertEqual(self._renew(row, unused=30), (30, 100, 0))
        self.assertEqual(self.db.query(Purchase).filter_by(pack="subscription").count(), 6)
        self.assertEqual(row.promo, "black_friday_2026")

    def test_a_renewal_delivered_twice_uses_one_perk_month(self):
        row = self._start()
        self.db.query(models.User).filter_by(id=self.user.id).update({models.User.sub_credits: 80})
        self.db.commit()
        event = invoice_event(self.user.id, row.id, 100, self.AMOUNT, self.end, self.end + timedelta(days=30),
                              reason="subscription_cycle", event_id="evt_dup", invoice_id="in_dup")
        self.assertTrue(apply(self.db, event))
        self.assertFalse(apply(self.db, event))                                 # Stripe's retry
        self.db.refresh(row)
        self.db.refresh(self.user)
        self.assertEqual((self.user.sub_carry_credits, self.user.sub_credits, row.full_rollover_months_left), (80, 100, 2))

    def test_cancelling_ends_the_perk_for_good(self):
        row = self._start()
        r = self.client.post("/subscription/cancel")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["subscription"]["full_rollover_months_left"], 0)
        self.assertEqual(r.json()["credits"]["carry_cap"], 0)                     # nothing renews
        r = self.client.post("/subscription/resume")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["subscription"]["full_rollover_months_left"], 0)
        self.assertEqual((r.json()["credits"]["carry_pct"], r.json()["credits"]["carry_cap"]), (50, 50))
        self.db.refresh(row)
        self.assertEqual(self._renew(row, unused=80), (50, 100, 0))              # the usual rule from here on

    def test_a_cancellation_from_stripes_side_ends_it_too(self):
        row = self._start()
        event = subscription_event(row.id, 100, self.AMOUNT, self.start, self.end, cancel_at_period_end=True,
                                   event_id="evt_cancel", user_id=self.user.id)
        self.assertTrue(apply(self.db, event))
        self.db.refresh(row)
        self.assertEqual((row.cancel_at_period_end, row.full_rollover_months_left), (True, 0))

    def test_changing_the_size_keeps_the_perk(self):
        row = self._start()
        r = self.client.post("/subscription/change", json={"credits": 200, "amount": 6200, "currency": "eur"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["subscription"]["full_rollover_months_left"], 3)
        self.db.refresh(row)
        self.assertEqual((row.credits_per_month, row.promo, row.full_rollover_months_left), (200, "black_friday_2026", 3))
        # The renewal at the new size carries 100% of the plan that granted the month (100).
        self.assertEqual(self._renew(row, unused=80, credits=200), (80, 200, 2))

    def test_the_account_page_sees_it(self):
        self._start()
        v = self.client.get("/subscription").json()
        self.assertEqual((v["subscription"]["promo"], v["subscription"]["full_rollover_months_left"]), ("black_friday_2026", 3))
        self.assertEqual((v["credits"]["carry_pct"], v["credits"]["carry_cap"], v["credits"]["plan_credits"]), (100, 100, 100))

    def test_the_email_says_everything_carries_over(self):
        when = datetime(2026, 12, 27, 12)
        base = dict(pack=0, sub_fresh=80, sub_carry=0, sub_plan=100, sub_expires_at=when, trial=0,
                    trial_expires_at=None, renews=True)
        perk = lifecycle_emails._plan_text(lifecycle_emails.Account(**base, carry_pct=100), "27 December")
        self.assertIn("all 80 carry over", perk)
        self.assertNotIn("half", perk)
        usual = lifecycle_emails._plan_text(lifecycle_emails.Account(**base, carry_pct=50), "27 December")
        self.assertIn("50 carry over", usual)
        self.assertIn("at most half of your 100-credit plan", usual)
        self.assertEqual(subscriptions.rollover_pct(3), 100)
        self.assertEqual(subscriptions.rollover_pct(3, cancelled=True), 50)
        self.assertEqual(subscriptions.rollover_pct(0), 50)
        self.assertEqual(subscriptions.carry_cap(100, 100), 100)
        self.assertEqual(subscriptions.carry_cap(100), 50)

    def test_the_admin_block_counts_paid_perk_plans(self):
        make_row(self.db, make_user(self.db, email="other@test.io"), 50, status="pending", id="unpaid",
                 promo="black_friday_2026", full_rollover_months_left=3)
        self.assertEqual(main._black_friday_summary(self.db)["subscriptions"], 0)
        self._start()
        self.assertEqual(main._black_friday_summary(self.db)["subscriptions"], 1)

    def test_subscription_prices_and_credits_are_unchanged(self):
        self.assertEqual(pricing.SUBSCRIPTION_PLAN, {"min_credits": 20, "max_credits": 500, "step": 10,
                                                     "rates": ((20, 35), (50, 32), (150, 31)), "carry_over_pct": 50})
        with patch.dict(os.environ, ON):
            live = pricing.catalog(WindowTest.DURING)["subscription"]
        self.assertEqual(live, pricing.subscription_catalog())
        self.assertEqual(self.checkout(100).status_code, 200)
        self.assertEqual(self.stripe.calls[-1][1:], (self.user.stripe_customer_id or "cus_new", 100, 3200, self.user.id,
                                                      self.db.query(Subscription).filter_by(status="pending").one().id))


class MigrationTest(unittest.TestCase):
    def test_adds_the_columns_once(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE purchases DROP COLUMN promo"))
            conn.execute(text("ALTER TABLE purchases DROP COLUMN promo_bonus_credits"))
            conn.execute(text("ALTER TABLE subscriptions DROP COLUMN promo"))
            conn.execute(text("ALTER TABLE subscriptions DROP COLUMN full_rollover_months_left"))
            conn.execute(text("INSERT INTO purchases (id, user_id, pack, credits_purchased, amount, currency, created_at, "
                              "credits_granted, bonus_credits, payment_status) VALUES ('p1', 1, 'starter', 10, 499, 'eur', "
                              "CURRENT_TIMESTAMP, 10, 0, 'paid')"))
        self.assertNotIn("promo", [c["name"] for c in inspect(engine).get_columns("purchases")])
        models._migrate_pack_promos(engine)
        models._migrate_pack_promos(engine)                                           # a rerun changes nothing
        columns = {c["name"] for c in inspect(engine).get_columns("purchases")}
        self.assertTrue({"promo", "promo_bonus_credits"} <= columns)
        sub_columns = {c["name"] for c in inspect(engine).get_columns("subscriptions")}
        self.assertTrue({"promo", "full_rollover_months_left"} <= sub_columns)
        with engine.connect() as conn:
            self.assertEqual(conn.execute(text("SELECT promo, promo_bonus_credits FROM purchases")).one(), (None, 0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
