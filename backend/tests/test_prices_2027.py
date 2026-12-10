"""The 2027 prices (pricing.PRICES_2027*, 2026-12): prices computed from the
measured cost of a credit and a target margin per product, behind
PRICES_2027_ENABLED, from 1 January 2027 00:00 Europe/Sofia.

Covers:
  - the cost basis math (cost_basis.percentile / measure / free_credit_cost) by
    hand, and the read-only report end to end on a SQLite database
    (tools/cost_basis_report.py → cost_basis.figures_from_report)
  - the formula: a pack rounded up to x.99, a plan band up to a whole cent at
    its smallest size, VAT, never below today's price; by hand and over a
    sweep of costs
  - THE FLOOR: no price nets below cost_p90 — packs with the new-buyer bonus on
    top, every plan size, no band under cost_p90 / 0.65; and that the check
    has teeth
  - the switch: off by default, off without a cost basis, scheduled / live on
    the server's clock, exactly where the Christmas bonus ends; never with the
    Christmas or Black Friday bonus, never with the launch prices; the catalog
    carries no 2026 price once live
  - the grace: a plan from before the switch keeps the 2026 grid until the end
    of 31 March 2027 in Sofia
  - the endpoints with Stripe faked: packs and new plans at the server's 2027
    price, a stale page's 409, a checkout opened before the switch paid after
    it, a renewal at the old price, a size change inside and after the grace,
    balances untouched, GET /subscription's options, /admin/overview's block
  - tools/move_subscribers_2027.py: dry run, the refusals, the move
  - the generated table (docs/pricing/2027-prices.md) is what
    tools/render_prices_2027.py writes now, and the cost figures in pricing.py
    are the report's

Run directly:  python3 tests/test_prices_2027.py
"""
import importlib.util
import io
import json
import os
import sys
import unittest
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fastapi.testclient import TestClient

import admin_metrics
import cost_basis
import main
import pricing
from admin_metrics import GenFact
from admin_session import trust_admin_session
from legal import REFUND_POLICY_VERSION, TERMS_VERSION
from model_tiers import TIERS
from models import CreditLedger, Generation, Purchase, Subscription, User, get_db
from pricing import CREDIT_PACKS, SUBSCRIPTION_PLAN
from test_credits import checkout_event, make_session, make_user
from test_subscriptions import ApiBase, apply, give_sub, invoice_event
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
SOFIA = ZoneInfo("Europe/Sofia")
PACKS = ("starter", "builder")
SIZES = range(SUBSCRIPTION_PLAN["min_credits"], SUBSCRIPTION_PLAN["max_credits"] + 1, SUBSCRIPTION_PLAN["step"])
ON = {"PRICES_2027_ENABLED": "1", "CHRISTMAS_ENABLED": "", "BLACK_FRIDAY_ENABLED": ""}
OFF = {"PRICES_2027_ENABLED": "", "CHRISTMAS_ENABLED": "", "BLACK_FRIDAY_ENABLED": ""}
START = datetime(2026, 12, 31, 22, tzinfo=timezone.utc)     # 1 January 2027 00:00 in Sofia
GRACE_END = datetime(2027, 3, 31, 21, tzinfo=timezone.utc)  # 1 April 2027 00:00 in Sofia (summer time)
LIVE = datetime(2027, 1, 15, 12, tzinfo=timezone.utc)
RATES_2026 = SUBSCRIPTION_PLAN["rates"]


