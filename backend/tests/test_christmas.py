"""Christmas 2026 (pricing.CHRISTMAS_*): bonus credits on the one-time packs at
the same prices — Starter +1, Builder +5 — off by default, inside one
server-decided window (December in Sofia) that starts where Black Friday ends;
Black Friday wins where the two meet; the checkout locks the bonus in the
session's metadata and the webhook grants it once; the cost floor holds with
every bonus; the subscription is untouched and has no Christmas perk."""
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

import main
import pricing
from pricing import CHRISTMAS_BONUS, COST_FLOOR_PER_CREDIT, CREDIT_PACKS
from legal import TERMS_VERSION, REFUND_POLICY_VERSION
from models import Purchase, get_db
from admin_session import trust_admin_session
from test_credits import checkout_event, make_session, make_user
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)

SOFIA = ZoneInfo("Europe/Sofia")
PACKS = ("starter", "builder")
# Black Friday is held off unless a test turns it on: its window ends where
# this one starts.
ON = {"CHRISTMAS_ENABLED": "1", "BLACK_FRIDAY_ENABLED": ""}
OFF = {"CHRISTMAS_ENABLED": "", "BLACK_FRIDAY_ENABLED": ""}
BOTH = {"CHRISTMAS_ENABLED": "1", "BLACK_FRIDAY_ENABLED": "1"}


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


