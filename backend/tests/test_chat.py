"""Tests for the ScriptForge chat (2026-09-26).

Covers chat_store helpers, the streaming planner/edit generators, the
_sse_response on_finish hook, and the /chat/* endpoints. Anthropic is always
faked — nothing here spends money.

Run directly:  python3 tests/test_chat.py
"""
import asyncio
import json
import os
import re
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
from admin_session import trust_admin_session  # noqa: E402  (tests/ is on sys.path when run directly)

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User, Generation, Conversation, ChatMessage, CreditLedger, Purchase
import chat_store


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def make_user(db, credits=0, email="chat@test.io"):
    user = User(email=email, password_hash="x", credits=credits, generations_used=0, email_verified=True)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def collect(agen):
    async def _run():
        return [item async for item in agen]
    return asyncio.run(_run())


class ChatStoreTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user = make_user(self.db)

    def _conv(self, user_id=None):
        c = Conversation(user_id=user_id or self.user.id)
        self.db.add(c)
        self.db.commit()
        self.db.refresh(c)
        return c

    def _gen(self, files):
        g = Generation(user_id=self.user.id, type="script", input_params="{}",
                       output=json.dumps({"title": "Drug lab", "files": files}), credits_charged=4)
        self.db.add(g)
        self.db.commit()
        self.db.refresh(g)
        return g

    def test_new_conversation_defaults(self):
        c = self._conv()
        self.assertEqual(c.title, chat_store.DEFAULT_TITLE)
        self.assertEqual(c.framework, "QBCore")
        self.assertEqual(c.tier, "standard")

    def test_title_collapses_whitespace(self):
        self.assertEqual(chat_store.conversation_title("  drug   lab\n"), "drug lab")

    def test_title_long_text_cut_at_word_boundary(self):
        title = chat_store.conversation_title("station " * 30)
        self.assertTrue(title.endswith("…"))
        self.assertLessEqual(len(title), chat_store.TITLE_MAX_LEN + 1)
        self.assertNotIn("  ", title)

    def test_title_empty_is_default(self):
        self.assertEqual(chat_store.conversation_title("   "), chat_store.DEFAULT_TITLE)

    def test_owned_conversation_hides_other_users(self):
        other = make_user(self.db, email="other@test.io")
        c = self._conv(other.id)
        self.assertIsNone(chat_store.get_owned_conversation(self.db, self.user.id, c.id))
        self.assertEqual(chat_store.get_owned_conversation(self.db, other.id, c.id).id, c.id)

    def test_first_user_text_and_latest_plan(self):
        c = self._conv()
        chat_store.add_message(self.db, c.id, "user", "text", "drug lab")
        chat_store.add_message(self.db, c.id, "assistant", "plan", "PLAN 1")
        chat_store.add_message(self.db, c.id, "user", "text", "add cooldown")
        chat_store.add_message(self.db, c.id, "assistant", "plan", "PLAN 2")
        msgs = chat_store.messages_for(self.db, c.id)
        self.assertEqual([m.content for m in msgs], ["drug lab", "PLAN 1", "add cooldown", "PLAN 2"])
        self.assertEqual(chat_store.first_user_text(msgs), "drug lab")
        self.assertEqual(chat_store.latest_plan(msgs), "PLAN 2")

    def test_latest_plan_none_when_no_plan(self):
        self.assertIsNone(chat_store.latest_plan([]))
        self.assertIsNone(chat_store.first_user_text([]))

    def test_plan_idea_is_message_before_first_plan(self):
        c = self._conv()
        chat_store.add_message(self.db, c.id, "user", "text", "asdf")
        chat_store.add_message(self.db, c.id, "assistant", "error", "Planning failed")
        chat_store.add_message(self.db, c.id, "user", "text", "drug lab")
        chat_store.add_message(self.db, c.id, "assistant", "plan", "PLAN 1")
        chat_store.add_message(self.db, c.id, "user", "text", "add police alert")
        chat_store.add_message(self.db, c.id, "assistant", "plan", "PLAN 2")
        msgs = chat_store.messages_for(self.db, c.id)
        self.assertEqual(chat_store.plan_idea(msgs), "drug lab")

    def test_plan_idea_none_when_no_plan(self):
        self.assertIsNone(chat_store.plan_idea([]))

    def test_latest_files_reads_last_build(self):
        c = self._conv()
        old = self._gen([{"name": "old.lua", "language": "lua", "content": "1"}])
        new = self._gen([{"name": "new.lua", "language": "lua", "content": "2"}])
        chat_store.add_message(self.db, c.id, "assistant", "build", "", generation_id=old.id)
        chat_store.add_message(self.db, c.id, "assistant", "build", "", generation_id=new.id)
        chat_store.add_message(self.db, c.id, "assistant", "error", "boom")
        files = chat_store.latest_files(self.db, chat_store.messages_for(self.db, c.id))
        self.assertEqual(files[0]["name"], "new.lua")

    def test_latest_files_never_edits_a_convert(self):
        # plan 'drug lab' -> build -> convert a garage -> revise -> Update script
        # must edit the drug lab, not the garage the planner never saw.
        c = self._conv()
        lab = self._gen([{"name": "lab.lua", "language": "lua", "content": "1"}])
        garage = self._gen([{"name": "garage.lua", "language": "lua", "content": "2"}])
        chat_store.add_message(self.db, c.id, "assistant", "build", "", generation_id=lab.id)
        chat_store.add_message(self.db, c.id, "assistant", "convert", "", generation_id=garage.id)
        files = chat_store.latest_files(self.db, chat_store.messages_for(self.db, c.id))
        self.assertEqual(files[0]["name"], "lab.lua")
        only_convert = self._conv()
        chat_store.add_message(self.db, only_convert.id, "assistant", "convert", "", generation_id=garage.id)
        self.assertIsNone(chat_store.latest_files(self.db, chat_store.messages_for(self.db, only_convert.id)))

    def test_latest_files_none_without_build(self):
        c = self._conv()
        chat_store.add_message(self.db, c.id, "assistant", "plan", "PLAN")
        self.assertIsNone(chat_store.latest_files(self.db, chat_store.messages_for(self.db, c.id)))

    def test_plans_used_today_counts_only_chat_plans_in_last_24h(self):
        now = datetime(2026, 9, 26, 12, 0, 0)
        for hours in (1, 23, 25):
            self.db.add(Generation(user_id=self.user.id, type="chat_plan", input_params="{}",
                                   created_at=now - timedelta(hours=hours)))
        self.db.add(Generation(user_id=self.user.id, type="script_prompt", input_params="{}", created_at=now))
        other = make_user(self.db, email="other@test.io")
        self.db.add(Generation(user_id=other.id, type="chat_plan", input_params="{}", created_at=now))
        self.db.commit()
        self.assertEqual(chat_store.plans_used_today(self.db, self.user.id, now=now), 2)

    def test_plan_daily_limit_env(self):
        with mock.patch.dict(os.environ, {"PLAN_DAILY_LIMIT": "5"}):
            self.assertEqual(chat_store.plan_daily_limit(), 5)
        with mock.patch.dict(os.environ, {"PLAN_DAILY_LIMIT": "junk"}):
            self.assertEqual(chat_store.plan_daily_limit(), 20)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PLAN_DAILY_LIMIT", None)
            self.assertEqual(chat_store.plan_daily_limit(), 20)

    def test_add_message_bumps_conversation_updated_at(self):
        c = self._conv()
        c.updated_at = datetime(2020, 1, 1)
        self.db.commit()
        chat_store.add_message(self.db, c.id, "user", "text", "hi")
        self.db.refresh(c)
        self.assertGreater(c.updated_at, datetime(2020, 1, 1))

    def test_serialize_message_includes_generation_files(self):
        c = self._conv()
        g = self._gen([{"name": "client.lua", "language": "lua", "content": "print(1)"}])
        m = chat_store.add_message(self.db, c.id, "assistant", "build", "", generation_id=g.id)
        d = chat_store.serialize_message(self.db, m, self.user.id)
        self.assertEqual(d["kind"], "build")
        self.assertEqual(d["generation_id"], g.id)
        self.assertEqual(d["files"][0]["name"], "client.lua")
        self.assertEqual(d["title"], "Drug lab")
        self.assertEqual(d["credits_charged"], 4)
        self.assertTrue(d["created_at"].endswith("Z"))

    def test_serialize_plain_message_has_no_files(self):
        c = self._conv()
        m = chat_store.add_message(self.db, c.id, "user", "text", "hi")
        d = chat_store.serialize_message(self.db, m, self.user.id)
        self.assertNotIn("files", d)
        self.assertEqual(d["content"], "hi")

    def test_serialize_never_shows_another_users_generation(self):
        # SQLite reuses rowids: a stray message pointing at someone else's
        # generation must not leak its files, with or without the prefetch.
        other = make_user(self.db, email="other@test.io")
        g = self._gen([{"name": "secret.lua", "language": "lua", "content": "x"}])
        c = self._conv(other.id)
        m = chat_store.add_message(self.db, c.id, "assistant", "build", "", generation_id=g.id)
        self.assertNotIn("files", chat_store.serialize_message(self.db, m, other.id))
        gens = chat_store.generations_for(self.db, [m], other.id)
        self.assertNotIn("files", chat_store.serialize_message(self.db, m, other.id, gens))
        self.assertIn("files", chat_store.serialize_message(self.db, m, self.user.id))

    def test_resolve_pending_writes_nothing_once_the_conversation_is_gone(self):
        c = self._conv()
        pending = chat_store.add_pending(self.db, c.id, "build")
        self.db.query(ChatMessage).filter(ChatMessage.conversation_id == c.id).delete()
        self.db.delete(c)
        self.db.commit()
        self.assertIsNone(chat_store.resolve_pending(self.db, pending.id, "build", generation_id=1))
        self.assertEqual(self.db.query(ChatMessage).count(), 0)

    def test_add_owned_message_skips_a_conversation_the_user_no_longer_owns(self):
        other = make_user(self.db, email="other@test.io")
        reused = self._conv(other.id)          # e.g. SQLite handed the deleted id to someone else
        self.assertIsNone(chat_store.add_owned_message(self.db, self.user.id, reused.id,
                                                       "assistant", "plan", "PLAN"))
        self.assertEqual(self.db.query(ChatMessage).count(), 0)

    def test_running_message_ignores_stale_placeholders(self):
        c = self._conv()
        p = chat_store.add_pending(self.db, c.id, "build")
        msgs = chat_store.messages_for(self.db, c.id)
        self.assertEqual(chat_store.running_message(msgs).id, p.id)
        later = datetime.utcnow() + chat_store.PENDING_STALE_AFTER
        self.assertIsNone(chat_store.running_message(msgs, now=later))

    def test_plan_requests_are_the_messages_that_produced_plans(self):
        c = self._conv()
        for role, kind, text in (("user", "text", "hud"), ("assistant", "plan", "P1"),
                                 ("user", "text", "zzz"), ("assistant", "error", "failed"),
                                 ("user", "text", "add payments"), ("assistant", "plan", "P2")):
            chat_store.add_message(self.db, c.id, role, kind, text)
        self.assertEqual(chat_store.plan_requests(chat_store.messages_for(self.db, c.id)),
                         ["hud", "add payments"])

    def test_serialize_conversation(self):
        c = self._conv()
        d = chat_store.serialize_conversation(c)
        self.assertEqual(set(d), {"id", "title", "framework", "tier", "updated_at"})


import admin_metrics
import ai_generator
import build_parts
import build_size
import main
import model_tiers

# These suites test the planner. The questions the Plan step asks before a
# vague first plan (first_build.py) have their own suite, test_first_build.py.
_no_questions = mock.patch.object(main, "_plan_gate", return_value=None)


def setUpModule():
    _no_questions.start()


def tearDownModule():
    _no_questions.stop()



class _FakeUsage:
    input_tokens = 10
    output_tokens = 20
    cache_read_input_tokens = 0
    cache_creation_input_tokens = 0


class _FakeStream:
    def __init__(self, chunks, stop_reason):
        self._chunks = chunks
        self._stop = stop_reason

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    @property
    def text_stream(self):
        async def gen():
            for c in self._chunks:
                yield c
        return gen()

    async def get_final_message(self):
        return type("Resp", (), {"stop_reason": self._stop, "usage": _FakeUsage()})()


def fake_anthropic(chunks, stop_reason="end_turn", captured=None):
    client = type("Client", (), {})()
    client.messages = type("Messages", (), {})()

    def stream(**kwargs):
        if captured is not None:
            captured.update(kwargs)
        return _FakeStream(chunks, stop_reason)

    client.messages.stream = stream
    return client