def tool(name):
    spec = importlib.util.spec_from_file_location(name, BACKEND / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


render_tool = tool("render_prices_2027")
report_tool = tool("cost_basis_report")
move_tool = tool("move_subscribers_2027")


@contextmanager
def basis(cost_p90=0.25, cost_avg=0.12, pro_avg=1.4, pro_p90=2.1, vat=0.0, **margins):
    """A cost basis for the block: the worked example of this file unless a
    test says otherwise (€0.25 p90, €0.12 average a credit)."""
    with patch.dict(pricing.PRICES_2027, {"cost_avg": cost_avg, "cost_p90": cost_p90,
                                          "pro_generation_avg": pro_avg, "pro_generation_p90": pro_p90}), \
            patch.dict(pricing.PRICES_2027["margins"], margins), patch.object(pricing, "VAT_RATE", vat):
        yield


def price_2026(credits):
    return credits * pricing._rate_at(RATES_2026, credits)


# ─── The cost basis ───────────────────────────────────────────────────────────

FX = 0.9
T0 = datetime(2026, 11, 20, 12, 0, 0)
SONNET55, SONNET46, OPUS55 = "claude-sonnet-5-5", "claude-sonnet-4-6", "claude-opus-5-5"
_ids = iter(range(1, 100_000))


def gen(minute, *, type="script", model=SONNET55, out=0, credits=1, failed=False, conv=None, user=1, id=None):
    """One generation as the report reads it. Output tokens only: Sonnet 5.5
    $10 per million (10k = $0.10 = €0.09 at FX), Sonnet 4.6 $15, Opus 5.5 $20."""
    return GenFact(id=id if id is not None else next(_ids), created_at=T0 + timedelta(minutes=minute), user_id=user,
                   type=type, model=model, usage={"output_tokens": out} if out else None,
                   credits_charged=0 if failed else credits, failed=failed, retried=False,
                   framework=None, conversation_id=conv)


def plan(minute, conv, user=1):
    """A free chat plan: 2k output tokens on Sonnet 4.6 = $0.03 = €0.027."""
    return gen(minute, type="chat_plan", model=SONNET46, out=2_000, credits=0, conv=conv, user=user)


class PercentileTest(unittest.TestCase):
    def test_nearest_rank(self):
        self.assertIsNone(cost_basis.percentile([], 90))
        self.assertEqual(cost_basis.percentile([7], 50), 7)
        self.assertEqual(cost_basis.percentile([7], 90), 7)
        self.assertEqual(cost_basis.percentile([2, 1], 50), 1)           # the smallest value with ≥ 50% at or below
        self.assertEqual(cost_basis.percentile([2, 1], 90), 2)
        values = list(range(1, 11))                                      # 1..10
        self.assertEqual(cost_basis.percentile(values, 50), 5)
        self.assertEqual(cost_basis.percentile(values, 90), 9)
        self.assertEqual(cost_basis.percentile(values, 91), 10)
        self.assertEqual(cost_basis.percentile(values, 100), 10)
        self.assertEqual(cost_basis.percentile(range(1, 101), 90), 90)

    def test_it_never_interpolates(self):
        # A small sample errs upward: the p90 of two runs is the dearer one.
        self.assertEqual(cost_basis.percentile([0.10, 0.40], 90), 0.40)


class MeasureTest(unittest.TestCase):
    """Worked by hand. Chat 7: two plans → build S1; a plan → a failed build →
    build S3. Chat 8: a plan nobody built from. Two RPForge 2.0 builds."""

    def setUp(self):
        self.gens = [
            plan(0, conv=7), plan(1, conv=7),
            gen(2, out=10_000, conv=7),                                  # S1 €0.09 + €0.054 of plans
            plan(3, conv=7),
            gen(4, out=5_000, conv=7, failed=True),                      # €0.045, never charged
            gen(5, out=10_000, conv=7),                                  # S3 €0.09 + €0.027
            plan(6, conv=8),                                             # overhead €0.027
            gen(7, model=OPUS55, out=50_000, credits=8),                 # €0.90
            gen(8, model=OPUS55, out=75_000, credits=8),                 # €1.35
        ]
        self.m = cost_basis.measure(self.gens, FX)

    def test_the_totals(self):
        self.assertEqual(self.m["runs"], 9)
        self.assertEqual(self.m["credits_charged"], 18)
        self.assertAlmostEqual(self.m["total_cost_eur"], 2.583)
        self.assertAlmostEqual(self.m["blended_per_credit_eur"], 2.583 / 18)
        o = self.m["overhead"]
        self.assertEqual((o["plan_calls"], o["plans_attributed"], o["plans_unattributed"]), (4, 3, 1))
        self.assertAlmostEqual(o["cost_eur"], 0.027)
        self.assertAlmostEqual(o["per_charged_credit_eur"], 0.027 / 18)

    def test_standard_per_credit(self):
        s = self.m["tiers"]["standard"]
        self.assertEqual((s["runs"], s["delivered"], s["failed"], s["credits_charged"]), (3, 2, 1, 2))
        self.assertAlmostEqual(s["failure_rate"], 1 / 3)
        # As /admin/costs has it: delivered + failed cost over the credits charged.
        self.assertAlmostEqual(s["avg_per_credit_eur"], (0.18 + 0.045) / 2)
        load = 0.045 / 2 + 0.027 / 18                                    # the failed run + the overhead share
        self.assertAlmostEqual(s["failed_load_per_credit_eur"], 0.0225)
        self.assertAlmostEqual(s["cost_avg_per_credit_eur"], (0.18 + 0.081) / 2 + load)
        self.assertEqual(s["per_credit"]["n"], 2)
        self.assertAlmostEqual(s["per_credit"]["p50"], 0.117)
        self.assertAlmostEqual(s["per_credit"]["p90"], 0.144)
        self.assertAlmostEqual(s["per_credit"]["max"], 0.144)
        self.assertAlmostEqual(s["cost_p90_per_credit_eur"], 0.144 + load)
        self.assertAlmostEqual(s["loaded_per_credit"]["p50"], 0.117 + load)
        self.assertTrue(s["small_sample"])

    def test_the_admin_average_is_the_admin_panels(self):
        """GET /admin/costs' own average for the tier's row — delivered and
        failed cost over the credits charged — is the report's `avg_per_credit_eur`."""
        table = admin_metrics.cost_table(
            [(g.id, g.type, g.model, g.usage, g.credits_charged, g.failed, g.image_count) for g in self.gens],
            0.36, usd_to_eur=FX)
        rows = {r["tier"]: r for r in table}
        for tier in ("standard", "pro"):
            self.assertAlmostEqual(self.m["tiers"][tier]["avg_per_credit_eur"], rows[tier]["avg_eur_per_credit"], places=4)

    def test_pro_per_generation(self):
        p = self.m["tiers"]["pro"]
        self.assertEqual((p["delivered"], p["failed"], p["credits_charged"], p["credits_per_build"]), (2, 0, 16, 8))
        self.assertEqual(p["failure_rate"], 0)
        load = 0.027 / 18
        self.assertAlmostEqual(p["per_generation"]["p90"], 1.35)
        self.assertAlmostEqual(p["loaded_per_generation"]["p90"], 1.35 + 8 * load)
        self.assertAlmostEqual(p["loaded_per_generation"]["avg"], 1.125 + 8 * load)
        self.assertAlmostEqual(p["cost_avg_per_credit_eur"], 2.25 / 16 + load)

    def test_every_euro_lands_on_a_credit(self):
        """The loaded average times the credits charged, over the tiers, is
        everything Anthropic billed: nothing is left out and nothing twice."""
        total = sum(t["cost_avg_per_credit_eur"] * t["credits_charged"]
                    for t in self.m["tiers"].values() if t["credits_charged"])
        self.assertAlmostEqual(total, self.m["total_cost_eur"])

    def test_a_tier_without_a_delivered_run_has_no_figure(self):
        m = cost_basis.measure([gen(0, out=10_000, failed=True)], FX)
        s = m["tiers"]["standard"]
        self.assertEqual((s["delivered"], s["failed"], s["failure_rate"]), (0, 1, 1.0))
        self.assertIsNone(s["cost_avg_per_credit_eur"])
        self.assertIsNone(s["cost_p90_per_credit_eur"])
        self.assertIsNone(m["blended_per_credit_eur"])

    def test_the_free_signup_credit(self):
        gens = [plan(0, conv=1, user=5), gen(1, out=5_000, failed=True, user=5, conv=1),
                gen(2, out=10_000, user=5, conv=1),                      # the bonus credit, spent
                gen(3, out=10_000, user=6)]                              # a paying account: not counted
        f = cost_basis.free_credit_cost(gens, {5, 9}, bonuses_granted=2, credits_sold=60, usd_to_eur=FX)
        self.assertEqual((f["accounts_with_runs"], f["runs"], f["plan_calls"], f["failed_runs"], f["credits_spent"]),
                         (1, 3, 1, 1, 1))
        self.assertAlmostEqual(f["cost_eur"], 0.027 + 0.045 + 0.09)
        self.assertAlmostEqual(f["per_bonus_granted_eur"], 0.081)
        self.assertAlmostEqual(f["per_credit_spent_eur"], 0.162)
        self.assertAlmostEqual(f["per_credit_sold_eur"], 0.162 / 60)
        empty = cost_basis.free_credit_cost([], set(), 0, 0)
        self.assertIsNone(empty["per_bonus_granted_eur"])


class ReportTest(unittest.TestCase):
    """The read-only report on a real (SQLite) database, and its figures read
    back the way pricing.py takes them."""

    def setUp(self):
        self.db, self.engine = make_session()
        self.now = datetime(2026, 12, 6, 12, 0, 0)
        self.admin = make_user(self.db, email="admin@test.io", is_admin=True)
        self.buyer = make_user(self.db, email="buyer@test.io")
        self.free = make_user(self.db, email="free@test.io")
        self._id = iter(range(1, 1000))

        def add(user, days_ago, model, out, credits, type="script", failed=False, conv=None):
            self.db.add(Generation(
                id=next(self._id), user_id=user.id, type=type,
                input_params=json.dumps({"conversation_id": conv} if conv else {}),
                output=None if failed else json.dumps({"files": []}), model=model,
                token_usage=json.dumps({"output_tokens": out}), credits_charged=0 if failed else credits,
                created_at=self.now - timedelta(days=days_ago)))

        for i in range(10):                                              # ten Standard builds, 1k..10k tokens
            add(self.buyer, 1 + i, SONNET55, 1_000 * (i + 1), 1)
        add(self.buyer, 2, SONNET55, 5_000, 0, failed=True)
        add(self.buyer, 3, OPUS55, 50_000, 8)
        add(self.buyer, 4, OPUS55, 100_000, 8)
        add(self.admin, 2, SONNET55, 100_000, 1)                         # an admin's own test run
        add(self.free, 5, SONNET46, 2_000, 0, type="chat_plan", conv=41)
        add(self.free, 5, SONNET55, 20_000, 1, conv=41)
        add(self.buyer, 45, SONNET55, 900_000, 1)                        # outside the 30 days
        self.db.add(Purchase(id="p1", user_id=self.buyer.id, pack="builder", credits_purchased=50, credits_granted=50,
                             amount=1999, currency="eur", payment_status="paid",
                             granted_at=self.now - timedelta(days=6)))
        self.db.add(CreditLedger(user_id=self.free.id, delta=1, reason="signup_bonus",
                                 created_at=self.now - timedelta(days=6)))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _report(self):
        with self.engine.connect() as conn:
            data = report_tool.collect(conn, self.now, 30)
            compare = report_tool.collect(conn, self.now, 90)
        return data, report_tool.render(data, compare, self.now)

    def test_the_window_the_two_measurements_and_the_free_credit(self):
        data, _ = self._report()
        self.assertEqual(data["all"]["runs"], 16)
        self.assertEqual(data["customers"]["runs"], 15)
        self.assertEqual(data["admin_runs"], 1)
        fx = admin_metrics.USD_TO_EUR
        s = data["customers"]["tiers"]["standard"]
        self.assertEqual((s["delivered"], s["failed"], s["credits_charged"]), (11, 1, 11))
        # 12 calls of one tier, 1 failed; the 9th dearest of the 11 delivered
        # runs' own costs is the 20k-token build with its plan... by rank:
        # costs 1k..10k tokens and 20k + the plan; nearest rank 90% of 11 = the 10th.
        own = sorted([1_000 * (i + 1) * 10 / 1e6 * fx for i in range(10)] + [(20_000 * 10 + 2_000 * 15) / 1e6 * fx])
        load = 5_000 * 10 / 1e6 * fx / 11                                # the failed run over the tier's credits
        self.assertAlmostEqual(s["cost_p90_per_credit_eur"], own[9] + load)
        self.assertEqual(data["free"]["bonuses_granted"], 1)
        self.assertEqual((data["free"]["runs"], data["free"]["credits_spent"]), (2, 1))
        self.assertEqual(data["purchases"]["credits_sold"], 50)

    def test_the_figures_read_back(self):
        data, report = self._report()
        for measurement, key in (("all_accounts", "all"), ("customers_only", "customers")):
            figures = cost_basis.figures_from_report(report, measurement)
            tiers = data[key]["tiers"]
            self.assertEqual(figures["cost_p90"], round(tiers["standard"]["cost_p90_per_credit_eur"], 4))
            self.assertEqual(figures["cost_avg"], round(tiers["standard"]["cost_avg_per_credit_eur"], 4))
            self.assertEqual(figures["pro_generation_p90"], round(tiers["pro"]["loaded_per_generation"]["p90"], 4))
            self.assertEqual(figures["pro_generation_avg"], round(tiers["pro"]["loaded_per_generation"]["avg"], 4))
        # The admin's 100k-token run is in one measurement and not the other.
        self.assertGreater(cost_basis.figures_from_report(report)["cost_avg"],
                           cost_basis.figures_from_report(report, "customers_only")["cost_avg"])
        with self.assertRaises(ValueError):
            cost_basis.figures_from_report(report, "everyone")

    def test_the_report_names_no_one_and_writes_nothing(self):
        before = self.db.query(Generation).count()
        _, report = self._report()
        for word in ("admin@test.io", "buyer@test.io", "free@test.io"):
            self.assertNotIn(word, report)
        self.assertEqual(self.db.query(Generation).count(), before)
        for sql in (report_tool.GENERATIONS_SQL, report_tool.USERS_SQL, report_tool.PURCHASES_SQL,
                    report_tool.BONUSES_SQL, report_tool.GRANTS_SQL):
            self.assertTrue(sql.lstrip().upper().startswith("SELECT"), sql)
            self.assertIn(sql, report)                                   # the SQL used is in the report

    def test_todays_prices_in_the_report_are_the_2026_list_also_after_the_switch(self):
        with basis(), patch.dict(os.environ, ON), patch.object(pricing, "PRICES_2027_STARTS_AT",
                                                               datetime.now(timezone.utc) - timedelta(days=1)):
            self.assertTrue(pricing.prices_2027_active())
            _, report = self._report()
        self.assertIn("| Monthly — 50 credits | €16.00 | 50 |", report)
        self.assertIn("| Starter — 10 credits | €4.99 | 10 |", report)


# ─── The formula ──────────────────────────────────────────────────────────────

class FormulaTest(unittest.TestCase):
    def test_round_up_to_99(self):
        for cents, want in ((0, 99), (1, 99), (99, 99), (99.5, 199), (100, 199), (499, 499), (499.01, 599),
                            (500, 599), (532.45, 599), (2138.27, 2199), (2199, 2199), (2199.0001, 2299)):
            self.assertEqual(pricing.round_up_to_99(Decimal(str(cents))), want, cents)

    def test_the_formula_by_hand(self):
        # ((10 × 0.25) / (1 − 0.50) / (1 − 0) + 0.25) / (1 − 0.014) = 5.25 / 0.986 = €5.3245
        self.assertAlmostEqual(float(pricing.formula_price_cents(10, 0.25, 0.50)), 532.4543, places=3)
        # VAT 0.20: (5 / 0.8 + 0.25) / 0.986 = €6.5923
        self.assertAlmostEqual(float(pricing.formula_price_cents(10, 0.25, 0.50, 0.20)), 659.2292, places=3)
        # Builder: (50 × 0.25 / 0.60 + 0.25) / 0.986 = €21.3827
        self.assertAlmostEqual(float(pricing.formula_price_cents(50, 0.25, 0.40)), 2138.2691, places=3)

    def test_packs_round_up_to_the_next_99(self):
        with basis():
            self.assertEqual((pricing.pack_price_2027_cents("starter"), pricing.pack_price_2027_cents("builder")),
                             (599, 2199))
            self.assertEqual((pricing.pack_price_2027_cents("starter", 0.20), pricing.pack_price_2027_cents("builder", 0.20)),
                             (699, 2699))

    def test_vat_rate_is_the_default_vat(self):
        with basis(vat=0.20):
            self.assertEqual(pricing.pack_price_2027_cents("starter"), 699)
            self.assertEqual(pricing.pack_price_2027_cents("starter", 0.0), 599)    # an explicit rate wins
            self.assertEqual(pricing.subscription_rates_2027(), pricing.subscription_rates_2027(0.20))

    def test_plan_bands_round_up_to_a_cent_at_their_smallest_size(self):
        # 20 credits: (20 × 0.25 / 0.65 + 0.25) / 0.986 = €8.0551 → 40.28c → 41c.
        # 50: 39.51c → 40c.   150: 39.18c → 40c.   300: 39.09c → 40c.
        with basis():
            self.assertEqual(pricing.subscription_formula_rates(), ((20, 41), (50, 40), (150, 40), (300, 40)))
            self.assertEqual(pricing.subscription_rates_2027(), ((20, 41), (50, 40), (150, 40), (300, 40)))
            self.assertEqual(pricing.subscription_rates_2027(0.20), ((20, 51), (50, 50), (150, 49), (300, 49)))

    def test_the_four_bands_are_the_ones_asked_for(self):
        self.assertEqual(pricing.PRICES_2027["subscription_bands"], (20, 50, 150, 300))
        with basis():
            rows = [r for r in pricing.prices_2027_table() if r["product"] == "subscription"]
        self.assertEqual([r["band"] for r in rows], [[20, 40], [50, 140], [150, 290], [300, 500]])
        self.assertEqual(pricing.PRICES_2027["margins"], {"starter": 0.50, "builder": 0.40, "subscription": 0.35})

    def test_credit_counts_are_kept(self):
        self.assertEqual({k: p["credits"] for k, p in CREDIT_PACKS.items()}, {"starter": 10, "builder": 50})
        with basis():
            self.assertEqual([r["credits"] for r in pricing.prices_2027_table()][:2], [10, 50])

    def test_never_below_todays_price(self):
        """A cost so low that the formula asks for less: today's prices stay,
        and the table says so."""
        with basis(cost_p90=0.05, cost_avg=0.03):
            self.assertEqual(pricing.pack_formula_cents("starter"), 199)
            self.assertEqual(pricing.pack_price_2027_cents("starter"), 499)
            self.assertEqual(pricing.pack_price_2027_cents("builder"), 1999)
            self.assertEqual(pricing.subscription_rates_2027(), ((20, 35), (50, 32), (150, 31), (300, 31)))
            for row in pricing.prices_2027_table():
                self.assertFalse(row["raised"], row["label"])
                self.assertEqual(row["new_cents"], row["old_cents"])
                self.assertLess(row["formula_cents"], row["old_cents"])

    def test_the_table_by_hand(self):
        with basis():
            starter, builder, band = pricing.prices_2027_table()[:3]
        self.assertEqual((starter["old_cents"], starter["new_cents"], starter["raised"]), (499, 599, True))
        # (599 × 0.986 − 25) / 10 = 56.56c;  margin at p90 = 1 − 25 / 56.56
        self.assertAlmostEqual(starter["net_per_credit_eur"], 0.56561, places=4)
        self.assertAlmostEqual(starter["margin_p90"], 1 - 0.25 / 0.56561, places=4)
        self.assertAlmostEqual(starter["margin_avg"], 1 - 0.12 / 0.56561, places=4)
        self.assertAlmostEqual(starter["old_net_per_credit_eur"], pricing.net_per_credit_eur(499, 10))
        self.assertEqual((builder["old_cents"], builder["new_cents"]), (1999, 2199))
        self.assertEqual((band["old_cents"], band["new_cents"], band["old_rate_cents"], band["new_rate_cents"]),
                         (700, 820, 35, 41))

    def test_net_per_credit_with_vat(self):
        # (699 × 0.986 − 25) × 0.8 / 10 = 53.14c
        self.assertAlmostEqual(pricing.net_per_credit_eur(699, 10, 0.20), 0.531371, places=5)
        self.assertEqual(pricing.net_per_credit_eur(699, 10), pricing.net_per_credit_eur(699, 10, 0.0))

    def test_the_vat_rate_env(self):
        self.assertEqual(pricing._vat_rate(None), 0.0)
        self.assertEqual(pricing._vat_rate(""), 0.0)
        self.assertEqual(pricing._vat_rate("0"), 0.0)
        self.assertEqual(pricing._vat_rate("0.20"), 0.2)
        for bad in ("20", "1", "-0.1", "twenty", "20%"):
            with self.assertRaises(ValueError, msg=bad):
                pricing._vat_rate(bad)
        self.assertIn('VAT_RATE: float = _vat_rate(os.getenv("VAT_RATE"))', Path(pricing.__file__).read_text())


# ─── The floor ────────────────────────────────────────────────────────────────

def below_cost(vat):
    """Every product whose 2027 price nets less than cost_p90 a credit after
    Stripe and VAT — a pack over its credits plus the new-buyer bonus, every
    size of the monthly plan — and every band under cost_p90 / (1 − margin)."""
    cost = pricing.PRICES_2027["cost_p90"]
    out = []
    for key, pack in CREDIT_PACKS.items():
        price = pricing.pack_price_2027_cents(key, vat)
        for credits in (pack["credits"], pack["credits"] + main.LAUNCH_BONUS_CREDITS):
            net = pricing.net_per_credit_eur(price, credits, vat)
            if net < cost:
                out.append((key, credits, price, net))
    rates = pricing.subscription_rates_2027(vat)
    for credits in SIZES:
        price = credits * pricing._rate_at(rates, credits)
        for granted in (credits, credits + main.LAUNCH_BONUS_CREDITS):
            net = pricing.net_per_credit_eur(price, granted, vat)
            if net < cost:
                out.append(("subscription", granted, price, net))
    floor = cost / (1 - pricing.PRICES_2027["margins"]["subscription"])
    out += [("band", start, cents, floor) for start, cents in rates if cents / 100 < floor]
    return out


class FloorTest(unittest.TestCase):
    """No 2027 price nets below what a credit costs at p90."""

    COSTS = [round(0.01 * i, 2) for i in range(1, 81)]                   # €0.01 .. €0.80 a credit

    def test_no_price_nets_below_cost_p90_at_any_cost(self):
        for cost in self.COSTS:
            for vat in (0.0, 0.20):
                with basis(cost_p90=cost, cost_avg=cost / 2):
                    self.assertEqual(below_cost(vat), [], (cost, vat))
                    self.assertGreaterEqual(pricing.lowest_net_per_credit_2027(vat), cost)

    def test_every_product_keeps_its_target_margin_at_p90(self):
        for cost in self.COSTS:
            for vat in (0.0, 0.20):
                with basis(cost_p90=cost, cost_avg=cost / 2):
                    margins = pricing.PRICES_2027["margins"]
                    for row in pricing.prices_2027_table(vat):
                        target = margins[row["product"]]
                        self.assertGreaterEqual(row["margin_p90"], target - 1e-9, (cost, vat, row["label"]))
                    rates = pricing.subscription_rates_2027(vat)
                    for credits in SIZES:                                # every size, not only a band's first
                        net = pricing.net_per_credit_eur(credits * pricing._rate_at(rates, credits), credits, vat)
                        self.assertGreaterEqual(1 - cost / net, margins["subscription"] - 1e-9, (cost, vat, credits))

    def test_a_pack_is_the_smallest_99_price_the_formula_allows(self):
        for cost in self.COSTS:
            for vat in (0.0, 0.20):
                with basis(cost_p90=cost, cost_avg=cost / 2):
                    for key, pack in CREDIT_PACKS.items():
                        exact = pricing.formula_price_cents(pack["credits"], cost,
                                                            pricing.PRICES_2027["margins"][key], vat)
                        rounded = pricing.pack_formula_cents(key, vat)
                        self.assertEqual(rounded % 100, 99)
                        self.assertGreaterEqual(rounded, exact)
                        self.assertLess(rounded - 100, exact)
                        self.assertEqual(pricing.pack_price_2027_cents(key, vat), max(rounded, pack["regular_cents"]))

    def test_the_plan_ladder_never_rises_and_a_bigger_plan_always_costs_more(self):
        for cost in self.COSTS:
            for vat in (0.0, 0.20):
                with basis(cost_p90=cost, cost_avg=cost / 2):
                    rates = pricing.subscription_rates_2027(vat)
                    cents = [c for _, c in rates]
                    self.assertEqual(cents, sorted(cents, reverse=True), (cost, vat))
                    self.assertEqual([s for s, _ in rates], [20, 50, 150, 300])
                    prices = [c * pricing._rate_at(rates, c) for c in SIZES]
                    self.assertEqual(prices, sorted(set(prices)), (cost, vat))
                    for (start, rate) in rates:                          # never under today's rate
                        self.assertGreaterEqual(rate, pricing._rate_at(RATES_2026, start))

    def test_no_band_under_cost_p90_over_065(self):
        for cost in self.COSTS:
            with basis(cost_p90=cost, cost_avg=cost / 2):
                for start, cents in pricing.subscription_formula_rates():
                    self.assertGreaterEqual(cents / 100, cost / 0.65, (cost, start))

    def test_the_check_has_teeth(self):
        """Were the 2027 prices today's while a credit costs €0.60 at p90, the
        check names every product: each pack, each plan size, each band."""
        with basis(cost_p90=0.60, cost_avg=0.40), \
                patch.object(pricing, "pack_price_2027_cents", lambda key, vat=None: CREDIT_PACKS[key]["regular_cents"]), \
                patch.object(pricing, "subscription_rates_2027", lambda vat=None: ((20, 35), (50, 32), (150, 31), (300, 31))):
            offenders = below_cost(0.0)
        named = {o[0] for o in offenders}
        self.assertEqual(named, {"starter", "builder", "subscription", "band"})
        self.assertEqual(sum(o[0] == "band" for o in offenders), 4)
        self.assertEqual({o[1] for o in offenders if o[0] == "subscription"} & set(SIZES), set(SIZES))
        # One cent under the floor is enough: 38c a credit against 25c / 0.65 = 38.46c.
        with basis(), patch.object(pricing, "subscription_rates_2027",
                                   lambda vat=None: ((20, 41), (50, 40), (150, 40), (300, 38))):
            self.assertEqual([o[:3] for o in below_cost(0.0)], [("band", 300, 38)])

    def test_the_real_cost_basis(self):
        """What is in pricing.py today. Until the cost is measured there are no
        2027 prices and the flag turns nothing on; once it is, every price on
        sale under it nets at least cost_p90 at VAT 0, at 0.20 and at the
        configured rate, and the average cost is not above the p90."""
        if not pricing.prices_2027_ready():
            for key in ("cost_avg", "cost_p90"):
                self.assertIsNone(pricing.PRICES_2027[key])
            with patch.dict(os.environ, ON):
                self.assertEqual(pricing.prices_2027_status(LIVE), "off")
                self.assertEqual(pricing.current_price_cents("starter", LIVE), 499)
            return
        b = pricing.PRICES_2027
        self.assertLessEqual(b["cost_avg"], b["cost_p90"])
        for vat in (0.0, 0.20, pricing.VAT_RATE):
            self.assertEqual(below_cost(vat), [], vat)
            for row in pricing.prices_2027_table(vat):
                self.assertGreaterEqual(row["net_per_credit_eur"], b["cost_p90"], (vat, row["label"]))
                self.assertGreaterEqual(row["new_cents"], row["old_cents"], row["label"])

    def test_the_old_floor_still_bounds_todays_prices(self):
        # €0.30 is not a measured cost: it is what a credit nets at least at
        # the 2026 prices, and the spend cap model_tiers' guards work to.
        self.assertEqual(pricing.COST_FLOOR_PER_CREDIT, 0.30)
        for credits in SIZES:
            self.assertGreaterEqual(pricing.net_per_credit_eur(price_2026(credits), credits), 0.30)


class ProBuildTest(unittest.TestCase):
    """Whether RPForge 2.0's 8 credits cover a build at the 2027 prices."""

    def test_unmeasured_is_no_verdict(self):
        self.assertEqual(TIERS["pro"]["credits"], 8)
        with basis(pro_avg=None, pro_p90=None):
            self.assertIsNone(pricing.pro_build_2027(8))
        with patch.dict(pricing.PRICES_2027, {"cost_avg": None, "cost_p90": None}):
            self.assertIsNone(pricing.pro_build_2027(8))

    def test_profitable(self):
        with basis():                                                    # €2.10 a p90 build
            v = pricing.pro_build_2027(8)
            net = pricing.lowest_net_per_credit_2027()
        self.assertAlmostEqual(net, 0.3894, places=4)                    # 50 credits at 40c: (2000 × 0.986 − 25) / 50
        self.assertAlmostEqual(v["revenue_eur"], 8 * net)
        self.assertTrue(v["profitable_at_avg"] and v["profitable_at_p90"])
        self.assertEqual(v["credits_to_break_even"], 6)                  # 2.10 / 0.3894 = 5.39
        self.assertEqual(v["credits_for_margin"], 9)                     # 2.10 / 0.65 / 0.3894 = 8.30
        self.assertAlmostEqual(v["margin_p90"], 1 - 2.10 / (8 * net))

    def test_not_profitable_says_what_a_build_would_cost(self):
        with basis(pro_p90=3.30):
            v = pricing.pro_build_2027(8)
        self.assertTrue(v["profitable_at_avg"])
        self.assertFalse(v["profitable_at_p90"])
        self.assertEqual(v["credits_to_break_even"], 9)                  # 3.30 / 0.3894 = 8.47
        self.assertEqual(v["credits_for_margin"], 14)                    # 3.30 / 0.65 / 0.3894 = 13.04
        self.assertLess(v["margin_p90"], 0)


# ─── The switch ───────────────────────────────────────────────────────────────

class SwitchTest(unittest.TestCase):
    def test_the_start_is_new_year_in_sofia_where_the_christmas_bonus_ends(self):
        self.assertEqual(pricing.PRICES_2027_STARTS_AT, datetime(2027, 1, 1, 0, 0, tzinfo=SOFIA))
        self.assertEqual(pricing.PRICES_2027_STARTS_AT, START)
        self.assertEqual(pricing.PRICES_2027_STARTS_AT, pricing.CHRISTMAS_ENDS_AT)
        self.assertEqual(pricing._DEFAULT_PRICES_2027_START, pricing._DEFAULT_CHRISTMAS_END)
        self.assertEqual(pricing.CHRISTMAS_ENDS_AT - timedelta(seconds=1),
                         datetime(2026, 12, 31, 23, 59, 59, tzinfo=SOFIA))

    def test_the_grace_ends_with_march_in_sofia(self):
        self.assertEqual(pricing.PRICES_2027_GRACE_ENDS_AT, datetime(2027, 4, 1, 0, 0, tzinfo=SOFIA))
        self.assertEqual(pricing.PRICES_2027_GRACE_ENDS_AT, GRACE_END)   # summer time: UTC+3
        self.assertEqual(pricing.PRICES_2027_GRACE_ENDS_AT - timedelta(seconds=1),
                         datetime(2027, 3, 31, 23, 59, 59, tzinfo=SOFIA))

    def test_env_overrides_read_naive_values_in_sofia(self):
        source = Path(pricing.__file__).read_text()
        self.assertIn('os.getenv("PRICES_2027_STARTS_AT") or _DEFAULT_PRICES_2027_START, SOFIA', source)
        self.assertIn('os.getenv("PRICES_2027_GRACE_ENDS_AT") or _DEFAULT_PRICES_2027_GRACE_END, SOFIA', source)
        self.assertEqual(pricing._parse_iso("2027-01-01T00:00:00", pricing.SOFIA), START)
        self.assertEqual(pricing._parse_iso("2027-04-01T00:00:00", pricing.SOFIA), GRACE_END)

    def test_off_by_default_also_after_the_start(self):
        with basis(), patch.dict(os.environ, OFF):
            self.assertFalse(pricing.prices_2027_enabled())
            self.assertEqual(pricing.prices_2027_status(LIVE), "off")
            self.assertFalse(pricing.prices_2027_active(LIVE))
            self.assertEqual(pricing.current_price_cents("starter", LIVE), 499)
            self.assertEqual(pricing.subscription_price_cents(50, LIVE), 1600)
        for raw in ("0", "false", "no", "off"):
            with basis(), patch.dict(os.environ, {"PRICES_2027_ENABLED": raw}):
                self.assertFalse(pricing.prices_2027_enabled(), raw)
        for raw in ("1", "true", "YES"):
            with patch.dict(os.environ, {"PRICES_2027_ENABLED": raw}):
                self.assertTrue(pricing.prices_2027_enabled(), raw)

    def test_the_flag_turns_nothing_on_without_a_cost_basis(self):
        for missing in ({"cost_p90": None}, {"cost_avg": None}, {"cost_p90": 0}, {"cost_p90": "0.25"},
                        {"cost_avg": True}):
            with basis(), patch.dict(pricing.PRICES_2027, missing), patch.dict(os.environ, ON):
                self.assertFalse(pricing.prices_2027_ready(), missing)
                self.assertEqual(pricing.prices_2027_status(LIVE), "off")
                self.assertEqual(pricing.current_price_cents("builder", LIVE), 1999)
                self.assertEqual(pricing.catalog(LIVE)["prices_2027"]["status"], "off")

    def test_scheduled_then_live_on_the_servers_clock(self):
        with basis(), patch.dict(os.environ, ON):
            for when, status in ((START - timedelta(days=30), "scheduled"), (START - timedelta(seconds=1), "scheduled"),
                                 (START, "live"), (LIVE, "live"), (START + timedelta(days=4000), "live")):
                with self.subTest(when=when):
                    live = status == "live"
                    self.assertEqual(pricing.prices_2027_status(when), status)
                    self.assertEqual(pricing.prices_2027_active(when), live)
                    self.assertEqual(pricing.current_price_cents("starter", when), 599 if live else 499)
                    self.assertEqual(pricing.current_price_cents("builder", when), 2199 if live else 1999)
                    self.assertEqual(pricing.regular_price_cents("builder", when), 2199 if live else 1999)
                    self.assertEqual(pricing.subscription_price_cents(20, when), 820 if live else 700)
                    self.assertEqual(pricing.subscription_price_cents(50, when), 2000 if live else 1600)
                    self.assertEqual(pricing.subscription_rate_cents(500, when), 40 if live else 31)

    def test_nothing_changes_before_the_window_or_with_the_flag_off(self):
        """The whole catalog, field by field, is today's — the new block's own
        status aside."""
        with patch.dict(os.environ, OFF):
            today = pricing.catalog(START - timedelta(days=5))
        with basis(), patch.dict(os.environ, ON):
            scheduled = pricing.catalog(START - timedelta(days=5))
        with basis(), patch.dict(os.environ, OFF):
            off_after = pricing.catalog(LIVE)
        self.assertEqual(today["prices_2027"],
                         {"status": "off", "active": False, "starts_at": "2026-12-31T22:00:00Z", "rises": False})
        self.assertEqual(scheduled["prices_2027"],
                         {"status": "scheduled", "active": False, "starts_at": "2026-12-31T22:00:00Z", "rises": True})
        self.assertEqual(off_after["prices_2027"]["rises"], False, "nothing rises while the flag is off")
        for cat in (scheduled, off_after):
            for key in ("starter", "builder", "subscription"):
                self.assertEqual(cat[key], today[key], key)
        self.assertEqual((today["starter"]["amount_cents"], today["builder"]["amount_cents"]), (499, 1999))
        self.assertEqual([o["amount_cents"] for o in today["subscription"]["options"]], [price_2026(c) for c in SIZES])

    def test_the_live_catalog_carries_no_2026_price(self):
        with basis(), patch.dict(os.environ, ON):
            cat = pricing.catalog(LIVE)
        self.assertEqual(cat["prices_2027"],
                         {"status": "live", "active": True, "starts_at": "2026-12-31T22:00:00Z", "rises": True})
        for key, new in (("starter", 599), ("builder", 2199)):
            pack = cat[key]
            self.assertEqual((pack["amount_cents"], pack["regular_cents"]), (new, new))
            self.assertIsNone(pack["launch_cents"])
            self.assertIsNone(pack["discount_pct"])
            self.assertEqual((pack["credits"], pack["bonus_credits"], pack["total_credits"], pack["promo"]),
                             (CREDIT_PACKS[key]["credits"], 0, CREDIT_PACKS[key]["credits"], None))
            # Nothing a page could show as a "was" price.
            self.assertNotIn(CREDIT_PACKS[key]["regular_cents"], pack.values())
            self.assertNotIn(CREDIT_PACKS[key]["launch_cents"], pack.values())
        options = cat["subscription"]["options"]
        self.assertEqual([o["credits"] for o in options], list(SIZES))
        self.assertEqual((options[0]["amount_cents"], options[0]["cents_per_credit"]), (820, 41))
        self.assertEqual(options[3]["amount_cents"], 2000)                # 50 credits
        for o in options:
            self.assertEqual(o["amount_cents"], o["credits"] * o["cents_per_credit"])
            self.assertNotEqual(o["amount_cents"], price_2026(o["credits"]))
        self.assertEqual(cat["subscription"]["carry_over_pct"], SUBSCRIPTION_PLAN["carry_over_pct"])

    def test_a_switch_that_raises_nothing_announces_no_rise(self):
        """A cost so low that every price stays: scheduled, but no rise to announce."""
        with basis(cost_p90=0.05, cost_avg=0.03), patch.dict(os.environ, ON):
            block = pricing.catalog(START - timedelta(days=5))["prices_2027"]
            self.assertEqual((block["status"], block["rises"]), ("scheduled", False))
            self.assertEqual(pricing.catalog(LIVE)["starter"]["amount_cents"], 499)

    def test_the_christmas_bonus_ends_where_the_new_prices_start(self):
        both = {"PRICES_2027_ENABLED": "1", "CHRISTMAS_ENABLED": "1", "BLACK_FRIDAY_ENABLED": ""}
        last = START - timedelta(seconds=1)                              # 31 December 23:59:59 in Sofia
        with basis(), patch.dict(os.environ, both):
            self.assertEqual(pricing.christmas_status(last), "live")
            self.assertEqual((pricing.current_price_cents("builder", last), pricing.pack_bonus_credits("builder", last),
                              pricing.pack_promo_id("builder", last)), (1999, 5, "christmas_2026"))
            self.assertEqual(pricing.christmas_status(START), "ended")
            self.assertEqual((pricing.current_price_cents("builder", START), pricing.pack_bonus_credits("builder", START),
                              pricing.pack_promo_id("builder", START)), (2199, 0, None))
        # With the 2027 flag off the Christmas bonus ends at the same second.
        with patch.dict(os.environ, {**both, "PRICES_2027_ENABLED": ""}):
            self.assertEqual(pricing.pack_bonus_credits("builder", last), 5)
            self.assertEqual(pricing.pack_bonus_credits("builder", START), 0)
            self.assertEqual(pricing.current_price_cents("builder", START), 1999)

    def test_no_bonus_ever_rides_on_a_2027_price(self):
        """Were the Christmas or Black Friday window moved into January, the
        new prices would still come without the bonus."""
        every = {"PRICES_2027_ENABLED": "1", "CHRISTMAS_ENABLED": "1", "BLACK_FRIDAY_ENABLED": "1"}
        late = LIVE + timedelta(days=30)
        with basis(), patch.dict(os.environ, every), \
                patch.multiple(pricing, CHRISTMAS_ENDS_AT=late, BLACK_FRIDAY_STARTS_AT=START - timedelta(days=1),
                               BLACK_FRIDAY_ENDS_AT=late):
            self.assertEqual(pricing.christmas_status(LIVE), "live")
            self.assertEqual(pricing.black_friday_status(LIVE), "live")
            self.assertFalse(pricing.christmas_active(LIVE))
            self.assertFalse(pricing.black_friday_active(LIVE))
            cat = pricing.catalog(LIVE)
            for pack in PACKS:
                self.assertEqual(pricing.pack_bonus_credits(pack, LIVE), 0)
                self.assertIsNone(pricing.pack_promo_id(pack, LIVE))
                self.assertEqual((cat[pack]["bonus_credits"], cat[pack]["promo"]), (0, None))
            self.assertFalse(cat["christmas"]["active"])
            self.assertFalse(cat["black_friday"]["active"])
            # Black Friday's rollover perk is not a price or a credit: a plan
            # started in its window carries more of its own unused credits.
            self.assertEqual(pricing.subscription_price_cents(50, LIVE), 2000)

    def test_the_launch_prices_never_undercut_a_2027_price(self):
        with basis(), patch.dict(os.environ, ON), patch.object(pricing, "LAUNCH_PROMO_ENDS_AT", LIVE + timedelta(days=30)):
            before = START - timedelta(hours=1)
            self.assertTrue(pricing.launch_prices_on(before))
            self.assertEqual(pricing.current_price_cents("starter", before), 349)
            self.assertFalse(pricing.launch_prices_on(LIVE))
            self.assertEqual(pricing.current_price_cents("starter", LIVE), 599)
            cat = pricing.catalog(LIVE)
            self.assertFalse(cat["promo"]["active"])
            self.assertIsNone(cat["starter"]["launch_cents"])
            self.assertEqual(cat["starter"]["amount_cents"], 599)


class GraceTest(unittest.TestCase):
    """A plan from before the switch is priced on the 2026 grid until the end
    of 31 March 2027."""

    BEFORE = datetime(2026, 12, 20, 9, 0)                                # a database datetime: naive UTC

    def test_kept_2026_rate(self):
        self.assertFalse(pricing.kept_2026_rate(None, LIVE))
        self.assertTrue(pricing.kept_2026_rate(self.BEFORE, LIVE))
        self.assertTrue(pricing.kept_2026_rate(self.BEFORE, GRACE_END - timedelta(seconds=1)))
        self.assertFalse(pricing.kept_2026_rate(self.BEFORE, GRACE_END))
        self.assertTrue(pricing.kept_2026_rate(datetime(2026, 12, 31, 21, 59, 59), LIVE))    # 23:59:59 in Sofia
        self.assertFalse(pricing.kept_2026_rate(datetime(2026, 12, 31, 22, 0, 0), LIVE))     # the first second of 2027
        self.assertFalse(pricing.kept_2026_rate(datetime(2027, 1, 10), LIVE))

    def test_the_grid_a_plan_is_priced_on(self):
        with basis(), patch.dict(os.environ, ON):
            new = pricing.subscription_rates_2027()
            self.assertEqual(pricing.subscription_rates(LIVE), new)
            self.assertEqual(pricing.subscription_rates(LIVE, self.BEFORE), RATES_2026)
            self.assertEqual(pricing.subscription_rates(GRACE_END, self.BEFORE), new)
            self.assertEqual(pricing.subscription_rates(LIVE, datetime(2027, 1, 10)), new)
            self.assertEqual(pricing.subscription_rates(START - timedelta(days=1), self.BEFORE), RATES_2026)
            self.assertEqual(pricing.subscription_price_cents(100, LIVE, self.BEFORE), 3200)
            self.assertEqual(pricing.subscription_price_cents(100, LIVE), 4000)
            self.assertEqual(pricing.subscription_price_cents(100, GRACE_END, self.BEFORE), 4000)
            kept = pricing.subscription_options(LIVE, self.BEFORE)
            self.assertEqual([o["amount_cents"] for o in kept], [price_2026(c) for c in SIZES])
            self.assertEqual(pricing.subscription_options(LIVE), pricing.subscription_catalog(LIVE)["options"])
        with self.assertRaises(ValueError):
            pricing.subscription_price_cents(25, LIVE, self.BEFORE)

    def test_with_the_flag_off_there_is_one_grid(self):
        with basis(), patch.dict(os.environ, OFF):
            self.assertEqual(pricing.subscription_rates(LIVE), RATES_2026)
            self.assertEqual(pricing.subscription_rates(GRACE_END + timedelta(days=9), self.BEFORE), RATES_2026)


# ─── The endpoints ────────────────────────────────────────────────────────────

class LiveBase(ApiBase):
    """ApiBase with the 2027 prices switchable on the real clock."""

    def setUp(self):
        super().setUp()
        self._basis = basis()
        self._basis.__enter__()
        self._env2027 = patch.dict(os.environ, {**ON, "APP_FRONTEND_URL": "https://example.com"})
        self._env2027.start()
        self._window = None
        self.switch(live=False)

    def tearDown(self):
        self._window.stop()
        self._env2027.stop()
        self._basis.__exit__(None, None, None)
        super().tearDown()

    def switch(self, live=True, grace_over=False):
        if self._window:
            self._window.stop()
        now = datetime.now(timezone.utc)
        self._window = patch.multiple(
            pricing,
            PRICES_2027_STARTS_AT=now - timedelta(hours=1) if live else now + timedelta(days=20),
            PRICES_2027_GRACE_ENDS_AT=now - timedelta(minutes=1) if grace_over else now + timedelta(days=90))
        self._window.start()

    def buy(self, pack, amount, bonus=0):
        body = dict(pack=pack, amount=amount, credits=CREDIT_PACKS[pack]["credits"], bonus_credits=bonus,
                    currency="eur", terms_accepted=True, terms_version=TERMS_VERSION,
                    refund_policy_version=REFUND_POLICY_VERSION,
                    success_url="https://example.com/pricing?success=1", cancel_url="https://example.com/pricing")
        with patch("stripe_handler.stripe.checkout.Session.create",
                   return_value=SimpleNamespace(id="cs_" + pack, url="https://checkout.stripe.com/test")) as create:
            response = self.client.post("/credits/purchase", json=body)
        return response, create

    def paid(self, create, pack, event_id="evt_2027"):
        kwargs = create.call_args.kwargs
        event = checkout_event(self.user.id, CREDIT_PACKS[pack]["credits"], event_id=event_id)
        event["data"]["object"].update(id="cs_" + pack, metadata=dict(kwargs["metadata"]),
                                       amount_total=kwargs["line_items"][0]["price_data"]["unit_amount"])
        return event

    def old_plan(self, credits=50, **kw):
        """A live plan from before the switch, at its 2026 price."""
        amount = price_2026(credits)
        end = datetime.utcnow() + timedelta(days=12)
        row = Subscription(
            id=kw.pop("id", "ref_old"), user_id=self.user.id, status="active", credits_per_month=credits,
            amount_cents=amount, currency="eur", allowed_plans=json.dumps([[credits, amount]]),
            stripe_subscription_id=kw.pop("sub_id", "sub_old"), current_period_end=end,
            first_paid_at=datetime.utcnow() - timedelta(days=18), terms_version=TERMS_VERSION,
            refund_policy_version=REFUND_POLICY_VERSION, consent_text="consent",
            accepted_at=datetime.utcnow() - timedelta(days=18),
            created_at=kw.pop("created_at", datetime.utcnow() - timedelta(days=18)), **kw)
        self.db.add(row)
        self.db.commit()
        give_sub(self.db, self.user, fresh=credits, plan=credits, expires=end)
        return row


class PackCheckoutTest(LiveBase):
    def test_the_catalog_endpoint(self):
        data = self.client.get("/credits/packs").json()
        self.assertEqual(data["prices_2027"]["status"], "scheduled")
        self.assertEqual((data["starter"]["amount_cents"], data["builder"]["amount_cents"]), (499, 1999))
        self.switch(live=True)
        data = self.client.get("/credits/packs").json()
        self.assertEqual((data["prices_2027"]["status"], data["prices_2027"]["active"]), ("live", True))
        self.assertEqual((data["starter"]["amount_cents"], data["builder"]["amount_cents"]), (599, 2199))
        self.assertEqual(data["builder"]["regular_cents"], 2199)
        self.assertEqual(data["subscription"]["options"][0]["amount_cents"], 820)
        self.assertEqual(data["tiers"]["pro"]["credits"], 8)             # credits per build are not part of this
        with patch.dict(os.environ, {"PRICES_2027_ENABLED": ""}):
            data = self.client.get("/credits/packs").json()
        self.assertEqual((data["prices_2027"]["status"], data["builder"]["amount_cents"]), ("off", 1999))

    def test_checkout_charges_the_2027_price_and_a_stale_page_is_refused(self):
        self.switch(live=True)
        stale, create = self.buy("builder", 1999)
        self.assertEqual(stale.status_code, 409)
        create.assert_not_called()
        self.assertEqual(self.db.query(Purchase).count(), 0)
        ok, create = self.buy("builder", 2199)
        self.assertEqual(ok.status_code, 200, ok.text)
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["line_items"][0]["price_data"]["unit_amount"], 2199)
        self.assertEqual(kwargs["metadata"]["bonus_credits"], "0")
        purchase = self.db.query(Purchase).one()
        self.assertEqual((purchase.amount, purchase.credits_purchased, purchase.promo), (2199, 50, None))
        self.assertTrue(main._apply_credit_purchase(self.db, self.paid(create, "builder")))
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 50)

    def test_before_the_switch_it_is_the_other_way_round(self):
        early, create = self.buy("starter", 599)
        self.assertEqual(early.status_code, 409)
        create.assert_not_called()
        ok, create = self.buy("starter", 499)
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(create.call_args.kwargs["line_items"][0]["price_data"]["unit_amount"], 499)

    def test_a_checkout_opened_on_31_december_and_paid_on_1_january(self):
        """The price and the Christmas bonus the page showed are locked on the
        Purchase row: paid after the switch, the buyer gets exactly that."""
        now = datetime.now(timezone.utc)
        with patch.dict(os.environ, {"CHRISTMAS_ENABLED": "1"}), \
                patch.multiple(pricing, CHRISTMAS_STARTS_AT=now - timedelta(days=30),
                               CHRISTMAS_ENDS_AT=now + timedelta(days=20)):
            opened, create = self.buy("builder", 1999, bonus=5)
            self.assertEqual(opened.status_code, 200, opened.text)
            self.switch(live=True)
            self.assertEqual((pricing.current_price_cents("builder"), pricing.pack_bonus_credits("builder")), (2199, 0))
            # The same page, sent again now, is stale.
            again, create_again = self.buy("builder", 1999, bonus=5)
            self.assertEqual(again.status_code, 409)
            create_again.assert_not_called()
            self.assertTrue(main._apply_credit_purchase(self.db, self.paid(create, "builder")))
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 55)
        purchase = self.db.query(Purchase).filter(Purchase.granted_at.isnot(None)).one()
        self.assertEqual((purchase.amount, purchase.credits_granted, purchase.promo), (1999, 55, "christmas_2026"))

    def test_credits_already_bought_never_change(self):
        self.db.query(User).filter(User.id == self.user.id).update({User.credits: 37})
        self.db.commit()
        self.old_plan(50)
        before = self.client.get("/user/credits")
        self.assertEqual(before.status_code, 200, before.text)
        self.assertEqual((before.json()["credits"], before.json()["subscription_credits"]), (37, 50))
        self.switch(live=True)
        self.client.get("/credits/packs")
        after = self.client.get("/user/credits")
        self.assertEqual(before.json(), after.json())
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 37)
        # What a build costs in credits is not a price in euros: unchanged.
        self.assertEqual([TIERS[k]["credits"] for k in ("standard", "advanced", "pro")], [1, 4, 8])


