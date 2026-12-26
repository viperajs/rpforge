"""GTA VI (SixM) builds in the ScriptForge chat (2026-12-25): admins only,
behind RPFORGE_GTA6=1 (docs/handoff/gta6-sixm.md, section 3).

What must hold: with the flag off, or for any other account, nothing changes —
the GTA V requests are the ones recorded from main (tests/gta5_requests.py) —
and one model call never carries two platforms' files. Anthropic is always
faked; nothing here spends money.

Run directly:  python3 tests/test_gta6_chat.py
"""
import asyncio
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
sys.path.insert(0, os.path.dirname(__file__))

from sqlalchemy import create_engine, inspect, text as sql

import gta5_requests
import manual_verify_sixm
import test_chat as tc
from admin_session import trust_admin_session
from stream_client import FakeMessageStream, settle

import ai_generator
import auth
import chat_store
import generation_jobs
import main
import model_tiers
import models
import platforms
import sixm_build
import verify_pipeline
from models import Conversation, CreditHold, Deployment, DeployServer, Generation, User

SAMPLE = Path(__file__).parent / "fixtures" / "sixm" / "answer.txt"
ANSWER = SAMPLE.read_text(encoding="utf-8")
# One FiveM call in main.lua: SixM has no CreateThread, so the resource can not run.
BROKEN = ANSWER.replace("local serial = 0", "CreateThread(function() end)\nlocal serial = 0")
ON = mock.patch.dict(os.environ, {"RPFORGE_GTA6": "1"})
OFF = mock.patch.dict(os.environ, {"RPFORGE_GTA6": ""})
IDEA = "a coffee stand that sells coffee and donuts, paid from the bank, with a menu page"


class Gta6ChatBase(tc.ChatEndpointBase):
    """An admin with GTA VI switched on. `self.admin(False)` makes it anyone else."""

    def setUp(self):
        super().setUp()
        generation_jobs._JOBS.clear()
        self.addCleanup(generation_jobs._CLOSING.__setitem__, 0, False)    # a drain closes the process to readers
        ON.start()
        self.addCleanup(ON.stop)
        self.admin(True)

    def admin(self, yes: bool):
        self.reload_user().is_admin = yes
        self.db.commit()

    def build(self, *answers, **body):
        """A build whose model answers with `answers` in turn: (the page's
        events, the requests the model got)."""
        client = gta5_requests.RecordingClient(*[a if isinstance(a, FakeMessageStream) else FakeMessageStream([a])
                                                 for a in answers])
        body = {"action": "build", "platform": "gta6-sixm", "model": "standard", "text": IDEA, **body}
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
            events = self.events(self.send(**body))
        return events, client.requests

    def refused(self, status, error, **body):
        """The turn is refused with `error`; nothing was held, written or sent."""
        credits, held = self.reload_user().credits, self.db.query(CreditHold).count()
        messages = len(chat_store.messages_for(self.db, self.cid))
        client = gta5_requests.RecordingClient()
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
            r = self.send(**body)
        self.assertEqual(r.status_code, status, r.text)
        detail = r.json()["detail"]
        self.assertEqual(detail["error"], error)
        self.assertIn("Nothing was charged.", detail["message"])
        self.assertEqual((self.reload_user().credits, self.db.query(CreditHold).count(),
                          len(chat_store.messages_for(self.db, self.cid)), client.requests), (credits, held, messages, []))
        return detail

    def conversation(self) -> Conversation:
        return self.db.get(Conversation, self.cid)

    def last_build(self) -> Generation:
        return self.db.query(Generation).filter(Generation.type == "script").order_by(Generation.id.desc()).first()


