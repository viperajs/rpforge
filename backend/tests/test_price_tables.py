"""Price tables (pricing.PRICE_TABLES): prices that switch by themselves on a
set date.

Covers:
  - the tables as they are written: each `valid_from` aware on the Sofia
    clock, in order, the first table today's prices untouched, the second from
    1 January 2027 00:00 Europe/Sofia; what the server refuses to start on
  - every table held to the rules the prices have always been held to: the
    per-credit ladder, the cost floor after Stripe's fee, a rate for every
    plan size
  - THE SWITCH with the clock frozen at 2026-12-31 23:59:59 and at
    2027-01-01 00:00:00 Europe/Sofia: the price functions, the catalog, a pack
    checkout, a new plan, the crypto quote, the emails and the admin block all
    read the table in force at that moment
  - the December bonus (+1 Starter, +5 Builder) ends at the switch, whatever
    CHRISTMAS_ENDS_AT says
  - what a switch never touches: a card checkout and a crypto order opened
    before it keep the price they were created with; a running subscription
    is renewed at its own price and changes size on its own table
  - the 2027 formula prices and credits v2 (each behind its own flag) still
    win over the table when they are on, and the admin block says so
  - every other suite that imports `pricing` runs on the first table alone
    (tests/first_price_table.py), so filling in the 2027 table and the date
    itself leave it reading what it reads today; this suite never does

The switch is observed on a table that differs from today's in every figure
(NEW below): the 2027 table in pricing.py is a placeholder copy until the
owner fills it in, and a copy switches to the same prices.

Run directly:  python3 tests/test_price_tables.py
"""
import ast
import json
import os
import re
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import first_price_table
import leads
import main
import pricing
import rate_limit
from admin_session import trust_admin_session
from legal import REFUND_POLICY_VERSION, TERMS_VERSION
from models import CryptoOrder, Purchase, Subscription
from pricing import COST_FLOOR_PER_CREDIT, CREDIT_PACKS, SUBSCRIPTION_PLAN
from test_credits import checkout_event
from test_crypto_pay import ApiBase as CryptoApi
from test_crypto_pay import tx
from test_subscriptions import ApiBase as PlanApi
from test_subscriptions import apply, give_sub, invoice_event

SOFIA = ZoneInfo("Europe/Sofia")
PACKS = ("starter", "builder")
SIZES = range(SUBSCRIPTION_PLAN["min_credits"], SUBSCRIPTION_PLAN["max_credits"] + 1, SUBSCRIPTION_PLAN["step"])

# The two moments the switch is checked at, on the Sofia clock.
BEFORE = datetime(2026, 12, 31, 23, 59, 59, tzinfo=SOFIA)
AFTER = datetime(2027, 1, 1, 0, 0, 0, tzinfo=SOFIA)

# Today's prices, written out: what the first table must go on charging.
OLD_PACKS = {"starter": {"regular_cents": 499, "launch_cents": 349},
             "builder": {"regular_cents": 1999, "launch_cents": 1599}}
OLD_RATES = ((20, 35), (50, 32), (150, 31))
# A 2027 table that differs from today's in every figure.
NEW_PACKS = {"starter": {"regular_cents": 599, "launch_cents": 449},
             "builder": {"regular_cents": 2399, "launch_cents": 1899}}
NEW_RATES = ((20, 40), (50, 37), (150, 36))
NEW = {"id": "2027-01", "valid_from": AFTER, "packs": NEW_PACKS, "subscription_rates": NEW_RATES}
TABLES = (pricing.PRICE_TABLES[0], NEW)

CHRISTMAS = {"CHRISTMAS_ENABLED": "1", "BLACK_FRIDAY_ENABLED": "", "PRICES_2027_ENABLED": "", "CREDITS_V2_ENABLED": ""}
PLAIN = {"CHRISTMAS_ENABLED": "", "BLACK_FRIDAY_ENABLED": "", "PRICES_2027_ENABLED": "", "CREDITS_V2_ENABLED": ""}


def old_plan_price(credits):
    return credits * pricing._rate_at(OLD_RATES, credits)


def new_plan_price(credits):
    return credits * pricing._rate_at(NEW_RATES, credits)


def frozen(at):
    """The server's clock for every price decision, stopped at `at`: what a
    request that passes no time of its own reads."""
    at = at.astimezone(timezone.utc)
    return patch.object(pricing, "_now", lambda now=None: now if now is not None else at)


def switching():
    """Today's table, then NEW from 1 January 2027 00:00 in Sofia."""
    return patch.object(pricing, "PRICE_TABLES", TABLES)


# ─── The tables as written ────────────────────────────────────────────────────

