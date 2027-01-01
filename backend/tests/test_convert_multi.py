"""Tests for whole-resource Framework Converter (2026-08-07).

Covers:
  - zip_extract.py: safe extraction, path-traversal/extension/size rejection
  - ai_generator: multi-file paste detection (is_multi_file_convert)
  - /generate/convert: single-file paste stays 1 credit / Standard (unchanged);
    multi-file paste is 1 charge at Advanced's price, never per-file
  - /generate/convert/zip: same tier rule via an uploaded zip; malicious/empty
    zips are rejected before any credit check or model call
  - truncated/incomplete conversions charge nothing, on either mode

Run directly:  python3 tests/test_convert_multi.py
"""
import io
import os
import sys
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User, Generation, get_db
from auth import get_current_user
import ai_generator
import main
from zip_extract import extract_zip_files, serialize_files_as_blocks, ZipExtractionError


def make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def make_zip(entries: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return buf.getvalue()


# ─── zip_extract ────────────────────────────────────────────────────────────

class ZipExtractTest(unittest.TestCase):
    def test_extracts_whitelisted_files(self):
        data = make_zip({
            "fxmanifest.lua": "fx_version 'cerulean'",
            "server.lua": "print('server')",
            "client.lua": "print('client')",
        })
        files = extract_zip_files(data)
        names = sorted(f["name"] for f in files)
        self.assertEqual(names, ["client.lua", "fxmanifest.lua", "server.lua"])

    def test_fxmanifest_sorted_first(self):
        data = make_zip({"zzz.lua": "a", "fxmanifest.lua": "b"})
        files = extract_zip_files(data)
        self.assertEqual(files[0]["name"], "fxmanifest.lua")

    def test_strips_common_top_level_folder(self):
        data = make_zip({
            "my-resource-main/fxmanifest.lua": "fx",
            "my-resource-main/server.lua": "s",
        })
        files = extract_zip_files(data)
        names = sorted(f["name"] for f in files)
        self.assertEqual(names, ["fxmanifest.lua", "server.lua"])

    def test_root_level_resource_keeps_its_own_subfolder(self):
        # Only html/ has a slash — that is the resource's own NUI folder, not a
        # wrapper; stripping it would orphan the manifest's ui_page.
        data = make_zip({
            "fxmanifest.lua": "ui_page 'html/index.html'",
            "client.lua": "c",
            "html/index.html": "<p>",
            "html/style.css": "p{}",
        })
        names = sorted(f["name"] for f in extract_zip_files(data))
        self.assertEqual(names, ["client.lua", "fxmanifest.lua", "html/index.html", "html/style.css"])

    def test_nested_wrapper_stripped_to_the_manifest_folder(self):
        data = make_zip({
            "repo-main/[qb]/qb-lab/fxmanifest.lua": "fx",
            "repo-main/[qb]/qb-lab/html/index.html": "<p>",
        })
        names = sorted(f["name"] for f in extract_zip_files(data))
        self.assertEqual(names, ["fxmanifest.lua", "html/index.html"])

    def test_skips_disallowed_extensions_silently(self):
        data = make_zip({
            "fxmanifest.lua": "fx",
            "server.lua": "s",
            "banner.png": "\x89PNG...",
        })
        files = extract_zip_files(data)
        names = [f["name"] for f in files]
        self.assertNotIn("banner.png", names)
        self.assertEqual(len(files), 2)

    def test_skips_macosx_and_dsstore_junk(self):
        data = make_zip({
            "fxmanifest.lua": "fx",
            "server.lua": "s",
            "__MACOSX/._server.lua": "junk",
            ".DS_Store": "junk",
        })
        files = extract_zip_files(data)
        names = [f["name"] for f in files]
        self.assertNotIn("__MACOSX/._server.lua", names)
        self.assertNotIn(".DS_Store", names)

    def test_rejects_path_traversal(self):
        data = make_zip({"fxmanifest.lua": "fx", "../../etc/passwd.lua": "evil"})
        with self.assertRaises(ZipExtractionError):
            extract_zip_files(data)

    def test_rejects_absolute_path(self):
        data = make_zip({"fxmanifest.lua": "fx"})
        # zipfile normalises absolute paths on write; construct one directly.
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr(zipfile.ZipInfo("/etc/passwd.lua"), "evil")
            zf.writestr("fxmanifest.lua", "fx")
        with self.assertRaises(ZipExtractionError):
            extract_zip_files(buf.getvalue())

    def test_rejects_file_over_per_file_cap(self):
        data = make_zip({"fxmanifest.lua": "fx", "huge.lua": "x" * (1_000_001)})
        with self.assertRaises(ZipExtractionError):
            extract_zip_files(data)

    def test_rejects_total_over_cap(self):
        entries = {"fxmanifest.lua": "fx"}
        # Several files each under the per-file cap but over the total cap.
        for i in range(5):
            entries[f"file{i}.lua"] = "x" * 500_000
        data = make_zip(entries)
        with self.assertRaises(ZipExtractionError):
            extract_zip_files(data)

    def test_rejects_zip_with_no_files(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w"):
            pass
        with self.assertRaises(ZipExtractionError):
            extract_zip_files(buf.getvalue())

    def test_rejects_zip_with_only_disallowed_extensions(self):
        data = make_zip({"readme.png": "junk", "logo.exe": "junk"})
        with self.assertRaises(ZipExtractionError):
            extract_zip_files(data)

    def test_rejects_not_a_zip(self):
        with self.assertRaises(ZipExtractionError):
            extract_zip_files(b"not a zip file at all")

    def test_serialize_matches_delimited_format(self):
        files = [{"name": "fxmanifest.lua", "content": "fx"}, {"name": "server.lua", "content": "s"}]
        text = serialize_files_as_blocks(files)
        self.assertIn("=== fxmanifest.lua ===\nfx", text)
        self.assertIn("=== server.lua ===\ns", text)


# ─── multi-file paste detection ────────────────────────────────────────────

class MultiFileDetectionTest(unittest.TestCase):
    def test_single_file_plain_paste_is_not_multi(self):
        self.assertFalse(ai_generator.is_multi_file_convert("ESX = nil\nprint('hi')"))

    def test_single_delimited_block_is_not_multi(self):
        code = "-- === server.lua ===\nprint('hi')"
        self.assertFalse(ai_generator.is_multi_file_convert(code))

    def test_two_delimited_blocks_is_multi(self):
        code = "-- === fxmanifest.lua ===\nfx_version 'cerulean'\n\n-- === server.lua ===\nprint('hi')"
        self.assertTrue(ai_generator.is_multi_file_convert(code))
        files = ai_generator._detect_convert_files(code)
        self.assertEqual(len(files), 2)

    def test_folder_wrapped_paste_reaches_the_model_at_resource_root(self):
        # A zip made by Finder/Explorer/GitHub arrives as 'qb-lab/...' names.
        code = ("=== qb-lab/fxmanifest.lua ===\nclient_script 'client.lua'\n\n"
                "=== qb-lab/client.lua ===\nprint(1)\n\n=== qb-lab/html/index.html ===\n<p>")
        names = [f["name"] for f in ai_generator._detect_convert_files(code)]
        self.assertEqual(names, ["fxmanifest.lua", "client.lua", "html/index.html"])

    def test_a_files_own_section_comments_are_not_files(self):
        """The model-output parser read '-- === Config ===' as a file header: one
        Lua file with two section comments was priced as a whole resource
        (Advanced) and split into files named Config and Events, the lines
        above the first comment lost before the model saw them."""
        code = ("local QBCore = exports['qb-core']:GetCoreObject()\nlocal cooldown = {}\n"
                "-- === Config ===\nConfig = {}\nConfig.Price = 100\n"
                "-- === Events ===\nRegisterNetEvent('shop:buy', function() end)\n")
        self.assertFalse(ai_generator.is_multi_file_convert(code))
        self.assertEqual(ai_generator._detect_convert_files(code), [])

    def test_section_comments_inside_a_resource_stay_in_their_file(self):
        client = "local QBCore = exports['qb-core']:GetCoreObject()\n-- === Config ===\nlocal price = 5\n"
        code = serialize_files_as_blocks([{"name": "fxmanifest.lua", "content": "client_script 'client.lua'\n"},
                                          {"name": "client.lua", "content": client}])
        files = ai_generator._detect_convert_files(code)
        self.assertEqual([f["name"] for f in files], ["fxmanifest.lua", "client.lua"])
        self.assertEqual(files[1]["content"], client.rstrip("\n"))

    def test_a_readme_reaches_the_model_as_written(self):
        """The model-output cleanup ran on the user's files: a README lost its
        '## Installation' section and everything after it, its code fences,
        '---' rules and '> ' notes."""
        readme = ("# Shop\n\n> Requires ox_lib.\n\n---\n\n## Installation\n\n```cfg\nensure shop\n```\n\n"
                  "## Config\nEdit config.lua.\n")
        code = serialize_files_as_blocks([{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\n"},
                                          {"name": "README.md", "content": readme}])
        files = ai_generator._detect_convert_files(code)
        self.assertEqual(files[1]["content"], readme.rstrip("\n"))

    def test_header_detection_is_linear_on_long_whitespace_runs(self):
        # Was cubic: 2000 chars took 3.6s, 20k about an hour — on the single
        # API worker, before the credit gate.
        import time
        for code in ("=== " + " " * 20000 + "x",
                     "=== a.lua ===\n1\n=== b.lua ===\n=== " + " " * 20000 + "x.lua",
                     "=== " + "a " * 10000):
            start = time.perf_counter()
            ai_generator.is_multi_file_convert(code)
            ai_generator.parse_script_output(code)
            self.assertLess(time.perf_counter() - start, 0.5)


# ─── /generate/convert (paste) — tier + credit rules ───────────────────────

class ConvertPasteEndpointTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user = User(email="conv@test.io", password_hash="x",
                         credits=5, generations_used=0, email_verified=True)
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(main.app)
        from rate_limit import generate_user_limiter, generate_ip_limiter
        generate_user_limiter.reset()
        generate_ip_limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def _single_output(self, model):
        return {"title": "conv", "from_framework": "ESX", "to_framework": "QBCore",
                "files": [{"name": "output.lua", "language": "lua", "content": "print(1)"}],
                "truncated": False, "validated": True, "validation_errors": [],
                "model": model, "usage": {"output_tokens": 50}}

    def _multi_output(self, model, n=3):
        files = [{"name": "fxmanifest.lua", "language": "lua", "content": "game 'gta5'"}] + [
            {"name": f"f{i}.lua", "language": "lua", "content": f"print({i})"} for i in range(n - 1)
        ]
        return {"title": "conv", "from_framework": "ESX", "to_framework": "QBCore",
                "files": files, "truncated": False, "validated": True, "validation_errors": [],
                "model": model, "usage": {"output_tokens": 500}}

    def test_single_file_paste_charges_one_standard_credit(self):
        with mock.patch.object(main, "convert_script",
                               mock.AsyncMock(return_value=self._single_output("claude-sonnet-4-6"))):
            res = self.client.post("/generate/convert", json={
                "code": "ESX = nil\nprint('hi')",
                "from_framework": "ESX", "to_framework": "QBCore",
            })
        self.assertEqual(res.status_code, 200, res.text)
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 4)  # 5 − 1
        g = self.db.query(Generation).one()
        self.assertEqual(g.credits_charged, 1)
        self.assertEqual(g.model, "claude-sonnet-4-6")

    def test_multi_file_paste_charges_one_resource_price_not_per_file(self):
        code = (
            "-- === fxmanifest.lua ===\nfx_version 'cerulean'\n\n"
            "-- === server.lua ===\nprint('s')\n\n"
            "-- === client.lua ===\nprint('c')\n\n"
            "-- === config.lua ===\nConfig = {}"
        )
        with mock.patch.object(main, "convert_script",
                               mock.AsyncMock(return_value=self._multi_output("claude-sonnet-5-6", n=4))) as m:
            res = self.client.post("/generate/convert", json={
                "code": code, "from_framework": "ESX", "to_framework": "QBCore",
            })
        self.assertEqual(res.status_code, 200, res.text)
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 1)  # 5 − 4, ONE charge regardless of 4 files
        g = self.db.query(Generation).one()
        self.assertEqual(g.credits_charged, 4)
        self.assertEqual((g.model, g.tier), ("claude-sonnet-5-6", "plus"))
        # convert_script was invoked with Pro's model id, not Standard's.
        called_model = m.call_args.kwargs.get("model")
        self.assertEqual(called_model, "claude-sonnet-5-6")

    def test_multi_file_insufficient_credits_blocked_before_model_call(self):
        self.user.credits = 2  # enough for one file, not for a whole resource
        self.db.commit()
        code = "-- === a.lua ===\nprint(1)\n\n-- === b.lua ===\nprint(2)"
        with mock.patch.object(main, "convert_script",
                               mock.AsyncMock(return_value=self._multi_output("claude-opus-4-8"))) as m:
            res = self.client.post("/generate/convert", json={
                "code": code, "from_framework": "ESX", "to_framework": "QBCore",
            })
        self.assertEqual(res.status_code, 402)
        self.assertEqual(res.json()["detail"]["required"], 4)
        m.assert_not_called()
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 2)  # untouched
        self.assertEqual(self.db.query(Generation).count(), 0)

    def test_truncated_multi_file_conversion_charges_nothing(self):
        code = "-- === a.lua ===\nprint(1)\n\n-- === b.lua ===\nprint(2)"
        err = ai_generator.UnusableOutputError(
            "the converted resource is incomplete — the response hit the model's output-token ceiling",
            usage={"output_tokens": 32000}, model="claude-opus-4-8",
        )
        with mock.patch.object(main, "convert_script", mock.AsyncMock(side_effect=err)):
            res = self.client.post("/generate/convert", json={
                "code": code, "from_framework": "ESX", "to_framework": "QBCore",
            })
        self.assertEqual(res.status_code, 500)
        self.assertIn("No credit was charged", res.json()["detail"])
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 5)  # untouched
        g = self.db.query(Generation).one()
        self.assertEqual(g.credits_charged, 0)
        self.assertEqual(g.model, "claude-opus-4-8")  # spend still recorded for admin costs


