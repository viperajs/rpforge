"""Size-based quotes and per-generation margin (size_quote.py, pricing.py's
config, ai_generator's token counting; 2026-12-07).

Run: cd backend && python3 tests/test_size_quote.py
"""
import asyncio
import os
import sys
import unittest
from math import ceil
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("JWT_SECRET", "test-secret-key-for-unit-tests-only-0123456789abcdef")

import ai_generator  # noqa: E402
import model_tiers  # noqa: E402
import pricing  # noqa: E402
import size_quote  # noqa: E402
from size_quote import Paid, Run  # noqa: E402

RATE = 0.86   # USD → EUR in these tests


def quote(flow="convert", tier="standard", system=10_000, content=2_000, **kw):
    return size_quote.make(flow, tier, system, content, RATE, **kw)


class ConfigTest(unittest.TestCase):
    """The numbers the owner set, in one place."""

    def test_the_config(self):
        self.assertEqual(pricing.CREDIT_FLOOR_EUR, 0.30)
        self.assertEqual(pricing.CREDIT_FLOOR_EUR, pricing.COST_FLOOR_PER_CREDIT)
        self.assertEqual(pricing.QUOTE_TARGET_MARGIN, 0.40)
        self.assertEqual(pricing.OUTPUT_RATIO, {"convert": 1.15, "fix": 1.05})
        self.assertEqual(pricing.QUOTE_CORRECTION_SHARE, 0.30)
        self.assertEqual(pricing.QUOTE_BUDGET_FACTOR, 1.5)
        self.assertEqual(pricing.QUOTE_PARTS_OVER_CREDITS, 40)

    def test_the_minimum_is_each_tiers_current_price(self):
        self.assertEqual(pricing.TIER_MIN_CREDITS, {k: t["credits"] for k, t in model_tiers.TIERS.items()})

    def test_a_fixs_minimum_is_its_size_bracket(self):
        for tier, cfg in model_tiers.FIX_TIERS.items():
            for max_bytes, credits in cfg["brackets"]:
                self.assertEqual(size_quote.min_credits("fix", tier, max_bytes), credits)

    def test_generate_from_a_prompt_has_no_size_quote(self):
        self.assertNotIn("generate", pricing.SIZE_QUOTE_FLOWS)
        with self.assertRaises(ValueError):
            quote(flow="generate")


class QuoteCreditsTest(unittest.TestCase):
    """credits = max(tier minimum, ceil(est cost / (floor × (1 − margin))))."""

    def test_a_credit_covers_the_floor_less_the_margin(self):
        covered = 0.30 * (1 - 0.40)   # €0.18 of estimated cost a credit
        self.assertEqual(pricing.quote_credits(covered, 1), 1)
        self.assertEqual(pricing.quote_credits(covered + 0.0001, 1), 2)
        self.assertEqual(pricing.quote_credits(1.0, 1), ceil(1.0 / covered))   # 6

    def test_never_under_the_minimum(self):
        self.assertEqual(pricing.quote_credits(0.0, 4), 4)
        self.assertEqual(pricing.quote_credits(0.50, 4), 4)    # 3 by cost
        self.assertEqual(pricing.quote_credits(0.80, 4), 5)
        self.assertEqual(pricing.quote_credits(-1.0, 1), 1)

    def test_an_exact_multiple_is_not_rounded_up(self):
        for n in range(1, 60):
            self.assertEqual(pricing.quote_credits(n * 0.18, 1), n, n)

    def test_a_small_run_costs_the_tiers_own_price(self):
        for tier, least in pricing.TIER_MIN_CREDITS.items():
            q = quote(tier=tier, system=5_000, content=300)
            self.assertEqual((q.credits, q.min_credits, q.over_min), (least, least, False), tier)

    def test_a_big_run_costs_more_and_says_so(self):
        q = quote(tier="advanced", system=35_000, content=40_000, files=30, lines=3_500)
        self.assertGreater(q.credits, 4)
        self.assertTrue(q.over_min)
        self.assertTrue(q.public()["needs_confirm"])