class WindowTest(unittest.TestCase):
    """1 December 00:00 to 31 December 23:59:59 in Bulgaria, on the server's
    clock; the flag is off unless set."""

    START, END = utc(2026, 11, 30, 22), utc(2026, 12, 31, 22)
    DURING = utc(2026, 12, 15, 12)

    def test_the_defaults_are_december_in_sofia(self):
        self.assertEqual(pricing.CHRISTMAS_STARTS_AT, datetime(2026, 12, 1, 0, 0, tzinfo=SOFIA))
        self.assertEqual(pricing.CHRISTMAS_ENDS_AT, datetime(2027, 1, 1, 0, 0, tzinfo=SOFIA))
        self.assertEqual(pricing.CHRISTMAS_ENDS_AT - timedelta(seconds=1),
                         datetime(2026, 12, 31, 23, 59, 59, tzinfo=SOFIA))
        self.assertEqual((pricing.CHRISTMAS_STARTS_AT, pricing.CHRISTMAS_ENDS_AT), (self.START, self.END))
        self.assertEqual(CHRISTMAS_BONUS, {"starter": 1, "builder": 5})
        self.assertEqual(pricing.CHRISTMAS_PROMO_ID, "christmas_2026")

    def test_it_starts_exactly_where_black_friday_ends(self):
        self.assertEqual(pricing._DEFAULT_CHRISTMAS_START.replace("+02:00", ""),
                         "2026-12-01T00:00:00")
        self.assertEqual(pricing.CHRISTMAS_STARTS_AT, pricing.BLACK_FRIDAY_ENDS_AT)

    def test_off_by_default_also_inside_the_window(self):
        with patch.dict(os.environ, OFF):
            self.assertFalse(pricing.christmas_enabled())
            self.assertEqual(pricing.christmas_status(self.DURING), "off")
            self.assertFalse(pricing.christmas_active(self.DURING))
            for pack in PACKS:
                self.assertEqual(pricing.pack_bonus_credits(pack, self.DURING), 0)
                self.assertIsNone(pricing.pack_promo_id(pack, self.DURING))
        for raw in ("0", "false", "no", "off"):
            with patch.dict(os.environ, {"CHRISTMAS_ENABLED": raw}):
                self.assertFalse(pricing.christmas_enabled(), raw)

    def test_before_during_and_after_with_the_flag_on(self):
        with patch.dict(os.environ, ON):
            self.assertTrue(pricing.christmas_enabled())
            for when, status in ((self.START - timedelta(seconds=1), "scheduled"), (self.START, "live"),
                                 (self.DURING, "live"), (self.END - timedelta(seconds=1), "live"),
                                 (self.END, "ended"), (self.END + timedelta(days=30), "ended")):
                with self.subTest(when=when):
                    self.assertEqual(pricing.christmas_status(when), status)
                    live = status == "live"
                    self.assertEqual(pricing.christmas_active(when), live)
                    self.assertEqual(pricing.pack_bonus_credits("starter", when), 1 if live else 0)
                    self.assertEqual(pricing.pack_bonus_credits("builder", when), 5 if live else 0)
                    self.assertEqual(pricing.pack_promo_id("builder", when), "christmas_2026" if live else None)
                    self.assertEqual(pricing.pack_promo_id("starter", when), "christmas_2026" if live else None)
            self.assertEqual(pricing.pack_bonus_credits("studio", self.DURING), 0)   # a pack not on sale
            self.assertIsNone(pricing.pack_promo_id("studio", self.DURING))

    def test_both_flags_on_black_friday_then_christmas_without_a_gap(self):
        last_bf = self.START - timedelta(seconds=1)
        with patch.dict(os.environ, BOTH):
            self.assertEqual(pricing.pack_promo_id("builder", last_bf), "black_friday_2026")
            self.assertEqual(pricing.pack_bonus_credits("builder", last_bf), 10)
            self.assertFalse(pricing.christmas_active(last_bf))
            self.assertEqual(pricing.pack_promo_id("builder", self.START), "christmas_2026")
            self.assertEqual(pricing.pack_bonus_credits("builder", self.START), 5)
            self.assertEqual(pricing.black_friday_status(self.START), "ended")

    def test_black_friday_wins_where_the_windows_overlap(self):
        with patch.dict(os.environ, BOTH), patch.object(pricing, "BLACK_FRIDAY_ENDS_AT", self.DURING + timedelta(days=1)):
            self.assertEqual(pricing.christmas_status(self.DURING), "live")
            self.assertFalse(pricing.christmas_active(self.DURING))
            self.assertEqual(pricing.pack_promo_id("starter", self.DURING), "black_friday_2026")
            self.assertEqual(pricing.pack_bonus_credits("starter", self.DURING), 2)
            cat = pricing.catalog(self.DURING)
            self.assertTrue(cat["black_friday"]["active"])
            self.assertFalse(cat["christmas"]["active"])

    def test_never_on_top_of_the_launch_prices(self):
        with patch.dict(os.environ, ON), patch.object(pricing, "LAUNCH_PROMO_ENDS_AT", self.END):
            self.assertTrue(pricing.promo_active(self.DURING))
            self.assertEqual(pricing.christmas_status(self.DURING), "live")
            self.assertFalse(pricing.christmas_active(self.DURING))
            self.assertEqual(pricing.pack_bonus_credits("starter", self.DURING), 0)

    def test_environment_overrides_read_naive_values_in_sofia(self):
        # CHRISTMAS_STARTS_AT / _ENDS_AT go through the same reader as Black Friday's.
        self.assertEqual(pricing._parse_iso("2026-12-01T00:00:00", pricing.SOFIA), self.START)
        self.assertEqual(pricing._parse_iso("2027-01-01T00:00:00+02:00", pricing.SOFIA), self.END)
        source = Path(pricing.__file__).read_text()
        self.assertIn('os.getenv("CHRISTMAS_STARTS_AT") or _DEFAULT_CHRISTMAS_START, SOFIA', source)
        self.assertIn('os.getenv("CHRISTMAS_ENDS_AT") or _DEFAULT_CHRISTMAS_END, SOFIA', source)

    def test_catalog_carries_the_bonus_only_while_live(self):
        with patch.dict(os.environ, ON):
            live = pricing.catalog(self.DURING)
            self.assertEqual((live["starter"]["credits"], live["starter"]["bonus_credits"], live["starter"]["total_credits"],
                              live["starter"]["promo"], live["starter"]["amount_cents"]),
                             (10, 1, 11, "christmas_2026", 499))
            self.assertEqual((live["builder"]["credits"], live["builder"]["bonus_credits"], live["builder"]["total_credits"],
                              live["builder"]["promo"], live["builder"]["amount_cents"]),
                             (50, 5, 55, "christmas_2026", 1999))
            self.assertEqual(live["christmas"], {
                "status": "live", "active": True, "starts_at": "2026-11-30T22:00:00Z",
                "ends_at": "2026-12-31T22:00:00Z", "bonus": {"starter": 1, "builder": 5}})
            # Black Friday is over and its plan perk with it.
            self.assertFalse(live["black_friday"]["active"])
            self.assertEqual(live["black_friday"]["rollover_months"], 0)
            self.assertEqual(pricing.subscription_perk_months(self.DURING), 0)
            before = pricing.catalog(self.START - timedelta(hours=1))
            after = pricing.catalog(self.END)
            for cat, status in ((before, "scheduled"), (after, "ended")):
                self.assertEqual(cat["christmas"]["status"], status)
                self.assertFalse(cat["christmas"]["active"])
                for pack in PACKS:
                    self.assertEqual(cat[pack]["bonus_credits"], 0)
                    self.assertEqual(cat[pack]["total_credits"], CREDIT_PACKS[pack]["credits"])
                    self.assertIsNone(cat[pack]["promo"])
            self.assertEqual(live["subscription"], pricing.subscription_catalog())
        with patch.dict(os.environ, OFF):
            off = pricing.catalog(self.DURING)
            self.assertEqual(off["christmas"]["status"], "off")
            self.assertEqual(off["starter"]["bonus_credits"], 0)

    def test_the_endpoint_serves_it(self):
        with patch.dict(os.environ, ON), \
                patch.object(pricing, "CHRISTMAS_STARTS_AT", datetime.now(timezone.utc) - timedelta(hours=1)), \
                patch.object(pricing, "CHRISTMAS_ENDS_AT", datetime.now(timezone.utc) + timedelta(days=2)):
            data = TestClient(main.app).get("/credits/packs").json()
        self.assertEqual(data["christmas"]["status"], "live")
        self.assertEqual((data["starter"]["bonus_credits"], data["builder"]["bonus_credits"]), (1, 5))
        self.assertEqual((data["starter"]["promo"], data["builder"]["promo"]), ("christmas_2026", "christmas_2026"))
        self.assertEqual(data["builder"]["amount_cents"], 1999)


