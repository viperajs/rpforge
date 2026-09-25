# ScriptForge Chat Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the ScriptForge form page and the Prompt Builder page with one saved, streaming chat at `/scriptforge` where typing produces a free plan and explicit buttons build or convert at today's prices.

**Architecture:** Two new tables (`conversations`, `chat_messages`) with DB helpers in `backend/chat_store.py`; chat endpoints in `main.py` reuse the existing credit hold (`_reserve_credits`) and SSE charge path (`_sse_response`, gaining an `on_finish` hook that persists the assistant message). `ai_generator.py` gains a streaming planner and a streaming "edit an existing resource" generator. The React page is split into `components/chat/*` plus a `lib/chat.ts` client.

**Tech Stack:** FastAPI + SQLAlchemy (SQLite/Postgres), Anthropic SDK (`AsyncAnthropic`), unittest + FastAPI `TestClient`; React 18 + TypeScript + Vite + Tailwind, highlight.js, JSZip.

**Spec:** `docs/superpowers/specs/2026-09-25-scriptforge-chat-design.md` (read the "Amendments" section — it overrides the body where they differ).

## Global Constraints

- Charging invariant is unchanged: build/convert debit at the gate via `_reserve_credits` and are charged only on usable, complete output via `_save_generation`; every failure or disconnect releases the hold. No new charging code path.
- Plan messages cost 0 credits and are recorded as `Generation.type == "chat_plan"`; cap = `PLAN_DAILY_LIMIT` env (default 20) per user per rolling 24h, counted from the DB.
- Tier prices come only from `model_tiers.TIERS` (Standard 1, Advanced 4, RPForge 2.0 8). Convert tiering = Standard for single-file, Advanced for ≥2 `=== file ===` blocks.
- A user can only read/modify their own conversations; any other id → 404.
- New tables are created by `Base.metadata.create_all` — no `_migrate_*` function.
- All user-visible frontend copy goes through `useT()` with both EN and BG entries in `src/lib/i18n.tsx`.
- Model output stays English; the UI is responsive to 375px and keeps `#root { overflow-x: clip }` behaviour (no horizontal scroll).
- Old endpoints (`/generate/script*`, `/generate/expand-prompt`, `/generate/convert*`) must keep working.
- Backend tests run as `cd backend && python3 tests/<file>.py`; frontend has no unit-test runner — `cd frontend-react && npm run build` (tsc + vite) is the frontend gate.
- Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Work happens on branch `feature/scriptforge-chat`.

## File Structure

| File | Responsibility |
|---|---|
| `backend/models.py` (modify) | `Conversation`, `ChatMessage` tables |
| `backend/chat_store.py` (create) | Pure-ish DB helpers: ownership lookup, message add/list, latest plan/files, plan-cap count, serialization, titles |
| `backend/ai_generator.py` (modify) | `stream_expand_script_prompt`, revision-aware `expand_script_prompt`, `stream_edit_script`, shared `_stream_script` |
| `backend/main.py` (modify) | `_sse_response(on_finish=…)`, `/chat/*` endpoints |
| `backend/tests/test_chat.py` (create) | All chat backend tests |
| `backend/tests/manual_run_fake_chat_server.py` (create) | Local server with faked AI for browser walkthroughs (skipped by the `test_*.py` loop) |
| `frontend-react/src/lib/chat.ts` (create) | Types, REST + SSE client, `groupByDay`, `zipToBlocks`, `countFileBlocks` |
| `frontend-react/src/components/chat/FilesCard.tsx` (create) | File tabs, highlighted code, copy/download/zip, Deploy |
| `frontend-react/src/components/chat/MessageList.tsx` (create) | User bubbles, plans + Build button, errors, live streaming row, autoscroll |
| `frontend-react/src/components/chat/Composer.tsx` (create) | Input, attach zip / paste code, framework + model selects, send/convert |
| `frontend-react/src/components/chat/ChatSidebar.tsx` (create) | New chat, grouped list, rename, two-click delete, mobile drawer |
| `frontend-react/src/pages/ScriptForge.tsx` (replace) | Page orchestration: auth, tiers, active conversation, run(), modals |
| `frontend-react/src/index.css` (modify) | `.chat-*` classes |
| `frontend-react/src/lib/i18n.tsx` (modify) | `chat.*` EN/BG keys |
| `App.tsx`, `Navbar.tsx`, `Layout.tsx`, `Footer.tsx`, `Home.tsx`, `Dashboard.tsx`, `Pricing.tsx`, `lib/seo.ts` (modify) | `/generator` → redirect, single nav entry, no footer on chat, links, `chat_plan` label |
| `pages/Generator.tsx`, `lib/generation.tsx` (delete) | Replaced by the chat |

---

### Task 1: Chat tables and `chat_store` helpers

**Files:**
- Modify: `backend/models.py` (add two classes after `class Generation`, ~line 143)
- Create: `backend/chat_store.py`
- Test: `backend/tests/test_chat.py` (create)

**Interfaces:**
- Consumes: `models.Generation`, `models.Base`
- Produces:
  - `models.Conversation(id, user_id, title, framework, tier, created_at, updated_at)`
  - `models.ChatMessage(id, conversation_id, role, kind, content, generation_id, created_at)`
  - `chat_store.DEFAULT_TITLE: str = "New chat"`, `chat_store.TITLE_MAX_LEN: int = 60`
  - `chat_store.conversation_title(text: str) -> str`
  - `chat_store.plan_daily_limit() -> int`
  - `chat_store.plans_used_today(db, user_id: int, now: datetime | None = None) -> int`
  - `chat_store.get_owned_conversation(db, user_id: int, conversation_id: int) -> Conversation | None`
  - `chat_store.messages_for(db, conversation_id: int) -> list[ChatMessage]`
  - `chat_store.add_message(db, conversation_id: int, role: str, kind: str, content: str, generation_id: int | None = None) -> ChatMessage`
  - `chat_store.first_user_text(msgs) -> str | None`, `chat_store.latest_plan(msgs) -> str | None`
  - `chat_store.latest_files(db, msgs) -> list[dict] | None`
  - `chat_store.serialize_message(db, m) -> dict`, `chat_store.serialize_conversation(c) -> dict`

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_chat.py`:

```python
"""Tests for the ScriptForge chat (2026-09-26).

Covers chat_store helpers, the streaming planner/edit generators, the
_sse_response on_finish hook, and the /chat/* endpoints. Anthropic is always
faked — nothing here spends money.

Run directly:  python3 tests/test_chat.py
"""
import asyncio
import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User, Generation, Conversation, ChatMessage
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

    def test_latest_files_reads_last_build_or_convert(self):
        c = self._conv()
        old = self._gen([{"name": "old.lua", "language": "lua", "content": "1"}])
        new = self._gen([{"name": "new.lua", "language": "lua", "content": "2"}])
        chat_store.add_message(self.db, c.id, "assistant", "build", "", generation_id=old.id)
        chat_store.add_message(self.db, c.id, "assistant", "convert", "", generation_id=new.id)
        chat_store.add_message(self.db, c.id, "assistant", "error", "boom")
        files = chat_store.latest_files(self.db, chat_store.messages_for(self.db, c.id))
        self.assertEqual(files[0]["name"], "new.lua")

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
        d = chat_store.serialize_message(self.db, m)
        self.assertEqual(d["kind"], "build")
        self.assertEqual(d["generation_id"], g.id)
        self.assertEqual(d["files"][0]["name"], "client.lua")
        self.assertEqual(d["title"], "Drug lab")
        self.assertEqual(d["credits_charged"], 4)
        self.assertTrue(d["created_at"].endswith("Z"))

    def test_serialize_plain_message_has_no_files(self):
        c = self._conv()
        m = chat_store.add_message(self.db, c.id, "user", "text", "hi")
        d = chat_store.serialize_message(self.db, m)
        self.assertNotIn("files", d)
        self.assertEqual(d["content"], "hi")

    def test_serialize_conversation(self):
        c = self._conv()
        d = chat_store.serialize_conversation(c)
        self.assertEqual(set(d), {"id", "title", "framework", "tier", "updated_at"})


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python3 tests/test_chat.py`
Expected: `ImportError: cannot import name 'Conversation' from 'models'`

- [ ] **Step 3: Add the tables**

In `backend/models.py`, directly after the `Generation` class (after its `created_at` line), add:

```python
class Conversation(Base):
    """ScriptForge chat thread (2026-09-26). Brand-new table — created by
    create_all, no migration. `framework`/`tier` remember the composer's last
    selection so reopening a chat restores it."""
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    title = Column(String, nullable=False, default="New chat")
    framework = Column(String, nullable=False, default="QBCore")
    tier = Column(String, nullable=False, default="standard")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


class ChatMessage(Base):
    """One message in a Conversation. `kind` is text|plan|build|convert|error.
    Build/convert messages point at their `generations` row (which holds the
    files and the billing record) instead of duplicating the output here."""
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, nullable=False, index=True)
    role = Column(String, nullable=False)          # user | assistant
    kind = Column(String, nullable=False)          # text | plan | build | convert | error
    content = Column(Text, nullable=False, default="")
    generation_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