class EstimateTest(unittest.TestCase):
    """est cost = the model's token prices × (system + content in, content ×
    the flow's ratio + 30% out), in EUR."""

    def test_the_formula(self):
        q = quote(flow="convert", tier="standard", system=10_000, content=2_000)
        first = ceil(2_000 * 1.15)
        out = ceil(first * 1.30)
        price = model_tiers.PRICING[model_tiers.tier_model("standard")]
        usd = (12_000 * price["input"] + out * price["output"]) / 1_000_000
        self.assertEqual((q.input_tokens, q.content_tokens, q.output_tokens), (12_000, 2_000, out))
        self.assertAlmostEqual(q.est_cost_eur, usd * RATE, places=6)
        self.assertEqual(q.credits, pricing.quote_credits(q.est_cost_eur, 1))

    def test_the_prices_are_model_tiers_own(self):
        with mock.patch.dict(model_tiers.PRICING[model_tiers.tier_model("standard")],
                             {"input": 4.0, "output": 20.0}):
            doubled = quote()
        self.assertAlmostEqual(doubled.est_cost_eur, quote().est_cost_eur * 2, places=5)

    def test_each_flows_ratio(self):
        self.assertEqual(size_quote.first_pass_output("convert", 1_000), 1_150)
        self.assertEqual(size_quote.first_pass_output("fix", 1_000), 1_050)
        with mock.patch.dict(pricing.OUTPUT_RATIO, {"convert": 2.0}):
            self.assertEqual(size_quote.first_pass_output("convert", 1_000), 2_000)

    def test_a_fix_never_estimates_more_than_its_output_budget(self):
        q = quote(flow="fix", tier="standard", content=80_000, code_bytes=250_000)
        self.assertEqual(q.output_tokens, model_tiers.fix_max_tokens("standard"))

    def test_a_screenshot_build_keeps_its_own_estimate(self):
        q = quote(flow="screenshot", tier="standard", system=15_000, content=4_000, run_output=10_000, files=2)
        self.assertEqual(q.output_tokens, 10_000)       # build_size's, whatever the content: no pass added
        over = quote(flow="screenshot", tier="standard", run_output=10 ** 6)
        self.assertEqual(over.output_tokens, model_tiers.TIERS["standard"]["max_tokens"])
        self.assertEqual(q.min_credits, 1)
        self.assertEqual(size_quote.summary(q), f"2 screenshots · {q.credits} credit{'s' if q.credits != 1 else ''}")

    def test_a_resource_converted_file_by_file_counts_every_call(self):
        one = quote(tier="advanced", system=35_000, content=30_000)
        many = quote(tier="advanced", system=35_000, content=30_000, steps=8)
        self.assertEqual(one.input_tokens, 65_000)
        price = model_tiers.PRICING[model_tiers.tier_model("advanced")]
        first = ceil(30_000 * 1.15)
        cached = 65_000 * (price["cache_write"] + 7 * price["cache_read"]) / price["input"]
        self.assertEqual(many.input_tokens, ceil(cached + 7 * first / 2))
        self.assertGreater(many.est_cost_eur, one.est_cost_eur)
        self.assertEqual(many.output_tokens, one.output_tokens)

    def test_files_the_model_only_reads_are_input_and_never_output(self):
        # File by file, SQL and the page's files come back as sent: the ratio
        # applies to the Lua and JavaScript alone.
        whole = quote(tier="advanced", system=35_000, content=30_000, steps=4)
        half = quote(tier="advanced", system=35_000, content=30_000, steps=4, written_share=0.5)
        self.assertEqual(half.output_tokens, ceil(ceil(15_000 * 1.15) * 1.3))
        self.assertEqual(half.content_tokens, 15_000)               # the ratio's base, as the row records it
        self.assertLess(half.est_cost_eur, whole.est_cost_eur)
        price = model_tiers.PRICING[model_tiers.tier_model("advanced")]
        cached = 65_000 * (price["cache_write"] + 3 * price["cache_read"]) / price["input"]
        self.assertEqual(half.input_tokens, ceil(cached + 3 * ceil(15_000 * 1.15) / 2))   # all of it is still read
        self.assertEqual(quote(written_share=7).output_tokens, quote().output_tokens)     # a share, at most all
        self.assertEqual(quote(written_share=-1).output_tokens, 0)

    def test_a_usd_rate_change_moves_the_estimate(self):
        self.assertAlmostEqual(size_quote.make("convert", "standard", 10_000, 2_000, 1.0).est_cost_eur,
                               quote().est_cost_eur / RATE, places=5)

    def test_what_the_user_sees_is_credits_never_money(self):
        public = quote(files=142, lines=2_380).public()
        self.assertEqual(set(public), {"flow", "tier", "files", "lines", "credits", "min_credits",
                                       "needs_confirm", "exact"})
        self.assertFalse([k for k in public if "eur" in k or "cost" in k or "token" in k])

    def test_the_line(self):
        q = quote(tier="advanced", system=35_000, content=60_000, files=142, lines=2_380)
        self.assertEqual(size_quote.summary(q), f"142 files · 2,380 lines · {q.credits} credits")
        self.assertEqual(size_quote.summary(quote(files=1, lines=1)), "1 file · 1 line · 1 credit")

    def test_lines_shown_are_lua_js_and_html(self):
        files = [{"name": "client/main.lua", "content": "a\nb\nc"}, {"name": "html/app.js", "content": "x\n"},
                 {"name": "html/index.HTML", "content": "<p>\n</p>\n"}, {"name": "html/style.css", "content": "a\nb"},
                 {"name": "data.json", "content": "{}"}, {"name": "empty.lua", "content": ""}]
        self.assertEqual(size_quote.shown_lines(files), 3 + 1 + 2)