class PlatformGateTest(Gta6ChatBase):
    """Which game a turn is for, decided before the size gate, the quote and the hold."""

    FIVEM = {"action": "build", "model": "standard", "text": "a drug lab with three stations"}

    def test_an_unknown_platform_is_refused(self):
        self.refused(400, "unknown_platform", **{**self.FIVEM, "platform": "gta7"})

    def test_an_account_that_is_no_admin_gets_the_unknown_platform_answer(self):
        self.admin(False)
        unknown = self.refused(400, "unknown_platform", **{**self.FIVEM, "platform": "gta7"})
        for key in ("gta6-sixm", "gta6", "sixm"):
            with self.subTest(key=key):
                self.assertEqual(self.refused(400, "unknown_platform", **{**self.FIVEM, "platform": key}), unknown)

    def test_with_the_flag_off_an_admin_gets_it_too(self):
        with OFF:
            unknown = self.refused(400, "unknown_platform", **{**self.FIVEM, "platform": "gta7"})
            self.assertEqual(self.refused(400, "unknown_platform", **{**self.FIVEM, "platform": "gta6-sixm"}), unknown)

    def _fivem_build(self, **body):
        """A FiveM turn as main() starts it: what stream_generate_script got."""
        got = []

        async def build(*args, **kwargs):
            got.append((args, kwargs))
            async for event in tc.fake_build_ok(*args, **kwargs):
                yield event
        with mock.patch.object(main, "stream_generate_script", build):
            self.assertEqual(self.events(self.send(**{**self.FIVEM, **body}))[-1]["type"], "done")
        self.cid = self.create()["id"]
        return got[0]

    def test_a_customer_may_write_gta_6_in_a_fivem_request(self):
        words = "a drug lab for my GTA 6 server, port it to SixM later"
        self.admin(False)
        self.assertEqual(self._fivem_build(text=words)[0][0], words)
        self.admin(True)
        with OFF:
            self.assertEqual(self._fivem_build(text=words)[0][0], words)

    def test_an_admin_who_writes_it_is_asked_which_game(self):
        detail = self.refused(409, "platform_mismatch", action="build", model="standard",
                              text="a drug lab for my GTA 6 server")
        self.assertEqual((detail["picked"], detail["found"]), ("gta5-fivem", "gta6-sixm"))
        detail = self.refused(409, "platform_mismatch", action="build", model="standard", platform="gta6-sixm",
                              text="an ESX drug lab with ox_lib")
        self.assertEqual((detail["picked"], detail["found"]), ("gta6-sixm", "gta5-fivem"))
        self.refused(409, "platform_mismatch", action="plan", text="a drug lab for my SixM server")

    def test_the_words_of_an_edited_plan_count_too(self):
        chat_store.add_message(self.db, self.cid, "user", "text", "a drug lab")
        chat_store.add_message(self.db, self.cid, "assistant", "plan", "A drug lab with three stations.")
        self.refused(409, "platform_mismatch", action="build", model="standard",
                     plan="A drug lab with three stations, for GTA 6.")

    def test_a_sixm_resource_in_convert_or_fix_is_a_mismatch_for_an_admin(self):
        code = "=== resource.toml ===\n[resource]\nid = \"forge.coffee\"\n=== main.lua ===\nmsix.log.info('hi')\n"
        self.refused(409, "platform_mismatch", action="convert", model="standard", code=code, from_framework="ESX",
                     framework="QBCore")
        self.refused(409, "platform_mismatch", action="fix", model="standard", error_text="it does not start at all",
                     files=[{"name": "resource.toml", "content": "[resource]"},
                            {"name": "main.lua", "content": "msix.log.info('hi')"}])

    def test_a_chat_keeps_its_game(self):
        self.build(ANSWER)
        self.assertEqual(self.conversation().platform, "gta6-sixm")
        detail = self.refused(409, "platform_mismatch", action="build", model="standard", platform="gta5-fivem",
                              text="add a cooldown")
        self.assertIn("This chat", detail["message"])
        # Without a platform the chat's own is used, never GTA V.
        events, sent = self.build(ANSWER, text="add a cooldown", platform="")
        self.assertEqual(events[-1]["type"], "done")
        self.assertIn("msix", sent[0]["system"][0]["text"])

    def test_a_fivem_chat_never_becomes_a_gta_6_one(self):
        self._fivem_build()
        self.cid = self.conv["id"]
        self.refused(409, "platform_mismatch", action="build", model="standard", platform="gta6-sixm",
                     text="add a cooldown")

    def test_a_gta_6_chat_is_closed_when_the_flag_goes_off_or_the_admin_does(self):
        self.build(ANSWER)
        turn = dict(action="build", model="standard", text="add a cooldown")
        with OFF:
            self.refused(400, "unknown_platform", **turn)
        self.admin(False)
        self.refused(400, "unknown_platform", **turn)

    def test_what_a_fivem_chat_stores_and_shows_is_as_before(self):
        with mock.patch.object(generation_jobs, "record", wraps=generation_jobs.record) as record:
            self._fivem_build()
        self.assertNotIn("platform", record.call_args.args[4])
        self.assertNotIn("platform", json.loads(self.last_build().input_params))
        for body in (self.client.get("/chat/conversations").json()[0],
                     self.client.get(f"/chat/conversations/{self.conv['id']}").json()):
            self.assertNotIn("platform", body)


class GamesOnTheCatalogTest(Gta6ChatBase):
    """GET /models/tiers says which games this account can build for: the page
    shows its game switch only then (docs/handoff/gta6-sixm.md, section 4)."""

    GAMES = ["gta5-fivem", "gta6-sixm"]

    def tiers(self, signed_in=True):
        headers = {"Authorization": f"Bearer {auth.access_token_for(self.reload_user())}"} if signed_in else {}
        r = self.client.get("/models/tiers", headers=headers)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_an_admin_with_the_flag_on_gets_the_games(self):
        everyone = self.tiers(signed_in=False)
        self.assertEqual(self.tiers(), {**everyone, "platforms": self.GAMES})

    def test_everyone_else_gets_the_payload_they_always_got(self):
        everyone = self.tiers(signed_in=False)
        self.assertEqual(list(everyone), list(model_tiers.TIERS))
        with OFF:
            self.assertEqual(self.tiers(), everyone)                    # an admin, the flag off
        self.admin(False)
        self.assertEqual(self.tiers(), everyone)                        # the flag on, no admin
        r = self.client.get("/models/tiers", headers={"Authorization": "Bearer not-a-login"})
        self.assertEqual((r.status_code, r.json()), (200, everyone))

    def test_with_the_flag_off_no_account_is_read(self):
        with OFF, mock.patch.object(main, "optional_user_id") as read:
            self.tiers()
        read.assert_not_called()