# ─── /generate/convert/zip — extraction + tier rules ───────────────────────

class ConvertZipEndpointTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user = User(email="convzip@test.io", password_hash="x",
                         credits=5, generations_used=0, email_verified=True)
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(main.app)
        from rate_limit import generate_user_limiter, generate_ip_limiter
        generate_user_limiter.reset()
        generate_ip_limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def _multi_output(self):
        return {"title": "conv", "from_framework": "ESX", "to_framework": "QBCore",
                "files": [
                    {"name": "fxmanifest.lua", "language": "lua", "content": "game 'gta5'"},
                    {"name": "server.lua", "language": "lua", "content": "print('s')"},
                ], "truncated": False, "validated": True, "validation_errors": [],
                "model": "claude-opus-4-8", "usage": {"output_tokens": 400}}

    def test_valid_zip_charges_advanced_price(self):
        data = make_zip({
            "fxmanifest.lua": "fx_version 'cerulean'",
            "server.lua": "print('server')",
            "client.lua": "print('client')",
        })
        with mock.patch.object(main, "convert_script",
                               mock.AsyncMock(return_value=self._multi_output())):
            res = self.client.post(
                "/generate/convert/zip",
                data={"from_framework": "ESX", "to_framework": "QBCore"},
                files={"file": ("resource.zip", data, "application/zip")},
            )
        self.assertEqual(res.status_code, 200, res.text)
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 1)  # 5 − 4
        g = self.db.query(Generation).one()
        self.assertEqual(g.credits_charged, 4)

    def test_path_traversal_in_zip_rejected_before_any_charge(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("fxmanifest.lua", "fx")
            zf.writestr("../../evil.lua", "evil")
        with mock.patch.object(main, "convert_script", mock.AsyncMock()) as m:
            res = self.client.post(
                "/generate/convert/zip",
                data={"from_framework": "ESX", "to_framework": "QBCore"},
                files={"file": ("resource.zip", buf.getvalue(), "application/zip")},
            )
        self.assertEqual(res.status_code, 400)
        m.assert_not_called()
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 5)  # untouched
        self.assertEqual(self.db.query(Generation).count(), 0)  # never even recorded

    def test_zip_with_no_convertible_files_rejected(self):
        data = make_zip({"logo.png": "junk"})
        with mock.patch.object(main, "convert_script", mock.AsyncMock()) as m:
            res = self.client.post(
                "/generate/convert/zip",
                data={"from_framework": "ESX", "to_framework": "QBCore"},
                files={"file": ("resource.zip", data, "application/zip")},
            )
        self.assertEqual(res.status_code, 400)
        m.assert_not_called()
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 5)

    def test_single_file_zip_charges_standard_not_advanced(self):
        data = make_zip({"server.lua": "print('only one file')"})
        single_output = {"title": "conv", "from_framework": "ESX", "to_framework": "QBCore",
                         "files": [{"name": "server.lua", "language": "lua", "content": "print(1)"}],
                         "truncated": False, "validated": True, "validation_errors": [],
                         "model": "claude-sonnet-4-6", "usage": {"output_tokens": 50}}
        with mock.patch.object(main, "convert_script",
                               mock.AsyncMock(return_value=single_output)):
            res = self.client.post(
                "/generate/convert/zip",
                data={"from_framework": "ESX", "to_framework": "QBCore"},
                files={"file": ("resource.zip", data, "application/zip")},
            )
        self.assertEqual(res.status_code, 200, res.text)
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 4)  # 5 − 1, Standard price