class PlanCheckoutTest(LiveBase):
    def test_a_new_plan_is_sold_at_the_2027_price(self):
        self.switch(live=True)
        stale = self.checkout(50, amount=1600)
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.json()["detail"], {
            "error": "price_changed", "amount_cents": 2000,
            "message": "The plan's price has changed. Reload the page and review it again."})
        ok = self.checkout(50, amount=2000)
        self.assertEqual(ok.status_code, 200, ok.text)
        row = self.db.query(Subscription).one()
        self.assertEqual((row.amount_cents, json.loads(row.allowed_plans)), (2000, [[50, 2000]]))
        self.assertIn(("create", "cus_new", 50, 2000, self.user.id, row.id), self.stripe.calls)

    def test_a_plan_checkout_opened_before_the_switch_is_granted_after_it(self):
        self.assertEqual(self.checkout(50, amount=1600).status_code, 200)
        row = self.db.query(Subscription).one()
        self.switch(live=True)
        start = datetime.utcnow().replace(microsecond=0)
        self.assertTrue(apply(self.db, invoice_event(self.user.id, row.id, 50, 1600, start, start + timedelta(days=31))))
        self.db.refresh(self.user)
        self.assertEqual(self.user.sub_credits, 50)

    def test_a_renewal_at_the_2026_price_is_still_granted(self):
        """Nothing here changes what a running subscription bills: Stripe goes
        on charging the price it holds, and the invoice is accepted."""
        row = self.old_plan(50)
        self.switch(live=True)
        start = row.current_period_end
        renewal = invoice_event(self.user.id, row.id, 50, 1600, start, start + timedelta(days=31),
                                reason="subscription_cycle", sub_id="sub_old", event_id="evt_renew", invoice_id="in_renew")
        self.assertTrue(apply(self.db, renewal))
        self.db.refresh(self.user)
        self.assertEqual(self.user.sub_credits, 50)
        self.db.refresh(row)
        self.assertEqual(row.amount_cents, 1600)
        self.assertNotIn("change", self.stripe.names())

    def test_the_account_view_before_the_switch_says_nothing_new(self):
        self.old_plan(50)
        view = self.client.get("/subscription").json()
        self.assertIsNone(view["subscription"]["price_kept_until"])
        self.assertEqual([o["amount_cents"] for o in view["options"]], [price_2026(c) for c in SIZES])

    def test_inside_the_grace_a_size_change_keeps_the_2026_rate(self):
        row = self.old_plan(50)
        self.switch(live=True)
        view = self.client.get("/subscription").json()
        self.assertEqual(view["subscription"]["amount_cents"], 1600)
        self.assertEqual(view["subscription"]["price_kept_until"],
                         pricing.PRICES_2027_GRACE_ENDS_AT.isoformat().replace("+00:00", "Z"))
        self.assertEqual([o["amount_cents"] for o in view["options"]], [price_2026(c) for c in SIZES])
        # The catalog quotes a new plan's price; this plan's own grid is in its view.
        self.assertEqual(self.client.get("/credits/packs").json()["subscription"]["options"][8]["amount_cents"], 4000)
        new_grid = self.client.post("/subscription/change", json={"credits": 100, "amount": 4000, "currency": "eur"})
        self.assertEqual(new_grid.status_code, 409)
        self.assertEqual(new_grid.json()["detail"]["amount_cents"], 3200)
        ok = self.client.post("/subscription/change", json={"credits": 100, "amount": 3200, "currency": "eur"})
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertIn(("change", "sub_old", 100, 3200), self.stripe.calls)
        self.db.refresh(row)
        self.assertEqual(json.loads(row.allowed_plans), [[50, 1600], [100, 3200]])

    def test_after_the_grace_a_size_change_is_at_the_2027_rate_and_nothing_moves_by_itself(self):
        row = self.old_plan(50)
        self.switch(live=True, grace_over=True)
        view = self.client.get("/subscription").json()
        self.assertEqual(view["subscription"]["amount_cents"], 1600, "the plan itself still bills what Stripe holds")
        self.assertIsNone(view["subscription"]["price_kept_until"])
        self.assertEqual(view["options"][8], {"credits": 100, "amount_cents": 4000, "cents_per_credit": 40})
        old_grid = self.client.post("/subscription/change", json={"credits": 100, "amount": 3200, "currency": "eur"})
        self.assertEqual(old_grid.status_code, 409)
        ok = self.client.post("/subscription/change", json={"credits": 100, "amount": 4000, "currency": "eur"})
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertIn(("change", "sub_old", 100, 4000), self.stripe.calls)
        self.db.refresh(row)
        self.assertEqual((row.credits_per_month, row.amount_cents), (100, 4000))

    def test_nothing_is_kept_when_the_new_prices_change_no_plan(self):
        self.old_plan(50)
        with basis(cost_p90=0.05, cost_avg=0.03):                        # the formula keeps every price
            self.switch(live=True)
            view = self.client.get("/subscription").json()
        self.assertIsNone(view["subscription"]["price_kept_until"])
        self.assertEqual([o["amount_cents"] for o in view["options"]], [price_2026(c) for c in SIZES])

    def test_a_plan_started_at_the_new_prices_has_no_grace(self):
        self.switch(live=True)
        row = self.old_plan(50, created_at=datetime.utcnow() - timedelta(minutes=5))
        self.db.query(Subscription).filter(Subscription.id == row.id).update(
            {Subscription.amount_cents: 2000, Subscription.allowed_plans: json.dumps([[50, 2000]])})
        self.db.commit()
        view = self.client.get("/subscription").json()
        self.assertIsNone(view["subscription"]["price_kept_until"])
        self.assertEqual(view["options"][8]["amount_cents"], 4000)
        self.assertEqual(self.client.post("/subscription/change",
                                          json={"credits": 100, "amount": 3200, "currency": "eur"}).status_code, 409)

    def test_no_plan_no_options(self):
        self.switch(live=True)
        view = self.client.get("/subscription").json()
        self.assertEqual((view["subscription"], view["options"]), (None, None))
        # Without a plan the change is priced like a new one, then refused for having none.
        r = self.client.post("/subscription/change", json={"credits": 100, "amount": 4000, "currency": "eur"})
        self.assertEqual(r.status_code, 404)

    def test_the_emails_quote_the_price_on_sale(self):
        self.assertEqual(main._lead_facts().packs, [(10, "€4.99"), (50, "€19.99")])
        self.assertEqual(main._lead_facts().monthly_from, "€7.00")
        self.switch(live=True)
        facts = main._lead_facts()
        self.assertEqual(facts.packs, [(10, "€5.99"), (50, "€21.99")])
        self.assertEqual(facts.monthly_from, "€8.20")
        with patch.object(pricing, "LAUNCH_PROMO_ENDS_AT", datetime.now(timezone.utc) + timedelta(days=9)):
            self.assertEqual(main._lead_facts().promo_last_day, "", "no launch prices' last day beside a 2027 price")


