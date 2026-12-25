#!/usr/bin/env python3
"""benchmarks/tier_comparison.py: the same prompts on Standard, Pro and RPForge
2.0 before and after (2026-12-25). No model is called here: the tool spends real
money, so what is tested is that it cannot without --run, that the hard stop
holds, which prompts it takes, and that a build goes through the site's own
pipeline and is counted right.

Run: cd backend && python3 tests/test_tier_comparison.py
"""
import asyncio
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BACKEND = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(BACKEND), str(BACKEND.parent / "benchmarks")]

import ai_generator  # noqa: E402
import tier_comparison as tc  # noqa: E402
from admin_metrics import USD_TO_EUR  # noqa: E402
from model_tiers import TIERS  # noqa: E402

BIG = "A HUD with these elements: " + ", ".join(f"gauge {i}" for i in range(1, 31)) + "."


def row(i, spec="A /carry command", delivered=True, size=9600, **kw):
    return {"id": i, "spec": f"{spec} {i}", "words": f"{spec} {i}", "framework": "ESX", "delivered": delivered,
            "files": [{"name": "server.lua", "bytes": size}, {"name": "README.md", "bytes": 5000}], **kw}


class PickTest(unittest.TestCase):
    def test_the_named_ones_then_an_even_spread_of_delivered_ones(self):
        rows = {i: row(i, size=i * 1000) for i in range(1, 22)}
        rows[240] = row(240, delivered=False, files=[])
        chosen, notes = tc.pick(rows, (240,), 6)
        self.assertEqual([r["id"] for r in chosen], [240, 1, 6, 11, 16, 21])
        self.assertEqual(notes, [])

    def test_what_cannot_be_built_from_its_words_is_said_or_left_out(self):
        rows = {1: row(1), 2: row(2, edit=True), 3: row(3, images=1), 4: row(4, admin=True), 5: row(5, delivered=False),
                6: {**row(6), "spec": rows_spec(1)}, 7: {**row(7), "spec": " "}}
        chosen, notes = tc.pick(rows, (1, 2, 9), 5)
        self.assertEqual([r["id"] for r in chosen], [1])
        self.assertEqual(notes, ["#2 is an update or was sent with a screenshot: it cannot be built from its words alone",
                                 "#9 is not in the export", "only 1 prompts of 5"])

    def test_the_owners_five_are_the_default(self):
        self.assertEqual(tc.NAMED, (245, 240, 202, 194, 173))


def rows_spec(i):
    return row(i)["spec"]


class EstimateTest(unittest.TestCase):
    def test_the_four_configurations(self):
        self.assertEqual([(c.model, c.tier) for c in tc.CONFIGS],
                         [("claude-sonnet-5-5", "standard"), ("claude-sonnet-5-6", "plus"), ("claude-opus-5-5", "pro"),
                          ("claude-opus-5-6", "pro")])
        # Pinned: a rollback variable must not turn the comparison into one model twice.
        self.assertNotIn("TIERS", vars(tc))

    def test_it_is_planned_as_the_site_builds_it(self):
        standard, pro, _, new = tc.CONFIGS
        small = tc.plan(row(1), standard)
        self.assertEqual((small.parts, small.credits), (False, 1))
        self.assertAlmostEqual(small.worst_usd * USD_TO_EUR, 0.40)
        self.assertAlmostEqual(tc.plan(row(1), pro).worst_usd * USD_TO_EUR, 0.50)
        big = {**row(2), "words": BIG, "spec": BIG}
        self.assertTrue(tc.plan(big, standard).parts)
        self.assertGreater(tc.plan(big, standard).credits, 1)
        self.assertFalse(tc.plan(big, new).parts)
        for r in (row(1), big, {"id": 3, "spec": "x", "words": None}):
            for c in tc.CONFIGS:
                p = tc.plan(r, c)
                self.assertLessEqual(p.expected_usd, p.worst_usd)
                self.assertGreater(p.expected_usd, 0)

    def test_the_total_is_the_sum_of_the_builds(self):
        rows = [row(1), row(2)]
        text, expected, worst = tc.estimate(rows)
        plans = [tc.plan(r, c) for r in rows for c in tc.CONFIGS]
        self.assertAlmostEqual(expected, sum(p.expected_usd for p in plans) * USD_TO_EUR)
        self.assertAlmostEqual(worst, 2 * (0.40 + 0.50 + 2.40 + 2.40))
        self.assertIn("No model was called", text)
        self.assertNotIn("carry", text)          # numbers, never a user's words


class RunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name) / "tier-comparison"
        self.started, self.together, self.most = [], 0, 0

    async def fake(self, r, config, p, folder, eur=0.1, error=None):
        self.started.append((r["id"], config.key))
        self.together += 1
        self.most = max(self.most, self.together)
        await asyncio.sleep(0)
        self.together -= 1
        return {"id": r["id"], "config": config.key, "parts": p.parts, "credits": p.credits, "delivered": not error,
                "error": error, "eur": eur, "seconds": 60, "bytes": 3200, "usage": {"output_tokens": 2000},
                "stages": {"lint": "passed"}, "findings": {"critical": 0, "high": 0}}

    def run_all(self, rows, max_eur, builder=None, **kw):
        return asyncio.run(tc.run(rows, self.folder, max_eur, builder=builder or self.fake, say=lambda *a: None, **kw))

    def test_every_prompt_on_every_configuration_a_few_at_a_time(self):
        ledger, stopped = self.run_all([row(1), row(2)], 50, parallel=3)
        self.assertIsNone(stopped)
        self.assertEqual(len(ledger), 8)
        self.assertEqual(self.most, 3)
        # Prompt by prompt: a run that stops early still compares like with like.
        self.assertEqual([i for i, _ in self.started], [1] * 4 + [2] * 4)

    def test_nothing_starts_whose_worst_case_would_pass_the_limit(self):
        spent = []

        async def dear(r, config, p, folder):
            # What is running counts at its worst case, not at zero.
            spent.append(p.worst_usd * USD_TO_EUR)
            return await self.fake(r, config, p, folder, eur=p.worst_usd * USD_TO_EUR)

        ledger, stopped = self.run_all([row(i) for i in range(1, 11)], 7.0, builder=dear, parallel=4)
        self.assertLessEqual(sum(r["eur"] for r in ledger), 7.0)
        self.assertIn("would pass the limit of €7.00", stopped)
        self.assertEqual(len(spent), len(ledger))

    def test_a_second_run_does_what_is_left_and_counts_what_was_spent(self):
        self.run_all([row(1)], 50)
        self.started.clear()
        ledger, _ = self.run_all([row(1), row(2)], 50)
        self.assertEqual({i for i, _ in self.started}, {2})
        self.assertEqual(len(ledger), 8)
        _, stopped = self.run_all([row(3)], 0.9)
        self.assertIn("€0.80 spent", stopped)

    def test_an_api_error_is_tried_again_and_three_in_a_row_stop_the_run(self):
        async def down(r, config, p, folder):
            return await self.fake(r, config, p, folder, eur=0, error="error:AuthenticationError: 401")

        ledger, stopped = self.run_all([row(1), row(2)], 50, builder=down, parallel=1)
        self.assertEqual(len(ledger), 3)
        self.assertIn("three API errors in a row", stopped)
        ledger, stopped = self.run_all([row(1)], 50)
        self.assertIsNone(stopped)
        self.assertEqual(sum(r["delivered"] for r in ledger), 4)

    def test_the_report(self):
        async def mixed(r, config, p, folder):
            if config.key == "standard":
                return await self.fake(r, config, p, folder, eur=0.2, error="truncated: cut off")
            return await self.fake(r, config, p, folder, eur=0.3)

        rows = [row(1), row(2)]
        ledger, stopped = self.run_all(rows, 50, builder=mixed)
        s = tc.summarize(ledger, tc.CONFIGS[0])
        self.assertEqual((s["runs"], s["delivered"], s["clean"], dict(s["failures"])), (2, 0, 0, {"truncated": 2}))
        p = tc.summarize(ledger, tc.CONFIGS[1])
        self.assertEqual((p["delivered"], p["clean"], p["code_share"]), (2, 2, 0.5))
        self.assertAlmostEqual(p["per_credit"], 0.15)
        report = tc.render(rows, ledger, stopped)
        self.assertIn("| Failed (not charged) | 2 truncated | 0 | 0 | 0 |", report)
        self.assertIn("| #1 | FAILED: truncated, €0.20 | passed, €0.30 |", report)
        self.assertNotIn("carry", report)

    def test_a_build_with_a_high_finding_is_delivered_but_not_clean(self):
        r = {"delivered": True, "stages": {"lint": "passed"}, "findings": {"high": 1}}
        self.assertFalse(tc.clean(r))
        self.assertTrue(tc.clean({**r, "findings": {"medium": 3}}))
        self.assertFalse(tc.clean({**r, "findings": {}, "stages": {"nui": "failed"}}))