class TablesTest(unittest.TestCase):
    def test_every_valid_from_is_aware_on_the_sofia_clock_and_in_order(self):
        starts = [t["valid_from"] for t in pricing.PRICE_TABLES]
        for table in pricing.PRICE_TABLES:
            with self.subTest(table=table["id"]):
                self.assertIsNotNone(table["valid_from"].utcoffset())
                self.assertEqual(table["valid_from"].tzinfo.key, "Europe/Sofia")
        self.assertEqual(starts, sorted(starts))
        self.assertEqual(len(set(starts)), len(starts))
        ids = [t["id"] for t in pricing.PRICE_TABLES]
        self.assertEqual(len(set(ids)), len(ids))

    def test_the_first_table_is_todays_prices_as_they_are(self):
        first = pricing.PRICE_TABLES[0]
        self.assertEqual(first["id"], "2026")
        # It carries no prices of its own: CREDIT_PACKS and SUBSCRIPTION_PLAN are the table.
        self.assertNotIn("packs", first)
        self.assertNotIn("subscription_rates", first)
        self.assertEqual(pricing.table_packs(first), OLD_PACKS)
        self.assertEqual(pricing.table_rates(first), OLD_RATES)
        self.assertEqual({k: (p["credits"], p["regular_cents"], p["launch_cents"]) for k, p in CREDIT_PACKS.items()},
                         {"starter": (10, 499, 349), "builder": (50, 1999, 1599)})
        self.assertEqual(SUBSCRIPTION_PLAN["rates"], OLD_RATES)

    def test_the_second_table_starts_with_2027_in_bulgaria(self):
        second = pricing.PRICE_TABLES[1]
        self.assertEqual(second["id"], "2027-01")
        self.assertEqual(second["valid_from"], datetime(2027, 1, 1, 0, 0, tzinfo=SOFIA))
        self.assertEqual(second["valid_from"], datetime(2026, 12, 31, 22, 0, tzinfo=timezone.utc))
        self.assertEqual(second["valid_from"].replace(tzinfo=None), datetime(2027, 1, 1, 0, 0))
        # The moment the December bonus ends.
        self.assertEqual(second["valid_from"], pricing.CHRISTMAS_ENDS_AT)
        # It prices every pack on sale and every plan size.
        self.assertEqual(set(pricing.table_packs(second)), set(CREDIT_PACKS))
        self.assertEqual(pricing.table_rates(second)[0][0], SUBSCRIPTION_PLAN["min_credits"])

    def test_the_table_in_force_is_the_latest_that_has_started(self):
        self.assertEqual(pricing.price_table(BEFORE)["id"], "2026")
        self.assertEqual(pricing.price_table(AFTER)["id"], "2027-01")
        self.assertEqual(pricing.price_table(AFTER - timedelta(microseconds=1))["id"], "2026")
        self.assertEqual(pricing.price_table(datetime(2026, 12, 10, 12, tzinfo=timezone.utc))["id"], "2026")
        self.assertEqual(pricing.price_table(datetime(2029, 6, 1, tzinfo=timezone.utc))["id"],
                         pricing.PRICE_TABLES[-1]["id"])
        # The same moment in any zone, and a database datetime (naive UTC).
        self.assertEqual(pricing.price_table(datetime(2026, 12, 31, 22, 0, tzinfo=timezone.utc))["id"], "2027-01")
        self.assertEqual(pricing.price_table(datetime(2026, 12, 31, 21, 59, 59, tzinfo=timezone.utc))["id"], "2026")
        self.assertEqual(pricing.price_table(datetime(2026, 12, 31, 22, 0))["id"], "2027-01")
        self.assertEqual(pricing.price_table(datetime(2026, 12, 31, 21, 59, 59))["id"], "2026")
        # Before every table there is nothing else to charge.
        self.assertEqual(pricing.price_table(datetime(2020, 1, 1, tzinfo=timezone.utc))["id"], "2026")

    def test_the_next_table(self):
        self.assertEqual(pricing.next_price_table(BEFORE)["id"], "2027-01")
        self.assertIsNone(pricing.next_price_table(pricing.PRICE_TABLES[-1]["valid_from"]))
        with switching():
            self.assertIs(pricing.next_price_table(BEFORE), NEW)
            self.assertIsNone(pricing.next_price_table(AFTER))
            self.assertIs(pricing.next_price_table(datetime(2020, 1, 1, tzinfo=timezone.utc)), TABLES[0])

    def test_three_tables(self):
        third = {**NEW, "id": "2027-07", "valid_from": datetime(2027, 7, 1, 0, 0, tzinfo=SOFIA),
                 "packs": {"starter": {"regular_cents": 699, "launch_cents": 499},
                           "builder": {"regular_cents": 2799, "launch_cents": 2199}}}
        with patch.object(pricing, "PRICE_TABLES", (*TABLES, third)):
            pricing._check_price_tables(pricing.PRICE_TABLES)
            self.assertEqual(pricing.current_price_cents("starter", BEFORE), 499)
            self.assertEqual(pricing.current_price_cents("starter", AFTER), 599)
            # Summer time: 1 July 00:00 in Sofia is 30 June 21:00 UTC.
            self.assertEqual(pricing.current_price_cents("starter", datetime(2027, 6, 30, 20, 59, 59, tzinfo=timezone.utc)), 599)
            self.assertEqual(pricing.current_price_cents("starter", datetime(2027, 6, 30, 21, 0, tzinfo=timezone.utc)), 699)
            self.assertEqual(pricing.next_price_table(AFTER)["id"], "2027-07")

    def test_a_table_the_server_must_not_run_on_is_refused(self):
        first, good = pricing.PRICE_TABLES[0], NEW

        def refused(*tables, why):
            with self.subTest(why=why), self.assertRaises(ValueError):
                pricing._check_price_tables(tables)

        pricing._check_price_tables((first, good))
        pricing._check_price_tables((first,))
        refused(why="no table")
        refused(first, {**good, "valid_from": datetime(2027, 1, 1, 0, 0)}, why="a naive valid_from")
        refused(first, {**good, "valid_from": datetime(2026, 12, 31, 22, 0, tzinfo=timezone.utc)}, why="UTC, not Sofia")
        refused(first, {**good, "valid_from": "2027-01-01T00:00:00+02:00"}, why="a string")
        refused(first, {**good, "valid_from": first["valid_from"]}, why="starts with the table before it")
        refused(first, {**good, "valid_from": datetime(2025, 1, 1, tzinfo=SOFIA)}, why="out of order")
        refused(first, {**good, "id": first["id"]}, why="an id used twice")
        refused(first, {**good, "id": ""}, why="no id")
        refused(first, {k: v for k, v in good.items() if k != "packs"}, why="a later table without pack prices")
        refused(first, {k: v for k, v in good.items() if k != "subscription_rates"}, why="a later table without rates")
        refused(first, {**good, "packs": {"starter": NEW_PACKS["starter"]}}, why="a pack on sale is missing")
        refused(first, {**good, "packs": {**NEW_PACKS, "studio": NEW_PACKS["builder"]}}, why="a pack not on sale")
        refused(first, {**good, "packs": {**NEW_PACKS, "starter": {"regular_cents": 599}}}, why="no launch price")
        refused(first, {**good, "packs": {**NEW_PACKS, "starter": {"regular_cents": 5.99, "launch_cents": 449}}},
                why="euros, not cents")
        refused(first, {**good, "packs": {**NEW_PACKS, "starter": {"regular_cents": 0, "launch_cents": 0}}}, why="free")
        refused(first, {**good, "packs": {**NEW_PACKS, "starter": {"regular_cents": 449, "launch_cents": 599}}},
                why="a sale price above the list price")
        refused(first, {**good, "subscription_rates": ((50, 37), (150, 36))}, why="no rate for the smallest plans")
        refused(first, {**good, "subscription_rates": ((20, 40), (150, 36), (50, 37))}, why="bands out of order")
        refused(first, {**good, "subscription_rates": [[20, 40]]}, why="a list, not a tuple")
        refused(first, {**good, "subscription_rates": ((20, 0.4),)}, why="a rate that is not whole cents")
        # 28 March 2027 03:30 does not exist in Sofia: the clocks go from 03:00 to 04:00.
        refused(first, {**good, "valid_from": datetime(2027, 3, 28, 3, 30, tzinfo=SOFIA)}, why="a skipped hour")

    def test_the_module_checks_its_own_tables_at_import(self):
        source = Path(pricing.__file__).read_text()
        self.assertIn("\n_check_price_tables(PRICE_TABLES)\n", source)


