"""Tests for the generation verification pipeline (verify_pipeline, lua_lint,
fxserver_boot) and its wiring into ScriptForge's single correction retry.

Covers the money/charging contract:
  * critical/high findings ride the ONE existing retry — never a second call;
  * findings never block delivery (the better-scoring output is delivered);
  * Lua that does not compile is a validation error: retried, and still
    failing means UnusableOutputError (not delivered, not charged);
  * truncated output never retries;
  * the report reaches the result, the README and the chat message.

Run directly:  python3 tests/test_verify_pipeline.py
"""
import asyncio
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import ai_generator  # noqa: E402
import fxserver_boot  # noqa: E402
import js_ast  # noqa: E402
import lua_lint  # noqa: E402
import verify_pipeline  # noqa: E402
from readme_generator import build_readme  # noqa: E402

MANIFEST = ("-- === fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\n"
            "shared_scripts { '@ox_lib/init.lua', 'config.lua' }\n"
            "server_scripts { 'server.lua' }\nclient_scripts { 'client.lua' }\n"
            "dependencies { 'qb-core', 'ox_lib' }\n")
CONFIG = "-- === config.lua ===\nConfig = { Pay = 50, Spot = vector3(1.0, 2.0, 3.0) }\n"
CLIENT = "-- === client.lua ===\nRegisterCommand('done', function() TriggerServerEvent('job:done') end, false)\n"

INSECURE = MANIFEST + CONFIG + CLIENT + """-- === server.lua ===
local QBCore = exports['qb-core']:GetCoreObject()
RegisterNetEvent('job:done', function(amount)
    local Player = QBCore.Functions.GetPlayer(source)
    if not Player then return end
    Player.Functions.AddMoney('cash', amount, 'job')
end)
"""
SECURE = MANIFEST + CONFIG + CLIENT + """-- === server.lua ===
local QBCore = exports['qb-core']:GetCoreObject()
local last = {}
RegisterNetEvent('job:done', function()
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    local cid = Player.PlayerData.citizenid
    if last[cid] and GetGameTimer() - last[cid] < 60000 then return end
    if #(GetEntityCoords(GetPlayerPed(src)) - Config.Spot) > 5.0 then return end
    last[cid] = GetGameTimer()
    Player.Functions.AddMoney('cash', Config.Pay, 'job')
end)
"""
BROKEN = SECURE.replace("if not Player then return end\n    local cid", "if Player != nil then return end\n    local cid")

# A focused menu whose page ignores the 'open' message (the /hudsettings bug).
NUI_MENU = """-- === fxmanifest.lua ===
fx_version 'cerulean'
game 'gta5'
ui_page 'html/index.html'
client_scripts { 'client.lua' }
files { 'html/index.html', 'html/script.js' }
-- === client.lua ===
RegisterCommand('menu', function()
    SetNuiFocus(true, true)
    SendNUIMessage({ type = 'open' })
end, false)
RegisterNUICallback('close', function(_, cb)
    SetNuiFocus(false, false)
    cb({})
end)
-- === html/index.html ===
<!DOCTYPE html><html><body><div id="menu" hidden></div><script src="script.js"></script></body></html>
-- === html/script.js ===
'use strict';
window.addEventListener('message', (e) => {
    switch (e.data.type) {
        case 'open':
%s            break;
    }
});
document.addEventListener('keyup', (e) => {
    if (e.key === 'Escape') fetch(`https://${GetParentResourceName()}/close`, { method: 'POST' });
});
"""
# A native nobody has (generated/rpf_bankheist's own line) and one that only the client has.
NO_NATIVE = SECURE.replace("TriggerServerEvent('job:done')", "SetTextProminent(true) TriggerServerEvent('job:done')")
WRONG_SIDE = SECURE.replace("GetPlayerPed(src)", "PlayerPedId()")
NUI_IGNORED = NUI_MENU % ""
NUI_FIXED = NUI_MENU % "            document.getElementById('menu').hidden = false;\n"


def run(coro):
    # A private loop: other suites call asyncio.run(), which leaves no current
    # loop behind, so get_event_loop() would fail when suites share a process.
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def files_of(raw):
    return ai_generator.parse_script_output(raw)[0]


