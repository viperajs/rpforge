"""
RP Forge — AI Generator + ScriptForge bridge
=============================================
AI Generator (lore/mission/npc/business) → local Ollama server at ai/serve.py:8001.
ScriptForge (script/chat/convert)        → Anthropic Claude API with prompt caching.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
from collections import Counter
import os
import importlib.util
from functools import lru_cache
from contextlib import contextmanager
from contextvars import ContextVar
import logging
import re
import httpx
from pathlib import Path
from typing import NamedTuple, Optional, Sequence
from dotenv import load_dotenv

from bg_translate import to_english
from script_preprocess import latest_nui_need, preprocess_description
from script_validator import (
    validate_script_files, has_usable_files,
    find_incomplete_files, find_missing_manifest_files, manifest_references,
)
from readme_generator import build_readme_file, build_fix_notes, FIX_NOTES_NAME
import admin_metrics
import build_parts
import build_size
import fix_edits
import fix_input
import handling_meta
import handling_tune
import install_notes
import lua_ascii
import nui_preview
import platforms
import security_scan
import sixm_build
import size_quote
import ui_kit
import verify_pipeline
from zip_extract import resource_root_prefix
from resource_name import resource_name, script_title
from model_tiers import (
    model_supports_temperature, model_max_tokens, model_effort, retry_max_tokens, tier_model, tier_for_model,
    tier_label, fix_max_tokens, fix_cost_limit_usd, fix_retry_max_tokens, usage_cost_usd, FIX_OTHER_NAMES_MAX_BYTES,
    ui_job_credits, ui_max_tokens, ui_model, ui_retry_max_tokens,
    HANDLING_MAX_TOKENS, handling_cost_limit_usd, handling_model, handling_retry_max_tokens,
    MAX_CONTINUATIONS, CONTINUATION_MIN_TOKENS, CONTINUE_PROMPT_TOKENS, SYSTEM_MESSAGE_MODELS,
    affordable_output_tokens,
    build_cost_cap_usd, build_retry_max_tokens, continuation_max_tokens, staged_code_tokens,
    staged_part_max_tokens, CONVERT_CODE_EXTENSIONS, convert_cost_cap_usd, convert_in_parts, convert_min_credits,
    QUESTIONS_MODEL, QUESTIONS_MAX_TOKENS, QUESTIONS_EFFORT,
)
import first_build
from script_prompt import framework_profile, generation_system_prompt, nui_design_prompt


class UnusableOutputError(RuntimeError):
    """Raised when the model responded but produced nothing usable (no parseable
    files / empty content / a single unstructured blob). Endpoints treat it like
    any other generation failure: recorded, surfaced to the user, never charged.

    Carries the `usage`/`model` of the (billable) call that produced the
    unusable output, so the admin cost view still sees the real Anthropic spend
    even though the user was not charged a credit. `category` names the kind of
    failure for generations.failure (main._failure_record); without one, the
    words of the reason decide."""

    def __init__(self, *args, usage: Optional[dict] = None, model: Optional[str] = None,
                 category: Optional[str] = None):
        super().__init__(*args)
        self.usage = usage
        self.model = model
        self.category = category

load_dotenv()

logger = logging.getLogger(__name__)

# Local inference server started by ai/serve.py
AI_SERVER = os.getenv("AI_SERVER_URL", "http://localhost:8001")

# Shared async HTTP client (reused across requests)
_client = httpx.AsyncClient(timeout=300.0)   # 300s — local inference can be slow, especially for scripts


def local_model_configured() -> bool:
    """Whether this deployment has a local inference server for the creative
    generators (lore, mission, NPC, business and the lore prompt builder): an
    AI_SERVER_URL in the environment, or a development run, where the default
    http://localhost:8001 is the one `python ai/serve.py` starts. A production
    deployment that sets none has no such server — Render runs only this API —
    and main refuses those endpoints up front (main._require_local_model)
    instead of holding a credit for a call that can only fail."""
    if (os.getenv("AI_SERVER_URL") or "").strip():
        return True
    return os.getenv("RPFORGE_ENV", "development").strip().lower() == "development"


async def _post(endpoint: str, payload: dict) -> dict:
    """POST to the local AI server and return the JSON result."""
    url = f"{AI_SERVER}{endpoint}"
    try:
        res = await _client.post(url, json=payload)
        res.raise_for_status()
        return res.json()
    except httpx.ConnectError:
        raise RuntimeError(
            f"Cannot reach local AI server at {AI_SERVER}. "
            "Start it with: python ai/serve.py"
        )
    except httpx.HTTPStatusError as e:
        detail = e.response.text
        raise RuntimeError(f"AI server error ({e.response.status_code}): {detail}")


async def generate_gang_lore(name: str, zone: str, style: str, tone: str) -> dict:
    return await _post("/generate/lore", {
        "name":  name,
        "zone":  zone,
        "style": style,
        "tone":  tone,
    })


async def generate_mission(mission_type: str, difficulty: str, players: str, setting: str) -> dict:
    return await _post("/generate/mission", {
        "mission_type": mission_type,
        "difficulty":   difficulty,
        "players":      players,
        "setting":      setting,
    })


async def generate_npc(role: str, personality: str, backstory_depth: str) -> dict:
    return await _post("/generate/npc", {
        "role":            role,
        "personality":     personality,
        "backstory_depth": backstory_depth,
    })


async def generate_business(business_type: str, is_front: bool, gang_name: str) -> dict:
    return await _post("/generate/business", {
        "business_type": business_type,
        "is_front":      is_front,
        "gang_name":     gang_name,
    })


# ─── Prompt-builder bridge (new flexible flow) ───────────────────────────────

async def classify_description(description: str) -> dict:
    return await _post("/generate/classify", {"description": description})


async def build_optimized_prompt(description: str, content_type: str, context: dict) -> dict:
    return await _post("/generate/build-prompt", {
        "description":  description,
        "content_type": content_type,
        "context":      context or {},
    })


async def generate_from_prompt(prompt: str, content_type: str, length: str, context: dict) -> dict:
    return await _post("/generate/from-prompt", {
        "prompt":       prompt,
        "content_type": content_type,
        "length":       length,
        "context":      context or {},
    })


@lru_cache(maxsize=1)
def _prompt_builder_spec():
    path = Path(__file__).resolve().parent.parent / "ai" / "prompt_builder_spec.py"
    spec = importlib.util.spec_from_file_location("rpforge_prompt_builder_spec", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_PLAN_REVISION_TEMPLATE = (
    "Current ScriptForge prompt:\n\n{previous_plan}\n\n"
    "Revise it with this change from the user: {revision}\n\n"
    "Return the COMPLETE revised prompt, not just the change."
)


def _plan_request(idea: str, framework: str, previous_plan: Optional[str] = None,
                  revision: Optional[str] = None,
                  classify_from: "Optional[list[str]]" = None,
                  images: "Optional[list[dict]]" = None,
                  recent_looks: "Sequence[ui_kit.Look]" = ()) -> "tuple[dict, dict, Optional[str], Optional[str]]":
    """Anthropic kwargs for one Prompt Builder call. A revision appends the
    current plan plus the requested change to the user turn.

    The resource type is classified from the idea plus every revision the user
    has asked for (`classify_from`, oldest first — the idea alone when absent),
    never from the planner's own prose. Read together, "add a HUD" can't turn an
    economic script display-only (its money words are still there), while "add
    payments" does lift a display-only HUD to the economic template — which,
    unlike DISPLAY-ONLY, requires server-side validation. A revision never
    ranks the type below the idea alone, nor below the type the current plan
    states on its first line: every plan states it there (_plan_result), so a
    type an earlier revision raised stays the floor even when the requests,
    read together again, say less ("give the reporter $100 cash", then "show
    a notification").

    When a turn has screenshots, the planner, which sees them, picks the type
    (the third value is then None) unless the words already say ECONOMIC, the
    top: the words' type, if any, is only the least it may pick (the fourth
    value). Python can't see a screenshot, and one incidental "notification"
    decided a shop screenshot DISPLAY-ONLY — no server.lua, no database —
    until 2026-10-10.

    `recent_looks` (main gives them only when the user's words say nothing
    about the look): the account's last UI looks, one line in the user turn —
    never the cached system block — so a UI plan picks another; _plan_result
    moves a plan that repeats one anyway (ui_kit.vary_plan)."""
    bg = to_english(idea)
    spec = _prompt_builder_spec()
    texts = [to_english(t)["text"] for t in (classify_from or [])] or [bg["text"]]
    floor = spec.plan_resource_type(previous_plan)
    resource_type = spec.classify_requests(texts, floor)
    type_floor = None
    if images and resource_type != spec.ECONOMIC:
        resource_type, type_floor = None, resource_type
    elif resource_type is None:
        resource_type = spec.UTILITY
    nui_now = latest_nui_need(texts)
    if nui_now is None:
        nui_now = _needs_nui("\n".join(texts))
    if nui_now is None:
        nui_now = bool(_needs_nui(previous_plan or ""))
    looks = tuple(look.label() for look in recent_looks) if nui_now and not images else ()
    user = spec.build_user_message(bg["text"], framework, resource_type, type_floor, looks)
    if previous_plan and revision:
        user += "\n\n" + _PLAN_REVISION_TEMPLATE.format(
            previous_plan=previous_plan, revision=to_english(revision)["text"])
    # A plan for a resource with an on-screen UI also fixes its look (a
    # "Look & feel" block the user can change for free before paying for a
    # build). The newest message that says anything about a UI decides; when
    # none does, the idea's kind (an inventory has one) and then the current
    # plan, so revising a UI plan keeps its block.
    nui = nui_now
    if images:
        # A screenshot of a UI: the plan describes its look for the build.
        nui = True
        user += "\n\n" + _PLAN_SCREENSHOT_NOTE
    kwargs = dict(
        model=PLAN_MODEL,
        max_tokens=plan_max_tokens(previous_plan if previous_plan and revision else None),
        system=(spec.build_system_prompt(resource_type, framework, nui=nui) if resource_type
                else spec.build_choice_system_prompt(framework, nui=nui, floor=type_floor)),
        messages=[{"role": "user", "content": _with_images(user, images)}],
    )
    return kwargs, bg, resource_type, type_floor


def _written_plan(raw: str, stop_reason: Optional[str], usage: dict, revising: bool = False) -> str:
    """The plan the planner wrote; raises when what it wrote is none."""
    raw = (raw or "").strip()
    # Cut off at plan_max_tokens: a first plan at its own budget (the next
    # revision gets room for the plan it re-writes), a revision of a long plan
    # (a big hand edit, a Plan-off spec grown by many changes) at the cap.
    if stop_reason == "max_tokens":
        advice = ("Shorten the plan, or ask for a smaller change at a time" if revising
                  else "Describe a smaller first version, then add the rest as changes")
        raise UnusableOutputError(f"the plan got too long to write in one go. {advice}",
                                  usage=usage, model=PLAN_MODEL)
    # What was written before a refusal is no plan to build from.
    if stop_reason == "refusal":
        raise UnusableOutputError("the planner declined to write this plan. Describe the script "
                                  "differently and try again", usage=usage, model=PLAN_MODEL)
    if not raw:
        raise UnusableOutputError("Prompt Builder returned empty or incomplete output",
                                  usage=usage, model=PLAN_MODEL)
    return raw


def _plan_result(raw: str, stop_reason: Optional[str], usage: dict, framework: str,
                 bg: dict, resource_type: Optional[str], revising: bool = False,
                 type_floor: Optional[str] = None, recent_looks: "Sequence[ui_kit.Look]" = ()) -> dict:
    spec = _prompt_builder_spec()
    prompt = spec.ensure_output_format(_written_plan(raw, stop_reason, usage, revising))
    # Every plan opens with its type, the floor of every later revision. It is
    # Python's once Python decided the type (a revision may have moved it up);
    # the planner's pick is read from the line it wrote. Until 2026-10-10 only
    # a pick got the line, so a type a revision had raised could drop again.
    resource_type = resource_type or spec.plan_resource_type(prompt)
    # A pick is never below what the user's words call for (_plan_request).
    resource_type = spec.at_least(resource_type, type_floor)
    if resource_type:
        prompt = spec.with_type_line(prompt, resource_type)
    # The user said nothing about the look: a UI plan that names a look the
    # account's last builds shipped with is moved off it here, in code (the
    # planner was told, but one more model call is never spent on it).
    if recent_looks:
        prompt = ui_kit.vary_plan(prompt, recent_looks, bg["text"])
    result = {
        "prompt": prompt, "framework": framework,
        "idea": bg["text"], "resource_type": spec.TYPE_LABELS.get(resource_type, resource_type),
        "model": PLAN_MODEL, "usage": usage,
    }
    if bg["translated"]:
        result["original_idea"] = bg["original"]
        result["translated_from"] = "bg"
    return result


async def expand_script_prompt(idea: str, framework: str, previous_plan: Optional[str] = None,
                               revision: Optional[str] = None) -> dict:
    """Expand via the configured Anthropic client; no local Ollama required."""
    kwargs, bg, resource_type, type_floor = _plan_request(idea, framework, previous_plan, revision)
    response = await _get_anthropic_client().messages.create(**kwargs)
    _track_call(resp=response)
    return _plan_result(_first_text(response), response.stop_reason, _usage_dict(response.usage),
                        framework, bg, resource_type, revising=bool(previous_plan and revision),
                        type_floor=type_floor)


async def _stream_sixm_plan(idea: str, previous_plan: Optional[str], revision: Optional[str]):
    """A GTA VI plan: SixM's own planner prompt (platforms.planner_prompt) and
    nothing of the FiveM planner — no resource type, no Look & feel rules, no
    format tail. Same model, budget and rules about what is a plan."""
    revising = bool(previous_plan and revision)
    system = [{"type": "text", "text": platforms.planner_prompt(), "cache_control": {"type": "ephemeral"}}]
    buffer = ""
    async with _get_anthropic_client().messages.stream(
            model=PLAN_MODEL, max_tokens=plan_max_tokens(previous_plan if revising else None), system=system,
            messages=[{"role": "user", "content": sixm_build.plan_prompt(idea, previous_plan, revision)}]) as stream:
        call = _track_call(stream)
        async for delta in stream.text_stream:
            buffer += delta
            yield "chunk", delta
        resp = call.resp = await stream.get_final_message()
    usage = _usage_dict(resp.usage)
    yield "done", {"prompt": _written_plan(buffer, resp.stop_reason, usage, revising),
                   "framework": sixm_build.FRAMEWORK, "idea": sixm_build.english(idea),
                   "platform": platforms.GTA6, "model": PLAN_MODEL, "usage": usage}


async def stream_expand_script_prompt(idea: str, framework: str, previous_plan: Optional[str] = None,
                                      revision: Optional[str] = None,
                                      classify_from: "Optional[list[str]]" = None,
                                      images: "Optional[list[dict]]" = None,
                                      recent_looks: "Sequence[ui_kit.Look]" = (),
                                      platform: Optional[str] = None):
    """Streaming twin of expand_script_prompt for the chat: yields ('chunk', str)
    as the plan is written, then one ('done', result). The final result's
    `prompt` is the authoritative text (ensure_output_format appends rules the
    streamed chunks don't contain). `images`: the screenshots of the turn.
    `platform`: platforms.GTA6 for a GTA VI plan (_stream_sixm_plan)."""
    if platform == platforms.GTA6:
        async for event in _stream_sixm_plan(idea, previous_plan, revision):
            yield event
        return
    recent_looks = () if images else tuple(recent_looks)
    kwargs, bg, resource_type, type_floor = _plan_request(idea, framework, previous_plan, revision,
                                                          classify_from, images, recent_looks)
    buffer = ""
    async with _get_anthropic_client().messages.stream(**kwargs) as stream:
        call = _track_call(stream)
        async for delta in stream.text_stream:
            buffer += delta
            yield "chunk", delta
        resp = call.resp = await stream.get_final_message()
    yield "done", _plan_result(buffer, resp.stop_reason, _usage_dict(resp.usage),
                               framework, bg, resource_type, revising=bool(previous_plan and revision),
                               type_floor=type_floor, recent_looks=recent_looks)


# ── The Plan step's questions (guided first build, 2026-12-10) ─────────────
#
# A vague first idea gets up to four questions before its plan (first_build.py).
# They are written by the cheapest model (model_tiers.QUESTIONS_MODEL), at low
# effort with thinking off and a short output budget: a few hundredths of a
# cent a call, never a credit. Like the Handling Tuner, the answer's shape is
# asked for in the prompt and as a JSON schema; an API that refuses the schema
# (a 400: nothing ran) gets the request without it from then on.
_questions_schema_refused = False


async def write_questions(idea: str, framework: str) -> "tuple[Optional[dict], dict]":
    """The question model's answer for `idea` (first_build.parse_answer: None
    when it holds no JSON object) and the call's usage. Raises what the call
    raises; the caller falls back to fixed questions."""
    global _questions_schema_refused
    # No cache breakpoint: the prompt is far under the shortest prefix the
    # API caches, so one would only make the request look cached.
    system = [{"type": "text", "text": first_build.SYSTEM_PROMPT}]
    messages = [{"role": "user", "content": first_build.user_message(idea, framework)}]
    kwargs = dict(model=QUESTIONS_MODEL, max_tokens=QUESTIONS_MAX_TOKENS, system=system,
                  effort=QUESTIONS_EFFORT, thinking={"type": "disabled"})
    if not _questions_schema_refused:
        try:
            raw, _, usage = await _claude_complete(
                messages, output_format={"type": "json_schema", "schema": first_build.answer_schema()}, **kwargs)
            return first_build.parse_answer(raw), usage
        except Exception as e:
            if getattr(e, "status_code", None) != 400:
                raise
            _questions_schema_refused = True
            logger.error("plan questions: the API refused the request with its JSON schema (%s); sending it "
                         "without the schema from now on", e)
    raw, _, usage = await _claude_complete(messages, **kwargs)
    return first_build.parse_answer(raw), usage


# ─── ScriptForge (Anthropic Claude API) ──────────────────────────────────────

_PROMPT_PATH = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "scriptforge_system.md"
_SCRIPTFORGE_MODEL = tier_model("standard")
# The chat's free planner (see _plan_request). It stayed on Sonnet 4.6 when
# Standard moved to Sonnet 5.5: Sonnet 5.5 thinks by default and that thinking
# would share the planner's output budget (truncating plans) and add spend to
# a free action. Sonnet 4.6 still accepts temperature, but the planner never sends it.
PLAN_MODEL = "claude-sonnet-4-6"
# The planner's output ceilings (plan_max_tokens). Plans are free (20 a day
# per account), so the ceiling is what a zero-credit account can spend. A
# first plan is written from a short idea: 4096 tokens, as since 2026-09-11
# (a typical plan is 1-2k). A revision re-writes the complete plan it
# revises: a hand edit of up to main.MAX_PLAN_CHARS (~4k tokens) or a
# Plan-off spec grown by "Requested change:" lines, plus the change, so it
# gets room for that plan, up to PLAN_MAX_TOKENS: the cap of every plan call
# and the admin cost table's plan-call ceiling. Under _NONSTREAMING_MAX_TOKENS
# for the non-streaming /generate/expand-prompt.
PLAN_FIRST_MAX_TOKENS = 4096
PLAN_MAX_TOKENS = 8192
# A revision's room: the plan it re-writes, estimated from its length (a real
# plan runs ~3.9 characters a token; 3 leaves room for identifiers and
# config keys), plus what the change may add.
_PLAN_CHARS_PER_TOKEN = 3
PLAN_REVISION_HEADROOM = 2048


def plan_max_tokens(previous_plan: Optional[str] = None) -> int:
    """The planner's max_tokens: PLAN_FIRST_MAX_TOKENS for a first plan; for a
    revision, room to re-write `previous_plan` plus the change, never less than
    a first plan gets nor more than PLAN_MAX_TOKENS."""
    if not previous_plan:
        return PLAN_FIRST_MAX_TOKENS
    rewrite = -(-len(previous_plan) // _PLAN_CHARS_PER_TOKEN)
    return min(PLAN_MAX_TOKENS, max(PLAN_FIRST_MAX_TOKENS, rewrite + PLAN_REVISION_HEADROOM))


# Per-model output ceilings live in model_tiers (single source of truth); the
# request's max_tokens comes from model_max_tokens(model). Above this threshold
# the Anthropic SDK requires streaming (its non-streaming timeout guard raises a
# ValueError for max_tokens whose expected runtime exceeds 10 min ≈ 21333 tokens
# at 128k/hr). So anything larger is streamed; smaller stays non-streaming.
_NONSTREAMING_MAX_TOKENS = 21333
_TEMPERATURE = 0.2
_EXT_LANG = {"lua": "lua", "js": "javascript", "html": "html", "css": "css", "sql": "sql", "md": "markdown"}

_anthropic_client = None
_system_blocks = None
_generation_framework = ContextVar("scriptforge_generation_framework", default=None)
# Does the generation in this task have an on-screen NUI? Set alongside
# _generation_framework by _prompt_profile; adds the NUI design module.
_generation_nui = ContextVar("scriptforge_generation_nui", default=False)
# Did the user attach screenshots (Screenshot → script)? Adds SCREENSHOT_RULE.
_generation_images = ContextVar("scriptforge_generation_images", default=False)


class PlatformRequest(NamedTuple):
    """A generation for another platform than GTA V: which one, and the text
    its system prompt is picked from (platforms.system_blocks)."""
    platform: str
    text: str


# The platform of the generation in this task, None for GTA V (FiveM) — whose
# prompts, checks and wording are then exactly what they were before there was
# another one. Set by _prompt_profile, so a continuation, a refused call sent
# again and the correction all see the same platform's prompt and no other's.
_generation_platform: "ContextVar[Optional[PlatformRequest]]" = ContextVar("scriptforge_generation_platform",
                                                                           default=None)


def _is_sixm() -> bool:
    """Whether the generation in this task is a GTA VI (SixM) one."""
    request = _generation_platform.get()
    return request is not None and request.platform == platforms.GTA6


class KitUse(NamedTuple):
    """A generation whose UI is built on the UI kit (ui_kit): the bases its
    prompt documents, for an update the kit file the resource already has
    (given back as it is: its owner may have edited it), the look the build
    writes (ui_kit.Look: theme, accent, each base's layout — named in the
    build's request, so no name is left for the model to map) and whether the
    resource's own kit is the first version (an update keeps its markup)."""
    bases: "tuple[str, ...]"
    existing: Optional[dict] = None
    look: "Optional[ui_kit.Look]" = None
    first: bool = False


# The UI kit this generation builds on, None for a UI without one (a
# screenshot rebuild, a resource from before the kit) — then the build gets
# the older design module, rules without a stylesheet.
_generation_kit: "ContextVar[Optional[KitUse]]" = ContextVar("scriptforge_generation_kit", default=None)

# Screenshot → script (2026-10-08): the build's extra system block when the
# user attached screenshots — after the cached blocks, so they stay cached.
SCREENSHOT_RULE = ("The user attached a screenshot of a UI. Rebuild its layout, structure, colors and flow as "
                   "original html/css/js plus the Lua it needs. Do not copy logos, brand names, watermarks or "
                   "author credits from the image; use neutral placeholder names.")
# The free planner gets the screenshots too, with the same rule in its turn.
_PLAN_SCREENSHOT_NOTE = ("The user attached a screenshot of the UI they want. Describe its layout, structure, colors "
                         "and flow in the plan (in its Look & feel block) so the build can rebuild it as original "
                         "html/css/js plus the Lua it needs. Do not copy logos, brand names, watermarks or author "
                         "credits from the image; use neutral placeholder names — never name the shop, the "
                         "resource or anything in it after a name you can read in the screenshot. Nor a name "
                         "built from one, in event prefixes, resource names and SQL tables too (a ZEPHYRMART logo "
                         "rules out zephyrstore, zmart and zephyr:server:buy).")
# The build's turn, right after the screenshots. The names it reads in them
# come first, on one line, so _complete_validated can check that none of them
# reached the files: in live runs a build sometimes named the whole resource
# after the logo in the screenshot, the system rule notwithstanding. That check
# only knows the names themselves; a form built from one ('megastore:server:
# purchase' from a MEGAMART logo, a live plan) is ruled out in words, here and
# in the planner's note.
SCREENSHOT_TURN_NOTE = (
    "The image(s) above are screenshots of the UI to rebuild. Before the first file, write one line:\n"
    "SCREENSHOT NAMES: <every store, brand, server, product or author name you can read in them — logos, titles, "
    "watermarks, credits, web addresses — separated by semicolons, or none>\n"
    "None of those names may appear anywhere in the resource: not in the UI, Config, event or resource names, SQL "
    "tables, comments or the README. Nor may a name built from one, in event prefixes, resource names and SQL "
    "tables too (a ZEPHYRMART logo rules out zephyrstore, zmart and zephyr:server:buy). "
    "Use a neutral placeholder name of your own instead (e.g. Corner Store). "
    "Ordinary words on the screen (Food, Cart, Cash, Buy) are fine to keep."
)
_SCREENSHOT_NAMES_RE = re.compile(r"^[ \t>*_`#-]*SCREENSHOT NAMES[*_` \t]*:[ \t]*(.*)$", re.IGNORECASE | re.MULTILINE)
# Words a model might list although they name nothing. A label made only of
# them (and numbers, and a possessive 's) stays allowed: General Store, Food &
# Drinks, Add to Cart, Today's Deals, Pawn Shop. Screen and shop words, and the
# kinds of shop a server has, only — a server's name (Sunset City RP) or a
# made-up logo (MEGAMART, Mega Mart) has a word of its own and is still checked.
_GENERIC_UI_WORDS = frozenset({
    "none", "n/a", "a", "an", "the", "and", "of", "to", "for", "your", "my", "all", "with", "per", "now",
    "shop", "shops", "store", "stores", "market", "supermarket", "general", "menu", "cart", "basket", "bag",
    "cash", "bank", "card", "wallet", "money", "balance", "payment", "pay", "buy", "sell", "purchase", "order",
    "orders", "checkout", "total", "subtotal", "tax", "price", "prices", "cost", "amount", "quantity", "qty",
    "items", "item", "products", "product", "goods", "stock", "inventory", "category", "categories", "catalog",
    "catalogue", "featured", "popular", "new", "sale", "deals", "offers", "special", "specials", "daily",
    "history", "receipt", "summary", "details", "info", "help", "settings", "options", "account", "profile",
    "player", "players", "home", "search", "filter", "add", "remove", "confirm", "cancel", "close", "back",
    "next", "previous", "continue", "ok", "yes", "no", "clear", "empty", "free", "owned", "sold", "out", "use",
    "equip", "craft", "crafting", "rent", "withdraw", "deposit", "transfer", "status", "level",
    "food", "foods", "drinks", "drink", "beverages", "snacks", "groceries", "grocery", "fruit", "alcohol",
    "liquor", "tobacco", "tools", "hardware", "electronics", "weapons", "weapon", "ammunition", "ammo", "melee",
    "pistols", "rifles", "shotguns", "attachments", "armor", "armour", "clothing", "clothes", "accessories",
    "medical", "medicine", "pharmacy", "supplies", "materials", "parts", "equipment", "gear", "vehicles", "cars",
    "misc", "miscellaneous", "other", "utility", "furniture", "fishing", "hunting", "mining",
    "vehicle", "car", "tool", "snack", "accessory", "pistol", "rifle", "shotgun", "attachment", "deal", "offer",
    "part", "material", "today", "shopping", "convenience", "gun", "guns", "pawn", "gas", "station", "black",
    "job", "jobs", "center", "centre", "police", "armory", "armoury", "barber", "boat", "boats", "fish",
    "dealership", "dealer", "garage", "mechanic",
})


def _generic_label(name: str) -> bool:
    if name.lower() in _GENERIC_UI_WORDS:
        return True
    words = re.findall(r"[^\W_]+", re.sub(r"['’]s\b", "", name.lower()))
    return bool(words) and all(w in _GENERIC_UI_WORDS or w.isdigit() for w in words)


def screenshot_names(raw: str) -> "list[str]":
    """The names a build said it read in the user's screenshots (its
    SCREENSHOT NAMES line), minus labels made only of ordinary screen and shop
    words and anything under 3 characters. [] when the line is missing or says
    none."""
    m = _SCREENSHOT_NAMES_RE.search(raw or "")
    if not m:
        return []
    names = []
    for part in re.split(r"[;,]", m.group(1)):
        name = part.strip().strip("`'\"*_[]()").strip()
        if len(name) >= 3 and not _generic_label(name):
            names.append(name)
    return list(dict.fromkeys(names))


# Names that belong to FiveM itself — frameworks, their resources, the platform
# — which the code needs whatever a screenshot shows: a store banner reading
# "QBCore | ESX" made every QBCore build fail the check. Compared without case,
# spaces or punctuation; `qb-*`, `qbx_*`, `ox_*`, `es_*`/`esx_*` resources too.
# Not Tebex: no resource needs it, and in a screenshot it is the author's store
# link (tebex.io/xxscripts) — an author credit. A Tebex shop is the user's word.
_PLATFORM_NAMES = frozenset({
    "qbcore", "qb", "qbox", "qbx", "qbxcore", "esx", "esxlegacy", "esextended", "vrp", "ndcore", "oxcore",
    "oxlib", "oxmysql", "mysqlasync", "polyzone", "pmavoice", "fivem", "cfx", "cfxre", "redm", "gta", "gtav",
    "gta5", "gtaonline", "grandtheftauto", "lua", "nui",
})
_PLATFORM_RESOURCE_RE = re.compile(r"^(?:qb|qbx|ox|es|esx|nd)[-_][A-Za-z0-9]", re.IGNORECASE)
# Businesses and places of the game world: servers name their jobs, shops,
# items and blips after them (a Burger Shot job is 'burgershot' everywhere).
_GAME_WORLD_NAMES = frozenset({
    "burgershot", "beanmachine", "cluckinbell", "pizzathis", "tacobomb", "upnatom", "popsdiner", "tequilala",
    "vanillaunicorn", "bahamamamas", "yellowjack", "henhouse", "pearls", "ltd", "ltdgasoline", "247",
    "twentyfourseven", "robsliquor", "ammunation", "binco", "suburban", "ponsonbys", "lossantoscustoms",
    "lscustoms", "bennys", "bennysoriginalmotorworks", "premiumdeluxemotorsport", "pdm", "legendarymotorsport",
    "sandersmotorcycles", "fleeca", "mazebank", "pacificstandard", "blainecountysavings", "lifeinvader",
    "weazelnews", "downtowncabco", "gopostal", "postop", "globeoil", "xero", "ron", "sprunk", "ecola",
    "pisswasser", "cherenkov", "pillbox", "pillboxhill", "pillboxmedical", "missionrow", "sandyshores",
    "paletobay", "lossantos", "sanandreas", "blainecounty", "vinewood", "delperro", "vespucci", "rockfordhills",
    "grovestreet", "cayoperico", "diamondcasino", "lspd", "lssd", "bcso", "sasp", "fib", "iaa", "noose",
    "merryweather", "bugstars", "digitalden",
})


# A web address in a screenshot — an author's store link, a server's site:
# the site and the account in it are names too, so 'tebex.io/xxscripts'
# also rules out 'Tebex' and 'xxscripts' alone. A dotted name that ends in
# no common domain ('Mega.Mart') is no address.
_WEB_ADDRESS_RE = re.compile(
    r"(?:https?://)?((?:[a-z0-9-]+\.)+(?:com|net|org|io|gg|co|me|dev|app|store|shop|xyz|tv|gl|ly|to|cc|pro|info|"
    r"biz|site|online|link|uk|de|fr|nl|eu|us|ca|au|ru|bg|pl|es|it|se|dk|fi|ch|at|be|cz|pt|br))(?![a-z0-9-])"
    r"((?:/[^\s/?#]+)*)", re.IGNORECASE)
# Web services a resource's code uses whatever a screenshot shows (Discord
# webhooks, GitHub version checks, YouTube links a music resource plays,
# Google Fonts and the CDNs a page loads from) and the parts of a host that
# name no one (www, api, cdn, fonts...): never a name taken from an address.
# The account in one is: discord.gg/megamart and xxscripts.github.io still
# rule out megamart and xxscripts.
_WEB_SERVICE_NAMES = frozenset({
    "discord", "discordapp", "github", "githubusercontent", "gitlab", "youtube", "youtu", "google", "googleapis",
    "gstatic", "cloudflare", "jsdelivr", "cdnjs", "unpkg", "fontawesome", "imgur",
    "www", "api", "cdn", "fonts", "raw", "media", "static", "images", "img", "gist", "docs", "assets", "files",
    "web", "mail",
})


def _name_forms(name: str) -> "list[str]":
    """`name`, then the site and account names of each web address in it."""
    forms = [name]
    for m in _WEB_ADDRESS_RE.finditer(name):
        labels = m.group(1).split(".")[:-1]
        for part in labels + [s.lstrip("@~") for s in m.group(2).split("/")]:
            if (len(part) >= 3 and part.lower() not in _WEB_SERVICE_NAMES and not part.isdigit()
                    and not _generic_label(part) and part.lower() not in (f.lower() for f in forms)):
                forms.append(part)
    return forms


def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _name_pattern(name: str):
    """`name` as a whole word — also written together, with underscores or
    with dashes (MEGA MART → megamart, mega_mart, mega-mart)."""
    variants = {name, re.sub(r"\s+", "", name), re.sub(r"\s+", "_", name), re.sub(r"\s+", "-", name)}
    return re.compile("|".join(rf"(?<![A-Za-z0-9]){re.escape(v)}(?![A-Za-z0-9])" for v in variants),
                      re.IGNORECASE)


# What a user writes right before a name they want gone: "rename MEGAMART to
# Corner Store", "Do not use the name MEGAMART", "without the MEGAMART logo",
# "instead of MEGAMART", and in Bulgarian "без", "вместо", "преименувай"…
# Only these words, then at most "the name", "logo" and the like: "rename the
# shop to MEGAMART" and "don't change the MEGAMART name" still want it.
_UNWANTED_BEFORE_RE = re.compile(
    r"\b(?:rename|replace|remove|delete|drop|avoid|without|instead\s+of|rather\s+than|get\s+rid\s+of|not|no|never|"
    r"(?:don['’]?t|do\s+not|never|stop)\s+(?:want|use|using|put|show|write|copy|include|keep|add|call\s+it|name\s+it)|"
    r"без|вместо|премахни|махни|преименувай|не\s+(?:искам|използвай|слагай|пиши|показвай|копирай))"
    r"(?:\s+(?:the|a|an|any|that|this|its|name|names|word|brand|logo|text|title|label|watermark|credit|called|named))*"
    r"\s*[\"'“‘«(]*$", re.IGNORECASE)
# ...unless that word is itself negated: "don't remove MEGAMART" wants it.
_NEGATED_RE = re.compile(r"(?:\bnot|\bnever|n['’]t|\bне)\s+$", re.IGNORECASE)


def _wanted(pattern, text: str) -> int:
    """How often `text` writes the name `pattern` finds as one it wants — not
    only to ask for it to go."""
    count = 0
    for m in pattern.finditer(text or ""):
        before = text[max(0, m.start() - 80):m.start()]
        ban = _UNWANTED_BEFORE_RE.search(before)
        if not ban or _NEGATED_RE.search(before[:ban.start()]):
            count += 1
    return count


# A copied screenshot name's validation error ends with the correction turn's
# instruction. The user never gets the code to replace it in, so a build
# refused for one tells them what they can do instead (failed_validation): a
# name they write themselves is theirs (own_words).
_COPIED_NAME_FIX = ("the screenshot's store, brand and author names must not be copied. Replace it everywhere (UI, "
                    "Config, event and resource names, SQL tables, comments, README) with a neutral placeholder name "
                    "of your own.")
_COPIED_NAME_ADVICE = ("A build never copies a store, brand or author name it reads in a screenshot. If the name is "
                       "yours, write it in your message and build again; otherwise try again, or crop the name out "
                       "of the screenshot.")


def copied_screenshot_names(files: "list[dict]", names: "list[str]", own_words: str = "",
                            plan_edits: "Sequence[tuple[str, str]]" = ()) -> "list[str]":
    """Validation errors for each screenshot name found in a file's content or
    path — except names the user wrote themselves and FiveM's own: frameworks
    and resources, and the game world's businesses and places.

    `own_words`: text whose names are the user's — their messages, and on an
    update the resource being updated. `plan_edits`: (a plan the user sent, the
    plan it replaced) pairs — a name their version holds more often than the
    one before it is one they typed, whole or in part; a name the planner wrote
    stays the planner's. A name the user only wrote to ask for it to go
    ("rename MEGAMART to Corner Store") is not theirs (_wanted)."""
    def theirs(form: str, pattern) -> bool:
        plain = _plain(form)
        if plain in _PLATFORM_NAMES or plain in _GAME_WORLD_NAMES or _PLATFORM_RESOURCE_RE.match(form):
            return True
        if own_words and _wanted(pattern, own_words):
            return True
        return any(_wanted(pattern, mine) > _wanted(pattern, before or "") for mine, before in plan_edits)

    errors = []
    for name in names:
        hits, seen_as = [], []
        for i, form in enumerate(_name_forms(name)):
            pattern = _name_pattern(form)
            if theirs(form, pattern):
                if i == 0:
                    break                     # the user's own address: its site and account are theirs too
                continue
            found = [f["name"] for f in files
                     if pattern.search(f.get("content") or "") or pattern.search(f.get("name") or "")]
            if found and i:
                seen_as.append(form)
            hits += [f for f in found if f not in hits]
        if hits:
            as_ = f" (as {', '.join(repr(f) for f in seen_as)})" if seen_as else ""
            errors.append(f"'{name}' is a name from the screenshot and appears in {', '.join(hits[:4])}{as_} — "
                          + _COPIED_NAME_FIX)
    return errors


def failed_validation(errors: "list[str]") -> str:
    """The UnusableOutputError message for a resource that still fails
    validation after the correction attempt. A copied screenshot name is told
    without the correction turn's instruction, and the advice comes once."""
    told = [e[:-len(_COPIED_NAME_FIX)].rstrip(" —") if e.endswith(_COPIED_NAME_FIX) else e for e in errors]
    message = "the generated code failed validation after the correction attempt — " + "; ".join(told)
    if told != errors:
        message += ". " + _COPIED_NAME_ADVICE
    return message


@contextmanager
def _prompt_profile(framework: str, nui: bool, images: bool = False, kit: Optional[KitUse] = None,
                    platform: Optional[PlatformRequest] = None):
    """Select the focused system prompt for every model call made inside: the
    framework's profile, plus the UI block when `nui` — the UI kit's when
    `kit`, else the design module — and the screenshot rule when `images`.
    Correction calls of the same generation therefore see the same prompt.
    `platform`: another platform's own prompt instead of all of these."""
    platform_token = _generation_platform.set(platform)
    fw_token = _generation_framework.set(framework)
    nui_token = _generation_nui.set(bool(nui))
    img_token = _generation_images.set(bool(images))
    kit_token = _generation_kit.set(kit if nui else None)
    try:
        yield
    finally:
        _reset_in_own_context(_generation_kit, kit_token)
        _reset_in_own_context(_generation_images, img_token)
        _reset_in_own_context(_generation_nui, nui_token)
        _reset_in_own_context(_generation_framework, fw_token)
        _reset_in_own_context(_generation_platform, platform_token)


def _reset_in_own_context(var: ContextVar, token) -> None:
    """Undo a _prompt_profile set(). A build stream whose consumer stopped at
    its 'done' event, or broke off mid-loop, is left suspended inside the
    profile, and asyncio closes it from a task of its own: another Context,
    where the token can't be used (ValueError) and there is nothing to undo —
    the value lives in the Context of the task that let the stream go. Before,
    that ValueError went into a task nobody awaits ("Task exception was never
    retrieved")."""
    try:
        var.reset(token)
    except ValueError:
        pass


def image_blocks(images: "Optional[list[dict]]") -> "list[dict]":
    """Claude image content blocks for screenshots ([{media_type, data}],
    image_store rows' bytes), in the order they were attached."""
    return [{"type": "image", "source": {"type": "base64", "media_type": img["media_type"],
                                         "data": base64.standard_b64encode(img["data"]).decode("ascii")}}
            for img in images or []]


def _with_images(text: str, images: "Optional[list[dict]]", note: Optional[str] = None):
    """A user turn: just the text, or the screenshots first, then `note` (the
    build's screenshot instructions), then the text."""
    if not images:
        return text
    return image_blocks(images) + ([{"type": "text", "text": note}] if note else []) + [{"type": "text", "text": text}]


def _needs_nui(text: str) -> Optional[bool]:
    """True/False when the text says whether the resource has an NUI, None when
    it says neither: the detector that writes the build prompt's "needs an NUI"
    hint (script_preprocess; an explicit "no UI" wins)."""
    return preprocess_description(text or "", "QBCore")["needs_nui"]


def wants_nui_design(text: str, files: "Optional[list[dict]]" = None) -> bool:
    """Whether a build gets the NUI design module: the request needs an NUI,
    or, when the text says neither, it is a plan with a "Look & feel" block
    (written only for UI resources) or the resource being edited already
    ships an HTML page."""
    needs = _needs_nui(text)
    if needs is not None:
        return needs
    if "Look & feel:" in (text or ""):
        return True
    return any((f.get("name") or "").lower().endswith((".html", ".htm")) for f in files or [])


def kit_use(text: str, files: "Optional[list[dict]]" = None, images: bool = False,
            recent: "Sequence[ui_kit.Look]" = ()) -> Optional[KitUse]:
    """The UI kit a build with an on-screen UI starts from, None when it gets
    the design module instead: a screenshot rebuild (it recreates another
    UI's look), or an update of a resource whose page was built before the kit
    (an update re-emits every file; moving its UI onto the kit would restyle
    what the user did not ask to change).

    The look: what the plan or the words name (ui_kit.named_look: a
    "Requested change" naming another style wins), else, for an update, the
    look the page already has; the rest is picked by what fits the words and,
    with `recent` (the account's last looks, given only when the user said
    nothing about the look), so that it repeats none of them."""
    if images:
        return None
    existing = ui_kit.find(files)
    named = ui_kit.named_look(text)
    if existing is not None:
        asked = ui_kit.bases_for(text, default=())
        used = ui_kit.bases_in(files)
        bases = tuple(b for b in ui_kit.BASES if b in asked or b in used)
        if ui_kit.kit_version(existing) < 2:
            return KitUse(bases, existing, first=True)
        current = ui_kit.look_of(files)
        look = ui_kit.pick_look(bases, text, (), named.over(ui_kit.as_named(current)))
        return KitUse(bases, existing, look)
    if any((f.get("name") or "").lower().endswith((".html", ".htm")) for f in files or []):
        return None
    bases = ui_kit.bases_for(text)
    return KitUse(bases, None, ui_kit.pick_look(bases, text, recent, named))


def _with_look(prompt: str, kit: Optional[KitUse]) -> str:
    """A build's request with its UI kit look line (ui_kit.look_line), when
    it has a kit page."""
    line = ui_kit.look_line(kit.look, kit.first) if kit is not None else ""
    return f"{prompt}\n\n{line}" if line else prompt


def _straightened(files: "list[dict]") -> "list[dict]":
    """The model's Lua with typographic punctuation in code put right
    (lua_ascii): an em dash where a comment's `--` belongs, curly quotes
    around a string. Generation #266 failed twice on one such dash, the
    correction retry writing it again. Every flow that reaches
    _complete_validated — build, update, screenshot, convert — goes through it
    before the validator and the compiler see the files."""
    files, changed = lua_ascii.straighten_files(files)
    if changed:
        logger.info("scriptforge.ascii_pass %s", changed)
    return files


def _with_kit(files: "list[dict]") -> "list[dict]":
    """A generation's parsed files with the UI kit its page links (ui_kit.attach)
    — the model never writes that file. Unchanged outside a kit build."""
    kit = _generation_kit.get()
    return ui_kit.attach(files, kit.existing) if kit is not None else files


def _load_system_prompt() -> list[dict]:
    request = _generation_platform.get()
    if request is not None:
        # Its files only: nothing below — FiveM's profiles, UI kit, design
        # module, screenshot rule — is ever added to them.
        blocks = [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}
                  for text in platforms.system_blocks(*request)]
        logger.info("scriptforge.prompt mode=platform platform=%s bytes=%s", request.platform,
                    sum(len(b["text"].encode("utf-8")) for b in blocks))
        return blocks
    framework = _generation_framework.get()
    if framework is not None:
        prompt = generation_system_prompt(framework)
        blocks = [{"type": "text", "text": prompt,
                   "cache_control": {"type": "ephemeral"}}]
        # A second block with its own breakpoint: the common prompt above stays
        # a shared cache entry for UI and non-UI builds of the same framework.
        if _generation_nui.get():
            kit = _generation_kit.get()
            text = (ui_kit.build_prompt(kit.bases, ui_kit.prompt_layouts(kit.bases, kit.look)) if kit
                    else nui_design_prompt())
            blocks.append({"type": "text", "text": text,
                           "cache_control": {"type": "ephemeral"}})
        # After the last breakpoint: a build with screenshots still reads the
        # cached blocks above.
        if _generation_images.get():
            blocks.append({"type": "text", "text": SCREENSHOT_RULE})
        logger.info("scriptforge.prompt mode=focused framework=%s nui=%s kit=%s images=%s bytes=%s",
                    framework, _generation_nui.get(), ",".join(_generation_kit.get().bases) if _generation_kit.get() else "-",
                    _generation_images.get(),
                    sum(len(b["text"].encode("utf-8")) for b in blocks))
        return blocks
    global _system_blocks
    if _system_blocks is None:
        try:
            text = _PROMPT_PATH.read_text(encoding="utf-8")
        except FileNotFoundError:
            raise RuntimeError(
                f"ScriptForge system prompt missing at {_PROMPT_PATH}. "
                "Restore ai/prompts/scriptforge_system.md."
            )
        _system_blocks = [{
            "type": "text",
            "text": text,
            "cache_control": {"type": "ephemeral"},
        }]
    return _system_blocks