class EveryTableTest(unittest.TestCase):
    """The rules tests/test_pricing.py holds today's prices to, for every
    table — also the ones the owner fills in later."""

    def test_packs_cost_less_per_credit_the_bigger_they_are(self):
        for table in pricing.PRICE_TABLES:
            packs = pricing.table_packs(table)
            for field in ("regular_cents", "launch_cents"):
                per_credit = [packs[k][field] / CREDIT_PACKS[k]["credits"] for k in PACKS]
                with self.subTest(table=table["id"], field=field):
                    self.assertEqual(per_credit, sorted(per_credit, reverse=True))
                    self.assertEqual(len(set(per_credit)), len(per_credit))

    def test_a_sale_price_is_never_above_the_list_price(self):
        for table in pricing.PRICE_TABLES:
            for key, p in pricing.table_packs(table).items():
                with self.subTest(table=table["id"], pack=key):
                    self.assertLessEqual(p["launch_cents"], p["regular_cents"])

    def test_every_pack_price_nets_the_cost_floor_after_stripe(self):
        for table in pricing.PRICE_TABLES:
            for key, p in pricing.table_packs(table).items():
                for field in ("regular_cents", "launch_cents"):
                    net = pricing.net_per_credit_eur(p[field], CREDIT_PACKS[key]["credits"])
                    with self.subTest(table=table["id"], pack=key, field=field):
                        self.assertGreaterEqual(net, COST_FLOOR_PER_CREDIT,
                                                f"{table['id']} {key} {field}: €{net:.4f} a credit net of Stripe")

    def test_every_plan_size_has_a_rate_that_nets_the_cost_floor(self):
        for table in pricing.PRICE_TABLES:
            when = table["valid_from"]
            options = pricing.subscription_options(when)
            self.assertEqual([o["credits"] for o in options], list(SIZES))
            rates = [o["cents_per_credit"] for o in options]
            with self.subTest(table=table["id"]):
                self.assertEqual(rates, sorted(rates, reverse=True), "a bigger plan never costs more per credit")
                for o in options:
                    net = pricing.net_per_credit_eur(o["amount_cents"], o["credits"])
                    self.assertGreaterEqual(net, COST_FLOOR_PER_CREDIT,
                                            f"{table['id']}: {o['credits']} credits a month net €{net:.4f} a credit")

    def test_the_check_has_teeth(self):
        cheap = {**NEW, "packs": {"starter": {"regular_cents": 499, "launch_cents": 299},
                                  "builder": {"regular_cents": 1999, "launch_cents": 1599}}}
        net = pricing.net_per_credit_eur(pricing.table_packs(cheap)["starter"]["launch_cents"], 10)
        self.assertLess(net, COST_FLOOR_PER_CREDIT)


# ─── The switch: the price functions ──────────────────────────────────────────

class SwitchTest(unittest.TestCase):
    def setUp(self):
        self._patches = [switching(), patch.dict(os.environ, PLAIN)]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()

    def test_the_two_moments_are_one_second_apart_in_sofia(self):
        self.assertEqual(AFTER - BEFORE, timedelta(seconds=1))
        self.assertEqual(BEFORE.astimezone(timezone.utc), datetime(2026, 12, 31, 21, 59, 59, tzinfo=timezone.utc))
        self.assertEqual(AFTER.astimezone(timezone.utc), datetime(2026, 12, 31, 22, 0, 0, tzinfo=timezone.utc))

    def test_pack_prices(self):
        for pack in PACKS:
            with self.subTest(pack=pack):
                self.assertEqual(pricing.current_price_cents(pack, BEFORE), OLD_PACKS[pack]["regular_cents"])
                self.assertEqual(pricing.regular_price_cents(pack, BEFORE), OLD_PACKS[pack]["regular_cents"])
                self.assertEqual(pricing.current_price_cents(pack, AFTER), NEW_PACKS[pack]["regular_cents"])
                self.assertEqual(pricing.regular_price_cents(pack, AFTER), NEW_PACKS[pack]["regular_cents"])
                self.assertEqual(pricing.current_price_cents(pack, AFTER - timedelta(microseconds=1)),
                                 OLD_PACKS[pack]["regular_cents"])
        before, after = pricing.packs_on_sale(BEFORE), pricing.packs_on_sale(AFTER)
        self.assertEqual({k: (p["credits"], p["label"]) for k, p in before.items()},
                         {k: (p["credits"], p["label"]) for k, p in after.items()},
                         "credits and names are not prices: every table sells the same packs")
        self.assertEqual((before["builder"]["regular_cents"], after["builder"]["regular_cents"]), (1999, 2399))

    def test_the_sale_price_is_the_tables_own(self):
        with patch.object(pricing, "LAUNCH_PROMO_ENDS_AT", datetime(2027, 2, 1, tzinfo=timezone.utc)):
            self.assertEqual([pricing.current_price_cents(k, BEFORE) for k in PACKS], [349, 1599])
            self.assertEqual([pricing.current_price_cents(k, AFTER) for k in PACKS], [449, 1899])
            self.assertEqual([pricing.regular_price_cents(k, AFTER) for k in PACKS], [599, 2399])
            self.assertEqual([pricing.discount_pct(k, BEFORE) for k in PACKS], [30, 20])
            self.assertEqual([pricing.discount_pct(k, AFTER) for k in PACKS], [25, 21])
            after = pricing.catalog(AFTER)
            self.assertEqual((after["starter"]["amount_cents"], after["starter"]["launch_cents"],
                              after["starter"]["regular_cents"], after["starter"]["discount_pct"]), (449, 449, 599, 25))

    def test_plan_prices(self):
        for credits in SIZES:
            self.assertEqual(pricing.subscription_price_cents(credits, BEFORE), old_plan_price(credits), credits)
            self.assertEqual(pricing.subscription_price_cents(credits, AFTER), new_plan_price(credits), credits)
        self.assertEqual(pricing.subscription_rates(BEFORE), OLD_RATES)
        self.assertEqual(pricing.subscription_rates(AFTER), NEW_RATES)
        self.assertEqual((pricing.subscription_price_cents(100, BEFORE), pricing.subscription_price_cents(100, AFTER)),
                         (3200, 3700))
        self.assertEqual(pricing.subscription_rate_cents(20, AFTER), 40)

    def test_a_running_plan_is_priced_on_the_table_it_started_under(self):
        started = datetime(2026, 12, 20, 9, 0)                           # a database datetime: naive UTC
        self.assertEqual(pricing.subscription_rates(AFTER, started), OLD_RATES)
        self.assertEqual(pricing.subscription_price_cents(100, AFTER, started), 3200)
        self.assertEqual([o["amount_cents"] for o in pricing.subscription_options(AFTER, started)],
                         [old_plan_price(c) for c in SIZES])
        # For good: there is no date after which it moves by itself.
        years_on = datetime(2030, 1, 1, tzinfo=timezone.utc)
        self.assertEqual(pricing.subscription_price_cents(100, years_on, started), 3200)
        # The last second before the switch and the first one of the new table.
        self.assertEqual(pricing.subscription_rates(AFTER, datetime(2026, 12, 31, 21, 59, 59)), OLD_RATES)
        self.assertEqual(pricing.subscription_rates(AFTER, datetime(2026, 12, 31, 22, 0, 0)), NEW_RATES)
        self.assertEqual(pricing.subscription_price_cents(100, AFTER, datetime(2027, 1, 10)), 3700)

    def test_the_catalog(self):
        before, after = pricing.catalog(BEFORE), pricing.catalog(AFTER)
        self.assertEqual([(before[k]["amount_cents"], before[k]["regular_cents"]) for k in PACKS],
                         [(499, 499), (1999, 1999)])
        self.assertEqual([(after[k]["amount_cents"], after[k]["regular_cents"]) for k in PACKS],
                         [(599, 599), (2399, 2399)])
        for cat in (before, after):
            for k in PACKS:
                self.assertEqual((cat[k]["credits"], cat[k]["launch_cents"], cat[k]["discount_pct"]),
                                 (CREDIT_PACKS[k]["credits"], None, None))
        self.assertEqual([o["amount_cents"] for o in before["subscription"]["options"]],
                         [old_plan_price(c) for c in SIZES])
        self.assertEqual([o["amount_cents"] for o in after["subscription"]["options"]],
                         [new_plan_price(c) for c in SIZES])
        self.assertEqual(before["price_table"], {"id": "2026", "valid_from": "2025-12-31T22:00:00Z",
                                                 "next_change_at": "2026-12-31T22:00:00Z"})
        self.assertEqual(after["price_table"], {"id": "2027-01", "valid_from": "2026-12-31T22:00:00Z",
                                                "next_change_at": None})
        # The catalog never carries the next table's prices.
        self.assertNotIn("599", json.dumps(before))
        self.assertNotIn("2399", json.dumps(before))



