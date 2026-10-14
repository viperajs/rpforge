"""Pack pricing: per-credit ladder, cost floor, and the server-decided launch promo."""
import os
import sys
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
from pricing import CREDIT_PACKS, COST_FLOOR_PER_CREDIT
from legal import TERMS_VERSION, REFUND_POLICY_VERSION
from models import Purchase, get_db
from test_credits import make_session, make_user, checkout_event

ORDER = ("starter", "builder", "studio")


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
        # Studio launch: 4599 − 1.4% − 25 = 4509.614c over 150 credits.
        self.assertAlmostEqual(pricing.net_per_credit_eur(4599, 150), 4509.614 / 150 / 100)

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


class DiscountTest(unittest.TestCase):
    def test_discounts_computed_from_prices(self):
        self.assertEqual([pricing.discount_pct(k) for k in ORDER], [30, 20, 16])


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
        self.assertEqual((live["studio"]["amount_cents"], live["studio"]["launch_cents"], live["studio"]["discount_pct"]), (4599, 4599, 16))
        ended = pricing.catalog(self.END + timedelta(days=1))
        self.assertFalse(ended["promo"]["active"])
        self.assertEqual((ended["studio"]["amount_cents"], ended["studio"]["launch_cents"], ended["studio"]["discount_pct"]), (5499, None, None))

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

    def _buy(self, pack, amount):
        body = dict(pack=pack, amount=amount, credits=CREDIT_PACKS[pack]["credits"], currency="eur",
                    terms_accepted=True, terms_version=TERMS_VERSION, refund_policy_version=REFUND_POLICY_VERSION,
                    success_url="https://example.com/pricing?success=1", cancel_url="https://example.com/pricing")
        with patch("stripe_handler.stripe.checkout.Session.create",
                   return_value=SimpleNamespace(id="cs_" + pack, url="https://checkout.stripe.com/test")) as create:
            response = self.client.post("/credits/purchase", json=body)
        return response, create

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