class StaticReportTest(unittest.TestCase):
    def test_secure_resource_passes_every_stage(self):
        report = verify_pipeline.static_report(files_of(SECURE), "QBCore", [], "job")
        stages = {s["id"]: s["status"] for s in report["stages"]}
        self.assertEqual(stages, {"validation": "passed", "lint": "passed",
                                  "security": "passed", "nui": "skipped", "manifest": "passed"})
        self.assertEqual(verify_pipeline.retry_findings(report), [])
        self.assertEqual(verify_pipeline.blocking_errors(report), [])

    def test_insecure_resource_fails_security_and_feeds_retry(self):
        report = verify_pipeline.static_report(files_of(INSECURE), "QBCore", [], "job")
        stages = {s["id"]: s["status"] for s in report["stages"]}
        self.assertEqual(stages["security"], "failed")
        lines = verify_pipeline.correction_lines(report)
        self.assertTrue(any("client-trusted-value" in line and "server.lua line" in line for line in lines))

    def test_compile_error_is_blocking(self):
        report = verify_pipeline.static_report(files_of(BROKEN), "QBCore", [], "job")
        blocking = verify_pipeline.blocking_errors(report)
        self.assertEqual(len(blocking), 1)
        self.assertIn("server.lua line", blocking[0])
        self.assertNotIn("lua-syntax-error", [f["rule"] for f in verify_pipeline.retry_findings(report)])

    def test_snippet_the_manifest_never_loads_does_not_block(self):
        # An items snippet meant for ox_inventory/data/items.lua: bare table
        # entries, so it does not compile on its own — and nothing runs it.
        snippet = ("-- === install/items.lua ===\n['venison'] = {\n    label = 'Venison',\n"
                   "    weight = 500,\n},\n")
        report = verify_pipeline.static_report(files_of(SECURE + snippet), "QBCore", [], "job")
        self.assertEqual(verify_pipeline.blocking_errors(report), [])
        found = [(f["rule"], f["severity"], f["file"]) for f in report["findings"] if f["stage"] == "lint"]
        self.assertIn(("lua-syntax-unloaded", "low", "install/items.lua"), found)
        self.assertNotIn("lua-syntax-error", [f["rule"] for f in report["findings"]])

    def test_compile_errors_in_files_that_may_run_stay_blocking(self):
        snippet = "-- === install/items.lua ===\n['venison'] = { label = 'Venison' },\n"
        cases = {
            # matched by a manifest glob
            "glob": SECURE.replace("server_scripts { 'server.lua' }", "server_scripts { 'server.lua', 'install/*.lua' }")
                    + snippet,
            # a script loads code by path, so the file may run
            "require": SECURE.replace("local last = {}", "local items = lib.require('install.items')\nlocal last = {}")
                       + snippet,
            # no manifest at all: nothing to judge by
            "no manifest": (CONFIG + CLIENT + SECURE.split("-- === server.lua ===")[1].join(["-- === server.lua ===", ""])
                            + snippet),
        }
        for name, raw in cases.items():
            report = verify_pipeline.static_report(files_of(raw), "QBCore", [], "job")
            self.assertEqual(len(verify_pipeline.blocking_errors(report)), 1, name)

    def test_analyser_exception_never_escapes(self):
        """analyzer-exceptions-escape-verify: a crash inside the rule analysers
        skips their stages with a note instead of failing the generation."""
        with mock.patch.object(verify_pipeline.security_scan, "analyse", side_effect=RecursionError("deep")):
            with self.assertLogs("verify_pipeline", level="ERROR"):
                report = verify_pipeline.static_report(files_of(INSECURE), "QBCore", [], "job")
        stages = {s["id"]: (s["status"], s["note"]) for s in report["stages"]}
        for sid in ("security", "nui", "manifest"):
            self.assertEqual(stages[sid], ("skipped", "not analysed (internal analyser error)"))
        self.assertEqual(stages["lint"][0], "passed")
        self.assertEqual(verify_pipeline.retry_findings(report), [])
        with mock.patch.object(verify_pipeline.security_scan, "_nui_wiring", side_effect=ValueError("bug")):
            with self.assertLogs("security_scan", level="ERROR"):
                report = verify_pipeline.static_report(files_of(INSECURE), "QBCore", [], "job")
        stages = {s["id"]: (s["status"], s["note"]) for s in report["stages"]}
        self.assertEqual(stages["security"][0], "failed")       # the other rules still ran
        self.assertEqual(stages["nui"], ("skipped", "not analysed (internal analyser error)"))

    def test_lone_surrogates_do_not_crash(self):
        ui = ("-- === fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\nui_page 'html/index.html'\n"
              "client_script 'client.lua'\n-- === client.lua ===\nlocal a = '\ud800'\n"
              "RegisterCommand('o', function() SendNUIMessage({ type = 'open' }) end)\n"
              "-- === html/index.html ===\n<p>\udcff</p><script>var b = '\ud800';</script>"
              "<script src=\"script.js\"></script>\n-- === html/script.js ===\nvar c = '\ud800';\n"
              "window.addEventListener('message', (e) => { if (e.data.type === 'open') document.body.hidden = false; });\n")
        report = verify_pipeline.static_report(files_of(ui), "Standalone", [], "x")
        self.assertNotIn("internal analyser error", " ".join(s["note"] for s in report["stages"]))

    def test_one_rule_cannot_fill_the_retry_list(self):
        def f(rule, sev, i):
            return {"rule": rule, "severity": sev, "file": "a", "line": i, "message": "m", "fix": "x"}
        report = {"findings": [f("client-trusted-value", "critical", 1)]
                  + [f("nui-undeclared-identifier", "high", i) for i in range(20)]
                  + [f("reward-no-distance-or-cooldown", "high", 99), f("nui-focus-trap", "high", 98)]}
        picked = verify_pipeline.retry_findings(report)
        self.assertEqual(len(picked), verify_pipeline.MAX_RETRY_FINDINGS)
        self.assertEqual(picked[0]["rule"], "client-trusted-value")
        self.assertIn("reward-no-distance-or-cooldown", [p["rule"] for p in picked])
        self.assertIn("nui-focus-trap", [p["rule"] for p in picked])

    def test_finalize_counts_and_caps(self):
        report = verify_pipeline.static_report(files_of(INSECURE), "QBCore", [], "job")
        report = verify_pipeline.add_boot(report, {"status": "skipped", "note": "off", "findings": []})
        final = verify_pipeline.finalize(report)
        self.assertEqual(final["counts"]["critical"], 1)
        self.assertEqual(final["stages"][-1], {"id": "boot", "label": "FXServer boot",
                                                "status": "skipped", "note": "off"})
        self.assertFalse(final["retried"])

    def test_verify_runs_boot_stage_off_by_default(self):
        with mock.patch.dict(os.environ, {"RPFORGE_FXSERVER_BOOT": ""}):
            report = run(verify_pipeline.verify(files_of(SECURE), "QBCore", [], "job"))
        boot = [s for s in report["stages"] if s["id"] == "boot"][0]
        self.assertEqual(boot["status"], "skipped")
        self.assertEqual(boot["note"], "not enabled on this server")


