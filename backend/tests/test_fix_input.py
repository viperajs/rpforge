"""Fix my script — what a fix request sends to the model, and what it refuses
(fix_input.py, 2026-10-08). The browser applies the same rules first
(frontend-react/src/lib/fix.ts); these are the server's own checks of the
files it receives.

Run directly:  python3 tests/test_fix_input.py
"""
import os
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import fix_input
from fix_input import FixInputError, prepare_fix_files

MANIFEST = "fx_version 'cerulean'\ngame 'gta5'\n\nclient_script 'client.lua'\nserver_script 'server.lua'\n"


def f(name, content="print('x')\n", encoding="utf-8"):
    return {"name": name, "content": content, "encoding": encoding}


class WhatIsSentTest(unittest.TestCase):
    def test_code_extensions_are_sent(self):
        for name in ("fxmanifest.lua", "__resource.lua", "client/main.lua", "html/index.html",
                     "html/page.htm", "html/style.css", "html/app.js", "locales/en.json"):
            self.assertEqual(fix_input.classify(name, "x"), "code", name)

    def test_everything_else_is_kept_but_not_sent(self):
        for name in ("stream/car.ytd", "stream/car.yft", "html/img/logo.png", "html/sound.ogg",
                     "install.sql", "README.md", "server.cfg", "notes.txt", "fonts/a.ttf",
                     "web/src/App.tsx", "html/app.min.js", "html/app.min.css",
                     "node_modules/lodash/index.js", "html/node_modules/x/y.css",
                     "stream/props/data.json", ".git/config", "__MACOSX/._client.lua"):
            self.assertEqual(fix_input.classify(name, "x"), "other", name)

    def test_a_long_line_marks_a_bundle_as_minified(self):
        bundle = "var a=1;" * 500                       # one 4000-character line
        self.assertEqual(fix_input.classify("html/assets/index-3f2a.js", bundle), "other")
        self.assertEqual(fix_input.classify("html/data.json", "[" + "1," * 2000 + "1]"), "other")
        # A long line in Lua is still the user's code (a big config table on one line).
        self.assertEqual(fix_input.classify("config.lua", "Config = {" + "1," * 2000 + "}"), "code")
        self.assertEqual(fix_input.classify("html/app.js", "let a = 1;\n" * 2000), "code")


class PrepareTest(unittest.TestCase):
    def test_happy_path_sorts_the_manifest_first_and_counts_bytes(self):
        prepared = prepare_fix_files(
            [f("server.lua", "print('é')\n"), f("fxmanifest.lua", MANIFEST), f("client.lua")],
            ["html/img/logo.png", "stream/car.ytd"])
        self.assertEqual([x["name"] for x in prepared.files], ["fxmanifest.lua", "client.lua", "server.lua"])
        self.assertEqual(prepared.other_files, ["html/img/logo.png", "stream/car.ytd"])
        expected = sum(len(x["content"].encode("utf-8")) for x in prepared.files)
        self.assertEqual(prepared.code_bytes, expected)
        self.assertEqual(prepared.root_prefix, "")

    def test_a_wrapper_folder_is_stripped(self):
        prepared = prepare_fix_files([f("qb-shop/fxmanifest.lua", MANIFEST), f("qb-shop/client.lua")],
                                     ["qb-shop/html/img/logo.png"])
        self.assertEqual([x["name"] for x in prepared.files], ["fxmanifest.lua", "client.lua"])
        self.assertEqual(prepared.other_files, ["html/img/logo.png"])
        self.assertEqual(prepared.root_prefix, "qb-shop/")

    def test_encoding_is_kept_and_checked(self):
        prepared = prepare_fix_files([f("client.lua", "x", "windows-1252")], [])
        self.assertEqual(prepared.files[0]["encoding"], "windows-1252")
        with self.assertRaises(FixInputError):
            prepare_fix_files([f("client.lua", "x", "latin-9")], [])

    def test_unsafe_paths_are_refused(self):
        for name in ("../server.lua", "/etc/passwd.lua", "C:/x.lua", "a\\b.lua", "a/./b.lua", "", "a/../b.lua"):
            with self.assertRaises(FixInputError, msg=name):
                prepare_fix_files([f(name)], [])

    def test_a_file_that_is_not_code_is_refused(self):
        for name in ("stream/car.ytd", "html/logo.png", "html/app.min.js", "node_modules/a/b.js", "x.sql"):
            with self.assertRaises(FixInputError, msg=name) as ctx:
                prepare_fix_files([f("client.lua"), f(name)], [])
            self.assertEqual(ctx.exception.code, "not_code", name)

    def test_the_same_file_twice_is_refused(self):
        with self.assertRaises(FixInputError):
            prepare_fix_files([f("Client.lua"), f("client.lua")], [])

    def test_no_files_is_refused(self):
        with self.assertRaises(FixInputError):
            prepare_fix_files([], ["stream/car.ytd"])

    def test_too_many_files_is_refused(self):
        many = [f(f"client/part{i}.lua", "x") for i in range(fix_input.MAX_CODE_FILES + 1)]
        with self.assertRaises(FixInputError) as ctx:
            prepare_fix_files(many, [])
        self.assertEqual(ctx.exception.status, 413)

    def test_other_files_are_informational_unsafe_ones_dropped(self):
        prepared = prepare_fix_files([f("client.lua")], ["../evil.png", "ok/logo.png", "x" * 400 + ".png"])
        self.assertEqual(prepared.other_files, ["ok/logo.png"])