class RefusedForGta6Test(Gta6ChatBase):
    """What GTA VI has no answer for yet is refused before any hold."""

    def unsupported(self, what, **body):
        detail = self.refused(400, "platform_unsupported", model="standard", platform="gta6-sixm", **body)
        self.assertIn(what, detail["message"])

    def test_convert_fix_screenshots_and_parts(self):
        self.unsupported("Convert", action="convert", code="print('hi')", from_framework="ESX", framework="QBCore")
        self.unsupported("Fix my script", action="fix", error_text="it does not start at all",
                         files=[{"name": "main.lua", "content": "local a = 1"}])
        self.unsupported("Screenshots", action="build", text=IDEA, image_ids=[1])
        self.unsupported("Screenshots", action="plan", text=IDEA, image_ids=[1])
        self.unsupported("in parts", action="build", text=IDEA, confirm_large=True)

    def test_the_quote_of_a_conversion_or_a_fix(self):
        for body in ({"action": "convert", "code": "print('hi')", "from_framework": "ESX", "framework": "QBCore"},
                     {"action": "fix", "error_text": "it does not start at all",
                      "files": [{"name": "main.lua", "content": "local a = 1"}]}):
            r = self.client.post("/chat/quote", json={"model": "standard", "platform": "gta6-sixm", **body})
            self.assertEqual((r.status_code, r.json()["detail"]["error"]), (400, "platform_unsupported"), r.text)
        self.admin(False)
        r = self.client.post("/chat/quote", json={"model": "standard", "platform": "gta6-sixm", **body})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (400, "unknown_platform"), r.text)

    def test_a_request_too_big_for_one_generation_is_never_offered_in_parts(self):
        detail = self.refused(409, "too_large_to_build", action="build", model="standard", platform="gta6-sixm",
                              text=tc._many(60))
        self.assertIsNone(detail["offer"]["parts"])
        self.assertFalse(detail["can_confirm"])
        self.assertNotIn("in parts", detail["message"])


class Gta5RequestsTest(unittest.TestCase):
    """GTA VI must not move a byte of what a GTA V run gives the model."""

    def test_every_gta_v_request_is_the_one_recorded_from_main(self):
        recorded = json.loads(gta5_requests.RECORDED.read_text(encoding="utf-8"))
        for env in (OFF, ON):
            with env:
                now = gta5_requests.requests()
                self.assertEqual(sorted(now), sorted(recorded))
                for name in recorded:
                    with self.subTest(case=name, flag=os.environ["RPFORGE_GTA6"]):
                        self.assertEqual(now[name], recorded[name])

    def test_no_gta_v_request_carries_a_sixm_file(self):
        with ON:
            for name, sent in gta5_requests.captured().items():
                for request in sent:
                    text = _everything(request)
                    for piece in _pieces(*_SIXM_FILES) + ["msix.", "resource.toml"]:
                        self.assertNotIn(piece, text, name)


# What a request is made of: one long line from each part of a prompt file is
# enough to tell that the file, or a piece of it, was sent.
_ROOT = Path(__file__).resolve().parents[2]
_FIVEM_FILES = [p for p in (_ROOT / "ai" / "prompts").rglob("*.md")]
_SIXM_FILES = [_ROOT / "ai" / "platforms" / "gta6-sixm" / name
               for name in ("system.md", "api_index.md", "planner.md")]
# FiveM names no SixM prompt has a reason to say. (system.md itself says "SixM is
# not FiveM" and names ESX, QBCore, ox_lib and fxmanifest.lua to rule them out.)
_FIVEM_NAMES = ("fx_version", "game 'gta5'", "RegisterNetEvent", "TriggerServerEvent", "TriggerClientEvent",
                "GetCoreObject", "getSharedObject", "oxmysql", "SetNuiFocus", "SendNUIMessage", "RegisterNUICallback",
                "qb-core", "es_extended", "qbx_core", "ox_target", "rpf-kit", "Look & feel", "Resource type:",
                "server.cfg", "FXServer", "Grand Theft Auto V.", "Framework:")


def _pieces(*paths) -> "list[str]":
    """Every line of 40 characters or more in the files."""
    return [line.strip() for p in paths for line in p.read_text(encoding="utf-8").splitlines()
            if len(line.strip()) >= 40]