class RetryLoopTest(unittest.TestCase):
    """_complete_validated with the model mocked."""

    def test_clean_output_is_not_retried(self):
        with mock.patch.object(ai_generator, "_claude_complete") as m:
            out = run(ai_generator._complete_validated([{"role": "user", "content": "x"}], SECURE, False, {},
                                                       framework="QBCore", description="job"))
        m.assert_not_called()
        self.assertFalse(out["verification"]["retried"])
        self.assertEqual(out["verification"]["counts"]["critical"], 0)

    def test_security_finding_rides_the_single_retry(self):
        calls = []

        async def fake(messages, model=None, **_):
            calls.append(messages)
            return SECURE, False, {"output_tokens": 7}

        with mock.patch.object(ai_generator, "_claude_complete", side_effect=fake):
            out = run(ai_generator._complete_validated([{"role": "user", "content": "x"}], INSECURE, False,
                                                       {"output_tokens": 5}, framework="QBCore", description="job"))
        self.assertEqual(len(calls), 1)
        correction = calls[0][-1]["content"]
        self.assertIn("automated security review", correction)
        self.assertIn("client-trusted-value", correction)
        self.assertNotIn("failed automated validation", correction)
        self.assertEqual(out["raw"], SECURE)
        self.assertTrue(out["verification"]["retried"])
        self.assertEqual(out["verification"]["first_attempt"]["counts"]["critical"], 1)
        self.assertEqual(out["verification"]["counts"]["critical"], 0)
        self.assertEqual(out["usage"]["output_tokens"], 12)

    @unittest.skipUnless(js_ast.available(), "tree-sitter not installed")
    def test_nui_wiring_finding_rides_the_single_retry(self):
        report = verify_pipeline.static_report(files_of(NUI_IGNORED), "Standalone", [], "menu")
        self.assertEqual({s["id"]: s["status"] for s in report["stages"]}["nui"], "failed")
        calls = []

        async def fake(messages, model=None, **_):
            calls.append(messages)
            return NUI_FIXED, False, {}

        with mock.patch.object(ai_generator, "_claude_complete", side_effect=fake):
            out = run(ai_generator._complete_validated([{"role": "user", "content": "x"}], NUI_IGNORED, False, {},
                                                       framework="Standalone", description="menu"))
        self.assertEqual(len(calls), 1)                 # the one existing retry, never a second
        correction = calls[0][-1]["content"]
        self.assertIn("automated security review and NUI wiring check", correction)
        self.assertIn("nui-message-unhandled", correction)
        self.assertEqual(out["raw"], NUI_FIXED)
        self.assertTrue(out["verification"]["retried"])
        stages = {s["id"]: s["status"] for s in out["verification"]["stages"]}
        self.assertEqual(stages["nui"], "passed")

    def test_a_native_that_is_not_there_rides_the_single_retry(self):
        for raw, rule, name in ((NO_NATIVE, "native-unknown", "SetTextProminent"),
                                (WRONG_SIDE, "native-wrong-side", "PlayerPedId")):
            with self.subTest(rule):
                report = verify_pipeline.static_report(files_of(raw), "QBCore", [], "job")
                self.assertEqual([(f["rule"], f["severity"]) for f in report["findings"]], [(rule, "high")])
                self.assertEqual({s["id"]: s["status"] for s in report["stages"]}["manifest"], "failed")
                self.assertEqual(verify_pipeline.blocking_errors(report), [])
                fixed = mock.AsyncMock(return_value=(SECURE, False, {}))
                with mock.patch.object(ai_generator, "_claude_complete", fixed):
                    out = run(ai_generator._complete_validated([{"role": "user", "content": "x"}], raw, False, {},
                                                               framework="QBCore", description="job"))
                self.assertEqual(fixed.call_count, 1)
                self.assertIn(f"`{name}`", fixed.call_args.args[0][-1]["content"])
                self.assertEqual(out["raw"], SECURE)
                # Still there after the retry: delivered with its report, and never asked for again.
                same = mock.AsyncMock(return_value=(raw, False, {}))
                with mock.patch.object(ai_generator, "_claude_complete", same):
                    out = run(ai_generator._complete_validated([{"role": "user", "content": "x"}], raw, False, {},
                                                               framework="QBCore", description="job"))
                self.assertEqual(same.call_count, 1)
                self.assertTrue(out["validated"])
                self.assertEqual(out["verification"]["counts"]["high"], 1)

    def test_retry_gets_the_rest_of_the_output_budget(self):
        seen = {}

        async def fake(messages, model=None, max_tokens=None):
            seen["max_tokens"] = max_tokens
            return SECURE, False, {"output_tokens": 7}

        with mock.patch.object(ai_generator, "_claude_complete", side_effect=fake):
            run(ai_generator._complete_validated([{"role": "user", "content": "x"}], INSECURE, False,
                                                 {"output_tokens": 30000}, framework="QBCore", description="job",
                                                 model="claude-opus-5-6"))
        self.assertEqual(seen["max_tokens"], 128000 - 30000)

    def test_no_retry_when_the_first_call_used_over_half_the_budget(self):
        # A finding alone never blocks delivery: the first draft ships with its report.
        with mock.patch.object(ai_generator, "_claude_complete") as m:
            out = run(ai_generator._complete_validated([{"role": "user", "content": "x"}], INSECURE, False,
                                                       {"output_tokens": 70000}, framework="QBCore",
                                                       description="job", model="claude-opus-5-6"))
        m.assert_not_called()
        self.assertFalse(out["verification"]["retried"])
        self.assertEqual(out["verification"]["counts"]["critical"], 1)
        # Lua that does not compile still fails uncharged, as after a failed retry.
        with mock.patch.object(ai_generator, "_claude_complete") as m, \
                self.assertRaises(ai_generator.UnusableOutputError):
            run(ai_generator._complete_validated([{"role": "user", "content": "x"}], BROKEN, False,
                                                 {"output_tokens": 70000}, framework="QBCore",
                                                 description="job", model="claude-opus-5-6"))
        m.assert_not_called()

    def test_paste_in_snippet_is_delivered_without_a_retry(self):
        # A resource whose install/ snippet does not compile on its own but is
        # never loaded must not cost a correction retry or be refused.
        snippet = "-- === install/items.lua ===\n['venison'] = { label = 'Venison', weight = 500 },\n"
        with mock.patch.object(ai_generator, "_claude_complete") as m:
            out = run(ai_generator._complete_validated([{"role": "user", "content": "x"}], SECURE + snippet, False,
                                                       {"output_tokens": 5}, framework="QBCore", description="job"))
        m.assert_not_called()
        self.assertIn("install/items.lua", [f["name"] for f in out["files"]])
        self.assertFalse(out["verification"]["retried"])
        self.assertEqual(out["verification"]["counts"]["high"], 0)

    def test_findings_that_survive_the_retry_still_deliver(self):
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(return_value=(INSECURE, False, {}))) as m:
            out = run(ai_generator._complete_validated([{"role": "user", "content": "x"}], INSECURE, False, {},
                                                       framework="QBCore", description="job"))
        self.assertEqual(m.call_count, 1)          # never a second retry
        self.assertTrue(out["validated"])          # findings are not validation errors
        self.assertEqual(out["verification"]["counts"]["critical"], 1)

    def test_worse_retry_is_discarded(self):
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(return_value=(BROKEN, False, {}))):
            out = run(ai_generator._complete_validated([{"role": "user", "content": "x"}], INSECURE, False, {},
                                                       framework="QBCore", description="job"))
        self.assertEqual(out["raw"], INSECURE)     # the compile error would have been worse

    def test_truncated_retry_never_replaces_a_deliverable_first_draft(self):
        # The retry looks clean but hit the output ceiling (stop_reason=max_tokens):
        # it scores better on findings, yet cannot be delivered.
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(return_value=(SECURE, True, {}))):
            out = run(ai_generator._complete_validated([{"role": "user", "content": "x"}], INSECURE, False, {},
                                                       framework="QBCore", description="job"))
        self.assertEqual(out["raw"], INSECURE)
        self.assertFalse(out["truncated"])

    def test_compile_error_retries_then_fails_uncharged(self):
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(return_value=(BROKEN, False, {"output_tokens": 3}))) as m:
            with self.assertRaises(ai_generator.UnusableOutputError) as caught:
                run(ai_generator._complete_validated([{"role": "user", "content": "x"}], BROKEN, False,
                                                     {"output_tokens": 2}, framework="QBCore", description="job"))
        self.assertEqual(m.call_count, 1)
        self.assertIn("compile error", str(caught.exception))
        self.assertEqual(caught.exception.usage["output_tokens"], 5)

    def test_a_retry_call_that_fails_keeps_a_deliverable_first_draft(self):
        # The first draft only had findings: an API error on the correction call
        # used to fail (and refund) a build that could have been delivered.
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(side_effect=RuntimeError("overloaded"))) as m:
            with self.assertLogs("ai_generator", level="ERROR"):
                out = run(ai_generator._complete_validated([{"role": "user", "content": "x"}], INSECURE, False,
                                                           {"output_tokens": 2}, framework="QBCore",
                                                           description="job"))
        self.assertEqual(m.call_count, 1)
        self.assertEqual(out["raw"], INSECURE)
        self.assertFalse(out["verification"]["retried"])
        self.assertEqual(out["usage"]["output_tokens"], 2)

    def test_a_retry_call_that_fails_on_broken_code_is_refused_with_the_first_usage(self):
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(side_effect=RuntimeError("overloaded"))):
            with self.assertLogs("ai_generator", level="ERROR"):
                with self.assertRaises(ai_generator.UnusableOutputError) as caught:
                    run(ai_generator._complete_validated([{"role": "user", "content": "x"}], BROKEN, False,
                                                         {"output_tokens": 2}, framework="QBCore", description="job"))
        self.assertEqual(caught.exception.usage["output_tokens"], 2)

    def test_compile_error_fixed_by_retry_delivers(self):
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(return_value=(SECURE, False, {}))):
            out = run(ai_generator._complete_validated([{"role": "user", "content": "x"}], BROKEN, False, {},
                                                       framework="QBCore", description="job"))
        self.assertEqual(out["raw"], SECURE)

    def test_truncated_output_never_retries_for_findings(self):
        with mock.patch.object(ai_generator, "_claude_complete") as m:
            out = run(ai_generator._complete_validated([{"role": "user", "content": "x"}], INSECURE, True, {},
                                                       framework="QBCore", description="job"))
        m.assert_not_called()
        self.assertTrue(out["truncated"])

    def test_finish_script_puts_report_in_result_and_readme(self):
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(return_value=(INSECURE, False, {}))):
            result = run(ai_generator._finish_script([{"role": "user", "content": "x"}], INSECURE, False, {},
                                                     "QBCore", "delivery job", "claude-sonnet-5-5"))
        self.assertEqual(result["verification"]["counts"]["critical"], 1)
        readme = [f for f in result["files"] if f["name"] == "README.md"][0]["content"]
        self.assertIn("## Verification", readme)
        self.assertIn("critical **1**", readme)
        self.assertIn("client-trusted-value", readme)