class RealTablesSwitchTest(unittest.TestCase):
    """The tables exactly as pricing.py has them: the 2027 one takes over at
    the same moment, whatever the owner writes into it."""

    def test_the_2027_table_takes_over_with_the_year_in_sofia(self):
        with patch.dict(os.environ, PLAIN):
            second = pricing.PRICE_TABLES[1]
            self.assertEqual(pricing.catalog(BEFORE)["price_table"]["id"], "2026")
            self.assertEqual(pricing.catalog(AFTER)["price_table"]["id"], "2027-01")
            for pack in PACKS:
                self.assertEqual(pricing.current_price_cents(pack, BEFORE), OLD_PACKS[pack]["regular_cents"])
                self.assertEqual(pricing.current_price_cents(pack, AFTER),
                                 pricing.table_packs(second)[pack]["regular_cents"])
            self.assertEqual(pricing.subscription_rates(BEFORE), OLD_RATES)
            self.assertEqual(pricing.subscription_rates(AFTER), pricing.table_rates(second))
            self.assertEqual([o["amount_cents"] for o in pricing.catalog(AFTER)["subscription"]["options"]],
                             [c * pricing._rate_at(pricing.table_rates(second), c) for c in SIZES])


# ─── The December bonus ends at the switch ────────────────────────────────────

class PromoEndsAtTheSwitchTest(unittest.TestCase):
    def test_the_bonus_is_there_one_second_before_and_gone_at_the_switch(self):
        for tables in (pricing.PRICE_TABLES, TABLES):                     # the real tables, and a real change
            with patch.object(pricing, "PRICE_TABLES", tables), patch.dict(os.environ, CHRISTMAS):
                self.assertEqual(pricing.christmas_status(BEFORE), "live")
                self.assertEqual((pricing.pack_bonus_credits("starter", BEFORE),
                                  pricing.pack_bonus_credits("builder", BEFORE)), (1, 5))
                self.assertEqual(pricing.pack_promo_id("builder", BEFORE), "christmas_2026")
                self.assertEqual(pricing.christmas_status(AFTER), "ended")
                self.assertFalse(pricing.christmas_active(AFTER))
                self.assertEqual((pricing.pack_bonus_credits("starter", AFTER),
                                  pricing.pack_bonus_credits("builder", AFTER)), (0, 0))
                self.assertIsNone(pricing.pack_promo_id("builder", AFTER))
                before, after = pricing.catalog(BEFORE), pricing.catalog(AFTER)
                self.assertEqual((before["starter"]["total_credits"], before["builder"]["total_credits"]), (11, 55))
                self.assertEqual((after["starter"]["total_credits"], after["builder"]["total_credits"]), (10, 50))
                self.assertEqual((after["starter"]["bonus_credits"], after["starter"]["promo"]), (0, None))
                self.assertEqual(before["christmas"]["ends_at"], "2026-12-31T22:00:00Z")

    def test_moving_the_promos_own_end_past_the_switch_changes_nothing(self):
        mid_january = datetime(2027, 1, 15, 0, 0, tzinfo=SOFIA).astimezone(timezone.utc)
        with switching(), patch.dict(os.environ, CHRISTMAS), patch.object(pricing, "CHRISTMAS_ENDS_AT", mid_january):
            self.assertEqual(pricing.christmas_ends_at(), AFTER)
            self.assertEqual(pricing.christmas_status(BEFORE), "live")
            self.assertEqual(pricing.christmas_status(AFTER), "ended")
            self.assertEqual(pricing.pack_bonus_credits("builder", AFTER + timedelta(days=3)), 0)
            self.assertEqual(pricing.catalog(BEFORE)["christmas"]["ends_at"], "2026-12-31T22:00:00Z")
            self.assertEqual(pricing.catalog(AFTER)["builder"]["total_credits"], 50)

    def test_an_earlier_end_of_its_own_still_ends_it(self):
        christmas_eve = datetime(2026, 12, 24, 0, 0, tzinfo=SOFIA).astimezone(timezone.utc)
        with switching(), patch.dict(os.environ, CHRISTMAS), patch.object(pricing, "CHRISTMAS_ENDS_AT", christmas_eve):
            self.assertEqual(pricing.christmas_ends_at(), christmas_eve)
            self.assertEqual(pricing.christmas_status(christmas_eve - timedelta(seconds=1)), "live")
            self.assertEqual(pricing.christmas_status(christmas_eve), "ended")
            self.assertEqual(pricing.pack_bonus_credits("builder", BEFORE), 0)

    def test_a_promo_that_opens_under_the_new_table_runs_its_whole_window(self):
        start = datetime(2027, 1, 5, 0, 0, tzinfo=SOFIA).astimezone(timezone.utc)
        end = datetime(2027, 1, 12, 0, 0, tzinfo=SOFIA).astimezone(timezone.utc)
        with switching(), patch.dict(os.environ, CHRISTMAS), \
                patch.multiple(pricing, CHRISTMAS_STARTS_AT=start, CHRISTMAS_ENDS_AT=end):
            self.assertEqual(pricing.christmas_ends_at(), end)
            self.assertEqual(pricing.christmas_status(start - timedelta(seconds=1)), "scheduled")
            self.assertEqual(pricing.pack_bonus_credits("builder", start), 5)
            self.assertEqual(pricing.pack_bonus_credits("builder", end - timedelta(seconds=1)), 5)
            self.assertEqual(pricing.pack_bonus_credits("builder", end), 0)

    def test_black_friday_ends_with_its_table_too(self):
        start = datetime(2026, 12, 28, 0, 0, tzinfo=SOFIA).astimezone(timezone.utc)
        end = datetime(2027, 1, 4, 0, 0, tzinfo=SOFIA).astimezone(timezone.utc)
        on = {**PLAIN, "BLACK_FRIDAY_ENABLED": "1"}
        with switching(), patch.dict(os.environ, on), \
                patch.multiple(pricing, BLACK_FRIDAY_STARTS_AT=start, BLACK_FRIDAY_ENDS_AT=end):
            self.assertEqual(pricing.black_friday_ends_at(), AFTER)
            self.assertEqual((pricing.black_friday_status(BEFORE), pricing.pack_bonus_credits("builder", BEFORE)),
                             ("live", 10))
            self.assertEqual((pricing.black_friday_status(AFTER), pricing.pack_bonus_credits("builder", AFTER)),
                             ("ended", 0))
            self.assertEqual(pricing.subscription_perk_months(AFTER), 0)
            self.assertEqual(pricing.catalog(BEFORE)["black_friday"]["ends_at"], "2026-12-31T22:00:00Z")

    def test_the_defaults_are_untouched_without_a_switch_in_the_way(self):
        self.assertEqual(pricing.christmas_ends_at(), pricing.CHRISTMAS_ENDS_AT)
        self.assertEqual(pricing.black_friday_ends_at(), pricing.BLACK_FRIDAY_ENDS_AT)


