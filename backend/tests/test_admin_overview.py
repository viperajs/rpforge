"""Tests for the admin panel's overview numbers and its searchable lists.

Covers:
  - admin_metrics.overview: the top cards per period (revenue, API cost, margin,
    new and paying users, credits sold vs used), the daily series behind the
    charts, the framework split, failure/retry rates, and the per-tier cost
    table — free plan calls attributed to the build they led to, and the red
    cost alerts (Standard > €0.30 per credit, RPForge 2.0 > €2.40 per generation —
    what its 8 credits net at the floor)
  - GET /admin/overview (admin only, real rows, retry flag read from the output)
  - GET /admin/generations?q= (search by email, user id, generation id; plans,
    fixes and failures as filters; no output payload)
  - GET /admin/payments?q= (search by email, purchase id, Stripe id; status)

Every expected number below is worked out by hand from the PRICING table
(USD per 1M output tokens: Sonnet 5.5 $10, Sonnet 4.6 $15, Opus 4.8 $25,
Opus 5.5 $20) with a fixed $1 = €0.90.

Run directly:  python3 tests/test_admin_overview.py
"""
import json
import os
import sys
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
from admin_session import trust_admin_session  # noqa: E402  (tests/ is on sys.path when run directly)

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User, Generation, Purchase, CreditLedger, get_db
from auth import get_current_user
import admin_metrics
from admin_metrics import GenFact, PurchaseFact
import main
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)

FX = 0.9
NOW = datetime(2026, 10, 6, 12, 0, 0)
SONNET55, SONNET46, OPUS48, OPUS55 = "claude-sonnet-5-5", "claude-sonnet-4-6", "claude-opus-4-8", "claude-opus-5-5"

_ids = iter(range(1, 10_000))


def gen(at, *, type="script", model=SONNET55, out=0, credits=1, failed=False, retried=False,
        fw=None, conv=None, user=1, id=None):
    """One generation as main.py hands it to admin_metrics."""
    return GenFact(id=id if id is not None else next(_ids), created_at=at, user_id=user, type=type,
                   model=model, usage={"output_tokens": out} if out else None,
                   credits_charged=0 if failed else credits, failed=failed, retried=retried,
                   framework=fw, conversation_id=conv)


def plan(at, conv, out=2_000, id=None):
    """A free chat plan: Sonnet 4.6, 2k output tokens = $0.03 = €0.027."""
    return gen(at, type="chat_plan", model=SONNET46, out=out, credits=0, conv=conv, id=id)


def overview(purchases=(), gens=(), users=(), days=30):
    return admin_metrics.overview(purchases, gens, users, NOW, days=days, usd_to_eur=FX,
                                  plan_ceiling_usd=4096 * 15 / 1e6)


