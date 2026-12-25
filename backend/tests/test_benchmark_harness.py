"""Tests for benchmarks/run_benchmark.py — the harness, never a real model call.

  * the task set: 35 tasks, the framework/difficulty mix, identical prompts;
  * systems: missing keys/models/prices are skipped with a reason;
  * the budget guard reserves the worst case and hard-stops;
  * scoring + metrics + report on canned outputs (fake callers), including
    the "where RPForge loses" section;
  * the OpenAI-compatible adapter's request/response shape (mock transport).

Run directly:  python3 tests/test_benchmark_harness.py
"""
import asyncio
import json
import sys
import tempfile
import unittest
from collections import Counter
from unittest import mock
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "benchmarks"))

import run_benchmark as rb  # noqa: E402

MANIFEST = ("-- === fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\n"
            "shared_scripts { '@ox_lib/init.lua', 'config.lua' }\nserver_scripts { 'server.lua' }\n"
            "client_scripts { 'client.lua' }\ndependencies { 'es_extended', 'ox_lib' }\n")
CONFIG = "-- === config.lua ===\nConfig = { Price = 5, Counter = vector3(1.0, 2.0, 3.0) }\n"
CLIENT = "-- === client.lua ===\nRegisterCommand('coffee', function() TriggerServerEvent('coffee:buy') end, false)\n"
SECURE = MANIFEST + CONFIG + CLIENT + """-- === server.lua ===
local ESX = exports['es_extended']:getSharedObject()
RegisterNetEvent('coffee:buy', function()
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end
    if #(GetEntityCoords(GetPlayerPed(src)) - Config.Counter) > 3.0 then return end
    local cash = xPlayer.getAccount('money')
    if not cash or cash.money < Config.Price then return end
    xPlayer.removeAccountMoney('money', Config.Price)
    xPlayer.addInventoryItem('coffee', 1)
end)
"""
INSECURE = MANIFEST + CONFIG + CLIENT + """-- === server.lua ===
local ESX = exports['es_extended']:getSharedObject()
RegisterNetEvent('coffee:buy', function(price)
    local xPlayer = ESX.GetPlayerFromId(source)
    xPlayer.removeAccountMoney('money', price)
    xPlayer.addInventoryItem('coffee', 1)
end)
"""
BROKEN = SECURE.replace("if not xPlayer then return end", "if xPlayer != nil then return end")


def run(coro):
    # A private loop: other suites call asyncio.run(), which leaves no current
    # loop behind, so get_event_loop() would fail when suites share a process.
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def fake_systems():
    env = {"ANTHROPIC_API_KEY": "test"}
    return [s for s in rb.build_systems(env) if s.name in ("rpforge-standard", "claude-raw")]


class TaskSetTest(unittest.TestCase):
    def setUp(self):
        self.tasks = rb.load_tasks()

    def test_thirty_five_mixed_tasks(self):
        # 30 until 2026-11-09, when two hard workplace jobs (a mechanic company,
        # a taxi company: duty, boss menu, society, storage, garage) joined; 32
        # until 2026-11-10, when three hard resources that act on another player
        # did (police custody, death and revive, a staff report tool: the kinds
        # docs/script-pack-study.md reads).
        self.assertEqual(len(self.tasks), 35)
        self.assertEqual(Counter(t["difficulty"] for t in self.tasks), {"easy": 10, "medium": 10, "hard": 15})
        self.assertTrue({"qb-police-custody", "esx-death-revive", "std-staff-reports"} <= {t["id"] for t in self.tasks})
        self.assertEqual(len({t["id"] for t in self.tasks}), len(self.tasks))
        self.assertEqual(set(t["framework"] for t in self.tasks), {"QBCore", "ESX", "Qbox", "Standalone"})
        self.assertTrue(all(c >= 7 for c in Counter(t["framework"] for t in self.tasks).values()))
        self.assertEqual(sum(1 for t in self.tasks if t["smoke"]), 3)

    def test_prompt_is_the_description_plus_the_shared_template(self):
        templates = set()
        for t in self.tasks:
            self.assertIn(t["description"], t["prompt"])
            templates.add(t["prompt"].replace(t["description"], "{desc}").split("\n", 1)[1])
        self.assertEqual(len(templates), 1)   # one template for every task and system


