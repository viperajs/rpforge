"""Credits v2 — usage-based credits behind CREDITS_V2_ENABLED (2027-01-01).

Covers:
  - the flag: off changes nothing (catalog, tier prices, every price function);
    on and before the start = scheduled, nothing switched; the start is the
    moment the Christmas bonus ends; a provisional cost basis never switches;
    once switched, a restart with the flag off stays switched
  - the formula: credits per action, credits per pack and plan at VAT 0 and
    0.20, prices ending .99, the knobs
  - the floors, on the cost basis THIS REPO SHIPS: no action is priced below
    its cost_p90, no pack or plan nets less per credit than a credit costs to
    serve — with VAT, with the new-buyer bonus, on the first purchase — no
    metered charge is below what its run cost, a bigger input is never quoted
    less, the signup bonus is one Standard build
  - the migration: a dry run writes nothing; every bucket × the factor, nobody
    can afford fewer Standard builds than before; ledger rows; plans rescaled;
    twice is once, also with two threads racing on a file SQLite; a hold taken
    before and released, kept or swept after; a checkout opened before and
    paid after; a purchase from before refunded after; the tool's dry run and
    its refused --apply; where tools/move_subscribers_v2.py sends a plan from
    before (never to a higher price by itself)
  - the quote cap: a metered run is charged its real usage, never above the
    quote, never below its minimum, the rest back to the buckets it came from;
    a flat action its price; a failed run nothing; the price the page showed
  - what is on sale after the switch: Starter and the three plans, no Builder,
    no was/now prices; plans roll over once up to one month, plans from
    before keep their half; monthly credits are spent before pack credits
  - the admin view: credits charged against real cost per action, behind the
    admin session

Run directly:  python3 tests/test_credits_v2.py
"""
import asyncio
import concurrent.futures
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
from admin_session import trust_admin_session  # noqa: E402  (tests/ is on sys.path when run directly)

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import admin_metrics
import cost_basis_v2
import credit_holds
import credits_v2
import main
import model_tiers
import pricing
import rate_limit
import subscriptions
from auth import get_current_user
from legal import REFUND_POLICY_VERSION, TERMS_VERSION, TERMS_VERSION_V2
from models import (Base, CreditHold, CreditLedger, CreditsV2State, Generation, Purchase, Subscription, User,
                    get_db)
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)

BACKEND = os.path.join(os.path.dirname(__file__), os.pardir)
PAST = datetime(2020, 1, 1, tzinfo=timezone.utc)
FUTURE = datetime(2099, 1, 1, tzinfo=timezone.utc)

# A measured basis of the tests' own: the committed file is replaced by the
# production report, and these tests must not move with it. (FloorTest reads
# the committed one — that is its point.)
BASIS = {"measured": True, "source": "tests", "metered_load": 0.1,
         "actions": cost_basis_v2.build_basis(None, 0.86)}
PROVISIONAL = dict(BASIS, measured=False)

RESULT = {"title": "Drug lab", "framework": "QBCore",
          "files": [{"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'\ngame 'gta5'"},
                    {"name": "client.lua", "language": "lua", "content": "print('hi')"}],
          "truncated": False, "validated": True, "validation_errors": [],
          "model": "claude-sonnet-5-5", "usage": {"output_tokens": 300}}


def make_session(url="sqlite://"):
    if url == "sqlite://":
        engine = create_engine(url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    else:
        engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def make_user(db, email="v2@test.io", credits=0, **kw):
    user = User(email=email, password_hash="x", credits=credits, generations_used=0, email_verified=True, **kw)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def give_sub(db, user, fresh=0, carry=0, plan=None, days=20):
    db.query(User).filter(User.id == user.id).update({
        User.sub_credits: fresh, User.sub_carry_credits: carry, User.sub_plan_credits: plan or fresh,
        User.sub_expires_at: datetime.utcnow() + timedelta(days=days)}, synchronize_session=False)
    db.commit()


def wallet(db, user_id):
    """(trial, carried, this month's, pack) credits as the database has them."""
    db.expire_all()
    u = db.query(User).filter(User.id == user_id).one()
    return (u.trial_credits or 0, u.sub_carry_credits or 0, u.sub_credits or 0, u.credits or 0)


class V2Case(unittest.TestCase):
    """A database and a clean switch state per test; go_live() puts this
    process on credits v2 the way a server gets there (credits_v2.ensure)."""
    basis = BASIS

    def setUp(self):
        credits_v2.reset()
        self.addCleanup(credits_v2.reset)
        self.db = make_session()
        for patcher in (mock.patch.dict(os.environ, {"CREDITS_V2_ENABLED": "", "CREDITS_V2_ALLOW_PROVISIONAL": ""}),
                        mock.patch.object(pricing, "CREDITS_V2_BASIS", self.basis),
                        mock.patch.multiple(pricing, CREDIT_VALUE_EUR=0.05, TARGET_MARGIN=0.5, VAT_RATE=0.0)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def enable(self, starts_at=PAST):
        os.environ["CREDITS_V2_ENABLED"] = "1"
        patcher = mock.patch.object(pricing, "CREDITS_V2_STARTS_AT", starts_at)
        patcher.start()
        self.addCleanup(patcher.stop)

    def go_live(self):
        self.enable()
        with self.assertLogs("rpforge", level="WARNING"):
            self.assertTrue(credits_v2.ensure(self.db))
        self.assertTrue(credits_v2.live())
        return credits_v2.factor()

    def client_for(self, user_id):
        def override_db():
            try:
                yield self.db
            finally:
                self.db.close()
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, user_id)
        self.addCleanup(main.app.dependency_overrides.pop, get_db, None)
        self.addCleanup(main.app.dependency_overrides.pop, get_current_user, None)
        for limiter in (rate_limit.generate_user_limiter, rate_limit.generate_ip_limiter, rate_limit.api_limiter):
            limiter.reset()
        return TestClient(main.app)


# ─── The flag ─────────────────────────────────────────────────────────────────

class FlagTest(V2Case):
    def test_off_is_the_default_and_changes_nothing(self):
        self.assertEqual(pricing.credits_v2_status(), "off")
        self.assertFalse(credits_v2.ensure(self.db))
        now = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
        catalog = pricing.catalog(now)
        self.assertNotIn("credits_v2", catalog)
        self.assertEqual(catalog, pricing._v1_catalog(now))
        self.assertIs(pricing.packs_on_sale(), pricing.CREDIT_PACKS)
        self.assertEqual(self.db.query(CreditsV2State).count(), 0)

    def test_off_every_price_is_model_tiers(self):
        for tier in model_tiers.TIERS:
            self.assertEqual(credits_v2.build_price(tier), model_tiers.tier_credits(tier))
            self.assertEqual(credits_v2.build_price(tier, images=True), model_tiers.tier_credits(tier))
            self.assertEqual(credits_v2.convert_price(tier, 500_000), model_tiers.convert_min_credits(tier))
        for tier in model_tiers.FIX_TIERS:
            for size in (1, 60_000, 60_001, 250_000):
                self.assertEqual(credits_v2.fix_price(tier, size), model_tiers.fix_credits(tier, size))
        self.assertEqual(credits_v2.ui_price("edit"), model_tiers.ui_job_credits("edit"))
        self.assertEqual(credits_v2.ui_price("redesign"), model_tiers.ui_job_credits("redesign"))
        self.assertEqual(credits_v2.handling_price(), model_tiers.HANDLING_CREDITS)
        self.assertEqual(credits_v2.parts_price("pro", 17, 200_000), 17)
        self.assertEqual((credits_v2.old_credit(), credits_v2.unit(), credits_v2.factor()), (1, 1, 1))
        self.assertFalse(any(credits_v2.metered(a) for a in pricing.CREDITS_V2_METERED))
        self.assertEqual(credits_v2.to_live(7, 1), 7)

    def test_off_the_public_payloads_are_what_they_were(self):
        client = self.client_for(make_user(self.db, credits=3).id)
        tiers = client.get("/models/tiers").json()
        for key, cfg in model_tiers.TIERS.items():
            # And that the flows that take the user's files are quoted by their size (2026-12-07).
            # Never a model name; what a conversion costs only on the converter's two tiers (2026-12-25).
            self.assertEqual(set(tiers[key]) - {"convert_credits"},
                             {"label", "recommended", "trial", "credits", "fix", "size_quote"})
            self.assertEqual("convert_credits" in tiers[key], key != "pro")
            self.assertEqual(tiers[key]["credits"], cfg["credits"])
        packs = client.get("/credits/packs").json()
        self.assertNotIn("credits_v2", packs)
        self.assertNotIn("actions", packs)
        self.assertIn("builder", packs)
        self.assertEqual(packs["tiers"]["standard"]["credits"], 1)

    def test_off_the_other_prices_are_the_old_ones_and_nothing_is_metered(self):
        client = self.client_for(make_user(self.db, credits=3).id)
        self.assertEqual(client.get("/credits/prices").json(), {
            "credits_v2": False, "handling": model_tiers.HANDLING_CREDITS,
            "ui_edit": model_tiers.ui_job_credits("edit"), "ui_redesign": model_tiers.ui_job_credits("redesign"),
            "metered": []})

    def test_off_a_generation_is_recorded_in_old_credits(self):
        user = make_user(self.db, credits=5)
        hold = main._reserve_credits(self.db, user, 1, tier="standard")
        self.assertEqual(hold.unit, 1)
        gen = main._save_generation(self.db, user, "convert", {}, RESULT, credits_cost=1, model=RESULT["model"],
                                    usage=RESULT["usage"], trial=hold, metered_min=main._metered_min("convert"))
        self.assertEqual((gen.credits_charged, gen.credit_unit, gen.credits_quoted), (1, 1, None))
        self.assertEqual(wallet(self.db, user.id)[3], 4)

    def test_on_before_the_start_is_scheduled_and_nothing_switches(self):
        make_user(self.db, credits=5)
        self.enable(FUTURE)
        self.assertEqual(pricing.credits_v2_status(), "scheduled")
        self.assertFalse(pricing.credits_v2_window_open())
        self.assertFalse(credits_v2.ensure(self.db))
        self.assertEqual(self.db.query(CreditsV2State).count(), 0)
        catalog = pricing.catalog()
        self.assertEqual(catalog["credits_v2"], {"status": "scheduled", "live": False,
                                                 "starts_at": "2099-01-01T00:00:00Z"})
        self.assertIn("builder", catalog)                      # still the catalog on sale today
        self.assertEqual(credits_v2.build_price("standard"), 1)

    def test_the_start_is_new_year_in_sofia_and_the_moment_the_christmas_bonus_ends(self):
        start = pricing._parse_iso(pricing._DEFAULT_CREDITS_V2_START, pricing.SOFIA)
        self.assertEqual(start.astimezone(pricing.SOFIA).isoformat(), "2027-01-01T00:00:00+02:00")
        self.assertEqual(start, pricing._parse_iso(pricing._DEFAULT_CHRISTMAS_END, pricing.SOFIA))
        last_moment = start - timedelta(seconds=1)
        self.assertEqual(last_moment.astimezone(pricing.SOFIA).strftime("%d.%m %H:%M"), "31.12 23:59")

    def test_the_grace_date_is_the_end_of_31_march_in_sofia(self):
        until = pricing._parse_iso(pricing._DEFAULT_LEGACY_PLANS_UNTIL, pricing.SOFIA)
        self.assertEqual((until - timedelta(seconds=1)).astimezone(pricing.SOFIA).strftime("%Y-%m-%d %H:%M"),
                         "2027-03-31 23:59")

    def test_the_christmas_bonus_is_untouched_until_the_switch_and_gone_after(self):
        during = datetime(2026, 12, 31, 21, 59, tzinfo=timezone.utc)       # 23:59 in Sofia
        with mock.patch.dict(os.environ, {"CHRISTMAS_ENABLED": "1"}):
            self.assertTrue(pricing.christmas_active(during))
            before = pricing.pack_bonus_credits("starter", during)
            self.assertGreater(before, 0)
            self.enable(FUTURE)                                           # flag on, not switched
            self.assertEqual(pricing.pack_bonus_credits("starter", during), before)
            self.assertFalse(pricing.christmas_active(pricing.CHRISTMAS_ENDS_AT))
            pricing.set_credits_v2_live(True)
            self.assertEqual(pricing.pack_bonus_credits("starter", during), 0)

    def test_a_provisional_basis_never_switches(self):
        user = make_user(self.db, credits=5)
        self.enable()
        with mock.patch.object(pricing, "CREDITS_V2_BASIS", PROVISIONAL):
            self.assertEqual(credits_v2.ready()[0], False)
            with self.assertLogs("rpforge", level="WARNING") as logs:
                self.assertFalse(credits_v2.ensure(self.db))
            self.assertIn("provisional", "\n".join(logs.output))
            self.assertFalse(credits_v2.due())                 # waits before it looks again
            self.assertEqual((self.db.query(CreditsV2State).count(), wallet(self.db, user.id)[3]), (0, 5))
            self.assertEqual(pricing.credits_v2_status(), "scheduled")
            with mock.patch.dict(os.environ, {"CREDITS_V2_ALLOW_PROVISIONAL": "1"}):
                self.assertTrue(credits_v2.ready()[0])         # a development server may

    def test_a_basis_without_an_action_never_switches(self):
        holes = dict(BASIS, actions={k: v for k, v in BASIS["actions"].items() if k != "handling"})
        with mock.patch.object(pricing, "CREDITS_V2_BASIS", holes):
            ok, why = credits_v2.ready()
        self.assertFalse(ok)
        self.assertIn("handling", why)

    def test_an_unreadable_basis_file_is_an_empty_unmeasured_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "basis.json")
            self.assertEqual(pricing.load_cost_basis(pricing.Path(path))["actions"], {})
            with open(path, "w") as f:
                f.write('{"measured": "yes", "actions": {"build:standard": {"cost_p90_eur": 0.2}, "x": {"cost_p90_eur": -1}}}')
            loaded = pricing.load_cost_basis(pricing.Path(path))
        self.assertIs(loaded["measured"], False)               # only a real true counts
        self.assertEqual(list(loaded["actions"]), ["build:standard"])

    def test_the_switch_happens_once_the_window_is_open(self):
        user = make_user(self.db, credits=5)
        by = self.go_live()
        self.assertEqual(by, pricing.v2_standard_build_credits())
        self.assertEqual(wallet(self.db, user.id)[3], 5 * by)
        self.assertEqual(pricing.credits_v2_status(), "live")
        self.assertFalse(credits_v2.due())                     # nothing more to do, no database touched

    def test_a_request_makes_the_switch_and_is_itself_served_at_the_new_prices(self):
        user = make_user(self.db, credits=5)
        client = self.client_for(user.id)
        self.assertIn("builder", client.get("/credits/packs").json())
        self.enable()
        with self.assertLogs("rpforge", level="WARNING"):
            body = client.get("/credits/packs").json()
        self.assertEqual(body["credits_v2"]["status"], "live")
        self.assertNotIn("builder", body)
        self.assertEqual(wallet(self.db, user.id)[3], 5 * pricing.v2_standard_build_credits())

    def test_switched_stays_switched_with_the_flag_off(self):
        user = make_user(self.db, credits=5)
        by = self.go_live()
        credits_v2.reset()                                     # a new process …
        os.environ["CREDITS_V2_ENABLED"] = ""                  # … started with the flag off
        self.assertFalse(credits_v2.live())
        with self.assertLogs("rpforge", level="ERROR") as logs:
            self.assertTrue(credits_v2.ensure(self.db))
        self.assertIn("stays on credits v2", "\n".join(logs.output))
        self.assertEqual((credits_v2.factor(), wallet(self.db, user.id)[3]), (by, 5 * by))

    def test_a_server_that_never_switched_looks_once_and_then_costs_nothing(self):
        self.assertTrue(credits_v2.due())
        self.assertFalse(credits_v2.ensure(self.db))
        self.assertFalse(credits_v2.due())