```

- [ ] **Step 4: Create `backend/chat_store.py`**

```python
"""ScriptForge chat persistence helpers (2026-09-26).

Everything the /chat/* endpoints need from the database, kept out of main.py so
it is unit-testable on its own. No model calls, no credit logic — charging stays
in main._reserve_credits/_save_generation.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from models import ChatMessage, Conversation, Generation

DEFAULT_TITLE = "New chat"
TITLE_MAX_LEN = 60
_DEFAULT_PLAN_DAILY_LIMIT = 20
PLAN_GENERATION_TYPE = "chat_plan"


def conversation_title(text: str) -> str:
    """Sidebar title from the first message: whitespace collapsed, cut at a word
    boundary to TITLE_MAX_LEN with an ellipsis."""
    one_line = " ".join((text or "").split())
    if not one_line:
        return DEFAULT_TITLE
    if len(one_line) <= TITLE_MAX_LEN:
        return one_line
    cut = one_line[:TITLE_MAX_LEN].rsplit(" ", 1)[0] or one_line[:TITLE_MAX_LEN]
    return cut.rstrip() + "…"


def plan_daily_limit() -> int:
    try:
        return max(0, int(os.getenv("PLAN_DAILY_LIMIT", str(_DEFAULT_PLAN_DAILY_LIMIT))))
    except ValueError:
        return _DEFAULT_PLAN_DAILY_LIMIT


def plans_used_today(db: Session, user_id: int, now: Optional[datetime] = None) -> int:
    """Free plan messages in the rolling last 24h. Counted from the generations
    table (not an in-memory limiter) so a server restart cannot reset the cap.
    Failed plans count too — they still cost Anthropic spend."""
    now = now or datetime.utcnow()
    return (
        db.query(Generation)
        .filter(
            Generation.user_id == user_id,
            Generation.type == PLAN_GENERATION_TYPE,
            Generation.created_at >= now - timedelta(hours=24),
        )
        .count()
    )


def get_owned_conversation(db: Session, user_id: int, conversation_id: int) -> Optional[Conversation]:
    return (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == user_id)
        .first()
    )


def messages_for(db: Session, conversation_id: int) -> "list[ChatMessage]":
    return (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.id.asc())
        .all()
    )


def add_message(db: Session, conversation_id: int, role: str, kind: str, content: str,
                generation_id: Optional[int] = None) -> ChatMessage:
    """Append a message and bump the conversation's updated_at. Takes the id, not
    the Conversation object: the SSE tail runs after FastAPI has closed the
    request session, which detaches any object loaded during the request."""
    msg = ChatMessage(conversation_id=conversation_id, role=role, kind=kind,
                      content=content or "", generation_id=generation_id)
    db.add(msg)
    db.query(Conversation).filter(Conversation.id == conversation_id).update(
        {Conversation.updated_at: datetime.utcnow()}, synchronize_session=False)
    db.commit()
    db.refresh(msg)
    return msg


def first_user_text(msgs) -> Optional[str]:
    return next((m.content for m in msgs if m.role == "user"), None)


def latest_plan(msgs) -> Optional[str]:
    return next((m.content for m in reversed(msgs) if m.role == "assistant" and m.kind == "plan"), None)


def _generation(db: Session, generation_id: Optional[int]) -> Optional[Generation]:
    return db.get(Generation, generation_id) if generation_id else None


def _output(gen: Optional[Generation]) -> Optional[dict]:
    if gen is None or not gen.output:
        return None
    try:
        return json.loads(gen.output)
    except ValueError:
        return None


def latest_files(db: Session, msgs) -> "Optional[list[dict]]":
    """Files of the most recent successful build/convert in the thread — the
    resource an "Update script" build edits. None when nothing was built yet."""
    for m in reversed(msgs):
        if m.role == "assistant" and m.kind in ("build", "convert") and m.generation_id:
            out = _output(_generation(db, m.generation_id))
            if out and out.get("files"):
                return out["files"]
    return None


def _iso(dt: Optional[datetime]) -> Optional[str]:
    # Stored as naive UTC; the trailing Z lets the browser place it in local time.
    return dt.isoformat() + "Z" if dt else None


def serialize_message(db: Session, m: ChatMessage) -> dict:
    d = {
        "id": m.id, "role": m.role, "kind": m.kind, "content": m.content or "",
        "generation_id": m.generation_id, "created_at": _iso(m.created_at),
    }
    gen = _generation(db, m.generation_id)
    out = _output(gen)
    if out is not None:
        d["files"] = out.get("files") or []
        d["title"] = out.get("title")
        d["credits_charged"] = gen.credits_charged
    return d


def serialize_conversation(c: Conversation) -> dict:
    return {"id": c.id, "title": c.title, "framework": c.framework, "tier": c.tier,
            "updated_at": _iso(c.updated_at)}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd backend && python3 tests/test_chat.py`
Expected: `OK` (15 tests)

- [ ] **Step 6: Commit**

```bash
git add backend/models.py backend/chat_store.py backend/tests/test_chat.py
git commit -m "feat(chat): conversation tables and chat_store helpers

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Streaming, revision-aware planner

**Files:**
- Modify: `backend/ai_generator.py:140-163` (`expand_script_prompt`)
- Test: `backend/tests/test_chat.py` (append class before `if __name__`)

**Interfaces:**
- Consumes: existing `_prompt_builder_spec()`, `to_english`, `_get_anthropic_client`, `_usage_dict`, `_first_text`, `UnusableOutputError`, `_SCRIPTFORGE_MODEL`
- Produces:
  - `ai_generator.expand_script_prompt(idea, framework, previous_plan=None, revision=None) -> dict` (same result shape as today)
  - `ai_generator.stream_expand_script_prompt(idea, framework, previous_plan=None, revision=None)` — async generator yielding `("chunk", str)` then exactly one `("done", result_dict)`; raises `UnusableOutputError` on empty/truncated output. `result_dict["prompt"]` is the final plan text.

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_chat.py` (above `if __name__ == "__main__":`):

```python
import ai_generator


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
        self.assertTrue(result["prompt"].startswith("PLAN TEXT"))
        self.assertEqual(result["model"], ai_generator._SCRIPTFORGE_MODEL)
        self.assertEqual(result["usage"]["output_tokens"], 20)
        self.assertEqual(captured["model"], ai_generator._SCRIPTFORGE_MODEL)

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
        with self.assertRaises(ai_generator.UnusableOutputError):
            self._run(["PLAN"], stop_reason="max_tokens")

    def test_empty_plan_raises(self):
        with self.assertRaises(ai_generator.UnusableOutputError):
            self._run(["   "])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python3 tests/test_chat.py`
Expected: FAIL/ERROR — `AttributeError: module 'ai_generator' has no attribute 'stream_expand_script_prompt'`

- [ ] **Step 3: Replace `expand_script_prompt` with shared builder + two entry points**

In `backend/ai_generator.py`, replace the whole existing `async def expand_script_prompt(idea: str, framework: str) -> dict:` function (from its `def` line through its `return result`) with:

```python
_PLAN_REVISION_TEMPLATE = (
    "Current ScriptForge prompt:\n\n{previous_plan}\n\n"
    "Revise it with this change from the user: {revision}\n\n"
    "Return the COMPLETE revised prompt, not just the change."
)


def _plan_request(idea: str, framework: str, previous_plan: Optional[str] = None,
                  revision: Optional[str] = None) -> "tuple[dict, dict, str]":
    """Anthropic kwargs for one Prompt Builder call. The resource type is always
    classified from the ORIGINAL idea, so a revision like "add a HUD" can't flip
    an economic script to display-only. A revision appends the current plan plus
    the requested change to the user turn."""
    bg = to_english(idea)
    spec = _prompt_builder_spec()
    resource_type = spec.classify_resource_type(bg["text"])
    user = spec.build_user_message(bg["text"], framework, resource_type)
    if previous_plan and revision:
        user += "\n\n" + _PLAN_REVISION_TEMPLATE.format(
            previous_plan=previous_plan, revision=to_english(revision)["text"])
    kwargs = dict(
        model=_SCRIPTFORGE_MODEL,
        max_tokens=4096,
        system=spec.build_system_prompt(resource_type, framework),
        messages=[{"role": "user", "content": user}],
    )
    return kwargs, bg, resource_type


def _plan_result(raw: str, stop_reason: Optional[str], usage: dict, framework: str,
                 bg: dict, resource_type: str) -> dict:
    spec = _prompt_builder_spec()
    raw = (raw or "").strip()
    if not raw or stop_reason == "max_tokens":
        raise UnusableOutputError("Prompt Builder returned empty or incomplete output",
                                  usage=usage, model=_SCRIPTFORGE_MODEL)
    result = {
        "prompt": spec.ensure_output_format(raw), "framework": framework,
        "idea": bg["text"], "resource_type": spec.TYPE_LABELS.get(resource_type, resource_type),
        "model": _SCRIPTFORGE_MODEL, "usage": usage,
    }
    if bg["translated"]:
        result["original_idea"] = bg["original"]
        result["translated_from"] = "bg"
    return result


async def expand_script_prompt(idea: str, framework: str, previous_plan: Optional[str] = None,
                               revision: Optional[str] = None) -> dict:
    """Expand via the configured Anthropic client; no local Ollama required."""
    kwargs, bg, resource_type = _plan_request(idea, framework, previous_plan, revision)
    response = await _get_anthropic_client().messages.create(**kwargs)
    return _plan_result(_first_text(response), response.stop_reason, _usage_dict(response.usage),
                        framework, bg, resource_type)


async def stream_expand_script_prompt(idea: str, framework: str, previous_plan: Optional[str] = None,
                                      revision: Optional[str] = None):
    """Streaming twin of expand_script_prompt for the chat: yields ('chunk', str)
    as the plan is written, then one ('done', result). The final result's
    `prompt` is the authoritative text (ensure_output_format appends rules the
    streamed chunks don't contain)."""
    kwargs, bg, resource_type = _plan_request(idea, framework, previous_plan, revision)
    buffer = ""
    async with _get_anthropic_client().messages.stream(**kwargs) as stream:
        async for delta in stream.text_stream:
            buffer += delta
            yield "chunk", delta
        resp = await stream.get_final_message()
    yield "done", _plan_result(buffer, resp.stop_reason, _usage_dict(resp.usage),
                               framework, bg, resource_type)
```

- [ ] **Step 4: Run tests to verify they pass (new + existing Prompt Builder suites)**

Run: `cd backend && python3 tests/test_chat.py && python3 tests/test_prompt_builder_spec.py && python3 tests/test_prompt_builder_cloud.py`
Expected: all `OK`

- [ ] **Step 5: Commit**

```bash
git add backend/ai_generator.py backend/tests/test_chat.py
git commit -m "feat(chat): streaming, revision-aware Prompt Builder

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Streaming edit of an existing resource

**Files:**
- Modify: `backend/ai_generator.py` (`stream_generate_script`, ~line 791)
- Test: `backend/tests/test_chat.py` (append class)

**Interfaces:**
- Consumes: `_build_user_prompt`, `_claude_stream`, `_finish_script`, `_generation_framework`
- Produces:
  - `ai_generator.stream_edit_script(files: list[dict], plan: str, framework: str, model: str = _SCRIPTFORGE_MODEL)` — same event contract as `stream_generate_script` (`chunk`/`file_start`… then one `done` with the `_finish_script` result; raises `UnusableOutputError`).
  - `stream_generate_script` keeps its exact signature and behaviour.

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_chat.py`:

```python
class StreamEditScriptTest(unittest.TestCase):
    FILES = [
        {"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'"},
        {"name": "client.lua", "language": "lua", "content": "print('old client')"},
        {"name": "README.md", "language": "markdown", "content": "# auto readme"},
    ]

    def _run(self, agen_factory):
        captured = {}

        async def fake_claude_stream(messages, model=None, total_files=None):
            captured["messages"] = messages
            captured["model"] = model
            yield "chunk", "=== client.lua ===\n"
            yield "file_start", {"name": "client.lua", "index": 1, "total": None}
            yield "final", {"raw": "RAW", "truncated": False, "usage": {"output_tokens": 5}}

        async def fake_finish(messages, raw, truncated, usage, resolved_framework, description, model):
            captured["finish"] = (raw, truncated, resolved_framework, description, model)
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
        self.assertEqual([e[0] for e in events], ["chunk", "file_start", "done"])
        self.assertEqual(events[-1][1]["model"], "claude-opus-4-8")
        self.assertEqual(captured["finish"][3], "Drug lab. Cooldown is 10 minutes.")

    def test_generate_script_still_streams_through_shared_path(self):
        events, captured = self._run(lambda: ai_generator.stream_generate_script(
            "Drug lab with 3 stations", "QBCore", "", model="claude-sonnet-4-6"))
        self.assertIn("Drug lab with 3 stations", captured["messages"][0]["content"])
        self.assertNotIn("Revised specification", captured["messages"][0]["content"])
        self.assertEqual([e[0] for e in events], ["chunk", "file_start", "done"])
        self.assertEqual(captured["finish"][3], "Drug lab with 3 stations")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python3 tests/test_chat.py`
Expected: ERROR — `AttributeError: module 'ai_generator' has no attribute 'stream_edit_script'`

- [ ] **Step 3: Refactor `stream_generate_script` onto a shared helper and add `stream_edit_script`**

In `backend/ai_generator.py`, replace the whole `async def stream_generate_script(...)` function with:

```python
async def _stream_script(messages: list, resolved_framework: str, description: str, model: str):
    """Shared body of the streaming script generators: stream the model call,
    forward chunk/file_start, then run the same parse/validate/completeness gate
    as the non-streaming path and yield one ('done', result)."""
    prompt_context = _generation_framework.set(resolved_framework)
    try:
        raw, truncated, usage = "", False, {}
        async for kind, payload in _claude_stream(messages, model=model):
            if kind == "final":
                raw, truncated, usage = payload["raw"], payload["truncated"], payload["usage"]
            else:
                yield kind, payload
        result = await _finish_script(messages, raw, truncated, usage, resolved_framework, description, model)
        yield "done", result
    finally:
        _generation_framework.reset(prompt_context)


async def stream_generate_script(description: str, framework: str, features: str = "",
                                 model: str = _SCRIPTFORGE_MODEL):
    """Async-generator twin of generate_script for SSE. Yields ('chunk', str) and
    ('file_start', {name, index, total}) as the model writes, then exactly one
    ('done', result) — result has the same shape generate_script returns. Raises
    UnusableOutputError on failure (same rules, nothing streamed as 'chunk' is
    charged for). The validation-retry pass, if the first output fails static
    checks, runs silently via _finish_script — not streamed live."""
    user, resolved_framework = _build_user_prompt(description, framework, features)
    async for event in _stream_script([{"role": "user", "content": user}], resolved_framework, description, model):
        yield event


_EDIT_INSTRUCTIONS = """Here is the current version of this FiveM resource:

{file_blocks}

Update it so it matches the revised specification below. Keep everything the specification does not change. Output EVERY file of the resource in full using the same '=== filename ===' delimiters — no diffs, no "unchanged" placeholders, nothing omitted.

Revised specification:
{spec}"""


async def stream_edit_script(files: "list[dict]", plan: str, framework: str,
                             model: str = _SCRIPTFORGE_MODEL):
    """Chat "Update script": regenerate an existing resource against the latest
    plan, with its current files as context. Same event contract and the same
    validation/completeness gate as stream_generate_script. The auto-generated
    README.md is left out of the context (it is rebuilt after validation)."""
    spec_prompt, resolved_framework = _build_user_prompt(plan, framework, "")
    blocks = "\n\n".join(
        f"=== {f['name']} ===\n{f.get('content', '')}"
        for f in files if f.get("name") != "README.md"
    )
    content = _EDIT_INSTRUCTIONS.format(file_blocks=blocks, spec=spec_prompt)
    async for event in _stream_script([{"role": "user", "content": content}], resolved_framework, plan, model):
        yield event
```

- [ ] **Step 4: Run the chat, streaming and ScriptForge suites**

Run: `cd backend && python3 tests/test_chat.py && python3 tests/test_streaming.py && python3 tests/test_scriptforge_quality.py && python3 tests/test_model_tiers.py`
Expected: all `OK`

- [ ] **Step 5: Commit**

```bash
git add backend/ai_generator.py backend/tests/test_chat.py
git commit -m "feat(chat): stream_edit_script for updating a built resource

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: `on_finish` hook on `_sse_response`

**Files:**
- Modify: `backend/main.py` (`_sse_response`, ~lines 674-745)
- Test: `backend/tests/test_chat.py` (append class)

**Interfaces:**
- Consumes: existing `_sse_response(events, db, user_id, gen_type, input_params, cost, fallback_model=None)`
- Produces: `_sse_response(..., fallback_model=None, on_finish=None)` where `on_finish(gen: Generation | None, error: str | None) -> dict | None` is called exactly once at a handled terminal outcome (not on disconnect); its returned dict is merged into the final `done`/`error` SSE event; exceptions inside it are logged and swallowed.

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_chat.py`:

```python
import main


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
        self.user = make_user(self.db, credits=0)   # the 4-credit hold was already taken
        self.calls = []

    def _run(self, events, on_finish):
        return parse_sse(collect(main._sse_response(events, self.db, self.user.id, "script", {}, 4,
                                                    fallback_model="claude-opus-4-8", on_finish=on_finish)))

    def test_success_calls_hook_with_generation_and_merges_result(self):
        def hook(gen, error):
            self.calls.append((gen.credits_charged, error))
            return {"chat_message": {"id": 7}}
        events = self._run(_ok_events(), hook)
        self.assertEqual(self.calls, [(4, None)])
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(events[-1]["chat_message"], {"id": 7})
        self.assertEqual(self.db.get(User, self.user.id).credits, 0)      # hold kept

    def test_failure_calls_hook_with_error_and_refunds(self):
        def hook(gen, error):
            self.calls.append((gen, error))
            return {"chat_message": {"id": 8}}
        events = self._run(_failing_events(), hook)
        self.assertIsNone(self.calls[0][0])
        self.assertIn("No credit was charged", self.calls[0][1])
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(events[-1]["chat_message"], {"id": 8})
        self.assertEqual(self.db.get(User, self.user.id).credits, 4)      # hold released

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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python3 tests/test_chat.py`
Expected: ERROR — `TypeError: _sse_response() got an unexpected keyword argument 'on_finish'`

- [ ] **Step 3: Add the hook**

In `backend/main.py`:

1. Change the signature line
   `                        fallback_model: Optional[str] = None):`
   (the one belonging to `async def _sse_response`) to
   `                        fallback_model: Optional[str] = None, on_finish=None):`

2. At the end of its docstring (before the closing `"""`), add:

```
    `on_finish(gen, error)` (optional — the ScriptForge chat uses it to persist
    the assistant message) runs once at a handled terminal outcome: the saved
    Generation with error=None on success, or gen=None with the user-facing
    error text on failure. Its returned dict is merged into the final done/error
    event. It is NOT called on a client disconnect (nobody is listening), and an
    exception inside it is logged and never breaks the stream.
```

3. Directly after the line `    reconciled = False  # True once we've recorded a terminal outcome (success OR` and its continuation comment line, add:

```python

    def _finish(gen, error) -> dict:
        if on_finish is None:
            return {}
        try:
            return on_finish(gen, error) or {}
        except Exception:
            logger.exception("%s stream on_finish failed", gen_type)
            return {}
```

4. Replace the four terminal `yield` statements inside the `try`/`except` blocks:

Replace (inside `if result is None:`):
```python
            yield _sse({"type": "error", "message": "AI generation failed. No credit was charged."})
```
with:
```python
            message = "AI generation failed. No credit was charged."
            yield _sse({"type": "error", "message": message, **_finish(None, message)})
```

Replace (inside `else:`):
```python
            yield _sse({"type": "done", "generation_id": gen.id, "result": result,
                        "tier": tier_for_model(gen.model), "credits_charged": gen.credits_charged})
```
with:
```python
            yield _sse({"type": "done", "generation_id": gen.id, "result": result,
                        "tier": tier_for_model(gen.model), "credits_charged": gen.credits_charged,
                        **_finish(gen, None)})
```

Replace (inside `except UnusableOutputError as e:`):
```python
        yield _sse({"type": "error", "message": f"AI generation failed: {e}. No credit was charged."})
```
with:
```python
        message = f"AI generation failed: {e}. No credit was charged."
        yield _sse({"type": "error", "message": message, **_finish(None, message)})
```

Replace (inside `except Exception:`):
```python
        yield _sse({"type": "error", "message": "AI generation failed. No credit was charged."})
```
with:
```python
        message = "AI generation failed. No credit was charged."
        yield _sse({"type": "error", "message": message, **_finish(None, message)})
```

- [ ] **Step 4: Run tests**

Run: `cd backend && python3 tests/test_chat.py && python3 tests/test_streaming.py && python3 tests/test_credits.py`
Expected: all `OK`

- [ ] **Step 5: Commit**

```bash
git add backend/main.py backend/tests/test_chat.py
git commit -m "feat(chat): on_finish hook on the SSE charge path

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Conversation CRUD endpoints

**Files:**
- Modify: `backend/main.py` (imports ~line 20; request models after `class ExpandPromptRequest`; endpoints in a new `# ─── ScriptForge Chat ───` section right before `# ─── User Data ───`)
- Test: `backend/tests/test_chat.py` (append class)

**Interfaces:**
- Consumes: `chat_store.*` (Task 1), `_resolve_tier_or_400`, `get_current_user`, `get_db`
- Produces (HTTP):
  - `GET /chat/conversations` → `list[{id,title,framework,tier,updated_at}]` newest first (max 100)
  - `POST /chat/conversations` body `{framework?: str, model?: str}` → conversation dict
  - `GET /chat/conversations/{id}` → conversation dict + `messages: list[serialized message]`
  - `PATCH /chat/conversations/{id}` body `{title}` → conversation dict
  - `DELETE /chat/conversations/{id}` → `{"deleted": true}` (keeps `generations` rows)
  - Python: `main._owned_conversation_or_404(db, user, conversation_id) -> Conversation`

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_chat.py`:

```python
from fastapi.testclient import TestClient
from models import get_db
from auth import get_current_user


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python3 tests/test_chat.py`
Expected: FAIL — `ConversationCrudTest` requests return 404/405 (routes don't exist)

- [ ] **Step 3: Add imports, request models and endpoints**

In `backend/main.py` imports, change the `from models import (...)` block to include the new tables and add the store import right after it:

```python
from models import (
    User, Generation, StripeEvent, Purchase, AdminAction, LaunchBonus,
    DeployServer, Deployment, Conversation, ChatMessage, get_db, create_tables,
)
import chat_store
```

After `class ExpandPromptRequest(BaseModel):` (and its fields), add:

```python
class ConversationCreateRequest(BaseModel):
    framework: str = Field(default="QBCore", max_length=40)
    model: str = Field(default="standard", max_length=20)   # tier key

class ConversationUpdateRequest(BaseModel):
    title: str = Field(max_length=120)
```

Directly above the `# ─── User Data ───` section comment, add:

```python
# ─── ScriptForge Chat ─────────────────────────────────────────────────────────
#
# The chat page (2026-09-26) replaces the ScriptForge form + Prompt Builder.
# Persistence helpers live in chat_store; charging reuses _reserve_credits and
# _sse_response unchanged. See docs/superpowers/specs/2026-09-25-scriptforge-chat-design.md.

def _owned_conversation_or_404(db: Session, user: User, conversation_id: int) -> Conversation:
    conv = chat_store.get_owned_conversation(db, user.id, conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


@app.get("/chat/conversations", tags=["chat"])
async def chat_list(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    convs = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        .limit(100)
        .all()
    )
    return [chat_store.serialize_conversation(c) for c in convs]


@app.post("/chat/conversations", tags=["chat"])
async def chat_create(req: ConversationCreateRequest, current_user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    tier = _resolve_tier_or_400(req.model)
    conv = Conversation(user_id=current_user.id, framework=req.framework, tier=tier)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return chat_store.serialize_conversation(conv)


@app.get("/chat/conversations/{conversation_id}", tags=["chat"])
async def chat_get(conversation_id: int, current_user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    conv = _owned_conversation_or_404(db, current_user, conversation_id)
    return {
        **chat_store.serialize_conversation(conv),
        "messages": [chat_store.serialize_message(db, m) for m in chat_store.messages_for(db, conv.id)],
    }


@app.patch("/chat/conversations/{conversation_id}", tags=["chat"])
async def chat_rename(conversation_id: int, req: ConversationUpdateRequest,
                      current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = _owned_conversation_or_404(db, current_user, conversation_id)
    title = " ".join(req.title.split())
    if not title:
        raise HTTPException(status_code=400, detail="Title cannot be empty")
    conv.title = title
    db.commit()
    db.refresh(conv)
    return chat_store.serialize_conversation(conv)


@app.delete("/chat/conversations/{conversation_id}", tags=["chat"])
async def chat_delete(conversation_id: int, current_user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    """Deletes the thread only. Its generations rows stay — they are the billing
    record and still appear in Dashboard history and /admin/costs."""
    conv = _owned_conversation_or_404(db, current_user, conversation_id)
    db.query(ChatMessage).filter(ChatMessage.conversation_id == conv.id).delete(synchronize_session=False)
    db.delete(conv)
    db.commit()
    return {"deleted": True}
```

- [ ] **Step 4: Run tests**

Run: `cd backend && python3 tests/test_chat.py`
Expected: `OK`

- [ ] **Step 5: Commit**

```bash
git add backend/main.py backend/tests/test_chat.py
git commit -m "feat(chat): conversation CRUD endpoints

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Message endpoint — plan / build / convert

**Files:**
- Modify: `backend/main.py` (imports from `ai_generator`; request model; endpoint + helpers inside the ScriptForge Chat section)
- Test: `backend/tests/test_chat.py` (append class)

**Interfaces:**
- Consumes: Tasks 1–5; `stream_generate_script`, `stream_convert_script`, `is_multi_file_convert`, `_reserve_credits`, `_save_generation`, `_sse`, `_SSE_HEADERS`, `require_verified`
- Produces: `POST /chat/conversations/{id}/message`, body
  `{action: "plan"|"build"|"convert", text?: str, code?: str, from_framework?: str, framework: str = "QBCore", model: str = "standard"}` → `text/event-stream` of
  `{"type":"chunk","text"}`, `{"type":"file_start",…}`, then one terminal
  `{"type":"done", …, "chat_message": {...}}` or `{"type":"error","message", "chat_message": {...}}`.
  Pre-stream errors are plain HTTP: 400 (bad action / missing plan / missing code / text too short), 402 (credits), 404, 429 `{"error":"plan_limit","message","limit"}`.

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_chat.py`:

```python
async def fake_plan_ok(idea, framework, previous_plan=None, revision=None):
    fake_plan_ok.calls.append({"idea": idea, "previous_plan": previous_plan, "revision": revision})
    yield "chunk", "PLAN "
    yield "done", {"prompt": f"PLAN for {revision or idea}", "model": "claude-sonnet-4-6",
                   "usage": {"output_tokens": 50}}
fake_plan_ok.calls = []


async def fake_plan_fail(idea, framework, previous_plan=None, revision=None):
    yield "chunk", "PL"
    raise ai_generator.UnusableOutputError("Prompt Builder returned empty or incomplete output",
                                           usage={"output_tokens": 4096}, model="claude-sonnet-4-6")


def _script_result(model):
    return {"title": "Drug lab", "framework": "QBCore",
            "files": [{"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'"},
                      {"name": "client.lua", "language": "lua", "content": "print(1)"}],
            "truncated": False, "validated": True, "validation_errors": [],
            "model": model, "usage": {"output_tokens": 300}}


async def fake_build_ok(description, framework, features="", model=None):
    fake_build_ok.calls.append(description)
    yield "chunk", "=== fxmanifest.lua ===\n"
    yield "file_start", {"name": "fxmanifest.lua", "index": 1, "total": None}
    yield "done", _script_result(model)
fake_build_ok.calls = []


async def fake_build_fail(description, framework, features="", model=None):
    yield "chunk", "=== fxmanifest.lua ===\n"
    raise ai_generator.UnusableOutputError("the model reached its output token limit",
                                           usage={"output_tokens": 32000}, model=model)


async def fake_edit_ok(files, plan, framework, model=None):
    fake_edit_ok.calls.append({"files": files, "plan": plan})
    yield "done", _script_result(model)
fake_edit_ok.calls = []


async def fake_convert_ok(code, from_framework, to_framework, model=None):
    yield "chunk", "=== server.lua ===\n"
    yield "done", {"title": "conv", "from_framework": from_framework, "to_framework": to_framework,
                   "files": [{"name": "server.lua", "language": "lua", "content": "print(2)"}],
                   "truncated": False, "validated": True, "validation_errors": [],
                   "model": model, "usage": {"output_tokens": 100}}


class ChatMessageEndpointTest(ChatApiBase):
    def setUp(self):
        super().setUp()
        fake_plan_ok.calls.clear()
        fake_build_ok.calls.clear()
        fake_edit_ok.calls.clear()
        self.conv = self.create()
        self.cid = self.conv["id"]

    def send(self, **body):
        return self.client.post(f"/chat/conversations/{self.cid}/message", json=body)

    def events(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        return parse_sse([r.text])

    def seed_plan(self, text="PLAN v1"):
        chat_store.add_message(self.db, self.cid, "user", "text", "drug lab")
        chat_store.add_message(self.db, self.cid, "assistant", "plan", text)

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

    # ── build ───────────────────────────────────────────────────────────────
    def test_build_without_plan_is_400(self):
        self.assertEqual(self.send(action="build", model="advanced").status_code, 400)
        self.assertEqual(self.reload_user().credits, 5)

    def test_build_charges_tier_and_persists_files(self):
        self.seed_plan("PLAN v1")
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            ev = self.events(self.send(action="build", model="advanced"))
        self.assertEqual(fake_build_ok.calls, ["PLAN v1"])
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual(ev[-1]["credits_charged"], 4)
        self.assertEqual(ev[-1]["chat_message"]["kind"], "build")
        self.assertEqual(ev[-1]["chat_message"]["files"][1]["name"], "client.lua")
        self.assertEqual(self.reload_user().credits, 1)
        self.assertEqual(self.db.get(Conversation, self.cid).tier, "advanced")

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
            ev = self.events(self.send(action="build", model="advanced"))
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

    def test_convert_multi_file_charges_advanced(self):
        code = "=== client.lua ===\nprint(1)\n\n=== server.lua ===\nprint(2)"
        with mock.patch.object(main, "stream_convert_script", fake_convert_ok):
            self.events(self.send(action="convert", code=code, from_framework="ESX", framework="Qbox"))
        self.assertEqual(self.reload_user().credits, 1)

    def test_convert_requires_code_and_source_framework(self):
        self.assertEqual(self.send(action="convert", code="", from_framework="ESX").status_code, 400)
        self.assertEqual(self.send(action="convert", code="x", from_framework="").status_code, 400)
        self.assertEqual(self.send(action="convert", code="x", from_framework="ESX",
                                   framework="ESX").status_code, 400)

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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python3 tests/test_chat.py`
Expected: FAIL — `ChatMessageEndpointTest` gets 404/405 and `AttributeError: <module 'main'> does not have the attribute 'stream_expand_script_prompt'`

- [ ] **Step 3: Implement**

In `backend/main.py`, extend the `from ai_generator import (...)` block so its second line reads:

```python
    stream_generate_script, stream_convert_script, stream_edit_script, stream_expand_script_prompt,
```

After `class ConversationUpdateRequest` add:

```python
class ChatSendRequest(BaseModel):
    action: str = Field(max_length=10)                              # plan | build | convert
    text: Optional[str] = Field(default="", max_length=6000)
    code: Optional[str] = Field(default="", max_length=250000)      # convert only (paste or unzipped)
    from_framework: Optional[str] = Field(default="", max_length=40)  # convert only
    framework: str = Field(default="QBCore", max_length=40)         # target framework
    model: str = Field(default="standard", max_length=20)           # tier key
```

At the end of the ScriptForge Chat section (after `chat_delete`), add:

```python
def _chat_on_finish(db: Session, conversation_id: int, kind: str):
    """on_finish hook for _sse_response: persist the assistant's build/convert
    result (or the failure text) and hand the serialized message to the client."""
    def _finish(gen, error):
        if error is None:
            msg = chat_store.add_message(db, conversation_id, "assistant", kind, "", generation_id=gen.id)
        else:
            msg = chat_store.add_message(db, conversation_id, "assistant", "error", error)
        return {"chat_message": chat_store.serialize_message(db, msg)}
    return _finish


async def _chat_plan_sse(events, db: Session, user_id: int, conversation_id: int, input_params: dict):
    """SSE body for a free plan message. Same shape as _sse_response but no
    credit hold: the plan is recorded as a 0-credit `chat_plan` generation (so
    its Sonnet spend shows in /admin/costs and it counts toward the daily cap)."""
    try:
        result = None
        async for kind, payload in events:
            if kind == "chunk":
                yield _sse({"type": "chunk", "text": payload})
            elif kind == "done":
                result = payload
        if not result or not (result.get("prompt") or "").strip():
            raise UnusableOutputError("the planner returned an empty plan")
        user = db.get(User, user_id)
        _save_generation(db, user, chat_store.PLAN_GENERATION_TYPE, input_params, result,
                         credits_cost=0, model=result.get("model"), usage=result.get("usage"))
        msg = chat_store.add_message(db, conversation_id, "assistant", "plan", result["prompt"])
        yield _sse({"type": "done", "chat_message": chat_store.serialize_message(db, msg)})
    except Exception as e:
        if isinstance(e, UnusableOutputError):
            text = f"Planning failed: {e}. Plans are free — nothing was charged."
        else:
            logger.exception("chat plan failed")
            text = "Planning failed. Plans are free — nothing was charged. Please try again."
        user = db.get(User, user_id)
        _save_generation(db, user, chat_store.PLAN_GENERATION_TYPE, input_params, None, credits_cost=0,
                         model=getattr(e, "model", None), usage=getattr(e, "usage", None))
        msg = chat_store.add_message(db, conversation_id, "assistant", "error", text)
        yield _sse({"type": "error", "message": text, "chat_message": chat_store.serialize_message(db, msg)})


def _set_title_if_new(conv: Conversation, text: str) -> None:
    if conv.title == chat_store.DEFAULT_TITLE:
        conv.title = chat_store.conversation_title(text)


def _chat_plan(db: Session, user: User, conv: Conversation, msgs: list, req: ChatSendRequest):
    text = (req.text or "").strip()
    if len(text) < 3:
        raise HTTPException(status_code=400, detail="Describe your idea in a few words first")
    limit = chat_store.plan_daily_limit()
    if chat_store.plans_used_today(db, user.id) >= limit:
        raise HTTPException(status_code=429, detail={
            "error": "plan_limit",
            "message": (f"You've used today's {limit} free plan messages. Building and converting "
                        "still work — free plans unlock again within 24 hours."),
            "limit": limit,
        })
    previous = chat_store.latest_plan(msgs)
    idea = chat_store.first_user_text(msgs) or text
    _set_title_if_new(conv, text)
    chat_store.add_message(db, conv.id, "user", "text", text)
    events = stream_expand_script_prompt(idea, req.framework, previous_plan=previous,
                                         revision=text if previous else None)
    input_params = {"conversation_id": conv.id, "framework": req.framework, "text": text}
    return StreamingResponse(_chat_plan_sse(events, db, user.id, conv.id, input_params),
                             media_type="text/event-stream", headers=_SSE_HEADERS)


def _chat_build(db: Session, user: User, conv: Conversation, msgs: list, req: ChatSendRequest, tier: str):
    plan = chat_store.latest_plan(msgs)
    if not plan:
        raise HTTPException(status_code=400, detail="Describe your script first — the plan is what gets built.")
    model = tier_model(tier)
    cost = tier_credits(tier)
    _reserve_credits(db, user, cost)
    prior = chat_store.latest_files(db, msgs)
    if prior:
        events = stream_edit_script(prior, plan, req.framework, model=model)
    else:
        events = stream_generate_script(plan, req.framework, "", model=model)
    input_params = {"conversation_id": conv.id, "framework": req.framework, "model": tier,
                    "description": plan, "edit": bool(prior)}
    return StreamingResponse(
        _sse_response(events, db, user.id, "script", input_params, cost, fallback_model=model,
                      on_finish=_chat_on_finish(db, conv.id, "build")),
        media_type="text/event-stream", headers=_SSE_HEADERS,
    )


def _chat_convert(db: Session, user: User, conv: Conversation, req: ChatSendRequest):
    code = (req.code or "").strip()
    source = (req.from_framework or "").strip()
    if not code:
        raise HTTPException(status_code=400, detail="Paste or attach the code to convert.")
    if not source:
        raise HTTPException(status_code=400, detail="Pick the framework the code is written for.")
    if source == req.framework:
        raise HTTPException(status_code=400, detail="Pick a different target framework.")
    tier = "advanced" if is_multi_file_convert(code) else "standard"
    model = tier_model(tier)
    cost = tier_credits(tier)
    _reserve_credits(db, user, cost)
    label = (req.text or "").strip() or f"Convert {source} → {req.framework}"
    _set_title_if_new(conv, label)
    chat_store.add_message(db, conv.id, "user", "text", label)
    events = stream_convert_script(code, source, req.framework, model=model)
    input_params = {"conversation_id": conv.id, "from_framework": source,
                    "to_framework": req.framework, "chars": len(code)}
    return StreamingResponse(
        _sse_response(events, db, user.id, "convert", input_params, cost, fallback_model=model,
                      on_finish=_chat_on_finish(db, conv.id, "convert")),
        media_type="text/event-stream", headers=_SSE_HEADERS,
    )


@app.post("/chat/conversations/{conversation_id}/message", tags=["chat"])
async def chat_send(conversation_id: int, req: ChatSendRequest,
                    current_user: User = Depends(require_verified), db: Session = Depends(get_db)):
    """One chat turn. The client's explicit `action` decides what happens — and
    therefore what it costs: plan (free, daily-capped), build (tier price) or
    convert (Standard single-file / Advanced whole-resource). Charging reuses
    _reserve_credits + _sse_response, so failures are never charged."""
    conv = _owned_conversation_or_404(db, current_user, conversation_id)
    if req.action not in ("plan", "build", "convert"):
        raise HTTPException(status_code=400, detail="action must be 'plan', 'build' or 'convert'")
    tier = _resolve_tier_or_400(req.model)
    conv.framework = req.framework
    conv.tier = tier
    msgs = chat_store.messages_for(db, conv.id)
    if req.action == "plan":
        return _chat_plan(db, current_user, conv, msgs, req)
    if req.action == "build":
        return _chat_build(db, current_user, conv, msgs, req, tier)
    return _chat_convert(db, current_user, conv, req)
```

- [ ] **Step 4: Run the full backend suite**

Run: `cd backend && for t in tests/test_*.py; do echo "== $t"; python3 "$t" 2>&1 | tail -1; done`
Expected: `test_chat.py` → `OK`; every other suite shows the same result it showed before this task (at planning time `test_focused_prompt.py` already failed with `ModuleNotFoundError: No module named 'ai_generator'`, and `test_prompt_builder_cloud.py` / `test_verification_resend.py` printed nothing — re-check those three against `git stash` if in doubt; do not "fix" them in this task).

- [ ] **Step 5: Commit**

```bash
git add backend/main.py backend/tests/test_chat.py
git commit -m "feat(chat): plan/build/convert message endpoint

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Frontend chat client, i18n keys and chat styles

**Files:**
- Create: `frontend-react/src/lib/chat.ts`
- Modify: `frontend-react/src/lib/i18n.tsx` (EN block after `'sf.model.standard.issue'`, BG block after its BG twin)
- Modify: `frontend-react/src/index.css` (append at end of file)

**Interfaces:**
- Consumes: `apiFetch`, `streamSSE`, `SSEEvent` from `lib/api.ts`; `JSZip`
- Produces (TypeScript):
  - `type ChatAction = 'plan' | 'build' | 'convert'`
  - `interface ChatFile { name: string; language: string; content: string }`
  - `interface ChatMessage { id: number; role: 'user' | 'assistant'; kind: 'text' | 'plan' | 'build' | 'convert' | 'error'; content: string; generation_id: number | null; created_at: string; files?: ChatFile[]; title?: string | null; credits_charged?: number }`
  - `interface ConversationSummary { id: number; title: string; framework: string; tier: string; updated_at: string }`
  - `interface ConversationDetail extends ConversationSummary { messages: ChatMessage[] }`
  - `interface SendBody { action: ChatAction; text?: string; code?: string; from_framework?: string; framework: string; model: string }`
  - `interface StreamState { kind: ChatAction; text: string; files: string[] }`
  - `listConversations()`, `createConversation(framework, model)`, `getConversation(id)`, `renameConversation(id, title)`, `deleteConversation(id)`, `sendMessage(id, body): AsyncGenerator<SSEEvent>`
  - `groupByDay(convs, now?) → { key: 'today' | 'yesterday' | 'earlier'; items: ConversationSummary[] }[]`
  - `zipToBlocks(file: File) → Promise<{ code: string; count: number }>`, `countFileBlocks(text: string): number`
  - `localMessage(role, kind, content): ChatMessage`
  - i18n keys `chat.*` (listed below); CSS classes `.chat-*` (listed below)

- [ ] **Step 1: Create `frontend-react/src/lib/chat.ts`**

```ts
import JSZip from 'jszip';
import { apiFetch, streamSSE, type SSEEvent } from './api';

/** ScriptForge chat client (2026-09-26). The server is the source of truth for
 * every thread; the page reloads a conversation after each stream ends. */

export type ChatAction = 'plan' | 'build' | 'convert';

export interface ChatFile { name: string; language: string; content: string }

export interface ChatMessage {
  id: number;
  role: 'user' | 'assistant';
  kind: 'text' | 'plan' | 'build' | 'convert' | 'error';
  content: string;
  generation_id: number | null;
  created_at: string;
  files?: ChatFile[];
  title?: string | null;
  credits_charged?: number;
}

export interface ConversationSummary {
  id: number;
  title: string;
  framework: string;
  tier: string;
  updated_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  messages: ChatMessage[];
}

export interface SendBody {
  action: ChatAction;
  text?: string;
  code?: string;
  from_framework?: string;
  framework: string;
  model: string;
}

/** What the page shows while a stream is open. */
export interface StreamState {
  kind: ChatAction;
  text: string;
  files: string[];
}

export const listConversations = () => apiFetch<ConversationSummary[]>('/chat/conversations');

export const createConversation = (framework: string, model: string) =>
  apiFetch<ConversationSummary>('/chat/conversations', {
    method: 'POST',
    body: JSON.stringify({ framework, model }),
  });

export const getConversation = (id: number) => apiFetch<ConversationDetail>(`/chat/conversations/${id}`);

export const renameConversation = (id: number, title: string) =>
  apiFetch<ConversationSummary>(`/chat/conversations/${id}`, {
    method: 'PATCH',
    body: JSON.stringify({ title }),
  });

export const deleteConversation = (id: number) =>
  apiFetch<{ deleted: boolean }>(`/chat/conversations/${id}`, { method: 'DELETE' });

export function sendMessage(id: number, body: SendBody): AsyncGenerator<SSEEvent> {
  return streamSSE(`/chat/conversations/${id}/message`, body);
}

export type DayGroup = 'today' | 'yesterday' | 'earlier';

export function groupByDay(
  convs: ConversationSummary[],
  now: Date = new Date(),
): { key: DayGroup; items: ConversationSummary[] }[] {
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const startYesterday = startToday - 86_400_000;
  const buckets: Record<DayGroup, ConversationSummary[]> = { today: [], yesterday: [], earlier: [] };
  for (const c of convs) {
    const ts = new Date(c.updated_at).getTime();
    buckets[ts >= startToday ? 'today' : ts >= startYesterday ? 'yesterday' : 'earlier'].push(c);
  }
  return (['today', 'yesterday', 'earlier'] as DayGroup[])
    .filter((k) => buckets[k].length > 0)
    .map((k) => ({ key: k, items: buckets[k] }));
}

// Same whitelist as backend zip_extract.ALLOWED_EXTENSIONS. The zip is unpacked
// here and sent as '=== filename ===' text through the normal convert stream —
// the server never receives the archive itself.
const ZIP_ALLOWED_EXT = new Set(['lua', 'html', 'css', 'js', 'json', 'md', 'sql', 'cfg']);

export async function zipToBlocks(file: File): Promise<{ code: string; count: number }> {
  const zip = await JSZip.loadAsync(file);
  const entries = Object.values(zip.files).filter((f) => {
    if (f.dir || f.name.startsWith('__MACOSX/')) return false;
    const ext = (f.name.split('.').pop() || '').toLowerCase();
    return ZIP_ALLOWED_EXT.has(ext);
  });
  const blocks: string[] = [];
  for (const f of entries) blocks.push(`=== ${f.name} ===\n${await f.async('string')}`);
  return { code: blocks.join('\n\n'), count: blocks.length };
}

// Mirrors ai_generator._FILE_BLOCK_RE closely enough for a price preview; the
// backend decides the real tier.
const FILE_HEADER_RE = /^(?:--|<!--|\/\*|\/\/)?\s*===\s*[^\n=]+\s*===/gm;

export function countFileBlocks(text: string): number {
  return (text.match(FILE_HEADER_RE) || []).length;
}

/** A message that exists only in the browser (optimistic user text, or an
 * error the server never saw). Negative ids never collide with real ones. */
export function localMessage(role: ChatMessage['role'], kind: ChatMessage['kind'], content: string): ChatMessage {
  return { id: -Date.now() - Math.floor(Math.random() * 1000), role, kind, content, generation_id: null,
    created_at: new Date().toISOString() };
}
```

- [ ] **Step 2: Add i18n keys**

In `frontend-react/src/lib/i18n.tsx`, in the EN dictionary directly after the line starting `  'sf.model.standard.issue':`, add:

```ts
  // ── ScriptForge chat
  'chat.new': 'New chat',
  'chat.today': 'Today',
  'chat.yesterday': 'Yesterday',
  'chat.earlier': 'Earlier',
  'chat.rename': 'Rename',
  'chat.delete': 'Delete',
  'chat.confirmDelete': 'Delete?',
  'chat.sidebar.open': 'Chats',
  'chat.empty.title': 'What are we building?',
  'chat.empty.body': 'Describe a FiveM script. You get a free plan first, then build it when it looks right.',
  'chat.example.1': 'Drug lab with 3 stations and police alerts',
  'chat.example.2': 'Mechanic job with an NUI repair menu',
  'chat.example.3': 'Bank heist with a hacking minigame',
  'chat.example.4': 'Player-owned shops with stock management',
  'chat.placeholder': 'Describe your script or ask for a change…',
  'chat.placeholderCode': 'Optional note about the conversion…',
  'chat.send': 'Send',
  'chat.attachZip': 'Upload .zip',
  'chat.pasteCode': 'Paste code',
  'chat.pastedCode': 'Pasted code',
  'chat.removeCode': 'Remove code',
  'chat.filesAttached': 'files attached',
  'chat.from': 'From',
  'chat.framework': 'Framework',
  'chat.model': 'Model',
  'chat.convertTo': 'Convert to',
  'chat.build': 'Build script',
  'chat.rebuild': 'Update script',
  'chat.planning': 'Planning…',
  'chat.building': 'Building your script…',
  'chat.converting': 'Converting…',
  'chat.writingFile': 'Writing',
  'chat.stayOnPage': 'Keep this page open until it finishes — leaving cancels it and nothing is charged.',
  'chat.planFree': 'Plans are free. You only pay when you build or convert.',
  'chat.connectionLost': 'Connection lost — no credits were charged.',
  'chat.signIn.title': 'Sign in to start building',
  'chat.signIn.body': 'ScriptForge chats are saved to your account.',
  'chat.signIn.cta': 'Sign in',
  'chat.copy': 'Copy',
  'chat.copied': 'Copied!',
  'chat.download': 'Download',
  'chat.downloadZip': 'Download .zip',
  'chat.filesTitle': 'Your resource',
  'chat.noCodeFiles': 'No supported code files found in that zip.',
```

In the BG dictionary directly after the BG `  'sf.model.standard.issue':` line, add:

```ts
  // ── ScriptForge чат
  'chat.new': 'Нов чат',
  'chat.today': 'Днес',
  'chat.yesterday': 'Вчера',
  'chat.earlier': 'По-рано',
  'chat.rename': 'Преименувай',
  'chat.delete': 'Изтрий',
  'chat.confirmDelete': 'Изтриване?',
  'chat.sidebar.open': 'Чатове',
  'chat.empty.title': 'Какво ще създаваме?',
  'chat.empty.body': 'Опиши FiveM скрипт. Първо получаваш безплатен план, после го създаваш, когато изглежда добре.',
  'chat.example.1': 'Лаборатория за дрога с 3 станции и полицейски сигнал',
  'chat.example.2': 'Работа за механик с NUI меню за ремонт',
  'chat.example.3': 'Банков обир с мини игра за хакване',
  'chat.example.4': 'Магазини на играчи с управление на наличности',
  'chat.placeholder': 'Опиши скрипта си или поискай промяна…',
  'chat.placeholderCode': 'Бележка към конвертирането (по желание)…',
  'chat.send': 'Изпрати',
  'chat.attachZip': 'Качи .zip',
  'chat.pasteCode': 'Постави код',
  'chat.pastedCode': 'Поставен код',
  'chat.removeCode': 'Премахни кода',
  'chat.filesAttached': 'прикачени файла',
  'chat.from': 'От',
  'chat.framework': 'Framework',
  'chat.model': 'Модел',
  'chat.convertTo': 'Конвертирай към',
  'chat.build': 'Създай скрипта',
  'chat.rebuild': 'Обнови скрипта',
  'chat.planning': 'Планиране…',
  'chat.building': 'Създавам скрипта…',
  'chat.converting': 'Конвертирам…',
  'chat.writingFile': 'Пиша',
  'chat.stayOnPage': 'Остави страницата отворена до края — ако излезеш, се отказва и нищо не се таксува.',
  'chat.planFree': 'Плановете са безплатни. Плащаш само когато създаваш или конвертираш.',
  'chat.connectionLost': 'Връзката прекъсна — не са таксувани кредити.',
  'chat.signIn.title': 'Влез, за да започнеш',
  'chat.signIn.body': 'Чатовете в ScriptForge се пазят в профила ти.',
  'chat.signIn.cta': 'Вход',
  'chat.copy': 'Копирай',
  'chat.copied': 'Копирано!',
  'chat.download': 'Изтегли',
  'chat.downloadZip': 'Изтегли .zip',
  'chat.filesTitle': 'Твоят ресурс',
  'chat.noCodeFiles': 'В този zip няма поддържани файлове с код.',
```

- [ ] **Step 3: Append chat styles to `frontend-react/src/index.css`**

```css
/* ── ScriptForge chat (2026-09-26) ─────────────────────────────────────────
   Calmer take on the brand: dark surfaces, few borders, orange only on
   actions. Project 2 (site redesign) reuses these tokens. */
.chat-shell { display: grid; grid-template-columns: 272px minmax(0, 1fr); height: calc(100dvh - 64px); }
.chat-sidebar { display: flex; flex-direction: column; min-height: 0; padding: 16px 12px; background: #0a0a0f; border-right: 1px solid rgba(255, 255, 255, 0.06); }
.chat-group-label { padding: 0 8px 6px; font-size: 0.7rem; letter-spacing: 0.06em; text-transform: uppercase; color: #6b7280; }
.chat-conv { display: flex; align-items: center; gap: 2px; border-radius: 10px; }
.chat-conv:hover, .chat-conv.is-active { background: rgba(255, 255, 255, 0.05); }
.chat-conv-title { flex: 1; min-width: 0; padding: 8px; text-align: left; font-size: 0.85rem; color: #d1d5db; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chat-conv-actions { display: flex; opacity: 0; transition: opacity 0.15s; }
.chat-conv:hover .chat-conv-actions, .chat-conv.is-active .chat-conv-actions, .chat-conv:focus-within .chat-conv-actions { opacity: 1; }
.chat-rename { width: 100%; padding: 6px 8px; border-radius: 8px; background: #111118; border: 1px solid rgba(249, 115, 22, 0.5); font-size: 0.85rem; color: #fff; }
.chat-main { display: flex; flex-direction: column; min-width: 0; min-height: 0; }
.chat-topbar { padding: 8px 16px 0; }
.chat-scroll { flex: 1; min-height: 0; overflow-y: auto; }
.chat-messages { display: flex; flex-direction: column; gap: 22px; max-width: 760px; margin: 0 auto; padding: 24px 16px 32px; }
.chat-row { display: flex; }
.chat-row-user { justify-content: flex-end; }
.chat-bubble-user { max-width: 80%; padding: 10px 14px; border-radius: 16px 16px 4px 16px; background: #1a1a22; color: #e5e7eb; font-size: 0.925rem; white-space: pre-wrap; overflow-wrap: anywhere; }
.chat-assistant { min-width: 0; flex: 1; color: #d1d5db; font-size: 0.925rem; line-height: 1.65; }
.chat-plan { white-space: pre-wrap; overflow-wrap: anywhere; }
.chat-status { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; font-size: 0.8rem; color: #9ca3af; }
.chat-dot { width: 8px; height: 8px; border-radius: 9999px; background: #f97316; animation: chat-pulse 1.2s ease-in-out infinite; }
@keyframes chat-pulse { 0%, 100% { opacity: 0.35; } 50% { opacity: 1; } }
@media (prefers-reduced-motion: reduce) { .chat-dot { animation: none; } }
.chat-live-tail { margin-top: 8px; max-height: 180px; overflow: hidden; font-family: 'JetBrains Mono', 'Fira Code', monospace; font-size: 0.72rem; color: #6b7280; white-space: pre-wrap; -webkit-mask-image: linear-gradient(to bottom, transparent, #000 40%); mask-image: linear-gradient(to bottom, transparent, #000 40%); }
.chat-file-progress { display: flex; flex-direction: column; gap: 4px; font-size: 0.8rem; color: #9ca3af; }
.chat-error { display: flex; align-items: flex-start; gap: 8px; padding: 10px 14px; border-radius: 12px; border: 1px solid rgba(239, 68, 68, 0.3); background: rgba(239, 68, 68, 0.08); color: #fca5a5; font-size: 0.875rem; }
.chat-files { overflow: hidden; border-radius: 14px; border: 1px solid rgba(255, 255, 255, 0.08); background: #0d0d13; }
.chat-files-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; padding: 10px 12px; border-bottom: 1px solid rgba(255, 255, 255, 0.06); }
.chat-files-title { display: flex; align-items: center; gap: 6px; min-width: 0; font-size: 0.875rem; font-weight: 600; color: #f3f4f6; }
.chat-files-tabs { display: flex; gap: 2px; overflow-x: auto; padding: 6px 8px 0; }
.chat-file-tab { flex-shrink: 0; padding: 6px 10px; border-radius: 8px 8px 0 0; font-family: monospace; font-size: 0.75rem; color: #9ca3af; }
.chat-file-tab.is-active { background: #111827; color: #fdba74; }
.chat-code-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 6px 12px; background: #0f172a; }
.chat-code pre { max-height: 480px; overflow: auto; background: #111827; }
.chat-icon-btn { display: inline-flex; align-items: center; gap: 4px; padding: 4px 8px; border-radius: 8px; font-size: 0.75rem; color: #9ca3af; }
.chat-icon-btn:hover { color: #fff; background: rgba(255, 255, 255, 0.06); }
.chat-icon-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.chat-composer-wrap { padding: 0 16px 16px; }
.chat-composer { max-width: 760px; margin: 0 auto; padding: 10px 12px; border-radius: 18px; border: 1px solid rgba(255, 255, 255, 0.1); background: #101017; }
.chat-composer:focus-within { border-color: rgba(249, 115, 22, 0.45); }
.chat-input { width: 100%; max-height: 240px; padding: 6px 4px; resize: none; outline: none; background: transparent; color: #f3f4f6; font-size: 0.95rem; line-height: 1.5; }
.chat-paste { width: 100%; margin-bottom: 8px; padding: 8px; resize: vertical; border-radius: 10px; border: 1px solid rgba(255, 255, 255, 0.08); background: #0a0a0f; font-family: monospace; font-size: 0.75rem; color: #e5e7eb; }
.chat-attachment { display: flex; align-items: center; gap: 8px; min-width: 0; margin-bottom: 8px; padding: 6px 10px; border-radius: 10px; background: rgba(255, 255, 255, 0.04); font-size: 0.8rem; color: #d1d5db; }
.chat-composer-bar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; margin-top: 6px; }
.chat-select-label { display: inline-flex; align-items: center; gap: 6px; font-size: 0.75rem; color: #6b7280; }
.chat-select { padding: 4px 6px; border-radius: 8px; border: 1px solid rgba(255, 255, 255, 0.08); background: #16161e; font-size: 0.75rem; color: #e5e7eb; }
.chat-warning { margin-top: 8px; font-size: 0.75rem; color: #fcd34d; }
.chat-hint { margin-top: 6px; font-size: 0.7rem; color: #6b7280; }
.chat-empty { max-width: 760px; margin: 0 auto; padding: 12vh 16px 24px; text-align: center; }
.chat-empty-title { font-size: 1.75rem; font-weight: 700; color: #fff; }
.chat-empty-body { margin-top: 8px; color: #9ca3af; }
.chat-examples { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; margin-top: 28px; text-align: left; }
.chat-example { padding: 12px 14px; border-radius: 12px; border: 1px solid rgba(255, 255, 255, 0.08); background: #0d0d13; font-size: 0.85rem; color: #d1d5db; }
.chat-example:hover { border-color: rgba(249, 115, 22, 0.4); color: #fff; }
.chat-scrim { position: fixed; inset: 0; z-index: 55; background: rgba(0, 0, 0, 0.55); }
@media (max-width: 767px) {
  .chat-shell { grid-template-columns: minmax(0, 1fr); }
  .chat-sidebar { position: fixed; top: 0; bottom: 0; left: 0; z-index: 60; width: 280px; transform: translateX(-100%); transition: transform 0.2s ease; }
  .chat-sidebar.is-open { transform: none; }
  .chat-examples { grid-template-columns: minmax(0, 1fr); }
  .chat-bubble-user { max-width: 90%; }
}
```

- [ ] **Step 4: Type-check and build**

Run: `cd frontend-react && npm run build`
Expected: `✓ built in …` with no TypeScript errors (the chunk-size warning already exists and is fine).

- [ ] **Step 5: Commit**

```bash
git add frontend-react/src/lib/chat.ts frontend-react/src/lib/i18n.tsx frontend-react/src/index.css
git commit -m "feat(chat): frontend client, i18n keys and chat styles

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Chat components

**Files:**
- Create: `frontend-react/src/components/chat/FilesCard.tsx`
- Create: `frontend-react/src/components/chat/MessageList.tsx`
- Create: `frontend-react/src/components/chat/Composer.tsx`
- Create: `frontend-react/src/components/chat/ChatSidebar.tsx`

**Interfaces:**
- Consumes: everything from Task 7; `DeployButton({ generationId, compact })`; `useToast().show(msg, 'success'|'error')`; `useT()`; `safeFilename` from `lib/format`; `Icon` names `code download upload warning close menu sparkles`; `ModelTiers` from `types`
- Produces (default exports):
  - `FilesCard({ files: ChatFile[]; title: string; generationId: number | null })`
  - `MessageList({ messages: ChatMessage[]; stream: StreamState | null; buildLabel: string; canBuild: boolean; onBuild: () => void })`
  - `Composer({ framework; onFramework(f); tier; onTier(t); tiers: ModelTiers; busy: boolean; onPlan(text: string); onConvert(code: string, fromFramework: string, note: string, cost: number) })`
  - `ChatSidebar({ conversations; activeId: number | null; open: boolean; onClose(); onSelect(id); onNew(); onRename(id, title); onDelete(id) })`

- [ ] **Step 1: Create `components/chat/FilesCard.tsx`**

```tsx
import { useEffect, useRef, useState } from 'react';
import hljs from 'highlight.js/lib/core';
import lua from 'highlight.js/lib/languages/lua';
import markdown from 'highlight.js/lib/languages/markdown';
import JSZip from 'jszip';
import Icon from '../Icon';
import DeployButton from '../DeployButton';
import { useToast } from '../../lib/toast';
import { useT } from '../../lib/i18n';
import { safeFilename } from '../../lib/format';
import type { ChatFile } from '../../lib/chat';

hljs.registerLanguage('lua', lua);
hljs.registerLanguage('markdown', markdown);

function saveBlob(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

/** A built or converted resource inside the chat: file tabs, highlighted code,
 * copy/download, whole-resource zip, and Deploy to Server. */
export default function FilesCard({ files, title, generationId }: {
  files: ChatFile[];
  title: string;
  generationId: number | null;
}) {
  const t = useT();
  const { show } = useToast();
  const [active, setActive] = useState(0);
  const file = files[Math.min(active, files.length - 1)];

  if (!file) return null;

  async function copy() {
    await navigator.clipboard.writeText(file.content);
    show(t('chat.copied'), 'success');
  }

  async function downloadZip() {
    const folder = safeFilename(title || 'rpforge_script');
    const zip = new JSZip();
    const dir = zip.folder(folder)!;
    files.forEach((f) => dir.file(f.name, f.content));
    saveBlob(`${folder}.zip`, await zip.generateAsync({ type: 'blob' }));
  }

  return (
    <div className="chat-files">
      <div className="chat-files-head">
        <span className="chat-files-title"><Icon name="code" /> <span className="truncate">{title || t('chat.filesTitle')}</span></span>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="chat-icon-btn" onClick={downloadZip}>
            <Icon name="download" /> {t('chat.downloadZip')}
          </button>
          {generationId !== null && <DeployButton generationId={generationId} compact />}
        </div>
      </div>
      <div className="chat-files-tabs" role="tablist">
        {files.map((f, i) => (
          <button
            key={`${f.name}-${i}`}
            type="button"
            role="tab"
            aria-selected={i === active}
            className={`chat-file-tab ${i === active ? 'is-active' : ''}`}
            onClick={() => setActive(i)}
          >
            {f.name}
          </button>
        ))}
      </div>
      <CodeView
        file={file}
        onCopy={copy}
        onDownload={() => saveBlob(file.name, new Blob([file.content], { type: 'text/plain' }))}
      />
    </div>
  );
}

function CodeView({ file, onCopy, onDownload }: { file: ChatFile; onCopy: () => void; onDownload: () => void }) {
  const t = useT();
  const ref = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!ref.current) return;
    ref.current.textContent = file.content;
    ref.current.removeAttribute('data-highlighted');
    try { hljs.highlightElement(ref.current); } catch { /* unknown language — plain text is fine */ }
  }, [file]);

  return (
    <div className="chat-code">
      <div className="chat-code-head">
        <span className="font-mono text-xs text-gray-500 truncate">{file.name}</span>
        <div className="flex gap-1.5">
          <button type="button" className="chat-icon-btn" onClick={onDownload}>{t('chat.download')}</button>
          <button type="button" className="chat-icon-btn" onClick={onCopy}>{t('chat.copy')}</button>
        </div>
      </div>
      <pre className="hljs-pre"><code ref={ref} className={`language-${file.language || 'lua'}`} /></pre>
    </div>
  );
}
```

- [ ] **Step 2: Create `components/chat/MessageList.tsx`**

```tsx
import { useEffect, useRef } from 'react';
import Icon from '../Icon';
import FilesCard from './FilesCard';
import { useT } from '../../lib/i18n';
import type { ChatMessage, StreamState } from '../../lib/chat';

interface Props {
  messages: ChatMessage[];
  stream: StreamState | null;
  buildLabel: string;
  canBuild: boolean;
  onBuild: () => void;
}

/** The thread: user bubbles on the right, assistant replies as plain text on
 * the left, the Build button under the latest plan, and a live row while a
 * stream is open. */
export default function MessageList({ messages, stream, buildLabel, canBuild, onBuild }: Props) {
  const endRef = useRef<HTMLDivElement>(null);
  const latestPlanId = [...messages].reverse().find((m) => m.kind === 'plan')?.id ?? null;

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages.length, stream?.text.length, stream?.files.length]);

  return (
    <div className="chat-messages">
      {messages.map((m) => (
        <MessageRow
          key={m.id}
          m={m}
          showBuild={m.id === latestPlanId}
          buildLabel={buildLabel}
          canBuild={canBuild}
          onBuild={onBuild}
        />
      ))}
      {stream && <StreamingRow stream={stream} />}
      <div ref={endRef} />
    </div>
  );
}

function MessageRow({ m, showBuild, buildLabel, canBuild, onBuild }: {
  m: ChatMessage;
  showBuild: boolean;
  buildLabel: string;
  canBuild: boolean;
  onBuild: () => void;
}) {
  if (m.role === 'user') {
    return (
      <div className="chat-row chat-row-user">
        <div className="chat-bubble-user">{m.content}</div>
      </div>
    );
  }
  if (m.kind === 'error') {
    return (
      <div className="chat-row">
        <div className="chat-error" role="alert"><Icon name="warning" /> <span>{m.content}</span></div>
      </div>
    );
  }
  if (m.kind === 'plan') {
    return (
      <div className="chat-row">
        <div className="chat-assistant">
          <div className="chat-plan">{m.content}</div>
          {showBuild && (
            <button type="button" className="btn-primary text-sm mt-4" disabled={!canBuild} onClick={onBuild}>
              <Icon name="sparkles" /> {buildLabel}
            </button>
          )}
        </div>
      </div>
    );
  }
  return (
    <div className="chat-row">
      <div className="chat-assistant">
        <FilesCard files={m.files || []} title={m.title || ''} generationId={m.generation_id} />
      </div>
    </div>
  );
}

function tail(text: string, lines = 12): string {
  return text.split('\n').slice(-lines).join('\n');
}

function StreamingRow({ stream }: { stream: StreamState }) {
  const t = useT();
  const label = stream.kind === 'plan' ? t('chat.planning')
    : stream.kind === 'build' ? t('chat.building') : t('chat.converting');
  return (
    <div className="chat-row" aria-live="polite">
      <div className="chat-assistant">
        <div className="chat-status"><span className="chat-dot" /> {label}</div>
        {stream.kind === 'plan' ? (
          stream.text && <div className="chat-plan">{stream.text}</div>
        ) : (
          <>
            {stream.files.length > 0 && (
              <ul className="chat-file-progress">
                {stream.files.map((f) => <li key={f}><Icon name="code" /> {t('chat.writingFile')} {f}</li>)}
              </ul>
            )}
            {stream.text && <pre className="chat-live-tail">{tail(stream.text)}</pre>}
            <p className="text-xs text-gray-500 mt-2">{t('chat.stayOnPage')}</p>
          </>
        )}
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Create `components/chat/Composer.tsx`**

```tsx
import { useRef, useState } from 'react';
import Icon from '../Icon';
import { useT } from '../../lib/i18n';
import { useToast } from '../../lib/toast';
import { countFileBlocks, zipToBlocks } from '../../lib/chat';
import type { ModelTiers } from '../../types';

const FRAMEWORKS = ['QBCore', 'ESX', 'Qbox', 'Standalone'];

interface Props {
  framework: string;
  onFramework: (f: string) => void;
  tier: string;
  onTier: (t: string) => void;
  tiers: ModelTiers;
  busy: boolean;
  onPlan: (text: string) => void;
  onConvert: (code: string, fromFramework: string, note: string, cost: number) => void;
}

/** Bottom input. Text alone = a free plan message. With code attached (zip or
 * paste) the send button becomes an explicit priced "Convert to X". */
export default function Composer({ framework, onFramework, tier, onTier, tiers, busy, onPlan, onConvert }: Props) {
  const t = useT();
  const { show } = useToast();
  const [text, setText] = useState('');
  const [code, setCode] = useState<string | null>(null);
  const [codeLabel, setCodeLabel] = useState('');
  const [pasting, setPasting] = useState(false);
  const [from, setFrom] = useState(framework === 'ESX' ? 'QBCore' : 'ESX');
  const fileRef = useRef<HTMLInputElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const converting = code !== null;
  const convertCost = converting
    ? (countFileBlocks(code) >= 2 ? tiers.advanced?.credits ?? 4 : tiers.standard?.credits ?? 1)
    : 0;
  const canSend = !busy && (converting
    ? code.trim().length > 0 && from !== framework
    : text.trim().length >= 3);

  function autoGrow() {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 240)}px`;
  }

  function clearCode() {
    setCode(null);
    setCodeLabel('');
    setPasting(false);
  }

  function startPaste() {
    setPasting(true);
    setCode('');
    setCodeLabel(t('chat.pastedCode'));
  }

  function submit() {
    if (!canSend) return;
    if (converting) {
      onConvert(code!, from, text.trim(), convertCost);
      clearCode();
    } else {
      onPlan(text.trim());
    }
    setText('');
    requestAnimationFrame(autoGrow);
  }

  async function onZip(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    try {
      const { code: blocks, count } = await zipToBlocks(file);
      if (!count) { show(t('chat.noCodeFiles'), 'error'); return; }
      setPasting(false);
      setCode(blocks);
      setCodeLabel(`${file.name} · ${count} ${t('chat.filesAttached')}`);
    } catch {
      show(t('chat.noCodeFiles'), 'error');
    }
  }

  const credits = (n: number) => `${n} ${n === 1 ? t('common.credit') : t('common.credits')}`;

  return (
    <form className="chat-composer" onSubmit={(e) => { e.preventDefault(); submit(); }}>
      {pasting && (
        <textarea
          className="chat-paste"
          rows={6}
          placeholder="-- paste your Lua here"
          value={code ?? ''}
          onChange={(e) => { setCode(e.target.value); setCodeLabel(t('chat.pastedCode')); }}
          aria-label={t('chat.pasteCode')}
        />
      )}
      {converting && !pasting && (
        <div className="chat-attachment">
          <Icon name="code" /> <span className="truncate flex-1">{codeLabel}</span>
          <button type="button" className="chat-icon-btn" onClick={clearCode}>{t('chat.removeCode')}</button>
        </div>
      )}
      <textarea
        ref={inputRef}
        rows={1}
        className="chat-input"
        value={text}
        maxLength={6000}
        placeholder={converting ? t('chat.placeholderCode') : t('chat.placeholder')}
        aria-label={t('chat.placeholder')}
        onChange={(e) => { setText(e.target.value); autoGrow(); }}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            submit();
          }
        }}
      />
      <div className="chat-composer-bar">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <button type="button" className="chat-icon-btn" disabled={busy} onClick={() => fileRef.current?.click()}>
            <Icon name="upload" /> {t('chat.attachZip')}
          </button>
          <input ref={fileRef} type="file" accept=".zip" className="hidden" onChange={onZip} />
          <button
            type="button"
            className="chat-icon-btn"
            disabled={busy}
            onClick={() => (pasting ? clearCode() : startPaste())}
          >
            {pasting ? t('chat.removeCode') : t('chat.pasteCode')}
          </button>
          {converting && (
            <label className="chat-select-label">
              {t('chat.from')}
              <select className="chat-select" value={from} onChange={(e) => setFrom(e.target.value)}>
                {FRAMEWORKS.map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            </label>
          )}
          <label className="chat-select-label">
            {converting ? t('chat.convertTo') : t('chat.framework')}
            <select className="chat-select" value={framework} onChange={(e) => onFramework(e.target.value)}>
              {FRAMEWORKS.map((f) => <option key={f} value={f}>{f}</option>)}
            </select>
          </label>
          {!converting && (
            <label className="chat-select-label">
              {t('chat.model')}
              <select className="chat-select" value={tier} onChange={(e) => onTier(e.target.value)}>
                {Object.entries(tiers).map(([key, opt]) => (
                  <option key={key} value={key}>
                    {opt.label} · {credits(opt.credits)}{key === 'standard' ? ' ⚠' : ''}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <button type="submit" className="btn-primary text-sm" disabled={!canSend}>
          {converting
            ? `${t('chat.convertTo')} ${framework} · ${credits(convertCost)}`
            : <><Icon name="sparkles" /> {t('chat.send')}</>}
        </button>
      </div>
      {!converting && tier === 'standard' && <p role="alert" className="chat-warning">⚠ {t('sf.model.standard.issue')}</p>}
      {!converting && <p className="chat-hint">{t('chat.planFree')}</p>}
    </form>
  );
}
```

- [ ] **Step 4: Create `components/chat/ChatSidebar.tsx`**

```tsx
import { useState } from 'react';
import Icon from '../Icon';
import { useT } from '../../lib/i18n';
import { groupByDay, type ConversationSummary } from '../../lib/chat';

interface Props {
  conversations: ConversationSummary[];
  activeId: number | null;
  open: boolean;
  onClose: () => void;
  onSelect: (id: number) => void;
  onNew: () => void;
  onRename: (id: number, title: string) => void;
  onDelete: (id: number) => void;
}

/** Saved chats. A drawer below md (768px); delete takes two clicks instead of a
 * browser confirm() dialog. */
export default function ChatSidebar({ conversations, activeId, open, onClose, onSelect, onNew, onRename, onDelete }: Props) {
  const t = useT();
  const [editing, setEditing] = useState<number | null>(null);
  const [draft, setDraft] = useState('');
  const [confirmId, setConfirmId] = useState<number | null>(null);

  return (
    <>
      {open && <div className="chat-scrim md:hidden" onClick={onClose} aria-hidden="true" />}
      <aside className={`chat-sidebar ${open ? 'is-open' : ''}`} aria-label={t('chat.sidebar.open')}>
        <div className="flex items-center gap-2">
          <button type="button" className="btn-primary flex-1 text-sm" onClick={onNew}>+ {t('chat.new')}</button>
          <button type="button" className="chat-icon-btn md:hidden" onClick={onClose} aria-label={t('nav.closeMenu')}>
            <Icon name="close" />
          </button>
        </div>
        <nav className="mt-4 flex-1 overflow-y-auto">
          {groupByDay(conversations).map((group) => (
            <div key={group.key} className="mb-4">
              <p className="chat-group-label">{t(`chat.${group.key}`)}</p>
              <ul>
                {group.items.map((c) => (
                  <li key={c.id} className={`chat-conv ${c.id === activeId ? 'is-active' : ''}`}>
                    {editing === c.id ? (
                      <form
                        className="flex-1 p-1"
                        onSubmit={(e) => {
                          e.preventDefault();
                          const title = draft.trim();
                          if (title) onRename(c.id, title);
                          setEditing(null);
                        }}
                      >
                        <input
                          autoFocus
                          className="chat-rename"
                          value={draft}
                          maxLength={120}
                          aria-label={t('chat.rename')}
                          onChange={(e) => setDraft(e.target.value)}
                          onBlur={() => setEditing(null)}
                        />
                      </form>
                    ) : (
                      <button type="button" className="chat-conv-title" onClick={() => onSelect(c.id)} title={c.title}>
                        {c.title}
                      </button>
                    )}
                    {editing !== c.id && (
                      <div className="chat-conv-actions">
                        <button
                          type="button"
                          className="chat-icon-btn"
                          onClick={() => { setEditing(c.id); setDraft(c.title); setConfirmId(null); }}
                        >
                          {t('chat.rename')}
                        </button>
                        <button
                          type="button"
                          className="chat-icon-btn"
                          aria-label={t('chat.delete')}
                          onClick={() => {
                            if (confirmId === c.id) { onDelete(c.id); setConfirmId(null); }
                            else setConfirmId(c.id);
                          }}
                          onBlur={() => setConfirmId((id) => (id === c.id ? null : id))}
                        >
                          {confirmId === c.id ? t('chat.confirmDelete') : <Icon name="close" />}
                        </button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
      </aside>
    </>
  );
}
```

- [ ] **Step 5: Type-check and build**

Run: `cd frontend-react && npm run build`
Expected: `✓ built in …`, no TypeScript errors. (Components are not mounted yet; the build proves they compile.)

- [ ] **Step 6: Commit**

```bash
git add frontend-react/src/components/chat
git commit -m "feat(chat): sidebar, message list, composer and files card

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: The chat page, routing and removal of the old pages

**Files:**
- Replace: `frontend-react/src/pages/ScriptForge.tsx` (whole file)
- Delete: `frontend-react/src/pages/Generator.tsx`, `frontend-react/src/lib/generation.tsx`
- Modify: `frontend-react/src/App.tsx`, `components/Navbar.tsx`, `components/Layout.tsx`, `components/Footer.tsx:50`, `pages/Home.tsx:275,534`, `pages/Dashboard.tsx:24,27,117,162`, `pages/Pricing.tsx:362`, `lib/seo.ts:111-116`

**Interfaces:**
- Consumes: Tasks 7–8; `useAuth().token`; `useCredits()`; `notifyCreditsChanged()`; `ApiError`; `AuthModal({ mode, onClose, onSwitchMode })`; `UpgradeModal({ open, onClose })`
- Produces: the `/scriptforge` chat page; `/generator` → `<Navigate to="/scriptforge" replace />`

- [ ] **Step 1: Replace `pages/ScriptForge.tsx`**

```tsx
import { useCallback, useEffect, useState } from 'react';
import Icon from '../components/Icon';
import AuthModal from '../components/AuthModal';
import UpgradeModal from '../components/UpgradeModal';
import ChatSidebar from '../components/chat/ChatSidebar';
import MessageList from '../components/chat/MessageList';
import Composer from '../components/chat/Composer';
import { useAuth } from '../lib/auth';
import { useCredits, notifyCreditsChanged } from '../lib/credits';
import { useT } from '../lib/i18n';
import { ApiError, apiFetch } from '../lib/api';
import {
  createConversation, deleteConversation, getConversation, listConversations, localMessage,
  renameConversation, sendMessage,
  type ChatAction, type ChatMessage, type ConversationSummary, type StreamState,
} from '../lib/chat';
import type { ModelTiers } from '../types';

// Shown until /models/tiers answers; the backend (model_tiers.py) is the truth.
const FALLBACK_TIERS: ModelTiers = {
  standard: { credits: 1, label: 'Standard', model: 'claude-sonnet-4-6' },
  advanced: { credits: 4, label: 'Advanced', model: 'claude-opus-4-8' },
  pro: { credits: 8, label: 'RPForge 2.0', model: 'claude-opus-5-5' },
};
const EXAMPLES = ['chat.example.1', 'chat.example.2', 'chat.example.3', 'chat.example.4'];

interface RunInput {
  action: ChatAction;
  text?: string;
  code?: string;
  from_framework?: string;
}

/** ScriptForge chat (2026-09-26): replaces the old form page + Prompt Builder.
 * Typing = free plan; "Build script" / "Convert to X" are the only paid actions. */
export default function ScriptForge() {
  const t = useT();
  const { token } = useAuth();
  const { credits } = useCredits();
  const [tiers, setTiers] = useState<ModelTiers>(FALLBACK_TIERS);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [stream, setStream] = useState<StreamState | null>(null);
  const [framework, setFramework] = useState('QBCore');
  const [tier, setTier] = useState('standard');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [authMode, setAuthMode] = useState<'login' | 'register' | null>(null);
  const [upgradeOpen, setUpgradeOpen] = useState(false);
  const busy = stream !== null;

  useEffect(() => {
    apiFetch<ModelTiers>('/models/tiers').then(setTiers).catch(() => { /* keep fallback */ });
  }, []);

  const refreshList = useCallback(() => {
    if (!token) { setConversations([]); return; }
    listConversations().then(setConversations).catch(() => { /* sidebar stays stale */ });
  }, [token]);

  useEffect(() => { refreshList(); }, [refreshList]);

  useEffect(() => {
    if (!token) { setActiveId(null); setMessages([]); }
  }, [token]);

  async function openConversation(id: number) {
    setSidebarOpen(false);
    setActiveId(id);
    try {
      const c = await getConversation(id);
      setMessages(c.messages);
      setFramework(c.framework);
      setTier(c.tier);
    } catch {
      setMessages([]);
    }
  }

  function newChat() {
    setActiveId(null);
    setMessages([]);
    setSidebarOpen(false);
  }

  async function onDelete(id: number) {
    try { await deleteConversation(id); } catch { /* list refresh shows the truth */ }
    if (id === activeId) newChat();
    refreshList();
  }

  async function onRename(id: number, title: string) {
    try { await renameConversation(id, title); } catch { /* ignore */ }
    refreshList();
  }

  const tierCost = tiers[tier]?.credits ?? 1;
  const creditsText = (n: number) => `${n} ${n === 1 ? t('common.credit') : t('common.credits')}`;
  const hasBuild = messages.some((m) => m.kind === 'build');
  const buildLabel = `${hasBuild ? t('chat.rebuild') : t('chat.build')} · ${creditsText(tierCost)}`;

  async function run(input: RunInput, opts: { userText?: string; cost: number }) {
    if (!token) { setAuthMode('register'); return; }
    if (opts.cost > 0 && credits !== null && credits < opts.cost) { setUpgradeOpen(true); return; }

    let id: number;
    let localError: ChatMessage | null = null;
    try {
      id = activeId ?? (await createConversation(framework, tier)).id;
    } catch (e) {
      setMessages((m) => [...m, localMessage('assistant', 'error', e instanceof ApiError ? e.message : t('chat.connectionLost'))]);
      return;
    }
    if (activeId === null) setActiveId(id);

    if (opts.userText) setMessages((m) => [...m, localMessage('user', 'text', opts.userText!)]);
    setStream({ kind: input.action, text: '', files: [] });
    let sawTerminal = false;
    try {
      for await (const evt of sendMessage(id, { ...input, framework, model: tier })) {
        if (evt.type === 'chunk') setStream((s) => s && { ...s, text: s.text + evt.text });
        else if (evt.type === 'file_start') setStream((s) => s && { ...s, files: [...s.files, evt.name] });
        else if (evt.type === 'done' || evt.type === 'error') sawTerminal = true;
      }
      if (!sawTerminal) localError = localMessage('assistant', 'error', t('chat.connectionLost'));
    } catch (e) {
      if (e instanceof ApiError && e.status === 402) setUpgradeOpen(true);
      else localError = localMessage('assistant', 'error', e instanceof ApiError ? e.message : t('chat.connectionLost'));
    } finally {
      setStream(null);
      notifyCreditsChanged();
      refreshList();
      try {
        const c = await getConversation(id);
        setMessages(localError ? [...c.messages, localError] : c.messages);
      } catch {
        if (localError) setMessages((m) => [...m, localError!]);
      }
    }
  }

  const plan = (text: string) => run({ action: 'plan', text }, { userText: text, cost: 0 });

  return (
    <>
      <div className="chat-shell">
        {token && (
          <ChatSidebar
            conversations={conversations}
            activeId={activeId}
            open={sidebarOpen}
            onClose={() => setSidebarOpen(false)}
            onSelect={openConversation}
            onNew={newChat}
            onRename={onRename}
            onDelete={onDelete}
          />
        )}
        <section className="chat-main">
          {token && (
            <div className="chat-topbar md:hidden">
              <button type="button" className="chat-icon-btn" onClick={() => setSidebarOpen(true)}>
                <Icon name="menu" /> {t('chat.sidebar.open')}
              </button>
            </div>
          )}
          <div className="chat-scroll">
            {!token ? (
              <div className="chat-empty">
                <h1 className="chat-empty-title">{t('chat.signIn.title')}</h1>
                <p className="chat-empty-body">{t('chat.signIn.body')}</p>
                <button type="button" className="btn-primary mt-6" onClick={() => setAuthMode('login')}>
                  {t('chat.signIn.cta')}
                </button>
              </div>
            ) : messages.length === 0 && !stream ? (
              <div className="chat-empty">
                <h1 className="chat-empty-title">{t('chat.empty.title')}</h1>
                <p className="chat-empty-body">{t('chat.empty.body')}</p>
                <div className="chat-examples">
                  {EXAMPLES.map((key) => (
                    <button key={key} type="button" className="chat-example" onClick={() => plan(t(key))}>
                      {t(key)}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <MessageList
                messages={messages}
                stream={stream}
                buildLabel={buildLabel}
                canBuild={!busy}
                onBuild={() => run({ action: 'build' }, { cost: tierCost })}
              />
            )}
          </div>
          {token && (
            <div className="chat-composer-wrap">
              <Composer
                framework={framework}
                onFramework={setFramework}
                tier={tier}
                onTier={setTier}
                tiers={tiers}
                busy={busy}
                onPlan={plan}
                onConvert={(code, from, note, cost) => run(
                  { action: 'convert', code, from_framework: from, text: note },
                  { userText: note || `${t('chat.convertTo')} ${framework}`, cost },
                )}
              />
            </div>
          )}
        </section>
      </div>
      <AuthModal mode={authMode} onClose={() => setAuthMode(null)} onSwitchMode={setAuthMode} />
      <UpgradeModal open={upgradeOpen} onClose={() => setUpgradeOpen(false)} />
    </>
  );
}
```

- [ ] **Step 2: Routing, layout and navigation**

`App.tsx`:
- Change `import { Routes, Route } from 'react-router-dom';` to `import { Routes, Route, Navigate } from 'react-router-dom';`
- Delete the lines `import { GenerationProvider } from './lib/generation';` and `import Generator from './pages/Generator';`
- Replace `<Route path="/generator"    element={<Generator />} />` with `<Route path="/generator"    element={<Navigate to="/scriptforge" replace />} />`
- Delete the `<GenerationProvider>` opening line and its matching `</GenerationProvider>` closing line (keep everything between them).

`components/Layout.tsx`: replace `{!hideFooter && <Footer />}` with `{!hideFooter && pathname !== '/scriptforge' && <Footer />}` (the chat is a full-height app screen).

`components/Navbar.tsx`:
- Delete `import { useGeneration } from '../lib/generation';`
- Delete `  { to: '/generator', key: 'nav.promptBuilder' },`
- Delete `  const { isGenerating } = useGeneration();`
- Delete the whole `{isGenerating && ( <Link to="/scriptforge" … </Link> )}` block (from `{isGenerating && (` through its closing `)}`).

Links — replace `to="/generator"` with `to="/scriptforge"` in `components/Footer.tsx`, `pages/Home.tsx` (2×), `pages/Dashboard.tsx` (2×), `pages/Pricing.tsx`. In `Footer.tsx` also change that link's text `Generator` to `ScriptForge`.

`pages/Dashboard.tsx`: add `chat_plan: <Icon name="lightbulb" />,` to `TYPE_ICONS` and `chat_plan: 'Chat plan',` to `TYPE_LABELS`.

`lib/seo.ts`: delete the whole `'/generator': { … },` entry (5 lines).

- [ ] **Step 3: Delete the replaced files and check nothing still imports them**

```bash
cd frontend-react/src && git rm pages/Generator.tsx lib/generation.tsx
grep -rn "lib/generation\|pages/Generator\|useGeneration\|to=\"/generator\"" . ; echo "exit=$?"
```
Expected: no matches, `exit=1`.

- [ ] **Step 4: Build and run the claims check**

Run: `cd frontend-react && npm run build && cd .. && python3 tools/check_claims.py`
Expected: `✓ built in …` and the claims checker's green "copy matches the code" line.

- [ ] **Step 5: Commit**

```bash
git add -A frontend-react/src
git commit -m "feat(chat): ScriptForge becomes the chat; Prompt Builder merged in

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Fake-AI local server, browser walkthrough and docs

**Files:**
- Create: `backend/tests/manual_run_fake_chat_server.py`
- Modify: `CLAUDE.md` (Architecture → Backend and Frontend bullets; Tests list)

**Interfaces:**
- Consumes: all previous tasks
- Produces: a runnable local stack with deterministic, slow-ish fake AI and a verified test account

- [ ] **Step 1: Create the fake-AI server script**

```python
"""Run the real backend with the AI calls faked — for clicking through the
ScriptForge chat in a browser without an ANTHROPIC_API_KEY or spending money.