def _get_anthropic_client():
    global _anthropic_client
    if _anthropic_client is None:
        if not os.getenv("ANTHROPIC_API_KEY"):
            raise RuntimeError(
                "ANTHROPIC_API_KEY not set. Add it to backend/.env to use ScriptForge."
            )
        from anthropic import AsyncAnthropic
        _anthropic_client = AsyncAnthropic()
    return _anthropic_client


# ── Size quotes: a request counted before it runs (2026-12-07) ───────────────
#
# Convert, Fix my script and a build sent with screenshots are priced from the
# tokens their request really holds (size_quote.py, pricing.py's config).
# Anthropic's count_tokens endpoint counts them — the system prompt, the text
# and the images, by the model's own tokenizer — and is free: nothing is
# generated and nothing is billed. The count is kept by the request's hash, so
# the quote the page asks for and the turn that follows count once.

COUNT_TIMEOUT_SECONDS = 15
_TOKEN_COUNTS_KEPT = 256
_token_counts: "dict[str, int]" = {}
# Tokens one screenshot is taken as when the endpoint cannot be reached
# (1568 px on the long side at Anthropic's width × height / 750).
_FALLBACK_IMAGE_TOKENS = 2000


def _request_key(model: str, messages: list, system) -> str:
    digest = hashlib.sha256()
    digest.update(json.dumps([model, system, messages], sort_keys=True, ensure_ascii=False).encode("utf-8"))
    return digest.hexdigest()


async def count_request_tokens(model: str, messages: list, system=None) -> Optional[int]:
    """The input tokens of this request as the API counts them, or None when
    it cannot be counted now (no key, an outage, a timeout) — the caller then
    estimates from bytes and says so (size_quote.Quote.exact)."""
    key = _request_key(model, messages, system)
    if key in _token_counts:
        return _token_counts[key]
    try:
        kwargs = {"model": model, "messages": messages}
        if system:
            kwargs["system"] = system
        counted = await asyncio.wait_for(_get_anthropic_client().messages.count_tokens(**kwargs),
                                         COUNT_TIMEOUT_SECONDS)
        tokens = int(counted.input_tokens)
    except Exception as e:  # never a reason to refuse a run: the quote falls back
        logger.warning("count_tokens unavailable (%s: %s); the quote is estimated from bytes",
                       type(e).__name__, str(e)[:200])
        return None
    if len(_token_counts) >= _TOKEN_COUNTS_KEPT:
        _token_counts.pop(next(iter(_token_counts)))
    _token_counts[key] = tokens
    return tokens


def _fallback_request_tokens(part) -> int:
    """A request part's tokens from its bytes (size_quote.fallback_tokens): a
    string, or a list of messages or of text and image blocks."""
    if isinstance(part, str):
        return size_quote.fallback_tokens(len(part.encode("utf-8")))
    total = 0
    for block in part or []:
        if "content" in block:          # a message
            total += _fallback_request_tokens(block["content"])
        elif block.get("type") == "image":
            total += _FALLBACK_IMAGE_TOKENS
        else:
            total += size_quote.fallback_tokens(len((block.get("text") or "").encode("utf-8")))
    return total


_COUNT_PROBE = [{"role": "user", "content": "."}]


async def system_tokens(model: str, system) -> Optional[int]:
    """The tokens a system prompt adds to a request on `model`: a one-word
    request counted with it and without it (kept, so once per prompt)."""
    if not system:
        return 0
    with_system, bare = await asyncio.gather(count_request_tokens(model, _COUNT_PROBE, system),
                                             count_request_tokens(model, _COUNT_PROBE))
    return None if with_system is None or bare is None else max(0, with_system - bare)


async def quote_tokens(model: str, system, messages: list) -> "tuple[int, int, bool]":
    """(the system prompt's tokens, the user's content's, exact) — what a size
    quote is made of. `exact` False: estimated from bytes."""
    content, prompt = await asyncio.gather(count_request_tokens(model, messages), system_tokens(model, system))
    if content is None or prompt is None:
        return _fallback_request_tokens(system or []), _fallback_request_tokens(messages), False
    return prompt, content, True


class QuoteRequest(NamedTuple):
    """A run's request as it will be sent, for its quote."""
    system: list
    messages: list
    files: int
    lines: int
    steps: int = 1      # the calls of a resource converted file by file
    written_share: float = 1.0   # the share of the content the model writes back (size_quote.make)


def convert_quote_request(code: str, from_framework: str, to_framework: str, note: str = "") -> QuoteRequest:
    """The request a conversion of `code` sends: the converter's system prompt
    and its one user turn, as stream_convert_script builds them. A whole
    resource past one call (model_tiers.convert_in_parts) is converted file by
    file: `steps` is how many calls that takes, each re-reading the source."""
    files_in, _ = _convert_input(code)
    if files_in:
        prompt = _multi_convert_prompt(files_in, from_framework, to_framework, note)
        files, lines = len(files_in), size_quote.shown_lines(files_in)
        steps, written = 1, 1.0
        if convert_in_parts(convert_lines(code)):
            # File by file, only .lua and .js go to the model: SQL, HTML, CSS
            # and JSON are read with the source and come back as sent.
            converted = [f for f in files_in if f["name"].lower().endswith(CONVERT_CODE_EXTENSIONS)]
            steps = len(convert_parts(converted))
            size = sum(len((f.get("content") or "").encode("utf-8")) for f in files_in)
            written = sum(len((f.get("content") or "").encode("utf-8")) for f in converted) / size if size else 1.0
    else:
        prompt = _single_convert_prompt(code, from_framework, to_framework, note)
        files, lines, steps, written = 1, code.count("\n") + (1 if code and not code.endswith("\n") else 0), 1, 1.0
    return QuoteRequest(_load_system_prompt(), [{"role": "user", "content": prompt}], files, lines, max(1, steps),
                        written)


# What the model is told when one part of a resource is converted on its own
# (size_quote.part_groups): the files it cannot see are converted separately.
CONVERT_PART_NOTE = ("This is one part ({part}) of a larger resource; its other files are converted separately. "
                     "Keep every event, callback and export name exactly as it is.")


def convert_part_names(code: str) -> "list[str]":
    """The parts a whole resource can be converted in, [] for a single file
    or a resource with only one."""
    groups = size_quote.part_groups(_convert_input(code)[0])
    return [name for name, _ in groups] if len(groups) > 1 else []


def _part_files(code: str, part: str) -> "Optional[list[dict]]":
    for name, group in size_quote.part_groups(_convert_input(code)[0]):
        if name == part:
            return group
    return None


def convert_part_code(code: str, part: str) -> Optional[str]:
    """One part of a whole resource as the code of a conversion of its own:
    '=== file ===' text, or the file itself when the part is one file. None
    when the resource has no such part."""
    group = _part_files(code, part)
    if group is None:
        return None
    if len(group) == 1:
        return group[0]["content"]
    return "\n\n".join(f"=== {f['name']} ===\n{f['content']}" for f in group)


def convert_part_files(code: str, part: str) -> "list[str]":
    """The names of a part's files as the resource has them."""
    return [f["name"] for f in _part_files(code, part) or []]


def restore_part_names(result: dict, names: "Sequence[str]") -> dict:
    """A converted part with its files named as the resource names them.
    Converted on its own, a part whose files share a folder reaches the model
    without it (_convert_files strips a wrapper folder) and a one-file part
    with no name at all: `names` (convert_part_files) puts them back. A file
    the conversion added keeps the name it was given."""
    files = result.get("files") or []
    if not names or not files:
        return result
    if len(names) == 1:
        code = [f for f in files if f.get("name", "").lower() != "readme.md"]
        if len(code) != 1:
            return result
        renamed = {id(code[0]): names[0]}
    else:
        prefix = resource_root_prefix(list(names))
        if not prefix:
            return result
        sent = {n[len(prefix):].lower() for n in names}
        renamed = {id(f): prefix + f["name"] for f in files if f.get("name", "").lower() in sent}
    return {**result, "files": [{**f, "name": renamed[id(f)]} if id(f) in renamed else f for f in files]}


def fix_quote_request(files: "list[dict]", error_text: str, note: str, framework: str, reason: str = "",
                      other_files: "Sequence[str]" = ()) -> QuoteRequest:
    """The request a fix sends (stream_fix_script)."""
    message = build_fix_message(_lf_files(files), error_text, note, framework, reason, list(other_files))
    return QuoteRequest(fix_system_prompt(framework), [{"role": "user", "content": message}],
                        len(files), size_quote.shown_lines(files))