# ─── The formula ──────────────────────────────────────────────────────────────

class FormulaTest(V2Case):
    def test_credits_per_action(self):
        self.assertEqual(pricing.credit_cost_eur(), 0.025)
        for cost, credits in ((0, 1), (0.001, 1), (0.025, 1), (0.0251, 2), (0.2, 8), (0.2326, 10), (0.95, 38), (1.0, 40)):
            self.assertEqual(pricing.credits_for_cost(cost), credits, cost)
        with mock.patch.multiple(pricing, CREDIT_VALUE_EUR=0.10, TARGET_MARGIN=0.6):
            self.assertEqual(pricing.credits_for_cost(0.2326), 6)      # ceil(0.2326 / 0.10 / 0.4)

    def test_an_actions_price_comes_from_its_p90(self):
        for key, row in BASIS["actions"].items():
            if key in pricing.CREDITS_V2_ACTION_KEYS:
                self.assertEqual(pricing.v2_action_credits(key), pricing.credits_for_cost(row["cost_p90_eur"]))

    def test_packs_and_plans_are_worked_out_from_the_price(self):
        self.assertEqual(pricing.v2_pack("starter")["credits"], 90)
        self.assertEqual([(p["key"], p["amount_cents"], p["credits"], p["rollover_cap"]) for p in pricing.v2_plans()],
                         [("basic", 999, 190, 190), ("pro", 2499, 530, 530), ("max", 4999, 1170, 1170)])
        self.assertEqual([p["credits"] for p in pricing.v2_plans(0.20)], [150, 420, 930])
        self.assertEqual(pricing.v2_pack("starter", 0.20)["credits"], 70)
        with mock.patch.object(pricing, "VAT_RATE", 0.20):               # the knob is the default
            self.assertEqual([p["credits"] for p in pricing.v2_plans()], [150, 420, 930])

    def test_net_is_the_price_without_vat_minus_stripes_fee_on_everything_charged(self):
        self.assertAlmostEqual(pricing.net_cents(999), 999 - (999 * 0.014 + 25))
        # VAT_RATE is a share of the price paid — the 2027 prices' setting, one meaning for both.
        self.assertAlmostEqual(pricing.net_cents(999, 0.20), 999 * 0.8 - (999 * 0.014 + 25))

    def test_prices_end_in_99_and_a_bigger_plan_is_cheaper_per_credit(self):
        items = list(pricing.CREDITS_V2_PLANS.values()) + list(pricing.CREDITS_V2_PACKS.values())
        self.assertTrue(all(i["price_cents"] % 100 == 99 for i in items))
        per_credit = [p["amount_cents"] / p["credits"] for p in pricing.v2_plans()]
        self.assertEqual(per_credit, sorted(per_credit, reverse=True))
        self.assertLess(per_credit[0], pricing.v2_pack("starter")["amount_cents"] / pricing.v2_pack("starter")["credits"])
        self.assertTrue(all(p["credits"] % pricing.CREDITS_V2_CREDIT_STEP == 0 for p in pricing.v2_plans()))

    def test_a_plan_is_known_by_its_credits_and_price(self):
        self.assertEqual(pricing.v2_plan_key(530, 2499), "pro")
        self.assertIsNone(pricing.v2_plan_key(530, 2500))
        self.assertIsNone(pricing.v2_plan_key(50, 1600))

    def test_a_knob_that_is_not_a_sane_number_is_the_default(self):
        for raw, expected in (("0.08", 0.08), ("abc", 0.05), ("0", 0.05), ("-1", 0.05), ("99", 0.05), ("", 0.05)):
            with mock.patch.dict(os.environ, {"CREDIT_VALUE_EUR": raw}):
                self.assertEqual(pricing._knob("CREDIT_VALUE_EUR", 0.05, 0.001, 10), expected, raw)
        # VAT_RATE is read with the 2027 prices (pricing._vat_rate): a value
        # that is not a share of the price stops the server instead.
        self.assertEqual([pricing._vat_rate(raw) for raw in (None, "", "0", "0.2")], [0.0, 0.0, 0.0, 0.2])
        for raw in ("1", "20", "-0.1", "abc"):
            with self.assertRaises(ValueError, msg=raw):
                pricing._vat_rate(raw)


# ─── Beside the 2027 prices ───────────────────────────────────────────────────

