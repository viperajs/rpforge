"""Tests for SSE live-streaming endpoints (2026-08-07).

Covers:
  - /generate/script/stream and /convert/stream forward chunk/file_start events
  - Same credit rules as the non-streaming endpoints: tier price charged once on
    a usable 'done' result, nothing on a mid-stream failure
  - Credit gate still blocks BEFORE the stream opens (402, no SSE body)
  - convert/stream's file_start events carry the known total for multi-file input
  - The non-streaming endpoints are unaffected (still work exactly as before)
  - The commit point (2026-10-09): leaving while the code is written cancels
    and refunds; leaving after it lets the checks finish and charges a
    delivered result once — nobody gets the whole first draft for free
  - Real Anthropic spend on every outcome (2026-10-09): a run that ends with
    no result, raises, is cut short mid-call or loses its client still records
    what its calls cost, and the billing line names every call's stop reason

Run directly:  python3 tests/test_streaming.py
"""
import asyncio
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User, Generation, Conversation, ChatMessage, get_db
from auth import get_current_user
import ai_generator
import main
from stream_client import (FIRST_DRAFT, FULL_TEXT, FINAL_USAGE, START_USAGE, FakeAnthropic, FakeMessageStream,
                           Pipeline, asgi_post, cut_short, leave, settle, sse_events, text_of)


def make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def parse_sse(body: str) -> "list[dict]":
    events = []
    for block in body.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        for line in block.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: "):]))
    return events


async def fake_stream_script_ok(description, framework, features="", model=None):
    yield "chunk", "-- === fxmanifest.lua ===\n"
    yield "chunk", "game 'gta5'\n"
    yield "file_start", {"name": "fxmanifest.lua", "index": 1, "total": None}
    yield "chunk", "-- === client.lua ===\n"
    yield "chunk", "print('hi')"
    yield "file_start", {"name": "client.lua", "index": 2, "total": None}
    yield "done", {
        "title": "t", "framework": "QBCore",
        "files": [
            {"name": "fxmanifest.lua", "language": "lua", "content": "game 'gta5'"},
            {"name": "client.lua", "language": "lua", "content": "print('hi')"},
        ],
        "truncated": False, "validated": True, "validation_errors": [],
        "model": model, "usage": {"output_tokens": 200},
    }


async def fake_stream_script_fail(description, framework, features="", model=None):
    yield "chunk", "-- === fxmanifest.lua ===\n"
    raise ai_generator.UnusableOutputError(
        "the generated resource is incomplete — the response hit the model's output-token ceiling",
        usage={"output_tokens": 16384}, model=model,
    )


async def fake_stream_convert_multi_ok(code, from_framework, to_framework, model=None):
    yield "chunk", "-- === fxmanifest.lua ===\n"
    yield "file_start", {"name": "fxmanifest.lua", "index": 1, "total": 3}
    yield "chunk", "-- === server.lua ===\n"
    yield "file_start", {"name": "server.lua", "index": 2, "total": 3}
    yield "chunk", "-- === client.lua ===\n"
    yield "file_start", {"name": "client.lua", "index": 3, "total": 3}
    yield "done", {
        "title": "conv", "from_framework": from_framework, "to_framework": to_framework,
        "files": [
            {"name": "fxmanifest.lua", "language": "lua", "content": "game 'gta5'"},
            {"name": "server.lua", "language": "lua", "content": "print('s')"},
            {"name": "client.lua", "language": "lua", "content": "print('c')"},
        ],
        "truncated": False, "validated": True, "validation_errors": [],
        "model": model, "usage": {"output_tokens": 500},
    }


class StreamEndpointTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user = User(email="stream@test.io", password_hash="x",
                         credits=5, generations_used=0, email_verified=True)
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)
        self.user_id = self.user.id  # captured while still attached — see reload_user()

        def override_db():
            # Mirrors models.get_db's real finally: db.close(), which FastAPI
            # runs once the response has ended. The streams write through a
            # session of their own (main._stream_session), never this one.
            try:
                yield self.db
            finally:
                self.db.close()
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(main.app)
        from rate_limit import generate_user_limiter, generate_ip_limiter
        generate_user_limiter.reset()
        generate_ip_limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def reload_user(self) -> User:
        """Re-query by the id captured in setUp — self.user itself may be
        detached by now (override_db closes self.db, same as the real get_db,
        after every request including this test's own dependency-injected
        current_user)."""
        return self.db.get(User, self.user_id)

    # ── /generate/script/stream ─────────────────────────────────────────────

    def test_standard_stream_charges_one_and_forwards_chunks(self):
        with mock.patch.object(main, "stream_generate_script", fake_stream_script_ok):
            res = self.client.post("/generate/script/stream", json={
                "description": "a hud", "framework": "QBCore",
            })
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.headers["content-type"].split(";")[0], "text/event-stream")
        events = parse_sse(res.text)
        chunk_events = [e for e in events if e["type"] == "chunk"]
        file_start_events = [e for e in events if e["type"] == "file_start"]
        done_events = [e for e in events if e["type"] == "done"]
        self.assertGreaterEqual(len(chunk_events), 3)
        self.assertEqual(len(file_start_events), 2)
        self.assertEqual(file_start_events[0]["name"], "fxmanifest.lua")
        self.assertEqual(file_start_events[1]["name"], "client.lua")
        self.assertEqual(len(done_events), 1)
        self.assertIn("generation_id", done_events[0])
        self.assertEqual(len(done_events[0]["result"]["files"]), 2)

        self.user = self.reload_user()
        self.assertEqual(self.user.credits, 4)  # 5 − 1, Standard
        g = self.db.query(Generation).one()
        self.assertEqual(g.credits_charged, 1)
        self.assertEqual(g.type, "script")

    def test_advanced_stream_charges_four(self):
        with mock.patch.object(main, "stream_generate_script", fake_stream_script_ok):
            res = self.client.post("/generate/script/stream", json={
                "description": "a hud", "framework": "QBCore", "model": "advanced",
            })
        self.assertEqual(res.status_code, 200, res.text)
        self.user = self.reload_user()
        self.assertEqual(self.user.credits, 1)  # 5 − 4
        g = self.db.query(Generation).one()
        self.assertEqual(g.credits_charged, 4)

    def test_stream_failure_charges_nothing(self):
        with mock.patch.object(main, "stream_generate_script", fake_stream_script_fail):
            res = self.client.post("/generate/script/stream", json={
                "description": "a hud", "framework": "QBCore",
            })
        self.assertEqual(res.status_code, 200, res.text)  # SSE stream itself opened fine
        events = parse_sse(res.text)
        self.assertEqual(events[-1]["type"], "error")
        self.assertIn("No credit was charged", events[-1]["message"])
        self.user = self.reload_user()
        self.assertEqual(self.user.credits, 5)  # untouched
        g = self.db.query(Generation).one()
        self.assertEqual(g.credits_charged, 0)

    def test_a_failure_that_ends_a_sentence_reads_once(self):
        """Validation errors end with a period ("...a neutral placeholder name
        of your own."), and the message added another: "own.. No credit was
        charged." in the chat."""
        async def failing(*a, **kw):
            yield "chunk", "x"
            raise ai_generator.UnusableOutputError(
                "the generated code failed validation after the correction attempt — client.lua: use X.",
                usage={"output_tokens": 5}, model="claude-sonnet-5-5")

        with mock.patch.object(main, "stream_generate_script", failing):
            res = self.client.post("/generate/script/stream", json={"description": "a hud", "framework": "QBCore"})
        self.assertEqual(parse_sse(res.text)[-1]["message"],
                         "AI generation failed: the generated code failed validation after the correction attempt "
                         "— client.lua: use X. No credit was charged.")

    def test_insufficient_credits_blocks_before_stream_opens(self):
        self.user.credits = 0
        self.db.commit()
        wrapped = mock.MagicMock(side_effect=fake_stream_script_ok)
        with mock.patch.object(main, "stream_generate_script", wrapped):
            res = self.client.post("/generate/script/stream", json={
                "description": "a hud", "framework": "QBCore",
            })
        self.assertEqual(res.status_code, 402)
        wrapped.assert_not_called()
        self.assertEqual(self.db.query(Generation).count(), 0)

    # ── /convert/stream ──────────────────────────────────────────────────────

    def test_multi_file_convert_stream_charges_advanced_and_counts_files(self):
        code = (
            "-- === fxmanifest.lua ===\nfx_version 'cerulean'\n\n"
            "-- === server.lua ===\nprint('s')\n\n"
            "-- === client.lua ===\nprint('c')"
        )
        with mock.patch.object(main, "stream_convert_script", fake_stream_convert_multi_ok):
            res = self.client.post("/convert/stream", json={
                "code": code, "from_framework": "ESX", "to_framework": "QBCore",
            })
        self.assertEqual(res.status_code, 200, res.text)
        events = parse_sse(res.text)
        file_start_events = [e for e in events if e["type"] == "file_start"]
        self.assertEqual([e["index"] for e in file_start_events], [1, 2, 3])
        self.assertTrue(all(e["total"] == 3 for e in file_start_events))
        done = [e for e in events if e["type"] == "done"][0]
        self.assertEqual(len(done["result"]["files"]), 3)

        self.user = self.reload_user()
        self.assertEqual(self.user.credits, 1)  # 5 − 4, Advanced (multi-file)
        g = self.db.query(Generation).one()
        self.assertEqual(g.credits_charged, 4)

    def test_single_file_convert_stream_charges_standard(self):
        async def fake_single(code, from_framework, to_framework, model=None):
            yield "chunk", "print('converted')"
            yield "done", {
                "title": "conv", "from_framework": from_framework, "to_framework": to_framework,
                "files": [{"name": "output.lua", "language": "lua", "content": "print('converted')"}],
                "truncated": False, "validated": True, "validation_errors": [],
                "model": model, "usage": {"output_tokens": 20},
            }
        with mock.patch.object(main, "stream_convert_script", fake_single):
            res = self.client.post("/convert/stream", json={
                "code": "print('hi')", "from_framework": "ESX", "to_framework": "QBCore",
            })
        self.assertEqual(res.status_code, 200, res.text)
        self.user = self.reload_user()
        self.assertEqual(self.user.credits, 4)  # 5 − 1, Standard

    # ── non-streaming endpoints unaffected ──────────────────────────────────

    def test_non_streaming_script_endpoint_still_works(self):
        output = {"title": "hud", "framework": "QBCore", "files": [
                      {"name": "fxmanifest.lua", "language": "lua", "content": "game 'gta5'"},
                      {"name": "client.lua", "language": "lua", "content": "print('x')"},
                  ], "truncated": False, "model": "claude-sonnet-4-6", "usage": {"output_tokens": 100}}
        with mock.patch.object(main, "generate_script", mock.AsyncMock(return_value=output)):
            res = self.client.post("/generate/script", json={
                "description": "a hud", "framework": "QBCore"})
        self.assertEqual(res.status_code, 200, res.text)
        self.user = self.reload_user()
        self.assertEqual(self.user.credits, 4)


# ─── The commit point (2026-10-09) ────────────────────────────────────────────
#
# The first attempt streams to the client live; the checks and the one
# correction retry run silently after it. A client that read the whole first
# draft and left during the checks used to be refunded — free code. Now
# leaving before the first attempt is written cancels and refunds as before,
# and leaving after it lets the run finish on the server, charged only when
# delivered.

class CommitPointTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        user = User(email="commit@test.io", password_hash="x", credits=5, generations_used=0,
                    email_verified=True)
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id
        self.finished, self.aborted = [], []

    def credits(self):
        u = self.db.get(User, self.user_id)
        self.db.refresh(u)
        return u.credits

    def on_finish(self, gen, error):
        self.finished.append((gen.id if gen is not None else None, error))
        return {}

    def run_stream(self, pipeline, until, how):
        """Hold a Standard credit, stream `pipeline`, leave per stream_client.leave,
        then release the pipeline and let it run out. Returns what the client got."""
        async def scenario():
            user = self.db.get(User, self.user_id)
            trial = main._reserve_credits(self.db, user, 1, tier="standard")
            body = main._sse_response(pipeline.events(), self.db, self.user_id, "script", {}, 1,
                                      fallback_model=pipeline.model, on_finish=self.on_finish,
                                      on_abort=lambda: self.aborted.append(True), trial=trial)
            received = await leave(body, until, how)
            pipeline.release()
            await settle()
            return received
        return asyncio.run(scenario())

    def assert_refunded(self):
        self.assertEqual(self.credits(), 5)
        gen = self.db.query(Generation).one()
        self.assertEqual(gen.credits_charged, 0)
        self.assertIsNone(gen.output)

    def assert_charged_once(self):
        self.assertEqual(self.credits(), 4)
        gen = self.db.query(Generation).one()
        self.assertEqual(gen.credits_charged, 1)
        self.assertIsNotNone(gen.output)
        self.assertEqual(self.finished, [(gen.id, None)])
        self.assertEqual(self.aborted, [])

    def test_leaving_while_the_code_is_written_cancels_and_refunds(self):
        for how in ("send", "cancel"):
            with self.subTest(how=how):
                self.setUp()
                pipeline = Pipeline(pause={"writing"})
                got = self.run_stream(pipeline, lambda r: text_of(r) != "", how)
                self.assertNotEqual(text_of(got), FULL_TEXT)
                self.assert_refunded()
                self.assertTrue(pipeline.cancelled)        # the model call stops
                self.assertFalse(pipeline.finished)
                self.assertEqual((self.aborted, self.finished), ([True], []))

    def test_leaving_after_the_code_is_written_finishes_and_charges_once(self):
        for how in ("send", "cancel"):
            with self.subTest(how=how):
                self.setUp()
                pipeline = Pipeline(pause={"checks"})
                got = self.run_stream(pipeline, lambda r: text_of(r) == FULL_TEXT, how)
                self.assertEqual(text_of(got), FULL_TEXT)
                self.assertTrue(pipeline.finished)         # the checks ran to the end
                self.assert_charged_once()

    def test_the_client_is_told_when_the_code_is_written(self):
        # The page says the checks are running and that leaving no longer
        # cancels only from this event on. Until 2026-10-10 none was sent: the
        # row said "Generating your script…" through the checks and the retry,
        # and the user could not tell whether closing the tab would be charged.
        whole = self.run_stream(Pipeline(), lambda r: False, "send")
        types = [e["type"] for e in sse_events(whole)]
        self.assertEqual(types[-2:], ["committed", "done"])
        self.assertEqual(types.count("committed"), 1)
        self.assertEqual(text_of(whole[:types.index("committed")]), FULL_TEXT)
        # A client that has it is past the commit point: leaving finishes the run.
        for how in ("send", "cancel"):
            with self.subTest(how=how):
                self.setUp()
                pipeline = Pipeline(pause={"checks"})
                self.run_stream(pipeline, lambda r: "committed" in [e["type"] for e in sse_events(r)], how)
                self.assertTrue(pipeline.finished)
                self.assert_charged_once()

    def test_a_failure_after_the_commit_point_is_refunded(self):
        for how in ("send", "cancel"):
            with self.subTest(how=how):
                self.setUp()
                pipeline = Pipeline(pause={"checks"}, fail=True)
                self.run_stream(pipeline, lambda r: text_of(r) == FULL_TEXT, how)
                self.assert_refunded()
                self.assertEqual(len(self.finished), 1)
                gen_id, error = self.finished[0]
                self.assertIsNone(gen_id)
                self.assertIn("No credit was charged", error)
                self.assertEqual(self.aborted, [])

    def test_the_last_chunk_waits_for_the_commit_point(self):
        # The model has written everything but its stream has not ended yet:
        # the client must not hold the complete draft while leaving still refunds.
        pipeline = Pipeline(pause={"finishing"})
        got = self.run_stream(pipeline, lambda r: text_of(r) == "".join(FIRST_DRAFT[:-1]), "cancel")
        self.assertEqual(text_of(got), "".join(FIRST_DRAFT[:-1]))
        self.assert_refunded()

    def test_leaving_after_the_outcome_is_saved_reconciles_once(self):
        # The run finishes while the client still holds the last chunk unread
        # of the done event; closing then must neither refund nor save twice.
        async def scenario():
            user = self.db.get(User, self.user_id)
            trial = main._reserve_credits(self.db, user, 1, tier="standard")
            pipeline = Pipeline()
            body = main._sse_response(pipeline.events(), self.db, self.user_id, "script", {}, 1,
                                      fallback_model=pipeline.model, on_finish=self.on_finish,
                                      on_abort=lambda: self.aborted.append(True), trial=trial)
            got = []
            while text_of(got) != FULL_TEXT:
                got.append(await body.__anext__())
            await settle()
            self.assertTrue(pipeline.finished)
            await body.aclose()
        asyncio.run(scenario())
        self.assert_charged_once()

    def test_a_client_gone_before_the_first_event_is_refunded(self):
        # Starlette cancels the response before it asks the body for anything
        # when the client is gone by the time its first send (the headers) is
        # waiting — the body never starts, so nothing of it ever ran to release
        # the hold (2026-10-10): the credit was gone, with no generation row.
        async def scenario():
            from stream_client import SCOPE_2_3
            user = self.db.get(User, self.user_id)
            trial = main._reserve_credits(self.db, user, 1, tier="standard")
            pipeline = Pipeline(pause={"writing"})
            body = main._sse_response(pipeline.events(), self.db, self.user_id, "script", {}, 1,
                                      fallback_model=pipeline.model, on_finish=self.on_finish,
                                      on_abort=lambda: self.aborted.append(True), trial=trial)
            got = []

            async def receive():
                return {"type": "http.disconnect"}

            async def send(message):
                await asyncio.sleep(0)            # a send is a real wait (the middleware's stream)
                got.append(message)

            await main._SSEResponse(body)({**SCOPE_2_3, "method": "POST", "path": "/", "raw_path": b"/",
                                           "headers": []}, receive, send)
            pipeline.release()
            await settle()
            return got, pipeline

        got, pipeline = asyncio.run(scenario())
        self.assertEqual([m for m in got if m.get("body")], [])
        self.assertFalse(pipeline.finished)
        self.assert_refunded()
        self.assertEqual((self.aborted, self.finished), ([True], []))

    def test_no_client_gets_the_whole_first_draft_for_free(self):
        # Leave after every possible number of events: whoever saw the complete
        # first draft was charged, and every run was reconciled exactly once.
        self.setUp()
        whole = self.run_stream(Pipeline(), lambda r: False, "send")
        self.assertEqual(sse_events(whole)[-1]["type"], "done")
        for k in range(1, len(whole)):
            with self.subTest(events_read=k):
                self.setUp()
                got = self.run_stream(Pipeline(), lambda r, k=k: len(r) >= k, "send")
                gen = self.db.query(Generation).one()
                self.assertEqual(self.credits(), 5 - gen.credits_charged)
                self.assertEqual(len(self.finished) + len(self.aborted), 1)
                if text_of(got) == FULL_TEXT:
                    self.assertEqual(gen.credits_charged, 1, f"free first draft after {k} events")