class StreamPlannerTest(unittest.TestCase):
    def _run(self, chunks, stop_reason="end_turn", **kw):
        captured = {}
        with mock.patch.object(ai_generator, "_get_anthropic_client",
                               return_value=fake_anthropic(chunks, stop_reason, captured)):
            events = collect(ai_generator.stream_expand_script_prompt("drug lab", "QBCore", **kw))
        return events, captured

    def test_streams_chunks_then_done(self):
        events, captured = self._run(["PLAN ", "TEXT"])
        self.assertEqual([e for e in events if e[0] == "chunk"], [("chunk", "PLAN "), ("chunk", "TEXT")])
        kind, result = events[-1]
        self.assertEqual(kind, "done")
        # The plan opens with its type, the next revision's floor.
        self.assertTrue(result["prompt"].startswith("Resource type: ECONOMIC\nPLAN TEXT"))
        self.assertEqual(result["model"], ai_generator.PLAN_MODEL)
        self.assertEqual(result["usage"]["output_tokens"], 20)
        self.assertEqual(captured["model"], ai_generator.PLAN_MODEL)

    def test_first_plan_has_no_revision_block(self):
        _, captured = self._run(["PLAN"])
        content = captured["messages"][0]["content"]
        self.assertIn("drug lab", content)
        self.assertNotIn("Current ScriptForge prompt", content)

    def test_revision_includes_previous_plan_and_change(self):
        _, captured = self._run(["PLAN 2"], previous_plan="OLD PLAN BODY", revision="add a 10 min cooldown")
        content = captured["messages"][0]["content"]
        self.assertIn("OLD PLAN BODY", content)
        self.assertIn("add a 10 min cooldown", content)
        self.assertIn("COMPLETE revised prompt", content)

    def test_truncated_plan_raises(self):
        with self.assertRaises(ai_generator.UnusableOutputError) as cm:
            self._run(["PLAN"], stop_reason="max_tokens")
        self.assertIn("too long to write in one go", str(cm.exception))
        # A first plan has no plan to shorten yet.
        self.assertIn("smaller first version", str(cm.exception))
        with self.assertRaises(ai_generator.UnusableOutputError) as cm:
            self._run(["PLAN"], stop_reason="max_tokens", previous_plan="OLD PLAN", revision="add a cooldown")
        self.assertIn("too long to write in one go", str(cm.exception))
        self.assertIn("smaller change", str(cm.exception))

    def test_a_first_plan_keeps_its_budget(self):
        # Every plan is free (20 a day per account), so a first plan, written
        # from a short idea, keeps the 4096 tokens it always had: 8192 for
        # every call raised a zero-credit account's worst day by ~70%.
        _, captured = self._run(["PLAN"])
        self.assertEqual(captured["max_tokens"], ai_generator.PLAN_FIRST_MAX_TOKENS)
        self.assertEqual(ai_generator.PLAN_FIRST_MAX_TOKENS, 4096)

    def test_a_revision_has_room_to_rewrite_the_plan_it_revises(self):
        # A revision re-writes the whole plan: a hand edit of up to
        # MAX_PLAN_CHARS (about 4 characters a token), or a Plan-off spec grown
        # by "Requested change:" lines, plus the change itself.
        def budget(previous):
            _, captured = self._run(["PLAN 2"], previous_plan=previous, revision="add a 10 min cooldown")
            return captured["max_tokens"]

        self.assertEqual(budget("Framework: QBCore. A drug lab.\n- 3 stations"), ai_generator.PLAN_FIRST_MAX_TOKENS)
        largest = "- " + "x" * (main.MAX_PLAN_CHARS - 2)
        self.assertGreaterEqual(budget(largest), main.MAX_PLAN_CHARS // 4 + 1024)
        self.assertLessEqual(budget(largest), ai_generator.PLAN_MAX_TOKENS)
        self.assertLess(budget("y" * 8000), budget("y" * 12000))         # it grows with the plan
        self.assertEqual(budget("z" * 200_000), ai_generator.PLAN_MAX_TOKENS)   # never past the cap
        # The cap is what the admin cost table counts a plan call at.
        self.assertEqual(ai_generator.PLAN_MAX_TOKENS, 8192)

    def test_a_refused_plan_is_not_a_plan(self):
        # The text written before a refusal is no plan to build from.
        with self.assertRaises(ai_generator.UnusableOutputError) as cm:
            self._run(["Framework: QBCore. A drug lab where ", "players"], stop_reason="refusal")
        self.assertIn("declined", str(cm.exception))

    def test_empty_plan_raises(self):
        with self.assertRaises(ai_generator.UnusableOutputError):
            self._run(["   "])


class StreamEditScriptTest(unittest.TestCase):
    FILES = [
        {"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'"},
        {"name": "client.lua", "language": "lua", "content": "print('old client')"},
        {"name": "README.md", "language": "markdown",
         "content": "# Drug lab\n\nA QBCore FiveM resource generated by RP Forge ScriptForge.\n\nauto readme"},
    ]

    def _run(self, agen_factory):
        captured = {}

        async def fake_claude_stream(messages, model=None, total_files=None):
            captured["messages"] = messages
            captured["model"] = model
            yield "chunk", "=== client.lua ===\n"
            yield "file_start", {"name": "client.lua", "index": 1, "total": None}
            yield "final", {"raw": "RAW", "truncated": False, "usage": {"output_tokens": 5}}

        async def fake_finish(messages, raw, truncated, usage, resolved_framework, description, model,
                              update=False, **kwargs):
            captured["finish"] = (raw, truncated, resolved_framework, description, model)
            captured["update"] = update
            return {"files": [{"name": "client.lua"}], "model": model}

        with mock.patch.object(ai_generator, "_claude_stream", fake_claude_stream), \
             mock.patch.object(ai_generator, "_finish_script", fake_finish):
            events = collect(agen_factory())
        return events, captured

    def test_edit_sends_current_files_and_plan(self):
        events, captured = self._run(lambda: ai_generator.stream_edit_script(
            self.FILES, "Drug lab. Cooldown is 10 minutes.", "QBCore", model="claude-opus-4-8"))
        content = captured["messages"][0]["content"]
        self.assertIn("=== client.lua ===\nprint('old client')", content)
        self.assertIn("=== fxmanifest.lua ===", content)
        self.assertNotIn("auto readme", content)            # generated README is not fed back
        self.assertIn("Revised specification", content)
        self.assertIn("Cooldown is 10 minutes", content)
        self.assertEqual(captured["model"], "claude-opus-4-8")
        self.assertEqual([e[0] for e in events], ["chunk", "file_start", "committed", "done"])
        self.assertEqual(events[-1][1]["model"], "claude-opus-4-8")
        self.assertEqual(captured["finish"][3], "Drug lab. Cooldown is 10 minutes.")
        self.assertTrue(captured["update"])     # a cut-off update asks for a smaller change

    def test_edit_keeps_a_readme_rp_forge_did_not_generate(self):
        files = self.FILES[:2] + [{"name": "README.md", "language": "markdown",
                                   "content": "# My lab\nPut the MLO in stream/ first."}]
        _, captured = self._run(lambda: ai_generator.stream_edit_script(files, "Drug lab.", "QBCore"))
        self.assertIn("Put the MLO in stream/ first.", captured["messages"][0]["content"])

    def test_edit_budget_flags_resources_too_large_for_the_tier(self):
        big = [{"name": "client.lua", "content": "x" * 120_000}]
        needed, allowed = ai_generator.edit_budget(big, "claude-sonnet-5-5")
        self.assertGreater(needed, allowed)
        needed, allowed = ai_generator.edit_budget(self.FILES, "claude-sonnet-5-5")
        self.assertLess(needed, allowed)

    def test_generate_script_still_streams_through_shared_path(self):
        events, captured = self._run(lambda: ai_generator.stream_generate_script(
            "Drug lab with 3 stations", "QBCore", "", model="claude-sonnet-5-5"))
        self.assertIn("Drug lab with 3 stations", captured["messages"][0]["content"])
        self.assertNotIn("Revised specification", captured["messages"][0]["content"])
        self.assertEqual([e[0] for e in events], ["chunk", "file_start", "committed", "done"])
        self.assertEqual(captured["finish"][3], "Drug lab with 3 stations")
        self.assertFalse(captured["update"])


def parse_sse(chunks) -> "list[dict]":
    events = []
    for chunk in chunks:
        for line in chunk.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: "):]))
    return events


async def _ok_events():
    yield "chunk", "x"
    yield "done", {"files": [{"name": "a.lua"}], "model": "claude-opus-4-8", "usage": {"output_tokens": 1}}


async def _failing_events():
    yield "chunk", "x"
    raise ai_generator.UnusableOutputError("the response hit the model's output-token ceiling",
                                           usage={"output_tokens": 9}, model="claude-opus-4-8")


class SseOnFinishTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        # The stream closes the session when it ends, detaching loaded objects —
        # keep the id, not the User.
        self.user_id = make_user(self.db, credits=0).id   # the 4-credit hold was already taken
        self.calls = []

    def _run(self, events, on_finish):
        return parse_sse(collect(main._sse_response(events, self.db, self.user_id, "script", {}, 4,
                                                    fallback_model="claude-opus-4-8", on_finish=on_finish)))

    def test_success_calls_hook_with_generation_and_merges_result(self):
        def hook(gen, error):
            self.calls.append((gen.credits_charged, error))
            return {"chat_message": {"id": 7}}
        events = self._run(_ok_events(), hook)
        self.assertEqual(self.calls, [(4, None)])
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(events[-1]["chat_message"], {"id": 7})
        self.assertEqual(self.db.get(User, self.user_id).credits, 0)      # hold kept

    def test_failure_calls_hook_with_error_and_refunds(self):
        def hook(gen, error):
            self.calls.append((gen, error))
            return {"chat_message": {"id": 8}}
        events = self._run(_failing_events(), hook)
        self.assertIsNone(self.calls[0][0])
        self.assertIn("No credit was charged", self.calls[0][1])
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(events[-1]["chat_message"], {"id": 8})
        self.assertEqual(self.db.get(User, self.user_id).credits, 4)      # hold released

    def test_hook_exception_does_not_break_stream(self):
        def hook(gen, error):
            raise RuntimeError("db down")
        events = self._run(_ok_events(), hook)
        self.assertEqual(events[-1]["type"], "done")
        self.assertNotIn("chat_message", events[-1])

    def test_no_hook_is_unchanged(self):
        events = self._run(_ok_events(), None)
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(events[-1]["credits_charged"], 4)


from fastapi.testclient import TestClient
from models import get_db
from auth import get_current_user
from stream_client import (FINAL_USAGE, FULL_TEXT, START_USAGE, FakeAnthropic, FakeMessageStream, Pipeline, cut_short, leave,
                           settle, text_of)


class ChatApiBase(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user = make_user(self.db, credits=5)
        self.user_id = self.user.id

        def override_db():
            try:
                yield self.db
            finally:
                self.db.close()

        main.app.dependency_overrides[get_db] = override_db
        # Re-load per request: override_db closes the session after every request,
        # and a commit inside a request expires loaded objects — reusing one User
        # object across several requests would raise DetachedInstanceError.
        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, self.user_id)
        self.client = TestClient(main.app)
        from rate_limit import generate_user_limiter, generate_ip_limiter
        generate_user_limiter.reset()
        generate_ip_limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def reload_user(self):
        return self.db.get(User, self.user_id)

    def create(self, **body):
        r = self.client.post("/chat/conversations", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()


class ConversationCrudTest(ChatApiBase):
    def test_create_defaults(self):
        c = self.create()
        self.assertEqual(c["title"], "New chat")
        self.assertEqual(c["tier"], "standard")
        self.assertEqual(c["framework"], "QBCore")

    def test_create_with_tier_and_framework(self):
        c = self.create(framework="ESX", model="pro")
        self.assertEqual((c["framework"], c["tier"]), ("ESX", "pro"))

    def test_create_unknown_tier_is_400(self):
        r = self.client.post("/chat/conversations", json={"model": "ultra"})
        self.assertEqual(r.status_code, 400)

    def test_list_only_own_newest_first(self):
        a = self.create()
        b = self.create()
        other = make_user(self.db, email="other@test.io")
        self.db.add(Conversation(user_id=other.id))
        self.db.commit()
        ids = [c["id"] for c in self.client.get("/chat/conversations").json()]
        self.assertEqual(ids, [b["id"], a["id"]])

    def test_get_returns_messages(self):
        c = self.create()
        chat_store.add_message(self.db, c["id"], "user", "text", "hello")
        body = self.client.get(f"/chat/conversations/{c['id']}").json()
        self.assertEqual([m["content"] for m in body["messages"]], ["hello"])

    def test_other_users_conversation_is_404_everywhere(self):
        other = make_user(self.db, email="other@test.io")
        conv = Conversation(user_id=other.id)
        self.db.add(conv)
        self.db.commit()
        cid = conv.id
        self.assertEqual(self.client.get(f"/chat/conversations/{cid}").status_code, 404)
        self.assertEqual(self.client.patch(f"/chat/conversations/{cid}", json={"title": "x"}).status_code, 404)
        self.assertEqual(self.client.delete(f"/chat/conversations/{cid}").status_code, 404)

    def test_rename(self):
        c = self.create()
        r = self.client.patch(f"/chat/conversations/{c['id']}", json={"title": "  Heist  "})
        self.assertEqual(r.json()["title"], "Heist")

    def test_rename_blank_is_400(self):
        c = self.create()
        r = self.client.patch(f"/chat/conversations/{c['id']}", json={"title": "   "})
        self.assertEqual(r.status_code, 400)

    def test_delete_removes_messages_but_keeps_generations(self):
        c = self.create()
        g = Generation(user_id=self.user_id, type="script", input_params="{}", output="{}", credits_charged=1)
        self.db.add(g)
        self.db.commit()
        gid = g.id
        chat_store.add_message(self.db, c["id"], "assistant", "build", "", generation_id=gid)
        self.assertEqual(self.client.delete(f"/chat/conversations/{c['id']}").json(), {"deleted": True})
        self.assertEqual(self.db.query(ChatMessage).count(), 0)
        self.assertEqual(self.db.query(Conversation).count(), 0)
        self.assertIsNotNone(self.db.get(Generation, gid))


async def fake_plan_ok(idea, framework, previous_plan=None, revision=None, classify_from=None):
    fake_plan_ok.calls.append({"idea": idea, "previous_plan": previous_plan, "revision": revision})
    fake_plan_ok.classify.append(classify_from)
    yield "chunk", "PLAN "
    yield "done", {"prompt": f"PLAN for {revision or idea}", "model": "claude-sonnet-4-6",
                   "usage": {"output_tokens": 50}}
fake_plan_ok.calls = []
fake_plan_ok.classify = []


async def fake_plan_fail(idea, framework, previous_plan=None, revision=None, classify_from=None):
    yield "chunk", "PL"
    raise ai_generator.UnusableOutputError("Prompt Builder returned empty or incomplete output",
                                           usage={"output_tokens": 4096}, model="claude-sonnet-4-6")


async def fake_plan_disconnect(idea, framework, previous_plan=None, revision=None, classify_from=None):
    # Simulates a client disconnect mid-stream: CancelledError/GeneratorExit are
    # BaseException, not Exception, so _chat_plan_sse's `except Exception` does
    # not catch this — it propagates out of the SSE body entirely.
    yield "chunk", "PLAN "
    raise asyncio.CancelledError()


def _script_result(model):
    return {"title": "Drug lab", "framework": "QBCore",
            "files": [{"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'"},
                      {"name": "client.lua", "language": "lua", "content": "print(1)"}],
            "truncated": False, "validated": True, "validation_errors": [],
            "model": model, "usage": {"output_tokens": 300}}


async def fake_build_ok(description, framework, features="", model=None, **kwargs):
    fake_build_ok.calls.append(description)
    yield "chunk", "=== fxmanifest.lua ===\n"
    yield "file_start", {"name": "fxmanifest.lua", "index": 1, "total": None}
    yield "done", _script_result(model)
fake_build_ok.calls = []


async def fake_build_fail(description, framework, features="", model=None):
    yield "chunk", "=== fxmanifest.lua ===\n"
    raise ai_generator.UnusableOutputError("the model reached its output token limit",
                                           usage={"output_tokens": 32000}, model=model)


async def fake_edit_ok(files, plan, framework, model=None, **kwargs):
    fake_edit_ok.calls.append({"files": files, "plan": plan, **kwargs})
    yield "done", _script_result(model)
fake_edit_ok.calls = []


async def fake_build_kw(description, framework, features="", model=None, **kwargs):
    """stream_generate_script, delivered, with everything it was called with."""
    fake_build_kw.calls.append({"description": description, **kwargs})
    yield "done", _script_result(model)
fake_build_kw.calls = []


async def fake_parts_ok(description, framework, *, model=None, credits=None, files=None, **kwargs):
    """ai_generator.stream_build_in_parts, delivered."""
    fake_parts_ok.calls.append({"description": description, "credits": credits, "files": files, **kwargs})
    yield "chunk", "=== fxmanifest.lua ===\n"
    yield "file_start", {"name": "fxmanifest.lua", "index": 1, "total": None}
    yield "committed", None
    yield "done", {**_script_result(model), "parts": 2, "left_out": ""}
fake_parts_ok.calls = []


async def fake_parts_cut_off(description, framework, *, model=None, credits=None, files=None, **kwargs):
    """A build in parts that ran out of room."""
    yield "chunk", "=== fxmanifest.lua ===\n"
    raise ai_generator.UnusableOutputError(ai_generator.too_big_to_write(model, in_parts=True),
                                           usage={"output_tokens": 90000}, model=model, category="truncated")


async def fake_convert_ok(code, from_framework, to_framework, model=None, note="", credits=None, in_parts=False, cap_usd=None):
    fake_convert_ok.notes.append(note)
    yield "chunk", "=== server.lua ===\n"
    yield "done", {"title": "conv", "from_framework": from_framework, "to_framework": to_framework,
                   "files": [{"name": "server.lua", "language": "lua", "content": "print(2)"}],
                   "truncated": False, "validated": True, "validation_errors": [],
                   "model": model, "usage": {"output_tokens": 100}}


fake_convert_ok.notes = []


class ChatEndpointBase(ChatApiBase):
    def setUp(self):
        super().setUp()
        fake_plan_ok.calls.clear()
        fake_plan_ok.classify.clear()
        fake_convert_ok.notes.clear()
        fake_build_ok.calls.clear()
        fake_edit_ok.calls.clear()
        fake_build_kw.calls.clear()
        fake_parts_ok.calls.clear()
        self.conv = self.create()
        self.cid = self.conv["id"]

    def send(self, **body):
        return self.client.post(f"/chat/conversations/{self.cid}/message", json=body)

    def events(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        return parse_sse([r.text])

    def bought(self):
        """A paid pack: every build at its tier's price, no free first one on Pro."""
        self.db.add(Purchase(id=f"paid-{self.user_id}", user_id=self.user_id, pack="starter",
                                    credits_purchased=10, amount=499, currency="eur", payment_status="paid"))
        self.db.commit()

    def seed_plan(self, text="PLAN v1"):
        chat_store.add_message(self.db, self.cid, "user", "text", "drug lab")
        chat_store.add_message(self.db, self.cid, "assistant", "plan", text)


class ChatMessageEndpointTest(ChatEndpointBase):

    # ── plan ────────────────────────────────────────────────────────────────
    def test_plan_is_free_streams_and_persists(self):
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            ev = self.events(self.send(action="plan", text="drug lab with 3 stations"))
        self.assertEqual(ev[0], {"type": "chunk", "text": "PLAN "})
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual(ev[-1]["chat_message"]["kind"], "plan")
        self.assertEqual(self.reload_user().credits, 5)
        msgs = chat_store.messages_for(self.db, self.cid)
        self.assertEqual([(m.role, m.kind) for m in msgs], [("user", "text"), ("assistant", "plan")])
        gen = self.db.query(Generation).filter(Generation.type == "chat_plan").one()
        self.assertEqual(gen.credits_charged, 0)
        self.assertEqual(self.db.get(Conversation, self.cid).title, "drug lab with 3 stations")

    def test_second_plan_revises_previous(self):
        self.seed_plan("PLAN v1")
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="add a 10 min cooldown"))
        self.assertEqual(fake_plan_ok.calls[-1],
                         {"idea": "drug lab", "previous_plan": "PLAN v1", "revision": "add a 10 min cooldown"})

    def test_plan_too_short_is_400(self):
        self.assertEqual(self.send(action="plan", text="hi").status_code, 400)

    def test_plan_cap_is_429(self):
        with mock.patch.dict(os.environ, {"PLAN_DAILY_LIMIT": "1"}), \
             mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="drug lab"))
            r = self.send(action="plan", text="add cooldown")
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()["detail"]["error"], "plan_limit")

    def test_plan_failure_persists_error_and_charges_nothing(self):
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_fail):
            ev = self.events(self.send(action="plan", text="drug lab"))
        self.assertEqual(ev[-1]["type"], "error")
        self.assertEqual(ev[-1]["chat_message"]["kind"], "error")
        self.assertEqual(self.reload_user().credits, 5)
        gen = self.db.query(Generation).filter(Generation.type == "chat_plan").one()
        self.assertIsNone(gen.output)

    def test_successful_plan_leaves_exactly_one_row_with_output(self):
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="drug lab with 3 stations"))
        rows = self.db.query(Generation).filter(Generation.type == "chat_plan").all()
        self.assertEqual(len(rows), 1)
        self.assertIsNotNone(rows[0].output)
        self.assertEqual(rows[0].credits_charged, 0)

    def test_plan_disconnect_still_counts_against_daily_cap(self):
        # The stream never reaches a 'done' event — it raises CancelledError,
        # a BaseException that bypasses _chat_plan_sse's `except Exception` —
        # simulating a client that disconnected mid-plan. The chat_plan row
        # must already exist (inserted before streaming started) so it still
        # counts toward PLAN_DAILY_LIMIT.
        with mock.patch.dict(os.environ, {"PLAN_DAILY_LIMIT": "1"}), \
             mock.patch.object(main, "stream_expand_script_prompt", fake_plan_disconnect):
            r1 = self.send(action="plan", text="drug lab")
        self.assertEqual(r1.status_code, 200)
        rows = self.db.query(Generation).filter(Generation.type == "chat_plan").all()
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0].output)
        with mock.patch.dict(os.environ, {"PLAN_DAILY_LIMIT": "1"}), \
             mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            r2 = self.send(action="plan", text="add cooldown")
        self.assertEqual(r2.status_code, 429)
        # Still exactly one row — the cap blocked a second insert.
        self.assertEqual(self.db.query(Generation).filter(Generation.type == "chat_plan").count(), 1)

    def test_new_idea_used_after_failed_first_plan(self):
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_fail):
            self.events(self.send(action="plan", text="bad idea"))
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="weed farm with 3 stations"))
        self.assertEqual(fake_plan_ok.calls[-1],
                         {"idea": "weed farm with 3 stations", "previous_plan": None, "revision": None})

    def test_revision_idea_survives_failed_first_attempt(self):
        # asdf fails -> "drug lab" plans successfully -> the revision's idea
        # must be "drug lab" (the message before the FIRST plan), not "asdf"
        # (the thread's overall first user message).
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_fail):
            self.events(self.send(action="plan", text="asdf"))
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="drug lab"))
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="add police alert"))
        self.assertEqual(fake_plan_ok.calls[-1]["idea"], "drug lab")

    def test_revision_idea_ignores_earlier_convert(self):
        # A convert earlier in the thread has its own user "text" message
        # (first_user_text would return it) but is not a plan — plan_idea must
        # skip straight past it to the message right before the first plan.
        with mock.patch.object(main, "stream_convert_script", fake_convert_ok):
            self.events(self.send(action="convert", code="print('esx')", from_framework="ESX",
                                  framework="QBCore"))
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="weed farm"))
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="add ranks"))
        self.assertEqual(fake_plan_ok.calls[-1]["idea"], "weed farm")

    # ── build ───────────────────────────────────────────────────────────────
    def test_build_without_plan_is_400(self):
        self.assertEqual(self.send(action="build", model="plus").status_code, 400)
        self.assertEqual(self.reload_user().credits, 5)

    def test_build_charges_tier_and_persists_files(self):
        self.bought()
        self.seed_plan("PLAN v1")
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            ev = self.events(self.send(action="build", model="plus"))
        self.assertEqual(fake_build_ok.calls, ["PLAN v1"])
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual(ev[-1]["credits_charged"], 2)
        self.assertEqual(ev[-1]["chat_message"]["kind"], "build")
        self.assertEqual(ev[-1]["chat_message"]["files"][1]["name"], "client.lua")
        self.assertEqual(self.reload_user().credits, 3)
        self.assertEqual(self.db.get(Conversation, self.cid).tier, "plus")

    def test_build_after_build_edits_previous_files(self):
        self.seed_plan("PLAN v1")
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            self.events(self.send(action="build", model="standard"))
        chat_store.add_message(self.db, self.cid, "assistant", "plan", "PLAN v2")
        with mock.patch.object(main, "stream_generate_script", fake_build_fail), \
             mock.patch.object(main, "stream_edit_script", fake_edit_ok):
            ev = self.events(self.send(action="build", model="standard"))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual(fake_edit_ok.calls[0]["plan"], "PLAN v2")
        self.assertEqual(fake_edit_ok.calls[0]["files"][1]["name"], "client.lua")
        self.assertEqual(self.reload_user().credits, 3)

    def test_build_failure_refunds_and_persists_error(self):
        self.seed_plan()
        with mock.patch.object(main, "stream_generate_script", fake_build_fail):
            ev = self.events(self.send(action="build", model="plus"))
        self.assertEqual(ev[-1]["type"], "error")
        self.assertEqual(ev[-1]["chat_message"]["kind"], "error")
        self.assertIn("No credit was charged", ev[-1]["chat_message"]["content"])
        self.assertEqual(self.reload_user().credits, 5)

    def test_build_insufficient_credits_is_402_and_adds_nothing(self):
        self.seed_plan()
        before = len(chat_store.messages_for(self.db, self.cid))
        r = self.send(action="build", model="pro")          # 8 > 5
        self.assertEqual(r.status_code, 402)
        self.assertEqual(len(chat_store.messages_for(self.db, self.cid)), before)

    def test_build_exception_after_reserve_refunds_credits(self):
        # An error raised AFTER the credit hold but BEFORE the StreamingResponse
        # exists (so _sse_response never runs to release it) must not leak the
        # hold: _chat_build's try/except BaseException refunds it by hand.
        self.seed_plan()
        with mock.patch.object(chat_store, "latest_files", side_effect=RuntimeError("db down")):
            with self.assertRaises(RuntimeError):
                self.send(action="build", model="plus")
        self.assertEqual(self.reload_user().credits, 5)

    # ── convert ─────────────────────────────────────────────────────────────
    def test_convert_single_file_charges_standard(self):
        with mock.patch.object(main, "stream_convert_script", fake_convert_ok):
            ev = self.events(self.send(action="convert", code="print('esx')", from_framework="ESX",
                                       framework="QBCore"))
        self.assertEqual(ev[-1]["chat_message"]["kind"], "convert")
        self.assertEqual(self.reload_user().credits, 4)
        msgs = chat_store.messages_for(self.db, self.cid)
        self.assertEqual(msgs[0].content, "Convert ESX → QBCore")
        self.assertEqual(self.db.get(Conversation, self.cid).title, "Convert ESX → QBCore")

    def test_convert_multi_file_charges_the_resource_price(self):
        code = "=== client.lua ===\nprint(1)\n\n=== server.lua ===\nprint(2)"
        with mock.patch.object(main, "stream_convert_script", fake_convert_ok):
            self.events(self.send(action="convert", code=code, from_framework="ESX", framework="Qbox"))
        self.assertEqual(self.reload_user().credits, 1)

    def test_convert_requires_code_and_source_framework(self):
        self.assertEqual(self.send(action="convert", code="", from_framework="ESX").status_code, 400)
        self.assertEqual(self.send(action="convert", code="x", from_framework="").status_code, 400)
        self.assertEqual(self.send(action="convert", code="x", from_framework="ESX",
                                   framework="ESX").status_code, 400)

    def test_convert_exception_after_reserve_refunds_credits(self):
        # chat_store.add_message (called by _chat_convert AFTER _reserve_credits,
        # to record the user's "Convert X -> Y" message) raising must not leak
        # the credit hold — _chat_convert's try/except BaseException refunds it.
        with mock.patch.object(chat_store, "add_message", side_effect=RuntimeError("db down")):
            with self.assertRaises(RuntimeError):
                self.send(action="convert", code="print('esx')", from_framework="ESX", framework="QBCore")
        self.assertEqual(self.reload_user().credits, 5)

    # ── common ──────────────────────────────────────────────────────────────
    def test_unknown_action_is_400(self):
        self.assertEqual(self.send(action="delete").status_code, 400)

    def test_other_users_conversation_is_404(self):
        other = make_user(self.db, email="other@test.io")
        conv = Conversation(user_id=other.id)
        self.db.add(conv)
        self.db.commit()
        r = self.client.post(f"/chat/conversations/{conv.id}/message", json={"action": "plan", "text": "drug lab"})
        self.assertEqual(r.status_code, 404)