class PeriodCardsTest(unittest.TestCase):
    """Top cards: revenue, API cost, margin, users, credits — today / 7d / 30d."""

    def setUp(self):
        purchases = [
            PurchaseFact(NOW - timedelta(hours=3), 349, 10, 13, 1),                 # today (bonus 3)
            PurchaseFact(datetime(2026, 10, 2, 10), 1599, 50, 50, 2),               # last 7 days
            PurchaseFact(datetime(2026, 9, 20, 10), 4599, 150, 150, 1),             # last 30 days
            PurchaseFact(datetime(2026, 8, 1, 10), 499, 10, 10, 3),                 # older
        ]
        gens = [
            gen(NOW - timedelta(hours=1), out=10_000, credits=1),                   # €0.09
            gen(datetime(2026, 10, 3, 9), model=OPUS55, out=50_000, credits=8),     # €0.90
            plan(datetime(2026, 9, 25, 9), conv=1),                                 # €0.027
            gen(datetime(2026, 8, 15, 9), out=10_000, credits=1),                   # older
        ]
        users = [
            (NOW - timedelta(hours=4), False),            # today
            (datetime(2026, 10, 1, 8), False),            # last 7 days
            (datetime(2026, 9, 10, 8), False),            # last 30 days
            (datetime(2026, 7, 1, 8), False),             # older
            (NOW - timedelta(hours=5), True),             # an admin — not a new user
        ]
        self.p = {p["key"]: p for p in overview(purchases, gens, users)["periods"]}

    def test_today(self):
        t = self.p["today"]
        self.assertAlmostEqual(t["revenue_eur"], 3.49)
        self.assertAlmostEqual(t["stripe_fees_eur"], 0.30)          # 349×1.4% + 25 = 29.9 → 30 cents
        self.assertAlmostEqual(t["api_cost_eur"], 0.09)
        self.assertAlmostEqual(t["profit_eur"], 3.10)
        self.assertAlmostEqual(t["margin_pct"], 88.8)               # 3.10 / 3.49
        self.assertEqual((t["new_users"], t["paying_users"], t["purchases"]), (1, 1, 1))
        self.assertEqual((t["credits_sold"], t["credits_used"]), (10, 1))   # bonus is not sold

    def test_seven_days(self):
        w = self.p["7d"]
        self.assertAlmostEqual(w["revenue_eur"], 19.48)
        self.assertAlmostEqual(w["stripe_fees_eur"], 0.77)          # 30 + 47 cents
        self.assertAlmostEqual(w["api_cost_eur"], 0.99)
        self.assertAlmostEqual(w["profit_eur"], 17.72)
        self.assertAlmostEqual(w["margin_pct"], 91.0)
        self.assertEqual((w["new_users"], w["paying_users"]), (2, 2))
        self.assertEqual((w["credits_sold"], w["credits_used"]), (60, 9))

    def test_thirty_days_counts_a_returning_buyer_once(self):
        m = self.p["30d"]
        self.assertAlmostEqual(m["revenue_eur"], 65.47)
        self.assertAlmostEqual(m["stripe_fees_eur"], 1.66)          # 30 + 47 + 89 cents
        self.assertAlmostEqual(m["api_cost_eur"], 1.02, places=2)   # plan calls cost money too
        self.assertAlmostEqual(m["profit_eur"], 62.79, places=2)
        self.assertAlmostEqual(m["margin_pct"], 95.9)
        self.assertEqual((m["new_users"], m["paying_users"], m["purchases"]), (3, 2, 3))
        self.assertEqual((m["credits_sold"], m["credits_used"]), (210, 9))

    def test_no_revenue_means_no_margin(self):
        p = {x["key"]: x for x in overview(gens=[gen(NOW, out=10_000)])["periods"]}
        self.assertIsNone(p["today"]["margin_pct"])
        self.assertAlmostEqual(p["today"]["profit_eur"], -0.09)

    def test_api_cost_card_keeps_sub_cent_precision(self):
        """Three cheap builds cost €0.0243: the card (shown to a tenth of a cent
        below €1) said €0.020 next to the chart's €0.024."""
        o = overview(gens=[gen(NOW - timedelta(minutes=i), out=900) for i in range(1, 4)])
        daily = sum(d["api_cost_eur"] for d in o["daily"])
        for p in o["periods"]:
            self.assertAlmostEqual(p["api_cost_eur"], 0.0243, places=4)
            self.assertAlmostEqual(p["api_cost_eur"], daily, places=4)
            self.assertAlmostEqual(p["profit_eur"], -0.0243, places=4)