def _everything(request: dict) -> str:
    """All the text of one model call."""
    def text(part):
        return part if isinstance(part, str) else "\n".join(b.get("text", "") for b in part)
    return "\n".join([text(request["system"])] + [text(m["content"]) for m in request["messages"]])


class Gta6BuildTest(Gta6ChatBase):
    """A GTA VI build on SixM's own sample answer: the real chat, the real
    checks, a faked model."""

    def assert_only_sixm(self, request):
        text = _everything(request)
        for piece in _pieces(*_FIVEM_FILES) + list(_FIVEM_NAMES):
            self.assertNotIn(piece, text)
        self.assertEqual([b["text"] for b in request["system"]][0],
                         "\n".join(p.read_text(encoding="utf-8") for p in _SIXM_FILES[:2]))

    def test_the_answer_is_delivered_and_charged_once(self):
        events, sent = self.build(ANSWER)
        self.assertEqual(events[-1]["type"], "done", events[-1])
        self.assertEqual(len(sent), 1)
        self.assertEqual(self.reload_user().credits, 4)
        self.assertEqual([h.status for h in self.db.query(CreditHold)], ["kept"])
        gen = self.last_build()
        self.assertEqual((gen.credits_charged, json.loads(gen.input_params)["platform"]), (1, "gta6-sixm"))
        message = events[-1]["chat_message"]
        self.assertEqual((message["kind"], message["framework"], message["resource_name"]),
                         ("build", "SixM", "forge.coffee"))
        self.assertEqual([f["name"] for f in message["files"]],
                         ["resource.toml", "config.toml", "main.lua", "test.lua", "ui/coffee/manifest.json",
                          "ui/coffee/api.json", "ui/coffee/index.html", "ui/coffee/coffee.css", "ui/coffee/coffee.js",
                          "README.md"])
        self.assertEqual({f["name"].rsplit(".", 1)[-1]: f["language"] for f in message["files"]},
                         {"toml": "toml", "lua": "lua", "json": "json", "html": "html", "css": "css",
                          "js": "javascript", "md": "markdown"})

    def test_the_chat_says_which_game_it_is_for(self):
        self.build(ANSWER)
        self.assertEqual(self.client.get(f"/chat/conversations/{self.cid}").json()["platform"], "gta6-sixm")
        self.assertEqual(self.client.get("/chat/conversations").json()[0]["platform"], "gta6-sixm")
        self.assertEqual(self.conversation().framework, "SixM")

    def test_the_request_holds_sixm_files_only(self):
        _, sent = self.build(ANSWER)
        self.assert_only_sixm(sent[0])
        system = sent[0]["system"]
        self.assertEqual([b["cache_control"] for b in system], [{"type": "ephemeral"}] * 2)
        self.assertIn("## msix.shops", system[1]["text"])             # the topics of this request
        self.assertIn(IDEA, _everything({**sent[0], "system": ""}))

    def test_a_request_in_bulgarian_reaches_the_model_in_english(self):
        _, sent = self.build(ANSWER, text="Магазин за кафе с меню, плащане 25$ от банката")
        words = _everything({**sent[0], "system": ""})
        self.assertNotRegex(words, "[а-яА-Я]")
        self.assertIn("25$", words)
        self.assertIn("## msix.shops", sent[0]["system"][1]["text"])

    def test_a_fivem_call_twice_is_refunded(self):
        events, sent = self.build(BROKEN, BROKEN, ANSWER)
        self.assertEqual(len(sent), 2)                                 # one correction, never a second
        self.assertEqual(events[-1]["type"], "error")
        self.assertIn("CreateThread is FiveM", events[-1]["message"])
        self.assertEqual(self.reload_user().credits, 5)
        self.assertEqual([h.status for h in self.db.query(CreditHold)], ["released"])
        gen = self.last_build()
        self.assertEqual((gen.output, gen.credits_charged), (None, 0))
        self.assertEqual(json.loads(gen.input_params)["platform"], "gta6-sixm")
        self.assertTrue(gen.failure.startswith("validation:"), gen.failure)

    def test_the_correction_sees_the_same_prompt_and_what_was_wrong(self):
        events, sent = self.build(BROKEN, ANSWER)
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(self.reload_user().credits, 4)
        self.assertEqual(sent[1]["system"], sent[0]["system"])
        correction = sent[1]["messages"][-1]["content"]
        self.assertIn("CreateThread is FiveM", correction)
        for word in ("NUI", "fxmanifest", "server.lua"):
            self.assertNotIn(word, correction)
        report = events[-1]["chat_message"]["verification"]
        self.assertTrue(report["retried"])
        self.assertEqual(report["first_attempt"]["blocking"], 1)

    def test_the_correction_names_the_code_a_page_error_may_have(self):
        # What blocks reaches the model as its message alone, without the fix.
        events, sent = self.build(ANSWER.replace('msix.ui.error("no_character"', 'msix.ui.error("no-character"'), ANSWER)
        self.assertEqual((events[-1]["type"], len(sent)), ("done", 2))
        correction = sent[1]["messages"][-1]["content"]
        self.assertIn("'no-character'", correction)
        self.assertIn('"no_character"', correction)
        self.assertIn("test.lua", correction)
        self.assertEqual(events[-1]["chat_message"]["verification"]["counts"]["critical"], 0)

    def test_a_finding_that_blocks_nothing_is_corrected_once_and_still_delivered(self):
        odd = ANSWER.replace("local serial = 0", "msix.on(\"session.exploded\", function() end)\nlocal serial = 0")
        events, sent = self.build(odd, odd)
        self.assertEqual((events[-1]["type"], len(sent)), ("done", 2))
        self.assertEqual(self.reload_user().credits, 4)
        self.assertEqual(events[-1]["chat_message"]["verification"]["counts"]["high"], 1)
        self.assertIn("sixm-unknown-event", sent[1]["messages"][-1]["content"])

    def test_a_mistake_in_the_tests_is_reported_and_costs_no_correction(self):
        events, sent = self.build(ANSWER.replace("test.ok(r.ok, r.message)", "test.eq(r.price, 500)"))
        self.assertEqual((events[-1]["type"], len(sent)), ("done", 1))
        report = events[-1]["chat_message"]["verification"]
        self.assertEqual([(f["rule"], f["severity"]) for f in report["findings"]], [("test-ui-result", "medium")])
        self.assertFalse(report["retried"])

    def test_the_report_has_the_lint_and_the_sixm_check_only(self):
        with mock.patch.object(ai_generator.verify_pipeline.fxserver_boot, "boot_stage") as boot, \
             mock.patch.object(ai_generator.verify_pipeline.security_scan, "analyse") as scan, \
             mock.patch.object(ai_generator, "validate_script_files") as validator, \
             mock.patch.object(ai_generator, "find_missing_manifest_files") as manifest:
            events, _ = self.build(ANSWER)
        for never in (boot, scan, validator, manifest):
            never.assert_not_called()
        report = events[-1]["chat_message"]["verification"]
        self.assertEqual([(s["id"], s["status"]) for s in report["stages"]], [("lint", "passed"), ("sixm", "passed")])

    def test_lua_that_only_fivem_runs_is_not_delivered(self):
        # `+=` compiles on FiveM's Lua; SixM runs plain Lua 5.4.
        cfx = ANSWER.replace("local serial = 0", "local serial = 0\nserial += 1")
        events, sent = self.build(cfx, cfx)
        self.assertEqual((events[-1]["type"], len(sent)), ("error", 2))
        self.assertIn("main.lua line", events[-1]["message"])
        self.assertEqual(self.reload_user().credits, 5)
        self.assertNotIn("FiveM refuses", sent[1]["messages"][-1]["content"])

    def test_no_manifest_is_corrected_then_refunded(self):
        prose = "I would build a coffee stand."
        events, sent = self.build(prose, prose)
        self.assertEqual((events[-1]["type"], len(sent)), ("error", 2))
        self.assertIn("resource.toml", events[-1]["message"])
        self.assertNotIn("fxmanifest", events[-1]["message"])
        self.assertEqual(self.reload_user().credits, 5)

    def test_a_refused_call_is_sent_again_with_sixm_s_own_note(self):
        events, sent = self.build(FakeMessageStream(["No."], stop_reason="refusal"), ANSWER)
        self.assertEqual((events[-1]["type"], len(sent)), ("done", 2))
        note = _everything({"system": "", "messages": sent[1]["messages"]}) + sent[1]["system"][-1]["text"]
        self.assertIn("Grand Theft Auto VI", note)
        for request in sent:
            self.assert_only_sixm(request)

    def test_a_call_cut_off_goes_on_with_the_same_prompt(self):
        half = ANSWER.index("-- === test.lua ===")
        events, sent = self.build(FakeMessageStream([ANSWER[:half]], stop_reason="max_tokens"), ANSWER[half:])
        self.assertEqual((events[-1]["type"], len(sent)), ("done", 2))
        for request in sent:
            self.assert_only_sixm(request)

    def test_a_build_too_long_to_finish_is_refunded_and_never_offered_in_parts(self):
        cut = [FakeMessageStream([ANSWER[:3000]], stop_reason="max_tokens") for _ in range(8)]
        events, _ = self.build(*cut)
        self.assertEqual((events[-1]["type"], events[-1]["category"]), ("error", "truncated"))
        self.assertNotIn("in parts", events[-1]["message"])
        self.assertIn("core first version", events[-1]["message"])
        self.assertEqual(self.reload_user().credits, 5)

    def test_a_core_first_version(self):
        events, sent = self.build(ANSWER + "\nLEFT OUT: loyalty cards", text=tc._many(60), core=True)
        self.assertEqual(events[-1]["type"], "done")
        self.assertIn("CORE FIRST VERSION", _everything(sent[0]))
        self.assertEqual(events[-1]["chat_message"]["left_out"], "loyalty cards")
        self.assert_only_sixm(sent[0])

    def test_an_update_starts_from_the_built_files(self):
        self.build(ANSWER)
        events, sent = self.build(ANSWER, text="add a cooldown of 30 seconds", platform="")
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(self.reload_user().credits, 3)
        words = _everything({**sent[0], "system": ""})
        self.assertIn("=== resource.toml ===", words)
        self.assertIn("add a cooldown of 30 seconds", words)
        self.assertNotIn("=== README.md ===", words)                    # ours: written again after the build
        self.assert_only_sixm(sent[0])
        self.assertTrue(json.loads(self.last_build().input_params)["edit"])

    def test_a_build_a_restart_interrupted_stays_a_gta_6_one(self):
        started = asyncio.Event()

        async def hangs(*args, **kwargs):
            started.set()
            yield "chunk", "=== resource.toml ==="
            await asyncio.Event().wait()

        client = gta5_requests.RecordingClient(FakeMessageStream([ANSWER]))

        async def scenario():
            user = self.db.get(User, self.user_id)
            with mock.patch.object(main, "stream_generate_script", hangs):
                response = await main.chat_send(
                    self.cid, main.ChatSendRequest(action="build", text=IDEA, platform="gta6-sixm"),
                    current_user=user, db=self.db, adm=main.abuse_guard.Admission(self.db, None, user))
                self.db.close()
                reader = asyncio.ensure_future(_drain(response.body_iterator))
                await started.wait()
                await main._drain_jobs(grace=0)
                await settle()
                reader.cancel()
            # The flag may be off by then: a build that was paid for is finished.
            with OFF, mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
                main._resume_orphans(self.db)
                self.db.close()
                await settle()
        asyncio.run(scenario())
        self.assert_only_sixm(client.requests[0])
        self.assertIsNotNone(self.last_build().output)
        self.assertEqual(self.reload_user().credits, 4)