Not part of the automated suite (the test_*.py loop skips manual_* files).

    cd backend && python3 tests/manual_run_fake_chat_server.py

Creates/refreshes the account chat-demo@rpforge.local / ChatDemo!2026 (verified,
100 credits) in the configured DATABASE_URL (local SQLite by default — refuses
to run against Postgres so it can never touch production).
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import uvicorn

import main
from auth import hash_password
from models import SessionLocal, User, DATABASE_URL, create_tables

EMAIL = "chat-demo@rpforge.local"
PASSWORD = "ChatDemo!2026"

FILES = [
    ("fxmanifest.lua", "fx_version 'cerulean'\ngame 'gta5'\n\nclient_script 'client.lua'\nserver_script 'server.lua'\n"),
    ("client.lua", "local QBCore = exports['qb-core']:GetCoreObject()\n\nRegisterCommand('lab', function()\n    TriggerServerEvent('lab:process')\nend)\n"),
    ("server.lua", "local QBCore = exports['qb-core']:GetCoreObject()\n\nRegisterNetEvent('lab:process', function()\n    local src = source\n    print(('processing for %s'):format(src))\nend)\n"),
]


async def _type(text, delay=0.03):
    for word in text.split(" "):
        await asyncio.sleep(delay)
        yield word + " "