class ShownLinesFixtureTest(unittest.TestCase):
    """The Fix composer counts the lines it shows before the quote is in
    (frontend lib/fix.ts shownLines): the same number as the server's, held
    together by tests/fixtures/shown_lines.json, which frontend
    tests/fix.test.mjs reads too. Here the fixture is checked against Python
    itself: what str.rstrip() strips, where str.splitlines() breaks, and
    every case's count."""

    FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "shown_lines.json")

    @classmethod
    def setUpClass(cls):
        import json
        with open(cls.FIXTURE, encoding="utf-8") as fh:
            cls.doc = json.load(fh)

    def test_the_whitespace_is_what_rstrip_strips(self):
        chars = [chr(c) for c in range(0x110000)]
        self.assertEqual(self.doc["whitespace"], "".join(c for c in chars if c.isspace()))
        self.assertNotIn("﻿", self.doc["whitespace"])   # a BOM, which JavaScript's trimEnd() strips

    def test_the_breaks_are_where_splitlines_breaks(self):
        chars = [chr(c) for c in range(0x110000)]
        self.assertEqual(self.doc["line_breaks"], [c for c in chars if len(f"x{c}y".splitlines()) == 2])
        self.assertEqual(len("a\r\nb".splitlines()), 2)

    def test_every_case_counts_as_the_server_does(self):
        self.assertGreaterEqual(len(self.doc["cases"]), 10)
        for case in self.doc["cases"]:
            with self.subTest(case["why"]):
                self.assertEqual(size_quote.shown_lines(case["files"]), case["lines"])


class CapTest(unittest.TestCase):
    """The run's budget = est cost × 1.5, never more than the credits charged
    × CREDIT_FLOOR_EUR — and never under what the tier's own price pays, so a
    small run keeps the room its correction needs."""

    def test_one_and_a_half_times_the_estimate(self):
        q = quote(tier="advanced", system=35_000, content=40_000)
        self.assertAlmostEqual(q.cap_eur, q.est_cost_eur * 1.5, places=5)
        self.assertLessEqual(q.cap_eur, q.credits * 0.30)

    def test_never_more_than_the_credits_charged_pay_at_the_floor(self):
        for est in (0.01, 0.17, 0.19, 0.5, 1.0, 3.33, 7.0, 20.0):
            for least in (1, 2, 4, 6, 8):
                credits = pricing.quote_credits(est, least)
                cap = pricing.quote_cap_eur(est, credits, least)
                self.assertLessEqual(cap, credits * pricing.CREDIT_FLOOR_EUR + 1e-9, (est, least))
                self.assertGreaterEqual(cap + 1e-9, min(est * 1.5, credits * pricing.CREDIT_FLOOR_EUR), (est, least))

    def test_a_small_run_keeps_its_tiers_budget(self):
        self.assertAlmostEqual(pricing.quote_cap_eur(0.02, 1, 1), 0.30)
        self.assertAlmostEqual(pricing.quote_cap_eur(0.02, 4, 4), 1.20)

    def test_the_cap_rises_with_the_estimate(self):
        small, big = quote(content=2_000), quote(content=40_000)
        self.assertGreater(big.cap_eur, small.cap_eur)

    def test_the_rows_estimate(self):
        q = quote()
        self.assertEqual(q.record(), {"flow": "convert", "input_tokens": q.input_tokens,
                                      "content_tokens": q.content_tokens, "output_tokens": q.output_tokens,
                                      "cost_eur": q.est_cost_eur, "cap_eur": q.cap_eur})