async def _drain(body):
    async for _ in body:
        pass


PLAN = ("Coffee Stand\n\nSells coffee at a counter.\n\n- The player presses E at the stand.\n"
        "Resource id: forge.coffee\nCommands: forge-coffee\nPermissions: economy.admin")


class Gta6PlanTest(Gta6ChatBase):
    """The free Plan step, on SixM's own planner prompt."""

    def plan(self, *answers, **body):
        return self.build(*answers, **{"action": "plan", "text": IDEA, **body})

    def test_a_plan_is_free_and_written_from_sixm_files_only(self):
        events, sent = self.plan(PLAN)
        self.assertEqual(events[-1]["type"], "done", events[-1])
        message = events[-1]["chat_message"]
        # As the planner wrote it: no resource type line, no delimiter rules.
        self.assertEqual((message["kind"], message["content"]), ("plan", PLAN))
        self.assertEqual((self.reload_user().credits, self.db.query(CreditHold).count()), (5, 0))
        self.assertEqual(len(sent), 1)
        text = _everything(sent[0])
        for piece in _pieces(*_FIVEM_FILES) + list(_FIVEM_NAMES):
            self.assertNotIn(piece, text)
        self.assertIn(IDEA, text)
        self.assertEqual([b["text"] for b in sent[0]["system"]], [platforms.planner_prompt()])
        row = self.db.query(Generation).one()
        self.assertEqual((row.type, row.credits_charged, json.loads(row.input_params)["platform"]),
                         ("chat_plan", 0, "gta6-sixm"))
        self.assertTrue(row.token_usage)

    def test_a_vague_idea_gets_its_plan_and_no_fivem_questions(self):
        with mock.patch.object(main, "_plan_gate", side_effect=AssertionError("asked")):
            events, sent = self.plan(PLAN, text="a shop")
        self.assertEqual((events[-1]["chat_message"]["kind"], len(sent)), ("plan", 1))

    def test_a_revision_sends_the_plan_and_the_change(self):
        self.plan(PLAN)
        events, sent = self.plan(PLAN + "\nConfig: price 500", text="добави цена 5$", platform="")
        self.assertEqual(events[-1]["type"], "done")
        words = _everything({**sent[0], "system": ""})
        self.assertIn(PLAN, words)
        self.assertIn("5$", words)
        self.assertNotRegex(words, "[а-яА-Я]")

    def test_a_plan_cut_off_or_refused_is_no_plan(self):
        for stop, words in (("max_tokens", "too long"), ("refusal", "declined")):
            events, _ = self.plan(FakeMessageStream([PLAN], stop_reason=stop))
            self.assertEqual(events[-1]["type"], "error")
            self.assertIn(words, events[-1]["message"])
        self.assertIsNone(chat_store.latest_plan(chat_store.messages_for(self.db, self.cid)))

    def test_generate_builds_the_plan(self):
        self.plan(PLAN)
        events, sent = self.build(ANSWER, text=None, platform="")
        self.assertEqual(events[-1]["type"], "done", events[-1])
        self.assertIn(PLAN, _everything(sent[0]))
        self.assertEqual(events[-1]["chat_message"]["title"], "Coffee Stand")
        self.assertEqual(self.reload_user().credits, 4)

    def test_a_plan_is_refused_to_everyone_else(self):
        self.admin(False)
        self.refused(400, "unknown_platform", action="plan", text=IDEA, platform="gta6-sixm")