class CostFloorTest(unittest.TestCase):
    """Every pack with its Christmas bonus and the new-buyer bonus on top
    still nets COST_FLOOR_PER_CREDIT a credit at the price charged."""

    def test_price_over_every_credit_granted_stays_above_the_floor(self):
        with patch.dict(os.environ, ON):
            for when in (WindowTest.START, WindowTest.DURING, WindowTest.END - timedelta(seconds=1)):
                for pack in PACKS:
                    with self.subTest(pack=pack, when=when):
                        price = pricing.current_price_cents(pack, when)
                        self.assertEqual(pricing.pack_bonus_credits(pack, when), CHRISTMAS_BONUS[pack])
                        credits = CREDIT_PACKS[pack]["credits"] + CHRISTMAS_BONUS[pack] + main.LAUNCH_BONUS_CREDITS
                        net = pricing.net_per_credit_eur(price, credits)
                        self.assertGreaterEqual(net, COST_FLOOR_PER_CREDIT,
                                                f"{pack}: €{net:.4f} per credit net of Stripe over {credits} credits")

    def test_the_known_figures(self):
        # Net of Stripe (1.4% + €0.25): Builder €19.99 over 55 → €0.354,
        # Starter €4.99 over 11 → €0.425 — the figures the owner chose by.
        self.assertAlmostEqual(pricing.net_per_credit_eur(1999, 55), 0.3538, places=4)
        self.assertAlmostEqual(pricing.net_per_credit_eur(499, 11), 0.4246, places=4)
        # Less generous than Black Friday on every pack.
        for pack in PACKS:
            self.assertLess(CHRISTMAS_BONUS[pack], pricing.BLACK_FRIDAY_BONUS[pack])