class PartsTest(unittest.TestCase):
    """Over 40 credits a conversion is also offered in parts: one per
    top-level folder, and one for the files beside them."""

    FILES = [{"name": n, "content": "x"} for n in (
        "client/main.lua", "fxmanifest.lua", "server/main.lua", "client/menu.lua", "config.lua",
        "html/index.html", "server/db/queries.lua", "html/app.js", "sql/install.sql", "locales/en.json")]

    def test_one_part_a_folder_and_one_for_the_root(self):
        groups = size_quote.part_groups(self.FILES)
        self.assertEqual([name for name, _ in groups], [size_quote.ROOT_PART, "client/", "server/", "html/"])
        self.assertEqual([f["name"] for f in dict(groups)["server/"]], ["server/main.lua", "server/db/queries.lua"])
        self.assertEqual(sum(len(g) for _, g in groups), len(self.FILES))

    def test_a_folder_with_no_code_goes_with_the_root_files(self):
        # SQL to import and JSON are nothing to convert on their own.
        root = dict(size_quote.part_groups(self.FILES))[size_quote.ROOT_PART]
        self.assertEqual([f["name"] for f in root], ["fxmanifest.lua", "config.lua", "sql/install.sql", "locales/en.json"])
        only = size_quote.part_groups([{"name": "fxmanifest.lua"}, {"name": "sql/a.sql"}, {"name": "html/index.html"}])
        self.assertEqual([name for name, _ in only], [size_quote.ROOT_PART])       # one part: no offer

    def test_offered_only_over_forty_credits_and_with_more_than_one_part(self):
        groups = size_quote.part_groups(self.FILES)
        big = quote(tier="advanced", system=35_000, content=400_000)
        self.assertGreater(big.credits, 40)
        self.assertTrue(size_quote.parts_offered(big, groups))
        self.assertFalse(size_quote.parts_offered(big, groups[:1]))
        self.assertFalse(size_quote.parts_offered(quote(tier="advanced"), groups))
        at_forty = big._replace(credits=40)
        self.assertFalse(size_quote.parts_offered(at_forty, groups))

    def test_a_part_is_its_own_resource_text(self):
        code = "\n\n".join(f"=== {f['name']} ===\nlocal a = 1" for f in self.FILES)
        self.assertEqual(ai_generator.convert_part_names(code), [size_quote.ROOT_PART, "client/", "server/", "html/"])
        part = ai_generator.convert_part_code(code, "client/")
        self.assertEqual(part, "=== client/main.lua ===\nlocal a = 1\n\n=== client/menu.lua ===\nlocal a = 1")
        self.assertEqual(ai_generator.convert_part_files(code, "client/"), ["client/main.lua", "client/menu.lua"])
        self.assertEqual(ai_generator.convert_part_files(code, "html/"), ["html/index.html", "html/app.js"])
        # A part of one file is that file: a single-file conversion.
        alone = "=== fxmanifest.lua ===\nfx_version 'cerulean'\n\n=== shared/items.lua ===\nlocal a = 1"
        self.assertEqual(ai_generator.convert_part_code(alone, "shared/"), "local a = 1")
        self.assertIsNone(ai_generator.convert_part_code(code, "stream/"))
        self.assertEqual(ai_generator.convert_part_files(code, "stream/"), [])
        self.assertEqual(ai_generator.convert_part_names("local a = 1"), [])

    def test_a_converted_part_gets_its_files_names_back(self):
        # Converted alone, a folder's files reach the model without the folder.
        done = {"title": "t", "files": [{"name": "main.lua", "content": "a"}, {"name": "menu.lua", "content": "b"},
                                         {"name": "extra.lua", "content": "c"}, {"name": "README.md", "content": "d"}]}
        out = ai_generator.restore_part_names(done, ["client/main.lua", "client/menu.lua"])
        self.assertEqual([f["name"] for f in out["files"]], ["client/main.lua", "client/menu.lua", "extra.lua", "README.md"])
        self.assertEqual([f["name"] for f in done["files"]][0], "main.lua")      # the result it was given is untouched
        self.assertEqual(out["title"], "t")
        one = ai_generator.restore_part_names({"files": [{"name": "converted.lua", "content": "a"}]}, ["html/app.js"])
        self.assertEqual([f["name"] for f in one["files"]], ["html/app.js"])
        root = {"files": [{"name": "fxmanifest.lua", "content": "a"}, {"name": "config.lua", "content": "b"}]}
        self.assertIs(ai_generator.restore_part_names(root, ["fxmanifest.lua", "config.lua"]), root)
        self.assertIs(ai_generator.restore_part_names(root, []), root)


