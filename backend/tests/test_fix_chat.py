"""Fix my script (2026-10-08): the fixer's model call, its checks and retry
(ai_generator.stream_fix_script), and the chat endpoint that charges for it
(action "fix" on /chat/conversations/{id}/message).

The Anthropic client is faked — nothing here calls the API.

Run directly:  python3 tests/test_fix_chat.py
"""
import asyncio
import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import ai_generator
import fix_input
import main
import model_tiers
import rate_limit
from auth import get_current_user
from models import Base, ChatMessage, Conversation, Generation, User, get_db

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "fix"
CONSOLE = (FIXTURE / "qb-broken-shop.console.txt").read_text()


def fixture_files():
    root = FIXTURE / "qb-broken-shop"
    return [{"name": p.name, "content": p.read_text(), "encoding": "utf-8"} for p in sorted(root.iterdir())]


GOOD_ANSWER = """WHAT WAS WRONG
- server.lua line 1: qb-core has no export GetCoreObjects (the export is GetCoreObject), so the server script stops at its first line.
- client.lua line 11: the `if IsControlJustPressed` block is never closed, so client.lua doesn't load at all.

WHAT I CHANGED
- server.lua: GetCoreObjects → GetCoreObject.
- client.lua: closed the if block with `end`.

=== server.lua ===
<<<<<<< SEARCH
local QBCore = exports['qb-core']:GetCoreObjects()
=======
local QBCore = exports['qb-core']:GetCoreObject()
>>>>>>> REPLACE

=== client.lua ===
<<<<<<< SEARCH
                TriggerServerEvent('qb-broken-shop:server:buy', 1)
        end
        Wait(sleep)
=======
                TriggerServerEvent('qb-broken-shop:server:buy', 1)
            end
        end
        Wait(sleep)
>>>>>>> REPLACE
"""

# Fixes only the export: client.lua still doesn't compile.
HALF_ANSWER = GOOD_ANSWER.split("=== client.lua ===")[0]
# A SEARCH line that isn't in the file.
BAD_SEARCH_ANSWER = GOOD_ANSWER.replace("local QBCore = exports['qb-core']:GetCoreObjects()\n=======",
                                        "local QBCore = exports.qbcore:GetCoreObjects()\n=======")
NOTHING_ANSWER = ("WHAT WAS WRONG\n- qb-core isn't started before this resource.\n\nWHAT I CHANGED\n"
                  "- Nothing: add `ensure qb-core` above it in server.cfg.\n")