def build_quote_request(plan: str, framework: str, images: "list[dict]", model: str,
                        prior: "Optional[list[dict]]" = None, core: bool = False) -> QuoteRequest:
    """The request a build sent with screenshots sends: stream_generate_script's,
    or stream_edit_script's when it updates `prior`."""
    spec_prompt, resolved = _build_user_prompt(plan, framework, "")
    if prior:
        user = _EDIT_INSTRUCTIONS.format(file_blocks=resource_blocks(prior), spec=spec_prompt)
    else:
        user = f"{spec_prompt}\n\n{core_scope(model)}" if core else spec_prompt
    with _prompt_profile(resolved, True, True, None):
        system = _load_system_prompt()
    return QuoteRequest(system, [{"role": "user", "content": _with_images(user, images, SCREENSHOT_TURN_NOTE)}],
                        len(images), 0)


def _strip_markdown_markers(content: str) -> str:
    """Strip stray markdown fences and delimiter leakage from a single file body.

    The model sometimes leaks structural junk into the captured body:
      - filename headers like '=== fxmanifest.lua ===' or '-- === client.lua ==='
      - '---' markdown separators between files
      - code fences (```lua / ```) at the boundaries OR mid-body when the
        model wraps part of the file in a nested fenced block

    All four kinds are stripped anywhere they appear so the UI viewer renders
    pure code. Lua section comments without a file extension (e.g.
    '-- === Database Setup ===') are preserved. A header line is nothing but
    the header (in a comment or markdown at most): a JS line with two strict
    comparisons ('a === b && s.mode === c') is code, and deleting it once left
    a generated phone's app.js unable to parse.
    """
    content = _LEAKED_HEADER_RE.sub('', content)
    content = re.sub(r'^---\s*$\n?', '', content, flags=re.MULTILINE)
    content = re.sub(r'^```[a-zA-Z]*\s*$\n?', '', content, flags=re.MULTILINE)
    # Markdown blockquote prose ('> Note: add this to client.lua') is never
    # valid code in any generated file type — it's the model annotating
    # between delimiters. Drop those lines entirely.
    content = re.sub(r'^>\s.*$\n?', '', content, flags=re.MULTILINE)
    content = re.sub(r'\n{3,}', '\n\n', content)
    return content.strip()


# Delimiter line. The model may wrap '=== name.ext ===' in the comment syntax
# of the target language:
#   === fxmanifest.lua ===            (bare, historical)
#   -- === fxmanifest.lua ===         (Lua / SQL)
#   <!-- === html/index.html === -->  (HTML)
#   /* === html/style.css === */      (CSS)
#   // === html/script.js ===         (JS)
# The optional prefix is consumed; the trailing comment close (--> or */) is
# eaten by [^\n]*$.
#
# Whitespace here is horizontal only, and a name starts and ends on a
# non-space character. With `\s*` around a `[^\n=]+?` name, a '===' line
# followed by a long run of spaces can be split between the three quantifiers
# in O(n^3) ways — a 20k-char convert paste then pins the single API worker for
# an hour before the credit gate even runs. These patterns are linear.
_HWS = r"[ \t]*"
_DELIM_PREFIX = rf"(?:--|<!--|/\*|//)?{_HWS}"
_HEADER_NAME = r"[^\s=](?:[^\n=]*[^\s=])?"
_HEADER = rf"^{_DELIM_PREFIX}==={_HWS}({_HEADER_NAME}){_HWS}==="

# A '=== name.ext ===' header leaked into a file body: the whole line, with at
# most a comment, markdown or label around it ('// ', '/* */', '<!-- -->', '**',
# '### ', backticks, a list marker, 'File: ') — never a code line that merely
# contains '=== x.mode ==='.
_LEAKED_HEADER_RE = re.compile(
    rf"^{_HWS}(?:--|<!--|/\*|//|\*\*|`+|#{{1,6}}|[-*]|\d{{1,3}}[.)]|[A-Za-z][A-Za-z ]{{0,30}}:)?"
    rf"{_HWS}==={_HWS}[^\s=]+\.[a-z]{{2,5}}{_HWS}==={_HWS}(?:-->|\*/|\*\*|`+)?{_HWS}$\n?",
    re.MULTILINE,
)

_FILE_BLOCK_RE = re.compile(
    rf"{_HEADER}[^\n]*\n(.*?)"
    rf"(?=^{_DELIM_PREFIX}==={_HWS}{_HEADER_NAME}{_HWS}===|\Z)",
    re.DOTALL | re.MULTILINE,
)


# INSTALLATION notes. The model is told to put them after the last file, but
# the file-block regex runs to end-of-text, so they land INSIDE the last
# file's body (invalid JS/Lua) unless split off. Variants seen in real
# outputs: 'INSTALLATION:', '## INSTALLATION', '**INSTALLATION**',
# 'INSTALLATION NOTES' (install_notes.MARKER_RE). Only the last file's block
# is split (_files_from_blocks).
def _split_installation(content: str, name: str = "output.lua") -> tuple[str, str]:
    """Split the last file's content at its INSTALLATION notes — a marker line
    of the file's own text, never one inside a comment or string or with the
    file's code after it (install_notes.installation_start).
    Returns (code, installation_notes) — notes are '' when absent."""
    at = install_notes.installation_start(content, name)
    if at is None:
        return content, ""
    return content[:at].rstrip(), content[at:].strip()


_NAME_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def safe_output_name(name: str) -> str:
    """A file name the model chose, made a path inside the resource: forward
    slashes, no drive or scheme, no '.' or '..' part, no leading slash, no
    control characters. The name goes into the README, the zip the browser
    builds and the Deploy companion's folder, and until 2026-11-09 only the
    Fix path checked it — a build that named a file '../x.lua' carried that
    name everywhere. A name with nothing left is 'output.lua'."""
    name = _NAME_CONTROL_RE.sub("", name).replace("\\", "/").strip()
    if ":" in name:
        name = name.rsplit(":", 1)[-1]
    parts = [p.strip() for p in name.split("/")]
    parts = [p for p in parts if p and p not in (".", "..")]
    return "/".join(parts) or "output.lua"


def parse_script_output(text: str) -> tuple[list[dict], str]:
    """Parse delimited model output into (files, installation_notes)."""
    matches = _FILE_BLOCK_RE.findall(text)
    if matches:
        files, notes = _files_from_blocks(matches)
        if files:
            return files, notes
    return _unheaded_file(text)


def _files_from_blocks(matches: "Iterable[tuple[str, str]]") -> "tuple[list[dict], str]":
    """(name, body) blocks of a model answer as its files and installation
    notes — split off the last file only: the notes come after the last
    file's code, and a marker line in any other file has that file's code
    and the next file after it (until 2026-12-09 every block was split)."""
    blocks = [(safe_output_name(name), _strip_markdown_markers(content)) for name, content in matches]
    last = max((i for i, (_, cleaned) in enumerate(blocks) if cleaned), default=-1)
    notes: list[str] = []
    files: list[dict] = []
    by_name: dict[str, dict] = {}
    for i, (name, cleaned) in enumerate(blocks):
        if i == last:
            cleaned, block_notes = _split_installation(cleaned, name)
            if block_notes:
                notes.append(block_notes)
        # Skip empty blocks — they arise when the model emits the
        # delimiter twice in a row (e.g. a bare '=== foo.lua ===' on the
        # first line followed by a leaked '-- === foo.lua ===' header on
        # the second). The empty first block is an artifact; the real
        # content lives in the next block.
        if not cleaned:
            continue
        key = name.lower()
        # The model sometimes re-opens an already-written file to append
        # a forgotten snippet ('-- === client.lua ===' a second time).
        # Two tabs with the same name would break the UI and the ZIP
        # export, so merge the late block into the original file.
        if key in by_name:
            by_name[key]["content"] += "\n\n" + cleaned
            continue
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else "lua"
        entry = {
            "name":     name,
            "language": _EXT_LANG.get(ext, "lua"),
            "content":  cleaned,
        }
        by_name[key] = entry
        files.append(entry)
    return files, "\n\n".join(notes)


def _unheaded_file(text: str, written_as: str = "output.lua") -> "tuple[list[dict], str]":
    """An answer with no file block: all of it as one file, `output.lua` (the
    caller may know it is `written_as`, whose language decides the notes)."""
    fallback, notes = _split_installation(_strip_markdown_markers(text), written_as)
    return [{"name": "output.lua", "language": "lua", "content": fallback}], notes


_HEADER_LINE_RE = re.compile(rf"{_HEADER}[^\n]*(?:\n|\Z)", re.MULTILINE)
_FILE_NAME_RE = re.compile(r"[^\s=]+\.[A-Za-z][A-Za-z0-9]{0,4}")


def looks_like_file_name(name: str) -> bool:
    """A delimiter's name that is a file — a path with an extension
    (_FULL_FILE_NAME) — not a section banner ('Events', 'Database Setup')."""
    return bool(_FILE_NAME_RE.fullmatch((name or "").strip()))


def parse_step_output(text: str, expected=(), unheaded_as: str = "output.lua") -> "tuple[list[dict], str]":
    """One step of a build or conversion in parts, or one file's correction:
    (files, installation notes) like parse_script_output, but a block starts
    only at a header that names a file — one of `expected` (names, matched
    case-insensitively, or a predicate: step 1's notes have no extension) or
    any path with an extension (_FULL_FILE_NAME, as _FULL_FILE_BLOCK_RE reads
    a redesign and _CONVERT_HEADER_RE the user's input). Any other
    `=== … ===` line, a section banner ('-- === Events ===',
    '/* === Buttons === */'), is that file's own code. Until 2026-12-09 a step
    was read with the whole-answer parser, whose blocks start at any banner,
    and kept only its own file's: everything after a banner was dropped, and
    the resource delivered and charged without it. Another file's header
    still ends the block, so a file the step was not asked for is never
    merged into its own (the caller drops it). An answer with no header at
    all is one `output.lua` file (the file without its delimiter line; its
    notes are split as `unheaded_as`'s language)."""
    if not callable(expected):
        names = {safe_output_name(n).lower() for n in expected}
        expected = lambda name: safe_output_name(name).lower() in names  # noqa: E731
    text = text or ""
    heads = [m for m in _HEADER_LINE_RE.finditer(text)
             if expected(m.group(1).strip()) or looks_like_file_name(m.group(1))]
    if not heads:
        return _unheaded_file(text, unheaded_as)
    return _files_from_blocks(
        (m.group(1), text[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)])
        for i, m in enumerate(heads))


def _parse_script_files(text: str) -> list[dict]:
    return parse_script_output(text)[0]


def _is_script_output(text: str) -> bool:
    return "=== fxmanifest.lua ===" in text.lower()


# Map (section_key, value) → "Use X for Y" phrasing with concrete exports.
_INTEGRATION_PHRASES: dict[str, dict[str, str]] = {
    "inventory": {
        "ox_inventory":     "Use ox_inventory for item management (call exports.ox_inventory:AddItem, RemoveItem, Search, SetMetadata)",
        "qb-inventory":     "Use qb-inventory for items (Player.Functions.AddItem / RemoveItem, or exports['qb-inventory']:AddItem on the server)",
        "esx_inventory":    "Use ESX inventory for items (xPlayer.addInventoryItem, xPlayer.removeInventoryItem, xPlayer.getInventoryItem)",
        "esx_inventoryhud": "Use ESX default inventory: xPlayer.addInventoryItem / removeInventoryItem",
        "qs-inventory":     "Use qs-inventory for items (exports['qs-inventory']:AddItem, RemoveItem, Search)",
    },
    "money": {
        "qb-core money":   "Use QBCore money API (Player.Functions.AddMoney('cash'|'bank', amount, reason), RemoveMoney, GetMoney)",
        "esx money":       "Use ESX money API (xPlayer.addMoney / removeMoney, xPlayer.addAccountMoney('bank', amount))",
        "okokBanking":     "Use okokBanking (exports['okokBanking']:AddMoney(identifier, amount), RemoveMoney)",
        "Renewed-Banking": "Use Renewed-Banking (exports['Renewed-Banking']:addAccountMoney, removeAccountMoney)",
    },
    "target": {
        "ox_target": "Use ox_target for world interactions (exports.ox_target:addSphereZone, addBoxZone, addLocalEntity)",
        "qb-target": "Use qb-target for interactions (exports['qb-target']:AddBoxZone, AddCircleZone, AddTargetEntity)",
        "qtarget":   "Use qtarget for interactions (exports.qtarget:AddBoxZone, AddCircleZone) — deprecated but still in use",
        "no target": "Do NOT use a target resource. Bind a RegisterCommand or control key instead of interaction zones",
    },
    "dispatch": {
        "ps-dispatch":        "Use ps-dispatch for alerts (exports['ps-dispatch']:CustomAlert or built-in exports like RobberyAlert)",
        "cd_dispatch":        "Use cd_dispatch for alerts (TriggerServerEvent('cd_dispatch:AddNotification', data))",
        "linden_outlawalert": "Use linden_outlawalert (TriggerServerEvent('lo:sendAlert', data))",
        "default lib.notify": "Do not use a dispatch resource. Broadcast alerts via TriggerClientEvent('ox_lib:notify', src, {...}) to players with the relevant job",
    },
    "voice": {
        "pma-voice":    "Use pma-voice (exports['pma-voice']:setVoiceProperty, addPlayerToRadio)",
        "saltychat":    "Use saltychat (exports['saltychat']:SetRadioChannel, SetVoiceRange)",
        "default chat": "No voice integration required — use the default chat resource",
    },
    "keys": {
        "qb-vehiclekeys":      "Use qb-vehiclekeys (TriggerServerEvent('qb-vehiclekeys:server:AcquireVehicleKeys', plate))",
        "wasabi_carlock":      "Use wasabi_carlock (exports.wasabi_carlock:GiveKey, RemoveKey)",
        "qs-advancedlockpick": "Use qs-advancedlockpick for lockpicking interactions",
    },
    "notifications": {
        "ox_lib notify":        "Use ox_lib notify for notifications (lib.notify client, TriggerClientEvent('ox_lib:notify', src, {...}) server)",
        "qb-core notify":       "Use QBCore notifications (QBCore.Functions.Notify(text, type, duration) client, TriggerClientEvent('QBCore:Notify', src, text, type) server)",
        "esx showNotification": "Use ESX notifications (ESX.ShowNotification(text) client, TriggerClientEvent('esx:showNotification', src, text) server)",
        "esx shownotification": "Use ESX notify: ESX.ShowNotification client, TriggerClientEvent('esx:showNotification', src, text) server",
        "okokNotify":           "Use okokNotify (exports['okokNotify']:Alert(title, desc, duration, type))",
    },
}

_INTEGRATION_LABELS = {
    "inventory":     "inventory",
    "money":         "money/bank",
    "target":        "target",
    "dispatch":      "dispatch",
    "voice":         "voice",
    "keys":          "keys/vehicle access",
    "notifications": "notifications",
}


def _phrase_integration(key: str, value: str) -> str | None:
    value = value.strip()
    if value.startswith("custom"):
        m = re.match(r"custom\s*\((.+)\)\s*$", value, re.DOTALL)
        note = m.group(1).strip() if m else ""
        label = _INTEGRATION_LABELS.get(key, key)
        if not note:
            return None
        return f"Use a custom {label} integration: {note}"
    return _INTEGRATION_PHRASES.get(key, {}).get(value)


_IMPORTANT_DEPS = (
    "IMPORTANT: Only list resources in fxmanifest.lua dependencies that your code actually imports and uses. "
    "Do not list a resource just because it appears in Integrations above — if a feature isn't used by this "
    "particular script, omit it from dependencies entirely."
)


def _build_user_prompt(description: str, framework: str, features: str) -> tuple[str, str]:
    """Build the structured prompt. Returns (prompt, resolved_framework) — the
    framework may differ from the dropdown value when the description clearly
    references another framework's APIs (see script_preprocess)."""
    pre = preprocess_description(description, framework)
    resolved = pre["framework"]
    # Bulgarian in, English out: preprocess hands back the English rendering of
    # a Cyrillic description (values preserved verbatim), and that is what the
    # system prompt sees. Generated code and comments stay English either way.
    # A plan's Style line reaches the build as the style's name alone: the
    # words after it describe the theme to the user and are not work to do.
    description = ui_kit.plan_for_build(pre["description"])

    integrations: list[str] = []
    flags: list[str] = []

    for token in (t.strip() for t in (features or "").split(";") if t.strip()):
        if ":" in token:
            key, val = (x.strip() for x in token.split(":", 1))
            phrase = _phrase_integration(key, val)
            if phrase:
                integrations.append(phrase)
        else:
            flags.append(token)

    parts: list[str] = [f"Framework: {resolved}."]

    if integrations:
        parts.append("")
        parts.append("Integrations:")
        parts.extend(f"- {p}" for p in integrations)

    if flags:
        parts.append("")
        parts.append("Script feature flags (implement each):")
        parts.extend(f"- {f}" for f in flags)

    if pre["hints"]:
        parts.append("")
        parts.append("Resource requirements (inferred from the description):")
        parts.extend(f"- {h}" for h in pre["hints"])

    parts.append("")
    parts.append(_IMPORTANT_DEPS)
    parts.append("")
    parts.append(f"Script description: {description}")

    return "\n".join(parts), resolved


def _usage_dict(usage) -> dict:
    """Normalise an Anthropic `response.usage` into a plain dict of the token
    fields we price on. Missing fields default to 0."""
    return {
        "input_tokens":                getattr(usage, "input_tokens", 0) or 0,
        "output_tokens":               getattr(usage, "output_tokens", 0) or 0,
        "cache_read_input_tokens":     getattr(usage, "cache_read_input_tokens", 0) or 0,
        "cache_creation_input_tokens": getattr(usage, "cache_creation_input_tokens", 0) or 0,
    }


def _first_text(resp) -> str:
    """The first text block's content from a Messages response. NOT
    resp.content[0].text: models with thinking enabled — Pro's claude-opus-5-5 and
    Standard's claude-sonnet-5-5 think by default — emit a thinking
    block first, so content[0] is a ThinkingBlock with no `.text`. Skip to the
    first block whose type is 'text'; '' if there is none (an all-thinking or
    empty response), which the usability gate then rejects as unusable."""
    for block in resp.content or []:
        if getattr(block, "type", None) == "text":
            return block.text
    return ""


def _log_scriptforge_call(model: str, resp, max_tokens: int, effort: Optional[str] = None) -> None:
    """One structured line per Anthropic call, at the API boundary — the only
    place `stop_reason` is ground truth. Fires for EVERY call, including ones
    whose output is later rejected as unusable/incomplete (those never reach a
    charged Generation row), so a Pro run that truncates at high is always
    visible here as stop_reason=max_tokens. Note: the Messages API `usage` has no
    separate reasoning/thinking count — thinking output is billed inside
    `output_tokens`, so that is the figure to watch on Pro."""
    u = getattr(resp, "usage", None)
    logger.info(
        "scriptforge.call model=%s stop_reason=%s input=%s output=%s "
        "cache_read=%s cache_write=%s max_tokens=%s effort=%s",
        model, getattr(resp, "stop_reason", None),
        getattr(u, "input_tokens", 0) or 0,
        getattr(u, "output_tokens", 0) or 0,
        getattr(u, "cache_read_input_tokens", 0) or 0,
        getattr(u, "cache_creation_input_tokens", 0) or 0,
        max_tokens, effort or "default",
    )


def _add_usage(total: dict, more: dict) -> dict:
    """Accumulate token usage across multiple model calls (e.g. a validation
    retry) into `total`, in place."""
    for k, v in (more or {}).items():
        total[k] = total.get(k, 0) + (v or 0)
    return total


# What a run's Claude calls have cost so far. result["usage"] and
# UnusableOutputError.usage only exist when a run ends on its own; one that
# raises anything else, ends without a result or loses its client still spent
# what its calls used, and /admin/costs and /admin/profit price the row's
# token_usage. main._sse_response and the chat planner track a Spend for the
# run; every call made in that task is counted in it from the moment the API
# accepted it.

# A call that never reached its last event has no output count from the API
# (message_start reports the input side and a token of output; the real count
# comes with message_delta, at the end). Its output is estimated from what it
# had streamed: this many characters a token — on the low side for code, so
# the estimate leans high. The usage says how many of its output tokens are
# that estimate, in ESTIMATED_OUTPUT_KEY (a count, so it adds up across a
# run's calls like every other field; pricing reads the fields it knows).
CHARS_PER_OUTPUT_TOKEN = 3
ESTIMATED_OUTPUT_KEY = "estimated_output_tokens"


