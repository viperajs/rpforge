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
from script_validator import validate_qbox_file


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

    def test_multi_file_paste_charges_one_advanced_price_not_per_file(self):
        code = (
            "-- === fxmanifest.lua ===\nfx_version 'cerulean'\n\n"
            "-- === server.lua ===\nprint('s')\n\n"
            "-- === client.lua ===\nprint('c')\n\n"
            "-- === config.lua ===\nConfig = {}"
        )
        with mock.patch.object(main, "convert_script",
                               mock.AsyncMock(return_value=self._multi_output("claude-opus-4-8", n=4))) as m:
            res = self.client.post("/generate/convert", json={
                "code": code, "from_framework": "ESX", "to_framework": "QBCore",
            })
        self.assertEqual(res.status_code, 200, res.text)
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 1)  # 5 − 4, ONE charge regardless of 4 files
        g = self.db.query(Generation).one()
        self.assertEqual(g.credits_charged, 4)
        self.assertEqual(g.model, "claude-opus-4-8")
        # convert_script was invoked with the Advanced model id, not Standard.
        called_model = m.call_args.kwargs.get("model")
        self.assertEqual(called_model, "claude-opus-4-8")

    def test_multi_file_insufficient_credits_blocked_before_model_call(self):
        self.user.credits = 2  # enough for Standard, not Advanced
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


# ─── whole-resource conversion prompt — factual accuracy ───────────────────

class ConvertPromptGradeTest(unittest.TestCase):
    """The multi-file convert prompt used to tell the model that job grades are
    "NUMBERS in Qbox and STRINGS in QBCore/ESX". The verified FRAMEWORK API
    REFERENCE in ai/prompts/scriptforge_system.md says the opposite for two of
    the three: QBCore's `job.grade.level` and ESX's `xPlayer.job.grade` are both
    NUMBERS, and the pre-submit checklist requires "no string job-grade
    comparison on any framework". Acting on the old bullet meant converting a
    working numeric job gate into a string comparison — the gate on every
    job-restricted action in the resource. These assertions pin the prompt to
    the reference, not to prose."""

    def setUp(self):
        self.instructions = ai_generator._CONVERT_MULTI_INSTRUCTIONS

    def test_does_not_claim_qbcore_or_esx_grades_are_strings(self):
        self.assertNotIn("STRINGS in QBCore", self.instructions)
        self.assertNotIn("strings in QBCore", self.instructions)

    def test_states_the_level_is_numeric_on_every_framework(self):
        self.assertIn("NUMBER on all three frameworks", self.instructions)

    def test_names_the_real_difference_which_is_the_path(self):
        # ESX is flat, QBCore/Qbox nest the level under `grade`.
        self.assertIn("xPlayer.job.grade", self.instructions)
        self.assertIn("job.grade.level", self.instructions)

    def test_rendered_prompt_carries_the_rule(self):
        files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'"},
                 {"name": "server.lua", "content": "-- x"}]
        prompt = ai_generator._multi_convert_prompt(files, "QBCore", "Qbox")
        self.assertIn("NUMBER on all three frameworks", prompt)
        self.assertNotIn("STRINGS in QBCore", prompt)


class QboxGradeValidatorMessageTest(unittest.TestCase):
    """The validator's own correction text is fed back to the model on the
    retry, so it must not reintroduce the claim the prompt just dropped."""

    def test_message_flags_the_error_without_claiming_qbcore_uses_strings(self):
        errors = validate_qbox_file("server.lua", "if job.grade.name == 'boss' then end")
        self.assertTrue(errors, "expected the quoted-grade rule to fire")
        joined = " ".join(errors)
        self.assertIn("NUMBER", joined)
        self.assertNotIn("unlike QBCore", joined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