class Gta6ResultTest(Gta6ChatBase):
    """What the page can not do yet with a delivered GTA VI resource."""

    def setUp(self):
        super().setUp()
        self.build(ANSWER)
        self.gen_id = self.last_build().id

    def unsupported(self, r, what):
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (400, "platform_unsupported"), r.text)
        self.assertIn(what, r.json()["detail"]["message"])

    def test_design_mode(self):
        url = f"/generations/{self.gen_id}/ui"
        self.unsupported(self.client.get(url), "Design mode")
        edit = {"element": {"selector": "#buy", "tag": "button"}, "instruction": "make it green", "base_version": 1}
        for path, body in (("/edit", edit), ("/redesign", {"base_version": 1}), ("/undo", {"version": 2}),
                           ("/restore", {"version": 1, "to": 1})):
            with self.subTest(path=path):
                r = self.client.post(url + path, json=body)
                self.assertNotEqual(r.status_code, 422, r.text)
                self.unsupported(r, "Design mode")
        self.assertEqual((self.reload_user().credits, self.db.query(CreditHold).count()), (4, 1))

    def test_deploy(self):
        self.db.add(DeployServer(user_id=self.user_id, server_id="server-0001", token_hash="x", name="Mine"))
        self.db.commit()
        r = self.client.post("/deploy/queue", json={"generation_id": self.gen_id, "server_id": "server-0001"})
        self.unsupported(r, "Deploy")
        self.assertEqual(self.db.query(Deployment).count(), 0)
        # Nor does the companion, a FiveM resource, ever get its files.
        self.assertIsNone(main._deployable_files(self.last_build(), self.db))

    def test_the_admin_sees_it_on_its_own_row(self):
        self.build(BROKEN, BROKEN)                              # refunded, and still paid for
        self.cid = self.create()["id"]
        self.build(PLAN, action="plan")
        usage = json.dumps({"input_tokens": 1000, "output_tokens": 500})
        self.db.add(Generation(user_id=self.user_id, type="script", model="claude-sonnet-5-5", token_usage=usage,
                               input_params=json.dumps({"framework": "QBCore", "text": '"platform": "gta6-sixm"'}),
                               output="{}", credits_charged=1))
        self.db.commit()
        trust_admin_session(main)
        rows = {r["tier"]: r for r in self.client.get("/admin/costs").json()["tiers"]}
        self.assertEqual(sorted(rows), ["gta6:chat_plan", "gta6:standard", "standard"])
        gta6 = rows["gta6:standard"]
        self.assertEqual((gta6["label"], gta6["kind"], gta6["generations"], gta6["failures"], gta6["credits_charged"]),
                         ("GTA VI · Standard", "gta6", 2, 1, 1))
        self.assertEqual((rows["standard"]["generations"], rows["standard"]["input_tokens"]), (1, 1000))
        self.assertEqual(rows["gta6:chat_plan"]["label"], "GTA VI · Free chat plans (overhead)")
        overview = {r["tier"]: r for r in self.client.get("/admin/overview").json()["tiers"]}
        self.assertEqual([(overview[k]["generations"], overview[k]["failed"]) for k in ("standard", "gta6:standard")],
                         [(1, 0), (1, 1)])