# ─── The switch through the endpoints, with the clock frozen ──────────────────

class Frozen:
    """Mixin: the price clock stopped at BEFORE or AFTER, on a table that
    changes every figure at the switch."""

    def freeze(self, at):
        if getattr(self, "_clock", None):
            self._clock.stop()
        self._clock = frozen(at)
        self._clock.start()

    def start_frozen(self, env):
        self._tables = switching()
        self._tables.start()
        self._flags = patch.dict(os.environ, env)
        self._flags.start()
        self._clock = None
        self.freeze(BEFORE)

    def stop_frozen(self):
        self._clock.stop()
        self._flags.stop()
        self._tables.stop()


class PackCheckoutTest(Frozen, PlanApi):
    """Stripe faked: the pack checkout charges the table in force when it is
    opened, and what it opened at is what the payment is held to."""

    def setUp(self):
        super().setUp()
        self.start_frozen(CHRISTMAS)

    def tearDown(self):
        self.stop_frozen()
        super().tearDown()

    def buy(self, pack, amount, bonus):
        body = dict(pack=pack, amount=amount, credits=CREDIT_PACKS[pack]["credits"], bonus_credits=bonus,
                    currency="eur", terms_accepted=True, terms_version=TERMS_VERSION,
                    refund_policy_version=REFUND_POLICY_VERSION,
                    success_url="https://example.com/pricing?success=1", cancel_url="https://example.com/pricing")
        with patch("stripe_handler.stripe.checkout.Session.create",
                   return_value=SimpleNamespace(id=f"cs_{pack}_{amount}", url="https://checkout.stripe.com/test")) as create:
            response = self.client.post("/credits/purchase", json=body)
        return response, create

    def paid(self, create, pack, event_id):
        kwargs = create.call_args.kwargs
        amount = kwargs["line_items"][0]["price_data"]["unit_amount"]
        event = checkout_event(self.user.id, CREDIT_PACKS[pack]["credits"], event_id=event_id)
        event["data"]["object"].update(id=f"cs_{pack}_{amount}", metadata=dict(kwargs["metadata"]), amount_total=amount)
        return event

    def test_the_catalog_endpoint_reads_the_table_on_every_request(self):
        before = self.client.get("/credits/packs").json()
        self.assertEqual((before["starter"]["amount_cents"], before["builder"]["amount_cents"]), (499, 1999))
        self.assertEqual((before["starter"]["total_credits"], before["builder"]["total_credits"]), (11, 55))
        self.assertEqual(before["subscription"]["options"][8], {"credits": 100, "amount_cents": 3200, "cents_per_credit": 32})
        self.assertEqual(before["price_table"], {"id": "2026", "valid_from": "2025-12-31T22:00:00Z",
                                                 "next_change_at": "2026-12-31T22:00:00Z"})
        self.assertEqual(before["promo"]["server_now"], "2026-12-31T21:59:59Z")
        self.freeze(AFTER)                                                # no restart, no deploy: the next request
        after = self.client.get("/credits/packs").json()
        self.assertEqual((after["starter"]["amount_cents"], after["builder"]["amount_cents"]), (599, 2399))
        self.assertEqual((after["starter"]["regular_cents"], after["builder"]["regular_cents"]), (599, 2399))
        self.assertEqual((after["starter"]["total_credits"], after["builder"]["total_credits"]), (10, 50))
        self.assertEqual((after["starter"]["promo"], after["christmas"]["status"]), (None, "ended"))
        self.assertEqual(after["subscription"]["options"][8], {"credits": 100, "amount_cents": 3700, "cents_per_credit": 37})
        self.assertEqual(after["price_table"], {"id": "2027-01", "valid_from": "2026-12-31T22:00:00Z",
                                                "next_change_at": None})

    def test_checkout_charges_the_old_price_before_and_the_new_one_after(self):
        response, create = self.buy("builder", 1999, bonus=5)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(create.call_args.kwargs["line_items"][0]["price_data"]["unit_amount"], 1999)
        self.assertEqual(create.call_args.kwargs["metadata"]["bonus_credits"], "5")
        self.freeze(AFTER)
        # A page loaded before the switch: its price and its bonus are both stale.
        for amount, bonus in ((1999, 5), (1999, 0), (2399, 5)):
            stale, untouched = self.buy("builder", amount, bonus)
            self.assertEqual(stale.status_code, 409, (amount, bonus))
            self.assertEqual(stale.json()["detail"], "The package has changed. Reload this page and review your purchase.")
            untouched.assert_not_called()
        response, create = self.buy("builder", 2399, bonus=0)
        self.assertEqual(response.status_code, 200, response.text)
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["line_items"][0]["price_data"]["unit_amount"], 2399)
        self.assertEqual((kwargs["metadata"]["bonus_credits"], kwargs["metadata"].get("promo", "")), ("0", ""))
        self.assertEqual(kwargs["line_items"][0]["price_data"]["product_data"]["name"], "RPForge Builder — 50 credits")
        amounts = sorted(p.amount for p in self.db.query(Purchase).all())
        self.assertEqual(amounts, [1999, 2399])

    def test_a_checkout_opened_before_the_switch_is_paid_after_it_at_its_own_price(self):
        response, create = self.buy("builder", 1999, bonus=5)
        self.assertEqual(response.status_code, 200, response.text)
        self.freeze(AFTER)
        self.assertEqual(pricing.current_price_cents("builder"), 2399)
        self.assertEqual(pricing.pack_bonus_credits("builder"), 0)
        self.assertTrue(main._apply_credit_purchase(self.db, self.paid(create, "builder", "evt_old_price")))
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 55, "the 50 credits and the December bonus the page showed")
        purchase = self.db.query(Purchase).one()
        self.assertEqual((purchase.amount, purchase.amount_paid, purchase.credits_granted, purchase.promo,
                          purchase.promo_bonus_credits), (1999, 1999, 55, "christmas_2026", 5))

    def test_a_payment_at_another_amount_than_the_checkout_locked_is_refused(self):
        response, create = self.buy("starter", 499, bonus=1)
        self.assertEqual(response.status_code, 200, response.text)
        self.freeze(AFTER)
        event = self.paid(create, "starter", "evt_wrong")
        event["data"]["object"]["amount_total"] = 599                     # the new price, for an old checkout
        with self.assertRaises(RuntimeError):
            main._apply_credit_purchase(self.db, event)

    def test_the_emails_quote_the_table_in_force_when_they_are_sent(self):
        before = main._lead_facts()
        self.assertEqual((before.packs, before.monthly_from, before.monthly_min_credits),
                         ([(10, "€4.99"), (50, "€19.99")], "€7.00", 20))
        self.freeze(AFTER)
        after = main._lead_facts()
        self.assertEqual((after.packs, after.monthly_from, after.monthly_min_credits),
                         ([(10, "€5.99"), (50, "€23.99")], "€8.00", 20))
        subject, body = leads.compose("pricing", after, {"unsubscribe": "https://example.com/unsubscribe"})
        self.assertIn("€5.99", body)
        self.assertIn("€23.99", body)
        self.assertIn("€8.00", body)
        for old in ("€4.99", "€19.99", "€7.00"):
            self.assertNotIn(old, body)