async def fake_plan_outage(idea, framework, previous_plan=None, revision=None, classify_from=None):
    # The provider failed before writing anything (e.g. a 529 Overloaded).
    raise RuntimeError("529 overloaded")
    yield  # pragma: no cover — makes this an async generator


async def fake_build_disconnect(description, framework, features="", model=None):
    yield "chunk", "=== fxmanifest.lua ===\n"
    raise asyncio.CancelledError()


class ChatReviewFixesTest(ChatEndpointBase):
    """Regressions for the 2026-09-26 chat review: in-flight builds, price and
    framework guards, rollback-before-refund, late messages, and plan cap
    accounting."""

    def kinds(self):
        return [(m.role, m.kind) for m in chat_store.messages_for(self.db, self.cid)]

    # ── a paid build in flight ──────────────────────────────────────────────
    def test_build_turns_its_placeholder_into_the_build_message(self):
        self.seed_plan()
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            ev = self.events(self.send(action="build", model="standard"))
        self.assertEqual(self.kinds(), [("user", "text"), ("assistant", "plan"), ("assistant", "build")])
        self.assertNotIn("result", ev[-1])                    # files travel once, in chat_message
        self.assertEqual(ev[-1]["chat_message"]["resource_name"], "drug-lab")

    def test_second_build_while_one_is_running_is_refused_uncharged(self):
        self.seed_plan()
        chat_store.add_pending(self.db, self.cid, "build")     # a build from another tab / before navigating
        r = self.send(action="build", model="standard")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"]["error"], "busy")
        r = self.send(action="convert", code="print(1)", from_framework="ESX", framework="QBCore")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.reload_user().credits, 5)

    def test_disconnect_mid_build_refunds_and_clears_the_placeholder(self):
        self.seed_plan()
        with mock.patch.object(main, "stream_generate_script", fake_build_disconnect):
            self.send(action="build", model="plus")
        self.assertEqual(self.reload_user().credits, 5)
        last = chat_store.messages_for(self.db, self.cid)[-1]
        self.assertEqual(last.kind, "error")
        self.assertIn("cancelled", last.content)
        self.assertIsNone(chat_store.running_message(chat_store.messages_for(self.db, self.cid)))

    def test_build_finishing_after_its_chat_was_deleted_writes_nowhere(self):
        self.seed_plan()

        async def build_then_delete(description, framework, features="", model=None):
            # The user deletes the chat from another tab mid-build.
            self.db.query(ChatMessage).filter(ChatMessage.conversation_id == self.cid).delete()
            self.db.query(Conversation).filter(Conversation.id == self.cid).delete()
            self.db.commit()
            yield "done", _script_result(model)

        with mock.patch.object(main, "stream_generate_script", build_then_delete):
            ev = self.events(self.send(action="build", model="standard"))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertIn("result", ev[-1])                        # no chat message: the files come in the event
        self.assertEqual(self.db.query(ChatMessage).count(), 0)
        self.assertEqual(self.reload_user().credits, 4)        # the build itself was delivered and charged

    def test_plan_finishing_after_its_chat_was_deleted_writes_nowhere(self):
        async def plan_then_delete(idea, framework, previous_plan=None, revision=None, classify_from=None):
            self.db.query(ChatMessage).filter(ChatMessage.conversation_id == self.cid).delete()
            self.db.query(Conversation).filter(Conversation.id == self.cid).delete()
            self.db.commit()
            yield "done", {"prompt": "PLAN", "model": "claude-sonnet-4-6", "usage": {}}

        with mock.patch.object(main, "stream_expand_script_prompt", plan_then_delete):
            ev = self.events(self.send(action="plan", text="drug lab"))
        self.assertEqual(ev[-1], {"type": "done"})
        self.assertEqual(self.db.query(ChatMessage).count(), 0)

    # ── what gets built, and for how much ───────────────────────────────────
    def test_build_refuses_a_framework_the_plan_does_not_target(self):
        self.seed_plan("Create a QBCore drug lab. Use qb-target for the stations and QBCore.Functions.")
        r = self.send(action="build", model="standard", framework="ESX")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"]["plan_framework"], "QBCore")
        self.assertEqual(self.reload_user().credits, 5)
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            self.events(self.send(action="build", model="standard", framework="QBCore"))
        self.assertEqual(self.reload_user().credits, 4)

    def test_plan_messages_report_their_framework(self):
        self.seed_plan("Create a QBCore drug lab using qb-target.")
        plan = self.client.get(f"/chat/conversations/{self.cid}").json()["messages"][-1]
        self.assertEqual(plan["framework"], "QBCore")

    # The planner names one interaction method, picked at runtime ("ox_target
    # when it is started, else qb-target") — UNIVERSAL_RULES ask for exactly
    # that. The qb-target fallback tied with the "ESX" of the first line and
    # the tie went to QBCore: the card said "This plan is written for QBCore",
    # Generate stayed disabled and the server answered 409.
    ESX_PLAN = ("Framework: ESX. A pawn shop where players sell valuables for cash.\n"
                "- Interaction: ox_target when it is started, else qb-target, else ox_lib's "
                "lib.showTextUI with E, detected at runtime.\n"
                "- The server checks the player is within 3.0 m of the counter before paying.\n\n"
                "Files: fxmanifest.lua, config.lua, client.lua, server.lua\n"
                "Events: pawn:sell (client -> server)\n"
                "Config options: Config.Distance = 3.0\n"
                "Dependencies: ox_lib, oxmysql")
    STANDALONE_PLAN = ("Framework: Standalone. A /report command that pings online admins.\n"
                       "- Interaction: ox_target when it is started, else qb-target, else the chat command.\n"
                       "Dependencies: none")

    def test_a_plans_framework_line_decides_not_its_target_fallback(self):
        for plan, framework in ((self.ESX_PLAN, "ESX"), (self.STANDALONE_PLAN, "Standalone")):
            with self.subTest(framework=framework):
                self.seed_plan(plan)
                card = self.client.get(f"/chat/conversations/{self.cid}").json()["messages"][-1]
                self.assertEqual(card["framework"], framework)
                credits = self.reload_user().credits
                with mock.patch.object(main, "stream_generate_script", fake_build_ok):
                    ev = self.events(self.send(action="build", model="standard", framework=framework, fresh=True))
                self.assertEqual(ev[-1]["type"], "done")
                self.assertEqual(self.reload_user().credits, credits - 1)
                # ... and the build prompt targets it too, never "overriding" the pick.
                prompt, resolved = ai_generator._build_user_prompt(plan, framework, "")
                self.assertEqual(resolved, framework)
                self.assertNotIn("overriding", prompt)

    def test_a_plan_written_for_another_framework_is_still_refused(self):
        self.seed_plan("Framework: QBCore. A drug lab with 3 stations.\n"
                       "- Interaction: ox_target when it is started, else qb-target.\n"
                       "Dependencies: qb-core, ox_lib")
        r = self.send(action="build", model="standard", framework="ESX")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"]["plan_framework"], "QBCore")
        self.assertEqual(self.reload_user().credits, 5)

    LICENSE_PLAN = ("Framework: QBCore (qb-core, ox_lib)\nResource type: ECONOMIC\n"
                    "Build a weapon license shop at City Hall.\n"
                    "Interaction: ox_target when it is started, else qb-target.\n"
                    "Files: fxmanifest.lua, client.lua, server.lua, config.lua\nEvents: rpforge:license:buy\n"
                    "Config options: Config.Price\nDependencies: qb-core, ox_lib")
    TO_ESX = "make it for ESX instead (es_extended, xPlayer.removeAccountMoney, esx_license)"

    def test_a_plan_off_change_to_the_picked_framework_builds_it(self):
        """The plan's header outranked the newest Requested change, so this was
        refused with "Your description asks for QBCore" and, once QBCore was
        picked as told, charged for a QBCore build of a spec whose newest
        change asks for ESX (2026-10-10)."""
        self.seed_plan(self.LICENSE_PLAN)
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            ev = self.events(self.send(action="build", model="standard", framework="ESX", text=self.TO_ESX))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual(self.reload_user().credits, 4)
        spec = fake_build_ok.calls[-1]
        self.assertTrue(spec.endswith(f"Requested change: {self.TO_ESX}"))
        prompt, resolved = ai_generator._build_user_prompt(spec, "ESX", "")
        self.assertEqual(resolved, "ESX")
        self.assertNotIn("overriding", prompt)

    def test_a_plan_off_change_to_another_framework_is_refused_with_its_own_words(self):
        self.seed_plan(self.LICENSE_PLAN)
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):      # if it ever got through
            r = self.send(action="build", model="standard", framework="QBCore", text=self.TO_ESX)
        self.assertEqual(r.status_code, 409)
        detail = r.json()["detail"]
        self.assertEqual((detail["error"], detail["plan_framework"]), ("framework_mismatch", "ESX"))
        self.assertIn("Your change asks for ESX", detail["message"])
        self.assertEqual(self.reload_user().credits, 5)
        self.assertEqual(len(chat_store.messages_for(self.db, self.cid)), 2)       # the thread is untouched
        # A change that names no framework: the plan's is the one in the way.
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            r = self.send(action="build", model="standard", framework="ESX", text="add a 10 minute cooldown")
        self.assertEqual(r.status_code, 409)
        self.assertIn("This plan is written for QBCore", r.json()["detail"]["message"])
        self.assertNotIn("Your description", r.json()["detail"]["message"])

    def test_price_that_differs_from_the_button_is_refused_uncharged(self):
        self.bought()
        self.seed_plan()
        r = self.send(action="build", model="plus", expected_credits=1)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"]["credits"], 2)
        code = "=== client.lua ===\nprint(1)\n\n=== server.lua ===\nprint(2)"
        r = self.send(action="convert", code=code, from_framework="ESX", framework="Qbox", expected_credits=1)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.reload_user().credits, 5)
        with mock.patch.object(main, "stream_convert_script", fake_convert_ok):
            self.events(self.send(action="convert", code=code, from_framework="ESX", framework="Qbox",
                                  expected_credits=4))
        self.assertEqual(self.reload_user().credits, 1)

    def test_an_update_of_a_script_too_big_to_write_again_is_offered_in_parts(self):
        """An update writes every file again. Of a script bigger than one
        generation — one built in parts, or on a larger tier — that was, until
        2026-11-30, a fresh build from the plan as one generation: the one
        thing that could not fit. It is an update in parts now, whatever the
        change and with no words measured (a plan card's Generate)."""
        self.seed_plan()
        files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'"},
                 {"name": "client.lua", "content": "x" * 150_000}]
        g = Generation(user_id=self.user_id, type="script", input_params="{}", credits_charged=1,
                       output=json.dumps({"title": "Big", "files": files}))
        self.db.add(g)
        self.db.commit()
        chat_store.add_message(self.db, self.cid, "assistant", "build", "", generation_id=g.id)
        chat_store.add_message(self.db, self.cid, "assistant", "plan", "PLAN v2")
        fake_build_ok.calls.clear()
        fake_parts_ok.calls.clear()
        edit = mock.AsyncMock()
        with mock.patch.object(main, "stream_generate_script", fake_build_ok), \
             mock.patch.object(main, "stream_edit_script", edit), \
             mock.patch.object(main, "stream_build_in_parts", fake_parts_ok):
            r = self.send(action="build", model="standard")
            self.assertEqual(r.status_code, 409, r.text)
            detail = r.json()["detail"]
            self.assertEqual((detail["error"], detail["offer"]["core"], detail["bigger_tier"]),
                             ("too_large_to_build", None, None))      # 50,000 tokens: more than any tier's one generation
            price = detail["offer"]["parts"]["credits"]
            self.assertGreater(price, 1)
            # No smaller change would fit, so none is advised.
            self.assertEqual(detail["message"],
                             f"This script is too big for one Standard generation to write again, as every update "
                             f"does. The update can be built in parts, file by file, for {price} credits. "
                             f"Nothing was charged.")
            self.assertEqual((fake_build_ok.calls, fake_parts_ok.calls), ([], []))
            self.assertEqual(self.reload_user().credits, 5)
            # In parts, from the current files, at the offer's price.
            ev = self.events(self.send(action="build", model="standard", confirm_large=True,
                                       expected_credits=price))
            self.assertEqual((ev[-1]["type"], ev[-1]["credits_charged"]), ("done", price))
            self.assertEqual([f["name"] for f in fake_parts_ok.calls[-1]["files"]], ["fxmanifest.lua", "client.lua"])
            # A fresh build the user asks for is this tier's own version of the plan: one generation.
            chat_store.add_message(self.db, self.cid, "assistant", "plan", "PLAN v3")
            fresh = self.events(self.send(action="build", model="standard", fresh=True))
            self.assertEqual((fresh[-1]["type"], fresh[-1]["credits_charged"]), ("done", 1))
        edit.assert_not_called()
        self.assertEqual(fake_build_ok.calls, ["PLAN v3"])
        rows = self.db.query(Generation).filter(Generation.id != g.id).order_by(Generation.id).all()
        self.assertEqual([json.loads(r.input_params).get("parts", False) for r in rows], [True, False])
        self.assertEqual([json.loads(r.input_params)["edit"] for r in rows], [True, False])

    def test_convert_note_reaches_the_model_and_the_thread(self):
        with mock.patch.object(main, "stream_convert_script", fake_convert_ok):
            self.events(self.send(action="convert", code="print('esx')", from_framework="ESX",
                                  framework="QBCore", text="keep ox_inventory\u0000"))
        self.assertEqual(fake_convert_ok.notes, ["keep ox_inventory"])
        self.assertEqual(chat_store.messages_for(self.db, self.cid)[0].content,
                         "Convert ESX → QBCore: keep ox_inventory")

    # ── failures after the hold ─────────────────────────────────────────────
    def test_database_error_after_the_hold_still_refunds(self):
        # A failed flush leaves the session refusing every statement until a
        # rollback — the refund used to raise PendingRollbackError and the hold
        # stayed taken.
        self.seed_plan()

        def broken_pending(db, conversation_id, action):
            db.add(ChatMessage(conversation_id=conversation_id, role=None, kind="pending"))
            db.flush()                                          # IntegrityError: role is NOT NULL

        with mock.patch.object(chat_store, "add_pending", side_effect=broken_pending):
            with self.assertRaises(Exception):
                self.send(action="build", model="plus")
        self.assertEqual(self.reload_user().credits, 5)

    # ── plan accounting ─────────────────────────────────────────────────────
    def test_provider_outage_before_any_output_does_not_use_up_a_free_plan(self):
        with mock.patch.dict(os.environ, {"PLAN_DAILY_LIMIT": "1"}), \
             mock.patch.object(main, "stream_expand_script_prompt", fake_plan_outage):
            ev = self.events(self.send(action="plan", text="drug lab"))
        self.assertEqual(ev[-1]["type"], "error")
        self.assertIn("doesn't count", ev[-1]["message"])
        self.assertEqual(self.db.query(Generation).filter(Generation.type == "chat_plan").count(), 0)
        with mock.patch.dict(os.environ, {"PLAN_DAILY_LIMIT": "1"}), \
             mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="drug lab"))   # not 429

    def test_failed_plan_after_output_still_counts_and_records_the_model(self):
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_fail):
            self.events(self.send(action="plan", text="drug lab"))
        gen = self.db.query(Generation).filter(Generation.type == "chat_plan").one()
        self.assertEqual(gen.model, "claude-sonnet-4-6")
        self.assertEqual(self.reload_user().generations_used, 0)    # plans aren't generations

    def test_revision_is_classified_with_the_idea_and_every_earlier_revision(self):
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="speedometer hud"))
            self.events(self.send(action="plan", text="make it green"))
            self.events(self.send(action="plan", text="charge $50 to unlock it"))
        self.assertEqual(fake_plan_ok.classify,
                         [None, ["speedometer hud", "make it green"],
                          ["speedometer hud", "make it green", "charge $50 to unlock it"]])