class RevenuePerCreditTest(unittest.TestCase):
    """revenue = credits charged × what a credit of the buyer's own pack or
    plan nets; CREDIT_FLOOR_EUR when nobody is known to have paid for it."""

    BUILDER = Paid(pricing.net_cents(1999), 50)       # €19.99 → 50 credits
    PLAN = Paid(pricing.net_cents(6400), 200)         # a 200-credit month at €0.32

    def test_a_pack_credit(self):
        rate, source = size_quote.net_per_credit({"paid": 4}, pack=self.BUILDER)
        self.assertEqual(source, "pack")
        self.assertAlmostEqual(rate, pricing.net_cents(1999) / 100 / 50, places=6)
        self.assertGreater(rate, pricing.CREDIT_FLOOR_EUR)

    def test_a_bonus_dilutes_it(self):
        with_bonus = Paid(pricing.net_cents(1999), 53)
        self.assertLess(size_quote.net_per_credit({"paid": 1}, pack=with_bonus)[0],
                        size_quote.net_per_credit({"paid": 1}, pack=self.BUILDER)[0])

    def test_a_plan_credit_this_months_or_carried(self):
        for parts in ({"fresh": 4}, {"carry": 4}, {"carry": 1, "fresh": 3}):
            rate, source = size_quote.net_per_credit(parts, pack=self.BUILDER, plan=self.PLAN)
            self.assertEqual(source, "subscription")
            self.assertAlmostEqual(rate, pricing.net_cents(6400) / 100 / 200, places=6)

    def test_a_trial_credit_counts_at_the_floor(self):
        self.assertEqual(size_quote.net_per_credit({"trial": 1}, pack=self.BUILDER), (0.30, "floor"))

    def test_an_unknown_source_counts_at_the_floor(self):
        self.assertEqual(size_quote.net_per_credit({"paid": 2}), (0.30, "floor"))          # never bought
        self.assertEqual(size_quote.net_per_credit({"fresh": 2}, pack=self.BUILDER), (0.30, "floor"))
        self.assertEqual(size_quote.net_per_credit(None, pack=self.BUILDER), (0.30, "floor"))
        self.assertEqual(size_quote.net_per_credit({}, pack=self.BUILDER), (0.30, "floor"))
        self.assertEqual(size_quote.net_per_credit({"paid": 1}, pack=Paid(0, 0)), (0.30, "floor"))

    def test_a_hold_across_buckets_is_their_weighted_average(self):
        rate, source = size_quote.net_per_credit({"fresh": 1, "paid": 3}, pack=self.BUILDER, plan=self.PLAN)
        self.assertEqual(source, "mixed")
        self.assertAlmostEqual(rate, (self.PLAN.per_credit + 3 * self.BUILDER.per_credit) / 4, places=6)

    def test_another_floor_for_another_unit(self):
        self.assertEqual(size_quote.net_per_credit({"paid": 2}, floor=0.05), (0.05, "floor"))