class RequestSessionTest(unittest.TestCase):
    """A run whose client left after the commit point never touches the
    request's session again (2026-10-09). FastAPI 0.142 runs get_db's finally
    once the response has ended, in a worker thread, while that run is still
    saving on the event loop: in one shared Session the teardown's close met
    the save's commit — the request failed, or the save found its transaction
    closed and refunded a build whose whole first draft the client had.

    Driven through the whole app on a file database, with a get_db that is
    the real one plus a hold: its close waits until the run starts saving in
    the request's session (if it ever does), so the two always meet."""

    def setUp(self):
        import tempfile
        from sqlalchemy import event
        self.tmp = tempfile.TemporaryDirectory()
        engine = create_engine(f"sqlite:///{self.tmp.name}/stream.db", connect_args={"check_same_thread": False})
        Base.metadata.create_all(engine)
        self.Session = sessionmaker(bind=engine, autoflush=False)
        db = self.Session()
        user = User(email="session@test.io", password_hash="x", credits=5, generations_used=0,
                    email_verified=True)
        db.add(user)
        db.commit()
        self.user_id = user.id
        conv = Conversation(user_id=user.id, framework="QBCore", tier="standard")
        db.add(conv)
        db.commit()
        self.cid = conv.id
        db.close()
        import threading
        self.torn_down, self.saving = threading.Event(), threading.Event()
        self.late = []  # transactions the request's session began after its response ended

        def began(session, transaction, connection):
            if self.torn_down.is_set():
                self.late.append(threading.current_thread().name)

        def flushed(session, context):
            if self.torn_down.is_set():
                self.saving.set()
                import time
                time.sleep(0.2)  # the save is mid-commit while the teardown closes

        def override_db():
            db = self.Session()
            event.listen(db, "after_begin", began)
            event.listen(db, "after_flush", flushed)
            try:
                yield db
            finally:
                self.torn_down.set()
                self.saving.wait(0.5)
                db.close()

        def current_user(db=Depends(get_db)):
            return db.get(User, self.user_id)

        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = current_user
        from rate_limit import api_limiter, generate_user_limiter, generate_ip_limiter
        for limiter in (api_limiter, generate_user_limiter, generate_ip_limiter):
            limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)
        self.tmp.cleanup()

    def leave_after_commit(self, path, payload):
        """Read the whole first draft, leave, release the checks once the
        request is being torn down. Returns what the app call raised, if anything."""
        pipeline = Pipeline(pause={"checks"})

        async def scenario():
            with mock.patch.object(main, "stream_generate_script", pipeline.events):
                got, call, _ = await asgi_post(main.app, path, payload, lambda r: text_of(r) == FULL_TEXT)
                self.assertEqual(text_of(got), FULL_TEXT)
                for _ in range(1000):
                    if self.torn_down.is_set():
                        break
                    await asyncio.sleep(0.005)
                self.assertTrue(self.torn_down.is_set(), "get_db was never torn down")
                pipeline.release()
                try:
                    await asyncio.wait_for(call, 10)
                    error = None
                except Exception as e:
                    error = e
                await settle()
            self.assertTrue(pipeline.finished)
            return error

        with self.assertLogs("rpforge", "INFO") as logs:
            error = asyncio.run(scenario())
        return error, logs.output

    def assert_charged_once(self, error, logs):
        self.assertIsNone(error)
        self.assertFalse([line for line in logs if "failed" in line], logs)
        self.assertEqual(self.late, [], "the run used the request's session after its response ended")
        db = self.Session()
        try:
            self.assertEqual(db.get(User, self.user_id).credits, 4)
            gen = db.query(Generation).one()
            self.assertEqual(gen.credits_charged, 1)
            self.assertIsNotNone(gen.output)
            return db.query(ChatMessage).order_by(ChatMessage.id).all()
        finally:
            db.close()

    def test_script_stream(self):
        self.assert_charged_once(*self.leave_after_commit(
            "/generate/script/stream", {"description": "a drug lab", "framework": "QBCore", "model": "standard"}))

    def test_chat_build(self):
        # The chat's hooks write the thread's message: they use the run's session too.
        msgs = self.assert_charged_once(*self.leave_after_commit(
            f"/chat/conversations/{self.cid}/message",
            {"action": "build", "text": "a drug lab with three stations", "framework": "QBCore",
             "model": "standard", "expected_credits": 1}))
        self.assertEqual(msgs[-1].kind, "build")