class SystemsTest(unittest.TestCase):
    def test_no_keys_means_everything_is_skipped_with_a_reason(self):
        systems = rb.build_systems({})
        self.assertTrue(all(not s.available and s.skip_reason for s in systems))
        names = {s.name for s in systems}
        self.assertTrue({"rpforge-standard", "rpforge-2.0", "claude-raw", "openai-raw"} <= names)

    def test_raw_claude_uses_the_rpforge_2_model(self):
        systems = {s.name: s for s in rb.build_systems({"ANTHROPIC_API_KEY": "k"})}
        self.assertEqual(systems["claude-raw"].model, systems["rpforge-2.0"].model)
        self.assertTrue(systems["claude-raw"].available)

    def test_other_providers_need_model_and_price(self):
        s = {x.name: x for x in rb.build_systems({"OPENAI_API_KEY": "k"})}["openai-raw"]
        self.assertIn("BENCH_OPENAI_MODEL", s.skip_reason)
        s = {x.name: x for x in rb.build_systems({"OPENAI_API_KEY": "k", "BENCH_OPENAI_MODEL": "m"})}["openai-raw"]
        self.assertIn("USD_PER_MTOK", s.skip_reason)
        s = {x.name: x for x in rb.build_systems({"OPENAI_API_KEY": "k", "BENCH_OPENAI_MODEL": "m",
                                                  "BENCH_OPENAI_USD_PER_MTOK_IN": "1",
                                                  "BENCH_OPENAI_USD_PER_MTOK_OUT": "2"})}["openai-raw"]
        self.assertTrue(s.available)
        self.assertEqual(s.token_param, "max_completion_tokens")


class BudgetTest(unittest.TestCase):
    def test_estimates(self):
        task = rb.load_tasks()[0]
        for system in rb.build_systems({"ANTHROPIC_API_KEY": "k"})[:3]:
            expected, worst = rb.estimate_call(system, task)
            self.assertGreater(worst, expected)
        estimate = rb.estimate_run(rb.build_systems({}), rb.load_tasks())
        self.assertGreater(estimate["total_worst_usd"], estimate["total_expected_usd"])

    def test_hard_stop_reserves_the_worst_case(self):
        tasks = [t for t in rb.load_tasks() if t["smoke"]]
        calls = []

        async def caller(system, task):
            calls.append((system.name, task["id"]))
            return {"first": {"raw": SECURE, "truncated": False, "usage": {"input_tokens": 1000, "output_tokens": 1000}},
                    "final_raw": SECURE, "final_files": None, "final_truncated": False,
                    "usage": {"input_tokens": 1000, "output_tokens": 1000}, "retried": False, "error": None}

        with tempfile.TemporaryDirectory() as out:
            results, spent, stop = run(rb.run_tasks(fake_systems(), tasks, Path(out), max_usd=0.5, caller=caller))
        # Standard's worst case fits; raw Claude's 64k-token worst case does not.
        self.assertEqual(calls, [("rpforge-standard", tasks[0]["id"])])
        self.assertIn("would exceed", stop)
        self.assertLess(spent, 0.5)