async def fake_plan(idea, framework, previous_plan=None, revision=None):
    body = (f"Build a {framework} FiveM resource: {idea}.\n\n"
            + (f"Change requested: {revision}\n\n" if revision else "")
            + "- Stations: harvest → process → pack\n- Global cooldown between batches\n"
              "- Police alert on processing\n- All values in config.lua")
    async for chunk in _type(body):
        yield "chunk", chunk
    yield "done", {"prompt": body, "model": "claude-sonnet-4-6", "usage": {"output_tokens": 120}}


async def _fake_files(model, title):
    for i, (name, content) in enumerate(FILES, start=1):
        yield "chunk", f"=== {name} ===\n"
        yield "file_start", {"name": name, "index": i, "total": len(FILES)}
        async for chunk in _type(content, 0.02):
            yield "chunk", chunk
    yield "done", {"title": title, "framework": "QBCore",
                   "files": [{"name": n, "language": "lua", "content": c} for n, c in FILES],
                   "truncated": False, "validated": True, "validation_errors": [],
                   "model": model, "usage": {"output_tokens": 900}}


async def fake_build(description, framework, features="", model=None):
    async for event in _fake_files(model, description[:80]):
        yield event


async def fake_edit(files, plan, framework, model=None):
    async for event in _fake_files(model, "Updated: " + plan[:70]):
        yield event


