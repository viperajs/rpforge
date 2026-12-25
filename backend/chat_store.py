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

from sqlalchemy import or_
from sqlalchemy.orm import Session

from bg_translate import to_english
import first_build
from model_tiers import QUESTIONS_MODEL
from models import ChatMessage, Conversation, Generation
import platforms
from resource_name import resource_name
from script_preprocess import changed_framework, detect_framework
import ui_versions

DEFAULT_TITLE = "New chat"
TITLE_MAX_LEN = 60
_DEFAULT_PLAN_DAILY_LIMIT = 20
_DEFAULT_PLAN_HOURLY_LIMIT = 10
PLAN_GENERATION_TYPE = "chat_plan"

# A paid build/convert is represented by an assistant placeholder with this
# kind from the moment its credits are held until the stream ends, when
# resolve_pending turns it into the build/convert/error message. It is what
# stops a second paid build of the same thread (another tab, or the page
# remounted after navigating away mid-stream) and lets a reopened thread show
# the build as still running.
PENDING_KIND = "pending"
# A placeholder this old belongs to a stream the server never finished (a
# restart mid-build), not one still running. Generous on purpose: a Pro build
# plus its validation retry can take around half an hour.
PENDING_STALE_AFTER = timedelta(minutes=60)
# The hold of such a build is given back by credit_holds.sweep once it has
# been open credit_holds.STALE_AFTER (two hours, counted from the build's
# start) — tests/test_credit_holds.py keeps this text and that rule together.
STALE_PENDING_TEXT = ("This build never finished — the server restarted while it was running, so "
                      "nothing was saved. Its credits are returned automatically, about two hours "
                      "after the build started. If they are not, contact support.")
# Fix my script (2026-10-08): the user's request is one message of this kind
# whose content is JSON ({source, error, note, framework, files, other_files,
# code_bytes}); the result is an assistant message of kind "fix" pointing at
# its generation, like a build.
FIX_REQUEST_KIND = "fix_request"
FIX_KIND = "fix"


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


def _env_limit(name: str, default: int) -> int:
    try:
        return max(0, int(os.getenv(name, str(default))))
    except ValueError:
        return default


def plan_daily_limit() -> int:
    return _env_limit("PLAN_DAILY_LIMIT", _DEFAULT_PLAN_DAILY_LIMIT)


def plan_hourly_limit() -> int:
    """Free plans per user per rolling hour (2026-10 redesign: the Plan step
    is a switch in front of Generate, so a burst is the thing to cap). The
    daily cap still applies on top."""
    return _env_limit("PLAN_HOURLY_LIMIT", _DEFAULT_PLAN_HOURLY_LIMIT)


def _plans_since(db: Session, user_id: int, since: datetime):
    return db.query(Generation).filter(
        Generation.user_id == user_id,
        Generation.type == PLAN_GENERATION_TYPE,
        Generation.created_at >= since,
        # The Plan step's questions (first_build.py, 2026-12-10) are a
        # chat_plan row on their own model: they never use up a free plan.
        or_(Generation.model.is_(None), Generation.model != QUESTIONS_MODEL),
    )


def plans_used_since(db: Session, user_id: int, since: datetime) -> int:
    """Free plan messages created at or after `since`. Counted from the
    generations table (not an in-memory limiter) so a server restart cannot
    reset a cap. Plans that failed after the model started writing count too —
    they still cost Anthropic spend. A plan the provider never started (an
    outage) leaves no row: main._chat_plan_sse deletes it."""
    return _plans_since(db, user_id, since).count()


def plans_used_today(db: Session, user_id: int, now: Optional[datetime] = None) -> int:
    """Free plan messages in the rolling last 24h."""
    return plans_used_since(db, user_id, (now or datetime.utcnow()) - timedelta(hours=24))


def plans_used_this_hour(db: Session, user_id: int, now: Optional[datetime] = None) -> int:
    """Free plan messages in the rolling last hour."""
    return plans_used_since(db, user_id, (now or datetime.utcnow()) - timedelta(hours=1))