class ScoringTest(unittest.TestCase):
    def test_wrong_framework_is_not_a_pass(self):
        score = run(rb.score_output(SECURE, "QBCore", "p", False))
        self.assertIn("framework-wrong-export", score["rules"])
        self.assertFalse(score["pass"])

    def test_scores(self):
        good = run(rb.score_output(SECURE, "ESX", "p", False))
        self.assertTrue(good["works"] and good["pass"])
        bad = run(rb.score_output(INSECURE, "ESX", "p", False))
        self.assertTrue(bad["works"])
        self.assertFalse(bad["pass"])
        self.assertIn("client-trusted-value", bad["rules"])
        broken = run(rb.score_output(BROKEN, "ESX", "p", False))
        self.assertFalse(broken["works"])
        self.assertEqual(broken["compile_errors"], 1)
        cut = run(rb.score_output(SECURE, "ESX", "p", True))
        self.assertFalse(cut["works"])

    def test_report_shows_where_rpforge_loses(self):
        # The canned outputs are ESX resources, so use ESX tasks (on a QBCore
        # task they are rightly flagged as the wrong framework).
        tasks = [t for t in rb.load_tasks() if t["framework"] == "ESX"][:2]

        async def caller(system, task):
            first = INSECURE if system.kind == "rpforge" else SECURE
            final = INSECURE if system.kind == "rpforge" else SECURE
            usage = {"input_tokens": 2000, "output_tokens": 3000}
            return {"first": {"raw": first, "truncated": False, "usage": usage}, "final_raw": final,
                    "final_files": None, "final_truncated": False, "usage": usage,
                    "retried": system.kind == "rpforge", "error": None}

        systems = fake_systems()
        with tempfile.TemporaryDirectory() as out:
            results, spent, stop = run(rb.run_tasks(systems, tasks, Path(out), max_usd=100, caller=caller))
            self.assertTrue((Path(out) / "raw" / tasks[0]["id"] / "claude-raw.first.txt").exists())
        self.assertIsNone(stop)
        summary = rb.summarize(systems, results)
        self.assertEqual(summary["claude-raw"]["pass_rate_after_retry"], 1.0)
        self.assertEqual(summary["rpforge-standard"]["pass_rate_after_retry"], 0.0)
        self.assertIsNotNone(summary["claude-raw"]["cost_eur_per_working_script"])
        estimate = rb.estimate_run(systems, rb.load_tasks())
        estimate["measured"] = rb.measured_estimate(systems, results, rb.load_tasks())
        meta = {"date": "d", "mode": "test", "git_commit": "c", "tasks_file": "t", "usd_to_eur": 0.86,
                "max_usd": 100, "lint_tools": ["x"], "boot": "skipped", "spent_usd": spent,
                "spent_eur": spent * 0.86, "hard_stop": None}
        report = rb.render_report(meta, systems, tasks, results, summary, estimate, [])
        self.assertIn("From this run's real spend", report)
        self.assertIn("| System | Model | Request settings | Status |", report)
        # The headline table: best pass@1 first, RPForge rows in bold, smoke caveat.
        self.assertIn("| Model | Tasks solved | Pass@1 | Estimated cost for 35 tasks |", report)
        raw_row = report.index("| Claude Opus 5.6 (raw) | 2/2 | 100.0% | $")
        basic_row = report.index("| **RPForge Basic** | **0/2** | **0.0%** | **$")
        self.assertLess(raw_row, basic_row)
        self.assertIn("too few tasks to rank the systems", report)
        self.assertIn("no effort parameter (API default)", report)
        self.assertIn("## Where RPForge loses", report)
        self.assertIn("passed while RPForge did not", report)
        self.assertIn(tasks[0]["id"], report)
        self.assertIn("Home-field bias", report)

    def test_report_without_any_run_makes_no_claims(self):
        systems = rb.build_systems({})
        tasks = [t for t in rb.load_tasks() if t["smoke"]]
        meta = {"date": "d", "mode": "smoke", "git_commit": "c", "tasks_file": "t", "usd_to_eur": 0.86,
                "max_usd": 15, "lint_tools": ["x"], "boot": "skipped"}
        report = rb.render_report(meta, systems, tasks, [], rb.summarize(systems, []),
                                  rb.estimate_run(systems, rb.load_tasks()), [])
        self.assertIn("No system was run", report)
        self.assertIn("ANTHROPIC_API_KEY not set", report)
        self.assertNotIn("| System | Tasks | First-try pass", report)