class Gta6ReadmeTest(unittest.TestCase):
    """The README of a GTA VI resource: SixM's install steps, never FiveM's."""

    def readme(self, answer=ANSWER, **kw):
        files, notes = ai_generator.parse_script_output(answer)
        report = verify_pipeline.finalize(sixm_build.report(files))
        return sixm_build.readme_file(files, "Coffee stand", notes, report)["content"]

    def test_it_has_the_grants_the_commands_and_the_start(self):
        text = self.readme()
        self.assertIn('"forge.coffee" = [', text)
        for permission in ("commands.register", "economy.admin", "vitals.manage"):
            self.assertIn(permission, text)
        self.assertIn("[player_commands]", text)
        self.assertIn('allowed = ["forge-coffee"]', text)
        self.assertIn("resource ensure forge.coffee", text)
        self.assertIn("resources/forge.coffee", text)
        self.assertIn("## Verification", text)
        self.assertIn("3. Set your own values in `config.toml`.\n", text)

    def test_it_says_that_the_tests_were_not_run_and_how_to_run_them(self):
        checked = self.readme().split("## Verification")[1]
        self.assertIn("`test.lua` was not run", checked)
        self.assertIn("sixm-server --test-resource resources/forge.coffee", checked)
        self.assertNotRegex(self.readme(), r"(?i)tests? (?:have |has |all )?pass")

    def test_without_tests_it_names_none(self):
        text = self.readme("=== resource.toml ===\n[resource]\nid = \"forge.hello\"\nversion = \"1.0.0\"\n"
                           "scripts = [\"main.lua\"]\npermissions = []\n-- === main.lua ===\nmsix.log.info(\"hi\")\n")
        self.assertIn("## Verification", text)
        self.assertNotIn("test.lua", text)
        self.assertNotIn("--test-resource", text)

    def test_nothing_in_it_is_fivem_s(self):
        text = self.readme()
        for word in ("FiveM", "server.cfg", "fxmanifest", "FXServer", "NUI", "oxmysql", "`refresh`", "config.lua"):
            self.assertNotIn(word, text)
        # SixM's own word for it: never "official", "by SixM".
        self.assertIn("for SixM", text)

    def test_a_command_of_a_page_is_not_a_players_command(self):
        # forge-coffee-open/-buy are only called by the page (ui.register_method).
        self.assertNotIn("forge-coffee-buy", self.readme().split("## Notes from the Generator")[0])

    def test_a_resource_without_a_page_or_config(self):
        text = self.readme("=== resource.toml ===\n[resource]\nid = \"forge.hello\"\nversion = \"1.0.0\"\n"
                           "scripts = [\"main.lua\"]\npermissions = []\n-- === main.lua ===\nmsix.log.info(\"hi\")\n")
        self.assertIn("resource ensure forge.hello", text)
        self.assertNotIn("[grants]", text)
        self.assertNotIn("[player_commands]", text)
        self.assertNotIn("config.toml", text)

    def test_a_readme_the_model_wrote_is_kept(self):
        files = [{"name": "resource.toml", "content": ""}, {"name": "readme.md", "content": "mine"}]
        self.assertIsNone(sixm_build.readme_file(files, "x", "", None))