class TierCostTest(unittest.TestCase):
    """Average and worst case per tier, free plan calls included."""

    def setUp(self):
        t = NOW - timedelta(days=2)
        step = lambda n: t + timedelta(minutes=n)  # noqa: E731
        self.gens = [
            # Chat 7: two plans → build S1; one more plan → a failed build → build S3.
            plan(step(0), conv=7), plan(step(1), conv=7),
            gen(step(2), out=10_000, conv=7, id=101),                     # S1 €0.09 (+€0.054 plans)
            plan(step(3), conv=7),
            gen(step(4), out=5_000, conv=7, failed=True, id=102),         # S2 failed, €0.045
            gen(step(5), out=10_000, conv=7, id=103),                     # S3 €0.09 (+€0.027 plan)
            plan(step(6), conv=8),                                        # chat 8: never built
            gen(step(7), model=OPUS55, out=50_000, credits=8, id=201),    # €0.90
            gen(step(8), model=OPUS55, out=75_000, credits=8, id=202),    # €1.35
        ]
        out = overview(gens=self.gens)
        self.tiers = {r["tier"]: r for r in out["tiers"]}
        self.plans = out["plans"]

    def test_standard_includes_failed_runs_and_plan_calls_in_the_average(self):
        s = self.tiers["standard"]
        self.assertEqual((s["generations"], s["failed"]), (2, 1))
        self.assertAlmostEqual(s["api_cost_eur"], 0.306, places=4)   # 0.09+0.045+0.09 + 3×0.027
        self.assertAlmostEqual(s["avg_cost_eur"], 0.153, places=4)   # per paid generation

    def test_worst_case_is_one_build_plus_the_plans_that_led_to_it(self):
        s = self.tiers["standard"]
        self.assertAlmostEqual(s["worst_cost_eur"], 0.144, places=4)  # S1 + 2 plans
        self.assertEqual(s["worst_generation_id"], 101)
        self.assertAlmostEqual(s["worst_per_credit_eur"], 0.144, places=4)
        self.assertFalse(s["over_limit"])

    def test_pro_is_judged_per_generation_at_what_its_credits_net(self):
        p = self.tiers["pro"]
        self.assertEqual(p["generations"], 2)
        self.assertAlmostEqual(p["avg_cost_eur"], 1.125, places=4)
        self.assertAlmostEqual(p["worst_cost_eur"], 1.35, places=4)
        self.assertEqual(p["worst_generation_id"], 202)
        self.assertAlmostEqual(p["worst_per_credit_eur"], 1.35 / 8, places=4)
        # 8 credits × the €0.30 floor. Until 2026-12 the limit was a literal
        # €1.20: this build, which brings in at least €2.40, was shown in red.
        self.assertEqual((p["limit_eur"], p["limit_basis"]), (2.40, "per_generation"))
        self.assertFalse(p["over_limit"])

    def test_pro_over_its_per_generation_limit(self):
        t = NOW - timedelta(days=1)
        gens = [gen(t, model=OPUS55, out=130_000, credits=8, id=301),    # $2.60 = €2.34
                gen(t + timedelta(minutes=1), model=OPUS55, out=140_000, credits=8, id=302)]   # $2.80 = €2.52
        p = {r["tier"]: r for r in overview(gens=gens)["tiers"]}["pro"]
        self.assertAlmostEqual(p["worst_cost_eur"], 2.52, places=4)
        self.assertEqual(p["worst_generation_id"], 302)
        self.assertTrue(p["over_limit"])
        under = {r["tier"]: r for r in overview(gens=gens[:1])["tiers"]}["pro"]
        self.assertFalse(under["over_limit"])

    def test_plans_without_a_build_stay_overhead(self):
        self.assertEqual(self.plans["calls"], 4)
        self.assertAlmostEqual(self.plans["cost_eur"], 0.108, places=4)
        self.assertEqual((self.plans["attributed"], self.plans["unattributed"]), (3, 1))
        self.assertAlmostEqual(self.plans["unattributed_cost_eur"], 0.027, places=4)

    def test_plan_calls_push_a_standard_build_over_its_per_credit_limit(self):
        t = NOW - timedelta(days=1)
        gens = [plan(t, conv=9), plan(t + timedelta(minutes=1), conv=9),
                gen(t + timedelta(minutes=2), out=30_000, conv=9)]   # €0.27 alone, €0.324 with plans
        s = {r["tier"]: r for r in overview(gens=gens)["tiers"]}["standard"]
        self.assertAlmostEqual(s["worst_per_credit_eur"], 0.324, places=4)
        self.assertEqual((s["limit_eur"], s["limit_basis"]), (0.30, "per_credit"))
        self.assertTrue(s["over_limit"])

    def test_advanced_has_no_alert(self):
        t = NOW - timedelta(days=1)
        a = {r["tier"]: r for r in overview(gens=[gen(t, model=OPUS48, out=20_000, credits=4)])["tiers"]}
        self.assertAlmostEqual(a["advanced"]["worst_cost_eur"], 0.45, places=4)   # $0.50
        self.assertIsNone(a["advanced"]["limit_eur"])
        self.assertFalse(a["advanced"]["over_limit"])

    def test_output_ceiling_per_tier(self):
        # 2 attempts × the tier's max_tokens at its output price, plus one plan
        # call's 4096 tokens at Sonnet 4.6's $15 — then × 0.9.
        plan_usd = 4096 * 15 / 1e6
        want = {"standard": (2 * 16384 * 10 / 1e6 + plan_usd) * FX,
                "plus": (44000 * 10 / 1e6 + plan_usd) * FX,
                "pro": (2 * 64000 * 20 / 1e6 + plan_usd) * FX}
        for key, eur in want.items():
            self.assertAlmostEqual(self.tiers_with_all()[key]["ceiling_eur"], eur, places=4)

    def tiers_with_all(self):
        return {r["tier"]: r for r in overview()["tiers"]}

    def test_every_tier_listed_even_without_generations(self):
        rows = overview()["tiers"]
        self.assertEqual([r["tier"] for r in rows], ["standard", "plus", "pro"])
        self.assertEqual(rows[0]["generations"], 0)
        self.assertIsNone(rows[0]["avg_cost_eur"])
        self.assertIsNone(rows[0]["worst_cost_eur"])