class SizeCapTest(unittest.TestCase):
    def test_exactly_the_cap_passes_one_byte_more_is_413(self):
        cap = fix_input.MAX_CODE_BYTES
        self.assertEqual(cap, 250_000)
        ok = prepare_fix_files([f("a.lua", "a" * (cap - 1)), f("b.lua", "b")], [])
        self.assertEqual(ok.code_bytes, cap)
        with self.assertRaises(FixInputError) as ctx:
            prepare_fix_files([f("a.lua", "a" * cap), f("big/vendor.js", "b" * 1000)], [])
        self.assertEqual(ctx.exception.status, 413)
        self.assertEqual(ctx.exception.code, "too_large")
        self.assertIn("250 KB", str(ctx.exception))
        self.assertIn("a.lua", str(ctx.exception))      # names the biggest files

    def test_a_size_over_a_cap_never_reads_as_the_cap(self):
        # Rounded to the nearest KB, 250 001..250 500 B read "has 250 KB of
        # code. Fix takes up to 250 KB": a refusal that gave no reason.
        cap = fix_input.MAX_CODE_BYTES
        for over in (1, 499, 500, 999):
            with self.assertRaises(FixInputError, msg=over) as ctx:
                prepare_fix_files([f("a.lua", "a" * cap), f("b.lua", "b" * over)], [])
            self.assertIn("has 251 KB of code. Fix takes up to 250 KB", str(ctx.exception), over)
            self.assertIn("a.lua (250 KB)", str(ctx.exception), over)     # an exact KB stays as it is
        # The file paths' own cap is worded the same way.
        names = [f"{i:03d}/" + "p" * 280 + ".lua" for i in range(80)]      # 80 × (288 + 12) = 24 000
        names[0] = "x" + names[0]
        files = [f(n, "x") for n in names]
        self.assertEqual(sum(len(n) + fix_input.HEADER_OVERHEAD_BYTES for n in names), 24_001)
        with self.assertRaises(FixInputError) as ctx:
            prepare_fix_files(files, [])
        self.assertIn("add up to 25 KB — Fix takes up to 24 KB", str(ctx.exception))

    def test_size_is_utf8_bytes_not_characters(self):
        prepared = prepare_fix_files([f("a.lua", "ж" * 10)], [])
        self.assertEqual(prepared.code_bytes, 20)