class AdminBlockTest(LiveBase):
    def setUp(self):
        super().setUp()
        self.admin = make_user(self.db, email="admin@test.io", is_admin=True, email_verified=True)
        main.app.dependency_overrides[main.get_current_user] = lambda: self.admin
        trust_admin_session(main)

    def block(self):
        return self.client.get("/admin/overview").json()["prices_2027"]

    def test_scheduled_with_the_table(self):
        self.old_plan(50)
        b = self.block()
        self.assertEqual((b["status"], b["active"], b["enabled"], b["ready"]), ("scheduled", False, True, True))
        self.assertEqual((b["vat_rate"], b["cost_avg_eur"], b["cost_p90_eur"]), (0.0, 0.12, 0.25))
        self.assertEqual(b["margins"], {"starter": 0.5, "builder": 0.4, "subscription": 0.35})
        self.assertEqual([(r["label"], r["old_cents"], r["new_cents"]) for r in b["rows"]][:3],
                         [("Starter — 10 credits", 499, 599), ("Builder — 50 credits", 1999, 2199),
                          ("Monthly — 20–40 credits", 700, 820)])
        self.assertEqual(len(b["rows"]), 6)
        self.assertEqual((b["pro_build"]["credits"], b["pro_build"]["profitable_at_p90"]), (8, True))
        self.assertEqual(b["subscriptions_on_2026_rate"], 1)
        self.assertEqual(b["grace_ends_at"], pricing.PRICES_2027_GRACE_ENDS_AT.isoformat().replace("+00:00", "Z"))

    def test_live_and_off(self):
        self.switch(live=True)
        self.assertEqual((self.block()["status"], self.block()["active"]), ("live", True))
        with patch.dict(os.environ, {"PRICES_2027_ENABLED": ""}):
            b = self.block()
        self.assertEqual((b["status"], b["enabled"], b["ready"]), ("off", False, True))
        self.assertEqual(len(b["rows"]), 6, "the table is there to approve before the flag is set")

    def test_without_a_cost_basis_there_is_no_table(self):
        with patch.dict(pricing.PRICES_2027, {"cost_avg": None, "cost_p90": None}):
            b = self.block()
        self.assertEqual((b["status"], b["enabled"], b["ready"], b["rows"], b["pro_build"]),
                         ("off", True, False, [], None))