class _Call:
    """One Claude call: the SDK stream while it runs, its final message once it ended."""

    def __init__(self, stream=None, resp=None):
        self.stream, self.resp = stream, resp

    def usage(self) -> dict:
        if self.resp is not None:
            return _usage_dict(self.resp.usage)
        # Cut short (an error mid-stream, a cancelled task, a client that left
        # before the commit point) or still running. Nothing before message_start.
        try:
            snapshot = self.stream.current_message_snapshot
            usage = _usage_dict(snapshot.usage)
        except (AssertionError, AttributeError):
            return {}
        # The call was still billed for what it wrote. Until 2026-11-18 only
        # message_start's counts were recorded, so a draft read nearly whole
        # and left before the commit point cost nothing on the abuse guard's
        # budgets or in /admin/costs. Once the API's last event is in, the
        # snapshot holds the real count and nothing is added.
        if getattr(snapshot, "stop_reason", None) is None:
            estimate = -(-self._streamed_chars(snapshot) // CHARS_PER_OUTPUT_TOKEN)
            if estimate:
                usage["output_tokens"] += estimate
                usage[ESTIMATED_OUTPUT_KEY] = estimate
        return usage

    @staticmethod
    def _streamed_chars(snapshot) -> int:
        """The characters the call has written so far — the SDK's own running
        record of it: the snapshot grows with every text and thinking delta,
        whoever reads the stream (text_stream, or get_final_message alone).
        A floor for thinking: where the API only summarises it, the summary is
        what arrives, and the whole of it is billed."""
        chars = 0
        for block in getattr(snapshot, "content", None) or ():
            for part in ("text", "thinking"):
                value = getattr(block, part, None)
                if isinstance(value, str):
                    chars += len(value)
        return chars

    def stop_reason(self) -> str:
        if self.resp is None:
            return "interrupted"
        reason = self.resp.stop_reason or "none"
        category = _refusal_category(self.resp) if reason == "refusal" else None
        return f"{reason}:{category}" if category else reason


class Spend:
    """Every Claude call of one run, in order (track_spend), and where the run
    is: its `stage`, which a failed run's row keeps (generations.last_stage)."""

    def __init__(self):
        self.calls: "list[_Call]" = []
        self.marked: Optional[str] = None

    @property
    def stage(self) -> str:
        """What the run is doing — or was, when it ended: what its pipeline
        said last (mark_stage), else read off its calls: none yet, one still
        being written (the first, or a correction), or all of them answered
        and the checks running."""
        if self.marked:
            return self.marked
        if not self.calls:
            return "starting"
        if self.calls[-1].resp is None:
            return "writing" if len(self.calls) == 1 else "correcting"
        return "checking"

    @property
    def attempts(self) -> int:
        """The model calls the run made."""
        return len(self.calls)

    def usage(self) -> dict:
        total: dict = {}
        for call in self.calls:
            _add_usage(total, call.usage())
        return total

    def stop_reason(self) -> Optional[str]:
        """Each call's stop reason in order ("end_turn,max_tokens"), "interrupted"
        for one cut short; None when the run made no call."""
        return ",".join(call.stop_reason() for call in self.calls) or None


_run_spend = ContextVar("scriptforge_run_spend", default=None)


def track_spend() -> Spend:
    """Count every Claude call made from here on in this task in a fresh Spend."""
    spend = Spend()
    _run_spend.set(spend)
    return spend


def mark_stage(stage: str) -> None:
    """Say where the run is (Spend.stage). Nothing when no run is tracked."""
    spend = _run_spend.get()
    if spend is not None:
        spend.marked = stage


def _track_call(stream=None, resp=None) -> _Call:
    call = _Call(stream, resp)
    spend = _run_spend.get()
    if spend is not None:
        spend.calls.append(call)
    return call


# "The tier's own effort" for a call's `effort` argument (None means none is sent).
_TIER_EFFORT = object()


# ── A refusal is retried once, told what this service is (2026-11-30) ────────
#
# A model, or the safety classifier in front of it, can decline a request
# (HTTP 200, stop_reason "refusal"): build #219, an update of a QBCore heist on
# RPForge 2.0, ended that way. A heist, a robbery, a drug lab or a hacking
# minigame is a game mechanic here, which the request alone does not always
# say. So a refused call of a build, an update, a build in parts or a
# conversion is sent once more with REFUSAL_NOTE (_stream_continued) — as an
# operator message after the request where the model takes one
# (model_tiers.SYSTEM_MESSAGE_MODELS: the cached prompt before it is still
# read), else as a last block of the system prompt — and every later call of
# that run carries it too. It says what the service is and nothing else: a
# request that should be declined is declined again, and then the run fails
# as before — never delivered, never charged. A build's second attempt writes
# only what its cost cap still pays for. Fix my script, Design mode, the
# Handling Tuner and the free planner are not retried: each has its own cost
# guard, sized for the calls it makes.
REFUSAL_NOTE = (
    "Context from the operator of this service: RP Forge writes Lua, JavaScript, HTML and CSS resources for "
    "FiveM, a multiplayer modification of the video game Grand Theft Auto V. Words in this request such as "
    "heist, robbery, drugs, weapons, police, hacking or lockpicking name fictional mechanics of a role-play "
    "game server: the output is game script code that runs inside the game and has no effect outside it. "
    "Write the resource that was asked for. If the request does ask for something that would cause harm "
    "outside the game, decline as before."
)


def _refusal_category(resp) -> Optional[str]:
    """The policy category a refusal names (stop_details.category: cyber, bio,
    …), None when it names none — the model's own refusal, or no details."""
    category = getattr(getattr(resp, "stop_details", None), "category", None)
    return category if isinstance(category, str) and category else None


def _with_refusal_note(kwargs: dict) -> dict:
    """A refused request again, with REFUSAL_NOTE (a GTA VI one with its own)."""
    note = sixm_build.REFUSAL_NOTE if _is_sixm() else REFUSAL_NOTE
    if kwargs.get("model") in SYSTEM_MESSAGE_MODELS:
        return {**kwargs, "messages": list(kwargs["messages"]) + [{"role": "system", "content": note}]}
    system = kwargs.get("system") or []
    blocks = [{"type": "text", "text": system}] if isinstance(system, str) else list(system)
    return {**kwargs, "system": blocks + [{"type": "text", "text": note}]}


def _raise_if_refused(resp, model: str) -> None:
    """A call the model refused ends at the refusal: the files written before
    it are not the resource asked for, however complete they parse — never
    delivered, so never charged. A build's is sent once more with
    REFUSAL_NOTE by its caller (_stream_continued); a refused correction retry
    raises into the retry's own handler, which judges the first answer alone."""
    if resp.stop_reason == "refusal":
        logger.warning("scriptforge.refusal model=%s category=%s", model, _refusal_category(resp) or "none")
        raise UnusableOutputError("the model declined to write this. Describe what you need differently "
                                  "and try again", usage=_usage_dict(resp.usage), model=model, category="refusal")


async def _claude_complete(messages: list[dict], model: str = _SCRIPTFORGE_MODEL,
                           max_tokens: Optional[int] = None,
                           system: "Optional[list[dict]]" = None,
                           output_format: Optional[dict] = None,
                           effort: Optional[str] = _TIER_EFFORT,
                           refusal_note: bool = False,
                           thinking: Optional[dict] = None) -> tuple[str, bool, dict]:
    """One ScriptForge call. `max_tokens` defaults to the tier's whole output
    budget; the correction retry passes what the first call left. `system`
    replaces the build prompt (Fix my script has its own). `output_format` is
    a JSON schema the answer must match (output_config.format — the Handling
    Tuner's); without one the request is what it always was. `effort`: the
    tier's own unless given (a build in parts runs its steps at low).
    `refusal_note`: the request carries REFUSAL_NOTE (a run whose earlier call
    was refused without it). `thinking`: the request's thinking setting, when
    it sets one (the Plan step's questions turn it off)."""
    client = _get_anthropic_client()
    max_tokens = max_tokens or model_max_tokens(model)
    effort = model_effort(model) if effort is _TIER_EFFORT else effort
    kwargs = dict(
        model=model,
        max_tokens=max_tokens,
        system=system if system is not None else _load_system_prompt(),
        messages=messages,
    )
    if thinking is not None:
        kwargs["thinking"] = thinking
    # The current models reject `temperature` with a 400 — only send it to
    # models that still accept it (model_tiers.NO_SAMPLING_PARAM_MODELS).
    if model_supports_temperature(model):
        kwargs["temperature"] = _TEMPERATURE
    # Every tier on sale sets output_config.effort (model_tiers.TIERS); the
    # retired Advanced has none. These models always reason, billed as output
    # and eating the same max_tokens budget as the code: effort is the only
    # control, `thinking` can't be disabled or given a budget.
    if effort:
        kwargs["output_config"] = {"effort": effort}
    if output_format is not None:
        kwargs["output_config"] = {**kwargs.get("output_config", {}), "format": output_format}
    # Stream when the ceiling is large OR the tier sets an effort level: a non-streaming call whose expected runtime
    # tops 10 min makes the SDK raise ValueError, and a single blocking HTTP
    # connection is fragile behind proxies. Effort tiers also stream when their
    # token ceiling alone would not require it, since reasoning can delay the
    # first visible text. get_final_message() returns the same Message shape as
    # create(), so the rest of the pipeline is untouched.
    if refusal_note:
        kwargs = _with_refusal_note(kwargs)
    if max_tokens > _NONSTREAMING_MAX_TOKENS or effort:
        async with client.messages.stream(**kwargs) as stream:
            call = _track_call(stream)
            resp = call.resp = await stream.get_final_message()
    else:
        resp = await client.messages.create(**kwargs)
        _track_call(resp=resp)
    truncated = resp.stop_reason == "max_tokens"
    _log_scriptforge_call(model, resp, max_tokens, effort=effort)
    _raise_if_refused(resp, model)
    if truncated:
        logger.warning(
            "ScriptForge output truncated at max_tokens=%d (model=%s, files may be incomplete)",
            max_tokens, model,
        )
    return _first_text(resp), truncated, _usage_dict(resp.usage)


# Single-line variant of _FILE_BLOCK_RE's opening delimiter, for incrementally
# scanning newly-completed lines of a growing stream buffer (matched with
# .match against one line at a time, not re.MULTILINE over the whole buffer —
# keeps each scan O(new text) instead of O(total text so far)).
_FILE_HEADER_LINE_RE = re.compile(rf"{_HEADER}[^\n]*$")


def _scan_new_headers(buffer: str, scanned_upto: int, header_filter=None) -> "tuple[list[str], int]":
    """Scan buffer[scanned_upto:] for lines completed since the last scan.
    Returns (new file header names in order, new scanned_upto position).
    Only complete lines are considered — a header split across two stream
    chunks isn't reported until the newline that finishes it arrives.
    `header_filter(name)` drops header-looking lines that aren't files."""
    text = buffer[scanned_upto:]
    last_nl = text.rfind("\n")
    if last_nl == -1:
        return [], scanned_upto
    names = [
        m.group(1).strip()
        for line in text[:last_nl].splitlines()
        if (m := _FILE_HEADER_LINE_RE.match(line))
        and (header_filter is None or header_filter(m.group(1).strip()))
    ]
    return names, scanned_upto + last_nl + 1


async def _claude_stream(messages: list[dict], model: str = _SCRIPTFORGE_MODEL, total_files: "Optional[int]" = None,
                         max_tokens: Optional[int] = None, system: "Optional[list[dict]]" = None,
                         header_filter=None, effort: Optional[str] = _TIER_EFFORT, refusal_note: bool = False):
    """Async-generator core of SSE streaming: yields ('chunk', str) for each text
    delta and ('file_start', {name, index, total}) when a new '=== filename ==='
    delimiter completes in the stream, then exactly one final
    ('final', {raw, truncated, usage}) once Anthropic's stream ends.

    Always uses the SDK's streaming call (regardless of max_tokens) since the
    whole point is live output — unlike _claude_complete, which only streams
    above _NONSTREAMING_MAX_TOKENS and otherwise blocks for the full response.
    `max_tokens` defaults to the tier's budget and `system` to the build prompt
    (Fix my script passes its own budget, prompt and header filter), `effort`
    to the tier's own. `refusal_note`: the request carries REFUSAL_NOTE.
    """
    client = _get_anthropic_client()
    max_tokens = max_tokens or model_max_tokens(model)
    effort = model_effort(model) if effort is _TIER_EFFORT else effort
    kwargs = dict(
        model=model,
        max_tokens=max_tokens,
        system=system if system is not None else _load_system_prompt(),
        messages=messages,
    )
    if model_supports_temperature(model):
        kwargs["temperature"] = _TEMPERATURE
    # Every tier on sale sets one (model_tiers.TIERS).
    if effort:
        kwargs["output_config"] = {"effort": effort}

    if refusal_note:
        kwargs = _with_refusal_note(kwargs)

    buffer = ""
    scanned_upto = 0
    file_index = 0
    async with client.messages.stream(**kwargs) as stream:
        call = _track_call(stream)
        async for delta in stream.text_stream:
            buffer += delta
            yield "chunk", delta
            names, scanned_upto = _scan_new_headers(buffer, scanned_upto, header_filter)
            for name in names:
                file_index += 1
                yield "file_start", {"name": name, "index": file_index, "total": total_files}
        resp = call.resp = await stream.get_final_message()

    _log_scriptforge_call(model, resp, max_tokens, effort=effort)
    _raise_if_refused(resp, model)
    truncated = resp.stop_reason == "max_tokens"
    if truncated:
        logger.warning(
            "ScriptForge stream truncated at max_tokens=%d (model=%s, files may be incomplete)",
            max_tokens, model,
        )
    yield "final", {"raw": buffer, "truncated": truncated, "usage": _usage_dict(resp.usage)}


# ── A call that stops at its output limit is continued (2026-11-30) ───────────
#
# Until now a build whose first call reached max_tokens was cut off there:
# never delivered, never charged, and paid in full. It is asked to go on from
# the line it stopped at instead — at most MAX_CONTINUATIONS times a build,
# and only with the output tokens the build's cost cap still pays for
# (model_tiers.continuation_max_tokens). What comes back is put together with
# what was written (_stitch) and judged like any answer.

class _BuildBudget:
    """One build's cost cap and what it has used: every finished call's usage,
    and the continuations it has left. `cap_usd` None is no cap (the callers
    that never had one), and then nothing is continued either."""

    def __init__(self, model: str, cap_usd: Optional[float] = None, continuations: int = MAX_CONTINUATIONS):
        self.model, self.cap_usd = model, cap_usd
        self.usage: dict = {}
        self.continuations = continuations if cap_usd is not None else 0
        self.continued = 0
        self.files_started: "list[str]" = []
        # A call of this run was refused and sent again with REFUSAL_NOTE:
        # every later call of the run carries it.
        self.refusal_note = False

    def add(self, usage: Optional[dict]) -> None:
        _add_usage(self.usage, usage or {})

    @property
    def spent_usd(self) -> float:
        return usage_cost_usd(self.model, self.usage)

    @property
    def room_usd(self) -> float:
        return float("inf") if self.cap_usd is None else self.cap_usd - self.spent_usd


def _request_tokens(usage: Optional[dict]) -> "tuple[int, int]":
    """(what a call's request held outside the prompt cache, what it read from
    or wrote to it), from its usage: the next call of the same build reads the
    second from the cache and sends the first again."""
    u = usage or {}
    return u.get("input_tokens", 0) or 0, ((u.get("cache_read_input_tokens", 0) or 0)
                                           + (u.get("cache_creation_input_tokens", 0) or 0))


def _cut_at_line(raw: str) -> str:
    """What a call that stopped at its output limit wrote, up to its last whole
    line: the line it stopped in is written again by the continuation."""
    cut = (raw or "").rfind("\n")
    return raw[:cut] if cut != -1 else ""


def _last_header(text: str, header_filter=None) -> "Optional[tuple[str, int, int]]":
    """The last file delimiter line in `text`: (name, where its line starts,
    where the file's content starts). None when no file was started."""
    found = None
    at = 0
    for line in text.splitlines(keepends=True):
        m = _FILE_HEADER_LINE_RE.match(line.rstrip("\r\n"))
        if m and (header_filter is None or header_filter(m.group(1).strip())):
            found = (m.group(1).strip(), at, at + len(line))
        at += len(line)
    return found


def _code_complete(raw: str) -> bool:
    """A cut-off answer whose files are all there: the cut fell in the
    INSTALLATION notes that follow the last file — by the parser's own rule
    (_split_installation), from the last header that names a file."""
    last = _last_header(raw, looks_like_file_name)
    if not last:
        return False
    return install_notes.installation_start(_strip_markdown_markers(raw[last[2]:]), last[0]) is not None


def _first_lines(text: str, count: int = 3) -> "list[str]":
    return [line.strip() for line in text.splitlines() if line.strip()][:count]


def _stitch(head: str, more: str, name: Optional[str]) -> str:
    """`head` — an answer cut at its last whole line, in the middle of the file
    `name` — with its continuation `more`. The continuation opens with that
    file's delimiter and goes on from the next line, so its lines join the
    file; one that wrote the file again from its first line replaces what was
    there; anything else (no delimiter, another file first) follows as it is."""
    if not name:
        return more
    last = _last_header(head)
    lines = more.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if line.strip()), len(lines))
    m = _FILE_HEADER_LINE_RE.match(lines[start].rstrip("\r\n")) if start < len(lines) else None
    if m and last and safe_output_name(m.group(1)).lower() == safe_output_name(name).lower():
        body = "".join(lines[start + 1:])
        written = _first_lines(head[last[2]:])
        if len(written) == 3 and _first_lines(body) == written:
            return head[:last[1]] + "".join(lines[start:])
        return head + "\n" + body
    return head + "\n" + more