class PlanCheckoutTest(Frozen, PlanApi):
    """Stripe faked: a new plan is sold at the table in force; a plan that
    already runs is never repriced by the switch."""

    def setUp(self):
        super().setUp()
        self.start_frozen(PLAIN)

    def tearDown(self):
        self.stop_frozen()
        super().tearDown()

    def running_plan(self, credits=50, created_at=datetime(2026, 12, 20, 9, 0), amount=None):
        """A live plan that started on 20 December 2026, at its price then."""
        amount = old_plan_price(credits) if amount is None else amount
        end = datetime.utcnow() + timedelta(days=12)
        row = Subscription(
            id="ref_old", user_id=self.user.id, status="active", credits_per_month=credits, amount_cents=amount,
            currency="eur", allowed_plans=json.dumps([[credits, amount]]), stripe_subscription_id="sub_old",
            current_period_end=end, first_paid_at=created_at, terms_version=TERMS_VERSION,
            refund_policy_version=REFUND_POLICY_VERSION, consent_text="consent", accepted_at=created_at,
            created_at=created_at)
        self.db.add(row)
        self.db.commit()
        give_sub(self.db, self.user, fresh=credits, plan=credits, expires=end)
        return row

    def test_a_new_plan_before_and_after(self):
        self.assertEqual(self.checkout(50, amount=1850).status_code, 409, "the new price is not on sale yet")
        self.freeze(AFTER)
        stale = self.checkout(50, amount=1600)
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.json()["detail"], {
            "error": "price_changed", "amount_cents": 1850,
            "message": "The plan's price has changed. Reload the page and review it again."})
        ok = self.checkout(50, amount=1850)
        self.assertEqual(ok.status_code, 200, ok.text)
        row = self.db.query(Subscription).one()
        self.assertEqual((row.amount_cents, json.loads(row.allowed_plans)), (1850, [[50, 1850]]))
        self.assertIn(("create", "cus_new", 50, 1850, self.user.id, row.id), self.stripe.calls)

    def test_a_plan_checkout_opened_before_the_switch_is_granted_after_it(self):
        self.assertEqual(self.checkout(50, amount=1600).status_code, 200)
        row = self.db.query(Subscription).one()
        self.assertIn(("create", "cus_new", 50, 1600, self.user.id, row.id), self.stripe.calls)
        self.freeze(AFTER)
        start = datetime.utcnow().replace(microsecond=0)
        self.assertTrue(apply(self.db, invoice_event(self.user.id, row.id, 50, 1600, start, start + timedelta(days=31))))
        self.db.refresh(self.user)
        self.assertEqual(self.user.sub_credits, 50)

    def test_a_renewal_after_the_switch_bills_what_the_plan_was_sold_at(self):
        """Nothing here changes what a running subscription pays: Stripe goes
        on charging the price it holds, the invoice is accepted, and no call
        to Stripe is made on the subscriber's behalf."""
        row = self.running_plan(50)
        self.freeze(AFTER)
        start = row.current_period_end
        renewal = invoice_event(self.user.id, row.id, 50, 1600, start, start + timedelta(days=31),
                                reason="subscription_cycle", sub_id="sub_old", event_id="evt_renew", invoice_id="in_renew")
        self.assertTrue(apply(self.db, renewal))
        self.db.refresh(self.user)
        self.assertEqual(self.user.sub_credits, 50)
        self.db.refresh(row)
        self.assertEqual((row.amount_cents, row.credits_per_month), (1600, 50))
        self.assertEqual(self.stripe.names(), [])

    def test_the_account_view_before_the_switch(self):
        self.running_plan(50)
        view = self.client.get("/subscription").json()
        self.assertFalse(view["subscription"]["price_kept"])
        self.assertIsNone(view["subscription"]["price_kept_until"])
        self.assertEqual([o["amount_cents"] for o in view["options"]], [old_plan_price(c) for c in SIZES])

    def test_after_the_switch_a_running_plan_changes_size_on_its_own_table(self):
        row = self.running_plan(50)
        self.freeze(AFTER)
        view = self.client.get("/subscription").json()
        self.assertEqual(view["subscription"]["amount_cents"], 1600)
        self.assertTrue(view["subscription"]["price_kept"])
        self.assertIsNone(view["subscription"]["price_kept_until"], "no date: nothing moves it")
        self.assertEqual([o["amount_cents"] for o in view["options"]], [old_plan_price(c) for c in SIZES])
        # The catalog quotes a new plan's price; this plan's own grid is in its view.
        self.assertEqual(self.client.get("/credits/packs").json()["subscription"]["options"][8]["amount_cents"], 3700)
        new_grid = self.client.post("/subscription/change", json={"credits": 100, "amount": 3700, "currency": "eur"})
        self.assertEqual(new_grid.status_code, 409)
        self.assertEqual(new_grid.json()["detail"]["amount_cents"], 3200)
        ok = self.client.post("/subscription/change", json={"credits": 100, "amount": 3200, "currency": "eur"})
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertIn(("change", "sub_old", 100, 3200), self.stripe.calls)
        self.db.refresh(row)
        self.assertEqual(json.loads(row.allowed_plans), [[50, 1600], [100, 3200]])

    def test_a_plan_started_under_the_new_table_is_priced_on_it(self):
        self.freeze(AFTER)
        self.running_plan(50, created_at=datetime(2026, 12, 31, 22, 0, 5), amount=1850)
        view = self.client.get("/subscription").json()
        self.assertFalse(view["subscription"]["price_kept"])
        self.assertEqual(view["options"][8], {"credits": 100, "amount_cents": 3700, "cents_per_credit": 37})
        old = self.client.post("/subscription/change", json={"credits": 100, "amount": 3200, "currency": "eur"})
        self.assertEqual(old.status_code, 409)
        ok = self.client.post("/subscription/change", json={"credits": 100, "amount": 3700, "currency": "eur"})
        self.assertEqual(ok.status_code, 200, ok.text)

    def test_nothing_is_kept_when_the_new_table_prices_plans_the_same(self):
        same_plans = {**NEW, "subscription_rates": OLD_RATES}
        self.running_plan(50)
        self.freeze(AFTER)
        with patch.object(pricing, "PRICE_TABLES", (TABLES[0], same_plans)):
            view = self.client.get("/subscription").json()
        self.assertFalse(view["subscription"]["price_kept"])

    def test_no_plan_no_claim(self):
        self.freeze(AFTER)
        view = self.client.get("/subscription").json()
        self.assertEqual((view["subscription"], view["options"]), (None, None))


