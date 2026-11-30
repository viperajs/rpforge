"""Unit tests for the usable-output credit gate (FIX 2, 2026-07-09).

The bug: parse_script_output never fails — unrecognised delimiters collapse the
whole response into one blob file, and an empty response becomes one empty
file — while _save_generation charged on 'output is not None' alone. Result:
garbage/empty model output was charged as success (real case: generation #64,
28k chars in a single 'fxmanifest.lua').

The fix: generators raise UnusableOutputError unless the parsed output has a
non-empty fxmanifest.lua plus at least one more non-empty file (scripts) or any
non-empty file (conversions); every failure path records the attempt without
charging and tells the user "No credit was charged."

Run directly:  python3 tests/test_deduction_usability.py
"""
import asyncio
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import httpx
from fastapi.testclient import TestClient

from models import Base, User, Generation, get_db
from auth import get_current_user
from script_validator import has_usable_files
import ai_generator
import main


def make_session():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


GOOD_RAW = """=== fxmanifest.lua ===
fx_version 'cerulean'
game 'gta5'
client_script 'client.lua'

=== client.lua ===
print('hi')
"""

# What generation #64 looked like: one giant blob under a single filename.
BLOB_RAW = "=== fxmanifest.lua ===\n" + ("fx_version 'cerulean'\ngame 'gta5'\n" + "x = 1\n" * 50)


# ─── has_usable_files ─────────────────────────────────────────────────────────

class HasUsableFilesTest(unittest.TestCase):
    def _f(self, name, content):
        return {"name": name, "language": "lua", "content": content}

    def test_empty_list(self):
        self.assertFalse(has_usable_files([]))

    def test_single_empty_fallback_file(self):
        # parse_script_output('') → one output.lua with empty content
        self.assertFalse(has_usable_files([self._f("output.lua", "")]))

    def test_prose_blob_without_fxmanifest(self):
        self.assertFalse(has_usable_files([self._f("output.lua", "Sorry, here is prose")]))

    def test_single_blob_named_fxmanifest(self):
        # generation #64: everything in one fxmanifest.lua → not usable
        self.assertFalse(has_usable_files([self._f("fxmanifest.lua", "x" * 28000)]))

    def test_fxmanifest_plus_empty_second_file(self):
        files = [self._f("fxmanifest.lua", "game 'gta5'"), self._f("client.lua", "   ")]
        self.assertFalse(has_usable_files(files))

    def test_fxmanifest_plus_real_file(self):
        files = [self._f("fxmanifest.lua", "game 'gta5'"), self._f("client.lua", "print('x')")]
        self.assertTrue(has_usable_files(files))

    def test_convert_single_file_ok(self):
        self.assertTrue(has_usable_files([self._f("output.lua", "print('x')")], require_fxmanifest=False))

    def test_convert_empty_not_ok(self):
        self.assertFalse(has_usable_files([self._f("output.lua", "")], require_fxmanifest=False))


# ─── Generator-level: unusable output raises ──────────────────────────────────

class GeneratorRaisesTest(unittest.TestCase):
    def _gen(self, raw, truncated=False):
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(return_value=(raw, truncated, {}))):
            return asyncio.get_event_loop().run_until_complete(
                ai_generator.generate_script("test", "QBCore", "")
            )

    def test_empty_model_output_raises(self):
        with self.assertRaises(ai_generator.UnusableOutputError):
            self._gen("")

    def test_single_blob_raises(self):
        # truncated=True skips the validation retry, so only one model call
        with self.assertRaises(ai_generator.UnusableOutputError):
            self._gen(BLOB_RAW, truncated=True)

    def test_good_output_returns(self):
        out = self._gen(GOOD_RAW)
        names = [f["name"] for f in out["files"]]
        self.assertIn("fxmanifest.lua", names)
        self.assertIn("client.lua", names)

    def test_truncated_output_raises_and_is_not_charged(self):
        # Truncation means the resource was cut off — even with parseable files,
        # it is not runnable output, so it raises UnusableOutputError (which the
        # endpoint records at 0 credits) rather than returning a chargeable result.
        with self.assertRaises(ai_generator.UnusableOutputError):
            self._gen(GOOD_RAW, truncated=True)

    def test_convert_empty_raises(self):
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(return_value=("", False, {}))):
            with self.assertRaises(ai_generator.UnusableOutputError):
                asyncio.get_event_loop().run_until_complete(
                    ai_generator.convert_script("x", "ESX", "QBCore")
                )