class LeftMidSendTest(unittest.TestCase):
    """A client that leaves while an event is being sent to it (2026-10-10),
    through the whole app. Starlette then cancels the task sending the
    response inside that send and never closes the body: the relay stayed
    suspended at its yield, so its "cancel a run before the commit point"
    never ran, and the run went on to charge a build the client had left
    while it was still being written — unless the garbage collector happened
    to finalise the relay first (disabled here, so it can't rescue the run).
    Every paid stream's response closes its body itself.

    A chat run is the exception since 2026-11-30: it is a job of the server's
    own (generation_jobs), which a client leaving does not end at all — it is
    written, checked and charged once when delivered."""

    PATHS = {
        "/generate/script/stream": ("stream_generate_script",
                                    {"description": "a drug lab", "framework": "QBCore", "model": "standard"}),
        "/convert/stream": ("stream_convert_script",
                            {"code": "local x = 1", "from_framework": "ESX", "to_framework": "QBCore"}),
        "chat build": ("stream_generate_script",
                       {"action": "build", "text": "a drug lab with three stations", "framework": "QBCore",
                        "model": "standard", "expected_credits": 1}),
    }

    def setUp(self):
        import gc
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        engine = create_engine(f"sqlite:///{self.tmp.name}/left.db", connect_args={"check_same_thread": False})
        Base.metadata.create_all(engine)
        self.Session = sessionmaker(bind=engine, autoflush=False)
        db = self.Session()
        user = User(email="left@test.io", password_hash="x", credits=5, generations_used=0, email_verified=True)
        db.add(user)
        db.commit()
        self.user_id = user.id
        conv = Conversation(user_id=user.id, framework="QBCore", tier="standard")
        db.add(conv)
        db.commit()
        self.cid = conv.id
        db.close()

        def override_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        def current_user(db=Depends(get_db)):
            return db.get(User, self.user_id)

        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = current_user
        from rate_limit import api_limiter, generate_user_limiter, generate_ip_limiter
        for limiter in (api_limiter, generate_user_limiter, generate_ip_limiter):
            limiter.reset()
        self.gc_was_enabled = gc.isenabled()
        gc.disable()

    def tearDown(self):
        import gc
        if self.gc_was_enabled:
            gc.enable()
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)
        self.tmp.cleanup()

    def leave_mid_send(self, name):
        stream, payload = self.PATHS[name]
        path = f"/chat/conversations/{self.cid}/message" if name == "chat build" else name
        # More events at once than the middleware layers in front of the
        # response take in while the client isn't reading: the response's
        # task is in the middle of a send when Starlette cancels it.
        pipeline = Pipeline(pause={"writing"}, burst=12)

        async def scenario():
            with mock.patch.object(main, stream, pipeline.events):
                got, call, release = await asgi_post(main.app, path, payload, lambda r: text_of(r) != "",
                                                     how="send")
                for _ in range(200):          # Starlette notices the client left
                    if pipeline.cancelled:
                        break
                    await asyncio.sleep(0)
                pipeline.release()            # a run nobody stopped writes on, to its commit point
                for _ in range(200):
                    await asyncio.sleep(0)
                release()
                await asyncio.wait_for(call, 10)
                await settle()
            return got

        got = asyncio.run(scenario())
        self.assertNotEqual(text_of(got), FULL_TEXT)
        return pipeline

    def test_leaving_while_an_event_is_sent_cancels_the_run_and_refunds(self):
        for name in self.PATHS:
            if name == "chat build":
                continue
            with self.subTest(name):
                self.tearDown()
                self.setUp()
                pipeline = self.leave_mid_send(name)
                self.assertTrue(pipeline.cancelled, "the model call went on after the client left")
                self.assertFalse(pipeline.finished)
                db = self.Session()
                try:
                    self.assertEqual(db.get(User, self.user_id).credits, 5)
                    gen = db.query(Generation).one()
                    self.assertEqual((gen.credits_charged, gen.output), (0, None))
                finally:
                    db.close()

    def test_a_chat_build_left_while_an_event_is_sent_is_still_delivered(self):
        pipeline = self.leave_mid_send("chat build")
        self.assertFalse(pipeline.cancelled)
        self.assertTrue(pipeline.finished)
        db = self.Session()
        try:
            self.assertEqual(db.get(User, self.user_id).credits, 4)      # charged once, for a delivered build
            gen = db.query(Generation).one()
            self.assertEqual(gen.credits_charged, 1)
            self.assertIsNotNone(gen.output)
            last = db.query(ChatMessage).order_by(ChatMessage.id.desc()).first()
            self.assertEqual((last.kind, last.generation_id), ("build", gen.id))
        finally:
            db.close()


class CommitMarkerTest(unittest.TestCase):
    """Every paid stream marks its commit point right after the model's first
    attempt has streamed, before its checks and correction retry."""

    @staticmethod
    async def first_attempt(*args, **kwargs):
        yield "chunk", "=== fxmanifest.lua ===\n"
        yield "file_start", {"name": "fxmanifest.lua", "index": 1, "total": None}
        yield "chunk", "fx_version 'cerulean'\n"
        yield "final", {"raw": "RAW", "truncated": False, "usage": {"output_tokens": 5}}

    def kinds(self, stream, finish_name):
        """The events `stream` yields when its checks (`finish_name`) fail."""
        seen = []

        async def checks_fail(*args, **kwargs):
            seen.append("checks")
            raise ai_generator.UnusableOutputError("failed validation", usage={}, model="m")

        async def run():
            async for kind, _ in stream():
                seen.append(kind)

        with mock.patch.object(ai_generator, "_claude_stream", self.first_attempt), \
             mock.patch.object(ai_generator, finish_name, checks_fail):
            with self.assertRaises(ai_generator.UnusableOutputError):
                asyncio.run(run())
        return seen

    def test_every_paid_stream_marks_the_commit_point_before_its_checks(self):
        files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'"},
                 {"name": "client.lua", "content": "print(1)"}]
        multi = "=== fxmanifest.lua ===\nfx_version 'cerulean'\n=== client.lua ===\nprint(1)\n"
        streams = {
            "build": (lambda: ai_generator.stream_generate_script("drug lab", "QBCore"), "_finish_script"),
            "update": (lambda: ai_generator.stream_edit_script(files, "drug lab", "QBCore"), "_finish_script"),
            "convert one file": (lambda: ai_generator.stream_convert_script("print(1)", "ESX", "QBCore"),
                                 "_finish_convert_single"),
            "convert a resource": (lambda: ai_generator.stream_convert_script(multi, "ESX", "QBCore"),
                                   "_finish_convert_multi"),
            "fix": (lambda: ai_generator.stream_fix_script(
                files, "SCRIPT ERROR: @client.lua:1", "", "QBCore", model="claude-sonnet-5-5", tier="standard",
                credits=1), "_finish_fix"),
        }
        for name, (stream, finish_name) in streams.items():
            with self.subTest(stream=name):
                self.assertEqual(self.kinds(stream, finish_name),
                                 ["chunk", "file_start", "chunk", "committed", "checks"])


class KeepAliveTest(unittest.TestCase):
    """A proxy ends a response that stays silent too long. A run with nothing
    to send yet keeps the connection open with SSE comments, which the page's
    reader skips, and they stop with the run."""

    def relay(self, events, seconds=0.01):
        db = mock.Mock()

        async def run():
            got = []
            with mock.patch.object(main, "_SSE_KEEP_ALIVE_SECONDS", seconds), \
                 mock.patch.object(main, "_save_generation", return_value=mock.Mock(id=1, model="m", credits_charged=1)):
                async for item in main._sse_response(events, db, 1, "ui_edit", {}, 1):
                    got.append(item)
            await asyncio.sleep(seconds * 3)
            return got, [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]

        return asyncio.run(run())

    def test_a_silent_run_keeps_the_connection_open_and_the_ticking_stops_with_it(self):
        async def silent():
            await asyncio.sleep(0.05)
            yield "committed", None
            yield "done", {"files": []}

        got, left = self.relay(silent())
        self.assertIn(main._SSE_KEEP_ALIVE, got)
        self.assertEqual(left, [])
        self.assertIn('"type": "done"', got[-1])

    def test_a_keep_alive_is_a_comment_no_reader_takes_for_an_event(self):
        self.assertTrue(main._SSE_KEEP_ALIVE.startswith(":"))
        self.assertTrue(main._SSE_KEEP_ALIVE.endswith("\n\n"))


# /admin/costs and /admin/profit price generations.token_usage. A run that
# failed or lost its client used to record none of what its Claude calls had
# cost: no result, an unexpected error, a call cut short, a client gone before
# the commit point — every one of them was €0 of Anthropic spend.