class Prices2027Test(V2Case):
    """PRICES_2027* (pricing.py, test_prices_2027.py) re-price the old credit
    from the same date. Both flags may be set: the 2027 prices run for as long
    as the server is not on credits v2, and from the switch v2's catalog is the
    only one — no price of the old unit beside it."""

    def setUp(self):
        super().setUp()
        for patcher in (mock.patch.dict(os.environ, {"PRICES_2027_ENABLED": "1", "CHRISTMAS_ENABLED": "",
                                                     "BLACK_FRIDAY_ENABLED": ""}),
                        mock.patch.dict(pricing.PRICES_2027, {"cost_avg": 0.12, "cost_p90": 0.25}),
                        mock.patch.object(pricing, "PRICES_2027_STARTS_AT", PAST)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_the_2027_prices_run_until_the_server_has_switched(self):
        self.assertEqual(pricing.prices_2027_status(), "live")
        self.assertEqual(pricing.current_price_cents("builder"), pricing.pack_price_2027_cents("builder"))
        self.assertGreater(pricing.current_price_cents("builder"), pricing.CREDIT_PACKS["builder"]["regular_cents"])
        catalog = pricing.catalog()
        self.assertTrue(catalog["prices_2027"]["active"])
        self.assertNotIn("credits_v2", catalog)
        # Scheduled, not switched: still the 2027 prices, and the page is told when v2 starts.
        self.enable(FUTURE)
        self.assertFalse(credits_v2.ensure(self.db))
        self.assertEqual((pricing.prices_2027_status(), pricing.catalog()["credits_v2"]["status"]), ("live", "scheduled"))

    def test_credits_v2_replaces_them_from_the_switch(self):
        self.go_live()
        self.assertEqual((pricing.prices_2027_status(), pricing.prices_2027_active()), ("off", False))
        self.assertEqual(pricing.current_price_cents("starter"), pricing.CREDITS_V2_PACKS["starter"]["price_cents"])
        self.assertEqual(pricing.subscription_price_cents(530), 2499)
        catalog = pricing.catalog()
        self.assertEqual(catalog["credits_v2"]["status"], "live")
        self.assertNotIn("prices_2027", catalog)
        self.assertNotIn("builder", catalog)

    def test_a_plan_from_before_is_a_legacy_plan_not_a_kept_2026_rate(self):
        user = make_user(self.db)
        self.db.add(Subscription(id="legacy", user_id=user.id, status="active", credits_per_month=50,
                                 amount_cents=1600, currency="eur", stripe_subscription_id="sub_1",
                                 allowed_plans=json.dumps([[50, 1600]]), terms_version="2026-10-18",
                                 refund_policy_version=REFUND_POLICY_VERSION, consent_text="c",
                                 accepted_at=datetime.utcnow(), created_at=datetime(2019, 6, 1)))
        self.db.commit()
        client = self.client_for(user.id)
        before = client.get("/subscription").json()
        self.assertEqual(before["subscription"]["price_kept_until"],
                         pricing.PRICES_2027_GRACE_ENDS_AT.isoformat().replace("+00:00", "Z"))
        self.assertTrue(before["options"])
        self.assertFalse(before["subscription"]["legacy"])
        by = self.go_live()
        after = client.get("/subscription").json()
        self.assertIsNone(after["subscription"]["price_kept_until"])
        self.assertEqual(after["options"], [])
        self.assertEqual((after["subscription"]["legacy"], after["subscription"]["credits_per_month"],
                          after["subscription"]["amount_cents"]), (True, 50 * by, 1600))
        self.assertEqual(after["subscription"]["legacy_move"]["plan_key"], "basic")


# ─── The floors ───────────────────────────────────────────────────────────────

class FloorTest(unittest.TestCase):
    """On the cost basis this repository ships (data/credits_v2_basis.json)
    and the knobs' defaults: nothing on sale and no action nets below what it
    costs at its p90."""

    def setUp(self):
        patcher = mock.patch.multiple(pricing, CREDIT_VALUE_EUR=0.05, TARGET_MARGIN=0.5, VAT_RATE=0.0)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.actions = pricing.CREDITS_V2_BASIS["actions"]

    def on_sale(self, vat=None):
        return [pricing.v2_pack(k, vat) for k in pricing.CREDITS_V2_PACKS] + pricing.v2_plans(vat)

    def test_the_basis_prices_every_action_the_server_charges(self):
        self.assertEqual(sorted(set(cost_basis_v2.action_keys()) - set(self.actions)), [])
        self.assertTrue(set(pricing.CREDITS_V2_ACTION_KEYS) <= set(self.actions))
        self.assertTrue(all(row["cost_p90_eur"] > 0 for row in self.actions.values()))

    def test_no_action_is_priced_below_its_cost_p90(self):
        """Even paid for with the cheapest credits on sale (the biggest plan's),
        an action's credits bring in more than its p90 costs — at VAT 0 and 0.20."""
        for vat in (0.0, 0.20):
            floor = pricing.v2_floor_per_credit(vat)
            for key, row in self.actions.items():
                credits = pricing.credits_for_cost(row["cost_p90_eur"])
                self.assertGreaterEqual(credits * pricing.credit_cost_eur() + 1e-9, row["cost_p90_eur"], key)
                self.assertGreaterEqual(credits * floor + 1e-9, row["cost_p90_eur"], (key, vat))

    def test_no_pack_or_plan_nets_less_per_credit_than_a_credit_costs_to_serve(self):
        for vat in (0.0, 0.20):
            for item in self.on_sale(vat):
                self.assertGreater(item["credits"], 0, item["key"])
                net = pricing.net_per_credit_v2(item["amount_cents"], item["credits"], vat)
                self.assertGreaterEqual(net, pricing.credit_cost_eur(), (item["key"], vat))
                margin = 1 - pricing.credit_cost_eur() / net
                self.assertGreaterEqual(margin, pricing.CREDITS_V2_MIN_MARGIN, (item["key"], vat))

    def test_the_first_purchase_with_the_new_buyer_bonus_still_covers_its_credits(self):
        bonus = main.LAUNCH_BONUS_CREDITS * pricing.v2_standard_build_credits()
        for vat in (0.0, 0.20):
            for item in self.on_sale(vat):
                net = pricing.net_per_credit_v2(item["amount_cents"], item["credits"] + bonus, vat)
                self.assertGreaterEqual(net, pricing.credit_cost_eur(), (item["key"], vat))

    def test_every_margin_is_a_sane_one(self):
        for cfg in list(pricing.CREDITS_V2_PLANS.values()) + list(pricing.CREDITS_V2_PACKS.values()):
            margin = pricing.TARGET_MARGIN if cfg["margin"] is None else cfg["margin"]
            self.assertTrue(pricing.CREDITS_V2_MIN_MARGIN <= margin < 1, cfg)

    def test_a_metered_charge_is_never_below_what_the_run_cost_nor_above_its_quote(self):
        self.assertGreaterEqual(pricing.v2_metered_load(), 0)
        for key, row in self.actions.items():
            if key.split(":")[0] not in pricing.CREDITS_V2_METERED:
                continue
            quote = pricing.credits_for_cost(row["cost_p90_eur"])
            for share in (0.01, 0.2, 0.5, 0.9, 1.0, 1.5, 4.0):
                cost = row["cost_p90_eur"] * share
                charged = pricing.metered_charge(quote, cost)
                self.assertLessEqual(charged, quote, (key, share))
                if charged < quote:      # under the cap the run is covered, failed runs' share included
                    self.assertGreaterEqual(charged * pricing.credit_cost_eur() + 1e-9,
                                            cost * (1 + pricing.v2_metered_load()), (key, share))

    def test_a_bigger_input_is_never_quoted_less(self):
        for family, brackets in (("fix:standard", cost_basis_v2.fix_brackets_bytes("standard")),
                                 ("fix:pro", cost_basis_v2.fix_brackets_bytes("pro")),
                                 ("convert:standard", cost_basis_v2.CONVERT_BRACKETS["standard"]),
                                 ("fix:plus", cost_basis_v2.fix_brackets_bytes("plus")),
                                 ("convert:plus", cost_basis_v2.CONVERT_BRACKETS["plus"])):
            quotes = [pricing.v2_action_credits(f"{family}@{b}") for b in brackets]
            self.assertEqual(quotes, sorted(quotes), family)
        for tier in model_tiers.TIERS:
            self.assertGreaterEqual(pricing.v2_action_credits(f"screenshot:{tier}"),
                                    pricing.v2_action_credits(f"build:{tier}"))
        tiers = [pricing.v2_action_credits(f"build:{t}") for t in ("standard", "plus", "pro")]
        self.assertEqual(tiers, sorted(tiers))

    def test_a_build_in_parts_is_never_quoted_below_one_generation(self):
        pricing.set_credits_v2_live(True)
        self.addCleanup(pricing.set_credits_v2_live, False)
        for tier in model_tiers.TIERS:
            for tokens in (1, 40_000, 400_000):
                quote = credits_v2.parts_price(tier, 99, tokens)
                self.assertGreaterEqual(quote, credits_v2.build_price(tier))
                cost = model_tiers.staged_cost_usd(tier, tokens) * admin_metrics.USD_TO_EUR
                self.assertGreaterEqual(quote * pricing.credit_cost_eur() + 1e-9, cost, (tier, tokens))

    def test_the_signup_bonus_and_one_old_credit_are_one_standard_build(self):
        pricing.set_credits_v2_live(True)
        self.addCleanup(pricing.set_credits_v2_live, False)
        self.assertEqual(main._signup_credits(), main.SIGNUP_FREE_CREDITS * credits_v2.build_price("standard"))
        self.assertEqual(credits_v2.old_credit(), pricing.v2_action_credits("build:standard"))
        self.assertEqual(pricing.v2_catalog()["signup_credits"], credits_v2.build_price("standard"))

    def test_the_cost_guards_still_run_on_real_money(self):
        """model_tiers' own credits size the fix retry and the build-in-parts
        budget; those are spend ceilings and do not move with the unit."""
        pricing.set_credits_v2_live(True)
        self.addCleanup(pricing.set_credits_v2_live, False)
        self.assertEqual(model_tiers.fix_credits("standard", 60_000), 1)
        self.assertEqual(model_tiers.tier_credits("pro"), model_tiers.TIERS["pro"]["credits"])


# ─── The migration ────────────────────────────────────────────────────────────

class MigrationTest(V2Case):
    def seed(self):
        a = make_user(self.db, "a@test.io", credits=7)
        b = make_user(self.db, "b@test.io", credits=0, trial_credits=5,
                      trial_expires_at=datetime.utcnow() + timedelta(days=3))
        c = make_user(self.db, "c@test.io", credits=2)
        give_sub(self.db, c, fresh=30, carry=4, plan=50)
        d = make_user(self.db, "d@test.io", credits=0)
        return a, b, c, d

    def test_a_dry_run_reads_and_writes_nothing(self):
        a, b, c, d = self.seed()
        by = pricing.v2_standard_build_credits()
        report = credits_v2.plan(self.db, accounts=2)
        self.assertEqual((report["factor"], report["accounts"]), (by, 3))
        self.assertEqual(report["buckets"]["credits"], {"before": 9, "after": 9 * by})
        self.assertEqual(report["buckets"]["trial_credits"], {"before": 5, "after": 5 * by})
        self.assertEqual(report["buckets"]["sub_credits"], {"before": 30, "after": 30 * by})
        self.assertEqual((report["credits_before"], report["credits_after"]), (48, 48 * by))
        self.assertEqual([r["user_id"] for r in report["largest"]], [c.id, a.id])
        self.assertNotIn("email", json.dumps(report))
        self.assertEqual(wallet(self.db, c.id), (0, 4, 30, 2))
        self.assertEqual((self.db.query(CreditsV2State).count(), self.db.query(CreditLedger).count()), (0, 0))

    def test_every_bucket_is_multiplied_and_nobody_loses_a_build(self):
        a, b, c, d = self.seed()
        before = {u.id: wallet(self.db, u.id) for u in (a, b, c, d)}
        by = self.go_live()
        price = credits_v2.build_price("standard")
        self.assertGreaterEqual(by, 1)
        for user_id, old in before.items():
            new = wallet(self.db, user_id)
            self.assertEqual(new, tuple(v * by for v in old))
            for was, now in zip(old, new):
                self.assertGreaterEqual(now // price, was, "fewer Standard builds than before")
        self.db.expire_all()
        self.assertEqual(self.db.get(User, c.id).sub_plan_credits, 50 * by)     # the carry-over cap moves with it
        self.assertEqual(wallet(self.db, d.id), (0, 0, 0, 0))

    def test_the_factor_is_the_standard_builds_price_rounded_up(self):
        for p90, by in ((0.01, 1), (0.025, 1), (0.026, 2), (0.2326, 10), (0.31, 13)):
            basis = dict(BASIS, actions=dict(BASIS["actions"], **{"build:standard": {"cost_p90_eur": p90}}))
            with mock.patch.object(pricing, "CREDITS_V2_BASIS", basis):
                self.assertEqual(credits_v2.plan(self.db)["factor"], by, p90)

    def test_the_ledger_says_what_each_account_held_and_holds(self):
        a, b, c, d = self.seed()
        self.db.add(CreditLedger(user_id=a.id, delta=1, reason=main.SIGNUP_BONUS_REASON))   # an entry from before
        self.db.commit()
        by = self.go_live()
        rows = {r.user_id: r for r in self.db.query(CreditLedger).filter_by(reason=credits_v2.MIGRATION_REASON)}
        self.assertEqual(sorted(rows), [a.id, b.id, c.id])                 # an empty account gets none
        self.assertEqual(rows[a.id].delta, 7 * (by - 1))
        self.assertEqual(rows[a.id].unit, 2)
        self.assertEqual(json.loads(rows[c.id].note), {"factor": by, "credits": [2, 2 * by],
                                                        "sub_credits": [30, 30 * by], "sub_carry_credits": [4, 4 * by]})
        old = self.db.query(CreditLedger).filter_by(reason=main.SIGNUP_BONUS_REASON).one()
        self.assertEqual((old.delta, old.unit), (1, 1))                    # readable as it was written
        state = self.db.query(CreditsV2State).one()
        self.assertEqual((state.id, state.factor), (1, by))
        self.assertEqual(json.loads(state.report)["credits_after"], 48 * by)
        self.assertEqual((state.credit_value_eur, state.target_margin), ("0.05", "0.5"))

    def test_twice_is_once(self):
        a, *_ = self.seed()
        by = self.go_live()
        again = credits_v2.migrate(self.db)
        self.assertEqual((again["already"], again["factor"]), (True, by))
        self.assertEqual(wallet(self.db, a.id)[3], 7 * by)
        self.assertEqual(self.db.query(CreditLedger).filter_by(reason=credits_v2.MIGRATION_REASON).count(), 3)
        self.assertEqual(self.db.query(CreditsV2State).count(), 1)

    def test_two_servers_at_once_convert_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            url = f"sqlite:///{os.path.join(tmp, 'race.db')}"
            setup = make_session(url)
            uid = make_user(setup, credits=7).id
            by = pricing.v2_standard_build_credits()
            setup.close()

            def convert(_):
                db = make_session(url)
                try:
                    return credits_v2.migrate(db)
                finally:
                    db.close()
            with self.assertLogs("rpforge", level="WARNING"):
                with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                    results = list(pool.map(convert, range(4)))
            self.assertEqual(sum(1 for r in results if not r.get("already")), 1)
            check = make_session(url)
            self.assertEqual(wallet(check, uid)[3], 7 * by)
            self.assertEqual(check.query(CreditLedger).count(), 1)
            check.close()

    def test_a_failed_conversion_changes_nothing(self):
        a, *_ = self.seed()
        self.enable()
        with mock.patch.object(credits_v2, "plan", side_effect=RuntimeError("database went away")):
            with self.assertLogs("rpforge", level="ERROR"):
                self.assertFalse(credits_v2.ensure(self.db))
        self.assertFalse(credits_v2.live())
        self.assertEqual((wallet(self.db, a.id)[3], self.db.query(CreditsV2State).count()), (7, 0))

    def test_plans_from_before_are_rescaled_with_their_price_lock(self):
        user = make_user(self.db, credits=0)
        self.db.add(Subscription(id="legacy", user_id=user.id, status="active", credits_per_month=50,
                                 amount_cents=1600, currency="eur", allowed_plans=json.dumps([[50, 1600], [80, 2560]]),
                                 stripe_subscription_id="sub_1"))
        self.db.commit()
        by = self.go_live()
        self.db.expire_all()
        row = self.db.get(Subscription, "legacy")
        self.assertEqual((row.credits_per_month, row.amount_cents, row.plan_key), (50 * by, 1600, None))
        self.assertEqual(json.loads(row.allowed_plans), [[50 * by, 1600], [80 * by, 2560]])

    def test_a_hold_taken_before_and_released_after_comes_back_converted(self):
        user = make_user(self.db, credits=5)
        give_sub(self.db, user, fresh=3, carry=1)
        hold = main._reserve_credits(self.db, user, 6, tier="advanced")      # carry 1, fresh 3, pack 2
        self.assertEqual((hold.unit, wallet(self.db, user.id)), (1, (0, 0, 0, 3)))
        by = self.go_live()
        self.assertEqual(wallet(self.db, user.id), (0, 0, 0, 3 * by))
        main._refund_credits(self.db, self.db.get(User, user.id), 6, trial=hold)
        self.assertEqual(wallet(self.db, user.id), (0, 1 * by, 3 * by, 5 * by))
        with self.assertLogs("rpforge", level="ERROR"):                      # and only once
            main._refund_credits(self.db, self.db.get(User, user.id), 6, trial=hold)
        self.assertEqual(wallet(self.db, user.id), (0, 1 * by, 3 * by, 5 * by))

    def test_a_hold_taken_before_and_kept_after_is_one_old_charge(self):
        user = make_user(self.db, credits=5)
        hold = main._reserve_credits(self.db, user, 1, tier="standard")
        by = self.go_live()
        gen = main._save_generation(self.db, self.db.get(User, user.id), "convert", {}, RESULT, credits_cost=1,
                                    model=RESULT["model"], usage=RESULT["usage"], trial=hold,
                                    metered_min=main._metered_min("convert"))
        self.assertEqual((gen.credits_charged, gen.credit_unit, gen.credits_quoted), (1, 1, None))   # never metered
        self.assertEqual(wallet(self.db, user.id)[3], 4 * by)
        self.assertEqual(credits_v2.to_live(gen.credits_charged, gen.credit_unit), by)

    def test_a_hold_taken_before_and_swept_after_comes_back_converted(self):
        user = make_user(self.db, credits=5)
        main._reserve_credits(self.db, user, 2, tier="standard")
        by = self.go_live()
        credit_holds.sweep(self.db, now=datetime.utcnow() + credit_holds.STALE_AFTER + timedelta(minutes=1))
        self.assertEqual(wallet(self.db, user.id)[3], 5 * by)
        row = self.db.query(CreditHold).one()
        self.assertEqual((row.status, row.reason, row.unit), ("released", "swept", 1))

    def checkout_event(self, purchase, **meta):
        return {"id": "evt_1", "type": "checkout.session.completed", "created": 1798761600, "data": {"object": {
            "id": "cs_1", "payment_status": "paid", "mode": "payment", "amount_total": purchase.amount,
            "currency": "eur", "payment_intent": "pi_1", "customer": "cus_1",
            "metadata": {"user_id": str(purchase.user_id), "pack": purchase.pack, "purchase_id": purchase.id,
                         "credits": str(purchase.credits_purchased), "bonus_credits": "0", **meta}}}}

    def test_a_checkout_opened_before_and_paid_after_grants_what_its_credits_became(self):
        user = make_user(self.db, credits=1)
        purchase = Purchase(id="p1", user_id=user.id, pack="builder", credits_purchased=50, amount=1999,
                            currency="eur", stripe_session_id="cs_1")
        self.db.add(purchase)
        self.db.commit()
        event = self.checkout_event(purchase)
        by = self.go_live()
        with mock.patch.object(main, "LAUNCH_BONUS_LIMIT", 0):
            self.assertTrue(main._apply_credit_purchase(self.db, event))
        self.db.expire_all()
        row = self.db.get(Purchase, "p1")
        self.assertEqual((row.credits_purchased, row.credits_granted, row.credit_unit), (50 * by, 50 * by, 2))
        self.assertEqual(wallet(self.db, user.id)[3], (1 + 50) * by)
        self.assertFalse(main._apply_credit_purchase(self.db, event))        # delivered twice: once
        self.assertEqual(wallet(self.db, user.id)[3], (1 + 50) * by)

    def test_a_purchase_from_before_refunded_after_takes_back_what_it_became(self):
        user = make_user(self.db, credits=10)
        self.db.add(Purchase(id="p1", user_id=user.id, pack="starter", credits_purchased=10, amount=499,
                             currency="eur", payment_status="paid", credits_granted=10, bonus_credits=0,
                             stripe_payment_intent_id="pi_1", granted_at=datetime.utcnow()))
        self.db.commit()
        by = self.go_live()
        event = {"id": "evt_r", "type": "charge.refunded",
                 "data": {"object": {"payment_intent": "pi_1", "refunded": True}}}
        with self.assertLogs("rpforge", level="WARNING"):
            self.assertTrue(asyncio.run(main._apply_payment_reversal(self.db, event)))
        self.assertEqual(wallet(self.db, user.id)[3], 0)
        row = self.db.query(CreditLedger).filter_by(reason=main.REFUND_REASON).one()
        self.assertEqual((row.delta, row.unit), (-10 * by, 2))

    def test_the_new_buyer_bonus_is_three_standard_builds_in_either_unit(self):
        self.assertEqual(main._launch_bonus_credits(), main.LAUNCH_BONUS_CREDITS)
        by = self.go_live()
        self.assertEqual(main._launch_bonus_credits(), main.LAUNCH_BONUS_CREDITS * by)
        user = make_user(self.db)
        self.assertEqual(main._maybe_launch_bonus(self.db, user, "evt_b"), main.LAUNCH_BONUS_CREDITS * by)
        self.db.commit()
        from models import LaunchBonus
        self.assertEqual(self.db.query(LaunchBonus).one().unit, 2)

    def test_an_admin_trial_is_counted_in_standard_builds(self):
        admin = make_user(self.db, "admin@test.io", is_admin=True)
        tester = make_user(self.db, "tester@test.io")
        by = self.go_live()
        client = self.client_for(admin.id)
        trust_admin_session(main)
        self.addCleanup(main.app.dependency_overrides.clear)
        r = client.post("/admin/grant-trial", json={"email": tester.email, "credits": 5, "days": 7})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["trial_credits"], 5 * by)
        self.assertEqual(wallet(self.db, tester.id)[0], 5 * by)


class MigrationToolTest(V2Case):
    """tools/migrate_credits_v2.py against a file database of its own."""

    def run_tool(self, url, *args, **env):
        base = {k: v for k, v in os.environ.items() if not k.startswith("CREDITS_V2")}
        base.update({"DATABASE_URL": url, "JWT_SECRET": os.environ.get("JWT_SECRET", "x" * 48), **env})
        return subprocess.run([sys.executable, os.path.join(BACKEND, "tools", "migrate_credits_v2.py"), *args],
                              capture_output=True, text=True, cwd=BACKEND, env=base, timeout=120)

    def test_dry_run_then_a_refused_apply_then_the_conversion_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            url = f"sqlite:///{os.path.join(tmp, 'tool.db')}"
            db = make_session(url)
            uid = make_user(db, "owner@secret.io", credits=7).id
            db.close()
            out_file = os.path.join(tmp, "report.md")

            dry = self.run_tool(url, "--out", out_file)
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertIn("DRY RUN (nothing was written)", dry.stdout)
            self.assertIn("1 old credit →", dry.stdout)
            self.assertNotIn("owner@secret.io", dry.stdout)                # ids and sums only
            with open(out_file) as f:
                self.assertIn("| Pack credits (never expire) | 7 |", f.read())
            db = make_session(url)
            self.assertEqual((wallet(db, uid)[3], db.query(CreditsV2State).count()), (7, 0))
            db.close()

            refused = self.run_tool(url, "--apply")                         # the flag is off
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("Refused", refused.stderr)
            provisional = self.run_tool(url, "--apply", CREDITS_V2_ENABLED="1",
                                        CREDITS_V2_STARTS_AT="2020-01-01T00:00:00")
            if not pricing.load_cost_basis()["measured"]:                   # the basis this repo ships
                self.assertNotEqual(provisional.returncode, 0)
                self.assertIn("provisional", provisional.stderr)
            db = make_session(url)
            self.assertEqual(wallet(db, uid)[3], 7 if not pricing.load_cost_basis()["measured"] else wallet(db, uid)[3])
            db.close()

            env = {"CREDITS_V2_ENABLED": "1", "CREDITS_V2_STARTS_AT": "2020-01-01T00:00:00",
                   "CREDITS_V2_ALLOW_PROVISIONAL": "1"}
            applied = self.run_tool(url, "--apply", **env)
            self.assertEqual(applied.returncode, 0, applied.stderr)
            db = make_session(url)
            by = db.query(CreditsV2State).one().factor
            self.assertEqual(wallet(db, uid)[3], 7 * by)
            db.close()
            again = self.run_tool(url, "--apply", **env)
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertIn("Already converted", again.stderr)
            db = make_session(url)
            self.assertEqual(wallet(db, uid)[3], 7 * by)
            db.close()


class MoveSubscribersTest(V2Case):
    """tools/move_subscribers_v2.py: where a plan from before goes after the
    grace date. Its dry run never writes and never calls Stripe."""

    def setUp(self):
        super().setUp()
        import importlib.util
        spec = importlib.util.spec_from_file_location("move_subscribers_v2",
                                                      os.path.join(BACKEND, "tools", "move_subscribers_v2.py"))
        self.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tool)

    def plan(self, ref, credits, cents, **kw):
        self.db.add(Subscription(id=ref, user_id=1, status=kw.pop("status", "active"), credits_per_month=credits,
                                 amount_cents=cents, currency="eur", stripe_subscription_id=f"sub_{ref}",
                                 allowed_plans=json.dumps([[credits, cents]]), **kw))
        self.db.commit()

    def test_a_price_never_goes_up_by_itself(self):
        for cents, key in ((700, None), (998, None), (999, "basic"), (1600, "basic"), (2499, "pro"),
                           (4800, "pro"), (4999, "max"), (15500, "max")):
            to = pricing.v2_plan_for_legacy(cents)
            self.assertEqual(to["key"] if to else None, key, cents)
            if to:
                self.assertLessEqual(to["amount_cents"], cents)
        self.assertEqual(pricing.CREDITS_V2_LEGACY_BELOW_BASIC, "cancel")
        self.assertEqual(pricing.v2_plan_for_legacy(700, "basic")["key"], "basic")   # only with their agreement

    def test_who_moves_where(self):
        self.plan("small", 200, 700)                                   # 20 old credits at €0.35
        self.plan("mid", 500, 1600)
        self.plan("ending", 500, 1600, cancel_at_period_end=True)
        self.plan("new", 530, 2499, plan_key="pro")                    # a v2 plan: not this tool's
        self.plan("dead", 500, 1600, status="canceled")
        found = {m["row"].id: (m["action"], m["to"]["key"] if m["to"] else None) for m in self.tool.moves(self.db)}
        self.assertEqual(found, {"small": ("cancel", None), "mid": ("move", "basic"), "ending": ("ending", None)})
        up = {m["row"].id: (m["action"], m["to"]["key"] if m["to"] else None)
              for m in self.tool.moves(self.db, below_basic="basic")}
        self.assertEqual(up["small"], ("move", "basic"))
        lines = [self.tool.describe(m) for m in self.tool.moves(self.db)]
        self.assertTrue(any("→ Basic: 190 credits for €9.99 (−€6.01 a month)" in line for line in lines), lines)
        self.assertEqual(self.db.get(Subscription, "mid").plan_key, None)   # nothing written by looking

    def test_a_move_joins_the_price_lock_before_stripe_is_told(self):
        self.plan("mid", 500, 1600)
        seen = []
        import stripe_handler

        def change(sub_id, credits, cents):
            seen.append((sub_id, credits, cents, json.loads(self.db.get(Subscription, "mid").allowed_plans)))
        with mock.patch.object(stripe_handler, "schedule_plan_change", change):
            self.tool.apply_move(self.db, self.tool.moves(self.db)[0])
        self.assertEqual(seen, [("sub_mid", 190, 999, [[500, 1600], [190, 999]])])
        row = self.db.get(Subscription, "mid")
        self.assertEqual((row.plan_key, row.credits_per_month, row.amount_cents), ("basic", 190, 999))
        self.assertEqual(self.tool.moves(self.db), [])                 # moved once