class BuildTest(unittest.TestCase):
    """One build goes through stream_generate_script / stream_build_in_parts."""

    def go(self, p, **streams):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(ai_generator, **streams):
            record = asyncio.run(tc.build(row(7), tc.CONFIGS[1], p, Path(tmp)))
            return record, sorted(str(f.relative_to(tmp)) for f in Path(tmp).rglob("*") if f.is_file())

    def test_delivered(self):
        seen = {}

        async def stream(spec, framework, features, model=None):
            seen.update(spec=spec, framework=framework, model=model)
            yield "committed", None
            yield "done", {"files": [{"name": "server.lua", "content": "print(1)"}, {"name": "README.md", "content": "x"},
                                     {"name": "../../out.lua", "content": "no"}],
                           "verification": {"stages": [{"id": "lint", "status": "passed"}], "counts": {"high": 0},
                                            "retried": True}}

        record, files = self.go(tc.Plan(False, 2, 0.1, 0.5), stream_generate_script=stream)
        self.assertEqual((seen["spec"], seen["framework"], seen["model"], seen["model"].tier),
                         ("A /carry command 7", "ESX", "claude-sonnet-5-6", "plus"))
        self.assertEqual((record["delivered"], record["corrected"], record["stages"]), (True, True, {"lint": "passed"}))
        self.assertEqual(files, ["7/pro/README.md", "7/pro/server.lua"])    # a name never leaves its folder
        json.dumps(record)

    def test_in_parts_and_failed(self):
        async def parts(spec, framework, model=None, credits=None):
            raise ai_generator.UnusableOutputError("cut off", usage={}, model=model)
            yield

        record, files = self.go(tc.Plan(True, 3, 0.1, 0.5), stream_build_in_parts=parts)
        self.assertEqual((record["delivered"], record["parts"], record["credits"], files), (False, True, 3, []))
        self.assertFalse(tc.api_error(record))


class CommandTest(unittest.TestCase):
    def main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), \
                mock.patch.object(tc, "run", side_effect=AssertionError("ran")), \
                mock.patch.object(tc, "preflight", side_effect=AssertionError("called")):
            try:
                code = tc.main(list(argv))
            except SystemExit as e:
                code = e.code
        return code, out.getvalue()

    def test_without_run_it_only_estimates(self):
        code, out = self.main("--benchmark-tasks")
        self.assertEqual(code, 0)
        self.assertIn("40 builds. No model was called.", out)

    def test_run_needs_a_limit(self):
        code, out = self.main("--benchmark-tasks", "--run")
        self.assertEqual(code, 2)
        self.assertIn("--run needs --max-eur", out)

    def test_users_words_never_land_in_a_repository(self):
        code, _ = self.main("--benchmark-tasks", "--run", "--max-eur", "1", "--out", str(BACKEND / "x"))
        self.assertIn("inside a git repository", str(code))

    def test_the_new_models_are_the_ones_on_sale(self):
        self.assertEqual([str(c.model) for c in tc.CONFIGS if c.key in ("standard", "pro", "2.0-new")],
                         ["claude-sonnet-5-5", "claude-sonnet-5-6", "claude-opus-5-6"])
        self.assertEqual(list(TIERS), ["standard", "plus", "pro"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