# ─── Moving the old subscribers ───────────────────────────────────────────────

class MoveSubscribersTest(LiveBase):
    def setUp(self):
        super().setUp()
        self.switch(live=True, grace_over=True)
        self.calls, self.lines = [], []
        self.now = datetime.now(timezone.utc)
        self.sent = (self.now - timedelta(days=40)).date()

    def run_tool(self, **kw):
        kw.setdefault("schedule", lambda sid, credits, amount: self.calls.append((sid, credits, amount)))
        return move_tool.run(self.db, kw.pop("now", self.now), out=self.lines.append, **kw)

    def test_dry_run_lists_and_changes_nothing(self):
        row = self.old_plan(50)
        self.assertEqual(self.run_tool(), 0)
        self.assertEqual(self.calls, [])
        text = "\n".join(self.lines)
        self.assertIn("ref_old  50 credits  €16.00 → €20.00", text)
        self.assertIn("Dry run: nothing was changed", text)
        self.assertNotIn("buyer@test.io", text)
        self.db.refresh(row)
        self.assertEqual((row.amount_cents, json.loads(row.allowed_plans)), (1600, [[50, 1600]]))

    def test_apply_moves_from_the_next_renewal(self):
        row = self.old_plan(50)
        self.assertEqual(self.run_tool(apply=True, notice_sent=self.sent), 0)
        self.assertEqual(self.calls, [("sub_old", 50, 2000)])
        self.db.refresh(row)
        self.assertEqual((row.credits_per_month, row.amount_cents), (50, 2000))
        self.assertEqual(json.loads(row.allowed_plans), [[50, 1600], [50, 2000]])
        # The invoice at the new price is one the webhook accepts; a second run moves nothing.
        start = row.current_period_end
        self.assertTrue(apply(self.db, invoice_event(self.user.id, row.id, 50, 2000, start, start + timedelta(days=31),
                                                     reason="subscription_cycle", sub_id="sub_old",
                                                     event_id="evt_moved", invoice_id="in_moved")))
        self.calls.clear()
        self.assertEqual(self.run_tool(apply=True, notice_sent=self.sent), 0)
        self.assertEqual(self.calls, [])
        self.assertIn("already at the 2027 price", "\n".join(self.lines))

    def test_the_refusals(self):
        self.old_plan(50)
        cases = [
            (dict(apply=True), "--notice-sent"),
            (dict(apply=True, notice_sent=(self.now - timedelta(days=29)).date()), "29 days ago"),
        ]
        for kw, words in cases:
            self.lines.clear()
            self.assertEqual(self.run_tool(**kw), 2)
            self.assertIn(words, "\n".join(self.lines))
        self.switch(live=True, grace_over=False)                         # inside the grace
        self.lines.clear()
        self.assertEqual(self.run_tool(apply=True, notice_sent=self.sent), 2)
        self.assertIn("keep their rate until", "\n".join(self.lines))
        self.switch(live=False)                                          # before the switch
        self.assertEqual(self.run_tool(apply=True, notice_sent=self.sent), 2)
        with patch.dict(os.environ, {"PRICES_2027_ENABLED": ""}):        # the flag off
            self.assertEqual(self.run_tool(apply=True, notice_sent=self.sent), 2)
        self.assertEqual(self.calls, [])
        self.assertEqual(move_tool.refusal(self.now, (self.now - timedelta(days=30)).date()) is None,
                         pricing.prices_2027_active(self.now) and self.now >= pricing.PRICES_2027_GRACE_ENDS_AT)

    def test_who_is_left_alone(self):
        other = make_user(self.db, email="other@test.io")
        self.old_plan(50)
        for i, kw in enumerate((dict(cancel_at_period_end=True), dict(payment_failed_at=datetime.utcnow()),
                                dict(status="canceled"), dict(created_at=datetime.utcnow() - timedelta(minutes=5)))):
            self.db.add(Subscription(
                id=f"ref_{i}", user_id=other.id, credits_per_month=100, amount_cents=3200, currency="eur",
                allowed_plans=json.dumps([[100, 3200]]), stripe_subscription_id=f"sub_{i}",
                **{"status": "active", "created_at": datetime.utcnow() - timedelta(days=40), **kw}))
        self.db.add(Subscription(id="ref_odd", user_id=other.id, status="active", credits_per_month=100,
                                 amount_cents=3000, currency="eur", allowed_plans="[[100, 3000]]",
                                 stripe_subscription_id="sub_odd", created_at=datetime.utcnow() - timedelta(days=40)))
        self.db.commit()
        self.assertEqual(self.run_tool(apply=True, notice_sent=self.sent), 0)
        self.assertEqual(self.calls, [("sub_old", 50, 2000)])
        text = "\n".join(self.lines)
        for words in ("ref_0  100 credits  €32.00 → €40.00  — left alone: ending at the period end",
                      "left alone: a payment has failed", "its price is not the 2026 price of its size (€32.00)"):
            self.assertIn(words, text)
        self.assertNotIn("ref_2", text)                                  # cancelled: not a live plan
        self.assertNotIn("ref_3", text)                                  # started at the 2027 prices

    def test_a_plan_stripe_refuses_is_left_as_it_was(self):
        row = self.old_plan(50)

        def refuse(*_):
            raise RuntimeError("No such subscription: sub_old")
        self.assertEqual(self.run_tool(apply=True, notice_sent=self.sent, schedule=refuse), 1)
        self.db.refresh(row)
        self.assertEqual(row.amount_cents, 1600)
        self.assertIn("NOT moved — Stripe refused: No such subscription", "\n".join(self.lines))

    def test_without_a_cost_basis_there_is_nothing_to_move_to(self):
        self.old_plan(50)
        with patch.dict(pricing.PRICES_2027, {"cost_avg": None, "cost_p90": None}):
            self.assertEqual(self.run_tool(), 2)
            self.assertEqual(self.run_tool(apply=True, notice_sent=self.sent), 2)
        self.assertIn("no 2027 prices yet", "\n".join(self.lines))
        self.assertEqual(self.calls, [])

    def test_the_dry_run_works_before_the_switch(self):
        """The list for the notice email — who, what size, from what to what —
        can be read as soon as the prices are decided."""
        self.old_plan(50)
        self.switch(live=False)
        self.assertEqual(self.run_tool(), 0)
        self.assertIn("ref_old  50 credits  €16.00 → €20.00", "\n".join(self.lines))

    def test_the_notice_period_is_a_month(self):
        self.assertEqual(pricing.PRICES_2027_NOTICE_DAYS, 30)