class ChatCommitPointTest(ChatEndpointBase):
    """A paid turn whose client leaves. Since 2026-11-30 a chat run is a job
    of the server's own (generation_jobs; tests/test_generation_jobs.py):
    leaving ends nothing, on either side of the commit point — the build is
    written, checked, charged once when delivered, and lands in the thread
    the user reopens. Until then a tab closed while the code was being
    written cancelled it (#209, #215). What cancels a run now is its owner's
    Stop, before the commit point (2026-10-09, main._sse_response): the code
    is not written yet, so nothing is charged; after it, the checks finish."""

    def leave(self, pipeline, until, action="build", stream="stream_generate_script", how="cancel", **body):
        async def scenario():
            user = self.db.get(User, self.user_id)
            req = main.ChatSendRequest(action=action, model="standard", **body)
            with mock.patch.object(main, stream, pipeline.events):
                response = await main.chat_send(self.cid, req, current_user=user, db=self.db,
                                           adm=main.abuse_guard.Admission(self.db, None, user))
            self.db.close()                      # the request's session; the run writes through its own
            await leave(response, until, how)
            pipeline.release()
            await settle()
        asyncio.run(scenario())

    def thread(self):
        return self.client.get(f"/chat/conversations/{self.cid}").json()["messages"]

    def test_leaving_after_the_code_is_written_still_lands_in_the_chat(self):
        for how in ("cancel", "send"):
            with self.subTest(how=how):
                self.setUp()
                self.seed_plan()
                self.leave(Pipeline(pause={"checks"}), lambda r: text_of(r) == FULL_TEXT, how=how)
                gen = self.db.query(Generation).filter(Generation.type == "script").one()
                self.assertEqual(gen.credits_charged, 1)
                self.assertEqual(self.reload_user().credits, 4)
                msgs = chat_store.messages_for(self.db, self.cid)
                self.assertIsNone(chat_store.running_message(msgs))    # the placeholder became the build
                self.assertEqual((msgs[-1].kind, msgs[-1].generation_id), ("build", gen.id))
                self.assertEqual(sum(m.kind in ("build", "error", "pending") for m in msgs), 1)
                last = self.thread()[-1]
                self.assertEqual(last["kind"], "build")
                self.assertTrue(last["files"])

    def test_leaving_while_the_code_is_written_ends_nothing(self):
        # "send": the client went while an event was being sent to it, which
        # Starlette ends without closing the body (2026-10-10).
        for how in ("cancel", "send"):
            with self.subTest(how=how):
                self.setUp()
                self.seed_plan()
                pipeline = Pipeline(pause={"writing"})
                self.leave(pipeline, lambda r: text_of(r) != "", how=how)
                self.assertFalse(pipeline.cancelled)
                self.assertTrue(pipeline.finished)
                gen = self.db.query(Generation).filter(Generation.type == "script").one()
                self.assertEqual(gen.credits_charged, 1)
                self.assertEqual(self.reload_user().credits, 4)
                msgs = chat_store.messages_for(self.db, self.cid)
                self.assertIsNone(chat_store.running_message(msgs))
                self.assertEqual((msgs[-1].kind, msgs[-1].generation_id), ("build", gen.id))

    def stop(self, pipeline, until):
        """Start a build, read until `until`, then stop it as its owner."""
        outcome = {}

        async def scenario():
            user = self.db.get(User, self.user_id)
            req = main.ChatSendRequest(action="build", model="standard")
            with mock.patch.object(main, "stream_generate_script", pipeline.events):
                response = await main.chat_send(self.cid, req, current_user=user, db=self.db,
                                                adm=main.abuse_guard.Admission(self.db, None, user))
            self.db.close()
            await leave(response, until, "cancel")
            outcome["stopped"] = main.generation_jobs.get(self.cid).stop()
            pipeline.release()
            await settle()
        asyncio.run(scenario())
        return outcome["stopped"]

    def test_stopped_while_the_code_is_written_it_is_cancelled_and_refunded(self):
        self.seed_plan()
        pipeline = Pipeline(pause={"writing"})
        self.assertTrue(self.stop(pipeline, lambda r: text_of(r) != ""))
        self.assertTrue(pipeline.cancelled)
        self.assertEqual(self.reload_user().credits, 5)
        gen = self.db.query(Generation).one()
        self.assertEqual((gen.credits_charged, gen.failure.split(":")[0]), (0, "cancelled"))
        msgs = chat_store.messages_for(self.db, self.cid)
        self.assertIsNone(chat_store.running_message(msgs))
        self.assertEqual(msgs[-1].kind, "error")
        self.assertEqual(msgs[-1].content, main._STOPPED_TEXT)

    def test_stopped_after_the_code_is_written_it_finishes(self):
        self.seed_plan()
        pipeline = Pipeline(pause={"checks"})
        self.assertFalse(self.stop(pipeline, lambda r: text_of(r) == FULL_TEXT))
        self.assertTrue(pipeline.finished)
        self.assertEqual(self.reload_user().credits, 4)
        self.assertEqual(chat_store.messages_for(self.db, self.cid)[-1].kind, "build")

    def test_the_refund_is_in_before_the_thread_says_cancelled(self):
        # The page re-reads the balance after the thread (lib/turn.ts
        # settleTurn): a thread that shows "cancelled" must mean the hold is
        # already back, or the navbar keeps the held balance.
        self.seed_plan()
        seen = []
        resolve = chat_store.resolve_pending

        def resolving(db, *args, **kwargs):
            seen.append(db.get(User, self.user_id).credits)
            return resolve(db, *args, **kwargs)

        with mock.patch.object(chat_store, "resolve_pending", resolving):
            self.stop(Pipeline(pause={"writing"}), lambda r: text_of(r) != "")
        self.assertEqual(seen, [5])
        self.assertIn("cancelled", chat_store.messages_for(self.db, self.cid)[-1].content)

    def test_a_check_failing_after_the_client_left_is_refunded_in_the_chat(self):
        self.seed_plan()
        self.leave(Pipeline(pause={"checks"}, fail=True), lambda r: text_of(r) == FULL_TEXT)
        self.assertEqual(self.reload_user().credits, 5)
        self.assertEqual(self.db.query(Generation).one().credits_charged, 0)
        msgs = chat_store.messages_for(self.db, self.cid)
        self.assertIsNone(chat_store.running_message(msgs))
        self.assertEqual(msgs[-1].kind, "error")
        self.assertIn("No credit was charged", msgs[-1].content)

    def test_a_conversion_left_after_it_was_written_lands_in_the_chat(self):
        self.leave(Pipeline(pause={"checks"}), lambda r: text_of(r) == FULL_TEXT, action="convert",
                   stream="stream_convert_script", code="print('esx')", from_framework="ESX", framework="QBCore")
        self.assertEqual(self.reload_user().credits, 4)
        msgs = chat_store.messages_for(self.db, self.cid)
        self.assertIsNone(chat_store.running_message(msgs))
        self.assertEqual(msgs[-1].kind, "convert")