# ─── conversion rules + files the upload never carried ─────────────────────

QB_MANIFEST = """fx_version 'cerulean'
game 'gta5'
lua54 'yes'

shared_script 'config.lua'
client_script 'client.lua'
server_script 'server.lua'
ui_page 'html/index.html'
files { 'html/index.html', 'html/img/logo.png', 'html/sounds/click.ogg', 'html/fonts/*.ttf' }

dependency 'qb-core'
"""

QB_RESOURCE_ZIP = {
    "mechanic-repair-menu/fxmanifest.lua": QB_MANIFEST,
    "mechanic-repair-menu/config.lua": "Config = { Job = 'mechanic', MinGrade = 0 }",
    "mechanic-repair-menu/client.lua": "RegisterNetEvent('mechanic-repair-menu:client:apply', function() end)",
    "mechanic-repair-menu/server.lua": (
        "local QBCore = exports['qb-core']:GetCoreObject()\n"
        "RegisterNetEvent('mechanic-repair-menu:server:repair', function() local src = source end)"
    ),
    "mechanic-repair-menu/html/index.html": "<!DOCTYPE html><html><body><img src='img/logo.png'></body></html>",
    # Only source files are uploaded: these never reach the model.
    "mechanic-repair-menu/html/img/logo.png": b"\x89PNG\r\n\x1a\n",
    "mechanic-repair-menu/html/sounds/click.ogg": b"OggS",
    "mechanic-repair-menu/html/fonts/ui.ttf": b"\x00\x01\x00\x00",
}