def plans_free_in(db: Session, user_id: int, now: Optional[datetime] = None) -> Optional[int]:
    """Seconds until a free plan is left again, or None while one is left (and
    when a cap of 0 never frees one). A full rolling window frees one once the
    plan that keeps it full has aged out of it; with both full, the later.
    GET /chat/plan-status sends it so the page knows when to ask again — with
    none left no plan turn could be sent, the only thing that asked again."""
    now = now or datetime.utcnow()
    free_at = None
    for limit, window in ((plan_hourly_limit(), timedelta(hours=1)),
                          (plan_daily_limit(), timedelta(hours=24))):
        if limit == 0:
            return None
        plans = _plans_since(db, user_id, now - window)
        over = plans.count() - limit
        if over < 0:
            continue
        oldest = plans.with_entities(Generation.created_at).order_by(Generation.created_at).offset(over).first()
        if oldest is not None:          # None: a plan the provider never started was deleted meanwhile
            free_at = max(free_at or now, oldest[0] + window)
    if free_at is None:
        return None
    # A plan still counts at exactly created_at + window (the >= above).
    return int((free_at - now).total_seconds()) + 1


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
    the Conversation object: the SSE tail writes through a session of its own
    (main._stream_session), not the request's that loaded it."""
    msg = ChatMessage(conversation_id=conversation_id, role=role, kind=kind,
                      content=content or "", generation_id=generation_id)
    db.add(msg)
    db.query(Conversation).filter(Conversation.id == conversation_id).update(
        {Conversation.updated_at: datetime.utcnow()}, synchronize_session=False)
    db.commit()
    db.refresh(msg)
    return msg


def add_owned_message(db: Session, user_id: int, conversation_id: int, role: str, kind: str,
                      content: str, generation_id: Optional[int] = None) -> Optional[ChatMessage]:
    """add_message for a stream tail, which runs long after the request that
    checked ownership: the conversation may have been deleted meanwhile, and
    SQLite reuses rowids, so its id can already belong to someone else's new
    chat. Returns None (and writes nothing) unless `user_id` still owns it."""
    if get_owned_conversation(db, user_id, conversation_id) is None:
        return None
    return add_message(db, conversation_id, role, kind, content, generation_id=generation_id)


def add_pending(db: Session, conversation_id: int, action: str) -> ChatMessage:
    """Placeholder for a paid build/convert that is about to stream."""
    return add_message(db, conversation_id, "assistant", PENDING_KIND, action)


def _is_stale(m: ChatMessage, now: Optional[datetime] = None) -> bool:
    return m.created_at is None or (now or datetime.utcnow()) - m.created_at >= PENDING_STALE_AFTER


def running_message(msgs, now: Optional[datetime] = None) -> Optional[ChatMessage]:
    """The placeholder of a paid build/convert still streaming in this thread."""
    return next((m for m in reversed(msgs) if m.kind == PENDING_KIND and not _is_stale(m, now)), None)


def running_in(db: Session, conversation_id: int, now: Optional[datetime] = None) -> Optional[ChatMessage]:
    """running_message read from the database now, placeholders only — for a
    check right before a hold, after a turn awaited something (its quote)
    while another turn in the same thread could start."""
    pending = (db.query(ChatMessage)
               .filter(ChatMessage.conversation_id == conversation_id, ChatMessage.kind == PENDING_KIND)
               .order_by(ChatMessage.id.desc()).all())
    return running_message(list(reversed(pending)), now)


def resolve_pending(db: Session, message_id: int, kind: str, content: str = "",
                    generation_id: Optional[int] = None) -> Optional[ChatMessage]:
    """Turn a placeholder into its outcome (kind build/convert/error). Returns
    None when the placeholder is gone because its conversation was deleted
    mid-stream — the late result is then written nowhere, instead of into a
    conversation id SQLite may already have handed to another user."""
    msg = (
        db.query(ChatMessage)
        .filter(ChatMessage.id == message_id, ChatMessage.kind == PENDING_KIND)
        .first()
    )
    if msg is None:
        return None
    msg.kind = kind
    msg.content = content or ""
    msg.generation_id = generation_id
    db.query(Conversation).filter(Conversation.id == msg.conversation_id).update(
        {Conversation.updated_at: datetime.utcnow()}, synchronize_session=False)
    db.commit()
    return msg