class PlanSpendTest(ChatEndpointBase):
    """A free plan's Anthropic spend is recorded whatever happens to it
    (2026-10-09): /admin/costs prices the chat_plan rows, and a plan whose
    client left, whose call broke off or that came back empty recorded none."""

    def plan_row(self):
        gen = self.db.query(Generation).filter(Generation.type == "chat_plan").one()
        return gen, json.loads(gen.token_usage) if gen.token_usage else None

    def test_a_plan_left_mid_stream_records_what_was_spent(self):
        for how in ("send", "cancel"):
            with self.subTest(how=how):
                self.setUp()
                pause = asyncio.Event()

                async def scenario():
                    user = self.db.get(User, self.user_id)
                    req = main.ChatSendRequest(action="plan", text="drug lab with 3 stations")
                    response = await main.chat_send(self.cid, req, current_user=user, db=self.db,
                                           adm=main.abuse_guard.Admission(self.db, None, user))
                    self.db.close()
                    await leave(response, lambda r: text_of(r) != "", how)
                    # Recorded once the response has ended — not whenever the
                    # garbage collector gets to a plan Starlette left
                    # suspended mid-send (2026-10-10).
                    self.assertEqual(self.plan_row()[1], cut_short(written))
                    pause.set()
                    await settle()

                # Most of a plan, read and left: its output is estimated from
                # what was streamed (2026-11-18 — it had cost nothing on record).
                plan = ["Shop: three stations, a clerk and a till. " * 200, "PLAN ", "MORE"]
                # A client that stops reading mid-send leaves the planner at
                # its first chunk; one cancelled while waiting, at its second.
                written = plan[:1] if how == "send" else plan[:2]
                client = FakeAnthropic(FakeMessageStream(plan, pause=pause))
                with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
                    asyncio.run(scenario())
                gen, usage = self.plan_row()
                self.assertIsNone(gen.output)
                self.assertEqual(gen.model, ai_generator.PLAN_MODEL)
                self.assertEqual(usage, cut_short(written))
                self.assertGreater(usage["estimated_output_tokens"], 2500)
                # The free budget of the account moves by its price.
                priced = main.usage_cost_usd(gen.model, usage) * main.abuse_guard.USD_TO_EUR
                before = main.usage_cost_usd(gen.model, START_USAGE) * main.abuse_guard.USD_TO_EUR
                sp = main.abuse_guard.spend(self.db, self.user_id, main.abuse_guard.utcnow())
                self.assertAlmostEqual(sum(a for _, a in sp.plans), priced, places=9)
                self.assertGreater(priced - before, 0.03)

    def test_a_plan_call_broken_off_records_what_the_api_reported(self):
        client = FakeAnthropic(FakeMessageStream(["PLAN ", "TEXT ", "MORE"],
                                                 error=RuntimeError("overloaded mid-stream")))
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
            ev = self.events(self.send(action="plan", text="drug lab"))
        self.assertEqual(ev[-1]["type"], "error")
        self.assertEqual(self.plan_row()[1], cut_short(["PLAN ", "TEXT ", "MORE"]))

    def test_an_empty_plan_records_its_usage(self):
        async def empty_plan(idea, framework, previous_plan=None, revision=None, classify_from=None):
            yield "chunk", " "
            yield "done", {"prompt": "  ", "model": "claude-sonnet-4-6", "usage": {"input_tokens": 2400,
                                                                                  "output_tokens": 3}}
        with mock.patch.object(main, "stream_expand_script_prompt", empty_plan):
            ev = self.events(self.send(action="plan", text="drug lab"))
        self.assertEqual(ev[-1]["type"], "error")
        self.assertEqual(self.plan_row()[1], {"input_tokens": 2400, "output_tokens": 3})

    def test_the_plan_billing_line_has_the_real_stop_reason_and_cache_writes(self):
        for stop_reason, outcome in (("end_turn", "done"), ("max_tokens", "error")):
            with self.subTest(stop_reason=stop_reason):
                self.setUp()
                client = FakeAnthropic(FakeMessageStream(["PLAN ", "TEXT"], stop_reason=stop_reason))
                with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client), \
                     self.assertLogs("rpforge", "INFO") as logs:
                    ev = self.events(self.send(action="plan", text="drug lab"))
                self.assertEqual(ev[-1]["type"], outcome)
                billed = [line for line in logs.output if "generation.billed" in line]
                self.assertEqual(len(billed), 1)
                self.assertIn(f"stop_reason={stop_reason} ", billed[0])
                self.assertIn("cache_write=5000", billed[0])
                self.assertEqual(self.plan_row()[1], FINAL_USAGE)


class ChatSessionReleaseTest(unittest.TestCase):
    """Every chat stream must hand its connection back to the pool. FastAPI
    0.111 closes get_db's session before the streamed body runs; the body's
    queries silently opened a new connection that was only returned by a full
    GC, and about 40 streams exhausted the pool (5 + 10 overflow)."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = create_engine(f"sqlite:///{self.tmp.name}/pool.db",
                                    connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        with self.Session() as s:
            user = User(email="pool@test.io", password_hash="x", credits=50, generations_used=0,
                        email_verified=True)
            s.add(user)
            s.commit()
            self.user_id = user.id

        def real_get_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        self.user_session = self.Session()
        main.app.dependency_overrides[get_db] = real_get_db
        main.app.dependency_overrides[get_current_user] = lambda: self.user_session.get(User, self.user_id)
        from rate_limit import generate_user_limiter, generate_ip_limiter
        generate_user_limiter.reset()
        generate_ip_limiter.reset()
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)
        self.user_session.close()
        self.engine.dispose()
        self.tmp.cleanup()

    def test_plan_and_build_streams_return_their_connection(self):
        import gc
        cid = self.client.post("/chat/conversations", json={}).json()["id"]
        self.user_session.close()
        gc.collect()
        gc.disable()
        try:
            with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok), \
                 mock.patch.object(main, "stream_generate_script", fake_build_ok):
                for body in ({"action": "plan", "text": "drug lab"}, {"action": "build", "model": "standard"}):
                    r = self.client.post(f"/chat/conversations/{cid}/message", json=body)
                    self.assertEqual(r.status_code, 200, r.text)
                    self.user_session.close()              # the test's own user lookup
                    self.assertEqual(self.engine.pool.checkedout(), 0, body["action"])
        finally:
            gc.enable()


class UserGenerationsExcludesChatPlanTest(unittest.TestCase):
    """F4: chat_plan rows (one per free planner message) would otherwise flood
    the Dashboard's generation history — GET /user/generations excludes them
    unless the caller explicitly asks for type=chat_plan."""

    def setUp(self):
        self.db = make_session()
        self.user = make_user(self.db)
        self.db.add(Generation(user_id=self.user.id, type="chat_plan", input_params="{}", output=None,
                               credits_charged=0))
        self.db.add(Generation(user_id=self.user.id, type="script", input_params="{}",
                               output=json.dumps({"files": []}), credits_charged=1))
        self.db.commit()

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def test_default_excludes_chat_plan(self):
        r = self.client.get("/user/generations")
        self.assertEqual(r.status_code, 200, r.text)
        types = [g["type"] for g in r.json()]
        self.assertEqual(types, ["script"])

    def test_explicit_type_chat_plan_is_included(self):
        r = self.client.get("/user/generations", params={"type": "chat_plan"})
        self.assertEqual(r.status_code, 200, r.text)
        types = [g["type"] for g in r.json()]
        self.assertEqual(types, ["chat_plan"])

    def test_script_outputs_carry_their_resource_name_and_page(self):
        self.db.add(Generation(user_id=self.user.id, type="script", input_params="{}", credits_charged=4,
                               output=json.dumps({"title": "Drug lab with stations", "files": [
                                   {"name": "fxmanifest.lua", "content": "fx_version 'cerulean'"}]})))
        self.db.commit()
        page = self.client.get("/user/generations", params={"type": "script", "limit": 1}).json()
        self.assertEqual(page[0]["resource_name"], "drug-lab-with-stations")
        rest = self.client.get("/user/generations", params={"type": "script", "limit": 1, "offset": 1}).json()
        self.assertEqual(len(rest), 1)
        self.assertNotEqual(rest[0]["id"], page[0]["id"])

    def test_explicit_multi_type_including_chat_plan(self):
        r = self.client.get("/user/generations", params={"type": "chat_plan,script"})
        self.assertEqual(r.status_code, 200, r.text)
        types = sorted(g["type"] for g in r.json())
        self.assertEqual(types, ["chat_plan", "script"])


class ChatCorsPatchTest(unittest.TestCase):
    """F3: renaming a conversation (PATCH /chat/conversations/{id}) must
    survive the browser's CORS preflight. RPFORGE_ENV defaults to
    "development" when unset (see main._is_dev), which is what governs the
    test process here, so a plain dev-origin OPTIONS preflight is the direct
    regression check; the CORSMiddleware options assertion is a belt-and-braces
    check that doesn't depend on that default."""

    def test_patch_preflight_from_dev_origin_is_allowed(self):
        client = TestClient(main.app)
        r = client.options(
            "/chat/conversations/1",
            headers={
                "Origin": "http://localhost:5500",
                "Access-Control-Request-Method": "PATCH",
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("PATCH", r.headers.get("access-control-allow-methods", ""))

    def test_patch_is_in_configured_cors_methods(self):
        from starlette.middleware.cors import CORSMiddleware
        cors = next(m for m in main.app.user_middleware if m.cls is CORSMiddleware)
        self.assertIn("PATCH", cors.kwargs["allow_methods"])


class AdminDeleteUserChatCleanupTest(unittest.TestCase):
    """F2: admin_delete_user must also delete the target user's conversations
    and chat messages, in the same transaction as the existing Generation/User
    deletes — otherwise on SQLite a later signup reusing that id inherits
    someone else's chat history."""

    def setUp(self):
        self.db = make_session()
        self.admin = User(email="admin@test.io", password_hash="x", credits=0,
                          is_admin=True, email_verified=True)
        self.target = make_user(self.db, email="doomed@test.io")
        self.db.add(self.admin)
        self.db.commit()
        self.db.refresh(self.admin)
        self.db.refresh(self.target)

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.admin
        trust_admin_session(main)
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def test_delete_user_removes_conversations_and_messages(self):
        conv = Conversation(user_id=self.target.id)
        self.db.add(conv)
        self.db.commit()
        self.db.refresh(conv)
        conv_id = conv.id
        chat_store.add_message(self.db, conv_id, "user", "text", "drug lab")

        r = self.client.delete(f"/admin/users/{self.target.id}")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.db.query(Conversation).filter(Conversation.user_id == self.target.id).count(), 0)
        self.assertEqual(self.db.query(ChatMessage).filter(ChatMessage.conversation_id == conv_id).count(), 0)
        self.assertIsNone(self.db.query(User).filter(User.id == self.target.id).first())

    def test_delete_user_removes_paired_servers_and_deploy_history(self):
        from models import DeployServer, DeployPairCode, Deployment
        target_id = self.target.id
        self.db.add(DeployServer(user_id=target_id, server_id="srv-00000001", token_hash="h"))
        self.db.add(DeployPairCode(user_id=target_id, code_hash="c", expires_at=datetime.utcnow()))
        self.db.add(Deployment(user_id=target_id, server_id="srv-00000001", generation_id=1))
        self.db.commit()
        r = self.client.delete(f"/admin/users/{target_id}")
        self.assertEqual(r.status_code, 200, r.text)
        for model in (DeployServer, DeployPairCode, Deployment):
            self.assertEqual(self.db.query(model).filter(model.user_id == target_id).count(), 0)

    def test_chat_plans_are_their_own_cost_row_and_not_counted_as_generations(self):
        uid = self.target.id
        self.db.add(Generation(user_id=uid, type="chat_plan", model="claude-sonnet-4-6", input_params="{}",
                               output="{}", credits_charged=0,
                               token_usage=json.dumps({"input_tokens": 3000, "output_tokens": 1500})))
        self.db.add(Generation(user_id=uid, type="script", model="claude-sonnet-4-6", input_params="{}",
                               output="{}", credits_charged=1,
                               token_usage=json.dumps({"input_tokens": 9000, "output_tokens": 8000})))
        self.db.commit()
        tiers = {t["tier"]: t for t in self.client.get("/admin/costs").json()["tiers"]}
        self.assertEqual(tiers["standard"]["generations"], 1)
        self.assertEqual(tiers["standard"]["credits_charged"], 1)
        self.assertEqual(tiers["chat_plan"]["generations"], 1)
        self.assertEqual(tiers["chat_plan"]["credits_charged"], 0)
        stats = self.client.get("/admin/stats").json()
        self.assertEqual(stats["total_generations"], 1)
        self.assertEqual(stats["type_breakdown"]["chat_plan"], 1)



async def fake_plan_with_usage(idea, framework, previous_plan=None, revision=None, classify_from=None):
    yield "chunk", "Framework: QBCore. "
    yield "done", {"prompt": "Framework: QBCore. Files: fxmanifest.lua", "model": "claude-sonnet-4-6",
                   "usage": {"input_tokens": 2400, "output_tokens": 380}}


class PlanStepTest(ChatEndpointBase):
    """The ScriptForge Plan switch (2026-10 redesign): the plan is free, capped
    at PLAN_HOURLY_LIMIT per user per rolling hour (default 10) on top of the
    daily cap, its Anthropic spend is recorded for /admin/costs, and credits
    move only on Generate."""

    def _old_plans(self, n, age):
        for _ in range(n):
            self.db.add(Generation(user_id=self.user_id, type="chat_plan", input_params="{}",
                                   model="claude-sonnet-4-6", credits_charged=0,
                                   created_at=datetime.utcnow() - age))
        self.db.commit()

    def _plan_rows(self):
        return self.db.query(Generation).filter(Generation.type == "chat_plan").count()

    # ── rate limit ──────────────────────────────────────────────────────────
    def test_default_hourly_limit_is_ten(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PLAN_HOURLY_LIMIT", None)
            self.assertEqual(chat_store.plan_hourly_limit(), 10)
        with mock.patch.dict(os.environ, {"PLAN_HOURLY_LIMIT": "junk"}):
            self.assertEqual(chat_store.plan_hourly_limit(), 10)
        with mock.patch.dict(os.environ, {"PLAN_HOURLY_LIMIT": "3"}):
            self.assertEqual(chat_store.plan_hourly_limit(), 3)

    def test_eleventh_plan_in_an_hour_is_refused(self):
        os.environ.pop("PLAN_HOURLY_LIMIT", None)
        self._old_plans(9, timedelta(minutes=30))
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="drug lab"))            # the 10th
            r = self.send(action="plan", text="add a cooldown")              # the 11th
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()["detail"]["error"], "plan_limit")
        self.assertEqual(r.json()["detail"]["window"], "hour")
        self.assertEqual(r.json()["detail"]["limit"], 10)
        self.assertEqual(self._plan_rows(), 10)          # the refused plan wrote no row
        self.assertEqual(self.reload_user().credits, 5)

    def test_hourly_window_is_rolling(self):
        os.environ.pop("PLAN_HOURLY_LIMIT", None)
        self._old_plans(10, timedelta(minutes=61))       # outside the hour, inside the day
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            ev = self.events(self.send(action="plan", text="drug lab"))
        self.assertEqual(ev[-1]["type"], "done")

    def test_hourly_cap_is_per_user(self):
        other = make_user(self.db, email="other-plan@test.io")
        for _ in range(10):
            self.db.add(Generation(user_id=other.id, type="chat_plan", input_params="{}",
                                   created_at=datetime.utcnow()))
        self.db.commit()
        with mock.patch.dict(os.environ, {"PLAN_HOURLY_LIMIT": "10"}), \
             mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            ev = self.events(self.send(action="plan", text="drug lab"))
        self.assertEqual(ev[-1]["type"], "done")

    def test_daily_cap_still_applies_under_the_hourly_one(self):
        self._old_plans(3, timedelta(hours=5))
        with mock.patch.dict(os.environ, {"PLAN_HOURLY_LIMIT": "10", "PLAN_DAILY_LIMIT": "3"}):
            r = self.send(action="plan", text="drug lab")
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()["detail"]["window"], "day")

    def test_plan_status_reports_what_is_left(self):
        self._old_plans(4, timedelta(minutes=10))
        self._old_plans(2, timedelta(hours=3))
        with mock.patch.dict(os.environ, {"PLAN_HOURLY_LIMIT": "10", "PLAN_DAILY_LIMIT": "20"}):
            body = self.client.get("/chat/plan-status").json()
        self.assertEqual(body, {"hourly_limit": 10, "used_this_hour": 4,
                                "daily_limit": 20, "used_today": 6, "left": 6, "next_free_in": None,
                                # the guided first build (test_first_build.py)
                                "first_build": True, "can_skip_questions": False, "free_credit": True,
                                              "first_pro_credits": 1})

    def _status_under(self, hourly, daily):
        with mock.patch.dict(os.environ, {"PLAN_HOURLY_LIMIT": str(hourly), "PLAN_DAILY_LIMIT": str(daily)}):
            return self.client.get("/chat/plan-status").json()

    def test_plan_status_says_when_a_plan_is_free_again(self):
        # The page asks again then: with none left no plan turn can be sent,
        # and the Plan switch stayed at "0 left" until a reload.
        self._old_plans(1, timedelta(minutes=50))
        self._old_plans(2, timedelta(minutes=10))
        body = self._status_under(3, 20)
        self.assertEqual(body["left"], 0)
        self.assertAlmostEqual(body["next_free_in"], 10 * 60, delta=5)    # the oldest leaves the hour

    def test_next_free_plan_waits_for_both_windows(self):
        self._old_plans(2, timedelta(hours=2))
        self._old_plans(3, timedelta(minutes=10))
        body = self._status_under(3, 5)                     # the hour frees one in 50 min, the day in 22 h
        self.assertEqual(body["left"], 0)
        self.assertAlmostEqual(body["next_free_in"], 22 * 3600, delta=5)

    def test_next_free_plan_over_a_lowered_cap(self):
        for minutes in (40, 30, 20, 10):
            self._old_plans(1, timedelta(minutes=minutes))
        body = self._status_under(3, 20)                    # 4 in the hour: two must leave it
        self.assertAlmostEqual(body["next_free_in"], 30 * 60, delta=5)

    def test_no_next_free_plan_while_one_is_left_or_plans_are_off(self):
        self._old_plans(2, timedelta(minutes=10))
        self.assertIsNone(self._status_under(3, 20)["next_free_in"])
        body = self._status_under(0, 20)                    # a cap of 0 never frees one
        self.assertEqual(body["left"], 0)
        self.assertIsNone(body["next_free_in"])

    # ── never charged ───────────────────────────────────────────────────────
    def _assert_untouched(self, credits=5, trial=0):
        u = self.reload_user()
        self.assertEqual(u.credits, credits)
        self.assertEqual(u.trial_credits or 0, trial)
        self.assertTrue(all((g.credits_charged or 0) == 0 for g in
                            self.db.query(Generation).filter(Generation.type == "chat_plan")))
        self.assertEqual(self.db.query(CreditLedger).count(), 0)

    def test_plan_never_deducts_credits_on_any_outcome(self):
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="drug lab"))
        self._assert_untouched()
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_fail):
            self.events(self.send(action="plan", text="weed farm"))
        self._assert_untouched()
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_disconnect):
            self.send(action="plan", text="garage")
        self._assert_untouched()
        with mock.patch.dict(os.environ, {"PLAN_HOURLY_LIMIT": "1"}):
            self.assertEqual(self.send(action="plan", text="pawn shop").status_code, 429)
        self._assert_untouched()

    def test_plan_with_zero_credits_and_a_trial_bucket_spends_neither(self):
        u = self.reload_user()
        u.credits = 0
        u.trial_credits = 3
        u.trial_expires_at = datetime.utcnow() + timedelta(days=3)
        self.db.commit()
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            ev = self.events(self.send(action="plan", text="drug lab", model="pro"))
        self.assertEqual(ev[-1]["type"], "done")
        self._assert_untouched(credits=0, trial=3)

    def test_plan_spend_is_recorded_for_admin_costs(self):
        from model_tiers import usage_cost_usd
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_with_usage):
            self.events(self.send(action="plan", text="drug lab"))
        gen = self.db.query(Generation).filter(Generation.type == "chat_plan").one()
        self.assertEqual(gen.model, "claude-sonnet-4-6")
        self.assertEqual(json.loads(gen.token_usage), {"input_tokens": 2400, "output_tokens": 380})
        self.assertGreater(usage_cost_usd(gen.model, json.loads(gen.token_usage)), 0)
        self.assertEqual(gen.credits_charged, 0)

    def test_credit_is_charged_only_on_generate(self):
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="drug lab"))
        self.assertEqual(self.reload_user().credits, 5)
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            ev = self.events(self.send(action="build", model="standard", expected_credits=1))
        self.assertEqual(ev[-1]["credits_charged"], 1)
        self.assertEqual(self.reload_user().credits, 4)

    # ── Generate with Plan off / with an edited plan ────────────────────────
    def test_plan_off_builds_straight_from_the_description(self):
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            ev = self.events(self.send(action="build", model="standard", text="drug lab with 3 stations"))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual(fake_build_ok.calls, ["drug lab with 3 stations"])
        self.assertEqual(self.reload_user().credits, 4)
        msgs = chat_store.messages_for(self.db, self.cid)
        self.assertEqual([(m.role, m.kind) for m in msgs],
                         [("user", "text"), ("user", "plan"), ("assistant", "build")])
        self.assertEqual(self.db.get(Conversation, self.cid).title, "drug lab with 3 stations")
        self.assertEqual(self._plan_rows(), 0)           # no planner call at all

    def test_plan_off_refused_build_records_nothing(self):
        r = self.send(action="build", model="pro", text="drug lab")       # 8 > 5
        self.assertEqual(r.status_code, 402)
        self.assertEqual(chat_store.messages_for(self.db, self.cid), [])
        self.assertEqual(self.reload_user().credits, 5)

    def test_plan_off_description_in_another_framework_is_refused_uncharged(self):
        r = self.send(action="build", model="standard", framework="QBCore", text="an ESX pawn shop")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"]["error"], "framework_mismatch")
        self.assertIn("Your description asks for ESX", r.json()["detail"]["message"])
        self.assertEqual(chat_store.messages_for(self.db, self.cid), [])
        self.assertEqual(self.reload_user().credits, 5)

    def test_edited_plan_is_what_gets_built(self):
        self.seed_plan("PLAN v1")
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            self.events(self.send(action="build", model="standard", plan="PLAN v1 with 5 stations"))
        self.assertEqual(fake_build_ok.calls, ["PLAN v1 with 5 stations"])
        msgs = chat_store.messages_for(self.db, self.cid)
        self.assertEqual((msgs[2].role, msgs[2].kind, msgs[2].content), ("user", "plan", "PLAN v1 with 5 stations"))
        self.assertEqual(chat_store.latest_plan(msgs), "PLAN v1 with 5 stations")

    def test_unedited_plan_is_not_recorded_twice(self):
        self.seed_plan("PLAN v1")
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            self.events(self.send(action="build", model="standard", plan="PLAN v1"))
        kinds = [m.kind for m in chat_store.messages_for(self.db, self.cid)]
        self.assertEqual(kinds, ["text", "plan", "build"])

    def test_change_after_a_plan_off_build_edits_it(self):
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            self.events(self.send(action="build", model="standard", text="drug lab"))
        with mock.patch.object(main, "stream_edit_script", fake_edit_ok):
            ev = self.events(self.send(action="build", model="standard", text="add a 10 min cooldown"))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual(fake_edit_ok.calls[0]["plan"], "drug lab\n\nRequested change: add a 10 min cooldown")
        self.assertEqual(self.reload_user().credits, 3)

    def test_planning_after_a_plan_off_build_revises_the_description(self):
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            self.events(self.send(action="build", model="standard", text="drug lab"))
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="add police alert"))
        self.assertEqual(fake_plan_ok.calls[-1],
                         {"idea": "drug lab", "previous_plan": "drug lab", "revision": "add police alert"})

    # ── a change typed while the plan is being edited ───────────────────────
    def test_change_typed_while_editing_revises_the_edit(self):
        # The page sends the plan as it stands in the editor with a change
        # typed below: the planner revises the edit, recorded before the change
        # as a build of an edited plan records it. The stored plan used to be
        # revised and the edit went nowhere.
        self.seed_plan("PLAN v1")
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            ev = self.events(self.send(action="plan", text="make the alert chance configurable",
                                       plan="PLAN v1 with a drying rack"))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual(fake_plan_ok.calls[-1], {"idea": "drug lab", "previous_plan": "PLAN v1 with a drying rack",
                                                  "revision": "make the alert chance configurable"})
        self.assertEqual(fake_plan_ok.classify[-1], ["drug lab", "make the alert chance configurable"])
        msgs = chat_store.messages_for(self.db, self.cid)
        self.assertEqual([(m.role, m.kind, m.content) for m in msgs], [
            ("user", "text", "drug lab"), ("assistant", "plan", "PLAN v1"),
            ("user", "plan", "PLAN v1 with a drying rack"),
            ("user", "text", "make the alert chance configurable"),
            ("assistant", "plan", "PLAN for make the alert chance configurable")])
        self.assertEqual(chat_store.plan_requests(msgs), ["drug lab", "make the alert chance configurable"])
        self.assertEqual(main._plan_edits(msgs), [("PLAN v1 with a drying rack", "PLAN v1")])
        self._assert_untouched()

    def test_a_revision_that_brings_no_plan_drops_the_edit_it_carried(self):
        # The edit was recorded before the planner ran. When the revision then
        # failed or its client left, the thread's latest plan was that hidden
        # edit while the card showed the planner's plan: Generate built text
        # the user could not see on the card.
        for fake in (fake_plan_fail, fake_plan_disconnect):
            with self.subTest(fake=fake.__name__):
                self.setUp()
                self.seed_plan("PLAN v1")
                with mock.patch.object(main, "stream_expand_script_prompt", fake):
                    self.events(self.send(action="plan", text="make the alert chance configurable",
                                          plan="PLAN v1 with a drying rack"))
                msgs = chat_store.messages_for(self.db, self.cid)
                self.assertNotIn(("user", "plan"), [(m.role, m.kind) for m in msgs])
                self.assertEqual(chat_store.latest_plan(msgs), "PLAN v1")
                self.assertEqual(self.reload_user().credits, 5)

    def test_unchanged_plan_sent_with_a_change_is_not_recorded(self):
        self.seed_plan("PLAN v1")
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok):
            self.events(self.send(action="plan", text="add a cooldown", plan="PLAN v1"))
        self.assertEqual(fake_plan_ok.calls[-1]["previous_plan"], "PLAN v1")
        self.assertEqual([(m.role, m.kind) for m in chat_store.messages_for(self.db, self.cid)],
                         [("user", "text"), ("assistant", "plan"), ("user", "text"), ("assistant", "plan")])

    def test_refused_change_records_no_edit(self):
        self.seed_plan("PLAN v1")
        with mock.patch.dict(os.environ, {"PLAN_HOURLY_LIMIT": "0"}):
            r = self.send(action="plan", text="add a cooldown", plan="PLAN v1 with a drying rack")
        self.assertEqual(r.status_code, 429)
        self.assertEqual([m.kind for m in chat_store.messages_for(self.db, self.cid)], ["text", "plan"])

    # ── an edit longer than MAX_PLAN_CHARS ──────────────────────────────────
    def test_an_edit_over_the_cap_is_refused_in_words(self):
        # The cap was pydantic's own: a 422 whose detail echoed the whole plan,
        # which the page showed as the turn's error and logged to site_events.
        # A revision may be longer than an edit can be (plan_max_tokens).
        # Since 2026-11-15 the abuse guard's 413 (abuse_config.CAP_PLAN_CHARS).
        self.seed_plan("PLAN v1")
        edit = "PLAN v1\n" + "- a drying rack per station\n" * 600
        self.assertGreater(len(edit), main.MAX_PLAN_CHARS)
        for body in ({"action": "build", "model": "standard", "expected_credits": 1},
                     {"action": "plan", "text": "add a cooldown"}):
            r = self.send(plan=edit, **body)
            self.assertEqual(r.status_code, 413, r.text[:300])
            detail = r.json()["detail"]
            self.assertEqual((detail["error"], detail["field"]), ("input_too_large", "plan"))
            self.assertIn(f"{len(edit.strip()):,} characters", detail["message"])
            self.assertIn(f"{main.MAX_PLAN_CHARS:,}", detail["message"])
            self.assertTrue(detail["message"].endswith("Nothing was charged."))
            self.assertNotIn("drying rack", r.text)
        self.assertEqual([m.kind for m in chat_store.messages_for(self.db, self.cid)], ["text", "plan"])
        self.assertEqual(self._plan_rows(), 0)
        self._assert_untouched()

    def test_an_edit_at_the_cap_is_built(self):
        self.seed_plan("PLAN v1")
        edit = "PLAN v1 " + "x" * (main.MAX_PLAN_CHARS - 8)
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            ev = self.events(self.send(action="build", model="standard", expected_credits=1, plan=edit))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual(fake_build_ok.calls, [edit])
        self.assertEqual(self.reload_user().credits, 4)

    def test_the_plan_card_counts_to_the_same_cap(self):
        # lib/plan.ts MAX_PLAN_CHARS: the card says an edit is too long, and
        # keeps Generate off, before the server would refuse it.
        source = (Path(__file__).resolve().parents[2] / "frontend-react/src/lib/plan.ts").read_text()
        m = re.search(r"export const MAX_PLAN_CHARS = ([\d_]+);", source)
        self.assertIsNotNone(m)
        self.assertEqual(int(m.group(1).replace("_", "")), main.MAX_PLAN_CHARS)