# ─── The quote cap ────────────────────────────────────────────────────────────

SONNET = model_tiers.TIERS["standard"]["model"]


def usage_costing(eur, model=SONNET):
    """A token usage whose cost is about `eur` at `model`'s output price."""
    per_token = model_tiers.PRICING[model]["output"] / 1_000_000 * admin_metrics.USD_TO_EUR
    return {"output_tokens": int(eur / per_token)}


class QuoteCapTest(V2Case):
    def setUp(self):
        super().setUp()
        self.uid = make_user(self.db, credits=0).id
        self.by = self.go_live()
        self.db.query(User).filter(User.id == self.uid).update({User.credits: 100}, synchronize_session=False)
        self.db.commit()

    def run_metered(self, quote, usage, minimum=1, output=RESULT, action="fix", tier="standard"):
        hold = main._reserve_credits(self.db, self.db.get(User, self.uid), quote, tier=tier)
        self.assertEqual(hold.unit, 2)
        return main._save_generation(self.db, self.db.get(User, self.uid), action, {}, output, credits_cost=quote,
                                     model=SONNET, usage=usage, trial=hold,
                                     metered_min=main._metered_min(action, minimum))

    def test_a_cheap_run_is_charged_what_it_cost_and_the_rest_goes_back(self):
        gen = self.run_metered(11, usage_costing(0.05))
        self.assertEqual(gen.credits_charged, pricing.credits_for_cost(0.05 * 1.1))     # 3 credits
        self.assertEqual((gen.credits_quoted, gen.credit_unit), (11, 2))
        self.assertEqual(wallet(self.db, self.uid)[3], 100 - gen.credits_charged)
        row = self.db.query(CreditHold).one()
        self.assertEqual((row.status, row.cost, row.charged, row.generation_id), ("kept", 11, gen.credits_charged, gen.id))

    def test_an_expensive_run_is_never_charged_above_its_quote(self):
        for eur in (0.275, 0.5, 5.0, 500.0):
            gen = self.run_metered(11, usage_costing(eur))
            self.assertEqual(gen.credits_charged, 11, eur)
        self.assertEqual(wallet(self.db, self.uid)[3], 100 - 44)

    def test_the_charge_is_never_below_the_minimum(self):
        self.assertEqual(self.run_metered(11, {"output_tokens": 1}).credits_charged, 1)
        self.assertEqual(self.run_metered(60, {"output_tokens": 1}, minimum=39, action="parts").credits_charged, 39)
        self.assertEqual(self.run_metered(5, {"output_tokens": 1}, minimum=39, action="parts").credits_charged, 5)

    def test_a_run_without_recorded_usage_is_charged_its_quote(self):
        self.assertEqual(self.run_metered(11, None).credits_charged, 11)
        self.assertEqual(self.run_metered(11, {}).credits_charged, 11)

    def test_a_failed_run_costs_nothing(self):
        gen = self.run_metered(11, usage_costing(0.2), output=None)
        self.assertEqual((gen.credits_charged, gen.credits_quoted), (0, 11))
        self.assertEqual(wallet(self.db, self.uid)[3], 100)
        self.assertEqual(self.db.query(CreditHold).one().status, "released")

    def test_a_flat_action_is_charged_its_price_whatever_it_cost(self):
        price = credits_v2.build_price("standard")
        hold = main._reserve_credits(self.db, self.db.get(User, self.uid), price, tier="standard")
        gen = main._save_generation(self.db, self.db.get(User, self.uid), "script", {}, RESULT, credits_cost=price,
                                    model=SONNET, usage={"output_tokens": 1}, trial=hold)
        self.assertEqual((gen.credits_charged, gen.credits_quoted), (price, price))
        self.assertIsNone(main._metered_min("build"))
        self.assertEqual(main._metered_min("fix"), 1)

    def test_the_rest_goes_back_to_the_buckets_it_came_from_packs_first(self):
        give_sub(self.db, self.db.get(User, self.uid), fresh=4, carry=2)
        hold = main._reserve_credits(self.db, self.db.get(User, self.uid), 11, tier="standard")
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 95))                  # carry 2, fresh 4, pack 5
        gen = main._save_generation(self.db, self.db.get(User, self.uid), "fix", {}, RESULT, credits_cost=11,
                                    model=SONNET, usage=usage_costing(0.05), trial=hold,
                                    metered_min=main._metered_min("fix"))
        self.assertEqual(gen.credits_charged, 3)
        # Charged in spend order — carried, then this month's — so what comes
        # back is the pack's 5 and 3 of this month's.
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 3, 100))

    def test_a_trial_hold_goes_back_to_the_trial(self):
        self.db.query(User).filter(User.id == self.uid).update({
            User.trial_credits: 20, User.trial_expires_at: datetime.utcnow() + timedelta(days=3)},
            synchronize_session=False)
        self.db.commit()
        hold = main._reserve_credits(self.db, self.db.get(User, self.uid), 11, tier="standard")
        self.assertEqual(hold.bucket, "trial")
        main._save_generation(self.db, self.db.get(User, self.uid), "fix", {}, RESULT, credits_cost=11,
                              model=SONNET, usage=usage_costing(0.05), trial=hold, metered_min=1)
        self.assertEqual(wallet(self.db, self.uid), (17, 0, 0, 100))

    def test_what_remains_of_a_hold(self):
        hold = credit_holds.Hold(1, 10, 0, 3, 4, 3, 2)
        back = credit_holds.remainder(hold, 4)
        self.assertEqual((back.trial, back.carry, back.fresh, back.paid), (0, 0, 3, 3))
        self.assertEqual(credit_holds.remainder(hold, 10).cost, 0)
        self.assertEqual(credit_holds.remainder(hold, 0).cost, 10)

    def test_the_sweeper_finds_a_partly_kept_hold_settled(self):
        self.run_metered(11, usage_costing(0.05))
        credit_holds.sweep(self.db, now=datetime.utcnow() + credit_holds.STALE_AFTER + timedelta(minutes=1))
        self.assertEqual(wallet(self.db, self.uid)[3], 97)

    # ── through the chat ──

    def chat(self, client, **body):
        cid = client.post("/chat/conversations", json={}).json()["id"]
        return client.post(f"/chat/conversations/{cid}/message", json=body)

    def convert(self, usage, **over):
        async def stream(code, from_framework, to_framework, model=None, note="", credits=None, in_parts=False, cap_usd=None):
            yield "chunk", "=== server.lua ===\n"
            yield "done", {"title": "conv", "from_framework": from_framework, "to_framework": to_framework,
                           "files": [{"name": "server.lua", "language": "lua", "content": "print(2)"}],
                           "truncated": False, "validated": True, "validation_errors": [],
                           "model": model, "usage": usage}
        client = self.client_for(self.uid)
        body = {"action": "convert", "code": "ESX = exports['es_extended']:getSharedObject()",
                "from_framework": "ESX", "framework": "QBCore", **over}
        with mock.patch.object(main, "stream_convert_script", stream):
            return self.chat(client, **body)

    def test_a_conversion_is_quoted_by_size_and_charged_by_usage(self):
        quote = credits_v2.convert_price("standard", 100)
        self.assertGreater(quote, 1)
        r = self.convert({"output_tokens": 100}, expected_credits=quote)
        self.assertEqual(r.status_code, 200, r.text)
        done = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")][-1]
        self.assertEqual((done["type"], done["credits_charged"], done["credits_quoted"]), ("done", 1, quote))
        self.assertEqual(wallet(self.db, self.uid)[3], 99)
        gen = self.db.query(Generation).filter_by(type="convert").one()
        self.assertEqual((gen.credits_charged, gen.credits_quoted, gen.credit_unit), (1, quote, 2))

    def test_a_conversion_that_cost_more_than_its_quote_is_charged_the_quote(self):
        quote = credits_v2.convert_price("standard", 100)
        r = self.convert(usage_costing(50.0), expected_credits=quote)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(wallet(self.db, self.uid)[3], 100 - quote)

    def test_a_price_below_the_real_one_is_refused_before_any_hold(self):
        quote = credits_v2.convert_price("standard", 100)
        r = self.convert({"output_tokens": 100}, expected_credits=quote - 1)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(r.json()["detail"]["error"], "price_changed")
        self.assertEqual((wallet(self.db, self.uid)[3], self.db.query(CreditHold).count()), (100, 0))

    def test_a_price_above_the_real_one_runs_at_the_real_one(self):
        quote = credits_v2.convert_price("standard", 100)
        r = self.convert(usage_costing(50.0), expected_credits=quote + 7)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(wallet(self.db, self.uid)[3], 100 - quote)

    def test_a_build_is_held_and_charged_at_the_tiers_price(self):
        async def stream(*args, model=None, **kwargs):
            yield "chunk", "=== fxmanifest.lua ===\n"
            yield "committed", None
            yield "done", dict(RESULT, model=model)
        price = credits_v2.build_price("standard")
        client = self.client_for(self.uid)
        with mock.patch.object(main, "stream_generate_script", stream):
            r = self.chat(client, action="build", text="a drug lab with a small menu", framework="QBCore",
                          expected_credits=price)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(wallet(self.db, self.uid)[3], 100 - price)
        gen = self.db.query(Generation).filter_by(type="script").one()
        self.assertEqual((gen.credits_charged, gen.credits_quoted, gen.credit_unit), (price, price, 2))

    def test_too_few_credits_is_a_402_at_the_new_price(self):
        self.db.query(User).filter(User.id == self.uid).update({User.credits: 1}, synchronize_session=False)
        self.db.commit()
        client = self.client_for(self.uid)
        r = self.chat(client, action="build", text="a drug lab with a small menu", framework="QBCore")
        self.assertEqual(r.status_code, 402, r.text)
        self.assertEqual(wallet(self.db, self.uid)[3], 1)

    def test_design_mode_and_the_handling_tuner_cost_their_own_actions(self):
        self.assertEqual(credits_v2.ui_price("edit"), pricing.v2_action_credits("ui_edit"))
        self.assertEqual(credits_v2.ui_price("redesign"), pricing.v2_action_credits("ui_redesign"))
        self.assertEqual(credits_v2.ui_price("restyle"), pricing.v2_action_credits("ui_redesign"))
        self.assertEqual(credits_v2.handling_price(), pricing.v2_action_credits("handling"))

    def test_a_screenshot_build_has_its_own_price(self):
        for tier in model_tiers.TIERS:
            self.assertEqual(credits_v2.build_price(tier, images=True), pricing.v2_action_credits(f"screenshot:{tier}"))

    def test_fix_and_convert_quotes_follow_the_size(self):
        self.assertEqual(credits_v2.fix_price("standard", 60_000), pricing.v2_action_credits("fix:standard@60000"))
        self.assertEqual(credits_v2.fix_price("standard", 60_001), pricing.v2_action_credits("fix:standard@250000"))
        with self.assertRaises(ValueError):
            credits_v2.fix_price("advanced", 10)
        with self.assertRaises(ValueError):
            credits_v2.fix_price("standard", 250_001)
        self.assertEqual(credits_v2.convert_price("standard", 15_001), pricing.v2_action_credits("convert:standard@60000"))
        self.assertEqual(credits_v2.convert_price("plus", 9_999_999), pricing.v2_action_credits("convert:plus@250000"))
        self.assertEqual(credits_v2.convert_price("pro", 10), pricing.v2_action_credits("convert:plus@40000"))


