"""Tests for SSE live-streaming endpoints (2026-08-07).

Covers:
  - /generate/script/stream and /convert/stream forward chunk/file_start events
  - Same credit rules as the non-streaming endpoints: tier price charged once on
    a usable 'done' result, nothing on a mid-stream failure
  - Credit gate still blocks BEFORE the stream opens (402, no SSE body)
  - convert/stream's file_start events carry the known total for multi-file input
  - The non-streaming endpoints are unaffected (still work exactly as before)

Run directly:  python3 tests/test_streaming.py
"""
import json
import os
import sys
import unittest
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
            # Mirrors models.get_db's real finally: db.close() — the streaming
            # endpoints resume writing AFTER this closes (StreamingResponse
            # iterates its body after the endpoint function returns), so a test
            # override that skips the close would miss any bug in how the SSE
            # tail re-attaches its DB objects post-close.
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