class ChatOwnershipTest(ChatEndpointBase):
    """A user can only ever reach their own chats — every /chat route checks
    ownership, and another user's chat looks exactly like one that doesn't exist."""

    def _as(self, user_id):
        self.user_id = user_id

    def test_other_users_cannot_read_list_search_or_touch_a_chat(self):
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            self.events(self.send(action="build", model="standard", text="secret drug lab"))
        owner = self.user_id
        intruder = make_user(self.db, credits=50, email="intruder@test.io").id
        self._as(intruder)
        self.assertEqual(self.client.get("/chat/conversations").json(), [])
        self.assertEqual(self.client.get("/chat/conversations", params={"q": "secret"}).json(), [])
        self.assertEqual(self.client.get(f"/chat/conversations/{self.cid}").status_code, 404)
        self.assertEqual(self.client.patch(f"/chat/conversations/{self.cid}", json={"title": "mine"}).status_code, 404)
        self.assertEqual(self.client.delete(f"/chat/conversations/{self.cid}").status_code, 404)
        for body in ({"action": "plan", "text": "add a cooldown"},
                     {"action": "build", "model": "standard", "text": "add a cooldown"},
                     {"action": "convert", "code": "print(1)", "from_framework": "ESX", "framework": "QBCore"}):
            self.assertEqual(self.send(**body).status_code, 404, body)
        self.assertEqual(self.db.get(User, intruder).credits, 50)
        self._as(owner)
        conv = self.client.get(f"/chat/conversations/{self.cid}").json()
        self.assertEqual(conv["title"], "secret drug lab")
        self.assertEqual(len(conv["messages"]), 3)

    def test_a_message_never_shows_another_users_generation(self):
        other = make_user(self.db, email="other-gen@test.io")
        gen = Generation(user_id=other.id, type="script", input_params="{}", credits_charged=1,
                         output=json.dumps({"title": "theirs", "files": [{"name": "a.lua", "language": "lua",
                                                                          "content": "secret"}]}))
        self.db.add(gen)
        self.db.commit()
        chat_store.add_message(self.db, self.cid, "assistant", "build", "", generation_id=gen.id)
        msgs = self.client.get(f"/chat/conversations/{self.cid}").json()["messages"]
        self.assertNotIn("files", msgs[0])


# ─── Design variety: the account's last looks (2026-12-11) ───────────────────

import ui_kit  # noqa: E402


async def fake_plan_kw(idea, framework, previous_plan=None, revision=None, classify_from=None, **kwargs):
    fake_plan_kw.calls.append(kwargs)
    yield "done", {"prompt": f"PLAN for {revision or idea}", "model": "claude-sonnet-4-6",
                   "usage": {"output_tokens": 50}}
fake_plan_kw.calls = []


KIT_PAGE = ('<!DOCTYPE html>\n<html lang="en" data-theme="carbon" data-accent="lime">\n<head>'
            '<link rel="stylesheet" href="kit.css"><link rel="stylesheet" href="style.css"></head>\n<body>\n'
            '<div class="screen" id="app" data-layout="drawer" hidden></div>\n</body>\n</html>\n')


async def fake_build_kit(description, framework, features="", model=None, **kwargs):
    """A delivered build of a UI kit page: CARBON, LIME accent, SIDE DRAWER."""
    fake_build_kw.calls.append({"description": description, **kwargs})
    result = _script_result(model)
    result["files"] = result["files"] + [
        {"name": "html/index.html", "language": "html", "content": KIT_PAGE},
        {"name": "html/kit.css", "language": "css", "content": ui_kit.kit_css()}]
    yield "done", result


