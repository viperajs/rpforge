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


def plan_idea(msgs) -> Optional[str]:
    """The idea a revision should be built from: the content of the user
    message immediately before the FIRST assistant message with kind == "plan".
    Anchoring on the first successful plan (not the thread's overall first user
    message) means a failed first attempt, or an unrelated convert earlier in
    the thread, doesn't get silently revised instead of the idea that actually
    produced a plan. None if no plan exists yet in the thread."""
    for i, m in enumerate(msgs):
        if m.role == "assistant" and m.kind == "plan":
            return next((p.content for p in reversed(msgs[:i]) if p.role == "user"), None)
    return None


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