async def fake_convert(code, from_framework, to_framework, model=None):
    async for event in _fake_files(model, f"{from_framework} → {to_framework}"):
        yield event


def seed_account():
    if not DATABASE_URL.startswith("sqlite"):
        sys.exit("Refusing to run: DATABASE_URL is not SQLite (never point this at production).")
    create_tables()
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == EMAIL).first()
        if user is None:
            user = User(email=EMAIL, password_hash=hash_password(PASSWORD), credits=100,
                        generations_used=0, email_verified=True)
            db.add(user)
        else:
            user.password_hash = hash_password(PASSWORD)
            user.credits = 100
            user.email_verified = True
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed_account()
    main.stream_expand_script_prompt = fake_plan
    main.stream_generate_script = fake_build
    main.stream_edit_script = fake_edit
    main.stream_convert_script = fake_convert
    print(f"Fake-AI backend on http://localhost:8000 — log in as {EMAIL} / {PASSWORD}")
    uvicorn.run(main.app, host="127.0.0.1", port=8000)
```

Before running, check how `User` stores the password and what `create_tables` / `hash_password` are called: `grep -n "password_hash\|def create_tables\|def hash_password" backend/models.py backend/auth.py`. If a name differs, use the real one.

- [ ] **Step 2: Start the stack with fake AI**

Stop any backend already on port 8000 first. Then, in two background shells:

```bash
cd backend && python3 tests/manual_run_fake_chat_server.py
cd frontend-react && npm run dev
```
Expected: the backend prints the demo login; `curl -s localhost:8000/models/tiers` returns the three tiers; `http://localhost:5500` loads.