# ─── Endpoint-level: charge only on usable output ─────────────────────────────

class EndpointChargingTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user = User(email="gate@test.io", password_hash="x",
                         credits=5, generations_used=0, email_verified=True)
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)
        self.user_id = self.user.id

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def _credits(self):
        return self.db.query(User.credits).filter(User.id == self.user_id).scalar()

    def _post_script(self):
        return self.client.post("/generate/script", json={
            "description": "a hud", "framework": "QBCore", "features": "",
        })

    def _assert_failed_no_charge(self, res):
        self.assertEqual(res.status_code, 500)
        self.assertIn("No credit was charged", res.json()["detail"])
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 5)
        gen = self.db.query(Generation).one()
        self.assertIsNone(gen.output)

    def test_model_error_no_charge_and_message(self):
        with mock.patch.object(main, "generate_script",
                               mock.AsyncMock(side_effect=RuntimeError("model exploded"))):
            self._assert_failed_no_charge(self._post_script())

    def test_timeout_no_charge(self):
        with mock.patch.object(main, "generate_script",
                               mock.AsyncMock(side_effect=httpx.ReadTimeout("timed out"))):
            self._assert_failed_no_charge(self._post_script())

    def test_unusable_output_no_charge(self):
        with mock.patch.object(main, "generate_script",
                               mock.AsyncMock(side_effect=ai_generator.UnusableOutputError(
                                   "the model did not return a usable resource"))):
            res = self._post_script()
            self._assert_failed_no_charge(res)
            self.assertIn("usable resource", res.json()["detail"])

    def test_success_charges_exactly_one(self):
        output = {"title": "hud", "framework": "QBCore", "files": [
            {"name": "fxmanifest.lua", "language": "lua", "content": "game 'gta5'"},
            {"name": "client.lua", "language": "lua", "content": "print('x')"},
        ], "truncated": False}
        with mock.patch.object(main, "generate_script",
                               mock.AsyncMock(return_value=output)):
            res = self._post_script()
        self.assertEqual(res.status_code, 200)
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 4)

    def test_invalid_manifest_after_retry_refunds_credit(self):
        raw = GOOD_RAW.replace("game 'gta5'", "game 'invalid_game'")
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(return_value=(raw, False, {"output_tokens": 7}))) as call:
            res = self._post_script()
        self._assert_failed_no_charge(res)
        self.assertIn("failed validation", res.json()["detail"])
        self.assertEqual(call.call_count, 2)

    def test_invalid_stream_result_refunds_credit(self):
        raw = GOOD_RAW.replace("game 'gta5'", "game 'invalid_game'")

        async def fake_stream(*args, **kwargs):
            yield "chunk", raw
            yield "final", {"raw": raw, "truncated": False, "usage": {"output_tokens": 7}}

        with mock.patch.object(ai_generator, "_claude_stream", fake_stream), mock.patch.object(
            ai_generator, "_claude_complete", mock.AsyncMock(return_value=(raw, False, {"output_tokens": 7}))
        ):
            res = self.client.post("/generate/script/stream", json={
                "description": "a hud", "framework": "QBCore",
            })
        self.assertEqual(res.status_code, 200)  # SSE headers precede model completion.
        self.assertIn('"error"', res.text)
        self.assertNotIn('"done"', res.text)
        # The stream closes its session when it ends, detaching self.user.
        self.assertEqual(self._credits(), 5)
        self.assertIsNone(self.db.query(Generation).one().output)

    def test_pro_output_limit_reports_cause_refunds_and_records_api_usage(self):
        self.user.credits = 10
        self.db.commit()
        usage = {"input_tokens": 978, "output_tokens": 16000,
                 "cache_creation_input_tokens": 44268, "cache_read_input_tokens": 0}

        async def fake_stream(*args, **kwargs):
            yield "final", {"raw": "", "truncated": True, "usage": usage}

        with mock.patch.object(ai_generator, "_claude_stream", fake_stream), mock.patch.object(
            ai_generator, "_claude_complete", mock.AsyncMock()
        ) as retry:
            res = self.client.post("/generate/script/stream", json={
                "description": "delivery job", "framework": "QBCore", "model": "pro",
            })
        self.assertEqual(res.status_code, 200)
        # What to do next (2026-10-28): it had said only that the limit was hit.
        # Since 2026-11-30: in parts, or a core first version — never a larger
        # tier to run the same request whole again.
        self.assertIn("too big to write in one go", res.text)
        self.assertIn("RPForge 2.0 reached its output limit before it finished", res.text)
        self.assertIn("Build it in parts, or build a core first version and add the rest as changes", res.text)
        self.assertNotIn("which writes more", res.text)
        self.assertNotIn("missing fxmanifest", res.text)
        self.assertNotIn('"done"', res.text)
        retry.assert_not_awaited()
        self.assertEqual(self._credits(), 10)
        gen = self.db.query(Generation).one()
        self.assertIsNone(gen.output)
        self.assertTrue(gen.failure.startswith("truncated: this script is too big"), gen.failure)
        self.assertEqual(gen.credits_charged, 0)
        self.assertEqual(gen.model, "claude-opus-5-5")
        import json
        self.assertEqual(json.loads(gen.token_usage), usage)

    def test_a_cut_off_build_or_update_says_what_fits(self):
        async def cut_off(*args, **kwargs):
            yield "final", {"raw": "", "truncated": True, "usage": {"output_tokens": 32768}}

        async def drain(events):
            with self.assertRaises(ai_generator.UnusableOutputError) as caught:
                async for _ in events:
                    pass
            return caught.exception

        def run(events):
            # A loop of its own: asyncio.run would leave the thread without the
            # current loop the get_event_loop() tests above rely on.
            loop = asyncio.new_event_loop()
            try:
                return loop.run_until_complete(drain(events))
            finally:
                loop.close()

        with mock.patch.object(ai_generator, "_claude_stream", cut_off):
            build = run(ai_generator.stream_generate_script("a delivery job", "QBCore", model="claude-sonnet-5-5"))
            update = run(ai_generator.stream_edit_script(
                [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'"}], "a delivery job", "QBCore",
                model="claude-sonnet-5-5"))
        self.assertEqual((build.category, update.category), ("truncated", "truncated"))
        self.assertIn("Build it in parts, or build a core first version and add the rest as changes", str(build))
        self.assertNotIn("pick Advanced", str(build))
        # An update writes every file again: in parts, or a smaller change.
        self.assertIn("an update writes every file anew", str(update))
        self.assertIn("Build the update in parts, or ask for a smaller change", str(update))

    def test_empty_expand_prompt_no_charge(self):
        with mock.patch.object(main, "expand_script_prompt",
                               mock.AsyncMock(return_value={"prompt": "  ", "framework": "QBCore"})):
            res = self.client.post("/generate/expand-prompt",
                                   json={"idea": "a hud", "framework": "QBCore"})
        self.assertEqual(res.status_code, 500)
        self.assertIn("No credit was charged", res.json()["detail"])
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 5)

    def test_empty_lore_sections_no_charge(self):
        empty = {"title": "x", "sections": [{"heading": "Output", "content": "  "}],
                 "tags": [], "word_count": 0, "raw": "  "}
        with mock.patch.object(main, "generate_gang_lore",
                               mock.AsyncMock(return_value=empty)):
            res = self.client.post("/generate/lore", json={
                "name": "a", "zone": "b", "style": "c", "tone": "d",
            })
        self.assertEqual(res.status_code, 500)
        self.assertIn("No credit was charged", res.json()["detail"])
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