class ErrorsAndMeasuredCostTest(unittest.TestCase):
    def test_api_error_on_the_retry_keeps_the_first_response_and_its_cost(self):
        system = {s.name: s for s in rb.build_systems({"ANTHROPIC_API_KEY": "k"})}["rpforge-standard"]
        task = [t for t in rb.load_tasks() if t["framework"] == "ESX"][0]
        usage = {"input_tokens": 3000, "output_tokens": 4000}

        async def first_call(messages, model=None, **kwargs):
            return INSECURE, False, dict(usage)

        async def retry_fails(*args, **kwargs):
            raise RuntimeError("overloaded_error")

        with mock.patch.object(rb.ai_generator, "_claude_complete", first_call), \
                mock.patch.object(rb.ai_generator, "_finish_script", retry_fails), \
                tempfile.TemporaryDirectory() as out:
            record = run(rb.run_one(system, task, Path(out)))
            saved = (Path(out) / "raw" / task["id"] / "rpforge-standard.first.txt").read_text(encoding="utf-8")
        self.assertEqual(record["status"], "error")
        self.assertIn("overloaded_error", record["error"])
        self.assertEqual(saved, INSECURE)
        self.assertGreater(record["cost_usd"], 0)
        self.assertEqual(record["cost_usd"], round(rb.usage_cost_usd(system, usage), 4))

    def test_a_refused_first_call_is_a_failed_task_not_an_api_error(self):
        # Since fb00d15 _claude_complete raises UnusableOutputError on a
        # refusal. Raw Claude's refusal is scored as a task it failed; RPForge's
        # was recorded as an API error and left out of its pass@1.
        system = {s.name: s for s in rb.build_systems({"ANTHROPIC_API_KEY": "k"})}["rpforge-standard"]
        task = [t for t in rb.load_tasks() if t["framework"] == "ESX"][0]
        usage = {"input_tokens": 3000, "output_tokens": 40}

        async def refused(messages, model=None, **kwargs):
            raise rb.ai_generator.UnusableOutputError(
                "the model declined to write this. Describe what you need differently and try again",
                usage=dict(usage), model=model)

        with mock.patch.object(rb.ai_generator, "_claude_complete", refused), \
                tempfile.TemporaryDirectory() as out:
            record = run(rb.run_one(system, task, Path(out)))
        self.assertEqual(record["status"], "ok")
        self.assertFalse(record["delivered"])
        self.assertFalse(record["first"]["pass"])
        self.assertFalse(record["final"]["pass"])
        self.assertIn("declined", record["error"])
        self.assertEqual(record["cost_usd"], round(rb.usage_cost_usd(system, usage), 4))
        rows = rb.headline_rows([system], [record], {})
        self.assertEqual([(r["solved"], r["n"], r["api_errors"]) for r in rows], [(0, 1, 0)])

    def test_errors_are_listed_and_their_spend_counted(self):
        tasks = [t for t in rb.load_tasks() if t["framework"] == "ESX"][:1]

        async def caller(system, task):
            if system.kind == "anthropic":
                raise RuntimeError("overloaded_error")
            usage = {"input_tokens": 2000, "output_tokens": 3000}
            return {"first": {"raw": SECURE, "truncated": False, "usage": usage}, "final_raw": SECURE,
                    "final_files": None, "final_truncated": False, "usage": usage, "retried": False,
                    "error": None}

        systems = fake_systems()
        with tempfile.TemporaryDirectory() as out:
            results, spent, stop = run(rb.run_tasks(systems, tasks, Path(out), max_usd=100, caller=caller))
        summary = rb.summarize(systems, results)
        self.assertEqual(summary["claude-raw"], {"label": systems[-1].label, "ran": 0, "api_errors": 1})
        meta = {"date": "d", "mode": "test", "git_commit": "c", "tasks_file": "t", "usd_to_eur": 0.86,
                "max_usd": 100, "lint_tools": ["x"], "boot": "skipped", "spent_usd": spent,
                "spent_eur": spent * 0.86, "hard_stop": None}
        report = rb.render_report(meta, systems, tasks, results, summary, rb.estimate_run(systems, rb.load_tasks()), [])
        self.assertIn("API errors (excluded from the rates above", report)
        self.assertIn("API error on all 1 attempted task(s)", report)
        self.assertIn(f"Spent: ${spent:.2f}", report)

    def test_measured_estimate_scales_real_spend_by_difficulty(self):
        systems = fake_systems()
        tasks = rb.load_tasks()
        one_per_difficulty = {}
        for t in tasks:
            one_per_difficulty.setdefault(t["difficulty"], t)
        cost = {"easy": 0.1, "medium": 0.2, "hard": 0.4}
        results = [{"system": "claude-raw", "task": t["id"], "status": "ok", "cost_usd": cost[d]}
                   for d, t in one_per_difficulty.items()]
        # An API error is not a measurement.
        results.append({"system": "rpforge-standard", "task": one_per_difficulty["easy"]["id"],
                        "status": "error", "cost_usd": 9.0})
        measured = rb.measured_estimate(systems, results, tasks)
        self.assertEqual([r["system"] for r in measured["rows"]], ["claude-raw"])
        # 10 easy, 10 medium and 15 hard tasks since 2026-11-10
        self.assertAlmostEqual(measured["rows"][0]["full_run_usd"], 10 * 0.1 + 10 * 0.2 + 15 * 0.4)
        self.assertEqual(measured["rows"][0]["tasks_on_assumption"], 0)
        self.assertIsNone(rb.measured_estimate(systems, [], tasks))

    def test_budget_advice_includes_the_largest_reservation(self):
        estimate = rb.estimate_run(fake_systems(), rb.load_tasks())
        self.assertGreater(estimate["largest_call_worst_usd"], 0)
        meta = {"date": "d", "mode": "smoke", "git_commit": "c", "tasks_file": "t", "usd_to_eur": 0.86,
                "max_usd": 1, "lint_tools": ["x"], "boot": "skipped"}
        report = rb.render_report(meta, fake_systems(), [], [], rb.summarize(fake_systems(), []), estimate, [])
        self.assertIn("the largest single-call reservation", report)