STANDARD = "claude-sonnet-5-5"
RESOURCE = ["=== fxmanifest.lua ===\n", "fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n",
            "=== client.lua ===\n", "print('hi')\n"]
NO_MANIFEST = ["=== client.lua ===\n", "print('hi')\n"]


def doubled(usage):
    return {k: 2 * v for k, v in usage.items()}


def plus(a, b):
    return {k: a[k] + b[k] for k in a}


class SpendRecordedTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        user = User(email="spend@test.io", password_hash="x", credits=5, generations_used=0,
                    email_verified=True)
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id
        self.aborted = []

    def run_stream(self, client, events, until=None, how="cancel", pause=None):
        """Hold a Standard credit and stream `events()` against `client` — to the
        end, or leaving once `until(received)` holds (stream_client.leave)."""
        async def scenario():
            user = self.db.get(User, self.user_id)
            trial = main._reserve_credits(self.db, user, 1, tier="standard")
            body = main._sse_response(events(), self.db, self.user_id, "script", {}, 1, fallback_model=STANDARD,
                                      on_abort=lambda: self.aborted.append(True), trial=trial)
            if until is None:
                got = [item async for item in body]
            else:
                got = await leave(body, until, how)
                pause.set()
            await settle()
            return got
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
            return asyncio.run(scenario())

    def recorded(self):
        """The run's one Generation row (refunded) and the usage it recorded."""
        gen = self.db.query(Generation).one()
        user = self.db.get(User, self.user_id)
        self.db.refresh(user)
        self.assertEqual((user.credits, gen.credits_charged), (5, 0))
        return json.loads(gen.token_usage) if gen.token_usage else None

    @staticmethod
    def build():
        return ai_generator.stream_generate_script("drug lab", "QBCore", model=STANDARD)

    def test_a_stream_that_ends_without_a_result_records_its_calls(self):
        async def no_result():
            async for kind, payload in ai_generator._claude_stream([{"role": "user", "content": "x"}],
                                                                   model=STANDARD):
                if kind != "final":
                    yield kind, payload
        events = parse_sse("".join(self.run_stream(FakeAnthropic(FakeMessageStream(RESOURCE)), no_result)))
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(self.recorded(), FINAL_USAGE)

    def test_an_unexpected_error_after_the_retry_records_both_calls(self):
        real_verify = ai_generator.verify_pipeline.verify
        runs = []

        async def verify(*args, **kwargs):
            runs.append(1)
            if len(runs) == 2:
                raise RuntimeError("verifier bug")
            return await real_verify(*args, **kwargs)

        client = FakeAnthropic(FakeMessageStream(NO_MANIFEST), FakeMessageStream(RESOURCE))
        with mock.patch.object(ai_generator.verify_pipeline, "verify", verify):
            self.run_stream(client, self.build)
        self.assertEqual(len(runs), 2)
        self.assertEqual(self.recorded(), doubled(FINAL_USAGE))

    def test_a_call_cut_short_records_what_the_api_reported_and_what_it_had_written(self):
        # The API reports a call's output count with its last event only. One
        # that never got there had its output priced at nothing; it is
        # estimated from what was streamed, and the usage says how much of it.
        client = FakeAnthropic(FakeMessageStream(RESOURCE, error=RuntimeError("overloaded mid-stream")))
        self.run_stream(client, self.build)
        usage = self.recorded()
        self.assertEqual(usage, cut_short(RESOURCE))
        self.assertEqual(usage["estimated_output_tokens"], -(-len(RESOURCE[0] + RESOURCE[1]) // 3))
        self.assertEqual(usage["output_tokens"], START_USAGE["output_tokens"] + usage["estimated_output_tokens"])

    def test_a_finished_call_is_exact_and_carries_no_estimate(self):
        client = FakeAnthropic(FakeMessageStream(RESOURCE))
        events = parse_sse("".join(self.run_stream(client, self.build)))
        self.assertEqual(events[-1]["type"], "done")
        usage = json.loads(self.db.query(Generation).one().token_usage)
        self.assertEqual(usage, FINAL_USAGE)
        self.assertNotIn("estimated_output_tokens", usage)

    def test_a_call_whose_last_event_arrived_is_never_estimated_on_top(self):
        # Cancelled between the API's last event and our reading of the final
        # message: the snapshot already holds the real output count.
        stream = FakeMessageStream(RESOURCE)
        stream.current_message_snapshot = mock.Mock(
            usage=mock.Mock(**FINAL_USAGE), stop_reason="end_turn",
            content=[mock.Mock(type="text", text="x" * 9000, thinking=None)])
        self.assertEqual(ai_generator._Call(stream).usage(), FINAL_USAGE)

    def test_nothing_is_estimated_before_the_call_wrote_anything(self):
        self.assertEqual(ai_generator._Call(FakeMessageStream(RESOURCE)).usage(), START_USAGE)
        self.assertEqual(ai_generator._Call(mock.Mock(spec=[])).usage(), {})   # not even message_start

    def test_a_retry_cut_short_is_counted_in_the_refused_build(self):
        client = FakeAnthropic(FakeMessageStream(NO_MANIFEST),
                               FakeMessageStream(RESOURCE, error=RuntimeError("overloaded mid-stream")))
        self.run_stream(client, self.build)
        self.assertEqual(self.recorded(), plus(FINAL_USAGE, START_USAGE))

    def test_leaving_before_the_commit_point_records_what_was_spent(self):
        for how in ("send", "cancel"):
            with self.subTest(how=how):
                self.setUp()
                pause = asyncio.Event()
                client = FakeAnthropic(FakeMessageStream(RESOURCE, pause=pause))
                self.run_stream(client, self.build, until=lambda r: text_of(r) != "", how=how, pause=pause)
                self.assertEqual(self.aborted, [True])
                self.assertEqual(self.recorded(), cut_short(RESOURCE))

    def test_a_build_left_before_the_commit_point_is_priced_with_the_output_it_streamed(self):
        # Security review 2026-11-18, finding 3: a client can read nearly a
        # whole first draft and leave before the commit point — refunded, and
        # until now recorded with message_start's input tokens only, so the
        # draft's output cost nothing on the abuse guard's budgets, in
        # /admin/costs or in /admin/profit. Thinking is output too.
        import abuse_guard
        import admin_metrics
        from model_tiers import PRICING, usage_cost_usd
        draft = ["=== fxmanifest.lua ===\n", "local x = 1\n" * 5000, "=== client.lua ===\n", "print('hi')\n"]
        thinking = "weighing the request " * 400
        pause = asyncio.Event()
        client = FakeAnthropic(FakeMessageStream(draft, pause=pause, thinking=thinking))
        self.run_stream(client, self.build, until=lambda r: text_of(r) != "", pause=pause)
        usage = self.recorded()
        estimate = -(-(len(thinking) + len(draft[0]) + len(draft[1])) // 3)
        self.assertEqual(usage, cut_short(draft, thinking))
        self.assertEqual(usage["estimated_output_tokens"], estimate)
        self.assertGreater(estimate, 20_000)

        gen = self.db.query(Generation).one()
        self.assertTrue(gen.failure.startswith("cancelled"))
        priced = usage_cost_usd(STANDARD, usage)
        unseen = usage_cost_usd(STANDARD, START_USAGE)   # what the row was priced at before
        self.assertAlmostEqual(priced - unseen, estimate * PRICING[STANDARD]["output"] / 1_000_000, places=9)

        # The guard's budgets for the account move by that price.
        sp = abuse_guard.spend(self.db, self.user_id, abuse_guard.utcnow())
        self.assertAlmostEqual(sp.free_eur, priced * abuse_guard.USD_TO_EUR, places=9)
        self.assertAlmostEqual(sp.refunded_eur, priced * abuse_guard.USD_TO_EUR, places=9)
        self.assertEqual(sp.cancel_count, 1)
        self.assertGreater(sp.free_eur - unseen * abuse_guard.USD_TO_EUR, 0.15,
                           "the draft's output is most of what the run cost")

        # And so do the admin's cost table and overview.
        row, = admin_metrics.cost_table([(gen.id, gen.type, gen.model, usage, 0, True, 0)], 0.36)
        self.assertAlmostEqual(row["usd_cost"], priced, places=4)
        self.assertEqual(row["output_tokens"], usage["output_tokens"])
        fact, = main._generation_facts(self.db, gen.created_at)
        out = admin_metrics.overview([], [fact], [], abuse_guard.utcnow(), days=1)
        self.assertAlmostEqual(out["periods"][0]["api_cost_eur"], priced * admin_metrics.USD_TO_EUR, places=3)

    def test_a_run_stopped_at_the_run_ceiling_records_what_was_spent(self):
        # main.RUN_MAX_SECONDS stops a run that goes on too long: its model
        # call is cut short like one whose client left, and was billed too.
        pause = asyncio.Event()
        client = FakeAnthropic(FakeMessageStream(RESOURCE, pause=pause))

        def slow_build():
            asyncio.get_running_loop().call_later(1.0, pause.set)   # the model writes on, a second later
            return self.build()

        with mock.patch.object(main, "RUN_MAX_SECONDS", 0.05), self.assertLogs("rpforge", "INFO") as logs:
            events = parse_sse("".join(self.run_stream(client, slow_build)))
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(self.recorded(), cut_short(RESOURCE))
        self.assertEqual(self.aborted, [], "a failure the user is told about, not a cancelled run")
        billed = [line for line in logs.output if "generation.billed" in line]
        self.assertEqual(len(billed), 1)
        self.assertIn("stop_reason=interrupted", billed[0])
        self.assertTrue(self.db.query(Generation).one().failure.startswith("timeout: "))

    def test_the_billing_line_names_each_calls_stop_reason_and_the_cache_writes(self):
        client = FakeAnthropic(FakeMessageStream(NO_MANIFEST),
                               FakeMessageStream(RESOURCE, error=RuntimeError("overloaded mid-stream")))
        with self.assertLogs("rpforge", "INFO") as logs:
            self.run_stream(client, self.build)
        billed = [line for line in logs.output if "generation.billed" in line]
        self.assertEqual(len(billed), 1)
        self.assertIn("stop_reason=end_turn,interrupted", billed[0])
        self.assertIn("cache_write=10000", billed[0])


def _sse_bytes(event: dict) -> bytes:
    return f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode()


class SdkSnapshotTest(unittest.TestCase):
    """The estimate reads the SDK's own running record of a call — its
    current_message_snapshot, which grows with every text and thinking delta.
    This drives the real `anthropic` client over a transport that answers
    from memory (no network), so an SDK that stops keeping that record fails
    here, not silently in production."""

    THINKING = "the user wants a shop; " * 30
    TEXT = ["=== fxmanifest.lua ===\n", "fx_version 'cerulean'\n", "game 'gta5'\n"]
    START = {"input_tokens": 1200, "output_tokens": 1, "cache_read_input_tokens": 30000,
             "cache_creation_input_tokens": 5000}

    def events(self, finish):
        message = {"id": "msg_1", "type": "message", "role": "assistant", "model": STANDARD, "content": [],
                   "stop_reason": None, "stop_sequence": None, "usage": self.START}
        yield {"type": "message_start", "message": message}
        yield {"type": "content_block_start", "index": 0,
               "content_block": {"type": "thinking", "thinking": "", "signature": ""}}
        yield {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": self.THINKING}}
        yield {"type": "content_block_stop", "index": 0}
        yield {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}}
        for text in self.TEXT:
            yield {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": text}}
        if finish:
            yield {"type": "content_block_stop", "index": 1}
            yield {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                   "usage": {"output_tokens": 6000}}
            yield {"type": "message_stop"}

    def client(self, finish):
        import anthropic
        import httpx2 as httpx   # the SDK's own HTTP library
        test = self

        class Body(httpx.AsyncByteStream):
            async def __aiter__(self):
                for event in test.events(finish):
                    yield _sse_bytes(event)
                    await asyncio.sleep(0)
                if not finish:
                    await asyncio.Event().wait()   # the model is still writing

        def answer(request):
            test.assertEqual(request.url.path, "/v1/messages")
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=Body())

        return anthropic.AsyncAnthropic(api_key="sk-ant-test", max_retries=0,
                                        http_client=httpx.AsyncClient(transport=httpx.MockTransport(answer)))

    def run_call(self, finish, read):
        """One call through `read(spend, written)` — a coroutine that returns
        when it has what it needs, the call then being cancelled if it is
        still running. Returns the Spend."""
        async def scenario():
            spend = ai_generator.track_spend()
            task = asyncio.ensure_future(read())
            for _ in range(2000):
                if task.done() or self.written(spend) >= len("".join(self.TEXT)):
                    break
                await asyncio.sleep(0.001)
            if not finish:
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            return spend

        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=self.client(finish)):
            return asyncio.run(scenario())

    @staticmethod
    def written(spend):
        try:
            blocks = spend.calls[0].stream.current_message_snapshot.content
        except (IndexError, AssertionError, AttributeError):
            return 0
        return sum(len(getattr(b, "text", "") or "") for b in blocks)

    async def streamed(self):
        async for _ in ai_generator._claude_stream([{"role": "user", "content": "a shop"}], model=STANDARD):
            pass

    async def completed(self):
        await ai_generator._claude_complete([{"role": "user", "content": "a shop"}], model=STANDARD)

    def test_a_cancelled_stream_is_estimated_from_its_text_and_its_thinking(self):
        for read in (self.streamed, self.completed):   # the build's stream, and a call nobody reads delta by delta
            with self.subTest(read=read.__name__):
                spend = self.run_call(False, read)
                estimate = -(-(len(self.THINKING) + len("".join(self.TEXT))) // 3)
                self.assertEqual(spend.usage(), {**self.START, "output_tokens": 1 + estimate,
                                                 "estimated_output_tokens": estimate})
                self.assertEqual(spend.stop_reason(), "interrupted")

    def test_a_call_that_ended_is_what_the_api_counted(self):
        spend = self.run_call(True, self.streamed)
        self.assertEqual(spend.usage(), {**self.START, "output_tokens": 6000})
        self.assertEqual(spend.stop_reason(), "end_turn")


class FailureRecordedTest(unittest.TestCase):
    """generations.failure (2026-10-28): why a run delivered nothing, as
    "<category>: <reason>". Admin → Generations had shown "Failed" alone for a
    refused build, a crash and a closed tab, so nobody could tell why Qbox and
    Standalone builds had failed."""

    def setUp(self):
        self.db = make_session()
        user = User(email="failure@test.io", password_hash="x", credits=5, generations_used=0,
                    email_verified=True)
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id

    def run_stream(self, events):
        async def scenario():
            user = self.db.get(User, self.user_id)
            trial = main._reserve_credits(self.db, user, 1, tier="standard")
            body = main._sse_response(events, self.db, self.user_id, "script", {}, 1,
                                      fallback_model="claude-sonnet-5-5", trial=trial)
            return [event async for event in body]
        asyncio.run(scenario())
        return self.db.query(Generation).one()

    def failing(self, error):
        async def events():
            yield "chunk", "=== fxmanifest.lua ===\n"
            yield "committed", None
            raise error
        return events()

    def test_each_outcome_records_why(self):
        incomplete = ai_generator.UnusableOutputError(
            "the generated resource is incomplete — server.lua ends mid-construct (unbalanced braces). "
            "A script that cannot run is not charged")
        cases = {
            "truncated": (ai_generator.UnusableOutputError(
                "the model reached its output token limit before completing the resource. "
                "No automatic retry was made"), "truncated: the model reached its output token limit"),
            "incomplete": (incomplete, "incomplete: the generated resource is incomplete — server.lua"),
            "lua": (ai_generator.UnusableOutputError(
                "the generated code failed validation after the correction attempt — server.lua line 3: "
                "Lua 5.4 compile error: 'end' expected"), "lua_compile: the generated code failed validation"),
            "validation": (ai_generator.UnusableOutputError(
                "the generated code failed validation after the correction attempt — client.lua: use X."),
                "validation: the generated code failed validation"),
            "refusal": (ai_generator.UnusableOutputError(
                "the model declined to write this. Describe what you need differently and try again"),
                "refusal: the model declined"),
            "crash": (RuntimeError("overloaded"), "error:RuntimeError: overloaded"),
        }
        for name, (error, start) in cases.items():
            with self.subTest(name):
                self.setUp()
                gen = self.run_stream(self.failing(error))
                self.assertIsNone(gen.output)
                self.assertTrue(gen.failure.startswith(start), gen.failure)

    def test_a_category_the_error_names_wins(self):
        error = ai_generator.UnusableOutputError("the fix could not be applied or still fails the checks — x")
        error.category = "fix_not_applied"
        self.assertEqual(self.run_stream(self.failing(error)).failure,
                         "fix_not_applied: the fix could not be applied or still fails the checks — x")

    def test_a_stream_with_no_result_says_so(self):
        async def events():
            yield "chunk", "x"
        self.assertEqual(self.run_stream(events()).failure, "no_result: the stream ended without a result")

    def test_a_delivered_run_records_none(self):
        gen = self.run_stream(fake_stream_script_ok("a hud", "QBCore", model="claude-sonnet-5-5"))
        self.assertIsNotNone(gen.output)
        self.assertIsNone(gen.failure)

    def test_a_long_reason_is_capped(self):
        gen = self.run_stream(self.failing(ai_generator.UnusableOutputError("x" * 5000)))
        self.assertEqual(len(gen.failure), main.FAILURE_MAX_CHARS)

    def test_a_run_left_before_its_code_was_written_says_cancelled(self):
        for how in ("send", "cancel"):
            with self.subTest(how=how):
                self.setUp()

                async def scenario():
                    pipeline = Pipeline(pause={"writing"})
                    user = self.db.get(User, self.user_id)
                    trial = main._reserve_credits(self.db, user, 1, tier="standard")
                    body = main._sse_response(pipeline.events(), self.db, self.user_id, "script", {}, 1,
                                              fallback_model=pipeline.model, trial=trial)
                    await leave(body, lambda r: text_of(r) != "", how)
                    pipeline.release()
                    await settle()
                asyncio.run(scenario())
                gen = self.db.query(Generation).one()
                self.assertTrue(gen.failure.startswith("cancelled: "), gen.failure)


class FailureMigrationTest(unittest.TestCase):
    def test_an_old_generations_table_gets_the_column(self):
        from sqlalchemy import inspect, text
        import models
        engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE generations (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, "
                              "type VARCHAR NOT NULL, input_params TEXT NOT NULL, output TEXT)"))
            conn.execute(text("INSERT INTO generations (user_id, type, input_params) VALUES (1, 'script', '{}')"))
        models._migrate_generation_failure(engine)
        models._migrate_generation_failure(engine)  # safe to re-run
        self.assertIn("failure", [c["name"] for c in inspect(engine).get_columns("generations")])
        with engine.connect() as conn:
            self.assertIsNone(conn.execute(text("SELECT failure FROM generations")).scalar())


if __name__ == "__main__":
    unittest.main(verbosity=2)
