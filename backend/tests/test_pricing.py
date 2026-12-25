"""Pack and subscription pricing: per-credit ladder, cost floor, the
server-decided launch promo, and the monthly plan's price grid."""
import asyncio
import os
import sys
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fastapi.testclient import TestClient

import admin_metrics
import main
import model_tiers
import pricing
import stripe_handler
from pricing import CREDIT_PACKS, COST_FLOOR_PER_CREDIT
from legal import TERMS_VERSION, REFUND_POLICY_VERSION
from models import Purchase, get_db
from test_credits import make_session, make_user, checkout_event
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)

ORDER = ("starter", "builder")


class PerCreditLadderTest(unittest.TestCase):
    def _assert_strictly_decreasing(self, field):
        per_cr = [CREDIT_PACKS[k][field] / CREDIT_PACKS[k]["credits"] for k in ORDER]
        for (a, pa), (b, pb) in zip(zip(ORDER, per_cr), zip(ORDER[1:], per_cr[1:])):
            self.assertGreater(pa, pb, f"{field}: {a} ({pa:.2f}c/credit) must cost more per credit than {b} ({pb:.2f}c/credit)")

    def test_regular_prices_ladder(self):
        self._assert_strictly_decreasing("regular_cents")

    def test_launch_prices_ladder(self):
        self._assert_strictly_decreasing("launch_cents")

    def test_launch_is_cheaper_than_regular(self):
        for k in ORDER:
            self.assertLess(CREDIT_PACKS[k]["launch_cents"], CREDIT_PACKS[k]["regular_cents"], k)