class HeadlineAndRenderTest(unittest.TestCase):
    def test_model_display_names(self):
        self.assertEqual(rb._model_display("claude-opus-5-5"), "Claude Opus 5.5")
        self.assertEqual(rb._model_display("claude-opus-5"), "Claude Opus 5")
        self.assertEqual(rb._model_display("claude-haiku-4-5-20251001"), "Claude Haiku 4.5")
        labels = {s.name: s.label for s in rb.build_systems({})}
        self.assertEqual(labels["rpforge-standard"], "RPForge Basic")
        self.assertEqual(labels["rpforge-2.0"], "RPForge 2.0")

    def test_render_rebuilds_the_report_of_a_finished_run(self):
        tasks = [t for t in rb.load_tasks() if t["framework"] == "ESX"][:2]

        async def caller(system, task):
            usage = {"input_tokens": 2000, "output_tokens": 3000}
            return {"first": {"raw": SECURE, "truncated": False, "usage": usage}, "final_raw": SECURE,
                    "final_files": None, "final_truncated": False, "usage": usage, "retried": False,
                    "error": None}

        systems = fake_systems()
        with tempfile.TemporaryDirectory() as out:
            out = Path(out)
            results, spent, stop = run(rb.run_tasks(systems, tasks, out, max_usd=100, caller=caller))
            stored = [s.describe() for s in systems]
            stored[0]["label"] = "RPForge Standard"     # a run made before the rename
            meta = {"date": "d", "mode": "smoke (2 tasks)", "git_commit": "abc1234", "tasks_file": "t",
                    "task_ids": [t["id"] for t in tasks], "max_usd": 15, "spent_usd": spent,
                    "spent_eur": spent * 0.86, "usd_to_eur": 0.86, "hard_stop": None, "lint_tools": ["x"],
                    "boot": "skipped", "prompt_hashes": {}}
            (out / "scores.json").write_text(json.dumps({"meta": meta, "systems": stored, "results": results,
                                                         "summary": {}, "estimate_full_run": {},
                                                         "scorer_self_check": []}), encoding="utf-8")
            self.assertEqual(rb.render_existing(out), 0)
            report = (out / "report.md").read_text(encoding="utf-8")
            scores = json.loads((out / "scores.json").read_text(encoding="utf-8"))
        self.assertIn("## Headline", report)
        self.assertIn("**RPForge Basic**", report)
        self.assertNotIn("RPForge Standard", report)
        self.assertIn("Commit `abc1234` · report re-rendered by", report)
        self.assertEqual(scores["systems"][0]["label"], "RPForge Basic")
        self.assertEqual(scores["results"], results)                 # results are never rewritten
        self.assertEqual(scores["summary"]["claude-raw"]["ran"], 2)