class EscrowTest(unittest.TestCase):
    def test_message_is_verbatim(self):
        self.assertEqual(fix_input.ESCROW_MESSAGE,
                         "This resource is encrypted (Asset Escrow). Only its author can edit it.")

    def test_fxap_file_anywhere_refuses_the_resource(self):
        for others in ([".fxap"], ["qb-shop/.fxap"], ["sub/x.fxap"]):
            with self.assertRaises(FixInputError, msg=others) as ctx:
                prepare_fix_files([f("config.lua")], others)
            self.assertEqual(ctx.exception.code, "escrow")
            self.assertEqual(str(ctx.exception), fix_input.ESCROW_MESSAGE)

    def test_encrypted_lua_content_refuses_the_resource(self):
        for content in ("FXAP\x01\x02garbage", "\ufeffFXAPrest", "local x = 1\x00\x00\x00"):
            with self.assertRaises(FixInputError) as ctx:
                prepare_fix_files([f("client.lua", content)], [])
            self.assertEqual(ctx.exception.code, "escrow")
            self.assertEqual(str(ctx.exception), fix_input.ESCROW_MESSAGE)

    def test_compiled_bytecode_is_refused_with_its_own_message(self):
        with self.assertRaises(FixInputError) as ctx:
            prepare_fix_files([f("client.lua", "\x1bLuaT\x00")], [])
        self.assertEqual(ctx.exception.code, "bytecode")
        self.assertIn("client.lua", str(ctx.exception))

    def test_a_file_saved_as_utf16_is_not_called_encrypted(self):
        text = "local x = 1\nprint(x)\n"
        le, be = text.encode("utf-16-le"), text.encode("utf-16-be")
        # What the page sends after decoding the bytes: UTF-8 (NULs are valid
        # UTF-8), or windows-1252 when a BOM makes the bytes invalid UTF-8.
        for content in (le.decode("utf-8"), be.decode("utf-8"), (b"\xff\xfe" + le).decode("windows-1252"),
                        (b"\xfe\xff" + be).decode("windows-1252")):
            with self.assertRaises(FixInputError) as ctx:
                prepare_fix_files([f("client.lua", content)], [])
            self.assertEqual(ctx.exception.code, "utf16", repr(content[:12]))
            self.assertIn("client.lua is saved as UTF-16", str(ctx.exception))
        # An escrow file's NULs fall anywhere, about one byte in 256.
        noise = "".join(chr((i * 7919) % 251 + 1) for i in range(1500)) + "\x00" * 6
        with self.assertRaises(FixInputError) as ctx:
            prepare_fix_files([f("client.lua", noise)], [])
        self.assertEqual(ctx.exception.code, "escrow")

    def test_a_lua_file_mentioning_fxap_is_fine(self):
        prepared = prepare_fix_files([f("client.lua", "-- not FXAP encrypted\nprint('FXAP')\n")], [])
        self.assertEqual(len(prepared.files), 1)


class FrameworkDetectionTest(unittest.TestCase):
    def detect(self, *files):
        return fix_input.detect_framework([f(n, c) for n, c in files])

    def test_manifest_dependencies(self):
        cases = {
            "dependency 'qb-core'": "QBCore",
            "dependencies { 'qb-core', 'qb-target' }": "QBCore",
            "dependencies {\n  'es_extended',\n}": "ESX",
            "shared_script '@es_extended/imports.lua'": "ESX",
            "dependency 'qbx_core'": "Qbox",
            "shared_scripts { '@ox_lib/init.lua', '@qbx_core/modules/lib.lua' }": "Qbox",
            # Qbox resources often keep a qb-core line for the bridge: qbx_core wins.
            "dependencies { 'qb-core', 'qbx_core' }": "Qbox",
        }
        for manifest, fw in cases.items():
            got, reason = self.detect(("fxmanifest.lua", "fx_version 'cerulean'\n" + manifest))
            self.assertEqual(got, fw, manifest)
            self.assertIn("fxmanifest.lua", reason)

    def test_code_when_the_manifest_says_nothing(self):
        cases = {
            "local QBCore = exports['qb-core']:GetCoreObject()": "QBCore",
            "local Player = QBCore.Functions.GetPlayer(src)": "QBCore",
            "ESX = exports['es_extended']:getSharedObject()": "ESX",
            "local xPlayer = ESX.GetPlayerFromId(source)": "ESX",
            "local player = exports.qbx_core:GetPlayer(source)": "Qbox",
            "if QBX.PlayerData.job.name == 'police' then end": "Qbox",
        }
        for code, fw in cases.items():
            got, reason = self.detect(("fxmanifest.lua", "fx_version 'cerulean'\n"), ("client.lua", code))
            self.assertEqual(got, fw, code)
            self.assertIn("client.lua", reason)

    def test_nothing_found_is_standalone(self):
        got, _ = self.detect(("fxmanifest.lua", "fx_version 'cerulean'\n"), ("client.lua", "print('hi')"))
        self.assertEqual(got, "Standalone")
        self.assertEqual(fix_input.detect_framework([])[0], "Standalone")