async def _stream_continued(messages: list, budget: _BuildBudget, max_tokens: Optional[int] = None,
                            ceiling: Optional[int] = None, header_filter=None,
                            effort: Optional[str] = _TIER_EFFORT, total_files: "Optional[int]" = None):
    """_claude_stream, with a call that stops at its output limit continued
    while `budget` allows (see above), and a call the model refused sent once
    more with REFUSAL_NOTE. Yields the same events — a file is announced once,
    however many calls it took — and one ('final', {raw, truncated, usage}):
    `raw` is everything put together, `usage` every call made here, and
    `truncated` is left True only when the answer is still unfinished.
    `ceiling`: the most one continuation may write. Before a refused call's
    second attempt, ('restart', None): what that call streamed is no draft of
    anything, and its answer starts again."""
    model = budget.model
    usage: dict = {}
    raw, truncated = "", False
    request = messages
    limit = max_tokens
    head, name = "", None
    first = True
    fresh = cached = 0
    announced: "list[str]" = []  # by the call now running
    # Only what differs from _claude_stream's own defaults is passed on.
    options = {"header_filter": header_filter} if header_filter is not None else {}
    if effort is not _TIER_EFFORT:
        options["effort"] = effort
    while True:
        final = None
        if limit is not None:
            options["max_tokens"] = limit
        if budget.refusal_note:
            options["refusal_note"] = True
        announced.clear()
        try:
            async for kind, payload in _claude_stream(request, model=model, **options):
                if kind == "final":
                    final = payload
                elif kind == "file_start":
                    if payload["name"] in budget.files_started:
                        continue  # the file a continuation picks up again
                    budget.files_started.append(payload["name"])
                    announced.append(payload["name"])
                    yield kind, {"name": payload["name"], "index": len(budget.files_started),
                                 "total": total_files}
                else:
                    yield kind, payload
        except UnusableOutputError as refused:
            if refused.category != "refusal" or budget.refusal_note:
                raise
            # Refused: once more, told what this service is (REFUSAL_NOTE) —
            # with what the cap still pays for after the refused call.
            budget.add(refused.usage)
            _add_usage(usage, refused.usage)
            if budget.cap_usd is not None:
                sent, read = _request_tokens(refused.usage)
                allowed = min(limit or model_max_tokens(model),
                              affordable_output_tokens(model, budget.room_usd, sent + CONTINUE_PROMPT_TOKENS, read))
                if allowed < CONTINUATION_MIN_TOKENS:
                    refused.usage = dict(usage)
                    raise
                limit = allowed
            budget.refusal_note = True
            budget.files_started[:] = [n for n in budget.files_started if n not in announced]
            logger.warning("scriptforge.refusal_retry model=%s: sent once more with the service note", model)
            yield "restart", None
            continue
        budget.add(final["usage"])
        _add_usage(usage, final["usage"])
        raw = final["raw"] if first else _stitch(head, final["raw"], name)
        truncated = final["truncated"]
        if not truncated:
            break
        if _code_complete(raw):
            # Only the installation notes were cut short: every file is written.
            logger.info("scriptforge.cut_off in the installation notes: the files are complete (model=%s)", model)
            truncated = False
            break
        head = _cut_at_line(raw)
        last = _last_header(head)
        if last is None or budget.continuations <= 0:
            break  # nothing written to go on from (all reasoning), or no continuation left
        if first:
            fresh, cached = _request_tokens(final["usage"])
        # What the continuation sends back: at most every token written so far
        # (reasoning included), and code is at least two bytes a token.
        written = min(usage.get("output_tokens", 0) or 0, -(-len(head.encode("utf-8")) // 2))
        allowed = continuation_max_tokens(model, budget.cap_usd, budget.spent_usd, written + fresh, cached,
                                          ceiling or model_max_tokens(model))
        if allowed is None:
            logger.info("scriptforge.continuation skipped: the cost cap pays for no more (model=%s spent=$%.3f "
                        "cap=$%.3f)", model, budget.spent_usd, budget.cap_usd)
            break
        budget.continuations -= 1
        budget.continued += 1
        mark_stage("continuing")
        name = last[0]
        logger.info("scriptforge.continuation %s model=%s in=%s max_tokens=%s spent=$%.3f cap=$%.3f",
                    budget.continued, model, name, allowed, budget.spent_usd, budget.cap_usd)
        request = messages + [{"role": "assistant", "content": head.rstrip()},
                              {"role": "user", "content": build_parts.continue_instructions(name)}]
        limit = allowed
        first = False
        yield "chunk", "\n"  # the live view's unfinished line ends here
    yield "final", {"raw": raw, "truncated": truncated, "usage": usage}


def _usable(files: "list[dict]", require_fxmanifest: bool = True) -> bool:
    """has_usable_files, or a GTA VI resource's own rule (resource.toml)."""
    return sixm_build.usable(files) if _is_sixm() else has_usable_files(files, require_fxmanifest=require_fxmanifest)


def _attempt_score(files: "list[dict]", truncated: bool, errors: "list[str]", report: dict,
                   require_fxmanifest: bool, external_files: "tuple[str, ...]" = ()) -> tuple:
    """Lower is better. An attempt that cannot be delivered at all (truncated,
    incomplete, not a usable resource) loses to one that can, whatever its
    findings: a retry asked for because of security findings must never turn a
    deliverable first draft into a failed generation."""
    broken = (truncated or not _usable(files, require_fxmanifest)
              or bool(_incomplete_reasons(files, truncated, external_files)))
    return (int(broken),) + verify_pipeline.score(errors, report)


def _correction_message(errors: "list[str]", findings: "list[str]") -> str:
    """The single correction turn: validation/compile errors first (the
    historical wording), then critical/high verification findings."""
    if _is_sixm():
        return sixm_build.correction_message(errors, findings)
    parts = []
    if errors:
        parts.append("Your previous output failed automated validation:\n"
                     + "\n".join(f"- {e}" for e in errors))
    if findings:
        parts.append("An automated security review and NUI wiring check of your previous output found "
                     "these problems (fix every one; keep everything else as it was):\n"
                     + "\n".join(f"- {f}" for f in findings))
    parts.append("Regenerate the COMPLETE resource — every file, full contents, "
                 "same '=== filename ===' delimiters — with all of the above fixed. "
                 "Output only the file blocks.")
    return "\n\n".join(parts)


async def _complete_validated(
    messages: list[dict],
    raw: str,
    truncated: bool,
    usage: dict,
    require_fxmanifest: bool = True,
    framework: Optional[str] = None,
    model: str = _SCRIPTFORGE_MODEL,
    description: str = "",
    external_files: "tuple[str, ...]" = (),
    screenshot: bool = False,
    own_words: str = "",
    plan_edits: "Sequence[tuple[str, str]]" = (),
    budget: "Optional[_BuildBudget]" = None,
    corrector=None,
    parsed: "Optional[tuple[list[dict], str]]" = None,
) -> dict:
    """Parse + statically validate + verify model output; on failure retry ONCE
    with the problems appended as a correction instruction.

    `parsed`: (files, installation notes) already read from `raw`, which is
    then only what is stored — a build or conversion in parts puts its files
    together itself (build_parts.assemble), and the files it kept as they were
    sent must not be read again as a model answer (until 2026-12-09 a CSS
    section banner became a file of its own, a `> li` line was deleted and a
    README cut at `## Installation`).

    `budget`: the build's cost cap (a build's; None for the callers that have
    none) — the retry then also needs room under it for its whole input and
    output (model_tiers.build_retry_max_tokens). `corrector`: what makes the
    one correction instead of the whole-resource retry call — a build in parts
    writes only the files with a problem again (stream_build_in_parts);
    `await corrector(files, problems, findings)` answers (raw, truncated,
    usage) like the retry call — or (raw, truncated, usage, parsed), its files
    already read as `parsed` above — or None when it corrected nothing.

    `screenshot`: the build was sent screenshots, so a name it said it read in
    them (SCREENSHOT NAMES) that turns up in the files is a validation error —
    unless the user wrote that name themselves (`own_words`, `plan_edits`), it
    was in the resource an update starts from, or it is FiveM's own
    (copied_screenshot_names).

    Verification (verify_pipeline) runs after the static validator: Lua compile
    check + lint, security rules, manifest/framework checks, and the optional
    FXServer boot. Lua that does not compile counts as a validation error.
    Critical/high findings ride the SAME single retry — there is never a second
    one, so the worst-case spend per generation is unchanged — and never block
    delivery on their own: the output with the better score is kept and its
    report travels with the result.

    Skips the retry when the first output was truncated — a second call would
    most likely truncate again and just burn tokens; truncation is surfaced via
    the `truncated` flag instead. Also skips it when the first call used more
    than half of the tier's output budget: the retry only gets what is left
    (model_tiers.retry_max_tokens), and a re-emit would not fit.

    A GTA VI (SixM) resource goes through the same steps with its own checks:
    the report is the lint and the SixM API check (verify_pipeline.sixm_report)
    — the static validator, the security rules, the NUI wiring and the FXServer
    boot are FiveM's and never see it.

    Accumulates token `usage` across both calls so the caller records the true
    Anthropic spend (a retry roughly doubles output cost).

    Returns {files, raw, truncated, validated, validation_errors, verification,
    usage, model}. Raises UnusableOutputError for complete output that still
    fails validation (or still does not compile) after the retry.
    """
    total_usage = dict(usage or {})
    title = script_title(description)  # same title _finish_script gives the README, so the verify slug matches
    files, installation = parsed if parsed is not None else parse_script_output(raw)
    files = _straightened(_with_kit([dict(f) for f in files]))
    names = screenshot_names(raw) if screenshot else []
    if screenshot:
        logger.info("scriptforge.screenshot_names %s", names or "none listed")

    async def check(written: "list[dict]", read: "list[str]") -> "tuple[list[str], dict]":
        """(validation errors, report) of one attempt; `read`: the names it
        said it read in the screenshots."""
        if _is_sixm():
            return [], await asyncio.to_thread(sixm_build.report, written)
        found = validate_script_files(written, require_fxmanifest=require_fxmanifest, framework=framework,
                                      description=description, external_files=external_files)
        found += copied_screenshot_names(written, read, own_words, plan_edits)
        return found, await verify_pipeline.verify(written, framework, found, title=title)

    errors, report = await check(files, names)
    blocking = verify_pipeline.blocking_errors(report)
    findings = verify_pipeline.correction_lines(report)
    first_report = None
    if budget is not None and budget.cap_usd is not None:
        retry_budget = build_retry_max_tokens(model, budget.cap_usd, budget.spent_usd, usage)
    else:
        retry_budget = retry_max_tokens(model, (usage or {}).get("output_tokens"))

    if (errors or blocking or findings) and not truncated and corrector is None and retry_budget is None:
        logger.warning("ScriptForge output needs correction but the first call used most of the output budget "
                       "(no retry): errors=%s blocking=%s findings=%s", errors, blocking, findings)
    elif (errors or blocking or findings) and not truncated:
        logger.warning("ScriptForge output needs correction (retrying once): errors=%s blocking=%s findings=%s",
                       errors, blocking, findings)
        retry = None
        mark_stage("correcting")
        try:
            if corrector is not None:
                retry = await corrector(files, errors + blocking, verify_pipeline.retry_findings(report))
            else:
                retry_messages = messages + [
                    {"role": "assistant", "content": raw},
                    {"role": "user", "content": _correction_message(errors + blocking, findings)},
                ]
                noted = {"refusal_note": True} if budget is not None and budget.refusal_note else {}
                retry = await _claude_complete(retry_messages, model=model, max_tokens=retry_budget, **noted)
        except Exception:
            # The first output stands: delivered when it only had findings,
            # refused below (with the first call's usage) when it can't run.
            logger.exception("ScriptForge correction retry failed; judging the first output alone")
        mark_stage("checking")
        if retry is not None:
            retry_raw, retry_truncated, retry_usage, *given = retry
            _add_usage(total_usage, retry_usage)  # retry cost counts even if we keep the first result
            retry_files, retry_installation = given[0] if given and given[0] is not None \
                else parse_script_output(retry_raw)
            retry_files = _straightened(_with_kit([dict(f) for f in retry_files]))
            if screenshot:
                names = list(dict.fromkeys(names + screenshot_names(retry_raw)))
            retry_errors, retry_report = await check(retry_files, names)
            first_report = report
            first_score = _attempt_score(files, truncated, errors, report, require_fxmanifest, external_files)
            retry_score = _attempt_score(retry_files, retry_truncated, retry_errors, retry_report,
                                         require_fxmanifest, external_files)
            if retry_score <= first_score:
                raw, truncated, files, errors, report = (retry_raw, retry_truncated, retry_files, retry_errors,
                                                         retry_report)
                installation = retry_installation
                blocking = verify_pipeline.blocking_errors(report)
        if errors or blocking:
            logger.warning("ScriptForge validation still failing after retry: %s", errors + blocking)
    elif errors or blocking:
        logger.warning("ScriptForge validation failed (truncated output, no retry): %s", errors + blocking)

    # Preserve the callers' more specific empty/incomplete-output errors;
    # reject complete resources that still contain known validation defects.
    unrunnable = errors + blocking
    if (unrunnable and _usable(files, require_fxmanifest)
            and not _incomplete_reasons(files, truncated, external_files)):
        raise UnusableOutputError(failed_validation(unrunnable), usage=total_usage, model=model)

    return {
        "files":             files,
        "raw":               raw,
        "truncated":         truncated,
        "installation":      installation,
        "validated":         not errors,
        "validation_errors": errors,
        "verification":      verify_pipeline.finalize(report, retried=first_report is not None,
                                                      first=first_report),
        "usage":             total_usage,
        "model":             model,
    }


def _with_readme(files: "list[dict]", framework: str, title: str, installation: str = "",
                 verification: Optional[dict] = None,
                 keep_files: "tuple[str, ...]" = ()) -> "list[dict]":
    """Append the auto-derived README.md as an extra result file. Runs AFTER
    validation so the README never triggers validator errors or retries.
    `keep_files` (a conversion's declared files that were never uploaded) get
    their own README section telling the user to copy them over. A GTA VI
    resource gets SixM's install steps instead (sixm_build.readme_file)."""
    if _is_sixm():
        files = sixm_build.with_languages(files)
        readme = sixm_build.readme_file(files, title, installation, verification)
        return files + [readme] if readme else files
    readme = build_readme_file(files, framework, title, installation, verification, list(keep_files))
    return files + [readme] if readme else files


def _incomplete_reasons(files: "list[dict]", truncated: bool,
                        external_files: "tuple[str, ...]" = ()) -> "list[str]":
    """Reasons the parsed output is not a runnable resource: the response was cut
    at the token ceiling, a file ends mid-construct, or a manifest-declared file
    was never produced. Empty list = complete. Used to withhold the credit charge
    (see _save_generation): the file-count gate (has_usable_files) alone passes a
    truncated multi-file resource, so completeness is judged separately here.
    `external_files` are declared paths the user already has (a conversion's
    assets that were never uploaded) — not expected in the output."""
    if _is_sixm():
        return sixm_build.incomplete_reasons(files, truncated)
    reasons: "list[str]" = []
    if truncated:
        reasons.append("the response hit the model's output-token ceiling")
    for name, defect in find_incomplete_files(files):
        reasons.append(f"{name} ends mid-construct ({defect})")
    for ref in find_missing_manifest_files(files, external_files):
        reasons.append(f"declared file '{ref}' was never produced")
    return reasons


def too_big_to_write(model: str, update: bool = False, in_parts: bool = False) -> str:
    """Why a build cut off at its output limit delivered nothing, and what to
    do instead. Since 2026-11-30 the same request never runs as one generation
    again (main._chat_build): it is offered in parts, at a price by its size,
    or as a core first version — the page shows both above the message box
    (lib/sizeWarning.ts) — so the advice names them and no larger tier, which
    until then sent one account from RPForge 2.0 to Standard and back. An
    update writes the whole resource again: in parts, or a smaller change.
    `in_parts`: a build in parts whose price could not pay for its last files
    — the plan was bigger than its estimate, and only a smaller one is left."""
    label = tier_label(tier_for_model(model) or "standard")
    if _is_sixm():
        return sixm_build.too_big_to_write(label, update)
    if in_parts:
        return ("this script turned out bigger than its price pays for, and writing stopped before the last file "
                "was finished. Build a core first version and add the rest as changes, or ask the planner for a "
                "smaller first version")
    if update:
        return (f"the script is too big to write again in one go — an update writes every file anew, and {label} "
                "reached its output limit before it finished. Build the update in parts, or ask for a smaller change")
    return (f"this script is too big to write in one go — {label} reached its output limit before it finished. "
            "Build it in parts, or build a core first version and add the rest as changes")


async def _finish_script(messages: list, raw: str, truncated: bool, usage: dict,
                         resolved_framework: str, description: str, model: str, screenshot: bool = False,
                         own_words: str = "", plan_edits: "Sequence[tuple[str, str]]" = (),
                         update: bool = False, budget: "Optional[_BuildBudget]" = None, corrector=None,
                         in_parts: bool = False, parsed: "Optional[tuple[list[dict], str]]" = None) -> dict:
    """Shared tail of generate_script / stream_generate_script: parse + validate
    (with the one-shot correction retry) the complete raw text, gate on
    usability/completeness, and shape the result dict. Identical for both the
    non-streaming and streaming callers — the model call is the only thing that
    differs between them. `update`: an "Update script" (stream_edit_script),
    for what a cut-off one tells the user (too_big_to_write). `budget`: the
    build's cost cap, which the correction retry stays under; `corrector` and
    `in_parts`: a build in parts (stream_build_in_parts) corrects single files
    and says so when it ran out of room; `parsed`: its files as its steps read
    them (_complete_validated)."""
    checked = await _complete_validated(messages, raw, truncated, usage, framework=resolved_framework, model=model,
                                        description=description, screenshot=screenshot, own_words=own_words,
                                        plan_edits=plan_edits, budget=budget, corrector=corrector, parsed=parsed)
    # Report the provider's known stop condition before missing-file symptoms.
    # _complete_validated skips correction calls for truncated responses. Until
    # 2026-10-28 it said only that the limit was reached and that no retry was
    # made — a client asking RPForge 2.0 for a 200-feature HUD learned nothing
    # about what to do next.
    if checked["truncated"]:
        raise UnusableOutputError(too_big_to_write(model, update, in_parts), usage=checked["usage"],
                                  model=model, category="truncated")
    if not _usable(checked["files"]):
        raise UnusableOutputError(
            sixm_build.UNUSABLE if _is_sixm() else
            "the model did not return a usable resource (missing fxmanifest.lua "
            "or fewer than two non-empty files)",
            usage=checked["usage"], model=model,
        )
    reasons = _incomplete_reasons(checked["files"], checked["truncated"])
    if reasons:
        raise UnusableOutputError(
            "the generated resource is incomplete — " + "; ".join(reasons)
            + ". A script that cannot run is not charged",
            usage=checked["usage"], model=model,
        )
    title = script_title(description)
    result = {
        "title":             title,
        "framework":         resolved_framework,
        "files":             _with_readme(checked["files"], resolved_framework, title, checked["installation"],
                                          checked["verification"]),
        "raw":               checked["raw"],
        "truncated":         checked["truncated"],
        "installation":      checked["installation"],
        "validated":         checked["validated"],
        "validation_errors": checked["validation_errors"],
        "verification":      checked["verification"],
        "model":             model,
        "usage":             checked["usage"],
    }
    if budget is not None and budget.continued:
        result["continuations"] = budget.continued  # calls that went on from an output limit
    return result


async def generate_script(description: str, framework: str, features: str = "",
                          model: str = _SCRIPTFORGE_MODEL) -> dict:
    user, resolved_framework = _build_user_prompt(description, framework, features)
    text = f"{description}\n{features}"
    nui = wants_nui_design(text)
    kit = kit_use(text)
    if nui:
        user = _with_look(user, kit)
    with _prompt_profile(resolved_framework, nui, kit=kit):
        messages = [{"role": "user", "content": user}]
        raw, truncated, usage = await _claude_complete(messages, model=model)
        return await _finish_script(messages, raw, truncated, usage, resolved_framework, description, model)


def _build_budget(model: str) -> _BuildBudget:
    """The cost cap of one build at its tier's own price (model_tiers.BUILD_COST_CAP_EUR)."""
    return _BuildBudget(model, build_cost_cap_usd(tier_for_model(model), admin_metrics.USD_TO_EUR))


async def _stream_script(messages: list, resolved_framework: str, description: str, model: str,
                         nui: bool = False, images: bool = False, own_words: str = "",
                         plan_edits: "Sequence[tuple[str, str]]" = (), update: bool = False, core: bool = False,
                         kit: Optional[KitUse] = None, cap_usd: Optional[float] = None,
                         platform: Optional[PlatformRequest] = None):
    """Shared body of the streaming script generators: stream the model call,
    forward chunk/file_start, mark the commit point, then run the same
    parse/validate/completeness gate as the non-streaming path and yield one
    ('done', result). A call that stops at its output limit is continued while
    the build's cost cap pays for it (_stream_continued), before the commit
    point: everything the client reads until then is still a first draft.
    `core`: a core first version — what it left for later is in the result."""
    with _prompt_profile(resolved_framework, nui, images, kit, platform):
        # `cap_usd`: a size quote's budget (a build sent with screenshots).
        budget = _BuildBudget(model, cap_usd) if cap_usd is not None else _build_budget(model)
        raw, truncated, usage = "", False, {}
        mark_stage("writing")
        async for kind, payload in _stream_continued(messages, budget):
            if kind == "final":
                raw, truncated, usage = payload["raw"], payload["truncated"], payload["usage"]
            else:
                yield kind, payload
        mark_stage("checking")
        yield "committed", None
        extra = {"screenshot": True, "own_words": own_words, "plan_edits": plan_edits} if images else {}
        result = await _finish_script(messages, raw, truncated, usage, resolved_framework, description, model,
                                      update=update, budget=budget, **extra)
        if core:
            result["core"] = True
            result["left_out"] = build_parts.left_out(raw)
        yield "done", result


# A core first version (2026-11-30): what a request too big for one generation
# gets when its owner picks "Build a core first version" instead of the build
# in parts — one generation at the tier's own price, told how much fits.
CORE_SCOPE = """Scope: this specification is too large for one answer, so build its CORE FIRST VERSION now. Choose the features the resource cannot work without and build those completely, in at most about {lines} lines of code across all files; leave the rest for later changes. Every file you write must be complete, and the resource must run as it is. After the INSTALLATION section, end with one line `LEFT OUT: ...` that names each feature left for a later change, briefly."""


def core_scope(model: str) -> str:
    return CORE_SCOPE.format(lines=build_size.core_lines(tier_for_model(model)))


async def stream_generate_script(description: str, framework: str, features: str = "",
                                 model: str = _SCRIPTFORGE_MODEL, images: "Optional[list[dict]]" = None,
                                 own_words: str = "", plan_edits: "Sequence[tuple[str, str]]" = (),
                                 core: bool = False, cap_usd: Optional[float] = None,
                                 recent_looks: "Sequence[ui_kit.Look]" = (), platform: Optional[str] = None):
    """Async-generator twin of generate_script for SSE. Yields ('chunk', str) and
    ('file_start', {name, index, total}) as the model writes, ('committed',
    None) once its first attempt has been streamed in full, then exactly one
    ('done', result) — result has the same shape generate_script returns. Raises
    UnusableOutputError on failure (same rules, nothing streamed as 'chunk' is
    charged for). The validation-retry pass, if the first output fails static
    checks, runs silently via _finish_script — not streamed live. From the
    commit point on, a client that leaves no longer cancels the run
    (main._sse_response): the whole first draft is written by then.

    `images` ([{media_type, data}]): screenshots of the UI to rebuild — sent as
    image blocks before the text, with SCREENSHOT_RULE and the NUI design module.
    `own_words`: what the user wrote in the thread, `plan_edits`: the plans
    they sent with the plan each replaced — names they wrote are theirs, not
    copied from a screenshot (copied_screenshot_names). `core`: a core first
    version of a request too big for one generation (CORE_SCOPE).
    `recent_looks`: the account's last UI looks, when the user said nothing
    about the look (kit_use).
    `platform`: platforms.GTA6 for a GTA VI (SixM) build — the request and that
    platform's own prompt, none of what the arguments above add for FiveM."""
    if platform == platforms.GTA6:
        user = sixm_build.build_prompt(description)
        if core:
            user = f"{user}\n\n{core_scope(model)}"
        async for event in _stream_script([{"role": "user", "content": user}], sixm_build.FRAMEWORK, description,
                                          model, core=core, cap_usd=cap_usd,
                                          platform=PlatformRequest(platform, sixm_build.english(description))):
            yield event
        return
    user, resolved_framework = _build_user_prompt(description, framework, features)
    nui = bool(images) or wants_nui_design(f"{description}\n{features}")
    kit = kit_use(f"{description}\n{features}", images=bool(images), recent=recent_looks)
    if nui:
        user = _with_look(user, kit)
    if core:
        user = f"{user}\n\n{core_scope(model)}"
    content = _with_images(user, images, SCREENSHOT_TURN_NOTE)
    async for event in _stream_script([{"role": "user", "content": content}], resolved_framework,
                                      description, model, nui=nui, images=bool(images), own_words=own_words,
                                      plan_edits=plan_edits, core=core, cap_usd=cap_usd, kit=kit):
        yield event


_EDIT_INSTRUCTIONS = """Here is the current version of this FiveM resource:

{file_blocks}

Update it so it matches the revised specification below. Keep everything the specification does not change. Output EVERY file of the resource in full using the same '=== filename ===' delimiters — no diffs, no "unchanged" placeholders, nothing omitted.

Revised specification:
{spec}"""


# Every generated README opens with this line (readme_generator.build_readme).
_AUTO_README_MARKER = "FiveM resource generated by RP Forge ScriptForge."


def _is_auto_readme(f: dict) -> bool:
    opening = (f.get("content") or "")[:500]
    return (f.get("name") or "").lower() == "readme.md" and (_AUTO_README_MARKER in opening
                                                            or sixm_build.AUTO_README_MARKER in opening)


def _edit_context_files(files: "list[dict]") -> "list[dict]":
    """The files an edit sends back to the model: everything except the README
    RP Forge generated itself (rebuilt after validation from the new files) and
    the UI kit (ui_kit: never read or written by a model, given back as it
    is). A README the model or the user wrote is part of the resource and is
    kept."""
    return [f for f in ui_kit.without(files) if not _is_auto_readme(f)]


def resource_blocks(files: "list[dict]") -> str:
    """A built resource as an edit sends it to the model: each file under its
    '=== name ===' line, the auto-generated README left out."""
    return "\n\n".join(f"=== {f['name']} ===\n{f.get('content', '')}" for f in _edit_context_files(files))


# Rough output tokens per character of Lua/HTML/JS source (code tokenizes at
# about 3-4 characters per token; the low end keeps the estimate cautious).
_CHARS_PER_TOKEN = 3.0
# An edit re-emits every file in full, so the resource must fit in this share of
# the tier's output ceiling — the rest is headroom for the change itself (and,
# on Pro, for its reasoning, which shares the same budget).
_EDIT_BUDGET_SHARE = 0.7


def edit_budget(files: "list[dict]", model: str) -> "tuple[int, int]":
    """(estimated output tokens to re-emit the resource, tokens it may use on
    `model`). When the first exceeds the second an "Update script" on that tier
    would almost certainly be cut off at the ceiling — main._chat_build refuses
    it up front instead of spending a full-ceiling call that can't be charged."""
    chars = sum(len(f.get("content") or "") + len(f.get("name") or "") + 10
                for f in _edit_context_files(files))
    return int(chars / _CHARS_PER_TOKEN), int(model_max_tokens(model) * _EDIT_BUDGET_SHARE)


async def stream_edit_script(files: "list[dict]", plan: str, framework: str,
                             model: str = _SCRIPTFORGE_MODEL, images: "Optional[list[dict]]" = None,
                             own_words: str = "", plan_edits: "Sequence[tuple[str, str]]" = (),
                             cap_usd: Optional[float] = None, platform: Optional[str] = None):
    """Chat "Update script": regenerate an existing resource against the latest
    plan, with its current files as context. Same event contract and the same
    validation/completeness gate as stream_generate_script. The auto-generated
    README.md is left out of the context (it is rebuilt after validation).
    `images`: screenshots sent with the change, as in stream_generate_script.
    A name already in the resource came with the build the user accepted (a
    screenshot of it running shows it again): re-emitting it is not a copy.
    `platform`: as in stream_generate_script."""
    if platform == platforms.GTA6:
        content = sixm_build.update_prompt(resource_blocks(files), plan)
        async for event in _stream_script([{"role": "user", "content": content}], sixm_build.FRAMEWORK, plan, model,
                                          update=True, cap_usd=cap_usd,
                                          platform=PlatformRequest(platform, sixm_build.english(plan))):
            yield event
        return
    spec_prompt, resolved_framework = _build_user_prompt(plan, framework, "")
    blocks = resource_blocks(files)
    nui = bool(images) or wants_nui_design(plan, files)
    kit = kit_use(plan, files, bool(images))
    if nui:
        spec_prompt = _with_look(spec_prompt, kit)
    content = _EDIT_INSTRUCTIONS.format(file_blocks=blocks, spec=spec_prompt)
    async for event in _stream_script([{"role": "user", "content": _with_images(content, images, SCREENSHOT_TURN_NOTE)}],
                                      resolved_framework, plan, model, nui=nui, images=bool(images),
                                      own_words=f"{own_words}\n{blocks}", plan_edits=plan_edits, update=True,
                                      cap_usd=cap_usd, kit=kit):
        yield event


# ── A build in parts (2026-11-30; build_parts has the design) ────────────────

def _text_block(text: str, cache: bool = False) -> dict:
    block = {"type": "text", "text": text}
    if cache:
        block["cache_control"] = {"type": "ephemeral"}
    return block


def _content_blocks(content) -> "list[dict]":
    """A user turn's content as a list of blocks (it is a plain string without screenshots)."""
    return [_text_block(content)] if isinstance(content, str) else list(content)


def _file_blocks(files: "list[dict]") -> "list[dict]":
    """The files written so far, one block each — a step's request is the one
    before it plus one block, so each step reads the files before it from the
    prompt cache — with the cache breakpoint on the newest."""
    blocks = [_text_block(f"=== {f['name']} ===\n{f.get('content', '')}") for f in files]
    if blocks:
        blocks[-1]["cache_control"] = {"type": "ephemeral"}
    return blocks


def _is_file(name: str) -> bool:
    return not build_parts.is_note(name)


def _ran_out(budget: _BuildBudget, model: str, why: str) -> UnusableOutputError:
    logger.warning("scriptforge.parts stopped: %s (model=%s spent=$%.3f cap=$%.3f)", why, model, budget.spent_usd,
                   budget.cap_usd)
    return UnusableOutputError(too_big_to_write(model, in_parts=True), usage=dict(budget.usage), model=model,
                               category="truncated")


async def stream_build_in_parts(description: str, framework: str, *, model: str, credits: int,
                                files: "Optional[list[dict]]" = None, images: "Optional[list[dict]]" = None,
                                own_words: str = "", plan_edits: "Sequence[tuple[str, str]]" = (),
                                recent_looks: "Sequence[ui_kit.Look]" = ()):
    """A build too big for one generation, written file by file (build_parts):
    the same events as stream_generate_script — every file announced as its
    step starts, ('committed', None) once the last file is written, one
    ('done', result) — and the same validation, verification and completeness
    gate on the files put together. `credits` is what it charges: its cost cap
    is COST_FLOOR_PER_CREDIT for each (model_tiers.build_cost_cap_usd), every
    call is given only the output tokens that cap still pays for, and the
    model is told how many lines of code that is before it plans the files.
    `files`: the resource an update starts from. A step that stops at its
    output limit is continued like any call (_stream_continued); a build that
    runs out of room is not delivered and never charged, like every failure.

    The one correction is a file's own: a file the checks found a problem in
    is written again alone (build_parts.problems_by_file), never the whole
    resource, and the better-scoring whole is kept."""
    tier = tier_for_model(model)
    budget = _BuildBudget(model, build_cost_cap_usd(tier, admin_metrics.USD_TO_EUR, credits))
    update = bool(files)
    nui = bool(images) or wants_nui_design(description, files)
    kit = kit_use(description, files, bool(images), () if update else recent_looks)
    if update:
        spec, resolved_framework = _build_user_prompt(description, framework, "")
        spec = _with_look(spec, kit) if nui else spec
        before = resource_blocks(files)
        opening = build_parts.UPDATE_OPENING.format(file_blocks=before, spec=spec)
        own_words = f"{own_words}\n{before}"
    else:
        opening, resolved_framework = _build_user_prompt(description, framework, "")
        opening = _with_look(opening, kit) if nui else opening
    lead = _content_blocks(_with_images(opening, images, SCREENSHOT_TURN_NOTE))
    part_ceiling = staged_part_max_tokens(tier)
    # Every step at one effort, so they share the prompt cache; low where the
    # tier sets one: the design is made in step 1 and written down for the rest.
    effort = "low" if model_effort(model) else None
    total_lines = build_parts.lines_for(staged_code_tokens(tier, credits, admin_metrics.USD_TO_EUR))

    def room_for(fresh: int, cached: int, ceiling: int) -> int:
        return min(ceiling, affordable_output_tokens(model, budget.room_usd, fresh + CONTINUE_PROMPT_TOKENS, cached))

    with _prompt_profile(resolved_framework, nui, bool(images), kit):
        # Step 1: the manifest, the config, CONTRACT and PARTS.
        messages = [{"role": "user", "content": lead + [_text_block(build_parts.frame_instructions(
            total_lines, build_parts.file_lines_for(part_ceiling)))]}]
        raw, truncated, usage = "", False, {}
        mark_stage("writing step 1 (fxmanifest.lua, config.lua)")
        async for kind, payload in _stream_continued(messages, budget, max_tokens=part_ceiling,
                                                     ceiling=part_ceiling, header_filter=_is_file, effort=effort):
            if kind == "final":
                raw, truncated, usage = payload["raw"], payload["truncated"], payload["usage"]
            else:
                yield kind, payload
        if truncated:
            raise _ran_out(budget, model, "step 1 reached its output limit")
        yield "chunk", "\n\n"
        blocks, _ = parse_step_output(raw, build_parts.is_note)
        notes = {b["name"].strip().upper(): b["content"] for b in blocks if build_parts.is_note(b["name"])}
        done = [b for b in blocks if build_parts.is_file_name(b["name"])]
        # A sub-heading inside the notes ('=== Events ===') parses as a block
        # of its own: it stays with the contract, and is never a file.
        stray = [f"{b['name']}\n{b['content']}" for b in blocks
                 if not build_parts.is_note(b["name"]) and not build_parts.is_file_name(b["name"])]
        if stray:
            notes[build_parts.CONTRACT_NAME] = "\n\n".join([notes.get(build_parts.CONTRACT_NAME, "")] + stray).strip()
        manifest = next((f for f in done if f["name"].lower() == build_parts.MANIFEST_NAME), None)
        if manifest is None:
            raise UnusableOutputError("the model did not return a usable resource (missing fxmanifest.lua "
                                      "or fewer than two non-empty files)", usage=dict(budget.usage), model=model)
        roles_of = security_scan.Manifest(manifest["content"])
        # The UI kit is the server's file: never a part for the model to write.
        declared = [name for name in manifest_references(manifest["content"])
                    if kit is None or name.rsplit("/", 1)[-1].lower() != ui_kit.KIT_NAME]
        parts = build_parts.plan_parts(declared, build_parts.parse_parts(notes.get(build_parts.PARTS_NAME, "")),
                                       [f["name"] for f in done],
                                       {name: roles_of.role_of(name) or "" for name in declared})
        if len(parts) > build_parts.MAX_PARTS:
            raise _ran_out(budget, model, f"{len(parts)} files planned")
        left_out = build_parts.left_out(notes.get(build_parts.PARTS_NAME, ""))
        contract = notes.get(build_parts.CONTRACT_NAME, "")
        context = list(done)
        if contract:
            context.append({"name": build_parts.CONTRACT_NAME, "content": contract})
        logger.info("scriptforge.parts model=%s credits=%s lines=%s step1=%s parts=%s", model, credits, total_lines,
                    [f["name"] for f in done], [(p.name, p.lines) for p in parts])
        total = len(done) + len(parts)
        installation = ""
        # Steps 2…: one file a call, the files before it above.
        for index, part in enumerate(parts):
            if any(f["name"].lower() == part.name.lower() for f in done):
                continue  # an earlier step wrote it along with its own file
            fresh, cached = _request_tokens(usage)
            ceiling = build_parts.part_max_tokens(part, part_ceiling)
            # Next to the last step's request: what it wrote is new, the rest is read from the cache.
            allowed = room_for(fresh + (usage.get("output_tokens", 0) or 0), cached, ceiling)
            if allowed < CONTINUATION_MIN_TOKENS:
                raise _ran_out(budget, model, f"no room left for {part.name}")
            remaining = [p.name for p in parts[index + 1:]
                         if not any(f["name"].lower() == p.name.lower() for f in done)]
            messages = [{"role": "user", "content": lead + _file_blocks(context) + [_text_block(
                build_parts.part_instructions(part, len(done) + 1, total, remaining))]}]
            raw, truncated = "", False
            mark_stage(f"writing step {len(done) + 1} of {total} ({part.name})")
            async for kind, payload in _stream_continued(messages, budget, max_tokens=allowed, ceiling=ceiling,
                                                         header_filter=_is_file, effort=effort, total_files=total):
                if kind == "final":
                    raw, truncated, usage = payload["raw"], payload["truncated"], payload["usage"]
                else:
                    yield kind, payload
            if truncated:
                raise _ran_out(budget, model, f"{part.name} reached its output limit")
            written, notes_after = parse_step_output(raw, [part.name] + remaining, unheaded_as=part.name)
            written = [f for f in written if build_parts.is_file_name(f["name"]) and (f.get("content") or "").strip()
                       and not any(d["name"].lower() == f["name"].lower() for d in done)]
            if not any(f["name"].lower() == part.name.lower() for f in written):
                if len(written) == 1 and written[0]["name"] == "output.lua":
                    written[0]["name"] = part.name  # the file without its delimiter line
                    ext = part.name.rsplit(".", 1)[-1].lower() if "." in part.name else "lua"
                    written[0]["language"] = _EXT_LANG.get(ext, "lua")
                else:
                    raise UnusableOutputError(f"the generated resource is incomplete — `{part.name}` was never "
                                              "produced. A script that cannot run is not charged",
                                              usage=dict(budget.usage), model=model)
            done.extend(written)
            context.extend(written)
            installation = notes_after or installation
            yield "chunk", "\n\n"
        if left_out:
            installation = (installation + "\n\n" if installation else "INSTALLATION:\n") + f"LEFT OUT: {left_out}"
        whole = build_parts.assemble(done, installation)
        mark_stage("checking")
        yield "committed", None

        async def correct(now: "list[dict]", problems: "list[str]", findings: "list[dict]"):
            """Write each file with a problem again, alone, while there is room."""
            targets = build_parts.problems_by_file([f["name"] for f in now], problems, findings)
            fixed: "dict[str, str]" = {}
            spent: dict = {}
            fresh, cached = _request_tokens(usage)
            base = lead + _file_blocks(context)
            for name, why in targets:
                current = next(f for f in now if f["name"] == name)
                size = -(-len((current.get("content") or "").encode("utf-8")) // 2)
                allowed = room_for(fresh + (usage.get("output_tokens", 0) or 0), cached, part_ceiling)
                if allowed < max(CONTINUATION_MIN_TOKENS, size // 2):
                    logger.info("scriptforge.parts correction skipped for %s: no room", name)
                    continue
                request = [{"role": "user", "content": base + [_text_block(
                    build_parts.correction_instructions(name, why))]}]
                mark_stage(f"correcting {name}")
                try:
                    again, cut, cost = await _claude_complete(request, model=model, max_tokens=allowed,
                                                              effort=effort, refusal_note=budget.refusal_note)
                except Exception:
                    logger.exception("scriptforge.parts correction of %s failed", name)
                    continue
                budget.add(cost)
                _add_usage(spent, cost)
                rewritten = next((f for f in parse_step_output(again, [name], unheaded_as=name)[0]
                                  if f["name"].lower() in (name.lower(), "output.lua")), None)
                if cut or rewritten is None or not (rewritten.get("content") or "").strip():
                    continue
                fixed[name] = rewritten["content"]
            if not fixed:
                return None
            after = [dict(f, content=fixed.get(f["name"], f["content"])) for f in now]
            return build_parts.assemble(after, installation), False, spent, (after, installation)

        extra = {"screenshot": True, "own_words": own_words, "plan_edits": plan_edits} if images else {}
        result = await _finish_script(messages, whole, False, dict(budget.usage), resolved_framework, description,
                                      model, update=update, budget=budget, corrector=correct, in_parts=True,
                                      parsed=(done, installation), **extra)
        result["parts"] = total
        result["left_out"] = left_out
        yield "done", result


# A paste needs at least this many delimited blocks to count as a whole-resource
# conversion — a single file wrapped in one stray '=== name ===' header is still
# single-file conversion, just coincidentally delimited.
_MULTI_FILE_MIN_BLOCKS = 2


# A convert request's own files: '=== name ===' blocks, as the browser joins a
# zip's files (lib/chat.ts zipToBlocks) or as the user pastes them. Unlike the
# model's output, only a header that names a file starts a block — a Lua file's
# section comments ('-- === Config ===') are its code — and a block is the
# user's text as sent: no INSTALLATION split, no markdown cleanup (a README
# keeps its '## Installation', fences and rules). lib/convertBlocks.ts counts
# the same headers for the price the button shows.
_CONVERT_HEADER_RE = re.compile(
    rf"^{_DELIM_PREFIX}==={_HWS}([^\s=][^\n=]*\.[A-Za-z0-9]{{1,8}}){_HWS}===[^\n]*\n", re.MULTILINE)


def _convert_blocks(code: str) -> "list[tuple[str, str]]":
    heads = list(_CONVERT_HEADER_RE.finditer(code))
    return [(m.group(1).strip(), code[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(code)])
            for i, m in enumerate(heads)]


def pasted_files(code: str) -> "list[dict]":
    """The files of a conversion's input: its '=== file ===' blocks, or the one
    pasted file (platforms.of_files reads whose code it is)."""
    blocks = _convert_blocks(code or "") or [("pasted.lua", code or "")]
    return [{"name": name, "content": content} for name, content in blocks]


def _code_lines(text: str) -> int:
    """Lines holding anything but spaces, tabs and carriage returns — the
    frontend counts the same way (lib/convertBlocks.ts convertLines)."""
    return sum(1 for line in text.split("\n") if line.strip(" \t\r\f\v"))


def convert_lines(code: str) -> int:
    """The lines of Lua and JavaScript a conversion's input holds — what it is
    priced by (model_tiers.convert_credits). A whole resource ('=== file ==='
    blocks): the lines of its .lua and .js files. A single pasted file: all of
    its lines. Blank lines never count."""
    code = (code or "").strip()
    blocks = _convert_blocks(code)
    if len(blocks) < _MULTI_FILE_MIN_BLOCKS:
        return _code_lines(code)
    return sum(_code_lines(content) for name, content in blocks
               if name.lower().endswith(CONVERT_CODE_EXTENSIONS))


def _detect_convert_files(code: str) -> "list[dict]":
    """Parse a paste in ScriptForge's '=== filename ===' delimited format.
    Returns [] when the input has fewer than _MULTI_FILE_MIN_BLOCKS blocks —
    that's single-file conversion, handled by the legacy code path unchanged.
    The UI kit of a resource RP Forge built is left out (_convert_input)."""
    return _convert_input(code)[0]


def _convert_input(code: str) -> "tuple[list[dict], Optional[dict]]":
    """(the files a whole-resource conversion sends the model, the resource's
    UI kit file or None). The kit is no framework code: it is not sent, not
    expected back, and the converted resource gets it as it came."""
    files = _convert_files(code)
    return ui_kit.without(files), ui_kit.find(files)


def _convert_files(code: str) -> "list[dict]":
    blocks = _convert_blocks(code)
    if len(blocks) < _MULTI_FILE_MIN_BLOCKS:
        return []
    files: "list[dict]" = []
    by_name: "dict[str, dict]" = {}
    for name, content in blocks:
        content = content.strip("\r\n")  # the blank line the blocks are joined with
        if not content.strip():
            continue
        if name.lower() in by_name:      # a paste that names a file twice: one file
            by_name[name.lower()]["content"] += "\n\n" + content
            continue
        entry = {"name": name, "language": _EXT_LANG.get(name.rsplit(".", 1)[-1].lower(), "lua"),
                 "content": content}
        by_name[name.lower()] = entry
        files.append(entry)
    # A zip wrapped in a folder ('qb-lab/fxmanifest.lua', ...) must reach the
    # model — and the fxmanifest-keyed completeness checks on its output — as
    # a root-level resource. Otherwise _incomplete_reasons finds no
    # 'fxmanifest.lua', skips the manifest checks and charges for a
    # conversion that dropped a declared file.
    prefix = resource_root_prefix([f["name"] for f in files])
    if prefix:
        files = [{**f, "name": f["name"][len(prefix):]} for f in files]
    return files


def is_multi_file_convert(code: str) -> bool:
    """Whether a convert request's `code` is a whole-resource (multi-file)
    paste/zip-derived input rather than a single-file paste. Callers use this
    BEFORE calling convert_script to gate credits at the right tier price."""
    return bool(_detect_convert_files(code))


# The rules every conversion follows: a single pasted file and a whole resource
# (an uploaded zip, or a '=== file ===' paste) alike. A conversion is a port —
# the source's behaviour is the spec, and anything the model "improves" on the
# way is a change nobody asked for. Each rule is one a real QBCore → ESX
# conversion broke: it added an on-foot restriction, dropped the on-duty check,
# merged the vehicle's driver with its network owner (so a bystander got the
# notification), read a Config key the user's config.lua never defined, and
# gated the ESX import on GetResourceState.
_CONVERT_RULES = """This is a framework port, not a rewrite: the converted code must behave exactly like the source, on {to_framework}. Change the framework API calls and nothing else:
- Keep every check the source makes (job, grade, on-duty, items/money, distance and its tolerance, cooldown, input validation), and add no gameplay restriction it does not have, such as "must be on foot" or "must be in a vehicle".
- Keep every player the source tells apart as a separate player. A vehicle's driver (who is notified) and its network owner (NetworkGetEntityOwner, the client that applies a change to the entity) are different players: never merge them. Every TriggerClientEvent and notification goes to the same player as in the source, with the same text.
- Notifications keep their type: QBCore 'primary' = ESX 'info' = Qbox 'inform'; 'success' and 'error' stay as they are. ESX sends one as TriggerClientEvent('esx:showNotification', src, msg, type).
- Never drop an on-duty check. QBCore/Qbox job.onduty <-> ESX job.onDuty: current ESX Legacy sets xPlayer.job.onDuty and older ESX has no such field, so a QBCore `job.onduty` check becomes `xPlayer.job.onDuty ~= false` on ESX (it refuses an off-duty Legacy player and passes where the field does not exist).
- Do not read any Config key the source does not already read, and keep literal values (tolerances, amounts, timings) literal: a key the config file does not define is nil at runtime.
- Get the framework object (ESX, QBCore) unconditionally at the top of the file, never inside `if GetResourceState(...) == 'started'`: when the framework is not started yet the object is nil either way and every handler crashes on it. What guarantees the start order is the framework resource (es_extended / qb-core / qbx_core) declared as a dependency in fxmanifest.lua.
- The resource's own event names stay exactly as they are, because its other files still use them. Only framework events change (e.g. QBCore:Client:OnPlayerLoaded -> esx:playerLoaded).
- QBCore's and Qbox's RemoveMoney and RemoveItem return whether they took anything. Where the source takes money or items and something is paid, granted, refunded or deposited after it, the converted code tests the removal itself: `if not Player.Functions.RemoveMoney('bank', price, 'reason') then <the source's not-enough branch> end`. This keeps the source's balance or count check; it adds no restriction.
- Code is plain ASCII: a Lua comment starts with `--`, never an em dash (—) or an en dash (–), and strings use straight quotes, never “ ” ‘ ’. Text inside the source's strings and comments stays as it is."""

_CONVERT_SINGLE_FILE_RULE = (
    "\n- Only this one file is converted: the resource's other files are not part of the input, so keep "
    "everything this file shares with them (event names, exports, Config keys) exactly as it is."
)

_CONVERT_MULTI_INSTRUCTIONS = """Convert this ENTIRE {from_framework} FiveM resource ({n} files) to {to_framework} in a single pass.

{rules}

Keep cross-file consistency:
- Event names (TriggerEvent / TriggerServerEvent / RegisterNetEvent / RegisterServerEvent) must still match between client and server files after conversion — do not rename one side only.
- Update fxmanifest.lua dependencies and client_scripts/server_scripts/shared_scripts to the target framework (qb-core <-> es_extended <-> qbx_core), including qbx_core module imports (@qbx_core/...) where Qbox is the target, and removing them where it is not.
- Preserve every config key referenced by other files — if a file reads Config.X, the converted config file must still define Config.X.
- Job grade definitions are keyed by STRINGS in QBCore's shared jobs ('0', '1') and by NUMBERS in Qbox (0, 1); ESX keeps grades in its job_grades table. At runtime the grade is a NUMBER everywhere (QBCore/Qbox job.grade.level, ESX xPlayer.job.grade) — convert grade comparisons and definitions to the target's form in every file that checks a grade.
- Convert money/item APIs consistently across every file that uses them (QBCore Player.Functions.* <-> ESX xPlayer.* <-> Qbox exports.qbx_core/exports['qbx_core']). Do not leave a dual-framework compatibility wrapper — the output targets {to_framework} only.
- SQL schema files (.sql) pass through UNCHANGED, verbatim — they are framework-agnostic.
- Output EVERY file using the exact same '=== filename ===' delimiters, one block per file, nothing omitted or summarized. Do not add commentary outside the file blocks.

Files:
{file_blocks}"""

_FX_VERSION_RE = re.compile(r"^[ \t]*fx_version\b", re.MULTILINE)


@contextmanager
def _kit_scope(kit: Optional[dict]):
    """Inside, a parsed answer whose page links the UI kit gets `kit` back
    (_with_kit): a conversion of a resource that came with one."""
    token = _generation_kit.set(KitUse((), kit) if kit is not None else None)
    try:
        yield
    finally:
        _reset_in_own_context(_generation_kit, token)


def _source_external_files(files_in: "list[dict]", kit: Optional[dict] = None) -> "tuple[str, ...]":
    """Paths the source's own fxmanifest.lua declares that the input does not
    carry: images, sounds and fonts (a zip upload keeps only source files), or a
    file the user left out. They are already in the user's resource folder, so
    the converted manifest keeps declaring them and no converted copy is
    expected — otherwise one .png in `files { }` made every conversion of that
    resource fail as "declared file was never produced"."""
    manifest = next((f for f in files_in if (f.get("name") or "").lower() == "fxmanifest.lua"), None)
    if manifest is None:
        return ()
    names = {(f.get("name") or "").lower() for f in files_in}
    if kit is not None:
        names.add((kit.get("name") or "").lower())   # given back with the result, not left to the user
    return tuple(dict.fromkeys(ref for ref in manifest_references(manifest.get("content") or "")
                               if ref.lower() not in names))


def _single_convert_external(code: str) -> "tuple[str, ...]":
    """A pasted fxmanifest.lua is converted on its own: none of the files it
    declares is part of the input, so none is expected back."""
    if not _FX_VERSION_RE.search(code or ""):
        return ()
    return _source_external_files([{"name": "fxmanifest.lua", "content": code}])


def _note_block(note: str) -> str:
    """The user's own instructions for a conversion (the chat's optional note),
    in English like every other prompt input."""
    note = to_english((note or "").strip())["text"].strip()
    if not note:
        return ""
    return ("\n\nThe user added this note about the conversion. Follow it wherever it does not "
            f"conflict with the rules above:\n{note}")


def _single_convert_prompt(code: str, from_framework: str, to_framework: str, note: str = "") -> str:
    rules = _CONVERT_RULES.format(to_framework=to_framework) + _CONVERT_SINGLE_FILE_RULE
    return (f"Convert this {from_framework} script to {to_framework}.\n\n{rules}{_note_block(note)}"
            f"\n\n```lua\n{code}\n```")


def _multi_convert_prompt(files_in: "list[dict]", from_framework: str, to_framework: str,
                          note: str = "") -> str:
    file_blocks = "\n\n".join(f"=== {f['name']} ===\n{f['content']}" for f in files_in)
    rules = _CONVERT_RULES.format(to_framework=to_framework)
    external = _source_external_files(files_in)
    if external:
        rules += ("\n- fxmanifest.lua also declares files that are not part of this upload (only source files "
                  "are uploaded): " + ", ".join(external) + ". Keep those entries exactly as they are and do not "
                  "output those files — the user already has them.")
    prompt = _CONVERT_MULTI_INSTRUCTIONS.format(
        from_framework=from_framework, to_framework=to_framework,
        n=len(files_in), rules=rules, file_blocks=file_blocks,
    )
    note_block = _note_block(note)
    if note_block:
        # Before the file blocks, so the note isn't read as part of the last file.
        prompt = prompt.replace("\n\nFiles:\n", note_block + "\n\nFiles:\n", 1)
    return prompt


async def _finish_convert_single(messages: list, raw: str, truncated: bool, usage: dict,
                                 from_framework: str, to_framework: str, model: str,
                                 external_files: "tuple[str, ...]" = (),
                                 budget: "Optional[_BuildBudget]" = None) -> dict:
    """Shared tail of _convert_single / the streaming single-file path.
    `external_files`: see _single_convert_external. `budget`: the run's cost
    cap, which the correction retry must also stay under."""
    # Conversions may legitimately be a single file, so fxmanifest is optional.
    # Validate against the TARGET framework so Qbox conversions get qbx_core guards.
    checked = await _complete_validated(
        messages, raw, truncated, usage, require_fxmanifest=False, framework=to_framework, model=model,
        external_files=external_files, budget=budget,
    )
    if not has_usable_files(checked["files"], require_fxmanifest=False):
        raise UnusableOutputError(
            "the model returned no converted code",
            usage=checked["usage"], model=model,
        )
    reasons = _incomplete_reasons(checked["files"], checked["truncated"], external_files)
    if reasons:
        raise UnusableOutputError(
            "the converted code is incomplete — " + "; ".join(reasons)
            + ". Truncated output is not charged",
            usage=checked["usage"], model=model,
        )
    return {
        "title":             f"{from_framework} → {to_framework} conversion",
        "from_framework":    from_framework,
        "to_framework":      to_framework,
        "files":             checked["files"],
        "raw":               checked["raw"],
        "truncated":         checked["truncated"],
        "installation":      checked["installation"],
        "validated":         checked["validated"],
        "validation_errors": checked["validation_errors"],
        "verification":      checked["verification"],
        "model":             model,
        "usage":             checked["usage"],
    }


async def _finish_convert_multi(messages: list, raw: str, truncated: bool, usage: dict,
                                from_framework: str, to_framework: str, n_files: int, model: str,
                                external_files: "tuple[str, ...]" = (),
                                budget: "Optional[_BuildBudget]" = None, corrector=None,
                                parsed: "Optional[tuple[list[dict], str]]" = None) -> dict:
    """Shared tail of _convert_multi / the streaming whole-resource paths.
    Output format matches generate_script: delimited files + an appended README.
    `external_files` (see _source_external_files) are not expected back; the
    README tells the user to copy them over. `budget`, `corrector`, `parsed`:
    see _complete_validated (a conversion in parts corrects a file alone, and
    hands over its files as converted and kept)."""
    # Whole-resource conversions carry their own fxmanifest, but require_fxmanifest
    # stays False: a resource missing one already fails has_usable_files below with
    # a clearer message, and validate_script_files still runs its other checks.
    checked = await _complete_validated(
        messages, raw, truncated, usage, require_fxmanifest=False, framework=to_framework, model=model,
        external_files=external_files, budget=budget, corrector=corrector, parsed=parsed,
    )
    if not has_usable_files(checked["files"], require_fxmanifest=False):
        raise UnusableOutputError(
            "the model returned no converted code",
            usage=checked["usage"], model=model,
        )
    reasons = _incomplete_reasons(checked["files"], checked["truncated"], external_files)
    if reasons:
        raise UnusableOutputError(
            "the converted resource is incomplete — " + "; ".join(reasons)
            + ". Truncated output is not charged",
            usage=checked["usage"], model=model,
        )
    title = f"{from_framework} → {to_framework} conversion ({n_files} files)"
    return {
        "title":             title,
        "from_framework":    from_framework,
        "to_framework":      to_framework,
        "files":             _with_readme(checked["files"], to_framework, title, checked["installation"],
                                          checked["verification"], external_files),
        "raw":               checked["raw"],
        "truncated":         checked["truncated"],
        "installation":      checked["installation"],
        "validated":         checked["validated"],
        "validation_errors": checked["validation_errors"],
        "verification":      checked["verification"],
        "model":             model,
        "usage":             checked["usage"],
    }


async def _convert_single(code: str, from_framework: str, to_framework: str, model: str) -> dict:
    """Single-file conversion: one pasted script (or one pasted fxmanifest.lua)."""
    messages = [{"role": "user", "content": _single_convert_prompt(code, from_framework, to_framework)}]
    raw, truncated, usage = await _claude_complete(messages, model=model)
    return await _finish_convert_single(messages, raw, truncated, usage, from_framework, to_framework, model,
                                        _single_convert_external(code))


async def _convert_multi(files_in: "list[dict]", from_framework: str, to_framework: str, model: str,
                         kit: Optional[dict] = None) -> dict:
    """Whole-resource conversion: every file goes into ONE model call so event
    names, fxmanifest deps, config keys, job-grade types and money/item APIs
    stay consistent across the converted resource. `kit` is the resource's UI
    kit file (_convert_input): not sent, given back with the result."""
    messages = [{"role": "user", "content": _multi_convert_prompt(files_in, from_framework, to_framework)}]
    raw, truncated, usage = await _claude_complete(messages, model=model)
    with _kit_scope(kit):
        return await _finish_convert_multi(messages, raw, truncated, usage, from_framework, to_framework,
                                           len(files_in), model, _source_external_files(files_in, kit))


async def convert_script(code: str, from_framework: str, to_framework: str,
                         model: str = _SCRIPTFORGE_MODEL) -> dict:
    """Convert a script or a whole resource. Multi-file mode is auto-detected
    from `code`'s '=== filename ===' delimiters (the same format both a
    ScriptForge-generation paste and a zip-derived input use) — callers should
    gate credits with is_multi_file_convert(code) BEFORE calling this."""
    files_in, kit = _convert_input(code)
    if files_in:
        return await _convert_multi(files_in, from_framework, to_framework, model=model, kit=kit)
    return await _convert_single(code, from_framework, to_framework, model=model)


async def stream_convert_script(code: str, from_framework: str, to_framework: str,
                                model: str = _SCRIPTFORGE_MODEL, note: str = "",
                                credits: Optional[int] = None, in_parts: bool = False,
                                cap_usd: Optional[float] = None):
    """Async-generator twin of convert_script for SSE. Same single/multi-file
    auto-detection; yields ('chunk', str) and ('file_start', {name, index,
    total}) as the model writes (multi-file mode knows `total` up front — the
    input file count — single-file mode doesn't set it), ('committed', None)
    once the first attempt has been streamed in full (see
    stream_generate_script), then exactly one ('done', result). `note` is the
    chat's optional instruction for the conversion.

    `credits`: what the conversion charges in old credits (model_tiers.
    convert_credits; its tier's price when not given) — its cost cap
    (model_tiers.convert_cost_cap_usd). A call that stops at its output limit
    is continued while the cap pays for it, as a build's is, and the
    correction retry stays under it too. Until 2026-12-06 a conversion had no
    cap, so nothing was continued: a whole resource past one call's output
    was cut off and failed (#265). `in_parts`: a whole resource past
    model_tiers.CONVERT_INCLUDED_LINES is converted file by file
    (stream_convert_in_parts)."""
    files_in, kit = _convert_input(code)
    multi = bool(files_in)
    tier = tier_for_model(model)
    # `cap_usd`: the size quote's budget (pricing.quote_cap_eur), which replaces
    # the cap by credits.
    budget = _BuildBudget(model, cap_usd if cap_usd is not None else convert_cost_cap_usd(
        tier, credits if credits is not None else convert_min_credits(tier), admin_metrics.USD_TO_EUR))
    if multi and in_parts:
        async for event in stream_convert_in_parts(files_in, kit, from_framework, to_framework, model=model,
                                                   note=note, budget=budget):
            yield event
        return
    prompt = (
        _multi_convert_prompt(files_in, from_framework, to_framework, note) if multi
        else _single_convert_prompt(code, from_framework, to_framework, note)
    )
    messages = [{"role": "user", "content": prompt}]
    total = len(files_in) if multi else 1
    raw, truncated, usage = "", False, {}
    mark_stage("converting")
    async for kind, payload in _stream_continued(messages, budget, total_files=total):
        if kind == "final":
            raw, truncated, usage = payload["raw"], payload["truncated"], payload["usage"]
        else:
            yield kind, payload
    mark_stage("checking")
    yield "committed", None
    if multi:
        with _kit_scope(kit):
            result = await _finish_convert_multi(messages, raw, truncated, usage, from_framework, to_framework,
                                                 len(files_in), model, _source_external_files(files_in, kit),
                                                 budget=budget)
    else:
        result = await _finish_convert_single(messages, raw, truncated, usage, from_framework, to_framework, model,
                                              _single_convert_external(code), budget=budget)
    result["continuations"] = budget.continued  # calls that went on from an output limit
    yield "done", result


# A conversion in parts: the files of one call, by lines of the source.
CONVERT_PART_LINES = 600
CONVERT_PART_MAX_FILES = 8
# A part's output ceiling over its source's lines: a converted file is about
# as long as its source (model_tiers.TOKENS_PER_LINE a line), with slack for
# a longer target API and the call's own reasoning.
CONVERT_PART_SLACK = 1.5
CONVERT_PART_MIN_TOKENS = 4000


def _convert_order(name: str) -> int:
    """Which files a conversion in parts writes first: the manifest, the
    config, shared code, the server, the client — every later file sees the
    converted ones before it."""
    low = name.lower()
    base = low.rsplit("/", 1)[-1]
    if base == build_parts.MANIFEST_NAME:
        return 0
    if "config" in base:
        return 1
    if "shared" in low:
        return 2
    if "server" in low:
        return 3
    if "client" in low:
        return 4
    return 5


def convert_parts(files: "list[dict]") -> "list[list[dict]]":
    """The calls of a conversion in parts: the files in _convert_order (then
    as sent), consecutive ones grouped while they add up to at most
    CONVERT_PART_LINES lines and CONVERT_PART_MAX_FILES files; a bigger file
    is a call of its own (continued if it needs more than one)."""
    ordered = sorted(enumerate(files), key=lambda p: (_convert_order(p[1]["name"]), p[0]))
    parts: "list[list[dict]]" = []
    lines = 0
    for _, f in ordered:
        size = _code_lines(f.get("content") or "")
        if parts and lines + size <= CONVERT_PART_LINES and len(parts[-1]) < CONVERT_PART_MAX_FILES:
            parts[-1].append(f)
            lines += size
        else:
            parts.append([f])
            lines = size
    return parts


def _convert_parts_source(files_in: "list[dict]", from_framework: str, to_framework: str, note: str,
                          external: "tuple[str, ...]") -> str:
    """The cached head of every call of a conversion in parts: the rules and
    the whole source resource."""
    rules = _CONVERT_RULES.format(to_framework=to_framework)
    if external:
        rules += ("\n- fxmanifest.lua also declares files that are not part of this upload (only source files "
                  "are uploaded): " + ", ".join(external) + ". Keep those entries exactly as they are and do not "
                  "output those files — the user already has them.")
    blocks = "\n\n".join(f"=== {f['name']} ===\n{f['content']}" for f in files_in)
    return (f"This {from_framework} FiveM resource ({len(files_in)} files) is converted to {to_framework} file by "
            f"file: each request names the files to convert next, and the files already converted come after "
            f"this message.\n\n{rules}\n\nKeep cross-file consistency: the resource's own event, callback and "
            f"export names stay exactly as they are; a Config key another file reads stays defined; money, item "
            f"and job APIs are converted the same way in every file; the output targets {to_framework} only, "
            f"with no dual-framework wrapper.{_note_block(note)}\n\nThe source resource:\n\n{blocks}")


def _convert_part_instructions(names: "list[str]", step: int, steps: int, to_framework: str) -> str:
    listed = ", ".join(f"`{n}`" for n in names)
    return (f"Step {step} of {steps}: convert {listed} to {to_framework}. Output each converted file in full under "
            f"its own '=== filename ===' delimiter line, exactly as named, in that order — every line of it, "
            f"nothing omitted or summarized — and nothing else: no other file, no commentary. Converted files above "
            f"this request are final: use the same names, events and config keys they use.")


def _convert_correction_instructions(name: str, problems: "list[str]", to_framework: str) -> str:
    """A converted file the checks found a problem in, converted again from
    the source on its own."""
    listed = "\n".join(f"- {p}" for p in problems)
    return (f"Automated checks of the converted resource found these problems in `{name}`:\n{listed}\n\n"
            f"Convert `{name}` to {to_framework} again from the source above, in full, with every one of them "
            f"fixed. The resource's other files are already converted and keep the source's event, callback and "
            f"export names and Config keys, so keep every one of them exactly as the source has it. Output this "
            f"one file block under its '=== {name} ===' line and nothing else.")


def _convert_ran_out(budget: _BuildBudget, model: str, why: str) -> UnusableOutputError:
    """A conversion in parts whose price could not pay for its last files."""
    logger.warning("convert.parts stopped: %s (model=%s spent=$%.3f cap=$%.3f)", why, model, budget.spent_usd,
                   budget.cap_usd)
    return UnusableOutputError(
        "the converted resource came out longer than its price pays for, so converting stopped before the last "
        "file was finished. Convert it in two halves — the server files, then the client files", usage=dict(budget.usage),
        model=model, category="truncated")


async def stream_convert_in_parts(files_in: "list[dict]", kit: Optional[dict], from_framework: str,
                                  to_framework: str, *, model: str, note: str, budget: _BuildBudget):
    """A whole resource past one call (model_tiers.convert_in_parts),
    converted file by file: the same events as stream_convert_script — every
    file announced as its call starts, ('committed', None) once the last file
    is in, one ('done', result) — and the same validation, verification and
    completeness gate on the resource put together. Never one blind call over
    the whole resource: every call converts at most CONVERT_PART_LINES lines
    (or one bigger file), reads the source and the files already converted
    from the prompt cache, and is given only the output tokens `budget`'s cap
    still pays for. A call that stops at its output limit is continued; a
    conversion that runs out of room is not delivered and never charged.

    Only .lua and .js files go to the model (model_tiers.
    CONVERT_CODE_EXTENSIONS); HTML, CSS, JSON, SQL and the rest come back
    exactly as they were sent, as a conversion in one call passes SQL schema
    files through unchanged (_CONVERT_MULTI_INSTRUCTIONS). The one
    correction is a file's own: a converted file the checks found a problem
    in is converted again alone, never the whole resource."""
    external = _source_external_files(files_in, kit)
    convert = [f for f in files_in if f["name"].lower().endswith(CONVERT_CODE_EXTENSIONS)]
    kept = [f for f in files_in if not f["name"].lower().endswith(CONVERT_CODE_EXTENSIONS)]
    parts = convert_parts(convert)
    total = len(files_in)
    head = _text_block(_convert_parts_source(files_in, from_framework, to_framework, note, external), cache=True)
    # The first call writes the system prompt and the source to the cache.
    first_input = (len(head["text"].encode("utf-8")) + sum(len(b["text"].encode("utf-8"))
                                                          for b in _load_system_prompt())) // 3
    done: "list[dict]" = []
    usage: dict = {}
    installation = ""
    logger.info("convert.parts model=%s files=%s parts=%s kept=%s cap=$%.3f", model, len(convert),
                [[f["name"] for f in p] for p in parts], [f["name"] for f in kept], budget.cap_usd)
    for step, part in enumerate(parts, 1):
        names = [f["name"] for f in part]
        lines = sum(_code_lines(f.get("content") or "") for f in part)
        ceiling = min(model_max_tokens(model),
                      max(CONVERT_PART_MIN_TOKENS, int(lines * build_parts.TOKENS_PER_LINE * CONVERT_PART_SLACK)))
        fresh, cached = _request_tokens(usage) if usage else (first_input, 0)
        allowed = min(ceiling, affordable_output_tokens(
            model, budget.room_usd, fresh + (usage.get("output_tokens", 0) or 0) + CONTINUE_PROMPT_TOKENS, cached))
        if allowed < CONTINUATION_MIN_TOKENS:
            raise _convert_ran_out(budget, model, f"no room left for {', '.join(names)}")
        budget.continuations = MAX_CONTINUATIONS   # each call may be continued
        messages = [{"role": "user", "content": [head] + _file_blocks(done) + [_text_block(
            _convert_part_instructions(names, step, len(parts), to_framework))]}]
        mark_stage(f"converting step {step} of {len(parts)} ({', '.join(names)})")
        raw, truncated = "", False
        async for kind, payload in _stream_continued(messages, budget, max_tokens=allowed, ceiling=ceiling,
                                                     total_files=total):
            if kind == "final":
                raw, truncated, usage = payload["raw"], payload["truncated"], payload["usage"]
            else:
                yield kind, payload
        if truncated:
            raise _convert_ran_out(budget, model, f"{', '.join(names)} reached the output limit")
        written, notes = parse_step_output(raw, names, unheaded_as=names[0])
        wanted = {n.lower(): n for n in names}
        got = {}
        for f in written:
            key = (f["name"] or "").lower()
            if key in wanted and (f.get("content") or "").strip() and key not in got:
                got[key] = {**f, "name": wanted[key]}
        if len(names) == 1 and not got and len(written) == 1 and written[0]["name"] == "output.lua":
            got[names[0].lower()] = {**written[0], "name": names[0]}   # the file without its delimiter line
        missing = [n for n in names if n.lower() not in got]
        if missing:
            raise UnusableOutputError(f"the converted resource is incomplete — `{missing[0]}` was never produced. "
                                      "Truncated output is not charged", usage=dict(budget.usage), model=model)
        done.extend(got[n.lower()] for n in names)
        installation = notes or installation
        yield "chunk", "\n\n"
    # Files with no framework code come back as they were sent.
    for f in kept:
        budget.files_started.append(f["name"])
        yield "file_start", {"name": f["name"], "index": len(budget.files_started), "total": total}
        yield "chunk", f"=== {f['name']} ===\n{f['content']}\n\n"
    by_name = {f["name"]: f for f in done + kept}
    whole_files = [by_name[f["name"]] for f in files_in]
    mark_stage("checking")
    yield "committed", None

    async def correct(now: "list[dict]", problems: "list[str]", findings: "list[dict]"):
        """Convert each converted file with a problem again from the source,
        alone, while there is room. The request is the cached head (the rules
        and the whole source) and the problems: the other converted files are
        not sent again — they keep the source's names, which the head holds —
        and the room is judged on that request, not on what earlier calls
        read (the 2026-12-06 replay skipped the one correction it needed)."""
        targets = build_parts.problems_by_file([f["name"] for f in done], problems, findings)
        fixed: "dict[str, str]" = {}
        spent: dict = {}
        for name, why in targets:
            current = next((f for f in now if f["name"] == name), None)
            if current is None:
                continue
            ask = _convert_correction_instructions(name, why, to_framework)
            size = -(-len((current.get("content") or "").encode("utf-8")) // 2)
            allowed = min(model_max_tokens(model), affordable_output_tokens(
                model, budget.room_usd, len(ask.encode("utf-8")) // 3 + CONTINUE_PROMPT_TOKENS, first_input))
            if allowed < max(CONTINUATION_MIN_TOKENS, size):
                logger.info("convert.parts correction skipped for %s: no room (allowed=%d needed=%d)",
                            name, allowed, size)
                continue
            request = [{"role": "user", "content": [head, _text_block(ask)]}]
            mark_stage(f"correcting {name}")
            try:
                again, cut, cost = await _claude_complete(request, model=model, max_tokens=allowed,
                                                          refusal_note=budget.refusal_note)
            except Exception:
                logger.exception("convert.parts correction of %s failed", name)
                continue
            budget.add(cost)
            _add_usage(spent, cost)
            rewritten = next((f for f in parse_step_output(again, [name], unheaded_as=name)[0]
                              if f["name"].lower() in (name.lower(), "output.lua")), None)
            if cut or rewritten is None or not (rewritten.get("content") or "").strip():
                continue
            fixed[name] = rewritten["content"]
        mark_stage("checking")
        if not fixed:
            return None
        after = [dict(f, content=fixed.get(f["name"], f["content"])) for f in now]
        return build_parts.assemble(after, installation), False, spent, (after, installation)

    # The files as converted and kept, never the text they make read again:
    # a kept file is the user's own, byte for byte.
    with _kit_scope(kit):
        result = await _finish_convert_multi(messages, build_parts.assemble(whole_files, installation), False,
                                             dict(budget.usage), from_framework, to_framework, len(files_in),
                                             model, external, budget=budget, corrector=correct,
                                             parsed=(whole_files, installation))
    result["parts"] = len(parts)
    result["continuations"] = budget.continued  # calls that went on from an output limit
    yield "done", result


# ─── Fix my script (2026-10-08) ───────────────────────────────────────────────
#
# The user's own resource and its console error go to the tier's model with a
# fixer prompt; it answers with WHAT WAS WRONG / WHAT I CHANGED and
# SEARCH/REPLACE edits (fix_edits), which are applied to the original files.
# The result is judged like a build — the validator on the changed files (only
# errors the fix introduced), the verification pipeline on the whole resource
# (Lua that doesn't compile anywhere blocks; new critical/high findings in the
# changed files ride the retry) — with ONE correction retry, cost-guarded so a
# fix never spends more than its credits bring in (model_tiers).

_FIX_PROMPT_PATH = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "scriptforge_fix.md"
# The planner's labels for the framework reference, which the fixer shares.
_FIX_LANGUAGES = {"lua": "lua", "js": "javascript", "html": "html", "htm": "html", "css": "css", "json": "json",
                  "md": "markdown"}
# Names of files not sent that the request lists for the model.
_FIX_OTHER_FILES_SHOWN = 60


@lru_cache(maxsize=8)
def fix_system_text(framework: str) -> str:
    """The fixer's system prompt for one framework: the fixer rules, the
    framework's build profile and its verified API reference (the same slice
    of scriptforge_system.md the planner quotes)."""
    try:
        base = _FIX_PROMPT_PATH.read_text(encoding="utf-8").rstrip()
    except FileNotFoundError:
        raise RuntimeError(f"Fix prompt missing at {_FIX_PROMPT_PATH}. Restore ai/prompts/scriptforge_fix.md.")
    parts = [base, f"## This resource's framework: {framework}", framework_profile(framework)]
    reference = _prompt_builder_spec().framework_api_reference(framework)
    if reference:
        parts += ["## Verified API reference", reference]
    return "\n\n".join(parts) + "\n"


def fix_system_prompt(framework: str) -> "list[dict]":
    return [{"type": "text", "text": fix_system_text(framework), "cache_control": {"type": "ephemeral"}}]


def _fix_header(name: str) -> bool:
    return fix_input._ext(name) in fix_input.CODE_EXTENSIONS


def build_fix_message(files: "list[dict]", error_text: str, note: str, framework: str, reason: str = "",
                      other_files: "list[str]" = ()) -> str:
    """The fix request: the framework (and why), the console error, the lines it
    points at, the user's note, what wasn't sent, then every code file. `files`
    are LF text without a BOM — what the model's SEARCH lines must match."""
    error = (error_text or "").strip()
    parts = [f"Framework: {framework}" + (f" (detected: {reason})" if reason else "") + ".",
             "", "Console error:", "<<<", error, ">>>"]
    excerpts = fix_input.error_excerpts(files, fix_input.error_locations(error, [f["name"] for f in files]))
    if excerpts:
        parts += ["", "Lines the error points at ('>' marks the line it names):", "", excerpts]
    note = to_english((note or "").strip())["text"].strip()
    if note:
        parts += ["", "The owner's note (follow it where it doesn't conflict with your rules):", note]
    if other_files:
        shown, size = [], 0
        for name in other_files[:_FIX_OTHER_FILES_SHOWN]:
            size += len(name.encode("utf-8")) + 2
            if size > FIX_OTHER_NAMES_MAX_BYTES:
                break
            shown.append(name)
        more = f" and {len(other_files) - len(shown)} more" if len(other_files) > len(shown) else ""
        parts += ["", f"Also in the resource, not sent (assets, SQL, minified bundles — they exist, never recreate "
                      f"them): {', '.join(shown)}{more}."]
    parts += ["", f"The resource's code ({len(files)} file{'s' if len(files) != 1 else ''}):", ""]
    parts.append("\n\n".join(f"=== {f['name']} ===\n{f['content']}" for f in files))
    return "\n".join(parts)


class _FixAttempt:
    """One answer of the fixer, applied and checked."""

    def __init__(self, raw: str, truncated: bool, parsed, applied, validation: "list[str]", report: dict,
                 findings: "list[dict]"):
        self.raw, self.truncated, self.parsed, self.applied = raw, truncated, parsed, applied
        self.validation, self.report, self.findings = validation, report, findings
        self.apply_errors = parsed.errors + applied.errors
        self.blocking = verify_pipeline.blocking_errors(report)

    @property
    def changed(self) -> "list[str]":
        return self.applied.changed + self.applied.added

    @property
    def problems(self) -> "list[str]":
        """What keeps this answer from being delivered."""
        return self.apply_errors + self.validation + self.blocking

    def score(self) -> tuple:
        broken = self.truncated or not self.changed or bool(self.problems)
        sev = [f.get("severity") for f in self.findings]
        return (int(broken), len(self.problems), sev.count("critical"), sev.count("high"))


def _lf_files(files: "list[dict]") -> "list[dict]":
    """The files as the fixer saw them — LF text without a BOM — which is also
    what every check reads, so a file's own conventions never decide a check."""
    return [{**f, "content": fix_edits.split_conventions(f.get("content") or "")[0]} for f in files]


def _fix_validation(lf_originals: "list[dict]", lf_after: "list[dict]", changed: "set[str]", framework: str,
                    all_names: "list[str]") -> "list[str]":
    """Validator errors the fix introduced in the files it changed or added —
    the user's untouched code is not held to our generator's rules."""
    if not changed:
        return []

    def run(files):
        names = {f["name"].lower() for f in files}
        external = [n for n in all_names if n.lower() not in names]
        return validate_script_files(files, require_fxmanifest=False, framework=framework,
                                     external_files=external) if files else []

    before = [f for f in lf_originals if f["name"] in changed]
    after = [f for f in lf_after if f["name"] in changed]
    return fix_edits.new_errors(run(before), run(after))


async def _judge_fix(raw: str, truncated: bool, originals: "list[dict]", lf_originals: "list[dict]",
                     framework: str, other_files: "list[str]", original_report: dict, title: str) -> _FixAttempt:
    parsed = fix_edits.parse_fix_response(raw)
    applied = fix_edits.apply_fix(originals, parsed, other_files)
    changed = set(applied.changed) | set(applied.added)
    lf_after = _lf_files(applied.files)
    all_names = [f["name"] for f in originals] + list(other_files)
    validation = _fix_validation(lf_originals, lf_after, changed, framework, all_names)
    # Never the FXServer boot: this is the user's own server code, nearly all
    # of it as they sent it, and the boot runs with the operator's license key.
    report = await verify_pipeline.verify(lf_after, framework, validation, title=title, boot=False)
    findings = fix_edits.new_findings(original_report, report, changed)
    return _FixAttempt(raw, truncated, parsed, applied, validation, report, findings)


def _fix_correction(attempt: _FixAttempt) -> str:
    parts = []
    if attempt.problems:
        parts.append("Your answer can't be used as it is:\n" + "\n".join(f"- {p}" for p in attempt.problems))
    if attempt.findings:
        lines = []
        for f in attempt.findings[:verify_pipeline.MAX_RETRY_FINDINGS]:
            where = f.get("file") or "resource"
            if f.get("line"):
                where += f" line {f['line']}"
            lines.append(f"[{f['severity']}] {where} ({f['rule']}): {f.get('message')} Fix: {f.get('fix')}")
        parts.append("An automated security review found these NEW problems in the files you changed (fix them "
                     "too; change nothing else):\n" + "\n".join(f"- {line}" for line in lines))
    parts.append("Answer again from the beginning, against the ORIGINAL files in my first message: the full WHAT "
                 "WAS WRONG and WHAT I CHANGED lists and every SEARCH/REPLACE block — the ones that were fine too. "
                 "Nothing else.")
    return "\n\n".join(parts)


def _fix_title(files: "list[dict]", source_name: str) -> str:
    base = (source_name or "").strip()
    if base.lower().endswith(".zip"):
        base = base[:-4]
    name = resource_name(base or "resource", files)
    return f"Fix: {name}"


async def _finish_fix(messages: list, raw: str, truncated: bool, usage: dict, originals: "list[dict]",
                      framework: str, model: str, tier: str, credits: int, other_files: "list[str]",
                      error_text: str, source_name: str, system: "list[dict]", name_prefix: str = "",
                      cap_usd: Optional[float] = None) -> dict:
    total_usage = dict(usage or {})
    title = _fix_title(originals, source_name)
    lf_originals = _lf_files(originals)
    original_report = await asyncio.to_thread(verify_pipeline.static_report, lf_originals, framework, [], title)
    attempt = await _judge_fix(raw, truncated, originals, lf_originals, framework, other_files, original_report,
                               title)
    first = None
    if (attempt.problems or attempt.findings) and not truncated:
        # `cap_usd`: the size quote's budget; else what the credits pay at the floor.
        limit = cap_usd if cap_usd is not None else fix_cost_limit_usd(credits, admin_metrics.USD_TO_EUR)
        retry_budget = fix_retry_max_tokens(tier, limit, usage_cost_usd(model, total_usage), usage)
        if retry_budget is None:
            logger.warning("fix needs correction but the retry would not fit the budget or the cost floor: %s",
                           attempt.problems or [f["rule"] for f in attempt.findings])
        else:
            logger.warning("fix needs correction (retrying once, max_tokens=%s): %s", retry_budget,
                           attempt.problems or [f["rule"] for f in attempt.findings])
            retry_messages = messages + [{"role": "assistant", "content": raw},
                                         {"role": "user", "content": _fix_correction(attempt)}]
            try:
                retry_raw, retry_truncated, retry_usage = await _claude_complete(
                    retry_messages, model=model, max_tokens=retry_budget, system=system)
            except Exception:
                # The first answer stands: delivered when it only had findings,
                # refused below (with the first call's usage) when it can't be.
                logger.exception("fix correction retry failed; judging the first answer alone")
            else:
                _add_usage(total_usage, retry_usage)
                second = await _judge_fix(retry_raw, retry_truncated, originals, lf_originals, framework,
                                          other_files, original_report, title)
                first = attempt
                if second.score() <= attempt.score():
                    attempt = second

    if attempt.truncated:
        raise UnusableOutputError("the model reached its output limit before the fix was complete",
                                  usage=total_usage, model=model)
    if attempt.problems:
        raise UnusableOutputError("the fix could not be applied or still fails the checks — "
                                  + "; ".join(attempt.problems[:6]), usage=total_usage, model=model)
    if not attempt.changed:
        diagnosis = "; ".join(attempt.parsed.wrong[:3])
        raise UnusableOutputError("the AI found nothing to change in the code"
                                  + (f" (its diagnosis: {diagnosis})" if diagnosis else ""),
                                  usage=total_usage, model=model)

    applied = attempt.applied
    changes = fix_edits.unified_diffs(originals, applied)
    summary = {"wrong": attempt.parsed.wrong, "changed": attempt.parsed.changed}
    verification = verify_pipeline.finalize(attempt.report, retried=first is not None,
                                            first=first.report if first is not None else None)
    files = [{"name": f["name"], "language": _FIX_LANGUAGES.get(fix_input._ext(f["name"]), "lua"),
              "content": f["content"], "encoding": f.get("encoding") or "utf-8"} for f in applied.files]
    unchanged = len(originals) - len(applied.changed)
    # The notes sit at the resource's root and name its files from there.
    notes = build_fix_notes(title, framework, summary, changes, error_text, verification, unchanged, len(other_files))
    files.append({**notes, "encoding": "utf-8"})
    if name_prefix:
        # The names as the request sent them: prepare_fix_files stripped a
        # wrapper folder for the fixer and the checks.
        changes = fix_edits.unified_diffs(originals, applied, name_prefix=name_prefix)
        files = [{**f, "name": name_prefix + f["name"]} for f in files]
    return {
        "kind":              "fix",
        "title":             title,
        "framework":         framework,
        "summary":           summary,
        "changes":           changes,
        "files":             files,
        "notes_file":        name_prefix + FIX_NOTES_NAME,
        "unchanged_count":   unchanged,
        "other_files_count": len(other_files),
        "source_name":       source_name,
        "raw":               attempt.raw,
        "truncated":         False,
        "validated":         True,
        "validation_errors": [],
        "verification":      verification,
        "model":             model,
        "usage":             total_usage,
    }


async def stream_fix_script(files: "list[dict]", error_text: str, note: str, framework: str, *,
                            model: str, tier: str, credits: int, other_files: "list[str]" = (),
                            detected_reason: str = "", source_name: str = "", name_prefix: str = "",
                            cap_usd: Optional[float] = None):
    """Fix my script for SSE: yields ('chunk', str) and ('file_start', {name,
    index, total}) as the fixer writes, ('committed', None) once its first
    answer has been streamed in full (see stream_generate_script), then one
    ('done', result). `files` are fix_input.prepare_fix_files' output (the
    resource's own BOM and line endings); `name_prefix` the wrapper folder it
    stripped, put back on every name in the result. `credits` is what the
    user is charged — the retry's cost guard keeps the spend under it. Raises
    UnusableOutputError when the fix can't be delivered (never charged)."""
    other_files = list(other_files)
    system = fix_system_prompt(framework)
    messages = [{"role": "user", "content": build_fix_message(_lf_files(files), error_text, note, framework,
                                                              detected_reason, other_files)}]
    raw, truncated, usage = "", False, {}
    async for kind, payload in _claude_stream(messages, model=model, max_tokens=fix_max_tokens(tier),
                                              system=system, header_filter=_fix_header):
        if kind == "final":
            raw, truncated, usage = payload["raw"], payload["truncated"], payload["usage"]
        else:
            yield kind, payload
    yield "committed", None
    result = await _finish_fix(messages, raw, truncated, usage, files, framework, model, tier, credits,
                               other_files, error_text, source_name, system, name_prefix, cap_usd=cap_usd)
    yield "done", result


# ─── Handling Tuner (2026-11-26) ──────────────────────────────────────────────
#
# One vehicle of the owner's handling.meta, retuned from a form. The model
# never writes the file: it gets that item's values, the request and a field
# table (handling_tune.build_message, system_text) and answers with a JSON list
# of changes. handling_tune.plan drops what is not a field of the table, holds
# every value to its range and carries out the form's drivetrain;
# handling_meta.apply writes what is left into the value="" attributes of that
# one item and verify proves the rest of the file did not move. ONE retry, for
# an answer that is not the JSON asked for, within the tune's own cost cap
# (model_tiers.HANDLING_COST_CAP_EUR). Not delivered (UnusableOutputError,
# never charged): an answer that is still unusable, one with nothing to
# change, a file that fails its own check.

_HANDLING_JSON_AGAIN = ('Answer again with the JSON object and nothing else: {"changes": [{"field", "old", "new", '
                        '"reason"}], "notes": []}, every field a name from the table.')

# The answer's shape is asked for twice: in the prompt, and as a JSON schema the
# API holds the answer to (output_config.format). The prompt alone is enough —
# parse_answer reads the object, and an answer that is not one gets the retry —
# so an API that refuses the schema (a 400: nothing ran, nothing was billed)
# gets the same request without it, this once and for the rest of the process.
_handling_schema_refused = False


async def _handling_call(messages: list, model: str, max_tokens: int, system: "list[dict]"):
    """One call of the tuner: (raw, truncated, usage), as _claude_complete."""
    global _handling_schema_refused
    if not _handling_schema_refused:
        output_format = {"type": "json_schema", "schema": handling_tune.answer_schema()}
        try:
            return await _claude_complete(messages, model=model, max_tokens=max_tokens, system=system,
                                          output_format=output_format)
        except Exception as e:
            if getattr(e, "status_code", None) != 400:
                raise
            _handling_schema_refused = True
            logger.error("handling tune: the API refused the request with its JSON schema (%s); the tuner sends "
                         "it without the schema from now on", e)
    return await _claude_complete(messages, model=model, max_tokens=max_tokens, system=system)


class _HandlingAttempt:
    """One answer of the tuner, read and held to the table. `problem` is why
    it cannot be used as it is, in the correction turn's words."""

    def __init__(self, raw: str, plan: "Optional[handling_tune.Plan]" = None, problem: Optional[str] = None):
        self.raw, self.plan, self.problem = raw, plan, problem


def _judge_handling(raw: str, truncated: bool, item: "handling_meta.Item",
                    request: "handling_tune.TuneRequest") -> _HandlingAttempt:
    try:
        changes, notes = handling_tune.parse_answer(raw)
    except handling_tune.AnswerError as e:
        cut = " (it was cut off at the output limit)" if truncated else ""
        return _HandlingAttempt(raw, problem=f"your answer could not be read: {e}{cut}")
    plan = handling_tune.plan(item, changes, notes, request)
    if not plan.changes and plan.mistakes:
        why = "; ".join(f"{d['field']}: {d['why']}" for d in plan.dropped[:6])
        return _HandlingAttempt(raw, plan, problem=f"none of its changes could be used ({why})")
    return _HandlingAttempt(raw, plan)


async def stream_tune_handling(doc: "handling_meta.Document", item: "handling_meta.Item",
                               request: "handling_tune.TuneRequest", *,
                               file_name: str = handling_meta.HANDLING_FILE):
    """A handling tune for SSE: ('committed', None) once the model's first
    answer is in, then ('done', result). `doc` is the owner's handling.meta as
    handling_meta.read() returned it and `item` the vehicle picked in it. The
    result holds the tuned file (base64: its bytes are the original's, but for
    the new values), every change with its old and new value and its reason,
    every value held to its range or to the form (`adjusted`) and every change
    that was not used (`dropped`). Raises UnusableOutputError when there is
    nothing to deliver (never charged)."""
    model = handling_model()
    system = _cached_system(handling_tune.system_text())
    messages = [{"role": "user", "content": handling_tune.build_message(item, request)}]
    raw, truncated, usage = await _handling_call(messages, model, HANDLING_MAX_TOKENS, system)
    yield "committed", None
    total_usage = dict(usage or {})
    attempt = _judge_handling(raw, truncated, item, request)
    retried = False
    if attempt.problem is not None:
        limit = handling_cost_limit_usd(admin_metrics.USD_TO_EUR)
        budget = handling_retry_max_tokens(limit, usage_cost_usd(model, total_usage), usage)
        if budget is None:
            logger.warning("handling tune needs a second answer but the retry would not fit the budget or the "
                           "cost cap: %s", attempt.problem)
        else:
            logger.warning("handling tune: %s (retrying once, max_tokens=%s)", attempt.problem, budget)
            retry_messages = messages + [
                {"role": "assistant", "content": raw or "(nothing)"},
                {"role": "user", "content": f"That could not be used: {attempt.problem}. {_HANDLING_JSON_AGAIN}"}]
            try:
                retry_raw, retry_truncated, retry_usage = await _handling_call(retry_messages, model, budget, system)
            except UnusableOutputError as e:   # the retry was refused: what both calls cost goes on record
                raise UnusableOutputError(str(e), usage=_add_usage(total_usage, e.usage or {}), model=model,
                                          category=e.category)
            except Exception:
                logger.exception("handling tune retry failed; the first answer stands")
            else:
                _add_usage(total_usage, retry_usage)
                attempt = _judge_handling(retry_raw, retry_truncated, item, request)
                retried = True
    if attempt.problem is not None:
        raise UnusableOutputError(f"the AI's answer could not be used — {attempt.problem}",
                                  usage=total_usage, model=model, category="handling_answer")
    plan = attempt.plan
    if not plan.changes:
        said = " ".join(plan.notes[:2])
        raise UnusableOutputError("the AI found nothing to change for this request" + (f" ({said})" if said else ""),
                                  usage=total_usage, model=model, category="handling_no_change")
    new_raw = {c.field: c.new_raw for c in plan.changes}
    try:
        data = doc.encode(handling_meta.apply(doc, item, new_raw))
        await asyncio.to_thread(handling_meta.verify, doc, item, new_raw, data)
    except handling_meta.HandlingEditError:
        logger.exception("handling tune: the edited file failed its own check")
        raise UnusableOutputError("the tuned file did not pass our own check, so it was not delivered",
                                  usage=total_usage, model=model, category="handling_apply")
    yield "done", {
        "kind":          "handling",
        "title":         handling_tune.title(item, request),
        "handling_name": item.name,
        "vehicle_class": item.klass,
        "file_name":     file_name,
        "request":       request.as_dict(),
        "changes":       [{"field": c.field, "label": handling_meta.FIELD_BY_KEY[c.field].label, "old": c.old_raw,
                           "new": c.new_raw, "reason": c.reason} for c in plan.changes],
        "adjusted":      plan.adjusted,
        "dropped":       plan.dropped,
        "notes":         plan.notes,
        "top_speed":     handling_tune.top_speed(item, plan, request),
        "file_b64":      base64.b64encode(data).decode("ascii"),
        "bytes":         len(data),
        "retried":       retried,
        "raw":           attempt.raw,
        "model":         model,
        "usage":         total_usage,
    }


# ─── UI Preview: element edits and new designs (2026-10-26) ───────────────────
#
# The owner picks an element in the UI Preview and says what to change (an
# element edit), or asks for a new look (a redesign). Both run on Standard
# (model_tiers.UI_TIER). An element edit sends only the files that make the
# element (nui_preview.relevant_files) and gets SEARCH/REPLACE edits back,
# applied by fix_edits exactly like a fix; a redesign sends the NUI files, the
# client Lua's NUI lines and the contract between them, and gets every NUI file
# back in full. Checked: every edit applies, something changed, validator
# errors the change introduced, verify_pipeline on the whole resource
# (boot=False) — new compile errors block, new critical/high findings in the
# changed files or of the NUI wiring stage ride the retry — and, for a
# redesign, the contract (nui_contract.contract): every message value the old
# page handled, every callback it posted, nothing new posted the Lua doesn't
# register. ONE correction retry, cost-guarded like a fix's; not delivered
# (UnusableOutputError, never charged) when it still fails.

_UI_EDIT_PROMPT_PATH = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "scriptforge_ui_edit.md"
_UI_REDESIGN_PROMPT_PATH = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "scriptforge_ui_redesign.md"
_UI_RESTYLE_PROMPT_PATH = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "scriptforge_ui_restyle.md"


def _prompt_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").rstrip() + "\n"
    except FileNotFoundError:
        raise RuntimeError(f"UI prompt missing at {path}.")


@lru_cache(maxsize=1)
def ui_edit_system_text() -> str:
    return _prompt_file(_UI_EDIT_PROMPT_PATH)


@lru_cache(maxsize=1)
def ui_redesign_system_text() -> str:
    """The redesign rules, then the NUI design module the builds use."""
    return _prompt_file(_UI_REDESIGN_PROMPT_PATH) + "\n" + nui_design_prompt().rstrip() + "\n"


@lru_cache(maxsize=1)
def ui_restyle_system_text() -> str:
    """The restyle rules (SEARCH/REPLACE edits), then the NUI design module."""
    return _prompt_file(_UI_RESTYLE_PROMPT_PATH) + "\n" + nui_design_prompt().rstrip() + "\n"


# Design mode's "Try another look" (design variety, 2026-12-11): a kit page
# rewritten into another theme and layout of the kit (ui_kit.another_look).
# Its system prompt is the redesign's rules with this section for their "How
# it should look", then the new layout's markup — one base's, the layout that
# changes (inside UI_REDESIGN_SYSTEM_MAX_BYTES, test_ui_kit).
ANOTHER_LOOK_RULES = """## How it should look

The page is built on RP Forge's UI kit: `kit.css`, linked before style.css, already has every theme, accent and layout. The request names the new look: write exactly the `<html>` attributes and the root's `data-layout` it gives, and rearrange the page's markup into that layout's markup below — the kit's classes, the ids and data attributes the script uses, and every element, value, button and input the old page had. Never write kit.css or another link to it. style.css keeps only what the kit does not do; drop its rules that fight the new theme or layout (colours, fonts, radii, sizes of kit parts) and add none of your own colours or fonts.

The owner's note may be in any language; the code and its comments stay English."""

# Past UI_REDESIGN_MAX_CODE_BYTES a new look is a restyle: only the theme and
# accent change (the request says which), never the layout.
ANOTHER_LOOK_COLOURS = """## How it should look

The page is built on RP Forge's UI kit: `kit.css`, linked before style.css, already has every theme and accent. The request names the new theme and accent: change the `data-theme` and `data-accent` attributes on `<html>` to exactly those (remove `data-accent` when it names none), and remove or change the rules in style.css that fight the new theme (hard-coded colours, fonts and shadows of kit parts). Never change the markup's structure or its layout, never write kit.css.

The owner's note may be in any language; the code and its comments stay English."""


def _rules_with(rules: str, look_section: str) -> str:
    """A Design mode prompt's rules with its "How it should look" section replaced."""
    head = rules.split("## How it should look", 1)[0].rstrip()
    return f"{head}\n\n{look_section}\n"


def another_look_system_text(look: "ui_kit.Look", layout: bool = True) -> str:
    """The system prompt of a "Try another look" job: the redesign's rules
    and the target layout's markup (`layout`), or the restyle's rules for a
    theme and accent alone."""
    if not layout:
        return _rules_with(_prompt_file(_UI_RESTYLE_PROMPT_PATH), ANOTHER_LOOK_COLOURS)
    main = ui_kit.main_base(look)
    doc = ui_kit.base_doc(main, look.variant(main)) if main else ""
    return (_rules_with(_prompt_file(_UI_REDESIGN_PROMPT_PATH), ANOTHER_LOOK_RULES)
            + (f"\n## The new layout's markup ({ui_kit.BASES[main].name})\n\n{doc}\n" if doc else ""))


def _look_request(look: "Optional[ui_kit.Look]", layout: bool = True) -> "list[str]":
    """A "Try another look" request's lines naming the target look."""
    if look is None:
        return []
    if layout:
        return [f"The new look — {ui_kit.look_line(look)}", ""]
    accent = f' data-accent="{look.accent}"' if look.accent else " (no data-accent)"
    return [f"The new look — {ui_kit.THEMES[look.theme].name}"
            + (f", {ui_kit.ACCENTS[look.accent].name} accent" if look.accent else "")
            + f": `<html>` gets data-theme=\"{look.theme}\"{accent}. The layout stays as it is.", ""]


def _look_problems(look: "Optional[ui_kit.Look]", layout: bool):
    """What a "Try another look" answer must hold: the target look on its
    page (ui_kit.look_of), as the retry is told."""
    if look is None:
        return None

    def problems(after: "list[dict]") -> "list[str]":
        got = ui_kit.look_of(after)
        if got is None:
            return ["The page no longer links the UI kit — keep the kit.css link."]
        out = []
        if got.theme != look.theme or got.accent != look.accent:
            accent = f' data-accent="{look.accent}"' if look.accent else " and no data-accent"
            out.append(f'<html> must carry data-theme="{look.theme}"{accent}.')
        if layout:
            for base, key in look.variants:
                if got.variant(base) != key:
                    out.append(f'The {ui_kit.BASES[base].name} root must carry data-layout="{key}".')
        return out
    return problems


def _both(*checks):
    checks = [c for c in checks if c is not None]
    if not checks:
        return None
    return lambda after: [p for c in checks for p in c(after)]


def _with_current_kit(files: "list[dict]") -> "list[dict]":
    """A page given another look on a kit that predates its layouts gets the
    current kit file (ui_kit.kit_version): the layouts live there."""
    kit = ui_kit.find(files)
    if kit is None or ui_kit.kit_version(kit) >= ui_kit.VERSION:
        return files
    return [dict(f, content=ui_kit.kit_css()) if f is kit else f for f in files]


def _cached_system(text: str) -> "list[dict]":
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


def _ui_language(name: str) -> str:
    return _FIX_LANGUAGES.get(fix_input._ext(name), "lua")


def ui_edit_targets(targets) -> "list[dict]":
    """An element edit's targets as [{"element", "instruction"}]: one picked
    element (a dict with a selector) is one target whose words are the edit's
    own instruction; Design mode sends its pins as such a list."""
    if isinstance(targets, dict):
        return [{"element": targets, "instruction": ""}]
    return [{"element": t["element"], "instruction": (t.get("instruction") or "").strip()} for t in targets]


def _element_lines(element: dict) -> "list[str]":
    where = element.get("file")
    made = (f"It is written in {where}." if where else
            "A script built it at run time — it is not in the HTML as written; change the code that builds it.")
    parts = [f"- selector: {element.get('selector') or '?'}",
             f"- tag: {element.get('tag') or '?'}"]
    if element.get("id"):
        parts.append(f"- id: {element['id']}")
    if element.get("classes"):
        parts.append(f"- classes: {' '.join(element['classes'])}")
    if (element.get("text") or "").strip():
        parts.append(f"- its text: {element['text'].strip()}")
    return parts + [f"- {made}", "", "Its HTML as the page rendered it (it may be cut):", "<<<",
                    (element.get("html") or "").strip(), ">>>", ""]


def _english(text: str) -> str:
    return to_english(text.strip())["text"].strip() if (text or "").strip() else ""


def _kit_note(kit: bool) -> "list[str]":
    """What a Design mode job is told about a page built on the UI kit."""
    return [ui_kit.DESIGN_NOTE, ""] if kit else []


def build_ui_edit_message(files: "list[dict]", targets, instruction: str, kit: bool = False) -> str:
    """The element edit request: the picked element(s), the owner's words (in
    English), then the files that make them. `targets` is one element or
    ui_edit_targets' list (Design mode's pins: each with its own words, and
    `instruction` for all of them). `files` are LF text — what the SEARCH
    lines must match."""
    targets = ui_edit_targets(targets)
    general = _english(instruction)
    if len(targets) == 1:
        words = "\n".join(w for w in (_english(targets[0]["instruction"]), general) if w)
        parts = ["The element the owner picked in the preview:", *_element_lines(targets[0]["element"]),
                 "The owner's instruction:", "<<<", words, ">>>", ""]
    else:
        parts = [f"The owner pinned {len(targets)} elements in the preview and says what to change about each. "
                 "Make every one of these changes in this one answer.", ""]
        for i, target in enumerate(targets, 1):
            own = _english(target["instruction"])
            parts += [f"Element {i}:", *_element_lines(target["element"]),
                      f"What to change about element {i}:", "<<<",
                      own or "(the instruction for all of them below)", ">>>", ""]
        if general:
            parts += ["The owner's instruction for all of them:", "<<<", general, ">>>", ""]
    parts += _kit_note(kit)
    parts += [f"The files you may edit ({len(files)}):", ""]
    parts.append("\n\n".join(f"=== {f['name']} ===\n{f['content']}" for f in files))
    return "\n".join(parts)


def _contract_lines(contract: Optional[dict]) -> "list[str]":
    if not contract:
        return ["(no NUI contract could be read)"]
    out = []
    for key, values in (contract.get("sent") or {}).items():
        out.append(f"- The Lua sends {key}: {', '.join(repr(v) for v in values)}")
    if contract.get("callbacks") is not None:
        out.append(f"- Callbacks the Lua registers: {', '.join(repr(c) for c in contract['callbacks']) or 'none'}")
    if contract.get("posted") is not None:
        out.append(f"- Callbacks the page posts to today: {', '.join(repr(c) for c in contract['posted']) or 'none'}")
    return out or ["(the Lua sends the page nothing it dispatches on)"]


def build_ui_redesign_message(files: "list[dict]", lua_excerpts: str, contract: Optional[dict], note: str,
                              kit: bool = False, look: "Optional[ui_kit.Look]" = None) -> str:
    parts = ["The contract the new page keeps:", *_contract_lines(contract), "",
             "The client Lua's NUI lines (for the fields each message carries — not editable):", "<<<",
             lua_excerpts or "(none)", ">>>", ""]
    note = to_english((note or "").strip())["text"].strip()
    if note:
        parts += ["The owner's note about the new look:", "<<<", note, ">>>", ""]
    parts += _kit_note(kit) + _look_request(look)
    parts += [f"The NUI files to rewrite, every one in full under the same path ({len(files)}):", ""]
    parts.append("\n\n".join(f"=== {f['name']} ===\n{f['content']}" for f in files))
    return "\n".join(parts)


def build_ui_restyle_message(files: "list[dict]", contract: Optional[dict], note: str, kit: bool = False,
                             look: "Optional[ui_kit.Look]" = None) -> str:
    """A restyle request: the contract, the owner's note (in English), then
    every NUI file — LF text, what the SEARCH lines must match. `look`: the
    theme and accent a "Try another look" restyle gives it."""
    parts = ["The contract the restyled page keeps:", *_contract_lines(contract), ""]
    note = _english(note)
    if note:
        parts += ["The owner's note about the new look:", "<<<", note, ">>>", ""]
    parts += _kit_note(kit) + _look_request(look, layout=False)
    parts += [f"The NUI files you may edit ({len(files)}):", ""]
    parts.append("\n\n".join(f"=== {f['name']} ===\n{f['content']}" for f in files))
    return "\n".join(parts)


# A redesign's file header names a file. A section banner in its CSS or JS
# ('/* === Buttons === */') is part of that file: read as a header it took the
# real file's name away, and a good design spent its one retry on it.
_FULL_FILE_NAME = r"[^\s=]+\.[A-Za-z][A-Za-z0-9]{0,4}"
_FULL_FILE_BLOCK_RE = re.compile(
    rf"^{_DELIM_PREFIX}==={_HWS}({_FULL_FILE_NAME}){_HWS}===[^\n]*\n(.*?)"
    rf"(?=^{_DELIM_PREFIX}==={_HWS}{_FULL_FILE_NAME}{_HWS}===|\Z)",
    re.DOTALL | re.MULTILINE,
)


def _full_file_blocks(raw: str) -> "list[dict]":
    """`=== name.ext ===` blocks as whole files (a redesign's answer), without
    the build parser's README/INSTALLATION handling."""
    out, seen = [], {}
    for name, content in _FULL_FILE_BLOCK_RE.findall(raw or ""):
        name = safe_output_name(name)
        cleaned = _strip_markdown_markers(content)
        if not cleaned.strip():
            continue
        if name.lower() in seen:
            seen[name.lower()]["content"] += "\n" + cleaned
            continue
        entry = {"name": name, "content": cleaned.rstrip("\n") + "\n"}
        seen[name.lower()] = entry
        out.append(entry)
    return out


def _new_ui_findings(before: Optional[dict], after: Optional[dict], changed: "set[str]") -> "list[dict]":
    """Critical/high findings the change introduced: in the files it changed,
    or of the NUI wiring stage wherever they point (an unhandled message is
    reported on the Lua that sends it)."""
    def key(f):
        return (f.get("rule"), f.get("file"), fix_edits._key(f.get("message", "")))

    left = Counter(key(f) for f in (before or {}).get("findings", []))
    out = []
    for f in (after or {}).get("findings", []):
        if f.get("blocking") or f.get("severity") not in ("critical", "high"):
            continue
        if f.get("file") not in changed and f.get("stage") != "nui":
            continue
        k = key(f)
        if left[k]:
            left[k] -= 1
        else:
            out.append(f)
    return out


def _contract_problems(before: Optional[dict], after: Optional[dict]) -> "list[str]":
    """What a redesign broke of the old page's contract with the Lua."""
    if not before or not after:
        return []
    problems = []
    sent = before.get("sent") or {}
    old_handled, new_handled = before.get("handled"), after.get("handled")
    if old_handled is not None and new_handled is not None:
        for key, values in sent.items():
            for v in values:
                if v in (old_handled.get(key) or []) and v not in (new_handled.get(key) or []):
                    problems.append(f"The new page no longer handles {key} '{v}', which the Lua sends — handle "
                                    f"it as the old page did.")
    old_posted, new_posted = before.get("posted"), after.get("posted")
    if old_posted is not None and new_posted is not None:
        for name in old_posted:
            if name not in new_posted:
                problems.append(f"The new page never posts to the NUI callback '{name}', which the old page did "
                                "(the Lua waits for it) — keep that control.")
    callbacks = after.get("callbacks")
    if callbacks is not None and new_posted is not None:
        for name in new_posted:
            # One the old page already posted was never the redesign's doing, and it has to stay (above).
            if name not in callbacks and name not in (old_posted or []):
                problems.append(f"The new page posts to '{name}', which the Lua doesn't register — post only to "
                                f"{', '.join(repr(c) for c in callbacks) or 'no callback'}.")
    return problems


class _UiAttempt:
    """One answer of a UI job, applied and checked."""

    def __init__(self, raw: str, truncated: bool, files: "list[dict]", changed: "list[str]",
                 apply_errors: "list[str]", validation: "list[str]", blocking: "list[str]", report: dict,
                 findings: "list[dict]", summary: "list[str]", diffs: "list[dict]"):
        self.raw, self.truncated, self.files, self.changed = raw, truncated, files, changed
        self.apply_errors, self.validation, self.blocking = apply_errors, validation, blocking
        self.report, self.findings, self.summary, self.diffs = report, findings, summary, diffs

    @property
    def problems(self) -> "list[str]":
        return self.apply_errors + self.validation + self.blocking

    def score(self) -> tuple:
        broken = self.truncated or not self.changed or bool(self.problems)
        sev = [f.get("severity") for f in self.findings]
        return (int(broken), len(self.problems), sev.count("critical"), sev.count("high"))


async def _check_ui_change(raw: str, truncated: bool, files: "list[dict]", new_files: "dict[str, str]",
                           apply_errors: "list[str]", framework: str, original_report: dict, title: str,
                           summary: "list[str]", extra_problems=None) -> _UiAttempt:
    """`new_files` maps a changed file's name to its new LF content."""
    lf = _lf_files(files)
    changed = [f["name"] for f in lf if f["name"] in new_files and new_files[f["name"]] != f["content"]]
    after = [{**f, "content": new_files[f["name"]]} if f["name"] in changed else f for f in lf]
    all_names = [f["name"] for f in files]
    validation = _fix_validation(lf, after, set(changed), framework, all_names)
    report = await verify_pipeline.verify(after, framework, validation, title=title, boot=False)
    blocking = fix_edits.new_errors(verify_pipeline.blocking_errors(original_report),
                                    verify_pipeline.blocking_errors(report))
    findings = _new_ui_findings(original_report, report, set(changed))
    if extra_problems is not None:
        apply_errors = apply_errors + extra_problems(after)
    applied = fix_edits.AppliedFix(files=after, changed=changed)
    diffs = fix_edits.unified_diffs(lf, applied)
    # Untouched files exactly as they were; a changed one keeps its own BOM and line endings.
    out_files = [{**f, "content": fix_edits.restore_file(f.get("content") or "", new_files[f["name"]]),
                  "language": f.get("language") or _ui_language(f["name"])} if f["name"] in changed else f
                 for f in files]
    return _UiAttempt(raw, truncated, out_files, changed, apply_errors, validation, blocking, report, findings,
                      summary, diffs)


def _ui_correction(attempt: _UiAttempt, again: str) -> str:
    parts = []
    if attempt.problems:
        parts.append("Your answer can't be used as it is:\n" + "\n".join(f"- {p}" for p in attempt.problems))
    if not attempt.changed and not attempt.problems:
        parts.append("Your answer changed nothing in the files.")
    if attempt.findings:
        lines = []
        for f in attempt.findings[:verify_pipeline.MAX_RETRY_FINDINGS]:
            where = f.get("file") or "resource"
            if f.get("line"):
                where += f" line {f['line']}"
            lines.append(f"[{f['severity']}] {where} ({f['rule']}): {f.get('message')} Fix: {f.get('fix')}")
        parts.append("An automated check found these NEW problems in what you changed (fix them too; change "
                     "nothing else):\n" + "\n".join(f"- {line}" for line in lines))
    parts.append(again)
    return "\n\n".join(parts)


async def _run_ui_job(job: str, messages: list, system: "list[dict]", judge, again: str, what: str):
    """The model call, the commit point, the checks and the one guarded retry
    shared by element edits and redesigns. Yields ('committed', None) once the
    first answer is in, then ('done', (attempt, first attempt or None, usage))."""
    model = ui_model()
    raw, truncated, usage = await _claude_complete(messages, model=model, max_tokens=ui_max_tokens(job),
                                                   system=system)
    yield "committed", None
    total_usage = dict(usage or {})
    attempt = await judge(raw, truncated)
    first = None
    if (attempt.problems or attempt.findings or not attempt.changed) and not truncated:
        limit = fix_cost_limit_usd(ui_job_credits(job), admin_metrics.USD_TO_EUR)
        budget = ui_retry_max_tokens(job, limit, usage_cost_usd(model, total_usage), usage)
        reasons = attempt.problems or [f["rule"] for f in attempt.findings] or ["nothing changed"]
        if budget is None:
            logger.warning("%s needs correction but the retry would not fit the budget or the cost floor: %s",
                           what, reasons)
        else:
            logger.warning("%s needs correction (retrying once, max_tokens=%s): %s", what, budget, reasons)
            retry_messages = messages + [{"role": "assistant", "content": raw},
                                         {"role": "user", "content": _ui_correction(attempt, again)}]
            try:
                retry_raw, retry_truncated, retry_usage = await _claude_complete(
                    retry_messages, model=model, max_tokens=budget, system=system)
            except Exception:
                logger.exception("%s correction retry failed; judging the first answer alone", what)
            else:
                _add_usage(total_usage, retry_usage)
                second = await judge(retry_raw, retry_truncated)
                first = attempt
                if second.score() <= attempt.score():
                    attempt = second
    if attempt.truncated:
        raise UnusableOutputError(f"the model reached its output limit before the {what} was complete",
                                  usage=total_usage, model=model)
    if attempt.problems:
        raise UnusableOutputError(f"the {what} could not be applied or broke the checks — "
                                  + "; ".join(attempt.problems[:6]), usage=total_usage, model=model)
    if not attempt.changed:
        raise UnusableOutputError("the AI changed nothing in the files", usage=total_usage, model=model)
    yield "done", (attempt, first, total_usage)


def _ui_result(kind: str, attempt: _UiAttempt, first: Optional[_UiAttempt], usage: dict) -> dict:
    return {
        "kind": kind,
        "files": attempt.files,
        "changes": attempt.diffs,
        "changed": attempt.changed,
        "summary": attempt.summary,
        "verification": verify_pipeline.finalize(attempt.report, retried=first is not None,
                                                 first=first.report if first is not None else None),
        "raw": attempt.raw,
        "truncated": False,
        "model": ui_model(),
        "usage": usage,
    }


async def stream_ui_edit(files: "list[dict]", targets, instruction: str, framework: str, *,
                         title: str = ""):
    """An element edit for SSE: ('committed', None) once the model's first
    answer is in, then ('done', result) — result["files"] is the whole
    resource after the edit, result["changes"] a diff per changed file.
    `files` are the version the owner sees; `targets` one picked element or
    Design mode's pins (ui_edit_targets) — every pin in the one edit. Raises
    nui_preview.TooLarge before any call when the elements' files are too big
    (callers check that before the hold), UnusableOutputError when the edit
    can't be delivered."""
    targets = ui_edit_targets(targets)
    sent = _lf_files(nui_preview.relevant_files(files, [t["element"] for t in targets]))
    sent_names = {f["name"] for f in sent}
    messages = [{"role": "user", "content": build_ui_edit_message(
        sent, targets, instruction, kit=ui_kit.find(files) is not None)}]
    original_report = await asyncio.to_thread(verify_pipeline.static_report, _lf_files(files), framework, [], title)

    async def judge(raw, truncated):
        parsed = fix_edits.parse_fix_response(raw)
        applied = fix_edits.apply_fix(sent, parsed, [f["name"] for f in files if f["name"] not in sent_names])
        errors = parsed.errors + applied.errors
        if applied.added:
            errors.append(f"Don't create files ({', '.join(applied.added)}) — edit only the files you were given.")
        new = {f["name"]: f["content"] for f in applied.files if f["name"] in applied.changed}
        return await _check_ui_change(raw, truncated, files, new, errors, framework, original_report, title,
                                      parsed.changed)

    again = ("Answer again from the beginning, against the ORIGINAL files in my first message: the WHAT I CHANGED "
             "list and every SEARCH/REPLACE block — the ones that were fine too. Nothing else.")
    async for kind, payload in _run_ui_job("edit", messages, _cached_system(ui_edit_system_text()), judge, again,
                                           "edit"):
        if kind == "done":
            payload = _ui_result("ui_edit", *payload)
        yield kind, payload


async def stream_ui_redesign(files: "list[dict]", note: str, framework: str, *, title: str = "",
                             look: "Optional[ui_kit.Look]" = None):
    """A new NUI design for SSE, like stream_ui_edit: every NUI file comes
    back in full, under the same names; the Lua and the manifest never
    change, and the page keeps its contract with the Lua. `look`: "Try
    another look" — the kit page rewritten into that theme and layout
    (another_look_system_text), checked to carry it, on the current kit."""
    files = _with_current_kit(files) if look is not None else files
    names = nui_preview.nui_files(files)
    by_name = {f["name"]: f for f in _lf_files(files)}
    nui = [by_name[n] for n in names]
    before = nui_preview.contract(files)
    messages = [{"role": "user", "content": build_ui_redesign_message(
        nui, nui_preview.lua_excerpts(files), before, note, kit=ui_kit.find(files) is not None, look=look)}]
    system = _cached_system(another_look_system_text(look) if look is not None else ui_redesign_system_text())
    original_report = await asyncio.to_thread(verify_pipeline.static_report, _lf_files(files), framework, [], title)
    wanted = {n.lower(): n for n in names}

    async def judge(raw, truncated):
        blocks = _full_file_blocks(raw)
        errors, new = [], {}
        for b in blocks:
            name = wanted.get(b["name"].strip().lstrip("./").lower())
            if name is None:
                errors.append(f"{b['name']} is not one of the NUI files — answer with exactly these files: "
                              f"{', '.join(names)}.")
                continue
            new[name] = b["content"]
        missing = [n for n in names if n not in new]
        if missing and not truncated:
            errors.append(f"Your answer left out {', '.join(missing)} — give every NUI file in full.")

        def contract_problems(after):
            return _contract_problems(before, nui_preview.contract(after))

        return await _check_ui_change(raw, truncated, files, new, errors, framework, original_report, title,
                                      [], _both(contract_problems, _look_problems(look, True)))

    again = ("Answer again with every NUI file in full, under the same paths, '=== path ===' blocks only — "
             "with all of the above fixed.")
    async for kind, payload in _run_ui_job("redesign", messages, system, judge, again, "redesign"):
        if kind == "done":
            payload = _ui_result("ui_redesign", *payload)
        yield kind, payload


async def stream_ui_restyle(files: "list[dict]", note: str, framework: str, *, title: str = "",
                            look: "Optional[ui_kit.Look]" = None):
    """A new look for a UI too big to write out again (past
    UI_REDESIGN_MAX_CODE_BYTES), for SSE like stream_ui_redesign: the model
    changes the NUI files with SEARCH/REPLACE edits — colours, fonts, shapes,
    icons — and the checks are an element edit's plus the redesign's contract
    (every message handled, every callback posted, nothing new posted). The
    result is a new design (kind ui_redesign) at the redesign's price.
    `look`: "Try another look" on a UI this big — its theme and accent only."""
    files = _with_current_kit(files) if look is not None else files
    names = nui_preview.nui_files(files)
    by_name = {f["name"]: f for f in _lf_files(files)}
    sent = [by_name[n] for n in names]
    before = nui_preview.contract(files)
    messages = [{"role": "user", "content": build_ui_restyle_message(
        sent, before, note, kit=ui_kit.find(files) is not None, look=look)}]
    system = _cached_system(another_look_system_text(look, layout=False) if look is not None
                            else ui_restyle_system_text())
    original_report = await asyncio.to_thread(verify_pipeline.static_report, _lf_files(files), framework, [], title)

    async def judge(raw, truncated):
        parsed = fix_edits.parse_fix_response(raw)
        applied = fix_edits.apply_fix(sent, parsed, [f["name"] for f in files if f["name"] not in names])
        errors = parsed.errors + applied.errors
        if applied.added:
            errors.append(f"Don't create files ({', '.join(applied.added)}) — edit only the files you were given.")
        new = {f["name"]: f["content"] for f in applied.files if f["name"] in applied.changed}

        def contract_problems(after):
            return _contract_problems(before, nui_preview.contract(after))

        return await _check_ui_change(raw, truncated, files, new, errors, framework, original_report, title,
                                      parsed.changed, _both(contract_problems, _look_problems(look, False)))

    again = ("Answer again from the beginning, against the ORIGINAL files in my first message: the WHAT I CHANGED "
             "list and every SEARCH/REPLACE block — the ones that were fine too — with all of the above fixed.")
    async for kind, payload in _run_ui_job("restyle", messages, system, judge, again, "new design"):
        if kind == "done":
            payload = _ui_result("ui_redesign", *payload)
        yield kind, payload


async def chat_script(messages: list, framework: str, features: str = "",
                      model: str = _SCRIPTFORGE_MODEL) -> dict:
    """Multi-turn script generation. messages = [{role, content}, ...]. Returns either
    {'type': 'question', 'text': ...} or {'type': 'script', 'result': {...}}."""
    msgs = [dict(m) for m in messages]
    resolved_framework = framework
    first_user_idx = next((i for i, m in enumerate(msgs) if m["role"] == "user"), None)
    if first_user_idx is not None:
        original = msgs[first_user_idx]["content"]
        if not original.startswith("Framework:"):
            prompt, resolved_framework = _build_user_prompt(original, framework, features)
            msgs[first_user_idx] = {"role": "user", "content": prompt}

    raw, truncated, usage = await _claude_complete(msgs, model=model)

    if _is_script_output(raw):
        idx = raw.lower().find("=== fxmanifest.lua ===")
        clean = raw[idx:] if idx > 0 else raw
        checked = await _complete_validated(msgs, clean, truncated, usage, framework=resolved_framework, model=model)
        if not has_usable_files(checked["files"]):
            raise UnusableOutputError(
                "the model did not return a usable resource (missing fxmanifest.lua "
                "or fewer than two non-empty files)",
                usage=checked["usage"], model=model,
            )
        reasons = _incomplete_reasons(checked["files"], checked["truncated"])
        if reasons:
            raise UnusableOutputError(
                "the generated resource is incomplete — " + "; ".join(reasons)
                + ". A script that cannot run is not charged",
                usage=checked["usage"], model=model,
            )
        title = script_title(messages[first_user_idx]["content"] if first_user_idx is not None else "")
        return {
            "type": "script",
            "result": {
                "title":             title,
                "framework":         resolved_framework,
                "files":             _with_readme(checked["files"], resolved_framework, title, checked.get("installation", ""),
                                                  checked.get("verification")),
                "raw":               checked["raw"],
                "truncated":         checked["truncated"],
                "validated":         checked["validated"],
                "validation_errors": checked["validation_errors"],
                "verification":      checked.get("verification"),
                "model":             model,
                "usage":             checked["usage"],
            },
        }

    return {"type": "question", "text": raw.strip(), "usage": usage, "model": model}