class CheckoutAndWebhookTest(unittest.TestCase):
    """Through the real endpoints with Stripe faked, as for Black Friday: the
    server decides the bonus, locks it in the metadata and the Purchase row,
    and the webhook grants base + bonus once."""

    def setUp(self):
        self.db, self.engine = make_session()
        self.user = make_user(self.db)
        self.client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: self.db
        main.app.dependency_overrides[main.get_current_user] = lambda: self.user
        self.old_limit = main.LAUNCH_BONUS_LIMIT
        main.LAUNCH_BONUS_LIMIT = 0
        self._env = patch.dict(os.environ, {**ON, "APP_FRONTEND_URL": "https://example.com"})
        self._env.start()
        self._window(start=-timedelta(hours=1), end=timedelta(days=2))

    def tearDown(self):
        main.app.dependency_overrides.clear()
        main.LAUNCH_BONUS_LIMIT = self.old_limit
        self._env.stop()
        self._patches.stop()
        self.db.close()
        self.engine.dispose()

    def _window(self, start, end):
        if hasattr(self, "_patches"):
            self._patches.stop()
        now = datetime.now(timezone.utc)
        self._patches = patch.multiple(pricing, CHRISTMAS_STARTS_AT=now + start, CHRISTMAS_ENDS_AT=now + end)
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

    def _event(self, create, pack, event_id="evt_xmas"):
        kwargs = create.call_args.kwargs
        event = checkout_event(self.user.id, CREDIT_PACKS[pack]["credits"], event_id=event_id)
        event["data"]["object"].update(id="cs_" + pack, amount_total=kwargs["line_items"][0]["price_data"]["unit_amount"],
                                       metadata=dict(kwargs["metadata"]))
        return event

    def test_checkout_in_the_window_locks_the_bonus(self):
        response, create = self._buy("builder", 5)
        self.assertEqual(response.status_code, 200, response.text)
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["line_items"][0]["price_data"]["unit_amount"], 1999)
        self.assertEqual(kwargs["line_items"][0]["price_data"]["product_data"]["name"],
                         "RPForge Builder — 50 credits + 5 bonus credits")
        meta = kwargs["metadata"]
        self.assertEqual((meta["credits"], meta["base_credits"], meta["bonus_credits"], meta["promo"]),
                         ("50", "50", "5", "christmas_2026"))
        purchase = self.db.query(Purchase).one()
        self.assertEqual((purchase.credits_purchased, purchase.promo, purchase.promo_bonus_credits, purchase.amount),
                         (50, "christmas_2026", 5, 1999))

    def test_starter_gets_one(self):
        response, create = self._buy("starter", 1)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(create.call_args.kwargs["metadata"]["bonus_credits"], "1")
        self.assertEqual(create.call_args.kwargs["line_items"][0]["price_data"]["unit_amount"], 499)

    def test_a_stale_page_is_refused_before_stripe(self):
        # A page still showing Black Friday's +10, or no bonus at all.
        for stale in (10, 0):
            response, create = self._buy("builder", stale)
            self.assertEqual(response.status_code, 409, stale)
            create.assert_not_called()

    def test_paid_after_the_end_still_gets_what_was_shown(self):
        response, create = self._buy("builder", 5)
        self.assertEqual(response.status_code, 200, response.text)
        self._window(start=-timedelta(days=40), end=-timedelta(seconds=1))
        self.assertEqual(pricing.pack_bonus_credits("builder"), 0)
        self.assertTrue(main._apply_credit_purchase(self.db, self._event(create, "builder")))
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 55)
        purchase = self.db.query(Purchase).one()
        self.assertEqual((purchase.credits_granted, purchase.bonus_credits, purchase.promo_bonus_credits, purchase.promo),
                         (55, 5, 5, "christmas_2026"))
        self.assertEqual(self.client.get("/credits/purchase-status?session_id=cs_builder").json(),
                         {"granted": True, "credits": 50, "bonus_credits": 5, "promo": "christmas_2026",
                          "promo_bonus_credits": 5, "amount": 1999, "currency": "eur"})

    def test_a_webhook_retry_grants_nothing_twice(self):
        _, create = self._buy("starter", 1)
        event = self._event(create, "starter")
        self.assertTrue(main._apply_credit_purchase(self.db, event))
        self.assertFalse(main._apply_credit_purchase(self.db, event))
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 11)

    def test_no_bonus_with_the_flag_off(self):
        with patch.dict(os.environ, OFF):
            response, create = self._buy("builder", 0)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(create.call_args.kwargs["metadata"]["bonus_credits"], "0")
            self.assertTrue(main._apply_credit_purchase(self.db, self._event(create, "builder")))
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 50)

    def test_a_new_plan_gets_no_christmas_perk(self):
        self.assertEqual(pricing.subscription_perk_months(), 0)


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

    def _paid(self, pack, promo, bonus, status="paid"):
        self.db.add(Purchase(id=os.urandom(8).hex(), user_id=self.buyer.id, pack=pack, credits_purchased=CREDIT_PACKS[pack]["credits"],
                             amount=CREDIT_PACKS[pack]["regular_cents"], currency="eur", payment_status=status,
                             promo=promo, promo_bonus_credits=bonus, bonus_credits=bonus,
                             credits_granted=CREDIT_PACKS[pack]["credits"] + bonus if status == "paid" else 0,
                             granted_at=datetime.utcnow() if status == "paid" else None))
        self.db.commit()

    def test_status_purchases_and_bonus_credits(self):
        self._paid("starter", "christmas_2026", 1)
        self._paid("builder", "christmas_2026", 5)
        self._paid("builder", "christmas_2026", 5, status="pending")
        self._paid("builder", "black_friday_2026", 10)                                # Black Friday's, not counted
        with patch.dict(os.environ, OFF):
            overview = self.client.get("/admin/overview").json()
        block = overview["christmas"]
        self.assertEqual((block["status"], block["active"], block["enabled"]), ("off", False, False))
        self.assertEqual((block["purchases"], block["bonus_credits"]), (2, 6))
        self.assertEqual((block["starts_at"], block["ends_at"]), ("2026-11-30T22:00:00Z", "2026-12-31T22:00:00Z"))
        self.assertEqual(block["bonus"], {"starter": 1, "builder": 5})
        self.assertEqual(overview["black_friday"]["purchases"], 1)
        now = datetime.now(timezone.utc)
        for start, end, status in ((timedelta(days=1), timedelta(days=4), "scheduled"),
                                   (-timedelta(days=1), timedelta(days=2), "live"),
                                   (-timedelta(days=5), -timedelta(days=1), "ended")):
            with patch.dict(os.environ, ON), patch.multiple(pricing, CHRISTMAS_STARTS_AT=now + start, CHRISTMAS_ENDS_AT=now + end):
                block = self.client.get("/admin/overview").json()["christmas"]
            self.assertEqual((block["status"], block["enabled"]), (status, True), status)


if __name__ == "__main__":
    unittest.main()