def first_user_text(msgs) -> Optional[str]:
    return next((m.content for m in msgs if m.role == "user"), None)


def latest_plan(msgs) -> Optional[str]:
    """The spec the next build is built from: the latest message of kind
    "plan". The planner writes them as the assistant; the user writes one by
    editing a plan before building, or — with Plan off — by building straight
    from a description, which is then the spec."""
    return next((m.content for m in reversed(msgs) if m.kind == "plan"), None)


def plan_idea(msgs) -> Optional[str]:
    """The idea a revision should be built from: the user's text right before
    the FIRST plan in the thread. Anchoring on the first plan (not the
    thread's overall first user message) means a failed first attempt, or an
    unrelated convert earlier in the thread, doesn't get silently revised
    instead of the idea that actually produced a plan. None if no plan exists
    yet in the thread."""
    for i, m in enumerate(msgs):
        if m.kind == "plan":
            return next((p.content for p in reversed(msgs[:i]) if p.role == "user" and p.kind != "plan"), None)
    return None


def plan_requests(msgs) -> "list[str]":
    """The user messages that produced each plan, oldest first: the idea, then
    every revision or change that went through. A plan the user edited by
    hand follows the plan it edits, not a request, so it adds nothing."""
    return [msgs[i - 1].content for i, m in enumerate(msgs)
            if i and m.kind == "plan" and msgs[i - 1].role == "user" and msgs[i - 1].kind == "text"]


# How a build reached the size gate (main._build_gate, stored as the
# generation's input_params["gate"]; tools/cut_off_report.py reads it).
GATE_PLAN_OFF = "plan_off"          # Plan off: a description or a change, measured by its words
GATE_PLANNER_PLAN = "planner_plan"  # the planner's plan for one request, measured by that request
GATE_REVISED_PLAN = "revised_plan"  # a plan the planner revised: not measured (the user's choice)
GATE_EDITED_PLAN = "edited_plan"    # a plan the user wrote or edited: not measured


def plan_words(msgs) -> Optional[str]:
    """The one request (an idea, or a change after a build) the thread's
    latest plan was written from, when the planner wrote it — what the size
    gate measures for a Generate of it (main._plan_words). None after a
    revision and for a plan the user wrote or edited."""
    plan_at = next((i for i in range(len(msgs) - 1, -1, -1) if msgs[i].kind == "plan"), None)
    if plan_at is None or msgs[plan_at].role != "assistant":
        return None
    since = max((i for i, m in enumerate(msgs) if m.role == "assistant" and m.kind == "build"), default=-1) + 1
    requests = plan_requests(msgs[since:])
    return requests[0] if len(requests) == 1 else None


def plan_gate(msgs) -> Optional[str]:
    """How a build of the thread's latest plan (a Generate with neither text
    nor an edit) reaches the size gate: the same reading main._plan_words
    makes. A plan the user recorded is their Plan-off spec when their text
    comes right before it, else an edit. None with no plan in the thread."""
    at = next((i for i in range(len(msgs) - 1, -1, -1) if msgs[i].kind == "plan"), None)
    if at is None:
        return None
    if msgs[at].role != "assistant":
        before = msgs[at - 1] if at else None
        plan_off = before is not None and before.role == "user" and before.kind == "text"
        return GATE_PLAN_OFF if plan_off else GATE_EDITED_PLAN
    return GATE_PLANNER_PLAN if plan_words(msgs) is not None else GATE_REVISED_PLAN


def plan_framework(plan: str) -> Optional[str]:
    """The framework a plan's text commits to — the same detection
    _build_user_prompt applies to it, so this is what a build of the plan
    would actually target (None = whatever the dropdown says)."""
    return detect_framework(to_english(plan or "")["text"])


def change_framework(spec: str) -> Optional[str]:
    """The framework the newest "Requested change:" in a spec names, which
    plan_framework then reports (None when no change names one)."""
    return changed_framework(to_english(spec or "")["text"])


def _generation(db: Session, generation_id: Optional[int]) -> Optional[Generation]:
    return db.get(Generation, generation_id) if generation_id else None