- [ ] **Step 3: Browser walkthrough (desktop 1280px, then 375px), EN then BG**

Use the `verify` skill (or the Chrome tools). Log in as the demo account, open `/scriptforge`, and confirm each item; record a GIF of steps a–f:

a. Empty state shows the heading and 4 example chips; composer shows Framework/Model selects, the Standard ⚠ warning, and "Plans are free…".
b. Click an example → user bubble appears, "Planning…" row types the plan live, then the plan is shown with "Build script · 1 credit"; sidebar shows the chat under Today with the example as its title; credits unchanged.
c. Type "add a 10 min global cooldown" + Enter → revised plan appears (contains "Change requested"), still free.
d. Switch model to Advanced → button reads "Build script · 4 credits"; click it → "Building your script…" with file names appearing and a live code tail; ends in a files card (3 tabs, highlighting, Copy, Download, Download .zip, Deploy); navbar credits drop by 4.
e. Click Build again → label is "Update script · 4 credits" and it completes the same way.
f. Paste code (Paste code → type `print('x')`), From = ESX, Framework = QBCore → send button reads "Convert to QBCore · 1 credit"; converting works and the thread gets a user line "Convert to QBCore" plus a files card.
g. Upload a small .zip containing two `.lua` files → attachment chip shows "2 files attached"; send button shows the Advanced price.
h. Rename the chat inline; start a New chat; reopen the first chat from the sidebar — the whole thread (plans + files cards) reloads; delete it with two clicks.
i. `/generator` redirects to `/scriptforge`; navbar has no "Prompt Builder" entry; no footer on the chat page.
j. At 375px: no horizontal scroll, the Chats button opens the drawer, the composer controls wrap, files card tabs scroll sideways.
k. Toggle BG in the navbar and repeat a–b quickly: all chat copy is Bulgarian; the plan/code stay English.
l. With the demo account's credits set to 0 (`sqlite3 backend/rpforge.db "update users set credits=0 where email='chat-demo@rpforge.local'"`), Build opens the Upgrade modal and sends nothing.

