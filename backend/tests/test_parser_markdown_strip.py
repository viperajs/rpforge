"""Regression tests for ScriptForge markdown-marker stripping.

Covers the FiveM "unfinished string near '`'" crash that happened when raw
ScriptForge output (with ```lua fences and '===' delimiters) was pasted into
fxmanifest.lua. _parse_script_files must hand back pure code so a non-technical
user can paste the file contents straight into a server resource.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from ai_generator import _parse_script_files, _strip_markdown_markers


class StripMarkdownMarkersTest(unittest.TestCase):
    def assert_clean(self, content: str, filename: str = ""):
        msg = f" [{filename}]" if filename else ""
        self.assertFalse(content.startswith("```"), f"leading fence not stripped{msg}")
        self.assertFalse(content.endswith("```"), f"trailing fence not stripped{msg}")
        self.assertNotIn("```", content, f"stray fence inside body{msg}")
        self.assertNotIn("===", content, f"stray '===' delimiter inside body{msg}")
        for line in content.splitlines():
            self.assertNotEqual(
                line.strip(), "---", f"--- separator leaked{msg}"
            )

    def test_lua_file_with_fences(self):
        raw = (
            "=== fxmanifest.lua ===\n"
            "```lua\n"
            "fx_version 'cerulean'\n"
            "game 'gta5'\n"
            "\n"
            "author 'rpforge'\n"
            "description 'Test resource'\n"
            "```\n"
        )
        files = _parse_script_files(raw)
        self.assertEqual(len(files), 1)
        f = files[0]
        self.assertEqual(f["name"], "fxmanifest.lua")
        self.assertEqual(f["language"], "lua")
        expected = (
            "fx_version 'cerulean'\n"
            "game 'gta5'\n"
            "\n"
            "author 'rpforge'\n"
            "description 'Test resource'"
        )
        self.assertEqual(f["content"], expected)
        self.assert_clean(f["content"], f["name"])

    def test_html_file_with_fences(self):
        raw = (
            "=== html/index.html ===\n"
            "```html\n"
            "<!DOCTYPE html>\n"
            "<html>\n"
            "<head><title>NUI</title></head>\n"
            "<body><div id=\"app\"></div></body>\n"
            "</html>\n"
            "```\n"
        )
        files = _parse_script_files(raw)
        self.assertEqual(len(files), 1)
        f = files[0]
        self.assertEqual(f["name"], "html/index.html")
        self.assertEqual(f["language"], "html")
        expected = (
            "<!DOCTYPE html>\n"
            "<html>\n"
            "<head><title>NUI</title></head>\n"
            "<body><div id=\"app\"></div></body>\n"
            "</html>"
        )
        self.assertEqual(f["content"], expected)
        self.assert_clean(f["content"], f["name"])

    def test_multi_file_with_separators_and_mixed_fences(self):
        raw = (
            "=== fxmanifest.lua ===\n"
            "```lua\n"
            "fx_version 'cerulean'\n"
            "game 'gta5'\n"
            "\n"
            "client_script 'client.lua'\n"
            "```\n"
            "\n"
            "---\n"
            "\n"
            "=== client.lua ===\n"
            "```lua\n"
            "RegisterCommand('hi', function()\n"
            "  print('hello')\n"
            "end)\n"
            "```\n"
            "\n"
            "---\n"
            "\n"
            "=== html/style.css ===\n"
            "```css\n"
            ".app { color: #fff; }\n"
            "```\n"
        )
        files = _parse_script_files(raw)
        self.assertEqual(len(files), 3)

        self.assertEqual(files[0]["name"], "fxmanifest.lua")
        self.assertEqual(
            files[0]["content"],
            "fx_version 'cerulean'\n"
            "game 'gta5'\n"
            "\n"
            "client_script 'client.lua'",
        )

        self.assertEqual(files[1]["name"], "client.lua")
        self.assertEqual(
            files[1]["content"],
            "RegisterCommand('hi', function()\n"
            "  print('hello')\n"
            "end)",
        )

        self.assertEqual(files[2]["name"], "html/style.css")
        self.assertEqual(files[2]["language"], "css")
        self.assertEqual(files[2]["content"], ".app { color: #fff; }")

        for f in files:
            self.assert_clean(f["content"], f["name"])

    def test_leaked_filename_header_inside_body(self):
        cleaned = _strip_markdown_markers(
            "fx_version 'cerulean'\n"
            "=== leaked.lua ===\n"
            "game 'gta5'\n"
        )
        self.assertEqual(cleaned, "fx_version 'cerulean'\ngame 'gta5'")

    def test_js_strict_equality_lines_are_code_not_headers(self):
        """A JS line with two strict comparisons — '=== x.mode ===' — is code.
        It was read as a leaked '=== name.ext ===' header and deleted, so a
        generated phone (2026-10-26) lost the `if (...) {` lines that open
        blocks and its app.js no longer parsed: the UI was dead on arrival."""
        code = (
            "function done(c) {\n"
            "    if (tok === callEndToken && state.open && !state.call && state.mode === 'call') {\n"
            "        goHome();\n"
            "    }\n"
            "    if (state.open && state.app === 'messages' && state.chat === number) { loadChat(); }\n"
            "    else if (state.app === 'contacts' && state.sub === 'list') { renderContacts(); }\n"
            "}"
        )
        self.assertEqual(_strip_markdown_markers(code), code)
        files = _parse_script_files("// === html/app.js ===\n" + code + "\n")
        self.assertEqual(files[0]["content"], code)

    def test_every_form_of_a_leaked_header_is_still_stripped(self):
        for leak in ("=== leaked.lua ===", "-- === client.lua ===", "// === html/app.js ===",
                     "/* === html/style.css === */", "<!-- === html/index.html === -->",
                     "**=== config.lua ===**", "### === server/main.lua ===", "  === README.md ===  "):
            with self.subTest(leak=leak):
                self.assertEqual(_strip_markdown_markers(f"a = 1\n{leak}\nb = 2\n"), "a = 1\nb = 2")

    def test_lua_section_comment_preserved(self):
        """Lua section comments like '-- === Database Setup ===' must NOT be stripped."""
        content = (
            "local QBCore = exports['qb-core']:GetCoreObject()\n"
            "\n"
            "-- === Database Setup ===\n"
            "MySQL.query([[CREATE TABLE...]])\n"
            "\n"
            "-- === Player Events ===\n"
            "RegisterNetEvent('test', function() end)\n"
        )
        result = _strip_markdown_markers(content)
        self.assertIn('-- === Database Setup ===', result)
        self.assertIn('-- === Player Events ===', result)

    def test_fxmanifest_no_backtick_anywhere(self):
        """The exact crash that motivated this fix: a backtick anywhere in
        fxmanifest.lua produces 'unfinished string near `'' on the FiveM
        resource loader. Belt-and-braces check."""
        raw = (
            "=== fxmanifest.lua ===\n"
            "```lua\n"
            "fx_version 'cerulean'\n"
            "game 'gta5'\n"
            "```\n"
        )
        files = _parse_script_files(raw)
        self.assertNotIn("`", files[0]["content"])

    def test_user_reported_format_lua_header_plus_stray_fences(self):
        """User keeps seeing markers in the file viewer. The exact format:
          line 1:  -- === filename.lua ===     (leaked header w/ Lua comment prefix)
          ...:     actual code
          ...:     ```lua                       (stray opening fence INSIDE body)
          last:    ```                          (trailing fence wrapping the whole thing)

        Final content must contain none of: '===', '```', '```lua'. All real code
        must survive.
        """
        raw = (
            "-- === death_ui.lua ===\n"
            "local deathHandled = false\n"
            "\n"
            "RegisterNetEvent('baseevents:onPlayerDied', function(deathData)\n"
            "    local hash = extractWeaponHash(deathData)\n"
            "    showDeathUI(hash)\n"
            "end)\n"
            "```lua\n"
            "AddEventHandler('playerSpawned', function()\n"
            "    deathHandled = false\n"
            "end)\n"
            "```"
        )
        cleaned = _strip_markdown_markers(raw)
        self.assertNotIn("===", cleaned, "leaked '===' header survived")
        self.assertNotIn("```", cleaned, "stray fence survived")
        self.assertIn("local deathHandled = false", cleaned)
        self.assertIn("RegisterNetEvent('baseevents:onPlayerDied'", cleaned)
        self.assertIn("AddEventHandler('playerSpawned'", cleaned)
        self.assert_clean(cleaned, "death_ui.lua")

    def test_user_reported_format_via_parse_script_files(self):
        """Full pipeline check: the same raw output going through _parse_script_files
        (the real entrypoint used by ai_generator.generate_script) must hand back
        clean content. This is what the UI viewer renders."""
        raw = (
            "=== death_ui.lua ===\n"
            "-- === death_ui.lua ===\n"
            "local deathHandled = false\n"
            "```lua\n"
            "RegisterNetEvent('baseevents:onPlayerDied', function() end)\n"
            "```"
        )
        files = _parse_script_files(raw)
        self.assertEqual(len(files), 1)
        content = files[0]["content"]
        self.assertNotIn("===", content)
        self.assertNotIn("```", content)
        self.assertIn("local deathHandled = false", content)
        self.assertIn("RegisterNetEvent", content)
        self.assert_clean(content, files[0]["name"])

    def test_lua_syntax_validation_via_luac(self):
        """Parsed Lua should pass `luac -p` if luac is on PATH.

        Skipped when luac is unavailable. Manual verification: run
        `luac -p fxmanifest.lua` on a generated file after deploy.
        """
        luac = shutil.which("luac") or shutil.which("luac5.4") or shutil.which("luac5.3")
        if luac is None:
            self.skipTest(
                "luac not installed — manual verification: run `luac -p` "
                "on generated files (brew install lua)"
            )
        raw = (
            "=== fxmanifest.lua ===\n"
            "```lua\n"
            "fx_version 'cerulean'\n"
            "game 'gta5'\n"
            "author 'rpforge'\n"
            "description 'Test resource'\n"
            "```\n"
        )
        files = _parse_script_files(raw)
        with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as tmp:
            tmp.write(files[0]["content"])
            path = tmp.name
        try:
            res = subprocess.run(
                [luac, "-p", path], capture_output=True, text=True
            )
            self.assertEqual(
                res.returncode, 0,
                f"luac rejected the file: {res.stderr}\n--- content ---\n{files[0]['content']}",
            )
        finally:
            os.unlink(path)


class LeakedHeaderTest(unittest.TestCase):
    """A '=== name.ext ===' header left in a file body is removed whatever
    dresses it up; a code line with two strict comparisons is code."""

    def test_a_dressed_up_header_is_removed(self):
        for line in ("=== client.lua ===", "-- === client.lua ===", "// === app.js ===", "/* === a.css === */",
                     "<!-- === index.html === -->", "**=== client.lua ===**", "### === client.lua ===",
                     "`=== client.lua ===`", "```=== client.lua ===```", "File: === client.lua ===",
                     "file name: === client.lua ===", "1. === client.lua ===", "2) === client.lua ===",
                     "- === client.lua ===", "* === client.lua ==="):
            self.assertEqual(_strip_markdown_markers(f"local a = 1\n{line}\nlocal b = 2\n").strip(),
                             "local a = 1\nlocal b = 2", line)

    def test_a_line_of_comparisons_is_code(self):
        for line in ("if (a === b.mode === c) {", "x.y === z.w === true && go();", "const ok = a === s.mode === b;",
                     "case 1: return a === b.c === d;"):
            self.assertIn(line, _strip_markdown_markers(f"let a;\n{line}\nlet b;\n"), line)


class GeneratedCodeGuardrailsTest(unittest.TestCase):
    """Static guardrails for shipped scriptforge output.

    These don't call the model — they scan a hand-built sample that mimics
    what scriptforge should produce. If a future system-prompt change loosens
    the rules and a manually-pasted sample slips past review, these fail.
    """

    _SETTIMEOUT_NAKED = re.compile(r'(?<!Citizen\.)\bSetTimeout\s*\(')
    _CLEARTIMEOUT     = re.compile(r'\bclearTimeout\s*\(')
    _SETINTERVAL      = re.compile(r'\bsetInterval\s*\(')

    def test_settimeout_must_have_citizen_prefix(self):
        """Lua must never call bare SetTimeout / clearTimeout / setInterval —
        those are JavaScript and crash the FiveM Lua runtime on resource start.
        Only Citizen.SetTimeout is valid; clearTimeout/setInterval have no
        Lua equivalent at all."""
        good_lua = (
            "local timerActive = true\n"
            "Citizen.SetTimeout(8000, function()\n"
            "    if timerActive then doSomething() end\n"
            "end)\n"
            "-- to cancel: timerActive = false\n"
        )
        self.assertIsNone(self._SETTIMEOUT_NAKED.search(good_lua),
                          "naked SetTimeout(  found in supposedly-clean sample")
        self.assertIsNone(self._CLEARTIMEOUT.search(good_lua))
        self.assertIsNone(self._SETINTERVAL.search(good_lua))

        bad_lua = (
            "local fadeTimer = SetTimeout(8000, function() fade() end)\n"
            "clearTimeout(fadeTimer)\n"
            "setInterval(function() tick() end, 1000)\n"
        )
        self.assertIsNotNone(self._SETTIMEOUT_NAKED.search(bad_lua),
                             "scanner missed bare SetTimeout(")
        self.assertIsNotNone(self._CLEARTIMEOUT.search(bad_lua),
                             "scanner missed clearTimeout(")
        self.assertIsNotNone(self._SETINTERVAL.search(bad_lua),
                             "scanner missed setInterval(")

    def test_file_delimiters_present_for_all_languages(self):
        """Multi-file output with lua + sql + html + css + js must split into
        5 distinct files, each with the right language. The delimiter syntax
        differs per file type: -- for lua/sql, <!-- --> for html, /* */ for
        css, // for js — _parse_script_files keys off the === <name> ===
        substring inside any of those comment wrappers."""
        raw = (
            "-- === fxmanifest.lua ===\n"
            "fx_version 'cerulean'\n"
            "\n"
            "-- === schema.sql ===\n"
            "CREATE TABLE test (id INT);\n"
            "\n"
            "<!-- === html/index.html === -->\n"
            "<!DOCTYPE html><html></html>\n"
            "\n"
            "/* === html/style.css === */\n"
            ".a { color: #fff; }\n"
            "\n"
            "// === html/script.js ===\n"
            "'use strict';\n"
            "console.log('ok');\n"
        )
        files = _parse_script_files(raw)
        names     = [f["name"]     for f in files]
        languages = [f["language"] for f in files]
        self.assertEqual(
            names,
            ["fxmanifest.lua", "schema.sql", "html/index.html",
             "html/style.css", "html/script.js"],
            f"expected 5 files in order; got {names}",
        )
        self.assertEqual(
            languages,
            ["lua", "sql", "html", "css", "javascript"],
            f"language tagging wrong; got {languages}",
        )

    def test_nui_focus_pattern(self):
        """A NUI resource that opens a text input MUST call SetNuiFocus(true, true).

        SetNuiFocus(true, false) with the second arg false keeps FiveM
        capturing keyboard input for game controls — the input element
        looks focused but every keystroke is swallowed. This was BUG 2
        in shipped scriptforge output: the chat UI opened on T but the
        user couldn't type. Scanner: if a file has SetNuiFocus(true, false)
        anywhere alongside a text input handler (input.focus / RegisterNUI*
        with text-shaped data), flag it.
        """
        bad_focus = re.compile(r'SetNuiFocus\s*\(\s*true\s*,\s*false\s*\)')
        good_focus = re.compile(r'SetNuiFocus\s*\(\s*true\s*,\s*true\s*\)')
        # An input-handling signal in the SAME script: either a JS focus()
        # call on an input, or a server-trip via a chat/text submit callback.
        input_signal = re.compile(
            r"input\.focus\s*\(|chatInput\.focus\s*\(|"
            r"RegisterNUICallback\s*\(\s*['\"][^'\"]*(?:chat|submit|text|message)"
        )

        good_lua = (
            "local function openChat()\n"
            "    SetNuiFocus(true, true)\n"
            "    SendNUIMessage({ action = 'open' })\n"
            "end\n"
            "\n"
            "RegisterNUICallback('chatSubmit', function(data, cb)\n"
            "    TriggerServerEvent('chat:send', data.message)\n"
            "    cb({ ok = true })\n"
            "end)\n"
        )
        self.assertIsNone(
            bad_focus.search(good_lua),
            "false-positive: clean SetNuiFocus(true, true) flagged as bad",
        )
        self.assertIsNotNone(good_focus.search(good_lua))

        bad_lua = (
            "local function openChat()\n"
            "    SetNuiFocus(true, false)\n"   # second arg false — typing breaks
            "    SendNUIMessage({ action = 'open' })\n"
            "end\n"
            "\n"
            "RegisterNUICallback('chatSubmit', function(data, cb)\n"
            "    TriggerServerEvent('chat:send', data.message)\n"
            "    cb({ ok = true })\n"
            "end)\n"
        )
        self.assertIsNotNone(
            bad_focus.search(bad_lua),
            "scanner missed SetNuiFocus(true, false) on a text-input resource",
        )
        self.assertIsNotNone(
            input_signal.search(bad_lua),
            "input signal should match the chatSubmit callback",
        )

    def test_job_broadcast_supports_both_naming(self):
        """Job broadcast (EMS call, police alert, dispatch) must support BOTH
        job.name and job.type, and EMS-specifically must accept both 'ambulance'
        and 'ems' since QBCore forks disagree on the canonical name.

        Hardcoded `job.name == 'ambulance'` silently matches zero players on a
        server that uses `job.type == 'ems'` and the notification never arrives.
        This was BUG 3 in shipped scriptforge output: the death screen's
        Call EMS button never delivered notifications.

        Acceptance: a Config.JobNames table OR an explicit (job.name == 'ambulance'
        AND job.name == 'ems' OR job.type == 'ems') chain must be present.
        """
        ems_call_signal = re.compile(
            r"['\"]ambulance['\"]|['\"]ems['\"]|EMS|ambulanceJob",
            re.IGNORECASE,
        )
        config_jobnames = re.compile(
            r"Config\.JobNames|Config\.EMSJobNames|Config\.[A-Za-z]*Jobs?\s*="
        )
        # Both naming conventions present (any order, any spacing)
        has_ambulance = re.compile(r"['\"]ambulance['\"]")
        has_ems       = re.compile(r"['\"]ems['\"]")
        has_job_type  = re.compile(r"job\.type")

        good_lua = (
            "Config.JobNames = {\n"
            "    ems = { 'ambulance', 'ems' },\n"
            "}\n"
            "\n"
            "local function broadcastToEMS(payload)\n"
            "    for _, ply in pairs(QBCore.Functions.GetQBPlayers()) do\n"
            "        local job = ply.PlayerData.job\n"
            "        for _, name in ipairs(Config.JobNames.ems) do\n"
            "            if job and (job.name == name or job.type == name) then\n"
            "                TriggerClientEvent('ox_lib:notify', ply.PlayerData.source, payload)\n"
            "                break\n"
            "            end\n"
            "        end\n"
            "    end\n"
            "end\n"
        )
        # Good sample must hit ALL acceptance signals.
        self.assertIsNotNone(ems_call_signal.search(good_lua))
        self.assertIsNotNone(
            config_jobnames.search(good_lua),
            "good sample has Config.JobNames table",
        )
        self.assertIsNotNone(has_ambulance.search(good_lua))
        self.assertIsNotNone(has_ems.search(good_lua))
        self.assertIsNotNone(has_job_type.search(good_lua))

        bad_lua = (
            "RegisterNetEvent('ems:call', function()\n"
            "    for _, ply in pairs(QBCore.Functions.GetQBPlayers()) do\n"
            "        if ply.PlayerData.job.name == 'ambulance' then\n"
            "            TriggerClientEvent('ox_lib:notify', ply.PlayerData.source, payload)\n"
            "        end\n"
            "    end\n"
            "end)\n"
        )
        # Bad sample triggers the EMS signal but FAILS the acceptance gates:
        self.assertIsNotNone(ems_call_signal.search(bad_lua))
        self.assertIsNone(
            config_jobnames.search(bad_lua),
            "bad sample must NOT have Config.JobNames",
        )
        self.assertIsNone(
            has_ems.search(bad_lua),
            "bad sample only uses 'ambulance', missing 'ems' alias",
        )
        self.assertIsNone(
            has_job_type.search(bad_lua),
            "bad sample only checks job.name, missing job.type fallback",
        )

        # Acceptance gate: a file that hits the EMS signal must ALSO either
        # define Config.JobNames OR include both ambulance and ems AND check
        # job.type. Encode that policy as a single boolean.
        def passes_policy(src: str) -> bool:
            if not ems_call_signal.search(src):
                return True  # not an EMS broadcast, not our concern
            if config_jobnames.search(src):
                return True
            return bool(
                has_ambulance.search(src)
                and has_ems.search(src)
                and has_job_type.search(src)
            )

        self.assertTrue(passes_policy(good_lua), "good sample failed policy")
        self.assertFalse(passes_policy(bad_lua), "bad sample passed policy")

    def test_no_duplicate_module_local_decl(self):
        """A module-level `local QBCore = ...` (or any `local <name> =`)
        must appear at most ONCE per file. Re-declaring shadows the previous
        binding silently — any code in between that referenced the original
        still sees the original, code after sees the new one, and the user
        gets ghosts."""
        scanner = re.compile(r'^\s*local\s+([A-Za-z_]\w*)\s*=', re.MULTILINE)

        good_lua = (
            "local QBCore = exports['qb-core']:GetCoreObject()\n"
            "local cooldowns = {}\n"
            "\n"
            "RegisterNetEvent('foo:bar', function()\n"
            "    local player = QBCore.Functions.GetPlayer(source)\n"
            "    if not player then return end\n"
            "end)\n"
        )
        names = scanner.findall(good_lua)
        dups  = {n for n in names if names.count(n) > 1}
        self.assertEqual(dups, set(),
                         f"unexpected duplicate local decls in good sample: {dups}")

        bad_lua = (
            "local QBCore = exports['qb-core']:GetCoreObject()\n"
            "local cooldowns = {}\n"
            "\n"
            "-- ... 50 lines later, model forgot the outer decl ...\n"
            "local QBCore = exports['qb-core']:GetCoreObject()\n"
            "RegisterNetEvent('foo:bar', function() end)\n"
        )
        names = scanner.findall(bad_lua)
        dups  = {n for n in names if names.count(n) > 1}
        self.assertIn(
            "QBCore", dups,
            "scanner missed the duplicate `local QBCore = ...`",
        )


class OutputNameTest(unittest.TestCase):
    """A file name is the model's choice, and it goes into the README, the
    zip and the Deploy folder: it is made a path inside the resource."""

    def test_names_are_made_paths_inside_the_resource(self):
        from ai_generator import safe_output_name
        for raw, clean in (("client/main.lua", "client/main.lua"), ("../x.lua", "x.lua"),
                           ("/etc/passwd.lua", "etc/passwd.lua"), ("a/../../b.lua", "a/b.lua"),
                           ("C:\\Users\\x\\server.lua", "Users/x/server.lua"), ("./html/app.js", "html/app.js"),
                           ("html\\ui.css", "html/ui.css"), ("a\x00b.lua", "ab.lua"), ("..", "output.lua")):
            self.assertEqual(safe_output_name(raw), clean, raw)

    def test_a_build_that_names_a_file_outside_the_resource(self):
        files = _parse_script_files("=== fxmanifest.lua ===\nfx_version 'cerulean'\n"
                                    "=== ../../server.lua ===\nprint('x')\n")
        self.assertEqual([f["name"] for f in files], ["fxmanifest.lua", "server.lua"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