class ReadmeTest(unittest.TestCase):
    def test_no_section_without_a_report(self):
        files = files_of(SECURE)
        self.assertNotIn("## Verification", build_readme(files, "QBCore", "job"))

    def test_section_lists_stages_and_counts(self):
        report = verify_pipeline.finalize(verify_pipeline.add_boot(
            verify_pipeline.static_report(files_of(SECURE), "QBCore", [], "job"),
            {"status": "skipped", "note": "FXServer boot is off", "findings": []}))
        readme = build_readme(files_of(SECURE), "QBCore", "job", verification=report)
        self.assertIn("| FXServer boot | skipped | FXServer boot is off |", readme)
        self.assertIn("critical **0**", readme)
        self.assertIn("do not prove the script is secure", readme)


class ChatMessageTest(unittest.TestCase):
    def test_serialized_message_carries_the_report(self):
        import json
        import chat_store
        gen = mock.Mock(user_id=1, credits_charged=1,
                        output=json.dumps({"files": [{"name": "fxmanifest.lua", "content": "x"}], "title": "t",
                                           "framework": "QBCore", "verification": {"counts": {"high": 1}}}))
        msg = mock.Mock(id=1, role="assistant", kind="build", content="", generation_id=5, created_at=None)
        with mock.patch.object(chat_store, "_generation", return_value=gen):
            out = chat_store.serialize_message(None, msg, 1)
        self.assertEqual(out["verification"], {"counts": {"high": 1}})