class RecentLooksTest(ChatEndpointBase):
    """A new UI whose words say nothing about its look starts from none of the
    account's last three looks: the planner is told them, a Plan-off build gets
    them, and a delivered kit build records its own (_save_generation)."""

    LOOKS = [ui_kit.Look("minimal", (("panel", "grid"),)), ui_kit.Look("frost", (("panel", "catalog"),), "cyan"),
             ui_kit.Look("paper", (("panel", "list-detail"),)), ui_kit.Look("neon", (("panel", "sheet"),))]

    def setUp(self):
        super().setUp()
        fake_plan_kw.calls.clear()
        other = make_user(self.db, credits=5, email="someone@else.io")
        for i, look in enumerate(self.LOOKS):                    # oldest first
            self.db.add(Generation(user_id=self.user_id, type="script", output="{}",
                                   input_params=json.dumps({"conversation_id": self.cid, "look": look.record()})))
        self.db.add_all([
            # None of these is one of this account's delivered chat builds:
            Generation(user_id=other.id, type="script", output="{}",
                       input_params=json.dumps({"conversation_id": 1, "look": self.LOOKS[0].record()})),
            Generation(user_id=self.user_id, type="ui_redesign", output="{}",
                       input_params=json.dumps({"look": ui_kit.Look("brutal", (("panel", "grid"),)).record()})),
            Generation(user_id=self.user_id, type="script", output=None,
                       input_params=json.dumps({"conversation_id": self.cid,
                                                "look": ui_kit.Look("rustic", (("panel", "grid"),)).record()})),
            Generation(user_id=self.user_id, type="script", output="{}",            # /generate/script, no chat
                       input_params=json.dumps({"look": ui_kit.Look("holo", (("panel", "grid"),)).record()})),
        ])
        self.db.commit()

    def newest(self):
        return tuple(reversed(self.LOOKS))[:3]

    def test_the_last_three_newest_first(self):
        self.assertEqual(main._recent_looks(self.db, self.user_id), list(self.newest()))
        self.assertEqual(main.RECENT_LOOKS, 3)

    def test_a_plan_from_words_silent_on_the_look_is_told_them(self):
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_kw):
            self.events(self.send(action="plan", text="a 24/7 shop menu with a cart"))
        self.assertEqual(fake_plan_kw.calls[-1]["recent_looks"], self.newest())

    def test_words_about_the_look_are_never_overruled(self):
        for text in ("a 24/7 shop in the paper style", "a black and gold shop menu", "магазин в червено",
                     "a shop menu like a catalog"):
            with self.subTest(text):
                self.cid = self.create()["id"]
                with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_kw):
                    self.events(self.send(action="plan", text=text))
                self.assertNotIn("recent_looks", fake_plan_kw.calls[-1])

    def test_a_revision_keeps_its_plans_look(self):
        self.seed_plan("PLAN v1")
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_kw):
            self.events(self.send(action="plan", text="add bread to the shop"))
        self.assertNotIn("recent_looks", fake_plan_kw.calls[-1])

    def test_a_plan_off_build_gets_them_and_records_its_own(self):
        with mock.patch.object(main, "stream_generate_script", fake_build_kit):
            ev = self.events(self.send(action="build", text="a 24/7 shop menu with a cart",
                                       framework="QBCore", model="standard", expected_credits=1))
        self.assertEqual(ev[-1]["type"], "done", ev[-1])
        self.assertEqual(fake_build_kw.calls[-1]["recent_looks"], self.newest())
        gen = self.db.query(Generation).filter(Generation.type == "script").order_by(Generation.id.desc()).first()
        self.assertEqual(json.loads(gen.input_params)["look"],
                         ui_kit.Look("carbon", (("panel", "drawer"),), "lime").record())
        self.assertEqual(main._recent_looks(self.db, self.user_id)[0], ui_kit.Look("carbon", (("panel", "drawer"),),
                                                                                    "lime"))
        # The update that follows keeps its look: no recent looks for it.
        with mock.patch.object(main, "stream_edit_script", fake_edit_ok):
            ev = self.events(self.send(action="build", text="add bread", framework="QBCore", model="standard",
                                       expected_credits=1))
        self.assertNotIn("recent_looks", fake_edit_ok.calls[-1])

    def test_a_build_without_a_ui_records_no_look(self):
        with mock.patch.object(main, "stream_generate_script", fake_build_kw):
            self.events(self.send(action="build", text="a /heal command", framework="QBCore", model="standard",
                                  expected_credits=1))
        gen = self.db.query(Generation).filter(Generation.type == "script").order_by(Generation.id.desc()).first()
        self.assertNotIn("look", json.loads(gen.input_params))


class ChatSearchAndFollowUpTest(ChatEndpointBase):
    def test_search_matches_titles_case_insensitively_and_literally(self):
        for title in ("Drug Lab", "Weed farm", "100% heist", "pawn_shop"):
            self.client.patch(f"/chat/conversations/{self.create()['id']}", json={"title": title})
        titles = lambda q: sorted(c["title"] for c in self.client.get("/chat/conversations", params={"q": q}).json())
        self.assertEqual(titles("drug"), ["Drug Lab"])
        self.assertEqual(titles("%"), ["100% heist"])
        self.assertEqual(titles("_"), ["pawn_shop"])
        self.assertEqual(len(titles("")), 5)          # the setUp chat too

    def test_text_after_a_plan_with_plan_off_builds_the_plan_with_the_change(self):
        self.seed_plan("PLAN v1")
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            self.events(self.send(action="build", model="standard", text="make it 5 stations"))
        self.assertEqual(fake_build_ok.calls, ["PLAN v1\n\nRequested change: make it 5 stations"])