class ErrorLocationTest(unittest.TestCase):
    NAMES = ["fxmanifest.lua", "client/main.lua", "server/main.lua", "html/script.js"]

    def test_lua_runtime_and_parse_errors(self):
        error = ("[ script:qb-shop] SCRIPT ERROR: @qb-shop/client/main.lua:42: attempt to call a nil value "
                 "(field 'GetCoreObjet')\n"
                 "[ script:qb-shop] > fn (@qb-shop/client/main.lua:42)\n"
                 "Error parsing script @qb-shop/server/main.lua in resource qb-shop: @qb-shop/server/main.lua:30: "
                 "'end' expected (to close 'function' at line 10) near <eof>\n"
                 "citizen:/scripting/lua/scheduler.lua:739: in function <citizen:/scripting/lua/scheduler.lua:738>")
        self.assertEqual(fix_input.error_locations(error, self.NAMES),
                         [("client/main.lua", 42), ("server/main.lua", 30), ("server/main.lua", 10)])

    def test_nui_and_bare_paths(self):
        error = ("Uncaught TypeError: Cannot read properties of undefined (reading 'items') "
                 "(nui://qb-shop/html/script.js:12)\nclient/main.lua:7: bad argument")
        self.assertEqual(fix_input.error_locations(error, self.NAMES),
                         [("html/script.js", 12), ("client/main.lua", 7)])

    def test_unknown_files_are_ignored_and_the_list_is_capped(self):
        error = "\n".join(f"@x/client/main.lua:{n}: boom" for n in range(1, 30)) + "\n@x/other.lua:5: boom"
        found = fix_input.error_locations(error, self.NAMES)
        self.assertEqual(len(found), fix_input.MAX_ERROR_LOCATIONS)
        self.assertTrue(all(name == "client/main.lua" for name, _ in found))

    def test_excerpts_are_capped(self):
        long = "\n".join("x" * 500 for _ in range(60))
        files = [{"name": f"f{i}.lua", "content": long} for i in range(6)]
        text = fix_input.error_excerpts(files, [(f"f{i}.lua", 30) for i in range(6)])
        self.assertLessEqual(len(text.encode("utf-8")), fix_input.FIX_EXCERPTS_MAX_BYTES)
        self.assertIn("f0.lua, line 30", text)                            # the first locations first
        self.assertNotIn("x" * 201, text)                                  # long lines cut

    def test_file_paths_are_capped_together(self):
        name = "client/" + "d" * 100 + "/x{}.lua"
        many = [f(name.format(i)) for i in range(250)]
        with self.assertRaises(FixInputError) as ctx:
            prepare_fix_files(many, [])
        self.assertEqual((ctx.exception.code, ctx.exception.status), ("too_many_files", 413))
        self.assertEqual(len(prepare_fix_files(many[:150], []).files), 150)

    def test_excerpt_numbers_the_lines_around_each_location(self):
        content = "\n".join(f"line {i}" for i in range(1, 51))
        text = fix_input.error_excerpts([{"name": "client/main.lua", "content": content}],
                                        [("client/main.lua", 42)])
        self.assertIn("client/main.lua, line 42", text)
        self.assertIn(">   42 | line 42", text)
        self.assertIn("    38 | line 38", text)
        self.assertIn("    46 | line 46", text)
        self.assertNotIn("| line 37", text)
        self.assertEqual(fix_input.error_excerpts([{"name": "a.lua", "content": "x"}], [("a.lua", 99)]), "")


LEGAL_PAGE = Path(__file__).resolve().parents[2] / "frontend-react/src/pages/Legal.tsx"
LANGUAGES = {"lua": "Lua", "js": "JavaScript", "html": "HTML", "htm": "HTML", "css": "CSS", "json": "JSON"}


def privacy_section(heading):
    """One section's text from the Privacy Policy (pages/Legal.tsx), or ''."""
    privacy = LEGAL_PAGE.read_text().split("privacy: {", 1)[1]
    found = re.search(r"\['" + re.escape(heading) + r"', '((?:[^'\\]|\\.)*)'\]", privacy)
    return found.group(1) if found else ""


class PrivacyPolicyTest(unittest.TestCase):
    """Until 2026-10-09 the Privacy Policy never said that Fix my script sends a
    resource's code to Anthropic, which files stay in the browser, or that an
    Asset Escrow resource is refused."""

    def test_the_policy_describes_what_a_fix_sends(self):
        text = privacy_section("Fix my script")
        for ext in sorted(fix_input.CODE_EXTENSIONS):
            self.assertIn(LANGUAGES[ext], text)
        for fact in ("sent to Anthropic", "stay in your browser", "Asset Escrow", "never run"):
            self.assertIn(fact, text)


class ErrorLocationCostTest(unittest.TestCase):
    def test_a_long_run_of_path_characters_is_read_once(self):
        import time
        started = time.perf_counter()
        self.assertEqual(fix_input.error_locations("a" * 8000 + "\n" + "x/" * 4000, ["client.lua"]), [])
        self.assertLess(time.perf_counter() - started, 0.3)

    def test_a_location_is_still_found(self):
        self.assertEqual(fix_input.error_locations("@shop/client/main.lua:12: attempt to index nil",
                                                   ["client/main.lua"]), [("client/main.lua", 12)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