# ─── On sale after the switch ─────────────────────────────────────────────────

class OnSaleTest(V2Case):
    def setUp(self):
        super().setUp()
        self.uid = make_user(self.db, credits=0).id
        self.by = self.go_live()
        self.client = self.client_for(self.uid)

    def test_the_catalog_is_starter_and_three_plans(self):
        body = self.client.get("/credits/packs").json()
        self.assertEqual(body["credits_v2"]["status"], "live")
        self.assertEqual([(p["key"], p["amount_cents"], p["credits"]) for p in body["packs"]], [("starter", 499, 90)])
        self.assertEqual([p["key"] for p in body["plans"]], ["basic", "pro", "max"])
        self.assertEqual(body["rollover_pct"], 100)
        self.assertEqual(body["signup_credits"], self.by)
        self.assertEqual(body["tiers"]["standard"]["credits"], credits_v2.build_price("standard"))
        self.assertEqual(body["credit_value_cents"], 5)
        self.assertIn("legacy_plans_until", body)

    def test_nothing_in_it_is_a_was_or_a_now_price(self):
        raw = json.dumps(self.client.get("/credits/packs").json())
        for word in ("builder", "regular_cents", "launch_cents", "discount", "promo", "was_", "strikethrough",
                     "christmas", "black_friday"):
            self.assertNotIn(word, raw, word)

    def test_the_actions_table_lists_what_common_actions_cost(self):
        rows = {r["key"]: r for r in self.client.get("/credits/packs").json()["actions"]}
        self.assertEqual(rows["build:standard"]["credits"], credits_v2.build_price("standard"))
        self.assertEqual(rows["build:pro"]["credits"], credits_v2.build_price("pro"))
        self.assertEqual((rows["plan"]["credits"], rows["plan"]["up_to"]), (0, False))
        self.assertTrue(rows["fix:standard"]["up_to"] and rows["convert:plus"]["up_to"])
        self.assertFalse(rows["build:standard"]["up_to"])
        self.assertEqual(rows["handling"]["credits"], credits_v2.handling_price())

    def test_the_other_prices_are_the_live_ones_and_say_what_is_metered(self):
        self.assertEqual(self.client.get("/credits/prices").json(), {
            "credits_v2": True, "handling": pricing.v2_action_credits("handling"),
            "ui_edit": pricing.v2_action_credits("ui_edit"), "ui_redesign": pricing.v2_action_credits("ui_redesign"),
            "metered": ["fix", "convert", "parts"], "terms_version": "2027-01-01",
            "starts_at": "2020-01-01T00:00:00Z", "legacy_plans_until": "2027-03-31T21:00:00Z",
            "signup_credits": self.by, "standard_build": self.by})

    def test_a_checkout_agrees_to_the_terms_that_describe_what_it_buys(self):
        """The Terms of 2026-10-18 describe a carry-over of half the plan; a v2
        plan rolls over a whole month. A page still showing the old text is
        told to reload, and the purchase records the version it agreed to."""
        import legal
        self.assertEqual((legal.terms_version(False), legal.terms_version(True)), ("2026-10-18", "2027-01-01"))
        stale = self.client.post("/credits/purchase", json={
            "pack": "starter", "terms_accepted": True, "terms_version": TERMS_VERSION,
            "refund_policy_version": REFUND_POLICY_VERSION, "amount": 499, "credits": 90, "currency": "eur",
            "success_url": "http://localhost:5173/pricing?success=1", "cancel_url": "http://localhost:5173/pricing"})
        self.assertEqual(stale.status_code, 409, stale.text)
        self.assertIn("policies have changed", stale.json()["detail"])

    def test_the_tier_catalog_carries_the_live_prices(self):
        tiers = self.client.get("/models/tiers").json()
        self.assertEqual(tiers["standard"]["credits"], credits_v2.build_price("standard"))
        self.assertEqual(tiers["pro"]["screenshot_credits"], credits_v2.build_price("pro", images=True))
        self.assertEqual(tiers["standard"]["fix"], credits_v2.fix_brackets("standard"))
        self.assertEqual(tiers["plus"]["fix"], credits_v2.fix_brackets("plus"))
        self.assertEqual(tiers["plus"]["convert"], credits_v2.convert_brackets("plus"))
        self.assertIsNone(tiers["pro"]["convert"])

    def purchase(self, pack, credits, amount):
        return self.client.post("/credits/purchase", json={
            "pack": pack, "terms_accepted": True, "terms_version": TERMS_VERSION_V2,
            "refund_policy_version": REFUND_POLICY_VERSION, "amount": amount, "credits": credits,
            "currency": "eur", "success_url": "http://localhost:5173/pricing?success=1",
            "cancel_url": "http://localhost:5173/pricing"})

    def test_the_builder_pack_cannot_be_bought_and_starter_is_sold_in_new_credits(self):
        async def checkout(**kw):
            self.seen = kw
            return {"id": "cs_new", "url": "https://checkout.test/cs_new"}
        with mock.patch.object(main, "create_credit_checkout", checkout):
            self.assertEqual(self.purchase("builder", 50, 1999).status_code, 400)
            self.assertEqual(self.purchase("starter", 10, 499).status_code, 409)      # the old pack's credits
            r = self.purchase("starter", 90, 499)
        self.assertEqual(r.status_code, 200, r.text)
        row = self.db.query(Purchase).one()
        self.assertEqual((row.credits_purchased, row.amount, row.credit_unit, row.promo), (90, 499, 2, None))
        self.assertEqual(row.terms_version, TERMS_VERSION_V2)
        self.assertEqual((self.seen["credit_unit"], self.seen["bonus_credits"]), (2, 0))
        event = {"id": "evt_n", "type": "checkout.session.completed", "created": 1798761600, "data": {"object": {
            "id": "cs_new", "payment_status": "paid", "mode": "payment", "amount_total": 499, "currency": "eur",
            "metadata": {"user_id": str(self.uid), "pack": "starter", "purchase_id": row.id, "credits": "90",
                         "bonus_credits": "0", "credit_unit": "2"}}}}
        with mock.patch.object(main, "LAUNCH_BONUS_LIMIT", 0):
            self.assertTrue(main._apply_credit_purchase(self.db, event))
        self.assertEqual(wallet(self.db, self.uid)[3], 90)                         # not converted again

    def checkout(self, credits, amount):
        return self.client.post("/subscription/checkout", json={
            "credits": credits, "amount": amount, "currency": "eur", "terms_accepted": True,
            "terms_version": TERMS_VERSION_V2, "refund_policy_version": REFUND_POLICY_VERSION,
            "success_url": "http://localhost:5173/pricing?success=1", "cancel_url": "http://localhost:5173/pricing"})

    def test_only_the_three_plans_can_be_started(self):
        seen = {}

        def create(*args, **kwargs):
            seen.update(args=args, kwargs=kwargs)
            return {"id": "cs_sub", "url": "https://checkout.test/cs_sub"}
        with mock.patch.object(main.stripe_handler, "ensure_customer", return_value="cus_1"), \
                mock.patch.object(main.stripe_handler, "create_subscription_checkout", create):
            old = self.checkout(50, 1600)                                              # a size of the old slider
            self.assertEqual(old.status_code, 400, old.text)
            self.assertIn("Basic (190 credits)", old.json()["detail"]["message"])
            self.assertEqual(self.checkout(530, 2400).status_code, 409)                # not the server's price
            r = self.checkout(530, 2499)
        self.assertEqual(r.status_code, 200, r.text)
        row = self.db.query(Subscription).one()
        self.assertEqual((row.plan_key, row.credits_per_month, row.amount_cents), ("pro", 530, 2499))
        self.assertEqual(json.loads(row.allowed_plans), [[530, 2499]])
        self.assertIn("RPForge Pro — 530 credits a month", seen["kwargs"]["description"])
        self.assertIn("roll over once", seen["kwargs"]["description"])

    def grant(self, credits, start, pct=None):
        main._grant_subscription_credits(self.db, self.uid, credits, start, start + timedelta(days=30), carry_pct=pct)
        self.db.commit()

    def test_unused_plan_credits_roll_over_once_up_to_one_month(self):
        start = datetime.utcnow() - timedelta(days=30)
        pct = pricing.CREDITS_V2_ROLLOVER_PCT
        self.grant(190, start, pct)
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 190, 0))
        self.grant(190, start + timedelta(days=30), pct)                               # nothing was used
        self.assertEqual(wallet(self.db, self.uid), (0, 190, 190, 0))              # all of it, capped at a month
        self.grant(190, start + timedelta(days=60), pct)                               # still nothing used
        self.assertEqual(wallet(self.db, self.uid), (0, 190, 190, 0))              # the carried 190 expired
        self.assertEqual(subscriptions.carry_cap(190, pct), 190)

    def test_a_plan_from_before_keeps_its_half_until_it_is_moved(self):
        start = datetime.utcnow() - timedelta(days=30)
        self.grant(500, start)                                                         # 50 old credits × 10
        self.grant(500, start + timedelta(days=30))
        self.assertEqual(wallet(self.db, self.uid), (0, 250, 500, 0))

    def invoice(self, sub_id, credits, amount, reason="subscription_cycle", event="evt_i", inv="in_1"):
        start = int((datetime.utcnow() - timedelta(minutes=5)).timestamp())
        return {"id": event, "type": "invoice.paid", "created": start, "data": {"object": {
            "id": inv, "status": "paid", "subtotal": amount, "amount_paid": amount, "currency": "eur",
            "billing_reason": reason, "customer": "cus_1", "subscription": sub_id,
            "subscription_details": {"metadata": {"user_id": str(self.uid), "sub_ref": "legacy",
                                                  "credits": str(credits)}},
            "lines": {"data": [{"period": {"start": start, "end": start + 30 * 86400}}]}}}}

    def test_a_renewal_of_a_plan_from_before_grants_its_converted_credits(self):
        self.db.add(Subscription(id="legacy", user_id=self.uid, status="active", credits_per_month=50 * self.by,
                                 amount_cents=1600, currency="eur", stripe_subscription_id="sub_1",
                                 allowed_plans=json.dumps([[50 * self.by, 1600]]), terms_version=TERMS_VERSION_V2,
                                 refund_policy_version=REFUND_POLICY_VERSION, consent_text="c",
                                 accepted_at=datetime.utcnow()))
        self.db.commit()
        with mock.patch.object(main, "LAUNCH_BONUS_LIMIT", 0):
            # Stripe's metadata still says 50 — the plan was sold in old credits.
            self.assertTrue(asyncio.run(main._apply_subscription_invoice(self.db, self.invoice("sub_1", 50, 1600))))
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 50 * self.by, 0))
        purchase = self.db.query(Purchase).one()
        self.assertEqual((purchase.credits_purchased, purchase.credit_unit), (50 * self.by, 2))
        view = self.client.get("/subscription").json()
        self.assertEqual((view["subscription"]["legacy"], view["subscription"]["plan_key"]), (True, None))
        self.assertEqual(view["subscription"]["legacy_until"], "2027-03-31T21:00:00Z")
        self.assertEqual(view["subscription"]["legacy_move"],
                         {"plan_key": "basic", "label": "Basic", "credits": 190, "amount_cents": 999})
        self.assertEqual(view["credits"]["carry_pct"], 50)

    def test_monthly_credits_are_spent_before_pack_credits(self):
        self.db.query(User).filter(User.id == self.uid).update({User.credits: 50}, synchronize_session=False)
        give_sub(self.db, self.db.get(User, self.uid), fresh=6, carry=2)
        hold = main._reserve_credits(self.db, self.db.get(User, self.uid), 10, tier="standard")
        self.assertEqual((hold.carry, hold.fresh, hold.paid), (2, 6, 2))
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 48))

    def test_a_new_account_gets_one_standard_build(self):
        fresh = make_user(self.db, "new@test.io")
        fresh_id = fresh.id
        main._grant_signup_bonus(self.db, fresh_id)
        self.db.commit()
        self.assertEqual(wallet(self.db, fresh_id)[3], credits_v2.build_price("standard"))
        row = self.db.query(CreditLedger).filter_by(user_id=fresh_id, reason=main.SIGNUP_BONUS_REASON).one()
        self.assertEqual((row.delta, row.unit), (credits_v2.build_price("standard"), 2))