class ChatHistoryPersistsTest(unittest.TestCase):
    """History lives in the database, not the page: after a "reload" — a new
    client and fresh sessions on the same database file — the sidebar lists the
    chat and opening it returns every message with its files and checks."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = create_engine(f"sqlite:///{self.tmp.name}/history.db",
                                    connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        with self.Session() as s:
            user = User(email="history@test.io", password_hash="x", credits=10, generations_used=0,
                        email_verified=True)
            s.add(user)
            s.commit()
            self.user_id = user.id
        from rate_limit import generate_user_limiter, generate_ip_limiter
        generate_user_limiter.reset()
        generate_ip_limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)
        self.engine.dispose()
        self.tmp.cleanup()

    def _client(self):
        def override_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        def current_user():
            with self.Session() as s:
                user = s.get(User, self.user_id)
                s.expunge(user)
                return user

        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = current_user
        return TestClient(main.app)

    def test_chat_and_files_survive_a_reload(self):
        client = self._client()
        cid = client.post("/chat/conversations", json={"framework": "ESX", "model": "standard"}).json()["id"]
        with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_ok), \
             mock.patch.object(main, "stream_generate_script", fake_build_ok):
            client.post(f"/chat/conversations/{cid}/message",
                        json={"action": "plan", "text": "drug lab", "framework": "ESX"})
            client.post(f"/chat/conversations/{cid}/message",
                        json={"action": "build", "model": "standard", "framework": "ESX", "expected_credits": 1})
        client.close()

        reloaded = self._client()
        listed = reloaded.get("/chat/conversations").json()
        self.assertEqual([(c["id"], c["title"], c["framework"]) for c in listed], [(cid, "drug lab", "ESX")])
        conv = reloaded.get(f"/chat/conversations/{cid}").json()
        self.assertEqual([(m["role"], m["kind"]) for m in conv["messages"]],
                         [("user", "text"), ("assistant", "plan"), ("assistant", "build")])
        build = conv["messages"][-1]
        self.assertIsInstance(build["generation_id"], int)
        self.assertEqual([f["name"] for f in build["files"]], ["fxmanifest.lua", "client.lua"])
        self.assertEqual(build["credits_charged"], 1)
        self.assertTrue(build["resource_name"])
        with self.Session() as s:
            self.assertEqual(s.get(User, self.user_id).credits, 9)


class PlanOutcomeTest(ChatEndpointBase):
    """A planner call that ends without a usable plan (2026-10-09): what the
    user is told, that nothing of it is saved as a plan, and how GET
    /chat/plan-status counts it — always as the caps do."""

    def _plan(self, chunks, stop_reason="end_turn", text="drug lab with 3 stations"):
        with mock.patch.object(ai_generator, "_get_anthropic_client",
                               return_value=fake_anthropic(chunks, stop_reason)):
            return self.events(self.send(action="plan", text=text))

    def _status(self):
        return self.client.get("/chat/plan-status").json()

    def test_a_plan_cut_off_at_the_ceiling_says_how_to_get_one(self):
        # It used to stream, vanish and say "Prompt Builder returned empty or
        # incomplete output".
        ev = self._plan(["Framework: QBCore. ", "A drug lab with"], stop_reason="max_tokens")
        self.assertEqual(ev[-1]["type"], "error")
        message = ev[-1]["message"]
        self.assertIn("too long to write in one go", message)
        self.assertIn("smaller first version", message)
        self.assertIn("Plans are free", message)
        self.assertNotIn("empty or incomplete", message)
        self.assertIsNone(chat_store.latest_plan(chat_store.messages_for(self.db, self.cid)))
        # It cost a real call, so it is one of the free plans.
        self.assertEqual(self._status()["used_this_hour"], 1)
        self.assertEqual(self.reload_user().credits, 5)
        # Admin → Generations says why (generations.failure, 2026-10-28).
        gen = self.db.query(Generation).filter_by(type=chat_store.PLAN_GENERATION_TYPE).one()
        self.assertTrue(gen.failure.startswith("truncated: the plan got too long"), gen.failure)

    def test_a_revision_gets_room_for_the_plan_it_rewrites(self):
        long_plan = "Framework: QBCore. A drug lab with 3 stations.\n" + "- a station rule\n" * 900
        self._plan([long_plan])
        stored = chat_store.latest_plan(chat_store.messages_for(self.db, self.cid))
        self.assertGreater(len(stored), 15000)
        captured = {}
        with mock.patch.object(ai_generator, "_get_anthropic_client",
                               return_value=fake_anthropic(["PLAN"], "max_tokens", captured)):
            ev = self.events(self.send(action="plan", text="add a 10 min cooldown"))
        self.assertIn(stored[:40], captured["messages"][0]["content"])
        self.assertEqual(captured["max_tokens"], ai_generator.plan_max_tokens(stored))
        self.assertGreater(captured["max_tokens"], ai_generator.PLAN_FIRST_MAX_TOKENS)
        self.assertLessEqual(captured["max_tokens"], ai_generator.PLAN_MAX_TOKENS)
        # Cut off anyway: the message fits a revision.
        self.assertIn("smaller change", ev[-1]["message"])
        self.assertEqual(stored, chat_store.latest_plan(chat_store.messages_for(self.db, self.cid)))

    def test_a_refused_plan_is_never_saved_as_a_plan(self):
        ev = self._plan(["Framework: QBCore. A drug lab where ", "players"], stop_reason="refusal")
        self.assertEqual(ev[-1]["type"], "error")
        self.assertIn("declined", ev[-1]["message"])
        self.assertIsNone(chat_store.latest_plan(chat_store.messages_for(self.db, self.cid)))
        gen = self.db.query(Generation).filter_by(type=chat_store.PLAN_GENERATION_TYPE).one()
        self.assertTrue(gen.failure.startswith("refusal: "), gen.failure)
        r = self.send(action="build", model="standard")
        self.assertEqual(r.status_code, 400)                  # nothing to build from
        self.assertEqual(self.reload_user().credits, 5)

    def test_a_plan_left_mid_stream_says_so_in_the_thread(self):
        # Until 2026-10-10 the thread kept the idea with no answer: a reload or
        # a new tab showed neither a plan nor a word about it, though it used
        # up a free plan. A paid stream left early says "cancelled" there.
        for how in ("send", "cancel"):
            with self.subTest(how=how):
                self.setUp()
                pause = asyncio.Event()

                async def scenario():
                    user = self.db.get(User, self.user_id)
                    req = main.ChatSendRequest(action="plan", text="drug lab with 3 stations")
                    response = await main.chat_send(self.cid, req, current_user=user, db=self.db,
                                           adm=main.abuse_guard.Admission(self.db, None, user))
                    self.db.close()
                    await leave(response, lambda r: text_of(r) != "", how)
                    pause.set()
                    await settle()

                client = FakeAnthropic(FakeMessageStream(["PLAN ", "TEXT ", "MORE"], pause=pause))
                with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
                    asyncio.run(scenario())
                thread = self.client.get(f"/chat/conversations/{self.cid}").json()["messages"]
                self.assertEqual([(m["role"], m["kind"]) for m in thread],
                                 [("user", "text"), ("assistant", "error")])
                note = thread[-1]["content"]
                self.assertIn("cancelled", note)
                self.assertIn("Plans are free", note)
                gen = self.db.query(Generation).filter_by(type=chat_store.PLAN_GENERATION_TYPE).one()
                self.assertEqual(gen.failure, "cancelled: the client left before the plan was written")
                self.assertIn("counts toward today's free plans", note)   # the call was paid
                self.assertEqual(self._status()["used_this_hour"], 1)
                self.assertEqual(self.reload_user().credits, 5)

    def test_plan_status_matches_the_caps_after_every_outcome(self):
        with mock.patch.dict(os.environ, {"PLAN_HOURLY_LIMIT": "3", "PLAN_DAILY_LIMIT": "10"}):
            self._plan(["Framework: QBCore. ", "A drug lab with"], stop_reason="max_tokens")
            self.assertEqual(self._status(), {"hourly_limit": 3, "used_this_hour": 1,
                                              "daily_limit": 10, "used_today": 1, "left": 2,
                                              "next_free_in": None, "first_build": True,
                                              "can_skip_questions": False, "free_credit": True,
                                              "first_pro_credits": 1})
            with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_outage):
                self.events(self.send(action="plan", text="weed farm"))       # never started: not counted
            self.assertEqual(self._status()["left"], 2)
            with mock.patch.object(main, "stream_expand_script_prompt", fake_plan_disconnect):
                self.assertEqual(self.send(action="plan", text="garage").status_code, 200)   # left mid-plan
            self.assertEqual(self._status()["left"], 1)
            self._plan(["Framework: QBCore. A drug lab where "], stop_reason="refusal")
            status = self._status()
            self.assertAlmostEqual(status.pop("next_free_in"), 3600, delta=5)   # the first leaves the hour
            self.assertEqual(status, {"hourly_limit": 3, "used_this_hour": 3,
                                      "daily_limit": 10, "used_today": 3, "left": 0, "first_build": True,
                                      "can_skip_questions": False, "free_credit": True,
                                              "first_pro_credits": 1})
            r = self.send(action="plan", text="pawn shop")
        self.assertEqual(r.status_code, 429)
        self.assertEqual(self.db.query(Generation).filter(Generation.type == "chat_plan").count(), 3)


def _screenshot_png():
    import io
    from PIL import Image
    im = Image.new("RGB", (800, 450), (30, 120, 200))
    for x in range(0, 800, 50):
        im.putpixel((x, x % 450), (255, 255, 255))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


class ScreenshotBuildRefusalTest(ChatEndpointBase):
    """A screenshot build the model refuses, or answers without files ("I
    can't read this image"), through the real build pipeline: never charged,
    from either bucket."""

    def setUp(self):
        super().setUp()
        import rate_limit
        rate_limit.image_upload_user_limiter.reset()
        rate_limit.image_upload_ip_limiter.reset()

    def _build_answered(self, *streams):
        r = self.client.post("/uploads/images", files={"file": ("shot.png", _screenshot_png(), "image/png")})
        self.assertEqual(r.status_code, 200, r.text)
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=FakeAnthropic(*streams)):
            return self.events(self.send(action="build", model="standard", expected_credits=1,
                                         text="A shop UI like this one, buy items with cash",
                                         image_ids=[r.json()["id"]]))

    def _no_files(self, stop_reason):
        return [FakeMessageStream(["I can't read this image."], stop_reason=stop_reason) for _ in range(2)]

    def test_paid_credits_come_back(self):
        for stop_reason in ("refusal", "end_turn"):
            with self.subTest(stop_reason=stop_reason):
                ev = self._build_answered(*self._no_files(stop_reason))
                self.assertEqual(ev[-1]["type"], "error")
                self.assertEqual(self.reload_user().credits, 5)
        charged = [g.credits_charged for g in self.db.query(Generation).filter(Generation.type == "script")]
        self.assertEqual(charged, [0, 0])
        self.assertEqual(self.db.query(CreditLedger).count(), 0)

    def test_files_written_before_a_refusal_are_not_delivered(self):
        # The refusal cut the answer off: what came before it is not the
        # resource that was asked for, however complete it looks.
        resource = ["SCREENSHOT NAMES: none\n\n=== fxmanifest.lua ===\n",
                    "fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n",
                    "=== client.lua ===\n", "print('hi')\n"]
        ev = self._build_answered(FakeMessageStream(resource, stop_reason="refusal"))
        self.assertEqual(ev[-1]["type"], "error")
        self.assertEqual(self.reload_user().credits, 5)

    def test_trial_credits_come_back_to_the_trial(self):
        u = self.reload_user()
        u.credits, u.trial_credits = 0, 3
        u.trial_expires_at = datetime.utcnow() + timedelta(days=3)
        self.db.commit()
        for stop_reason in ("refusal", "end_turn"):
            with self.subTest(stop_reason=stop_reason):
                ev = self._build_answered(*self._no_files(stop_reason))
                self.assertEqual(ev[-1]["type"], "error")
                u = self.reload_user()
                self.assertEqual((u.credits, u.trial_credits), (0, 3))


class FirstAnswerRetryTest(ChatEndpointBase):
    """A first build answer that can't be delivered. A refusal (stop_reason
    "refusal") is sent once more with what this service is
    (ai_generator.REFUSAL_NOTE, 2026-11-30; tests/test_failure_detail.py):
    refused again, the build ends there — a third try would only add spend.
    An answer that is merely invalid (no files, no manifest) keeps its one
    correction retry, and a retry that writes the resource is delivered and
    charged once. Nothing undelivered is ever charged."""

    RESOURCE = ["=== fxmanifest.lua ===\n", "fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n",
                "=== client.lua ===\n", "print('hi')\n"]

    def _build(self, *streams):
        client = FakeAnthropic(*streams, FakeMessageStream(self.RESOURCE))
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
            ev = self.events(self.send(action="build", model="standard", expected_credits=1,
                                       text="a drug lab with three stations"))
        return ev, len(streams) + 1 - len(client.streams)

    def test_a_refused_first_answer_is_sent_once_more(self):
        for chunks in (["I can't help with that."], self.RESOURCE):   # with or without files before it
            with self.subTest(chunks=chunks[0]):
                credits = self.reload_user().credits
                ev, calls = self._build(FakeMessageStream(chunks, stop_reason="refusal"))
                self.assertEqual(calls, 2)
                self.assertEqual(ev[-1]["type"], "done")
                self.assertIn("restart", [e["type"] for e in ev])     # the page drops what the refused call wrote
                self.assertEqual(self.reload_user().credits, credits - 1)
                self.cid = self.create()["id"]   # the next build is a first build again

    def test_refused_twice_it_ends_uncharged(self):
        refused = lambda: FakeMessageStream(["I can't help with that."], stop_reason="refusal")  # noqa: E731
        ev, calls = self._build(refused(), refused())
        self.assertEqual(calls, 2)                                    # never a third
        self.assertEqual((ev[-1]["type"], ev[-1]["category"]), ("error", "refusal"))
        self.assertIn("declined", ev[-1]["message"])
        self.assertEqual(self.reload_user().credits, 5)

    def test_an_answer_without_files_keeps_its_retry(self):
        prose = ["Here is how I would build it: three stations and a cooldown."]
        for chunks in (prose, ["=== client.lua ===\n", "print('hi')\n"]):
            with self.subTest(chunks=chunks[0]):
                credits = self.reload_user().credits
                ev, calls = self._build(FakeMessageStream(chunks))
                self.assertEqual(calls, 2)
                self.assertEqual(ev[-1]["type"], "done")
                self.assertEqual(self.reload_user().credits, credits - 1)
                self.cid = self.create()["id"]   # the next build is a first build again



def _many(n: int) -> str:
    """A request for `n` separate things (build_size.requirement_units)."""
    return "A HUD with these elements: " + ", ".join(f"gauge {i}" for i in range(1, n + 1)) + "."


class BuildSizeTest(ChatEndpointBase):
    """A Plan-off request too big for one generation on its tier is stopped
    before any hold (2026-10-28, build_size): a 200-feature HUD spec had been
    cut off at RPForge 2.0's output budget, uncharged, at about $2.5 of API
    spend a try."""

    def setUp(self):
        super().setUp()
        user = self.reload_user()
        user.credits = 20
        self.db.commit()

    def offer(self, text, tier, **kw):
        """What a request this size is offered on `tier` (build_size.split_offer)."""
        size = build_size.check_turn(text, tier, kw.pop("existing", 0))
        return build_size.split_offer(size, tier, admin_metrics.USD_TO_EUR, **kw)

    def test_a_request_too_big_for_its_tier_is_stopped_before_any_hold(self):
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            r = self.send(action="build", text=_many(36), model="standard", expected_credits=1)
        self.assertEqual(r.status_code, 409)
        detail = r.json()["detail"]
        self.assertEqual((detail["error"], detail["units"], detail["capacity"], detail["bigger_tier"]),
                         ("too_large_to_build", 36, 15, "pro"))
        # Why so few fit is said with the count: the interface takes room whatever is listed.
        self.assertIn("This asks for about 36 separate things, with an on-screen interface — more than one "
                      "Standard generation can write (about 15).", detail["message"])
        self.assertTrue(detail["message"].endswith("Nothing was charged."))
        self.assertEqual(fake_build_ok.calls, [])                    # no model call
        self.assertEqual(self.reload_user().credits, 20)
        self.assertEqual(self.db.query(Generation).count(), 0)
        self.assertEqual(chat_store.messages_for(self.db, self.cid), [])   # the thread is untouched

    def test_it_is_offered_in_parts_and_as_a_core_first_version(self):
        r = self.send(action="build", text=_many(36), model="standard", expected_credits=1)
        detail = r.json()["detail"]
        offer = self.offer(_many(36), "standard")
        self.assertGreater(offer.parts_credits, 1)                   # more than one Standard generation
        self.assertEqual(detail["offer"], {
            "parts": {"credits": offer.parts_credits, "lines": build_parts.lines_for(offer.parts_tokens)},
            "core": {"credits": 1}})
        self.assertTrue(detail["can_confirm"])
        self.assertIn(f"It can be built in parts, file by file, for {offer.parts_credits} credits, or as a core "
                      f"first version for 1 credit, with the rest added as changes.", detail["message"])
        self.assertIn("RPForge 2.0 writes it in one generation.", detail["message"])

    def test_in_parts_it_is_built_at_the_offers_price(self):
        price = self.offer(_many(36), "standard").parts_credits
        with mock.patch.object(main, "stream_build_in_parts", fake_parts_ok), \
             mock.patch.object(main, "stream_generate_script", fake_build_ok):
            ev = self.events(self.send(action="build", text=_many(36), model="standard", expected_credits=price,
                                       confirm_large=True))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual(ev[-1]["credits_charged"], price)
        self.assertEqual(fake_build_ok.calls, [])                    # never as one generation
        call = fake_parts_ok.calls[-1]
        self.assertEqual((call["description"], call["credits"], call["files"]), (_many(36), price, None))
        self.assertEqual(self.reload_user().credits, 20 - price)
        gen = self.db.query(Generation).one()
        params = json.loads(gen.input_params)
        self.assertEqual((gen.credits_charged, params["parts"], params["credits"]), (price, True, price))
        self.assertNotIn("confirm_large", params)

    def test_in_parts_at_another_price_is_refused(self):
        price = self.offer(_many(36), "standard").parts_credits
        for stale in (1, price + 1):
            with mock.patch.object(main, "stream_build_in_parts", fake_parts_ok):
                r = self.send(action="build", text=_many(36), model="standard", expected_credits=stale,
                              confirm_large=True)
            detail = r.json()["detail"]
            self.assertEqual((r.status_code, detail["error"], detail["credits"]), (409, "price_changed", price))
        self.assertEqual(self.reload_user().credits, 20)

    def test_a_build_in_parts_that_fails_refunds_its_whole_price(self):
        price = self.offer(_many(36), "standard").parts_credits
        with mock.patch.object(main, "stream_build_in_parts", fake_parts_cut_off):
            ev = self.events(self.send(action="build", text=_many(36), model="standard", expected_credits=price,
                                       confirm_large=True))
        self.assertEqual((ev[-1]["type"], ev[-1]["category"]), ("error", "truncated"))
        self.assertIn("bigger than its price pays for", ev[-1]["message"])
        self.assertEqual(self.reload_user().credits, 20)
        gen = self.db.query(Generation).one()
        self.assertEqual((gen.credits_charged, gen.failure.split(":")[0]), (0, "truncated"))
        # What comes next: not in parts again — the core first version is left.
        self.assertEqual(ev[-1]["offer"], {"parts": None, "core": {"credits": 1}})
        self.assertFalse(ev[-1]["can_confirm"])

    def test_a_core_first_version_is_one_generation_at_the_tiers_price(self):
        with mock.patch.object(main, "stream_generate_script", fake_build_kw):
            ev = self.events(self.send(action="build", text=_many(36), model="standard", expected_credits=1,
                                       core=True))
        self.assertEqual((ev[-1]["type"], ev[-1]["credits_charged"]), ("done", 1))
        self.assertTrue(fake_build_kw.calls[-1]["core"])
        self.assertEqual(self.reload_user().credits, 19)
        # The spec it was built from says so, and is the thread's plan: a later
        # change is an update of a core version, not the whole request again.
        spec = _many(36) + "\n\n" + main.CORE_NOTE
        self.assertEqual(fake_build_kw.calls[-1]["description"], spec)
        self.assertEqual(chat_store.latest_plan(chat_store.messages_for(self.db, self.cid)), spec)
        params = json.loads(self.db.query(Generation).one().input_params)
        self.assertTrue(params["core"])
        self.assertEqual(params["description"], spec)

    def test_a_change_after_a_core_version_is_an_ordinary_update(self):
        with mock.patch.object(main, "stream_generate_script", fake_build_ok), \
             mock.patch.object(main, "stream_edit_script", fake_edit_ok):
            self.events(self.send(action="build", text=_many(36), model="standard", expected_credits=1, core=True))
            ev = self.events(self.send(action="build", text="Add gauge 7", model="standard", expected_credits=1))
        self.assertEqual(ev[-1]["type"], "done")
        plan = fake_edit_ok.calls[-1]["plan"]
        self.assertIn(main.CORE_NOTE, plan)
        self.assertTrue(plan.endswith("Requested change: Add gauge 7"))
        self.assertEqual(plan.count(main.CORE_NOTE), 1)

    def test_core_and_parts_mean_nothing_for_a_build_that_fits(self):
        text = "A /carry command for carrying a nearby player"
        with mock.patch.object(main, "stream_generate_script", fake_build_kw), \
             mock.patch.object(main, "stream_build_in_parts", fake_parts_ok):
            core = self.events(self.send(action="build", text=text, model="standard", expected_credits=1, core=True))
        self.assertEqual(core[-1]["type"], "done")
        self.assertNotIn("core", fake_build_kw.calls[-1])            # an ordinary build, asked as always
        self.assertEqual(fake_build_kw.calls[-1]["description"], text)
        self.setUp()
        with mock.patch.object(main, "stream_generate_script", fake_build_kw), \
             mock.patch.object(main, "stream_build_in_parts", fake_parts_ok):
            parts = self.events(self.send(action="build", text=text, model="standard", expected_credits=1,
                                          confirm_large=True))
        self.assertEqual((parts[-1]["type"], parts[-1]["credits_charged"]), ("done", 1))
        self.assertEqual(fake_parts_ok.calls, [])

    def test_when_no_tier_fits_none_is_named(self):
        r = self.send(action="build", text=_many(400), model="pro", expected_credits=8)
        detail = r.json()["detail"]
        self.assertEqual((r.status_code, detail["bigger_tier"]), (409, None))
        self.assertNotIn("writes it in one generation", detail["message"])
        # It is still built: in parts, as much as the largest build in parts
        # holds (the model is told how much fits and says what it left out).
        offer = self.offer(_many(400), "pro")
        self.assertEqual(offer.parts_tokens, model_tiers.STAGED_MAX_CODE_TOKENS["pro"])
        self.assertEqual(detail["offer"]["parts"]["credits"], model_tiers.staged_max_credits("pro", admin_metrics.USD_TO_EUR))
        self.assertEqual(detail["offer"]["core"], {"credits": 8})

    def test_a_request_that_fits_is_not_stopped(self):
        for text, tier, price in (("A /carry command for carrying a nearby player", "standard", 1),
                                  (_many(15), "plus", 2), (_many(35), "pro", 8)):
            with self.subTest(tier=tier):
                self.setUp()
                self.bought()
                with mock.patch.object(main, "stream_generate_script", fake_build_ok):
                    ev = self.events(self.send(action="build", text=text, model=tier, expected_credits=price))
                self.assertEqual(ev[-1]["type"], "done")

    def test_a_plans_own_lines_are_not_measured(self):
        # A plan's lines are one resource's details: a 4,106-character plan for
        # a two-item shop counts 87 "things" and built in 6,000 tokens.
        chat_store.add_message(self.db, self.cid, "user", "text", "A 24/7 shop that sells bread and water")
        chat_store.add_message(self.db, self.cid, "assistant", "plan", _many(300))
        with mock.patch.object(main, "stream_generate_script", fake_build_ok), \
             mock.patch.object(main, "stream_edit_script", fake_edit_ok):
            self.assertEqual(self.events(self.send(action="build", model="standard"))[-1]["type"], "done")
            edited = self.events(self.send(action="build", model="standard", plan=_many(300) + " Edited."))
        self.assertEqual(edited[-1]["type"], "done")
        self.assertEqual(fake_edit_ok.calls[-1]["plan"], _many(300) + " Edited.")

    def test_generate_from_the_planners_plan_measures_the_idea_behind_it(self):
        # The planner does not refuse a 230-feature spec: it wrote it an
        # 8,321-character plan keeping nearly all of it (2026-10-28), and
        # Generate would have spent RPForge 2.0's whole budget on it.
        chat_store.add_message(self.db, self.cid, "user", "text", _many(250))
        chat_store.add_message(self.db, self.cid, "assistant", "plan", "Framework: QBCore. A big HUD.")
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            r = self.send(action="build", model="pro", expected_credits=8)
        self.assertEqual(fake_build_ok.calls, [])                    # no model call
        detail = r.json()["detail"]
        self.assertEqual((r.status_code, detail["error"], detail["units"]), (409, "too_large_to_build", 250))
        self.assertIn("Your idea asks for about 250 separate things", detail["message"])
        self.assertEqual(self.reload_user().credits, 20)
        # Generate again as the offer's build in parts: the plan is what is built.
        price = detail["offer"]["parts"]["credits"]
        user = self.reload_user()
        user.credits = price
        self.db.commit()
        with mock.patch.object(main, "stream_build_in_parts", fake_parts_ok), \
             mock.patch.object(main, "stream_generate_script", fake_build_ok):
            ev = self.events(self.send(action="build", model="pro", expected_credits=price, confirm_large=True))
        self.assertEqual((ev[-1]["type"], ev[-1]["credits_charged"]), ("done", price))
        self.assertEqual(fake_parts_ok.calls[-1]["description"], "Framework: QBCore. A big HUD.")
        self.assertEqual(fake_build_ok.calls, [])
        self.assertEqual(self.reload_user().credits, 0)

    def test_a_revised_plan_is_not_measured(self):
        # "Ask the planner for a smaller first version" is the advice: the
        # revised plan is the user's choice, however big the idea was.
        chat_store.add_message(self.db, self.cid, "user", "text", _many(250))
        chat_store.add_message(self.db, self.cid, "assistant", "plan", "PLAN v1")
        chat_store.add_message(self.db, self.cid, "user", "text", "Only the first ten gauges for now")
        chat_store.add_message(self.db, self.cid, "assistant", "plan", "PLAN v2")
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            ev = self.events(self.send(action="build", model="standard", expected_credits=1))
        self.assertEqual(ev[-1]["type"], "done")

    def _seed_build(self, chars: int):
        files = [{"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'"},
                 {"name": "client.lua", "language": "lua", "content": "x" * chars}]
        g = Generation(user_id=self.user_id, type="script", input_params="{}", credits_charged=1,
                       output=json.dumps({**_script_result("claude-sonnet-5-5"), "files": files}))
        self.db.add(g)
        self.db.commit()
        chat_store.add_message(self.db, self.cid, "user", "plan", "A big HUD")
        chat_store.add_message(self.db, self.cid, "assistant", "build", "", generation_id=g.id)

    def test_an_update_counts_the_resource_it_writes_again(self):
        self._seed_build(48_000)     # ~16,000 tokens to write again: an update on Standard
        change = "Add " + ", ".join(f"gauge {i}" for i in range(1, 16)) + "."
        r = self.send(action="build", text=change, model="standard", expected_credits=1)
        detail = r.json()["detail"]
        self.assertEqual((r.status_code, detail["error"], detail["bigger_tier"]), (409, "too_large_to_build", "pro"))
        self.assertIn("with the whole script written again as every update does", detail["message"])
        # An update has no core version: in parts, or a smaller change.
        price = detail["offer"]["parts"]["credits"]
        self.assertEqual(detail["offer"]["core"], None)
        self.assertIn(f"The update can be built in parts, file by file, for {price} credits, or ask for a smaller "
                      f"change. RPForge 2.0 writes it in one generation.", detail["message"])
        with mock.patch.object(main, "stream_build_in_parts", fake_parts_ok):
            parts = self.events(self.send(action="build", text=change, model="standard", expected_credits=price,
                                          confirm_large=True))
        self.assertEqual((parts[-1]["type"], parts[-1]["credits_charged"]), ("done", price))
        self.assertEqual([f["name"] for f in fake_parts_ok.calls[-1]["files"]], ["fxmanifest.lua", "client.lua"])
        self.setUp()
        self._seed_build(48_000)
        with mock.patch.object(main, "stream_edit_script", fake_edit_ok):
            small = self.events(self.send(action="build", text="make the panel a bit wider", model="standard",
                                          expected_credits=1))
            big = self.events(self.send(action="build", text=change, model="pro", expected_credits=8))
        self.assertEqual((small[-1]["type"], big[-1]["type"]), ("done", "done"))

    def test_a_fresh_build_from_the_plan_counts_only_the_words(self):
        # A fresh build the user asks for is this tier's own version of the
        # plan — the old resource's size says nothing about that. Without
        # `fresh` the same turn is an update of a script too big to write
        # again: offered in parts, never run as one generation.
        self._seed_build(120_000)
        with mock.patch.object(main, "stream_generate_script", fake_build_ok), \
             mock.patch.object(main, "stream_edit_script", fake_edit_ok):
            update = self.send(action="build", text="make the panel a bit wider", model="standard",
                               expected_credits=1)
            self.assertEqual((update.status_code, update.json()["detail"]["error"]), (409, "too_large_to_build"))
            self.assertEqual(len(fake_build_ok.calls), 0)
            ev = self.events(self.send(action="build", text="make the panel a bit wider", model="standard",
                                       expected_credits=1, fresh=True))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual(len(fake_build_ok.calls), 1)


if __name__ == "__main__":
    unittest.main()