def generations_for(db: Session, msgs, user_id: int) -> "dict[int, Generation]":
    """One query for every generation a thread's messages point at — only the
    ones `user_id` owns, so a message can never surface another user's files."""
    ids = {m.generation_id for m in msgs if m.generation_id}
    if not ids:
        return {}
    rows = db.query(Generation).filter(Generation.id.in_(ids), Generation.user_id == user_id).all()
    return {g.id: g for g in rows}


def _output(gen: Optional[Generation]) -> Optional[dict]:
    if gen is None or not gen.output:
        return None
    try:
        return json.loads(gen.output)
    except ValueError:
        return None


def latest_files(db: Session, msgs) -> "Optional[list[dict]]":
    """Files of the most recent successful BUILD in the thread — the resource
    an "Update script" build edits. None when nothing was built yet. Converts
    are never the base: the planner never sees their files (and plan_idea
    treats them as unrelated), so editing one would rewrite it toward a spec
    written for a different resource."""
    for m in reversed(msgs):
        if m.role == "assistant" and m.kind == "build" and m.generation_id:
            # The version the UI Preview shows now (an element edit or a new design).
            out = ui_versions.current_output(db, _generation(db, m.generation_id))
            if out and out.get("files"):
                return out["files"]
    return None


def _iso(dt: Optional[datetime]) -> Optional[str]:
    # Stored as naive UTC; the trailing Z lets the browser place it in local time.
    return dt.isoformat() + "Z" if dt else None


def serialize_message(db: Session, m: ChatMessage, user_id: int,
                      generations: "Optional[dict[int, Generation]]" = None,
                      versions: "Optional[dict]" = None) -> dict:
    """`generations` is generations_for()'s prefetch (and `versions`
    ui_versions.current_rows()' for them); without it the one generation is
    loaded on its own. Either way it is only shown to its owner. Its files are
    the version the UI Preview shows now; `ui_version` says which."""
    kind, content = m.kind, m.content or ""
    if kind == PENDING_KIND and _is_stale(m):
        kind, content = "error", STALE_PENDING_TEXT
    d = {
        "id": m.id, "role": m.role, "kind": kind, "content": content,
        "generation_id": m.generation_id, "created_at": _iso(m.created_at),
    }
    if kind == "plan":
        d["framework"] = plan_framework(content)
    if kind == first_build.QUESTIONS_KIND:
        questions = first_build.read_questions(content)
        if questions is not None:
            d["questions"] = questions
            d["content"] = questions["idea"]
    if kind == FIX_REQUEST_KIND:
        try:
            request = json.loads(content)
        except ValueError:
            request = None
        if isinstance(request, dict):
            d["fix_request"] = request
            d["content"] = request.get("error") or ""
    if generations is not None:
        gen = generations.get(m.generation_id)
    else:
        gen = _generation(db, m.generation_id)
        if gen is not None and gen.user_id != user_id:
            gen = None
    out = ui_versions.current_output(db, gen, versions)
    if out is not None:
        d["files"] = out.get("files") or []
        d["ui_version"] = out.get("ui_version") or 1
        d["title"] = out.get("title")
        d["framework"] = out.get("to_framework") or out.get("framework")
        d["resource_name"] = resource_name(out.get("title") or "", d["files"])
        d["credits_charged"] = gen.credits_charged
        if out.get("verification"):
            d["verification"] = out["verification"]
        # A build too big for one generation (2026-11-30): a core first
        # version, or written in parts — and what either left for later.
        if out.get("core"):
            d["core"] = True
        if out.get("parts"):
            d["parts"] = out["parts"]
        if out.get("left_out"):
            d["left_out"] = out["left_out"]
        if out.get("kind") == FIX_KIND:
            d["fix"] = {k: out.get(k) for k in ("summary", "changes", "unchanged_count", "other_files_count",
                                                 "source_name", "notes_file")}
    return d


def serialize_conversation(c: Conversation) -> dict:
    """`platform` only for a chat of another game than GTA V (platforms.GTA5)."""
    d = {"id": c.id, "title": c.title, "framework": c.framework, "tier": c.tier,
         "updated_at": _iso(c.updated_at)}
    if c.platform and c.platform != platforms.GTA5:
        d["platform"] = c.platform
    return d