class MarginTest(unittest.TestCase):
    def test_a_delivered_run(self):
        m = size_quote.margin(4, 0.30, 0.48)
        self.assertEqual((m.revenue_eur, m.margin_eur, m.margin_pct), (1.2, 0.72, 60.0))

    def test_a_failed_run_is_all_loss(self):
        m = size_quote.margin(0, 0.30, 0.85)   # charged nothing; the calls still cost
        self.assertEqual((m.revenue_eur, m.margin_eur, m.margin_pct), (0.0, -0.85, None))

    def test_a_run_that_cost_more_than_it_brought(self):
        m = size_quote.margin(1, 0.30, 0.42)
        self.assertEqual((m.margin_eur, m.margin_pct), (-0.12, -40.0))

    def test_a_free_run_that_cost_nothing(self):
        self.assertEqual(size_quote.margin(0, 0.0, 0.0), (0.0, 0.0, None))


def run(id, flow="convert", tier="advanced", failed=False, credits=4, revenue=1.2, cost=0.5, est=None,
        content=None, output=None):
    m = size_quote.margin(0 if failed else credits, 0.0 if failed else revenue / credits, cost)
    return Run(id, flow, tier, failed, 0 if failed else credits, m.revenue_eur, cost, m.margin_eur, m.margin_pct,
               est, content, output)


class MarginTableTest(unittest.TestCase):
    """/admin/costs: per flow × tier."""

    def test_runs_margin_worst_and_accuracy(self):
        rows = size_quote.margin_table([
            run(1, cost=0.60, est=0.50), run(2, cost=0.30, est=0.40), run(3, cost=1.50, est=1.00),
            run(4, failed=True, cost=0.90, est=0.80),
            run(5, flow="fix", tier="standard", credits=1, revenue=0.30, cost=0.10),
        ])
        self.assertEqual([(r["flow"], r["tier"]) for r in rows], [("convert", "advanced"), ("fix", "standard")])
        c = rows[0]
        self.assertEqual((c["runs"], c["delivered"], c["failed"], c["credits_charged"]), (4, 3, 1, 12))
        self.assertEqual(c["avg_margin_pct"], round((50.0 + 75.0 - 25.0) / 3, 2))
        self.assertEqual((c["worst_id"], c["worst_margin_eur"]), (4, -0.9))       # the failed run
        self.assertEqual(c["failed_cost_eur"], 0.9)
        self.assertEqual(c["margin_eur"], round(3.6 - 3.3, 4))                   # the failure's cost counted
        self.assertEqual(c["quoted_runs"], 3)                                    # delivered, with a quote
        self.assertEqual(c["accuracy_avg"], round((1.2 + 0.75 + 1.5) / 3, 3))
        self.assertEqual(c["accuracy_p90"], 1.5)
        self.assertEqual((rows[1]["accuracy_avg"], rows[1]["accuracy_p90"], rows[1]["quoted_runs"]), (None, None, 0))

    def test_only_failures(self):
        row = size_quote.margin_table([run(1, failed=True, cost=0.4)])[0]
        self.assertEqual((row["avg_margin_pct"], row["net_margin_pct"], row["margin_eur"]), (None, None, -0.4))

    def test_p90_is_the_nearest_rank(self):
        rows = size_quote.margin_table([run(i, cost=i / 10, est=1.0) for i in range(1, 11)])
        self.assertEqual(rows[0]["accuracy_p90"], 0.9)