class ManualLiveCheckTest(unittest.TestCase):
    """manual_verify_sixm.py spends real money, so its hard stop is tested here
    on a faked model."""

    def run_it(self, max_usd, *answers):
        client = gta5_requests.RecordingClient(*[FakeMessageStream([a]) for a in answers])
        printed = io.StringIO()
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client), \
             contextlib.redirect_stdout(printed), tempfile.TemporaryDirectory() as folder, \
             mock.patch.object(tempfile, "tempdir", folder):
            ok = asyncio.run(manual_verify_sixm.run(list(manual_verify_sixm.TASKS), "standard", max_usd))
        return ok, client.requests, printed.getvalue()

    def test_it_prints_the_findings_the_correction_the_tokens_and_the_cost(self):
        ok, sent, printed = self.run_it(5.0, BROKEN, ANSWER, ANSWER, ANSWER)
        self.assertTrue(ok, printed)
        self.assertEqual(len(sent), 4)
        for words in ("critical BLOCKING  sixm-fivem-api  main.lua:", "sent back once", "output 12000", "cost: $0.16",
                      "3 of 3 delivered"):
            self.assertIn(words, printed)

    def test_nothing_starts_that_the_budget_may_not_pay_for(self):
        ok, sent, printed = self.run_it(0.10)
        self.assertEqual((ok, sent), (False, []))
        self.assertIn("0 of 3 delivered, $0.0000 spent (stopped by --max-usd)", printed)

    def test_what_a_build_spent_counts_against_the_next(self):
        one = manual_verify_sixm.first_call_usd("claude-sonnet-5-5", manual_verify_sixm.TASKS["taxi"])
        ok, sent, printed = self.run_it(one + 0.09, ANSWER, ANSWER, ANSWER)
        # Each build costs $0.0814 here: two fit, the third's worst case does not.
        self.assertEqual((ok, len(sent)), (False, 2), printed)


class ConversationPlatformMigrationTest(unittest.TestCase):
    def test_an_old_table_gets_the_column_and_every_chat_is_fivem(self):
        engine = create_engine("sqlite://")
        with engine.begin() as c:
            c.execute(sql("CREATE TABLE conversations (id INTEGER PRIMARY KEY, user_id INTEGER, title VARCHAR)"))
            c.execute(sql("INSERT INTO conversations (user_id, title) VALUES (1, 'old')"))
        models._migrate_conversation_platform(engine)
        models._migrate_conversation_platform(engine)          # safe to run again
        self.assertIn("platform", [c["name"] for c in inspect(engine).get_columns("conversations")])
        with engine.begin() as c:
            self.assertEqual(c.execute(sql("SELECT platform FROM conversations")).scalar(), "gta5-fivem")
            c.execute(sql("INSERT INTO conversations (user_id, title) VALUES (1, 'written by the old version')"))
            self.assertEqual(c.execute(sql("SELECT COUNT(*) FROM conversations WHERE platform = 'gta5-fivem'")).scalar(), 2)

    def test_a_database_without_the_table_is_left_alone(self):
        models._migrate_conversation_platform(create_engine("sqlite://"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