class FixAndScreenshotRowsTest(unittest.TestCase):
    """Fix my script and builds sent with screenshots (2026-10-08) get rows of
    their own — never mixed into a tier's build row — judged per credit actually
    charged: fixes at the cost floor on every tier, screenshot builds by their
    tier's own alert."""

    def setUp(self):
        t = NOW - timedelta(days=1)
        step = lambda n: t + timedelta(minutes=n)  # noqa: E731
        self.gens = [
            gen(step(0), out=10_000, id=301),                                            # a plain build, €0.09
            gen(step(1), type="fix", out=20_000, credits=1, id=302),                     # €0.18 per credit
            gen(step(2), type="fix", out=40_000, credits=2, id=303),                     # €0.36 = €0.18 per credit
            gen(step(3), type="fix", out=5_000, failed=True, id=304),                    # €0.045, not charged
            gen(step(4), type="fix", model=OPUS55, out=70_000, credits=4, id=305),       # €1.26 = €0.315 per credit
            plan(step(5), conv=40),                                                       # €0.027, led to 306
            gen(step(6), out=30_000, conv=40, id=306)._replace(image_count=2),           # €0.27 + €0.027
            gen(step(7), model=OPUS55, out=40_000, credits=8, id=307)._replace(image_count=1),   # €0.72
        ]
        self.rows = {r["tier"]: r for r in overview(gens=self.gens)["tiers"]}

    def test_rows_and_their_order(self):
        self.assertEqual(list(self.rows), ["standard", "plus", "pro", "fix:standard", "fix:pro",
                                           "screenshot:standard", "screenshot:pro"])
        self.assertEqual(self.rows["fix:standard"]["label"], "Fix · Standard")
        self.assertEqual(self.rows["screenshot:pro"]["label"], "Screenshot builds · RPForge 2.0")

    def test_build_rows_keep_only_plain_builds(self):
        s = self.rows["standard"]
        self.assertEqual((s["generations"], s["failed"]), (1, 0))
        self.assertAlmostEqual(s["worst_cost_eur"], 0.09, places=4)
        self.assertEqual(self.rows["pro"]["generations"], 0)

    def test_fixes_are_judged_per_credit_charged_at_the_floor(self):
        f = self.rows["fix:standard"]
        self.assertEqual((f["generations"], f["failed"], f["kind"]), (2, 1, "fix"))
        self.assertEqual((f["credits"], f["credits_label"]), (1, "1–2 credits"))
        self.assertAlmostEqual(f["api_cost_eur"], 0.585, places=4)          # 0.18 + 0.36 + 0.045
        self.assertAlmostEqual(f["worst_cost_eur"], 0.36, places=4)
        self.assertEqual(f["worst_generation_id"], 303)
        self.assertAlmostEqual(f["worst_per_credit_eur"], 0.18, places=4)
        self.assertEqual((f["limit_eur"], f["limit_basis"]), (0.30, "per_credit"))
        self.assertFalse(f["over_limit"])
        self.assertAlmostEqual(f["ceiling_eur"], 16384 * 10 / 1e6 * FX, places=4)
        p = self.rows["fix:pro"]
        self.assertAlmostEqual(p["worst_per_credit_eur"], 0.315, places=4)
        self.assertEqual(p["credits_label"], "4–6 credits")
        self.assertTrue(p["over_limit"])

    def test_screenshot_builds_use_their_tiers_alert(self):
        s = self.rows["screenshot:standard"]
        self.assertEqual((s["generations"], s["images"]), (1, 2))
        self.assertAlmostEqual(s["worst_per_credit_eur"], 0.297, places=4)   # the plan counts with it
        self.assertFalse(s["over_limit"])
        p = self.rows["screenshot:pro"]
        self.assertAlmostEqual(p["worst_cost_eur"], 0.72, places=4)
        self.assertEqual((p["limit_eur"], p["limit_basis"]), (2.40, "per_generation"))
        self.assertFalse(p["over_limit"])

    def test_the_floor_is_the_pricing_constant(self):
        from model_tiers import TIERS
        from pricing import COST_FLOOR_PER_CREDIT
        self.assertEqual(admin_metrics.FIX_COST_ALERT["limit_eur"], COST_FLOOR_PER_CREDIT)
        self.assertEqual(admin_metrics.COST_ALERTS["standard"]["limit_eur"], COST_FLOOR_PER_CREDIT)
        # RPForge 2.0: what its credits net at the floor, whatever a build costs in credits.
        self.assertAlmostEqual(admin_metrics.COST_ALERTS["pro"]["limit_eur"],
                               TIERS["pro"]["credits"] * COST_FLOOR_PER_CREDIT)
        self.assertEqual(admin_metrics.COST_ALERTS["pro"]["limit_eur"], 2.40)


class LegacyPromptBuilderTest(unittest.TestCase):
    """The old Prompt Builder (/generate/expand-prompt, type script_prompt) runs
    on the planner's Sonnet 4.6, which LEGACY_MODEL_TIERS maps to Standard: its
    calls were counted as Standard builds — in the tier table, the daily tiers,
    the outcomes, the framework split and the cards. They are planner calls, so
    they are none of those, and their cost is a source of its own."""

    def setUp(self):
        t = NOW - timedelta(days=1)
        self.gens = [
            gen(t, out=10_000, fw="QBCore", id=401),                                          # a build, €0.09
            gen(t, type="script_prompt", model=SONNET46, out=3_000, credits=1, fw="ESX", id=402),   # €0.0405
            gen(t, type="script_prompt", model=SONNET46, out=1_000, failed=True, fw="ESX", id=403),  # €0.0135
        ]
        self.out = overview(gens=self.gens)

    def test_not_a_standard_build(self):
        rows = {r["tier"]: r for r in self.out["tiers"]}
        self.assertEqual(list(rows), ["standard", "plus", "pro"])
        s = rows["standard"]
        self.assertEqual((s["generations"], s["failed"]), (1, 0))
        self.assertAlmostEqual(s["worst_cost_eur"], 0.09, places=4)

    def test_not_in_the_daily_tiers_outcomes_split_or_cards(self):
        day = self.out["daily"][-2]
        self.assertEqual(day["by_tier"], {"standard": 1, "plus": 0, "pro": 0})
        self.assertEqual((day["ok_first_try"], day["ok_after_retry"], day["failed"]), (1, 0, 0))
        r = self.out["reliability"]
        self.assertEqual((r["attempts"], r["delivered"], r["failed"]), (1, 1, 0))
        self.assertEqual({f["framework"] for f in self.out["frameworks"]}, {"QBCore"})
        week = {p["key"]: p for p in self.out["periods"]}["7d"]
        self.assertEqual(week["generations"], 1)
        self.assertEqual(week["credits_used"], 2)               # the credit it was charged was still used

    def test_its_cost_is_a_source_of_its_own(self):
        split = {r["key"]: r for r in self.out["cost_split"]}
        self.assertEqual(set(split), {"standard", "prompts"})
        self.assertEqual(split["prompts"]["label"], "Prompt Builder")
        self.assertAlmostEqual(split["prompts"]["cost_eur"], 0.0405 + 0.0135, places=4)
        self.assertAlmostEqual(split["standard"]["cost_eur"], 0.09, places=4)
        self.assertEqual(self.out["plans"]["calls"], 0)          # not a free chat plan either