ESX_FILES = {
    "fxmanifest.lua": QB_MANIFEST.replace("'qb-core'", "'es_extended'"),
    "config.lua": "Config = { Job = 'mechanic', MinGrade = 0 }",
    "client.lua": "RegisterNetEvent('mechanic-repair-menu:client:apply', function() end)",
    "server.lua": (
        "local ESX = exports['es_extended']:getSharedObject()\n"
        "RegisterNetEvent('mechanic-repair-menu:server:repair', function() local src = source end)"
    ),
    "html/index.html": "<!DOCTYPE html><html><body><img src='img/logo.png'></body></html>",
}


def converted_raw(drop=()):
    """What the model returns for QB_RESOURCE_ZIP: every uploaded file, none of
    the assets that were never uploaded."""
    return "\n\n".join(f"=== {name} ===\n{body}" for name, body in ESX_FILES.items() if name not in drop)


def uploaded_code():
    return serialize_files_as_blocks(extract_zip_files(make_zip(QB_RESOURCE_ZIP)))


def run(coro):
    import asyncio
    return asyncio.get_event_loop().run_until_complete(coro)


class ConvertRulesPromptTest(unittest.TestCase):
    """The behaviour-preserving rules reach the model on BOTH paths: a single
    pasted file and a whole resource (zip or '=== file ===' paste)."""

    def prompts(self, note=""):
        single = ai_generator._single_convert_prompt(
            "local QBCore = exports['qb-core']:GetCoreObject()", "QBCore", "ESX", note)
        files = ai_generator._detect_convert_files(uploaded_code())
        multi = ai_generator._multi_convert_prompt(files, "QBCore", "ESX", note)
        return single, multi

    def test_rules_reach_single_file_and_whole_resource_prompts(self):
        for prompt in self.prompts():
            self.assertIn("framework port, not a rewrite", prompt)
            self.assertIn('add no gameplay restriction it does not have, such as "must be on foot"', prompt)
            self.assertIn("NetworkGetEntityOwner", prompt)
            self.assertIn("never merge them", prompt)
            self.assertIn("xPlayer.job.onDuty ~= false", prompt)
            self.assertIn("Never drop an on-duty check", prompt)
            self.assertIn("Do not read any Config key the source does not already read", prompt)
            self.assertIn("never inside `if GetResourceState(...) == 'started'`", prompt)
            self.assertIn("TriggerClientEvent('esx:showNotification', src, msg, type)", prompt)
            self.assertIn("QBCore 'primary' = ESX 'info'", prompt)
            self.assertIn("on ESX. Change the framework API calls and nothing else", prompt)

    def test_rules_come_before_the_code(self):
        single, multi = self.prompts()
        self.assertLess(single.index("not a rewrite"), single.index("```lua"))
        self.assertIn("Only this one file is converted", single)
        self.assertLess(multi.index("not a rewrite"), multi.index("\nFiles:\n"))
        self.assertNotIn("Only this one file is converted", multi)

    def test_note_sits_after_the_rules_and_before_the_code(self):
        single, multi = self.prompts(note="keep ox_inventory")
        for prompt, code_start in ((single, "```lua"), (multi, "\nFiles:\n")):
            note = prompt.index("keep ox_inventory")
            self.assertLess(prompt.index("not a rewrite"), note)
            self.assertLess(note, prompt.index(code_start))

    def test_a_column_is_renamed_in_the_lua_and_the_sql_or_in_neither(self):
        """The ESX heist (2026-08-25) asked for `identifier` in a table whose
        .sql still created `citizenid`: the prompt sent .sql files through
        unchanged and said nothing of their columns."""
        sql = {"name": "sql/install.sql", "content": "CREATE TABLE cooldowns (citizenid VARCHAR(50));"}
        multi = ai_generator._multi_convert_prompt(
            [{"name": "fxmanifest.lua", "content": QB_MANIFEST}, sql], "QBCore", "ESX")
        rule = "renamed in the .sql files too"
        self.assertIn(rule, multi)
        self.assertNotIn("UNCHANGED, verbatim", multi)
        self.assertIn(sql["content"], multi)
        # One file on its own: its .sql is not there to be changed with it.
        single = ai_generator._single_convert_prompt("print(1)", "QBCore", "ESX")
        self.assertIn("the column names of the resource's own tables", single)

    def test_job_grade_rule_matches_the_framework_api_reference(self):
        _, multi = self.prompts()
        # QBCore's runtime grade is a number (job.grade.level); only its
        # shared-jobs keys are strings.
        self.assertNotIn("STRINGS in QBCore/ESX", multi)
        self.assertIn("At runtime the grade is a NUMBER everywhere", multi)