class CostFloorTest(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(COST_FLOOR_PER_CREDIT, 0.30)
        self.assertEqual((pricing.STRIPE_FEE_PCT, pricing.STRIPE_FEE_FIXED_CENTS), (0.014, 25))

    def test_every_launch_price_stays_above_floor_after_stripe_fees(self):
        for k in ORDER:
            p = CREDIT_PACKS[k]
            net = pricing.net_per_credit_eur(p["launch_cents"], p["credits"])
            self.assertGreaterEqual(net, COST_FLOOR_PER_CREDIT, f"{k}: €{net:.4f}/credit net is below the €{COST_FLOOR_PER_CREDIT} floor")

    def test_net_formula(self):
        # Builder launch: 1599 − 1.4% − 25 = 1551.614c over 50 credits.
        self.assertAlmostEqual(pricing.net_per_credit_eur(1599, 50), 1551.614 / 50 / 100)

    def test_every_fix_price_row_stays_under_the_floor(self):
        """Fix my script (model_tiers.FIX_TIERS): the worst first call of each
        price row — the biggest code its bracket allows at 2 bytes a token, the
        longest error and note, a cold system-prompt cache and the whole output
        budget — costs at most COST_FLOOR_PER_CREDIT per credit charged. The one
        retry is held under the same line by model_tiers.fix_retry_max_tokens
        (tests/test_model_tiers.py FixRetryGuardTest)."""
        fx = admin_metrics.USD_TO_EUR
        for tier in model_tiers.fix_tier_keys():
            for row in model_tiers.fix_brackets(tier):
                worst_usd = model_tiers.fix_first_call_worst_usd(
                    tier, row["max_bytes"], model_tiers.FIX_SYSTEM_PROMPT_MAX_BYTES)
                per_credit = worst_usd * fx / row["credits"]
                self.assertLessEqual(per_credit, COST_FLOOR_PER_CREDIT,
                                     f"fix {tier} ≤{row['max_bytes']} B: €{per_credit:.4f} per credit")
                limit_usd = model_tiers.fix_cost_limit_usd(row["credits"], fx)
                self.assertAlmostEqual(limit_usd * fx / row["credits"], COST_FLOOR_PER_CREDIT)


class PacksOnSaleTest(unittest.TestCase):
    def test_only_the_10_and_50_credit_packs(self):
        self.assertEqual(
            {k: (p["credits"], p["regular_cents"], p["launch_cents"]) for k, p in CREDIT_PACKS.items()},
            {"starter": (10, 499, 349), "builder": (50, 1999, 1599)})

    def test_catalog_offers_no_studio(self):
        self.assertNotIn("studio", pricing.catalog())
        self.assertNotIn("studio", TestClient(main.app).get("/credits/packs").json())


class SubscriptionPriceTest(unittest.TestCase):
    """The monthly plan: 20..500 credits in steps of 10, priced by the credits a
    month — ≤49 €0.35, 50–149 €0.32, 150 and up €0.31 per credit. (A fourth
    step, 300+ at €0.30, netted €0.295 after Stripe's fee and was dropped on
    2026-11-09.)"""

    def test_rate_brackets(self):
        expected = {20: 35, 40: 35, 50: 32, 140: 32, 150: 31, 290: 31, 300: 31, 500: 31}
        for credits, cents in expected.items():
            with self.subTest(credits=credits):
                self.assertEqual(pricing.subscription_rate_cents(credits), cents)
                self.assertEqual(pricing.subscription_price_cents(credits), credits * cents)

    def test_known_prices(self):
        self.assertEqual(pricing.subscription_price_cents(20), 700)       # €7.00
        self.assertEqual(pricing.subscription_price_cents(100), 3200)     # €32.00
        self.assertEqual(pricing.subscription_price_cents(500), 15500)    # €155.00

    def test_off_the_grid_is_refused(self):
        for credits in (0, 10, 19, 25, 49, 501, 510, -20, 20.0, "20", None, True):
            with self.subTest(credits=credits):
                self.assertFalse(pricing.valid_subscription_credits(credits))
                with self.assertRaises(ValueError):
                    pricing.subscription_price_cents(credits)

    def test_every_plan_nets_the_cost_floor_after_stripe(self):
        """Judged like the packs: by what a credit brings in after Stripe's
        1.4% + €0.25, not by the list price. Until 2026-11-09 this compared
        the gross rate, and the 300+ step passed at €0.30 while netting €0.295."""
        for option in pricing.subscription_options():
            net = pricing.net_per_credit_eur(option["amount_cents"], option["credits"])
            self.assertGreaterEqual(net, COST_FLOOR_PER_CREDIT,
                                    f"{option['credits']} credits a month net €{net:.4f} a credit")

    def test_the_thinnest_plans_are_the_ones_expected(self):
        net = {o["credits"]: pricing.net_per_credit_eur(o["amount_cents"], o["credits"])
               for o in pricing.subscription_options()}
        self.assertAlmostEqual(net[150], 0.3040, places=4)   # the first size of the lowest rate
        self.assertAlmostEqual(net[500], 0.3052, places=4)
        self.assertEqual(min(net, key=net.get), 150)

    def test_bigger_plans_never_cost_more_per_credit(self):
        rates = [o["cents_per_credit"] for o in pricing.subscription_options()]
        self.assertEqual(rates, sorted(rates, reverse=True))
        prices = [o["amount_cents"] for o in pricing.subscription_options()]
        self.assertEqual(prices, sorted(set(prices)), "every plan size has its own price")

    def test_catalog_options_are_the_price_function(self):
        sub = TestClient(main.app).get("/credits/packs").json()["subscription"]
        self.assertEqual((sub["min_credits"], sub["max_credits"], sub["step"], sub["carry_over_pct"], sub["currency"]),
                         (20, 500, 10, 50, "eur"))
        self.assertEqual([o["credits"] for o in sub["options"]], list(range(20, 501, 10)))
        for o in sub["options"]:
            self.assertEqual(o["amount_cents"], pricing.subscription_price_cents(o["credits"]))

    def test_catalog_carries_the_tier_costs(self):
        tiers = TestClient(main.app).get("/credits/packs").json()["tiers"]
        self.assertEqual(list(tiers), ["standard", "plus", "pro"])
        converts = {"standard": 1, "plus": model_tiers.CONVERT_RESOURCE_CREDITS}
        for key in tiers:
            self.assertEqual(tiers[key], {"label": model_tiers.TIERS[key]["label"],
                                          "recommended": key == "plus",
                                          "credits": model_tiers.TIERS[key]["credits"],
                                          **({"convert_credits": converts[key]} if key in converts else {})})


class DiscountTest(unittest.TestCase):
    def test_discounts_computed_from_prices(self):
        self.assertEqual([pricing.discount_pct(k) for k in ORDER], [30, 20])


class HalloweenSaleTest(unittest.TestCase):
    """The launch prices came back as the Halloween sale, which runs through
    31 October 2026 in Bulgaria — the default deadline is midnight there."""

    def test_default_deadline_is_the_end_of_31_october_in_sofia(self):
        from zoneinfo import ZoneInfo
        end = pricing._parse_iso(pricing._DEFAULT_PROMO_END)
        self.assertEqual(end, datetime(2026, 11, 1, 0, 0, tzinfo=ZoneInfo("Europe/Sofia")))
        self.assertEqual(end, datetime(2026, 10, 31, 22, 0, tzinfo=timezone.utc))


class PromoWindowTest(unittest.TestCase):
    END = datetime(2026, 10, 2, 12, 0, tzinfo=timezone.utc)

    def setUp(self):
        self.old = pricing.LAUNCH_PROMO_ENDS_AT
        pricing.LAUNCH_PROMO_ENDS_AT = self.END

    def tearDown(self):
        pricing.LAUNCH_PROMO_ENDS_AT = self.old

    def test_switches_exactly_at_deadline(self):
        before, at = self.END - timedelta(seconds=1), self.END
        self.assertTrue(pricing.promo_active(before))
        self.assertFalse(pricing.promo_active(at))
        self.assertEqual(pricing.current_price_cents("starter", before), 349)
        self.assertEqual(pricing.current_price_cents("starter", at), 499)

    def test_catalog_before_and_after(self):
        live = pricing.catalog(self.END - timedelta(days=1))
        self.assertTrue(live["promo"]["active"])
        self.assertEqual(live["promo"]["ends_at"], "2026-10-02T12:00:00Z")
        self.assertEqual((live["builder"]["amount_cents"], live["builder"]["launch_cents"], live["builder"]["discount_pct"]), (1599, 1599, 20))
        ended = pricing.catalog(self.END + timedelta(days=1))
        self.assertFalse(ended["promo"]["active"])
        self.assertEqual((ended["builder"]["amount_cents"], ended["builder"]["launch_cents"], ended["builder"]["discount_pct"]), (1999, None, None))
        # The monthly plan has no launch price: the same grid either side.
        self.assertEqual(live["subscription"], ended["subscription"])

    def test_parse_iso_variants(self):
        for raw in ("2026-10-02T12:00:00Z", "2026-10-02T12:00:00+00:00", "2026-10-02T14:00:00+02:00", "2026-10-02T12:00:00"):
            self.assertEqual(pricing._parse_iso(raw), self.END, raw)


class CheckoutUsesServerPriceTest(unittest.TestCase):
    """End to end through the real endpoints: the server picks the price, the
    Purchase row locks it, and the webhook honours the locked price."""

    def setUp(self):
        self.db, self.engine = make_session()
        self.user = make_user(self.db)
        self.client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: self.db
        main.app.dependency_overrides[main.get_current_user] = lambda: self.user
        self.old_limit, self.old_end = main.LAUNCH_BONUS_LIMIT, pricing.LAUNCH_PROMO_ENDS_AT
        main.LAUNCH_BONUS_LIMIT = 0
        # The checkout return URLs below must be on our frontend
        # (main._is_frontend_url); this deployment's frontend is example.com.
        self._frontend = patch.dict(os.environ, {"APP_FRONTEND_URL": "https://example.com"})
        self._frontend.start()

    def tearDown(self):
        main.app.dependency_overrides.clear()
        main.LAUNCH_BONUS_LIMIT, pricing.LAUNCH_PROMO_ENDS_AT = self.old_limit, self.old_end
        self._frontend.stop()
        self.db.close()
        self.engine.dispose()

    def _set_end(self, delta):
        pricing.LAUNCH_PROMO_ENDS_AT = datetime.now(timezone.utc) + delta

    def _buy(self, pack, amount, side_effect=None):
        body = dict(pack=pack, amount=amount, credits=CREDIT_PACKS[pack]["credits"], currency="eur",
                    terms_accepted=True, terms_version=TERMS_VERSION, refund_policy_version=REFUND_POLICY_VERSION,
                    success_url="https://example.com/pricing?success=1", cancel_url="https://example.com/pricing")
        with patch("stripe_handler.stripe.checkout.Session.create", side_effect=side_effect,
                   return_value=SimpleNamespace(id="cs_" + pack, url="https://checkout.stripe.com/test")) as create:
            response = self.client.post("/credits/purchase", json=body)
        return response, create

    def test_the_stripe_call_runs_off_the_event_loop(self):
        """Audit 2026-12-09 (M3): an `async def` called Stripe synchronously,
        so the one process served nothing else until Stripe answered."""
        seen = []

        def create(**kwargs):
            try:
                asyncio.get_running_loop()
                seen.append("loop")
            except RuntimeError:
                seen.append("worker")
            return SimpleNamespace(id="cs_thread", url="https://checkout.stripe.com/test")
        self._set_end(timedelta(days=5))
        response, _ = self._buy("starter", CREDIT_PACKS["starter"]["launch_cents"], side_effect=create)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(seen, ["worker"])
        row = self.db.query(Purchase).filter(Purchase.user_id == self.user.id).one()
        self.assertEqual(row.stripe_session_id, "cs_thread")

    def test_a_stripe_call_that_hangs_is_given_up_in_bounded_time(self):
        release = threading.Event()

        def create(**kwargs):
            release.wait(10)
            return SimpleNamespace(id="cs_late", url="https://checkout.stripe.com/test")
        self._set_end(timedelta(days=5))
        self.assertLessEqual(stripe_handler.STRIPE_CHECKOUT_TIMEOUT_SECONDS, 60)
        with patch.object(stripe_handler, "STRIPE_CHECKOUT_TIMEOUT_SECONDS", 0.3):
            started = time.monotonic()
            response, _ = self._buy("starter", CREDIT_PACKS["starter"]["launch_cents"], side_effect=create)
            elapsed = time.monotonic() - started
        release.set()
        self.assertEqual(response.status_code, 500, response.text)
        self.assertEqual(response.json()["detail"], "Could not start checkout. Please try again.")
        self.assertLess(elapsed, 5)
        # The consent row stays, with no session: nothing to pay.
        row = self.db.query(Purchase).filter(Purchase.user_id == self.user.id).one()
        self.assertIsNone(row.stripe_session_id)

    def test_before_deadline_charges_launch_price(self):
        self._set_end(timedelta(days=5))
        catalog = self.client.get("/credits/packs").json()
        self.assertTrue(catalog["promo"]["active"])
        for pack in ORDER:
            with self.subTest(pack=pack):
                launch = CREDIT_PACKS[pack]["launch_cents"]
                self.assertEqual(catalog[pack]["amount_cents"], launch)
                response, create = self._buy(pack, launch)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(create.call_args.kwargs["line_items"][0]["price_data"]["unit_amount"], launch)

    def test_after_deadline_charges_regular_price(self):
        self._set_end(-timedelta(seconds=1))
        catalog = self.client.get("/credits/packs").json()
        self.assertFalse(catalog["promo"]["active"])
        for pack in ORDER:
            with self.subTest(pack=pack):
                regular = CREDIT_PACKS[pack]["regular_cents"]
                self.assertEqual(catalog[pack]["amount_cents"], regular)
                self.assertIsNone(catalog[pack]["launch_cents"])
                response, create = self._buy(pack, regular)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(create.call_args.kwargs["line_items"][0]["price_data"]["unit_amount"], regular)

    def test_stale_launch_amount_after_deadline_is_refused(self):
        self._set_end(-timedelta(seconds=1))
        response, create = self._buy("starter", 349)
        self.assertEqual(response.status_code, 409)
        create.assert_not_called()

    def test_regular_amount_during_promo_is_refused(self):
        self._set_end(timedelta(days=5))
        response, create = self._buy("starter", 499)
        self.assertEqual(response.status_code, 409)
        create.assert_not_called()

    def test_price_locked_at_checkout_survives_deadline(self):
        self._set_end(timedelta(days=5))
        response, _ = self._buy("starter", 349)
        self.assertEqual(response.status_code, 200, response.text)
        purchase = self.db.query(Purchase).one()
        self.assertEqual(purchase.amount, 349)
        self._set_end(-timedelta(days=1))             # promo ends before payment lands
        event = checkout_event(self.user.id, 10)
        event["data"]["object"].update(id="cs_starter", amount_total=349)
        event["data"]["object"]["metadata"]["purchase_id"] = purchase.id
        self.assertTrue(main._apply_credit_purchase(self.db, event))
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 10)

    def test_locked_launch_purchase_rejects_regular_amount(self):
        self._set_end(timedelta(days=5))
        self._buy("starter", 349)
        purchase = self.db.query(Purchase).one()
        event = checkout_event(self.user.id, 10)
        event["data"]["object"].update(id="cs_starter", amount_total=499)
        event["data"]["object"]["metadata"]["purchase_id"] = purchase.id
        with self.assertRaises(RuntimeError):
            main._apply_credit_purchase(self.db, event)

    def test_legacy_session_accepts_either_price_only(self):
        for amount, ok in ((349, True), (499, True), (400, False)):
            with self.subTest(amount=amount):
                event = checkout_event(self.user.id, 10, event_id=f"evt_legacy_{amount}")
                event["data"]["object"]["amount_total"] = amount
                if ok:
                    self.assertTrue(main._apply_credit_purchase(self.db, event))
                else:
                    with self.assertRaises(RuntimeError):
                        main._apply_credit_purchase(self.db, event)
                    self.db.rollback()


if __name__ == "__main__":
    unittest.main(verbosity=2)