# ─── The admin view ───────────────────────────────────────────────────────────

class AdminTest(V2Case):
    def setUp(self):
        super().setUp()
        self.admin = make_user(self.db, "admin@test.io", is_admin=True)
        self.user = make_user(self.db, "buyer@test.io", credits=100)

    def gen(self, kind, charged, usage, unit=2, failed=False, quoted=None, params=None, model=SONNET):
        self.db.add(Generation(user_id=self.user.id, type=kind, input_params=json.dumps(params or {}),
                               output=None if failed else "{}", model=model, token_usage=json.dumps(usage),
                               credits_charged=charged, credit_unit=unit, credits_quoted=quoted))
        self.db.commit()

    def test_it_is_behind_the_admin_session(self):
        client = self.client_for(self.admin.id)
        self.assertIn(client.get("/admin/credits-v2").status_code, (401, 403))

    def test_credits_charged_against_real_cost_per_action(self):
        by = self.go_live()
        self.gen("script", 10, usage_costing(0.10))
        self.gen("script", 1, usage_costing(0.10), unit=1)                 # from before: 1 old credit
        self.gen("script", 0, usage_costing(0.05), failed=True)
        self.gen("fix", 3, usage_costing(0.06), quoted=5, params={"code_bytes": 1000})
        report = credits_v2.actions_report(self.db, days=30, price_per_credit_eur=0.05)
        rows = {r["key"]: r for r in report["actions"]}
        build = rows["build:standard"]
        self.assertEqual((build["runs"], build["delivered"], build["failed"]), (3, 2, 1))
        self.assertEqual(build["credits_charged"], 10 + by)                # the old credit in today's
        self.assertAlmostEqual(build["cost_eur"], 0.25, places=2)
        self.assertAlmostEqual(build["value_eur"], (10 + by) * 0.05)
        self.assertAlmostEqual(build["margin"], 1 - build["cost_eur"] / build["value_eur"], places=3)
        self.assertEqual(build["credits_now"], credits_v2.build_price("standard"))
        self.assertFalse(build["metered"])
        fix = rows["fix:standard@60000"]
        self.assertEqual((fix["credits_charged"], fix["credits_quoted"], fix["metered"]), (3, 5, True))
        self.assertEqual(rows["build:pro"]["runs"], 0)                     # listed with its price all the same
        self.assertEqual(report["unit"], 2)

    def test_the_endpoint_says_where_the_switch_stands(self):
        client = self.client_for(self.admin.id)
        trust_admin_session(main)
        self.addCleanup(main.app.dependency_overrides.clear)
        before = client.get("/admin/credits-v2").json()
        self.assertEqual((before["status"]["status"], before["status"]["migrated_at"], before["unit"]), ("off", None, 1))
        self.assertEqual([p["key"] for p in before["on_sale"]["plans"]], ["basic", "pro", "max"])
        by = self.go_live()
        after = client.get("/admin/credits-v2?days=7").json()
        self.assertEqual((after["status"]["status"], after["status"]["factor"], after["unit"]), ("live", by, 2))
        self.assertEqual(after["status"]["report"]["credits_before"], 100)
        self.assertTrue(after["status"]["basis_measured"])

    def test_the_cost_floor_follows_the_unit(self):
        self.assertEqual(admin_metrics.per_credit_floor(), pricing.COST_FLOOR_PER_CREDIT)
        self.go_live()
        self.assertAlmostEqual(admin_metrics.per_credit_floor(), pricing.v2_floor_per_credit())
        self.assertLess(admin_metrics.per_credit_floor(), 0.05)
        self.assertAlmostEqual(admin_metrics._limit(admin_metrics.FIX_COST_ALERT), pricing.v2_floor_per_credit())
        # RPForge 2.0's per-generation alert is its build's credits at the floor, in either unit.
        self.assertEqual(admin_metrics._limit(admin_metrics.COST_ALERTS["pro"]),
                         round(pricing.v2_action_credits("build:pro") * pricing.v2_floor_per_credit(), 2))
        self.assertLess(admin_metrics._limit(admin_metrics.COST_ALERTS["pro"]), admin_metrics.COST_ALERTS["pro"]["limit_eur"])
        # A cap on real cost is euros, whatever a credit is.
        self.assertEqual(admin_metrics._limit(admin_metrics.HANDLING_COST_ALERT), admin_metrics.HANDLING_COST_ALERT["limit_eur"])

    def test_the_cost_view_reads_old_rows_in_todays_credits(self):
        client = self.client_for(self.admin.id)
        trust_admin_session(main)
        self.addCleanup(main.app.dependency_overrides.clear)
        self.gen("script", 1, usage_costing(0.10), unit=1)
        by = self.go_live()
        self.gen("script", by, usage_costing(0.10))
        row = next(t for t in client.get("/admin/costs").json()["tiers"] if t["tier"] == "standard")
        self.assertEqual(row["credits_charged"], 2 * by)
        self.assertFalse(row["over_floor"])