class RescoreTest(unittest.TestCase):
    def test_rescore_updates_verdicts_from_saved_outputs(self):
        tasks = [t for t in rb.load_tasks() if t["framework"] == "ESX"][:1]
        usage = {"input_tokens": 2000, "output_tokens": 3000}

        async def caller(system, task):
            if system.kind == "rpforge":   # RPForge refused to deliver it (e.g. its validator)
                return {"first": {"raw": SECURE, "truncated": False, "usage": usage}, "final_raw": None,
                        "final_files": None, "final_truncated": False, "usage": usage, "retried": True,
                        "error": "failed validation after the correction attempt"}
            return {"first": {"raw": SECURE, "truncated": False, "usage": usage}, "final_raw": SECURE,
                    "final_files": None, "final_truncated": False, "usage": usage, "retried": False,
                    "error": None}

        systems = fake_systems()
        with tempfile.TemporaryDirectory() as out:
            out = Path(out)
            results, spent, _ = run(rb.run_tasks(systems, tasks, out, max_usd=100, caller=caller))
            raw_before = next(r for r in results if r["system"] == "claude-raw")
            # As an older scorer with a false positive would have scored it.
            for key in ("first", "final"):
                raw_before[key] = dict(raw_before[key], works=False, critical_high=2, **{"pass": False})
            meta = {"date": "d", "mode": "smoke (1 tasks)", "git_commit": "abc1234", "tasks_file": "t",
                    "task_ids": [t["id"] for t in tasks], "max_usd": 15, "spent_usd": spent,
                    "spent_eur": spent * 0.86, "usd_to_eur": 0.86, "hard_stop": None, "lint_tools": ["x"],
                    "boot": "skipped", "prompt_hashes": {}}
            (out / "scores.json").write_text(json.dumps({
                "meta": meta, "systems": [s.describe() for s in systems], "results": results, "summary": {},
                "estimate_full_run": {}, "scorer_self_check": []}), encoding="utf-8")
            self.assertEqual(run(rb.rescore_existing(out, "a false positive was fixed")), 0)
            scores = json.loads((out / "scores.json").read_text(encoding="utf-8"))
            report = (out / "report.md").read_text(encoding="utf-8")
        raw_after = next(r for r in scores["results"] if r["system"] == "claude-raw")
        self.assertTrue(raw_after["final"]["pass"])
        self.assertEqual(raw_after["cost_usd"], raw_before["cost_usd"])     # the run's spend is kept
        rp_after = next(r for r in scores["results"] if r["system"] == "rpforge-standard")
        self.assertTrue(rp_after["first"]["pass"])
        self.assertFalse(rp_after["final"]["works"])    # never delivered: stays a failure
        self.assertEqual(scores["meta"]["rescored"]["changed"], [
            {"task": tasks[0]["id"], "system": "claude-raw", "first": ["fails", "pass"],
             "delivered": ["fails", "pass"], "critical_high": [2, 0]}])
        self.assertIn("## Re-scored after the run", report)
        self.assertIn("a false positive was fixed", report)
        # The loss names why RPForge delivered nothing.
        self.assertIn("RPForge Basic delivered nothing: failed validation after the correction attempt", report)

    def test_rescore_requires_a_note(self):
        with self.assertRaises(SystemExit):
            run(rb.main_async(rb.parse_args(["--rescore", "somewhere"])))


class AdapterTest(unittest.TestCase):
    def test_openai_compatible_request_and_parse(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["auth"] = request.headers["authorization"]
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={
                "choices": [{"message": {"content": SECURE}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 900}})

        system = {x.name: x for x in rb.build_systems({
            "OPENAI_API_KEY": "sk-test", "BENCH_OPENAI_MODEL": "some-model",
            "BENCH_OPENAI_USD_PER_MTOK_IN": "1", "BENCH_OPENAI_USD_PER_MTOK_OUT": "4"})}["openai-raw"]
        text, truncated, usage = run(rb._call_openai_compatible(system, "PROMPT", transport=httpx.MockTransport(handler)))
        self.assertEqual(seen["url"], "https://api.openai.com/v1/chat/completions")
        self.assertEqual(seen["auth"], "Bearer sk-test")
        self.assertEqual(seen["body"]["messages"], [{"role": "user", "content": "PROMPT"}])
        self.assertIn("max_completion_tokens", seen["body"])
        self.assertEqual((text, truncated), (SECURE, False))
        self.assertEqual(usage, {"input_tokens": 120, "output_tokens": 900})
        self.assertAlmostEqual(rb.usage_cost_usd(system, usage), (120 * 1 + 900 * 4) / 1_000_000)


if __name__ == "__main__":
    unittest.main()