class LintToolTest(unittest.TestCase):
    def test_selene_skipped_when_missing(self):
        with mock.patch.dict(os.environ, {"SELENE_PATH": ""}), \
                mock.patch.object(lua_lint.shutil, "which", return_value=None):
            result = lua_lint.selene_lints(files_of(SECURE))
        self.assertEqual(result["status"], "skipped")
        self.assertIn("not available", result["note"])

    def test_cfxlua_extensions_compile(self):
        files = [{"name": "client.lua", "content": "local h = `WEAPON_PISTOL`\nlocal n = 1\nn += 1\nprint(h, n)"}]
        self.assertEqual(lua_lint.lua_syntax(files)["findings"], [])

    def test_lexer_error_reports_its_line(self):
        files = [{"name": "client.lua", "content": "local h = `A`\nlocal x = 1\nif x != 2 then end"}]
        finding = lua_lint.lua_syntax(files)["findings"][0]
        self.assertEqual((finding["line"], finding["blocking"]), (3, True))

    def test_invalid_json(self):
        self.assertEqual(lua_lint.json_validity([{"name": "data.json", "content": "{nope"}])[0]["rule"],
                         "json-invalid")


class BootStageTest(unittest.TestCase):
    def test_skip_reasons(self):
        env = {"RPFORGE_FXSERVER_BOOT": "", "FXSERVER_IMAGE": "", "FXSERVER_LICENSE_KEY": ""}
        with mock.patch.dict(os.environ, env):
            self.assertEqual(fxserver_boot.availability(), (False, "not enabled on this server"))
        env["RPFORGE_FXSERVER_BOOT"] = "1"
        with mock.patch.dict(os.environ, env), mock.patch.object(fxserver_boot.shutil, "which", return_value=None):
            self.assertEqual(fxserver_boot.availability(), (False, "Docker is not available on this server"))
        with mock.patch.dict(os.environ, env), mock.patch.object(fxserver_boot.shutil, "which", return_value="/x/docker"):
            self.assertEqual(fxserver_boot.availability(), (False, "no FXServer image configured"))
            env["FXSERVER_IMAGE"] = "some/fxserver"
            with mock.patch.dict(os.environ, env):
                self.assertIn("license key", fxserver_boot.availability()[1])

    def test_no_manifest_is_skipped(self):
        result = fxserver_boot.boot_stage([{"name": "output.lua", "content": "print(1)"}])
        self.assertEqual(result["status"], "skipped")

    def test_classify_log(self):
        c = fxserver_boot.classify_log
        self.assertEqual(c(["Started resource myres"], "myres", [])["state"], "passed")
        failed = c(["Started resource myres",
                    "[    script:myres] SCRIPT ERROR: @myres/server.lua:3: attempt to index a nil value"], "myres", [])
        self.assertEqual(failed["state"], "failed")
        self.assertEqual(len(failed["errors"]), 1)
        self.assertEqual(c(["Couldn't start resource myres."], "myres", [])["state"], "failed")
        self.assertEqual(c(["This server does not have a license key specified."], "myres", [])["state"],
                         "license_missing")
        self.assertEqual(c(["Started resource other"], "myres", [])["state"], "inconclusive")
        self.assertEqual(c(["Started resource myres-2"], "myres", [])["state"], "inconclusive")

    def test_prepare_server_layout(self):
        files = files_of(SECURE) + [{"name": "README.md", "content": "x"},
                                    {"name": "../escape.lua", "content": "x"}]
        with tempfile.TemporaryDirectory() as root:
            stubs = fxserver_boot.prepare_server(files, "job", root, "KEY")
            self.assertEqual(stubs, ["ox_lib", "qb-core"])
            res = os.path.join(root, "resources", "[rpforge]", "job")
            self.assertTrue(os.path.isfile(os.path.join(res, "server.lua")))
            self.assertFalse(os.path.exists(os.path.join(res, "README.md")))
            self.assertFalse(os.path.exists(os.path.join(root, "resources", "[rpforge]", "escape.lua")))
            with open(os.path.join(res, "fxmanifest.lua")) as fh:
                self.assertEqual(fh.readline().strip(), "shared_script '@rpforge_verify_shim/shim.lua'")
            with open(os.path.join(root, "server.cfg")) as fh:
                cfg = fh.read()
            self.assertIn('sv_master1 ""', cfg)
            self.assertIn('endpoint_add_tcp "127.0.0.1:30120"', cfg)
            self.assertTrue(cfg.strip().endswith("ensure job"))
            self.assertTrue(os.path.isfile(os.path.join(root, "resources", "[stubs]", "ox_lib", "init.lua")))


if __name__ == "__main__":
    unittest.main()