class RatioSuggestionTest(unittest.TestCase):
    """Calibration: the median of actual output / input over the last 30
    delivered runs, shown only from 10 runs — and never applied."""

    def test_nothing_under_ten_runs(self):
        out = size_quote.ratio_suggestions([run(i, content=1_000, output=1_300) for i in range(9)])
        convert = next(r for r in out if r["flow"] == "convert")
        self.assertEqual((convert["runs"], convert["suggested"], convert["configured"]), (9, None, 1.15))

    def test_the_median_of_the_last_thirty(self):
        old = [run(i, content=1_000, output=5_000) for i in range(1, 21)]          # dropped: not the newest 30
        new = [run(i, content=1_000, output=1_000 + 10 * (i - 20)) for i in range(21, 51)]
        convert = next(r for r in size_quote.ratio_suggestions(old + new) if r["flow"] == "convert")
        self.assertEqual(convert["runs"], 30)
        self.assertEqual(convert["suggested"], 1.155)       # median of 1.01 … 1.30

    def test_failed_and_unquoted_runs_do_not_count(self):
        runs = ([run(i, content=1_000, output=1_200) for i in range(10)]
                + [run(100 + i, failed=True, content=1_000, output=9_000) for i in range(10)]
                + [run(200 + i, output=9_000) for i in range(10)])
        convert = next(r for r in size_quote.ratio_suggestions(runs) if r["flow"] == "convert")
        self.assertEqual((convert["runs"], convert["suggested"]), (10, 1.2))

    def test_every_quoted_flow_with_a_ratio_is_listed_and_the_config_untouched(self):
        before = dict(pricing.OUTPUT_RATIO)
        out = size_quote.ratio_suggestions([run(i, flow="fix", tier="standard", content=1_000, output=400)
                                            for i in range(12)])
        self.assertEqual([r["flow"] for r in out], sorted(pricing.OUTPUT_RATIO))
        self.assertEqual(next(r for r in out if r["flow"] == "fix")["suggested"], 0.4)
        self.assertEqual(pricing.OUTPUT_RATIO, before)


class FakeCount:
    """Anthropic's count_tokens endpoint, faked: a token per 4 characters."""

    def __init__(self, fail=False):
        self.calls, self.fail = [], fail
        self.messages = self

    async def count_tokens(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail:
            raise RuntimeError("down")
        size = sum(len(str(m["content"])) for m in kwargs["messages"])
        size += sum(len(b["text"]) for b in kwargs.get("system") or [])
        return mock.Mock(input_tokens=size // 4)


class CountTest(unittest.TestCase):
    """The request is counted by the API (free), once, and the quote falls
    back to bytes when it cannot be."""

    def setUp(self):
        ai_generator._token_counts.clear()
        self.addCleanup(ai_generator._token_counts.clear)

    def _count(self, client, system, messages, model="claude-sonnet-5-5"):
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
            return asyncio.run(ai_generator.quote_tokens(model, system, messages))

    def test_counted_by_the_endpoint(self):
        client = FakeCount()
        system = [{"type": "text", "text": "s" * 4_000}]
        messages = [{"role": "user", "content": "c" * 8_000}]
        prompt, content, exact = self._count(client, system, messages)
        self.assertEqual((prompt, content, exact), (1_000, 2_000, True))
        self.assertTrue(all(c["model"] == "claude-sonnet-5-5" for c in client.calls))
        self.assertEqual(len(client.calls), 3)      # the content; a probe with and without the system prompt

    def test_the_same_request_is_counted_once(self):
        client = FakeCount()
        system = [{"type": "text", "text": "s" * 400}]
        for _ in range(3):
            self._count(client, system, [{"role": "user", "content": "same"}])
        self.assertEqual(len(client.calls), 3)
        self._count(client, system, [{"role": "user", "content": "another"}])
        self.assertEqual(len(client.calls), 4)      # the system prompt's count is kept

    def test_falls_back_to_bytes_and_says_so(self):
        system = [{"type": "text", "text": "s" * 3_000}]
        messages = [{"role": "user", "content": "c" * 6_000}]
        self.assertEqual(self._count(FakeCount(fail=True), system, messages), (1_000, 2_000, False))
        with mock.patch.object(ai_generator, "_get_anthropic_client", side_effect=RuntimeError("no key")):
            self.assertEqual(asyncio.run(ai_generator.quote_tokens("claude-sonnet-5-5", system, messages)),
                             (1_000, 2_000, False))

    def test_a_failed_count_is_not_kept(self):
        self._count(FakeCount(fail=True), [], [{"role": "user", "content": "x" * 400}])
        self.assertEqual(self._count(FakeCount(), [], [{"role": "user", "content": "x" * 400}]), (0, 100, True))

    def test_the_kept_counts_are_bounded(self):
        client = FakeCount()
        with mock.patch.object(ai_generator, "_TOKEN_COUNTS_KEPT", 4):
            for i in range(10):
                self._count(client, [], [{"role": "user", "content": f"request {i}"}])
            self.assertLessEqual(len(ai_generator._token_counts), 4)

    def test_a_screenshot_falls_back_to_a_fixed_count(self):
        messages = [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "A" * 90_000}},
            {"type": "text", "text": "t" * 300}]}]
        self.assertEqual(ai_generator._fallback_request_tokens(messages), ai_generator._FALLBACK_IMAGE_TOKENS + 100)