class SeriesAndSplitTest(unittest.TestCase):
    def test_daily_series_oldest_first(self):
        gens = [
            gen(datetime(2026, 10, 4, 9), model=OPUS48, out=20_000, credits=4),     # €0.45
            gen(datetime(2026, 10, 5, 9), out=5_000, failed=True),                  # €0.045
            gen(datetime(2026, 10, 6, 9), out=10_000),                              # €0.09
            gen(datetime(2026, 10, 6, 10), model=OPUS55, out=50_000, credits=8, retried=True),
            plan(datetime(2026, 10, 6, 8), conv=1),                                  # cost only
            gen(datetime(2026, 10, 3, 9), out=10_000),                              # before the window
        ]
        purchases = [PurchaseFact(datetime(2026, 10, 5, 12), 349, 10, 10, 1)]
        daily = overview(purchases, gens, days=3)["daily"]
        self.assertEqual([d["date"] for d in daily], ["2026-10-04", "2026-10-05", "2026-10-06"])
        d4, d5, d6 = daily
        # A retired tier is a series only while the window has runs on it.
        self.assertEqual(d4["by_tier"], {"standard": 0, "plus": 0, "pro": 0, "advanced": 1})
        self.assertEqual(d5["by_tier"], {"standard": 0, "plus": 0, "pro": 0, "advanced": 0})
        self.assertEqual(d6["by_tier"], {"standard": 1, "plus": 0, "pro": 1, "advanced": 0})
        self.assertAlmostEqual(d5["revenue_eur"], 3.49)
        self.assertAlmostEqual(d4["api_cost_eur"], 0.45, places=4)
        self.assertAlmostEqual(d6["api_cost_eur"], 0.09 + 0.90 + 0.027, places=4)
        self.assertEqual((d5["ok_first_try"], d5["ok_after_retry"], d5["failed"]), (0, 0, 1))
        self.assertEqual((d6["ok_first_try"], d6["ok_after_retry"], d6["failed"]), (1, 1, 0))

    def test_framework_split_counts_delivered_builds_and_convert_targets(self):
        t = NOW - timedelta(days=1)
        gens = [gen(t, fw="QBCore"), gen(t, fw="QBCore"), gen(t, fw="esx"),
                gen(t, type="convert", fw="Qbox"), gen(t, fw="Foo"),
                gen(t, fw="ESX", failed=True),                 # failed: not delivered
                plan(t, conv=3)]                               # a plan is not a build
        split = {r["framework"]: r["generations"] for r in overview(gens=gens)["frameworks"]}
        self.assertEqual(split, {"QBCore": 2, "ESX": 1, "Qbox": 1, "Other": 1})

    def test_api_cost_split_by_source(self):
        t = NOW - timedelta(days=1)
        gens = [gen(t, out=10_000),                                   # Standard, delivered: €0.09
                gen(t, out=5_000, failed=True),                       # a failed run: €0.045
                gen(t, model=OPUS55, out=50_000, credits=8),          # RPForge 2.0: €0.90
                plan(t, conv=1)]                                      # a free plan: €0.027
        rows = overview(gens=gens)["cost_split"]
        self.assertEqual([r["key"] for r in rows], ["pro", "standard", "failed", "plans"])   # biggest first
        split = {r["key"]: r["cost_eur"] for r in rows}
        self.assertAlmostEqual(split["pro"], 0.90, places=4)
        self.assertAlmostEqual(split["standard"], 0.09, places=4)
        self.assertAlmostEqual(split["failed"], 0.045, places=4)
        self.assertAlmostEqual(split["plans"], 0.027, places=4)
        self.assertAlmostEqual(sum(r["share"] for r in rows), 1.0, places=3)

    def test_failure_and_retry_rates(self):
        t = NOW - timedelta(days=1)
        gens = [gen(t), gen(t), gen(t), gen(t, retried=True), gen(t, failed=True), plan(t, conv=2)]
        r = overview(gens=gens)["reliability"]
        self.assertEqual((r["attempts"], r["delivered"], r["retried"], r["failed"]), (5, 4, 1, 1))
        self.assertAlmostEqual(r["failure_rate"], 0.2)
        self.assertAlmostEqual(r["retry_rate"], 0.25)       # retries among delivered runs

    def test_fixes_count_in_the_tier_chart_and_the_outcomes(self):
        # The charts' hints say "builds, updates, conversions and fixes":
        # a fix is a paid run of its tier like a build, a plan is not.
        t = NOW - timedelta(hours=1)
        gens = [gen(t), gen(t, type="fix"), gen(t, type="fix", model=OPUS55, credits=4),
                gen(t, type="fix", failed=True), plan(t, conv=4)]
        o = overview(gens=gens, days=1)
        self.assertEqual(o["daily"][-1]["by_tier"], {"standard": 2, "plus": 0, "pro": 1})
        self.assertEqual((o["reliability"]["attempts"], o["reliability"]["failed"]), (4, 1))