def response(text, stop_reason="end_turn", **usage):
    base = {"input_tokens": 9000, "output_tokens": 900, "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 3000}
    base.update(usage)
    return SimpleNamespace(content=[SimpleNamespace(type="thinking", thinking=""),
                                    SimpleNamespace(type="text", text=text)],
                           stop_reason=stop_reason, usage=SimpleNamespace(**base))


class FakeStream:
    def __init__(self, resp):
        self.resp = resp

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    @property
    def text_stream(self):
        text = self.resp.content[-1].text

        async def chunks():
            for i in range(0, len(text), 37):
                yield text[i:i + 37]
        return chunks()

    async def get_final_message(self):
        return self.resp


class FakeClient:
    """Answers each call with the next scripted response; records the calls."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        client = self

        class Messages:
            def stream(self, **kwargs):
                client.calls.append(kwargs)
                return FakeStream(client.responses.pop(0))

            async def create(self, **kwargs):
                client.calls.append(kwargs)
                return client.responses.pop(0)

        self.messages = Messages()


async def _collect(gen):
    return [event async for event in gen]


def run_fix(client, tier="standard", credits=1, files=None, error=CONSOLE, note="", framework="QBCore"):
    prepared = fix_input.prepare_fix_files(files or fixture_files(), ["stream/shop_sign.ytd"])
    gen = ai_generator.stream_fix_script(
        prepared.files, error, note, framework, model=model_tiers.tier_model(tier), tier=tier, credits=credits,
        other_files=prepared.other_files, detected_reason="fxmanifest.lua names qb-core",
        source_name="qb-broken-shop.zip")
    with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
        return asyncio.run(_collect(gen))


class FixGeneratorTest(unittest.TestCase):
    def test_happy_path(self):
        client = FakeClient(response(GOOD_ANSWER))
        events = run_fix(client)
        kinds = [k for k, _ in events]
        self.assertEqual(kinds[-1], "done")
        self.assertEqual([p["name"] for k, p in events if k == "file_start"], ["server.lua", "client.lua"])
        result = events[-1][1]
        self.assertEqual(result["kind"], "fix")
        self.assertEqual(result["title"], "Fix: qb-broken-shop")
        self.assertEqual([c["name"] for c in result["changes"]], ["client.lua", "server.lua"])
        self.assertEqual(result["summary"]["wrong"][0][:40], "server.lua line 1: qb-core has no export")
        files = {f["name"]: f for f in result["files"]}
        self.assertIn("GetCoreObject()", files["server.lua"]["content"])
        original = {f["name"]: f["content"] for f in fixture_files()}
        self.assertEqual(files["config.lua"]["content"], original["config.lua"])
        self.assertEqual(files["fxmanifest.lua"]["content"], original["fxmanifest.lua"])
        self.assertIn("RPFORGE_FIX.md", files)
        self.assertIn("GetCoreObjects", files["RPFORGE_FIX.md"]["content"])     # the diff is in the notes
        self.assertEqual((result["unchanged_count"], result["other_files_count"]), (2, 1))
        self.assertFalse(any(f.get("blocking") for f in result["verification"]["findings"]))
        self.assertFalse(result["verification"]["retried"])
        self.assertEqual(result["model"], "claude-sonnet-5-5")
        self.assertEqual(result["usage"]["output_tokens"], 900)

        call = client.calls[0]
        self.assertEqual(call["model"], "claude-sonnet-5-5")
        self.assertEqual(call["max_tokens"], 16384)
        self.assertEqual(call["output_config"], {"effort": "low"})
        self.assertNotIn("temperature", call)
        system = call["system"]
        self.assertEqual(system[0]["cache_control"], {"type": "ephemeral"})
        self.assertIn("WHAT WAS WRONG", system[0]["text"])
        self.assertIn("GetCoreObject", system[0]["text"])                     # QBCore's API reference
        message = call["messages"][0]["content"]
        self.assertIn("Framework: QBCore (detected: fxmanifest.lua names qb-core).", message)
        self.assertIn(">   16 |", message)                                        # the line the error names
        self.assertIn("server.lua, line 1:", message)
        self.assertIn("stream/shop_sign.ytd", message)
        self.assertIn("=== client.lua ===", message)

    def test_retry_after_an_edit_that_does_not_apply(self):
        client = FakeClient(response(BAD_SEARCH_ANSWER), response(GOOD_ANSWER, output_tokens=1000))
        result = run_fix(client)[-1][1]
        self.assertEqual(len(client.calls), 2)
        retry = client.calls[1]
        self.assertEqual(len(retry["messages"]), 3)
        self.assertEqual(retry["messages"][1]["content"], BAD_SEARCH_ANSWER)
        self.assertIn("SEARCH block 1 for server.lua doesn't match the file", retry["messages"][2]["content"])
        self.assertIn("against the ORIGINAL files", retry["messages"][2]["content"])
        self.assertLessEqual(retry["max_tokens"], 16384 - 900)
        self.assertIs(retry["system"], client.calls[0]["system"])
        self.assertTrue(result["verification"]["retried"])
        self.assertEqual(result["usage"]["output_tokens"], 1900)                 # both calls counted

    def test_a_fix_that_leaves_lua_broken_is_never_delivered(self):
        client = FakeClient(response(HALF_ANSWER), response(HALF_ANSWER))
        with self.assertRaises(ai_generator.UnusableOutputError) as ctx:
            run_fix(client)
        self.assertIn("client.lua line 16", str(ctx.exception))
        self.assertEqual(len(client.calls), 2)
        self.assertIn("client.lua line 16", client.calls[1]["messages"][2]["content"])
        self.assertEqual(ctx.exception.usage["output_tokens"], 1800)

    def test_cost_guard_skips_a_retry_the_credits_cannot_pay_for(self):
        # A short first answer leaves most of the output budget, but resending a
        # 120k-token request would push a 1-credit fix past the cost floor.
        client = FakeClient(response(BAD_SEARCH_ANSWER, output_tokens=2000, input_tokens=120_000))
        with self.assertRaises(ai_generator.UnusableOutputError):
            run_fix(client)
        self.assertEqual(len(client.calls), 1)

    def test_a_pre_existing_compile_error_is_part_of_the_job(self):
        # "Nothing to change" while client.lua doesn't compile: the retry says so.
        client = FakeClient(response(NOTHING_ANSWER), response(GOOD_ANSWER))
        result = run_fix(client)[-1][1]
        self.assertIn("client.lua line 16", client.calls[1]["messages"][2]["content"])
        self.assertEqual([c["name"] for c in result["changes"]], ["client.lua", "server.lua"])

    def test_nothing_changed_is_never_delivered(self):
        files = fixture_files()
        for f in files:   # a resource that compiles: the cause is outside the code
            f["content"] = (f["content"].replace("GetCoreObjects", "GetCoreObject")
                            .replace("buy', 1)\n        end", "buy', 1)\n            end\n        end"))
        client = FakeClient(response(NOTHING_ANSWER))
        with self.assertRaises(ai_generator.UnusableOutputError) as ctx:
            run_fix(client, files=files)
        self.assertIn("found nothing to change", str(ctx.exception))
        self.assertIn("qb-core isn't started", str(ctx.exception))
        self.assertEqual(len(client.calls), 1)

    def test_truncated_answer_is_never_delivered_or_retried(self):
        client = FakeClient(response(GOOD_ANSWER[:400], stop_reason="max_tokens", output_tokens=16384))
        with self.assertRaises(ai_generator.UnusableOutputError) as ctx:
            run_fix(client)
        self.assertIn("output limit", str(ctx.exception))
        self.assertEqual(len(client.calls), 1)

    def test_pro_uses_its_own_budget_and_effort(self):
        client = FakeClient(response(GOOD_ANSWER))
        run_fix(client, tier="pro", credits=4)
        self.assertEqual(client.calls[0]["model"], "claude-opus-5-5")
        self.assertEqual(client.calls[0]["max_tokens"], 49152)
        self.assertEqual(client.calls[0]["output_config"], {"effort": "medium"})

    def test_crlf_and_bom_files_keep_their_conventions(self):
        files = fixture_files()
        for f in files:
            if f["name"] == "client.lua":
                f["content"] = "﻿" + f["content"].replace("\n", "\r\n")
        client = FakeClient(response(GOOD_ANSWER))
        result = run_fix(client, files=files)[-1][1]
        message = client.calls[0]["messages"][0]["content"]
        self.assertNotIn("\r", message)
        self.assertNotIn("﻿", message)
        fixed = next(f for f in result["files"] if f["name"] == "client.lua")["content"]
        self.assertTrue(fixed.startswith("﻿"))
        self.assertEqual(fixed.count("\r\n"), fixed.count("\n"))
        self.assertIn("            end\r\n        end\r\n", fixed)

    def test_a_bulgarian_note_reaches_the_model_in_english(self):
        client = FakeClient(response(GOOD_ANSWER))
        run_fix(client, note="не пипай config.lua")
        message = client.calls[0]["messages"][0]["content"]
        self.assertIn("The owner's note", message)
        self.assertNotIn("пипай", message)

    def test_names_come_back_as_the_request_sent_them(self):
        """The page maps the result onto the user's zip by name. It had already
        taken a wrapper folder off; the server took the next one too (a zip
        a/b/x.lua with no manifest), and the download kept the unfixed file."""
        files = [{**f, "name": f"b/{f['name']}"} for f in fixture_files()]
        prepared = fix_input.prepare_fix_files(files, ["b/stream/shop_sign.ytd"])
        self.assertEqual(prepared.root_prefix, "b/")
        client = FakeClient(response(GOOD_ANSWER))
        gen = ai_generator.stream_fix_script(
            prepared.files, CONSOLE, "", "QBCore", model="claude-sonnet-5-5", tier="standard", credits=1,
            other_files=prepared.other_files, source_name="a.zip", name_prefix=prepared.root_prefix)
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
            result = asyncio.run(_collect(gen))[-1][1]
        self.assertIn("=== client.lua ===", client.calls[0]["messages"][0]["content"])   # the fixer: root level
        self.assertEqual([c["name"] for c in result["changes"]], ["b/client.lua", "b/server.lua"])
        self.assertTrue(result["changes"][0]["diff"].startswith("--- a/b/client.lua\n+++ b/b/client.lua"))
        self.assertEqual(sorted(f["name"] for f in result["files"]),
                         sorted([f["name"] for f in files] + ["b/RPFORGE_FIX.md"]))
        self.assertEqual(result["notes_file"], "b/RPFORGE_FIX.md")

    def test_the_fxserver_boot_never_runs_a_users_code(self):
        real = ai_generator.verify_pipeline.verify
        boots = []

        async def spy(*args, **kwargs):
            boots.append(kwargs.get("boot", True))
            return await real(*args, **kwargs)

        with mock.patch.object(ai_generator.verify_pipeline, "verify", spy):
            run_fix(FakeClient(response(BAD_SEARCH_ANSWER), response(GOOD_ANSWER)))
        self.assertEqual(boots, [False, False])

    def test_a_failed_retry_call_keeps_a_deliverable_first_fix(self):
        finding = {"severity": "high", "rule": "client-trusted-value", "file": "server.lua", "line": 3,
                   "message": "m", "fix": "f"}
        with mock.patch.object(ai_generator.fix_edits, "new_findings", return_value=[finding]):
            with self.assertLogs("ai_generator", level="ERROR"):
                events = run_fix(FakeClient(response(GOOD_ANSWER)))        # no second response: the retry raises
        result = events[-1][1]
        self.assertEqual([c["name"] for c in result["changes"]], ["client.lua", "server.lua"])
        self.assertFalse(result["verification"]["retried"])
        self.assertEqual(result["usage"]["output_tokens"], 900)

    def test_a_failed_retry_call_after_a_broken_fix_is_refused_with_the_first_usage(self):
        with self.assertLogs("ai_generator", level="ERROR"):
            with self.assertRaises(ai_generator.UnusableOutputError) as ctx:
                run_fix(FakeClient(response(BAD_SEARCH_ANSWER)))
        self.assertIn("doesn't match the file", str(ctx.exception))
        self.assertEqual(ctx.exception.usage["output_tokens"], 900)

    def test_the_largest_request_the_caps_allow_fits_the_cost_budget(self):
        """model_tiers.FIX_REQUEST_EXTRA_BYTES is what the cost floor assumes a
        request adds around its code; every part of it is capped where the
        request is built. 200 files with 108-character paths (the header cap),
        250 KB of code, an 8000-character Cyrillic error naming six long lines,
        a 2000-character note and 5000 other files."""
        line = "local value = " + "'" + "x" * 300 + "'"                   # long lines: excerpts cut at 200
        files = []
        for i in range(200):
            name = f"client/{'deep/' * 18}mod_{i:03d}.lua"
            files.append({"name": name, "content": "\n".join([line] * 3)})
        self.assertEqual(len(files[0]["name"]), 108)
        size = sum(len(f["content"]) for f in files)
        files[0]["content"] += "\n-- " + "y" * (model_tiers.FIX_MAX_CODE_BYTES - size - 4)
        prepared = fix_input.prepare_fix_files(files, [f"stream/{'d' * 280}_{i}.ytd" for i in range(5000)])
        self.assertEqual(prepared.code_bytes, model_tiers.FIX_MAX_CODE_BYTES)
        where = "".join(f"SCRIPT ERROR: @res/{f['name']}:2: attempt to call a nil value\n" for f in files[:6])
        error = where + "ошибка " * ((model_tiers.FIX_ERROR_MAX_CHARS - len(where)) // 7)
        note = "не пипай " * (model_tiers.FIX_NOTE_MAX_CHARS // 9)
        message = ai_generator.build_fix_message(prepared.files, error[:model_tiers.FIX_ERROR_MAX_CHARS], note,
                                                 "QBCore", "picked by the owner; the code looks like ESX: "
                                                 + prepared.files[0]["name"] + " uses ESX.GetPlayerFromId",
                                                 prepared.other_files)
        self.assertIn(">    2 |", message)
        extra = len(message.encode("utf-8")) - prepared.code_bytes
        self.assertLessEqual(extra, model_tiers.FIX_REQUEST_EXTRA_BYTES)

    def test_the_system_prompt_fits_its_budget_for_every_framework(self):
        for fw in ("QBCore", "ESX", "Qbox", "Standalone"):
            text = ai_generator.fix_system_text(fw)
            self.assertLessEqual(len(text.encode("utf-8")), model_tiers.FIX_SYSTEM_PROMPT_MAX_BYTES, fw)
            self.assertIn(f"## This resource's framework: {fw}", text)
            self.assertIn("<<<<<<< SEARCH", text)


# ─── The chat endpoint ────────────────────────────────────────────────────────

def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def parse_sse(text):
    return [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]


class FixEndpointBase(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        user = User(email="fix@test.io", password_hash="x", credits=5, generations_used=0, email_verified=True)
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id

        def override_db():
            try:
                yield self.db
            finally:
                self.db.close()

        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, self.user_id)
        self.client = TestClient(main.app)
        rate_limit.generate_user_limiter.reset()
        rate_limit.generate_ip_limiter.reset()
        rate_limit.api_limiter.reset()
        self.cid = self.client.post("/chat/conversations", json={}).json()["id"]

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def user(self):
        return self.db.get(User, self.user_id)

    def body(self, **over):
        body = {"action": "fix", "framework": "QBCore", "model": "standard", "expected_credits": 1,
                "files": [{"name": f"qb-broken-shop/{f['name']}", "content": f["content"]} for f in fixture_files()],
                "other_files": ["qb-broken-shop/stream/shop_sign.ytd"], "error_text": CONSOLE,
                "source_name": "qb-broken-shop.zip", "text": ""}
        body.update(over)
        return body

    def send(self, client=None, **over):
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client or FakeClient()):
            return self.client.post(f"/chat/conversations/{self.cid}/message", json=self.body(**over))

    def messages(self):
        return [(m.role, m.kind) for m in self.db.query(ChatMessage).filter(ChatMessage.conversation_id == self.cid)
                .order_by(ChatMessage.id)]


class FixEndpointTest(FixEndpointBase):
    def test_a_fix_is_charged_its_size_price_and_saved_in_the_chat(self):
        r = self.send(FakeClient(response(GOOD_ANSWER)))
        self.assertEqual(r.status_code, 200, r.text)
        events = parse_sse(r.text)
        done = events[-1]
        self.assertEqual(done["type"], "done", events[-1])
        self.assertEqual(done["credits_charged"], 1)
        self.assertEqual(done["chat_message"]["kind"], "fix")
        self.assertEqual(self.user().credits, 4)
        gen = self.db.query(Generation).one()
        self.assertEqual((gen.type, gen.credits_charged, gen.model), ("fix", 1, "claude-sonnet-5-5"))
        params = json.loads(gen.input_params)
        self.assertEqual((params["framework"], params["detected_framework"], params["source_name"]),
                         ("QBCore", "QBCore", "qb-broken-shop.zip"))
        self.assertEqual(params["file_count"], 4)
        self.assertEqual(params["error"], CONSOLE.strip())
        self.assertEqual(self.messages(), [("user", "fix_request"), ("assistant", "fix")])

        thread = self.client.get(f"/chat/conversations/{self.cid}").json()
        self.assertEqual(thread["title"], "Fix: qb-broken-shop.zip")
        request, result = thread["messages"]
        self.assertEqual(request["fix_request"]["source"], "qb-broken-shop.zip")
        self.assertEqual(request["fix_request"]["files"], 4)
        self.assertEqual(request["content"], CONSOLE.strip())
        # The request named its files inside a qb-broken-shop/ folder: so does the result.
        self.assertEqual([c["name"] for c in result["fix"]["changes"]],
                         ["qb-broken-shop/client.lua", "qb-broken-shop/server.lua"])
        self.assertEqual(result["fix"]["summary"]["changed"][0], "server.lua: GetCoreObjects → GetCoreObject.")
        self.assertEqual(result["resource_name"], "qb-broken-shop")
        self.assertIn("qb-broken-shop/RPFORGE_FIX.md", [f["name"] for f in result["files"]])
        self.assertEqual(result["fix"]["notes_file"], "qb-broken-shop/RPFORGE_FIX.md")
        self.assertIsNone(result["feedback"])

        history = self.client.get("/user/generations").json()
        self.assertEqual((history[0]["type"], history[0]["resource_name"]), ("fix", "qb-broken-shop"))

    def test_files_attached_on_their_own_are_fixed_with_no_folder_and_no_manifest(self):
        # The composer's loose files (lib/fix.ts readFixFiles): their own names,
        # no folder, no fxmanifest.lua, the label as the source's name. The
        # console error names them inside the resource's folder, and still
        # finds them by their end (fix_input._match_file).
        loose = [f for f in fixture_files() if f["name"] in ("client.lua", "server.lua")]
        client = FakeClient(response(GOOD_ANSWER))
        r = self.send(client, files=loose, other_files=[], source_name="client.lua + 1 more")
        self.assertEqual(r.status_code, 200, r.text)
        done = parse_sse(r.text)[-1]
        self.assertEqual((done["type"], done["credits_charged"]), ("done", 1), done)
        message = client.calls[0]["messages"][0]["content"]
        self.assertIn(">   16 |", message)                                       # client.lua:16, by its end
        self.assertIn("server.lua, line 1:", message)
        self.assertNotIn("fxmanifest.lua", message)
        gen = self.db.query(Generation).one()
        params, output = json.loads(gen.input_params), json.loads(gen.output)
        self.assertEqual((params["source_name"], params["file_count"]), ("client.lua + 1 more", 2))
        self.assertEqual({c["name"] for c in output["changes"]}, {"client.lua", "server.lua"})
        request = self.client.get(f"/chat/conversations/{self.cid}").json()["messages"][0]
        self.assertEqual(request["fix_request"]["source"], "client.lua + 1 more")

    def test_prices_come_from_model_tiers(self):
        brackets = {"standard": {"brackets": ((100, 3), (250_000, 4)), "max_tokens": 16384},
                    "pro": {"brackets": ((60_000, 4), (250_000, 6)), "max_tokens": 49152}}
        with mock.patch.dict(model_tiers.FIX_TIERS, brackets):
            refused = self.send(expected_credits=1)
            self.assertEqual(refused.status_code, 409)
            self.assertEqual(refused.json()["detail"]["error"], "price_changed")
            self.assertEqual(refused.json()["detail"]["credits"], 4)
            ok = self.send(FakeClient(response(GOOD_ANSWER)), expected_credits=4)
        self.assertEqual(parse_sse(ok.text)[-1]["credits_charged"], 4)
        self.assertEqual(self.user().credits, 1)

    def test_size_brackets(self):
        filler = "-- " + "x" * 70_000 + "\n"
        files = [{"name": f["name"], "content": f["content"] + (filler if f["name"] == "config.lua" else "")}
                 for f in fixture_files()]
        self.user().credits = 20
        self.db.commit()
        for model, credits in (("standard", 2), ("pro", 6)):
            r = self.send(FakeClient(response(GOOD_ANSWER)), files=files, model=model, expected_credits=credits)
            self.assertEqual(parse_sse(r.text)[-1].get("credits_charged"), credits, (model, r.text[-300:]))
        self.assertEqual(self.user().credits, 20 - 2 - 6)

    def test_pro_fix_costs_four(self):
        self.user().credits = 8
        self.db.commit()
        r = self.send(FakeClient(response(GOOD_ANSWER)), model="pro", expected_credits=4)
        self.assertEqual(parse_sse(r.text)[-1]["credits_charged"], 4)
        self.assertEqual(self.db.query(Generation).one().model, "claude-opus-5-5")

    def test_advanced_has_no_fix(self):
        r = self.send(model="advanced", expected_credits=4)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"]["error"], "fix_tier")
        self.assertEqual(self.user().credits, 5)

    def test_escrow_is_refused_with_its_message_before_any_hold(self):
        for over in ({"other_files": ["qb-broken-shop/.fxap", "qb-broken-shop/stream/a.ytd"]},
                     {"files": [{"name": "client.lua", "content": "FXAP\x01\x02\x03"}]}):
            r = self.send(**over)
            self.assertEqual(r.status_code, 400, over)
            self.assertEqual(r.json()["detail"], {"error": "escrow", "message": fix_input.ESCROW_MESSAGE})
        self.assertEqual(self.user().credits, 5)
        self.assertEqual(self.messages(), [])
        self.assertEqual(self.db.query(Generation).count(), 0)

    def test_code_over_the_cap_is_413(self):
        r = self.send(files=[{"name": "client.lua", "content": "x" * 250_001}])
        self.assertEqual(r.status_code, 413)
        self.assertEqual(r.json()["detail"]["error"], "too_large")
        self.assertIn("Nothing was charged", r.json()["detail"]["message"])
        self.assertEqual(self.user().credits, 5)

    def test_a_file_that_is_not_code_is_refused(self):
        r = self.send(files=[{"name": "stream/car.ytd", "content": "x"}])
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (400, "not_code"))

    def test_a_long_note_is_refused_before_any_hold(self):
        # The abuse guard's 413 since 2026-11-15 (abuse_config.CAP_NOTE_CHARS).
        r = self.send(text="x" * (model_tiers.FIX_NOTE_MAX_CHARS + 1))
        self.assertEqual(r.status_code, 413)
        self.assertEqual((r.json()["detail"]["error"], r.json()["detail"]["field"]), ("input_too_large", "note"))
        self.assertEqual(self.user().credits, 5)
        self.assertEqual(self.messages(), [])

    def test_the_console_error_is_required(self):
        for error in ("", "   ", "boom"):
            r = self.send(error_text=error)
            self.assertEqual(r.status_code, 400, error)
            self.assertEqual(r.json()["detail"]["error"], "fix_error_missing")
        r = self.send(error_text="x" * 8001)  # the abuse guard's 413 (abuse_config.CAP_FIX_ERROR_CHARS)
        self.assertEqual((r.status_code, r.json()["detail"]["field"]), (413, "fix_error"))

    def test_a_failed_fix_is_refunded(self):
        r = self.send(FakeClient(response(HALF_ANSWER), response(HALF_ANSWER)))
        events = parse_sse(r.text)
        self.assertEqual(events[-1]["type"], "error")
        self.assertIn("No credit was charged", events[-1]["message"])
        self.assertEqual(events[-1]["chat_message"]["kind"], "error")
        self.assertEqual(self.user().credits, 5)
        gen = self.db.query(Generation).one()
        self.assertIsNone(gen.output)
        self.assertEqual(gen.credits_charged, 0)
        self.assertEqual(json.loads(gen.token_usage)["output_tokens"], 1800)    # the spend is still recorded
        self.assertEqual(self.messages(), [("user", "fix_request"), ("assistant", "error")])

    def test_a_model_error_is_refunded(self):
        class Broken(FakeClient):
            def __init__(self):
                super().__init__()

                class Messages:
                    def stream(self, **kwargs):
                        raise RuntimeError("overloaded")
                self.messages = Messages()

        events = parse_sse(self.send(Broken()).text)
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(self.user().credits, 5)

    def test_a_trial_credit_goes_back_to_the_trial(self):
        u = self.user()
        u.credits, u.trial_credits = 0, 3
        u.trial_expires_at = datetime.utcnow() + timedelta(days=3)
        self.db.commit()
        self.send(FakeClient(response(HALF_ANSWER), response(HALF_ANSWER)))
        self.assertEqual((self.user().credits, self.user().trial_credits), (0, 3))
        self.send(FakeClient(response(GOOD_ANSWER)))
        self.assertEqual((self.user().credits, self.user().trial_credits), (0, 2))

    def test_not_enough_credits_is_402_before_anything_runs(self):
        self.user().credits = 0
        self.db.commit()
        r = self.send()
        self.assertEqual(r.status_code, 402)
        self.assertEqual(self.messages(), [])

    def test_busy_thread_is_409(self):
        main.chat_store.add_pending(self.db, self.cid, "build")
        r = self.send()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "busy"))

    def test_someone_elses_chat_is_404(self):
        other = User(email="o@test.io", password_hash="x", credits=5, generations_used=0, email_verified=True)
        self.db.add(other)
        self.db.commit()
        conv = Conversation(user_id=other.id)
        self.db.add(conv)
        self.db.commit()
        r = self.client.post(f"/chat/conversations/{conv.id}/message", json=self.body())
        self.assertEqual(r.status_code, 404)

    def test_admin_list_names_fixes(self):
        self.send(FakeClient(response(GOOD_ANSWER)))
        self.assertEqual(main._GENERATION_KINDS["fix"], "Fix")
        self.assertEqual(main._generation_title("fix", {"source_name": "qb-broken-shop.zip"}),
                         "Fix: qb-broken-shop.zip")

    def test_the_privacy_policy_says_what_a_fix_uploads_and_keeps(self):
        # Until 2026-10-10 the policy said a fix uploads "only the code files,
        # the console error and your note" and keeps "the fixed code files":
        # read as the changed ones. What is kept is checked here, then the copy.
        r = self.send(FakeClient(response(GOOD_ANSWER)), text="the shop never opens")
        self.assertEqual(parse_sse(r.text)[-1]["type"], "done", r.text)
        gen = self.db.query(Generation).one()
        params, output = json.loads(gen.input_params), json.loads(gen.output)
        self.assertEqual((params["error"], params["note"], params["source_name"], params["framework"]),
                         (CONSOLE.strip(), "the shop never opens", "qb-broken-shop.zip", "QBCore"))
        kept = {f["name"]: f["content"] for f in output["files"]}
        sent = {f["name"]: f["content"] for f in fixture_files()}
        # Every code file sent, the untouched ones as they were.
        self.assertEqual(kept["qb-broken-shop/config.lua"], sent["config.lua"])
        self.assertTrue({f"qb-broken-shop/{n}" for n in sent} < set(kept))
        # The diffs, and the raw answer whose SEARCH lines quote the original code.
        self.assertTrue(output["changes"] and all(c["diff"] for c in output["changes"]))
        self.assertIn("exports['qb-core']:GetCoreObjects()", output["raw"])
        self.assertTrue(output["summary"]["wrong"] and output["verification"])
        notes = kept["qb-broken-shop/" + ai_generator.FIX_NOTES_NAME]
        self.assertIn(CONSOLE.strip().splitlines()[0], notes)
        # Deleting the chat leaves the record.
        self.assertEqual(self.client.delete(f"/chat/conversations/{self.cid}").status_code, 200)
        self.assertEqual(self.db.query(Generation).count(), 1)

        from test_fix_input import privacy_section
        text = privacy_section("Fix my script")
        for fact in ("names of its other files", "the name of the zip or of the files you attached",
                     "the framework you picked",
                     "stay in your browser", "every code file you sent", "changed or not",
                     "quote the lines around them", "quotes the original lines it replaced",
                     ai_generator.FIX_NOTES_NAME, "repeats the console error", "results of our checks",
                     "Deleting the chat does not delete"):
            self.assertIn(fact, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