Fix anything that fails, rebuilding and re-checking the affected items before moving on.

- [ ] **Step 4: Update CLAUDE.md**

In `CLAUDE.md`:
- Under **Backend**, add a bullet after the Framework Converter bullet:
  `- **ScriptForge chat** (\`/chat/*\`, 2026-09-26) — replaces the ScriptForge form and the Prompt Builder page. \`chat_store.py\` holds the \`conversations\`/\`chat_messages\` helpers; endpoints live in \`main.py\`. The client's explicit \`action\` decides cost: \`plan\` is free (Sonnet via \`stream_expand_script_prompt\`, recorded as a 0-credit \`chat_plan\` generation, capped at \`PLAN_DAILY_LIMIT\`/24h counted from the DB), \`build\` charges the tier (first build \`stream_generate_script\`, later builds \`stream_edit_script\` with the previous files + latest plan), \`convert\` uses the converter's single/multi-file tiering. Build/convert reuse \`_reserve_credits\` + \`_sse_response\` (its \`on_finish\` hook persists the assistant message), so the never-charge-a-failure invariant is unchanged. Zips are unpacked in the browser and sent as \`=== file ===\` text.`
- Under **Frontend** routes, change the ScriptForge description to: `ScriptForge (\`/scriptforge\`) is the chat (\`components/chat/*\`, \`lib/chat.ts\`); \`/generator\` redirects there.` and remove any mention of `generation.tsx` from the context-provider list.
- In **Tests**, add `test_chat.py` (chat store, streaming planner/edit, on_finish hook, /chat endpoints) to the suite list, and add `manual_run_fake_chat_server.py` next to the other `manual_*` scripts ("runs the real backend with faked AI for browser walkthroughs; SQLite only").

- [ ] **Step 5: Final verification**

Run:
```bash
cd backend && for t in tests/test_*.py; do echo "== $t"; python3 "$t" 2>&1 | tail -1; done
cd ../frontend-react && npm run build
cd .. && python3 tools/check_claims.py
```
Expected: `test_chat.py` and every suite that passed before this work print `OK`; the build succeeds; the claims check is green.

- [ ] **Step 6: Commit**

```bash
git add backend/tests/manual_run_fake_chat_server.py CLAUDE.md
git commit -m "docs(chat): fake-AI walkthrough server and CLAUDE.md

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```