class QuoteRequestTest(unittest.TestCase):
    """The request a quote counts is the one the run sends."""

    def test_a_single_file_conversion(self):
        request = ai_generator.convert_quote_request("local a = 1\nlocal b = 2\n", "ESX", "QBCore", "keep it")
        self.assertEqual((request.files, request.lines, request.steps), (1, 2, 1))
        self.assertEqual(request.messages[0]["content"],
                         ai_generator._single_convert_prompt("local a = 1\nlocal b = 2\n", "ESX", "QBCore", "keep it"))
        self.assertEqual(request.system, ai_generator._load_system_prompt())

    def test_a_whole_resource(self):
        code = ("=== fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\n\n=== client/main.lua ===\nlocal a = 1\n"
                "local b = 2\n\n=== html/index.html ===\n<p>\n</p>\n\n=== html/style.css ===\nbody {}\n")
        request = ai_generator.convert_quote_request(code, "ESX", "QBCore")
        self.assertEqual((request.files, request.lines), (4, 2 + 2 + 2))     # the .css has no shown lines
        files_in, _ = ai_generator._convert_input(code)
        self.assertEqual(request.messages[0]["content"],
                         ai_generator._multi_convert_prompt(files_in, "ESX", "QBCore", ""))
        self.assertEqual((request.steps, request.written_share), (1, 1.0))   # one call writes every file

    def test_a_resource_converted_file_by_file_writes_only_its_code(self):
        lua = "".join(f"local v{i} = {i}\n" for i in range(900))
        sql = "INSERT INTO vehicles (name, model, price) VALUES ('Adder', 'adder', 900000);\n" * 400
        code = (f"=== fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\n\n=== server/main.lua ===\n{lua}\n"
                f"=== vehicles.sql ===\n{sql}")
        self.assertTrue(model_tiers.convert_in_parts(ai_generator.convert_lines(code)))
        request = ai_generator.convert_quote_request(code, "ESX", "QBCore")
        files_in, _ = ai_generator._convert_input(code)
        size = {f["name"]: len(f["content"].encode()) for f in files_in}
        self.assertAlmostEqual(request.written_share,
                               (size["fxmanifest.lua"] + size["server/main.lua"]) / sum(size.values()), places=6)
        self.assertLess(request.written_share, 0.5)
        self.assertGreaterEqual(request.steps, 2)
        self.assertEqual(request.files, 3)                          # every file is still shown and still read

    def test_a_fix(self):
        files = [{"name": "server.lua", "content": "local a = 1\r\nlocal b\r\n"}, {"name": "data.json", "content": "{}"}]
        request = ai_generator.fix_quote_request(files, "SCRIPT ERROR: attempt to index nil", "note", "ESX",
                                                 "manifest", ["logo.png"])
        self.assertEqual((request.files, request.lines), (2, 2))
        self.assertEqual(request.system, ai_generator.fix_system_prompt("ESX"))
        self.assertEqual(request.messages[0]["content"], ai_generator.build_fix_message(
            ai_generator._lf_files(files), "SCRIPT ERROR: attempt to index nil", "note", "ESX", "manifest",
            ["logo.png"]))

    def test_a_build_sent_with_screenshots(self):
        images = [{"media_type": "image/png", "data": b"\x89PNG"}]
        request = ai_generator.build_quote_request("A shop menu with a cart", "QBCore", images, "claude-sonnet-5-5")
        content = request.messages[0]["content"]
        self.assertEqual([b["type"] for b in content], ["image", "text", "text"])
        self.assertEqual(content[1]["text"], ai_generator.SCREENSHOT_TURN_NOTE)
        self.assertEqual(request.files, 1)
        self.assertIn(ai_generator.SCREENSHOT_RULE, [b.get("text") for b in request.system])


if __name__ == "__main__":
    unittest.main()