# ─── Endpoints ────────────────────────────────────────────────────────────────

def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


class EndpointTestCase(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.admin = self._user("admin@test.io", is_admin=True)
        self.alice = self._user("alice@shop.io")
        self.bob = self._user("bob@other.io")

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.admin
        trust_admin_session(main)
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def _user(self, email, **kw):
        u = User(email=email, password_hash="x", credits=0, email_verified=True, **kw)
        self.db.add(u)
        self.db.commit()
        self.db.refresh(u)
        return u

    def _gen(self, user, type="script", output=None, model=SONNET55, out=10_000, credits=1, params=None,
             at=None):
        g = Generation(user_id=user.id, type=type, input_params=json.dumps(params or {}),
                       output=json.dumps(output) if output is not None else None, model=model,
                       token_usage=json.dumps({"output_tokens": out}), credits_charged=credits,
                       created_at=at or datetime.utcnow())
        self.db.add(g)
        self.db.commit()
        self.db.refresh(g)
        return g


class OverviewEndpointTest(EndpointTestCase):
    def test_admin_only(self):
        main.app.dependency_overrides[get_current_user] = lambda: self.alice
        self.assertEqual(self.client.get("/admin/overview").status_code, 403)

    def test_days_out_of_range_rejected(self):
        self.assertEqual(self.client.get("/admin/overview?days=0").status_code, 422)
        self.assertEqual(self.client.get("/admin/overview?days=400").status_code, 422)

    def test_reads_retries_frameworks_and_purchases(self):
        self._gen(self.alice, output={"files": [], "verification": {"retried": True}},
                  params={"framework": "ESX", "conversation_id": 5})
        self._gen(self.alice, output={"files": [], "verification": {"retried": False}},
                  params={"framework": "QBCore"})
        self._gen(self.bob, output=None, credits=0, params={"framework": "QBCore"})
        self.db.add(Purchase(id="p1", user_id=self.alice.id, pack="starter", credits_purchased=10,
                             amount=349, currency="eur", amount_paid=349, payment_status="paid",
                             credits_granted=10, purchased_at=datetime.utcnow()))
        self.db.add(Purchase(id="p2", user_id=self.bob.id, pack="studio", credits_purchased=150,
                             amount=4599, currency="eur", payment_status="pending"))
        self.db.commit()
        body = self.client.get("/admin/overview?days=7").json()
        self.assertEqual(body["currency"], "EUR")
        r = body["reliability"]
        self.assertEqual((r["attempts"], r["delivered"], r["retried"], r["failed"]), (3, 2, 1, 1))
        split = {f["framework"]: f["generations"] for f in body["frameworks"]}
        self.assertEqual(split, {"ESX": 1, "QBCore": 1})
        today = {p["key"]: p for p in body["periods"]}["today"]
        self.assertAlmostEqual(today["revenue_eur"], 3.49)        # the pending checkout is not revenue
        self.assertEqual(today["paying_users"], 1)
        self.assertEqual(len(body["daily"]), 7)

    def test_the_ceiling_adds_one_plan_call_at_the_planners_output_ceiling(self):
        from ai_generator import PLAN_MAX_TOKENS
        rows = {r["tier"]: r for r in self.client.get("/admin/overview").json()["tiers"]}
        plan_usd = PLAN_MAX_TOKENS * 15 / 1e6                       # Sonnet 4.6 output
        for tier in ("standard", "plus", "pro"):
            self.assertAlmostEqual(rows[tier]["ceiling_eur"],
                                   (admin_metrics.output_ceiling_usd(tier) + plan_usd) * admin_metrics.USD_TO_EUR,
                                   places=4)


class GenerationListTest(EndpointTestCase):
    def setUp(self):
        super().setUp()
        self.a1 = self._gen(self.alice, output={"files": []},
                            params={"framework": "QBCore", "description": "Build a police job with a garage"})
        self.a2 = self._gen(self.alice, type="convert", output={"files": [], "verification": {"retried": True}},
                            params={"from_framework": "ESX", "to_framework": "Qbox", "chars": 900})
        self.b1 = self._gen(self.bob, output=None, credits=0, params={"framework": "ESX", "description": "Drug lab"})
        self.p1 = self._gen(self.bob, type="chat_plan", model=SONNET46, out=2_000, credits=0,
                            output={"prompt": "plan"}, params={"framework": "ESX", "text": "drug lab"})

    def ids(self, url):
        body = self.client.get(url).json()
        return [g["id"] for g in body["items"]]

    def test_newest_first_without_plans(self):
        self.assertEqual(self.ids("/admin/generations"), [self.b1.id, self.a2.id, self.a1.id])

    def test_search_by_email(self):
        self.assertEqual(self.ids("/admin/generations?q=ALICE@shop"), [self.a2.id, self.a1.id])

    def test_search_by_generation_id(self):
        self.assertEqual(self.ids(f"/admin/generations?q=%23{self.a1.id}"), [self.a1.id])

    def test_search_by_user_id(self):
        self.assertEqual(self.ids(f"/admin/generations?q=user:{self.bob.id}"), [self.b1.id])

    def test_a_search_that_only_looks_like_a_number_is_no_crash(self):
        # str.isdigit is true for '²' and for other scripts' digits; int('²') raises.
        from urllib.parse import quote
        for q in ("²", "#²", "user:²", "user:١", "#٣", "９", "user: ²", "9" * 40, "#" + "9" * 40, "user:" + "9" * 40):
            for path in ("/admin/generations", "/admin/payments"):
                r = self.client.get(f"{path}?q={quote(q)}")
                self.assertEqual(r.status_code, 200, f"{path} {q!r}: {r.text[:120]}")
                self.assertEqual(r.json()["items"], [])

    def test_filters(self):
        self.assertEqual(self.ids("/admin/generations?status=failed"), [self.b1.id])
        self.assertEqual(self.ids("/admin/generations?type=chat_plan"), [self.p1.id])

    def test_fixes_listed_and_their_own_filter(self):
        # The Kind filter's "Fixes" (lib/adminFormat.ts GENERATION_KIND_FILTERS) sends type=fix.
        f1 = self._gen(self.alice, type="fix", output={"files": []}, params={"framework": "QBCore"})
        self.assertEqual(self.ids("/admin/generations?type=fix"), [f1.id])
        self.assertEqual(self.ids("/admin/generations")[0], f1.id)
        row = self.client.get("/admin/generations?type=fix").json()["items"][0]
        self.assertEqual((row["kind"], row["tier"]), ("Fix", "standard"))

    def test_row_shape(self):
        rows = {g["id"]: g for g in self.client.get("/admin/generations").json()["items"]}
        a1, a2, b1 = rows[self.a1.id], rows[self.a2.id], rows[self.b1.id]
        self.assertEqual((a1["user_email"], a1["framework"], a1["tier"], a1["status"]),
                         ("alice@shop.io", "QBCore", "standard", "ok"))
        self.assertEqual(a1["title"], "Police job with a garage")
        self.assertAlmostEqual(a1["api_cost_eur"], 0.10 * main.admin_metrics.USD_TO_EUR, places=4)
        self.assertEqual((a2["title"], a2["framework"], a2["retried"]), ("Convert ESX → Qbox", "Qbox", True))
        self.assertEqual((b1["status"], b1["credits_charged"]), ("failed", 0))
        self.assertNotIn("output", a1)

    def test_a_failed_row_says_why(self):
        # Rows from before 2026-10-28 have no reason; a delivered row never has one.
        failed = self._gen(self.bob, output=None, credits=0, params={"framework": "Qbox", "description": "Shop"})
        failed.failure = "validation: the generated code failed validation after the correction attempt — x"
        self.db.commit()
        rows = {g["id"]: g for g in self.client.get("/admin/generations").json()["items"]}
        self.assertEqual(rows[failed.id]["failure"], failed.failure)
        self.assertIsNone(rows[self.b1.id]["failure"])
        self.assertIsNone(rows[self.a1.id]["failure"])

    def test_planner_calls_have_no_tier(self):
        # The planner's Sonnet 4.6 maps to Standard for old builds; a plan or
        # a Prompt Builder call is not a Standard generation.
        p2 = self._gen(self.alice, type="script_prompt", model=SONNET46, out=2_500,
                       output={"prompt": "spec"}, params={"framework": "ESX", "idea": "drug lab"})
        prompt = {g["id"]: g for g in self.client.get("/admin/generations").json()["items"]}[p2.id]
        plan_row = self.client.get("/admin/generations?type=chat_plan").json()["items"][0]
        for row in (prompt, plan_row):
            self.assertEqual((row["tier"], row["tier_label"]), (None, None))
        self.assertEqual(prompt["kind"], "Prompt")

    def test_limit_is_capped(self):
        self.assertEqual(self.client.get("/admin/generations?limit=5000").status_code, 422)


class PaymentListTest(EndpointTestCase):
    def setUp(self):
        super().setUp()
        t = datetime.utcnow()
        self.db.add_all([
            Purchase(id="aaa111", user_id=self.alice.id, pack="starter", credits_purchased=10, amount=349,
                     currency="eur", amount_paid=349, payment_status="paid", credits_granted=13,
                     bonus_credits=3, stripe_session_id="cs_live_alice", purchased_at=t,
                     created_at=t - timedelta(minutes=5)),
            Purchase(id="bbb222", user_id=self.bob.id, pack="studio", credits_purchased=150, amount=4599,
                     currency="eur", payment_status="pending", created_at=t),
        ])
        self.db.commit()

    def ids(self, url):
        return [p["id"] for p in self.client.get(url).json()["items"]]

    def test_newest_first_with_email_and_eur(self):
        items = self.client.get("/admin/payments").json()["items"]
        self.assertEqual([p["id"] for p in items], ["bbb222", "aaa111"])
        alice = items[1]
        self.assertEqual((alice["user_email"], alice["amount_eur"], alice["credits_granted"]),
                         ("alice@shop.io", 3.49, 13))
        self.assertEqual(items[0]["status"], "pending")

    def test_search(self):
        self.assertEqual(self.ids("/admin/payments?q=bob@"), ["bbb222"])
        self.assertEqual(self.ids("/admin/payments?q=aaa1"), ["aaa111"])
        self.assertEqual(self.ids("/admin/payments?q=cs_live_alice"), ["aaa111"])
        self.assertEqual(self.ids(f"/admin/payments?q=user:{self.bob.id}"), ["bbb222"])

    def test_status_filter(self):
        self.assertEqual(self.ids("/admin/payments?status=paid"), ["aaa111"])

    def test_admin_only(self):
        main.app.dependency_overrides[get_current_user] = lambda: self.alice
        self.assertEqual(self.client.get("/admin/payments").status_code, 403)

    def reverse(self, kind, purchase_id, payment_intent):
        """A full refund or a dispute of a paid pack, through the webhook's own handler."""
        import asyncio
        obj = {"id": "ch_" + purchase_id, "payment_intent": payment_intent, "amount": 349}
        if kind == "refund":
            event = {"id": "evt_r_" + purchase_id, "type": "charge.refunded",
                     "data": {"object": dict(obj, refunded=True, amount_refunded=349)}}
        else:
            event = {"id": "evt_d_" + purchase_id, "type": "charge.dispute.created", "data": {"object": obj}}
        self.assertTrue(asyncio.run(main._apply_stripe_event(self.db, event)))

    def test_refunded_and_disputed_have_their_own_status_and_filter(self):
        """Audit 2026-12-09 (M4): the filter took only paid|pending, and the
        tab called a reversed purchase "Not paid"; the credits the reversal
        took back were nowhere."""
        t = datetime.utcnow()
        for pid, user, intent in (("ccc333", self.alice, "pi_alice"), ("ddd444", self.bob, "pi_bob")):
            self.db.add(Purchase(id=pid, user_id=user.id, pack="starter", credits_purchased=10, amount=349,
                                 currency="eur", amount_paid=349, payment_status="paid", credits_granted=10,
                                 stripe_payment_intent_id=intent, purchased_at=t, created_at=t - timedelta(hours=1)))
        self.alice.credits, self.bob.credits = 12, 4          # bob spent 6 of his 10
        self.db.commit()
        self.reverse("refund", "ccc333", "pi_alice")
        self.reverse("dispute", "ddd444", "pi_bob")
        self.assertEqual(self.ids("/admin/payments?status=refunded"), ["ccc333"])
        self.assertEqual(self.ids("/admin/payments?status=disputed"), ["ddd444"])
        self.assertEqual(self.ids("/admin/payments?status=paid"), ["aaa111"])
        rows = {p["id"]: p for p in self.client.get("/admin/payments").json()["items"]}
        self.assertEqual((rows["ccc333"]["status"], rows["ccc333"]["credits_removed"]), ("refunded", 10))
        self.assertEqual((rows["ddd444"]["status"], rows["ddd444"]["credits_removed"]), ("disputed", 4))
        self.assertIsNone(rows["aaa111"]["credits_removed"])
        self.assertIsNone(rows["bbb222"]["credits_removed"])
        self.assertEqual(self.client.get("/admin/payments?status=lost").status_code, 422)

    def test_a_reversal_without_a_ledger_row_says_nothing_removed(self):
        # Reversed before the ledger named its purchase, or with nothing left to take.
        self.db.add(Purchase(id="eee555", user_id=self.alice.id, pack="starter", credits_purchased=10, amount=349,
                             currency="eur", payment_status="refunded", credits_granted=10,
                             created_at=datetime.utcnow()))
        self.db.add(CreditLedger(user_id=self.alice.id, delta=-10, reason="refund"))     # no purchase on it
        self.db.commit()
        row = self.client.get("/admin/payments?status=refunded").json()["items"][0]
        self.assertEqual((row["id"], row["credits_removed"]), ("eee555", None))


if __name__ == "__main__":
    unittest.main(verbosity=2)