class ConvertSystemPromptTest(unittest.TestCase):
    """ai/prompts/scriptforge_system.md is the system prompt every conversion
    runs under; it must not teach what the rules forbid."""

    @classmethod
    def setUpClass(cls):
        cls.text = ai_generator._PROMPT_PATH.read_text(encoding="utf-8")

    def test_esx_import_is_never_gated_on_resource_state(self):
        for line in self.text.splitlines():
            if "GetResourceState('es_extended')" in line:
                self.assertIn("never", line.lower(), line)

    def test_esx_on_duty_is_ported_not_dropped(self):
        self.assertNotIn("No onduty check", self.text)
        self.assertNotIn("Do NOT invent an onduty field", self.text)
        self.assertIn("`player.PlayerData.job.onduty` → `xPlayer.job.onDuty ~= false`", self.text)
        self.assertIn("xp.job.onDuty ~= false", self.text)  # ESX-A keeps QB-A's duty filter

    def test_esx_notify_keeps_its_type(self):
        self.assertIn("`TriggerClientEvent('esx:showNotification', src, msg, type)` — `'primary'` → `'info'`",
                      self.text)


class ConvertUploadedAssetsTest(unittest.TestCase):
    """A real resource zip carries images/sounds/fonts the converter never sees
    (only source files are uploaded). Its manifest still declares them — that
    must not make every conversion of it fail as incomplete."""

    def test_assets_never_uploaded_are_known_and_told_to_the_model(self):
        files = ai_generator._detect_convert_files(uploaded_code())
        self.assertEqual([f["name"] for f in files],
                         ["fxmanifest.lua", "client.lua", "config.lua", "html/index.html", "server.lua"])
        # Globs are left to FXServer; only concrete paths are listed.
        self.assertEqual(ai_generator._source_external_files(files),
                         ("html/img/logo.png", "html/sounds/click.ogg"))
        prompt = ai_generator._multi_convert_prompt(files, "QBCore", "ESX")
        self.assertIn("not part of this upload (only source files are uploaded): "
                      "html/img/logo.png, html/sounds/click.ogg. Keep those entries exactly as they are", prompt)

    def test_validator_skips_external_paths_only(self):
        from script_validator import find_missing_manifest_files, validate_script_files
        out = [{"name": n, "content": c} for n, c in ESX_FILES.items()]
        self.assertEqual(find_missing_manifest_files(out), ["html/img/logo.png", "html/sounds/click.ogg"])
        external = ("html/img/logo.png", "HTML/sounds/click.ogg")
        self.assertEqual(find_missing_manifest_files(out, external), [])
        self.assertFalse([e for e in validate_script_files(out, require_fxmanifest=False, external_files=external)
                          if "references" in e])

    def test_zip_with_assets_converts_and_readme_says_to_copy_them(self):
        fake = mock.AsyncMock(return_value=(converted_raw(), False, {"output_tokens": 900}))
        with mock.patch.object(ai_generator, "_claude_complete", fake):
            out = run(ai_generator.convert_script(uploaded_code(), "QBCore", "ESX", model="claude-opus-4-8"))
        names = [f["name"] for f in out["files"]]
        self.assertNotIn("html/img/logo.png", names)
        readme = next(f["content"] for f in out["files"] if f["name"] == "README.md")
        self.assertIn("## Files From Your Original Resource", readme)
        self.assertIn("- `html/img/logo.png`", readme)
        self.assertIn("- `html/sounds/click.ogg`", readme)
        self.assertNotIn("was not converted", readme)  # only assets are missing, no code
        self.assertLess(readme.index("## Files From Your Original Resource"), readme.index("## Installation"))

    def test_streamed_zip_conversion_takes_the_same_exemption(self):
        async def fake_stream(messages, model, total_files=None):
            yield "final", {"raw": converted_raw(), "truncated": False, "usage": {}}

        async def collect():
            return [e async for e in ai_generator.stream_convert_script(
                uploaded_code(), "QBCore", "ESX", model="claude-opus-4-8")]

        with mock.patch.object(ai_generator, "_claude_stream", fake_stream), \
             mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(return_value=(converted_raw(), False, {}))):
            events = run(collect())
        kind, result = events[-1]
        self.assertEqual(kind, "done")
        self.assertIn("README.md", [f["name"] for f in result["files"]])

    def test_a_file_whose_header_comment_mentions_installation_converts(self):
        """Audit 2026-12-09 (M2): the converted file keeps the user's
        `--[[ INSTALLATION: … ]]` header; it had been cut there and every
        conversion of such a resource failed (its model calls paid)."""
        header = "--[[\n    INSTALLATION:\n    1. ensure mechanic-repair-menu\n]]\n"
        raw = converted_raw(drop=("server.lua",)) + (
            "\n\n=== server.lua ===\n" + header + ESX_FILES["server.lua"] +
            "\n\nINSTALLATION:\nensure mechanic-repair-menu\n")
        fake = mock.AsyncMock(return_value=(raw, False, {"output_tokens": 900}))
        with mock.patch.object(ai_generator, "_claude_complete", fake):
            out = run(ai_generator.convert_script(uploaded_code(), "QBCore", "ESX", model="claude-opus-4-8"))
        server = next(f["content"] for f in out["files"] if f["name"] == "server.lua")
        self.assertEqual(server, header + ESX_FILES["server.lua"])
        self.assertEqual(fake.await_count, 1)                       # no correction call was needed

    def test_uploaded_file_the_model_dropped_still_fails(self):
        # client.lua WAS uploaded: a conversion without it is incomplete and
        # must not be charged, exemption or not.
        fake = mock.AsyncMock(return_value=(converted_raw(drop=("client.lua",)), False, {}))
        with mock.patch.object(ai_generator, "_claude_complete", fake):
            with self.assertRaises(ai_generator.UnusableOutputError) as ctx:
                run(ai_generator.convert_script(uploaded_code(), "QBCore", "ESX", model="claude-opus-4-8"))
        self.assertIn("client.lua", str(ctx.exception))
        self.assertNotIn("logo.png", str(ctx.exception))

    def test_code_file_left_out_of_the_upload_is_flagged_in_the_readme(self):
        entries = {k: v for k, v in QB_RESOURCE_ZIP.items() if not k.endswith("client.lua")}
        code = serialize_files_as_blocks(extract_zip_files(make_zip(entries)))
        fake = mock.AsyncMock(return_value=(converted_raw(drop=("client.lua",)), False, {}))
        with mock.patch.object(ai_generator, "_claude_complete", fake):
            out = run(ai_generator.convert_script(code, "QBCore", "ESX", model="claude-opus-4-8"))
        readme = next(f["content"] for f in out["files"] if f["name"] == "README.md")
        self.assertIn("- `client.lua`", readme)
        self.assertIn("`client.lua` is code that was not converted", readme)

    def test_pasted_manifest_alone_converts(self):
        # Single-file mode: none of the files a pasted manifest declares is
        # part of the input, so none is expected back.
        self.assertFalse(ai_generator.is_multi_file_convert(QB_MANIFEST))
        self.assertIn("client.lua", ai_generator._single_convert_external(QB_MANIFEST))
        self.assertEqual(ai_generator._single_convert_external("print('server')"), ())
        raw = "=== fxmanifest.lua ===\n" + ESX_FILES["fxmanifest.lua"]
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(return_value=(raw, False, {}))):
            out = run(ai_generator.convert_script(QB_MANIFEST, "QBCore", "ESX"))
        self.assertEqual([f["name"] for f in out["files"]], ["fxmanifest.lua"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