# ─── The generated files ──────────────────────────────────────────────────────

class GeneratedFilesTest(unittest.TestCase):
    def test_the_price_table_is_what_the_tool_renders_now(self):
        self.assertEqual((ROOT / "docs" / "pricing" / "2027-prices.md").read_text(encoding="utf-8"),
                         render_tool.render(),
                         "run: python tools/render_prices_2027.py --write")
        self.assertEqual((pricing._DEFAULT_PRICES_2027_START, pricing._DEFAULT_PRICES_2027_GRACE_END),
                         ("2027-01-01T00:00:00+02:00", "2027-04-01T00:00:00+03:00"))

    def test_the_rendered_table_with_a_basis(self):
        with basis():
            text = render_tool.render()
        self.assertIn("| Starter — 10 credits | 0 | €4.99 | **€5.99** | €0.5656 | 78.8% | 55.8% |", text)
        self.assertIn("| Builder — 50 credits | 0.2 | €19.99 | **€26.99** |", text)
        self.assertIn("| Monthly — 20–40 credits | 0 | €7.00 (35c a credit) | **€8.20 (41c a credit)** |", text)
        self.assertIn("| 300–500 credits | 0.2 | 31c | **49c** | 38.46c |", text)
        self.assertIn("**At the 2027 prices 8 credits cover a p90 RPForge 2.0 build.**", text)
        self.assertNotIn("No cost basis yet", text)
        with basis(pro_p90=3.30):
            self.assertIn("**At the 2027 prices 8 credits do not cover a p90 RPForge 2.0 build**",
                          render_tool.render())
        with basis(cost_p90=0.05, cost_avg=0.03):
            kept = render_tool.render()
        self.assertIn("| Starter — 10 credits | 0 | €4.99 | **€4.99** *(kept)* |", kept)
        self.assertIn("- Starter — 10 credits, VAT 0: the formula gives €1.99.", kept)

    def test_a_preview_is_never_written(self):
        out = io.StringIO()
        with patch.object(sys, "argv", ["render_prices_2027.py", "--write", "--cost-p90", "0.3"]), \
                patch.object(sys, "stderr", out), self.assertRaises(SystemExit):
            render_tool.main()
        self.assertIn("a preview", out.getvalue())

    def test_the_cost_figures_are_the_reports(self):
        """Once the production report is in the repo and pricing.py is filled
        from it, the two cannot drift apart."""
        report = ROOT / "docs" / "pricing" / "2027-cost-basis.md"
        if not report.exists() or not pricing.prices_2027_ready():
            self.assertFalse(pricing.prices_2027_ready() and not report.exists(),
                             "pricing.py has a cost basis but docs/pricing/2027-cost-basis.md is missing")
            return
        b = pricing.PRICES_2027
        figures = cost_basis.figures_from_report(report.read_text(encoding="utf-8"), b["measurement"])
        self.assertEqual({k: b[k] for k in figures}, figures)


class LiteralsTest(unittest.TestCase):
    """What the frontend build parses out of pricing.py must stay parseable."""

    def test_the_literals_the_build_reads(self):
        source = Path(pricing.__file__).read_text()
        for needle in ('CREDIT_PACKS: dict = {', 'SUBSCRIPTION_PLAN: dict = {', '"rates": ((20, 35), (50, 32), (150, 31))',
                       '_DEFAULT_PRICES_2027_START = "2027-01-01T00:00:00+02:00"',
                       '_DEFAULT_CHRISTMAS_END = "2027-01-01T00:00:00+02:00"'):
            self.assertIn(needle, source)

    def test_the_date_helpers(self):
        self.assertEqual(pricing._aware(datetime(2027, 1, 1)).tzinfo, timezone.utc)
        self.assertEqual(date(2027, 1, 1), pricing.PRICES_2027_STARTS_AT.astimezone(SOFIA).date())


if __name__ == "__main__":
    unittest.main()