# ─── The cost basis ───────────────────────────────────────────────────────────

class BasisTest(unittest.TestCase):
    def run_of(self, i, kind, eur, failed=False, **params):
        return cost_basis_v2.Run(id=i, type=kind, model=SONNET, usage=usage_costing(eur), credits_charged=0 if failed else 1,
                                 failed=failed, image_count=0, params=params, created_at=f"2026-12-{i % 28 + 1:02d}")

    def test_an_action_with_enough_runs_is_priced_from_its_measured_p90_and_failed_load(self):
        runs = [self.run_of(i, "script", 0.10 + i * 0.01) for i in range(10)]
        runs += [self.run_of(100 + i, "script", 0.05, failed=True) for i in range(2)]
        measured = cost_basis_v2.measure(runs, admin_metrics.USD_TO_EUR)
        m = measured["build:standard"]
        self.assertEqual((m["runs"], m["delivered"], m["failed"]), (12, 10, 2))
        self.assertAlmostEqual(m["failure_rate"], 2 / 12)
        self.assertAlmostEqual(m["p90_eur"], 0.18, places=2)
        self.assertAlmostEqual(m["failed_load_eur"], 0.01, places=3)       # two failed runs over ten delivered
        basis = cost_basis_v2.build_basis(measured, admin_metrics.USD_TO_EUR)
        self.assertEqual(basis["build:standard"]["source"], "measured")
        self.assertAlmostEqual(basis["build:standard"]["cost_p90_eur"], 0.19, places=2)
        self.assertEqual(basis["build:pro"]["source"], "modelled")         # no runs: the model

    def test_a_few_expensive_runs_are_believed_over_the_model(self):
        model = cost_basis_v2.modelled_eur("build:pro", admin_metrics.USD_TO_EUR)
        runs = [cost_basis_v2.Run(id=i, type="script", model=model_tiers.TIERS["pro"]["model"],
                                  usage=usage_costing(model * 2, model_tiers.TIERS["pro"]["model"]), credits_charged=8,
                                  failed=False, image_count=0, params={}) for i in range(4)]
        basis = cost_basis_v2.build_basis(cost_basis_v2.measure(runs, admin_metrics.USD_TO_EUR), admin_metrics.USD_TO_EUR)
        self.assertEqual(basis["build:pro"]["source"], "small sample")
        self.assertGreater(basis["build:pro"]["cost_p90_eur"], model * 1.9)

    def test_runs_are_sorted_into_the_actions_the_server_prices(self):
        pro = model_tiers.TIERS["pro"]["model"]
        plus = model_tiers.TIERS["plus"]["model"]
        opus = model_tiers.RETIRED_TIERS["advanced"]["model"]
        of = lambda **kw: cost_basis_v2.action_of(cost_basis_v2.Run(**{  # noqa: E731
            "id": 1, "type": "script", "model": SONNET, "usage": None, "credits_charged": 1, "failed": False,
            "image_count": 0, "params": {}, **kw}))
        self.assertEqual(of(), "build:standard")
        self.assertEqual(of(image_count=2, model=pro), "screenshot:pro")
        self.assertEqual(of(params={"parts": True}, model=pro), "parts:pro")
        self.assertEqual(of(type="fix", params={"code_bytes": 70_000}), "fix:standard@250000")
        self.assertEqual(of(type="convert", model=plus, params={"chars": 41_000}), "convert:plus@120000")
        self.assertEqual(of(type="chat_plan"), "plan")
        self.assertEqual(of(type="handling"), "handling")
        self.assertIsNone(of(type="script_prompt"))
        self.assertIsNone(of(model="llama3.1"))

    def test_the_metered_load_is_the_failed_share_or_the_assumption(self):
        self.assertEqual(cost_basis_v2.metered_load(None), cost_basis_v2.ASSUMPTIONS["failed_load_share"])
        runs = [self.run_of(i, "fix", 0.10, code_bytes=100) for i in range(10)]
        runs += [self.run_of(50, "fix", 0.20, failed=True, code_bytes=100)]
        self.assertAlmostEqual(cost_basis_v2.metered_load(cost_basis_v2.measure(runs, admin_metrics.USD_TO_EUR)),
                               0.2, places=2)

    def test_the_tool_never_writes_a_development_database_into_the_basis(self):
        env = {**os.environ, "DATABASE_URL": "sqlite:///" + os.path.join(tempfile.gettempdir(), "no-such-basis.db")}
        tool = os.path.join(BACKEND, "tools", "credits_v2_basis.py")
        for args in (["--write"], ["--sample", "--write"], []):
            r = subprocess.run([sys.executable, tool, *args], capture_output=True, text=True, cwd=BACKEND, env=env,
                               timeout=120)
            self.assertNotEqual(r.returncode, 0, args)
        out = io.StringIO()
        with redirect_stdout(out):
            pass
        model = subprocess.run([sys.executable, tool, "--model-only"], capture_output=True, text=True, cwd=BACKEND,
                               env=env, timeout=120)
        self.assertEqual(model.returncode, 0, model.stderr)
        self.assertIn("PROVISIONAL", model.stdout)

    def test_the_shipped_basis_says_whether_it_is_measured(self):
        basis = pricing.load_cost_basis()
        self.assertIn(basis["measured"], (True, False))
        if not basis["measured"]:
            self.assertIn("provisional", basis["source"])
            self.assertTrue(all(row["source"] == "modelled" for row in basis["actions"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