class CryptoOrderTest(Frozen, CryptoApi):
    """USDC on Base: the quote follows the table in force, and an order keeps
    the price, the credits and the bonus it was created with."""

    def setUp(self):
        super().setUp()
        self.start_frozen(CHRISTMAS)
        rate_limit.api_limiter.reset()

    def tearDown(self):
        self.stop_frozen()
        super().tearDown()

    def packs(self, path="/crypto/quote"):
        return {p["key"]: p for p in self.client.get(path).json()["packs"]}

    def test_the_quote_reads_the_table_in_force(self):
        before = self.packs()
        self.assertEqual((before["starter"]["amount"], before["builder"]["amount"]), (499, 1999))
        self.assertEqual((before["starter"]["total_credits"], before["builder"]["total_credits"]), (11, 55))
        self.assertEqual(self.packs("/crypto/orders")["builder"]["amount"], 1999)
        self.freeze(AFTER)
        after = self.packs()
        self.assertEqual((after["starter"]["amount"], after["builder"]["amount"]), (599, 2399))
        self.assertEqual((after["starter"]["total_credits"], after["builder"]["total_credits"]), (10, 50))
        self.assertEqual(self.packs("/crypto/orders")["builder"]["amount"], 2399)
        # More euros, more USDC: the amount is worked out from the new price.
        self.assertGreater(float(after["starter"]["usdc_from"]), float(before["starter"]["usdc_from"]))

    def test_an_open_order_keeps_the_price_it_was_created_with(self):
        order = self.create("starter")                                    # 23:59:59 on 31 December, in Sofia
        row = self.row(order["id"])
        self.assertEqual((row.eur_cents, row.credits, row.bonus_credits, row.promo), (499, 10, 1, "christmas_2026"))
        usdc = row.usdc_cents

        self.freeze(AFTER)                                                # the switch, with the order still open
        self.assertEqual(pricing.current_price_cents("starter"), 599)
        self.assertEqual(pricing.pack_bonus_credits("starter"), 0)
        listed = self.client.get("/crypto/orders").json()
        mine = next(o for o in listed["orders"] if o["id"] == order["id"])
        self.assertEqual((mine["amount"], mine["usdc_amount"], mine["credits"], mine["bonus_credits"],
                          mine["total_credits"], mine["status"]), (499, order["usdc_amount"], 10, 1, 11, "pending"))
        row = self.row(order["id"])
        self.assertEqual((row.eur_cents, row.usdc_cents, row.bonus_credits), (499, usdc, 1))

        # Paid after the switch, the amount the order asked for is still the match.
        self.chain.pay(tx(1), row)
        checked = self.submit(order["id"], tx(1))
        self.assertEqual((checked.status_code, checked.json()["order"]["auto_check"]), (200, "match"))
        self.admin()
        approved = self.approve(order)
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual((approved.json()["granted"], approved.json()["credits_granted"]), (True, 11))
        self.assertEqual(self.credits(), 11)
        purchase = self.db.query(Purchase).one()
        self.assertEqual((purchase.amount, purchase.amount_paid, purchase.credits_purchased, purchase.credits_granted,
                          purchase.promo, purchase.promo_bonus_credits, purchase.presentment_amount),
                         (499, 499, 10, 11, "christmas_2026", 1, usdc))

    def test_a_new_order_after_the_switch_is_at_the_new_price(self):
        self.freeze(AFTER)
        stale = self.client.post("/crypto/orders", json=self.body("starter", amount=499, bonus_credits=1))
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.json()["detail"], "The package has changed. Reload this page and review your purchase.")
        self.assertEqual(self.db.query(CryptoOrder).count(), 0)
        row = self.row(self.create("starter")["id"])
        self.assertEqual((row.eur_cents, row.bonus_credits, row.promo), (599, 0, None))

    def test_two_orders_either_side_of_the_switch_each_keep_their_own(self):
        old = self.create("builder")
        self.freeze(AFTER)
        new = self.create("builder")
        self.assertEqual(sorted((r.eur_cents, r.bonus_credits) for r in self.db.query(CryptoOrder).all()),
                         [(1999, 5), (2399, 0)])
        self.assertLess(float(old["usdc_amount"]), float(new["usdc_amount"]))


# ─── Admin → Overview ─────────────────────────────────────────────────────────

class AdminBlockTest(Frozen, CryptoApi):
    def setUp(self):
        super().setUp()
        self.start_frozen(PLAIN)
        self.admin()

    def tearDown(self):
        self.stop_frozen()
        super().tearDown()

    def block(self):
        r = self.client.get("/admin/overview")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["price_schedule"]

    def test_the_active_table_and_the_next_change(self):
        block = self.block()
        self.assertEqual(block["timezone"], "Europe/Sofia")
        self.assertEqual((block["active"]["id"], block["active"]["valid_from"]), ("2026", "2025-12-31T22:00:00Z"))
        self.assertEqual(block["active"]["packs"], OLD_PACKS)
        self.assertEqual(block["active"]["subscription_rates"], [list(b) for b in OLD_RATES])
        self.assertEqual((block["next"]["id"], block["next"]["valid_from"], block["next"]["valid_from_local"],
                          block["next"]["changes"]), ("2027-01", "2026-12-31T22:00:00Z", "2027-01-01 00:00", True))
        self.assertEqual(block["next"]["packs"], NEW_PACKS)
        self.assertEqual([(t["id"], t["state"]) for t in block["tables"]], [("2026", "active"), ("2027-01", "scheduled")])
        self.assertIsNone(block["overridden_by"])
        self.assertEqual(block["subscriptions_on_earlier_table"], 0)

        self.freeze(AFTER)
        block = self.block()
        self.assertEqual((block["active"]["id"], block["active"]["valid_from_local"]), ("2027-01", "2027-01-01 00:00"))
        self.assertIsNone(block["next"])
        self.assertEqual([(t["id"], t["state"]) for t in block["tables"]], [("2026", "past"), ("2027-01", "active")])

    def test_a_placeholder_table_is_a_change_that_changes_nothing(self):
        copy = {"id": "2027-01", "valid_from": AFTER, "packs": OLD_PACKS, "subscription_rates": OLD_RATES}
        with patch.object(pricing, "PRICE_TABLES", (TABLES[0], copy)):
            block = self.block()
        self.assertEqual((block["next"]["id"], block["next"]["changes"]), ("2027-01", False))

    def test_plans_still_billing_an_earlier_table(self):
        end = datetime.utcnow() + timedelta(days=9)
        for ref, created, status in (("a", datetime(2026, 12, 20, 9, 0), "active"),
                                     ("b", datetime(2026, 12, 31, 21, 59, 59), "active"),
                                     ("c", datetime(2026, 12, 31, 22, 0, 0), "active"),      # the new table's first second
                                     ("d", datetime(2026, 11, 2, 9, 0), "canceled")):
            self.db.add(Subscription(id=ref, user_id=self.user.id, status=status, credits_per_month=50,
                                     amount_cents=1600, currency="eur", allowed_plans="[[50, 1600]]",
                                     stripe_subscription_id=f"sub_{ref}", current_period_end=end, created_at=created))
        self.db.commit()
        self.assertEqual(self.block()["subscriptions_on_earlier_table"], 0)
        self.freeze(AFTER)
        self.assertEqual(self.block()["subscriptions_on_earlier_table"], 2)

    def test_the_block_says_when_something_else_is_charged(self):
        self.freeze(AFTER)
        basis = {"cost_avg": 0.12, "cost_p90": 0.25, "pro_generation_avg": 1.4, "pro_generation_p90": 2.1}
        with patch.dict(pricing.PRICES_2027, basis), patch.dict(os.environ, {"PRICES_2027_ENABLED": "1"}):
            self.assertEqual(self.block()["overridden_by"], "prices_2027")
        self.assertIsNone(self.block()["overridden_by"])
        pricing.set_credits_v2_live(True)
        try:
            self.assertEqual(pricing.price_schedule()["overridden_by"], "credits_v2")
        finally:
            pricing.set_credits_v2_live(False)


class OtherSwitchesTest(unittest.TestCase):
    """The 2027 formula prices (PRICES_2027_ENABLED) and credits v2
    (CREDITS_V2_ENABLED) are each behind their own flag, both off by default.
    With the flags off the table decides; with one on, it still wins."""

    def test_with_the_flags_off_the_table_is_what_is_charged(self):
        with switching(), patch.dict(os.environ, PLAIN):
            self.assertEqual(pricing.prices_2027_status(AFTER), "off")
            self.assertFalse(pricing.credits_v2_live())
            self.assertEqual(pricing.current_price_cents("starter", AFTER), 599)

    def test_the_formula_prices_win_while_their_flag_is_on(self):
        basis = {"cost_avg": 0.12, "cost_p90": 0.25, "pro_generation_avg": 1.4, "pro_generation_p90": 2.1}
        with switching(), patch.dict(pricing.PRICES_2027, basis), patch.dict(os.environ, {**PLAIN, "PRICES_2027_ENABLED": "1"}):
            self.assertTrue(pricing.prices_2027_active(AFTER))
            self.assertEqual(pricing.current_price_cents("starter", AFTER), pricing.pack_price_2027_cents("starter"))
            self.assertEqual(pricing.subscription_rates(AFTER), pricing.subscription_rates_2027())
            # Before their start nothing of theirs applies.
            self.assertEqual(pricing.current_price_cents("starter", BEFORE), 499)


class OtherSuitesTest(unittest.TestCase):
    """A suite about checkout, credits or emails asserts today's prices by
    their numbers. It must read the same on 31 December as on 1 January, and
    whatever the owner writes into the 2027 table."""

    PIN = re.compile(r"^from first_price_table import setUpModule, tearDownModule\b", re.M)
    READS_PRICING = re.compile(r"^[ \t]*(?:import pricing\b|from pricing import\b)", re.M)

    def suites(self):
        here = Path(__file__).resolve()
        return [p for p in sorted(here.parent.glob("test_*.py")) if p.name != here.name]

    def test_every_suite_that_imports_pricing_runs_on_the_first_table(self):
        unpinned = [p.name for p in self.suites()
                    if self.READS_PRICING.search(p.read_text(encoding="utf-8"))
                    and not self.PIN.search(p.read_text(encoding="utf-8"))]
        self.assertEqual(unpinned, [], "add: from first_price_table import setUpModule, tearDownModule  # noqa: F401")
        self.assertGreater(sum(1 for p in self.suites() if self.PIN.search(p.read_text(encoding="utf-8"))), 10)

    # Everything in pricing.py that answers from the table in force.
    PRICE_READS = {"current_price_cents", "regular_price_cents", "subscription_price_cents", "subscription_options",
                   "subscription_rates", "packs_on_sale", "catalog", "discount_pct", "price_table", "next_price_table",
                   "price_table_catalog", "price_schedule", "christmas_ends_at", "black_friday_ends_at",
                   "christmas_status", "black_friday_status", "pack_bonus_credits"}

    def read_at_import(self, source):
        """(line, function) for every price read that runs while the file is
        imported: at module level, in a class body, a decorator or a default
        argument — anywhere but inside a function or a lambda."""
        tree = ast.parse(source)
        from_pricing = {a.asname or a.name: a.name for node in ast.walk(tree)
                        if isinstance(node, ast.ImportFrom) and node.module == "pricing" for a in node.names}
        found, reads = [], self.PRICE_READS

        class AtImport(ast.NodeVisitor):
            def visit_FunctionDef(self, node):
                for part in [*node.decorator_list, *node.args.defaults, *(d for d in node.args.kw_defaults if d)]:
                    self.visit(part)                            # these run at import; the body does not

            visit_AsyncFunctionDef = visit_FunctionDef

            def visit_Lambda(self, node):
                pass

            def visit_Call(self, node):
                f = node.func
                if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "pricing":
                    name = f.attr
                else:
                    name = from_pricing.get(f.id) if isinstance(f, ast.Name) else None
                if name in reads:
                    found.append((node.lineno, name))
                self.generic_visit(node)

        AtImport().visit(tree)
        return found

    def test_no_suite_reads_a_price_while_it_is_imported(self):
        """setUpModule cuts the tables to the first one before a suite's tests
        run — after the file was imported. A constant computed from the table
        in force in a class body (AMOUNT = pricing.subscription_price_cents(100))
        would be the next table's from 1 January on, beside tests that run on
        the first: read prices inside the tests."""
        self.assertEqual(self.read_at_import("import pricing\nclass T:\n    A = pricing.subscription_price_cents(100)\n"),
                         [(3, "subscription_price_cents")])
        self.assertEqual(self.read_at_import("from pricing import current_price_cents as price\nP = [price('starter')]\n"),
                         [(2, "current_price_cents")])
        self.assertEqual(self.read_at_import("from pricing import current_price_cents\ndef f(x=current_price_cents('starter')): pass\n"),
                         [(2, "current_price_cents")])
        self.assertEqual(self.read_at_import(
            "import pricing\nclass T:\n    def test(self):\n        return pricing.catalog()\n    late = lambda: pricing.catalog()\n"), [])
        early = {p.name: self.read_at_import(p.read_text(encoding="utf-8")) for p in self.suites()}
        self.assertEqual({name: reads for name, reads in early.items() if reads}, {})

    def test_this_suite_runs_on_the_real_tables(self):
        self.assertIsNone(self.PIN.search(Path(__file__).read_text(encoding="utf-8")))
        self.assertFalse(hasattr(sys.modules[__name__], "setUpModule"))
        self.assertGreaterEqual(len(pricing.PRICE_TABLES), 2)

    def test_a_pinned_suite_reads_todays_prices_either_side_of_the_switch(self):
        with patch.object(pricing, "PRICE_TABLES", TABLES):
            self.assertEqual(pricing.current_price_cents("starter", AFTER), 599)
            first_price_table.setUpModule()
            try:
                self.assertEqual(pricing.PRICE_TABLES, (TABLES[0],))
                for at in (BEFORE, AFTER, AFTER + timedelta(days=400)):
                    self.assertEqual(pricing.current_price_cents("starter", at), 499)
                    self.assertEqual(pricing.current_price_cents("builder", at), 1999)
                    self.assertEqual(pricing.subscription_price_cents(100, at), 3200)
                    self.assertIsNone(pricing.next_price_table(at))
                # The December bonus ends by its own date there, not by a table.
                self.assertEqual(pricing.christmas_ends_at(), pricing.CHRISTMAS_ENDS_AT)
                first_price_table.setUpModule()                 # a second call keeps the first's record
            finally:
                first_price_table.tearDownModule()
            self.assertIs(pricing.PRICE_TABLES, TABLES)
            first_price_table.tearDownModule()                  # nothing left to put back
            self.assertIs(pricing.PRICE_TABLES, TABLES)
            self.assertEqual(pricing.current_price_cents("starter", AFTER), 599)


if __name__ == "__main__":
    unittest.main()
