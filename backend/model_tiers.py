"""ScriptForge model tiers + per-model Anthropic pricing.

Single source of truth for:
  - which Anthropic model each tier maps to,
  - how many credits a generation on that tier costs, and
  - per-model token pricing (USD per 1M tokens) so the admin cost view can turn
    each generation's recorded token `usage` into real Anthropic spend and
    compare it against credits collected.

Pure config + math — no I/O, no model calls — so it stays unit-testable.
"""
from __future__ import annotations

import os
from math import ceil
from typing import Optional

from pricing import COST_FLOOR_PER_CREDIT

# Tier key → Anthropic model + credit cost + output-token ceiling + effort.
#   standard  → Sonnet 5.5 at low effort. MUST stay 1 credit. Moved from
#               Sonnet 4.6 on 2026-09-30. Sonnet 5.5 is cheaper per token ($2/$10
#               vs $3/$15), so a worst-case run at the unchanged 16k ceiling —
#               cold cache + one validation retry — is ~$0.45 real spend, down
#               from ~$0.60 on Sonnet 4.6.
#   plus      → Sonnet 5.6, 2 credits, sold as "Pro" and marked Recommended
#               (2026-12-25). The key is not "pro": that key has meant RPForge
#               2.0 since the tier exists, in every stored conversation, job
#               and report. It took the place of Advanced (RETIRED_TIERS).
#   pro       → Opus 5.6, 8 credits ("RPForge 2.0"). Moved from Opus 5 on
#               2026-09-23 and from Opus 5.5 on 2026-12-25 (the same prices).
#               Raised from 6 to 8 credits on 2026-09-25 together with
#               the 64k ceiling: a worst-case run (64k output + one validation
#               retry) is ~$2.6 real spend, which 6 credits (~€1.80 net) no
#               longer covered. See the `effort` note below.
#
# `credits` here is the only place a tier's price is written. The size quotes'
# minimum (size_quote.min_credits), the build's static pages (frontend-react/
# buildPricing.ts) and the copy check (tools/check_claims.py) read this table,
# which is why it stays a plain literal, one line a tier.
#
# max_tokens is the OUTPUT BUDGET of one generation, shared by its first call and
# the single correction retry (retry_max_tokens, 2026-10-05). The first call may
# use all of it; the retry gets what is left, and only when that is at least what
# the first call used (a retry re-emits every file). Until 2026-10-05 it was a
# per-call ceiling with a full second call on top, so worst-case spend per tier is
# unchanged by doubling these values: budget output + a retry input of at most
# half of it, exactly what two calls at the old ceiling could cost. What changed
# is that one big resource can now use the whole budget instead of being cut at
# half of it (a qb-inventory replacement failed twice at Pro's old 64k).
#
# History of the per-call ceilings (now halves of the budgets below):
#   standard  16384 — the historical value. Since the Sonnet 5.5 move it is a
#             shared budget for reasoning and code (like Pro), and it streams
#             because the tier sets an effort level.
#   pro       64000 — shared budget for reasoning and code. Raised 16k → 32k →
#             64k: at 32k, long multi-station specs still exhausted the budget
#             on high-effort reasoning before the files were finished (2026-09-25).
#             Uses medium effort and streaming.
# plus never had a per-call ceiling. Its 44000 is what the €0.50 cap
# (BUILD_COST_CAP_EUR) pays for: a first call that writes all of it, with the
# largest update a tier takes as its input, a cold cache and two screenshots,
# stays under the cap (tests/test_pro_tier.py, ProTierBudgetTest).
#
# effort is the output_config.effort level sent to the model, or None to omit
# output_config entirely (the retired Advanced). Sonnet 5.5 runs adaptive
# thinking by default ({type: "disabled"} is a 400), billed as output and sharing max_tokens with the code, as on Pro. It
# shipped at "high" (its API default) on 2026-10-01; the next day production
# chat builds from a plan hit stop_reason=max_tokens twice in a row — thinking
# used up the 16k that on Sonnet 4.6 had gone entirely to code. Lowered to
# "medium" (Anthropic's starting level for coding on Sonnet 5.5, whose levels are
# recalibrated from earlier Sonnets) rather than raising the ceiling, which would
# push a worst-case 1-credit run past what a credit nets.
# Lowered medium → low on 2026-10-03: the benchmark smoke run (benchmarks/results/
# 2026-10-03) still hit 16384 on the medium and hard tasks with only 8-12 KB of
# code written — thinking took most of the budget. Raising the ceiling is still
# ruled out by the per-credit cost (16k output + the retry ≈ €0.30, the floor).
# On Opus 5.6 and Sonnet 5.6 thinking is always on ({type: "disabled"} and
# budget_tokens are 400s, as on Opus 5.5) and reasoning tokens are billed as
# output AND consume the same max_tokens budget. Their API default effort is
# "medium", Anthropic's starting level for both; it is sent explicitly so a
# changed default never moves a price. On RPForge 2.0, use
# high rather than xhigh after a production run exhausted all 16k output tokens
# without producing a usable resource. Lowered high → medium on 2026-09-25 (with
# the 64k cap) so less of the budget goes to reasoning and more to code. medium
# is also the API default, but it stays explicit so the choice is visible here.
TIERS = {
    "standard": {"model": "claude-sonnet-5-5", "credits": 1, "label": "Standard",    "max_tokens": 32768,  "effort": "low"},
    "plus":     {"model": "claude-sonnet-5-6", "credits": 2, "label": "Pro",         "max_tokens": 44000,  "effort": "medium"},
    "pro":      {"model": "claude-opus-5-6",   "credits": 8, "label": "RPForge 2.0", "max_tokens": 128000, "effort": "medium"},
}
DEFAULT_TIER = "standard"
# The tier the site marks "Recommended".
RECOMMENDED_TIER = "plus"

# Tiers no longer on sale. Nothing new starts on one (resolve_tier_strict
# refuses it at the HTTP boundary), but its generations keep their name and
# their price in the history and the admin panel, and a run that was already
# going when the server was replaced finishes on what it was sold as.
#   advanced  Opus 4.8, 4 credits, retired on 2026-12-25 for Pro.
RETIRED_TIERS = {
    "advanced": {"model": "claude-opus-4-8", "credits": 4, "label": "Advanced", "max_tokens": 64000, "effort": None},
}

# Rollback without a code change: tier → (environment variable, the models it
# accepts). Only models of the same price are listed — max_tokens and the cost
# caps are worked out from it — so a rollback changes who writes the code and
# nothing about what it may cost. Pro has no model of its own before Sonnet
# 5.6, so its way back is Standard's Sonnet 5.5, with Pro's budget and effort.
MODEL_OVERRIDES = {
    "plus": ("RPFORGE_PRO_MODEL", ("claude-sonnet-5-6", "claude-sonnet-5-5")),
    "pro": ("RPFORGE_2_MODEL", ("claude-opus-5-6", "claude-opus-5-5")),
}


def model_override(tier: str, environ=os.environ) -> str:
    """The model `tier` runs on: its environment variable's, or the one in
    TIERS when that is unset or empty. A value that is not one of the tier's
    models raises: a mistyped rollback must stop the deploy (the old one stays
    up), not quietly leave the model it was meant to replace."""
    name, allowed = MODEL_OVERRIDES[tier]
    value = (environ.get(name) or "").strip()
    if not value:
        return TIERS[tier]["model"]
    if value not in allowed:
        raise ValueError(f"{name}={value!r} is not a model {TIERS[tier]['label']} can run on. "
                         f"Use one of: {', '.join(allowed)}, or leave it unset.")
    return value


for _tier in MODEL_OVERRIDES:
    TIERS[_tier]["model"] = model_override(_tier)


class TierModel(str):
    """A model id that remembers the tier it runs for. Two tiers can be on the
    same model (Pro rolled back to Standard's), and then the id alone no
    longer says whose budget, effort and cost cap apply. It is the plain id
    everywhere else: equal to it, sent and stored as it."""
    tier: Optional[str]

    def __new__(cls, model: str, tier: Optional[str] = None):
        value = super().__new__(cls, model)
        value.tier = tier
        return value


def with_tier(model: Optional[str], tier: Optional[str]) -> Optional[str]:
    """A stored generation's model with the tier stored beside it
    (Generation.tier), for everything that groups by tier_for_model. The model
    as it is when the row has no tier (rows from before 2026-12-07)."""
    return TierModel(model, tier) if model and (tier in TIERS or tier in RETIRED_TIERS) else model


def tier_config(name: Optional[str]) -> dict:
    """The table row of a tier on sale or retired; Standard's for any other name."""
    key = resolve_tier(name)
    return TIERS.get(key) or RETIRED_TIERS[key]


def tier_label(name: Optional[str], default: Optional[str] = None) -> Optional[str]:
    """A tier's name as the site shows it, retired ones included; `default`
    for a key that is no tier."""
    cfg = TIERS.get(name or "") or RETIRED_TIERS.get(name or "")
    return cfg["label"] if cfg else default

# Tiers a tester-trial credit may pay for (see main._reserve_credits). Standard
# only — never Pro or RPForge 2.0, and so never a whole-resource convert
# (which runs on Pro). A trial credit pays a whole hold or none of it, which
# only equals "trial first, then paid" while every price here is 1 credit — a
# 2-credit Standard fix (FIX_TIERS) takes the trial only when it holds both.
TRIAL_TIERS = frozenset({"standard"})

# Fallback ceiling for any model not mapped to a tier (keeps callers safe).
_DEFAULT_MAX_TOKENS = 16384

# Models on the newer API surface (Opus 4.7 to 5.6, Sonnet 5 to 5.6, Fable 5) reject
# the sampling parameters temperature/top_p/top_k with a 400 (Sonnet 5.5: any
# non-default value). Callers must omit temperature for these; Sonnet 4.6 and
# older still accept it.
NO_SAMPLING_PARAM_MODELS = frozenset({
    "claude-opus-4-8", "claude-opus-4-7", "claude-sonnet-5", "claude-fable-5",
    "claude-opus-5", "claude-opus-5-5", "claude-opus-5-6", "claude-sonnet-5-5", "claude-sonnet-5-6",
    "claude-haiku-5-5",
})

# Models that take an operator message inside `messages` ({"role": "system"},
# no beta header): where a note added to one request goes, so the cached
# prompt before it is still read. Any other model gets it as a last block of
# the top-level system prompt (ai_generator._with_refusal_note).
SYSTEM_MESSAGE_MODELS = frozenset({
    "claude-opus-5-6", "claude-opus-5-5", "claude-opus-5", "claude-opus-4-8", "claude-sonnet-5-6",
    "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5", "claude-fable-5-1", "claude-fable-5-2",
})

# Models that used to back a tier. Generations recorded under them keep grouping
# under that tier in history and /admin/costs (their spend is still priced by
# their own PRICING row, since usage_cost_usd prices by model id). The current
# models are listed too: after a rollback they are the ones no longer in TIERS.
LEGACY_MODEL_TIERS = {
    "claude-opus-5": "pro",             # RPForge 2.0 ran Opus 5 until 2026-09-23
    "claude-opus-5-5": "pro",           # … and Opus 5.5 until 2026-12-25
    "claude-opus-5-6": "pro",
    "claude-sonnet-5-6": "plus",
    "claude-sonnet-4-6": "standard",    # Standard ran Sonnet 4.6 until 2026-09-30
    "claude-opus-4-8": "advanced",      # Advanced, retired on 2026-12-25
}

# USD per 1M tokens. cache_read ≈ 0.1× input, cache_write ≈ 1.25× input.
# claude-opus-5-6 (RPForge 2.0) is $4/$20, as Opus 5.5 was; their cache reads
# are 0.05× input ($0.20), not 0.1×; cache_write is the 5-minute 1.25× rate
# ($5). claude-sonnet-5-6 (Pro) is $2/$10 with $0.10 cache reads. The models no
# tier runs any more stay so their generations are still priced correctly.
# claude-sonnet-5-5 (Standard) is $2/$10, cache reads $0.20 (0.1×), 5-minute cache
# writes $2.50. claude-sonnet-4-6 stays for older Standard generations and the
# free chat planner, which still runs on it (ai_generator.PLAN_MODEL).
PRICING = {
    "claude-sonnet-5-5": {"input": 2.0, "output": 10.0, "cache_read": 0.20, "cache_write": 2.50},
    "claude-sonnet-5-6": {"input": 2.0, "output": 10.0, "cache_read": 0.10, "cache_write": 2.50},
    "claude-sonnet-4-6": {"input": 3.0, "output": 15.0, "cache_read": 0.30, "cache_write": 3.75},
    "claude-opus-4-8":   {"input": 5.0, "output": 25.0, "cache_read": 0.50, "cache_write": 6.25},
    "claude-opus-5":     {"input": 5.0, "output": 25.0, "cache_read": 0.50, "cache_write": 6.25},
    "claude-opus-5-5":   {"input": 4.0, "output": 20.0, "cache_read": 0.20, "cache_write": 5.00},
    "claude-opus-5-6":   {"input": 4.0, "output": 20.0, "cache_read": 0.20, "cache_write": 5.00},
    # The Plan step's questions (QUESTIONS_MODEL, below): $0.10/$0.50 up to
    # 100K input tokens, which a question step never comes near.
    "claude-haiku-5-5":  {"input": 0.10, "output": 0.50, "cache_read": 0.01, "cache_write": 0.125},
}

# ─── The Plan step's questions (guided first build, 2026-12-10) ──────────────
#
# A vague first idea gets up to four questions before the free plan is written
# (first_build.py). They are written by the cheapest model here, at low effort,
# with a short output budget: one question step costs a few hundredths of a
# cent and never a credit. QUESTIONS_COST_CAP_EUR is the promise
# (tests/test_first_build.py holds the worst case to it): the longest idea the
# composer sends (abuse_config's message cap, ~4 characters a token) plus the
# prompt, and the whole output budget, at list prices.
QUESTIONS_MODEL = "claude-haiku-5-5"
QUESTIONS_MAX_TOKENS = 1500
QUESTIONS_EFFORT = "low"
QUESTIONS_COST_CAP_EUR = 0.01


def resolve_tier(name: Optional[str]) -> str:
    """Normalise a tier key; unknown/empty → DEFAULT_TIER. A retired tier keeps
    its key — what is already recorded or running under it is still that tier.
    What a request may start is resolve_tier_strict's to say."""
    key = (name or "").strip().lower()
    return key if key in TIERS or key in RETIRED_TIERS else DEFAULT_TIER


class RetiredTierError(ValueError):
    """A request named a tier that is no longer on sale (RETIRED_TIERS)."""

    def __init__(self, tier: str):
        self.tier = tier
        self.label = RETIRED_TIERS[tier]["label"]
        super().__init__(f"tier '{tier}' is retired")


def resolve_tier_strict(name: Optional[str]) -> str:
    """Like resolve_tier, but a non-empty tier key that isn't on sale raises
    ValueError (RetiredTierError for a retired one) instead of silently falling
    back to DEFAULT_TIER. Empty/None still default (the request field is
    optional and defaults to Standard). Callers at the HTTP boundary translate
    the ValueError into a 400."""
    key = (name or "").strip().lower()
    if not key:
        return DEFAULT_TIER
    if key in RETIRED_TIERS:
        raise RetiredTierError(key)
    if key not in TIERS:
        raise ValueError(f"unknown tier '{key}'")
    return key


def tier_model(name: Optional[str]) -> str:
    """The model a tier runs on, as a TierModel: every lookup below by model
    then finds this tier's budget and effort."""
    return TierModel(tier_config(name)["model"], resolve_tier(name))


def tier_credits(name: Optional[str]) -> int:
    return tier_config(name)["credits"]


def tier_accepts_trial(name: Optional[str]) -> bool:
    """Whether tester-trial credits may pay for this tier. Strict: an unknown or
    missing tier (the untiered legacy generators) is never trial-payable, rather
    than defaulting to Standard the way resolve_tier does."""
    return (name or "").strip().lower() in TRIAL_TIERS


def tier_max_tokens(name: Optional[str]) -> int:
    return tier_config(name)["max_tokens"]


def _model_config(model: Optional[str]) -> Optional[dict]:
    """The table row a model runs under: its own tier's when it carries one
    (TierModel), else the first tier on that model. None for a model no tier
    runs (the planner's, a legacy one)."""
    tier = getattr(model, "tier", None)
    if tier:
        return tier_config(tier)
    for cfg in (*TIERS.values(), *RETIRED_TIERS.values()):
        if cfg["model"] == model:
            return cfg
    return None


def model_max_tokens(model: Optional[str]) -> int:
    """Output-token ceiling for an Anthropic model id, via its tier. Unknown
    models fall back to _DEFAULT_MAX_TOKENS so a caller never sends an unbounded
    or missing max_tokens."""
    cfg = _model_config(model)
    return cfg["max_tokens"] if cfg else _DEFAULT_MAX_TOKENS


def retry_max_tokens(model: Optional[str], first_output_tokens: Optional[int]) -> Optional[int]:
    """max_tokens for a generation's correction retry, or None to skip it.

    The generation's output budget (model_max_tokens) is shared: the retry gets
    what the first call left, and runs only when that is at least what the first
    call used, since a retry re-emits every file. That keeps the worst case at one
    budget of output plus a retry input of at most half of it. Unknown first-call
    usage counts as half the budget (the old per-call ceiling)."""
    budget = model_max_tokens(model)
    used = first_output_tokens if first_output_tokens and first_output_tokens > 0 else budget // 2
    remaining = budget - used
    return remaining if remaining >= used else None


def model_effort(model: Optional[str]) -> Optional[str]:
    """output_config.effort level for an Anthropic model id, via its tier, or
    None to omit output_config entirely. Unknown models → None (default surface).
    Standard returns "low", Pro and RPForge 2.0 "medium"."""
    cfg = _model_config(model)
    return cfg.get("effort") if cfg else None


def model_supports_temperature(model: str) -> bool:
    return model not in NO_SAMPLING_PARAM_MODELS


def tier_for_model(model: Optional[str]) -> Optional[str]:
    """Reverse map an Anthropic model id → tier key (for admin grouping): the
    tier it carries (TierModel), else the tier on that model. Models a tier
    used to run (LEGACY_MODEL_TIERS) still map to that tier."""
    if getattr(model, "tier", None):
        return model.tier
    for key, cfg in TIERS.items():
        if cfg["model"] == model:
            return key
    return LEGACY_MODEL_TIERS.get(model or "")


def usage_cost_usd(model: Optional[str], usage: Optional[dict]) -> float:
    """Real USD cost of one generation from its recorded token usage.

    `usage` uses the Anthropic field names: input_tokens, output_tokens,
    cache_read_input_tokens, cache_creation_input_tokens. Unknown model or
    missing usage → 0.0 (can't price it)."""
    p = PRICING.get(model or "")
    if not p or not usage:
        return 0.0
    return (
        usage.get("input_tokens", 0) * p["input"]
        + usage.get("output_tokens", 0) * p["output"]
        + usage.get("cache_read_input_tokens", 0) * p["cache_read"]
        + usage.get("cache_creation_input_tokens", 0) * p["cache_write"]
    ) / 1_000_000.0


# ─── Fix my script (2026-10-08) ───────────────────────────────────────────────
#
# A fix repairs the user's own resource from its console error. It is priced by
# the size of the code sent to the model — the UTF-8 bytes of its .lua/.js/
# .html/.css/.json files (fix_input.prepare_fix_files counts them) — and runs on
# the tier's model and effort: Standard, Pro (since 2026-12-25) or RPForge 2.0.
# The model answers with SEARCH/REPLACE edits of the files it changes
# (fix_edits), so its output is small next to its input. The smallest bracket
# of Standard and Pro is their price in TIERS (a test holds them together).
#
# `max_tokens` is the fix's own output budget, shared with its one correction
# retry like a build's. Both are sized against the cost floor: the worst FIRST
# call of every price row (the biggest code its bracket allows, the longest
# error and note, a cold cache, the whole budget) costs at most
# COST_FLOOR_PER_CREDIT per credit (tests/test_pricing.py), and the retry only
# gets the output tokens that keep the real spend so far plus its own worst case
# under the same line (fix_retry_max_tokens). A 250 KB resource is ~125k input
# tokens, so on Standard a retry of a big fix is often skipped rather than paid
# for twice.
FIX_MAX_CODE_BYTES = 250_000
FIX_TIERS = {
    "standard": {"brackets": ((60_000, 1), (FIX_MAX_CODE_BYTES, 2)), "max_tokens": 16384},
    "plus":     {"brackets": ((60_000, 2), (FIX_MAX_CODE_BYTES, 3)), "max_tokens": 32768},
    "pro":      {"brackets": ((60_000, 4), (FIX_MAX_CODE_BYTES, 6)), "max_tokens": 49152},
}
# Code tokenizes at ~2.5 bytes a token on the Sonnet/Opus 5.5 tokenizer
# (count_tokens over this repo's resources, 2026-10-08; the densest file, a
# config table, was 2.06). Worst-case math uses 2.0.
FIX_BYTES_PER_TOKEN = 2.0
# What a fix request adds around the code, in bytes — each part capped where
# the request is built (tests/test_fix_chat.py builds the largest request
# these caps allow): the console error and the note (2 bytes a character:
# Cyrillic; main refuses longer ones), the numbered lines the error points at
# (fix_input.error_excerpts), the names of the files not sent
# (ai_generator.build_fix_message), every file's '=== name ===' header
# (fix_input.prepare_fix_files) and the fixed wording around them.
FIX_ERROR_MAX_CHARS = 8000
FIX_NOTE_MAX_CHARS = 2000
FIX_EXCERPTS_MAX_BYTES = 6_000
FIX_OTHER_NAMES_MAX_BYTES = 3_000
FIX_HEADERS_MAX_BYTES = 24_000
FIX_REQUEST_EXTRA_BYTES = (2 * FIX_ERROR_MAX_CHARS + 2 * FIX_NOTE_MAX_CHARS + FIX_EXCERPTS_MAX_BYTES
                           + FIX_OTHER_NAMES_MAX_BYTES + FIX_HEADERS_MAX_BYTES + 2_000)
# The fix system prompt's ceiling (ai/prompts/scriptforge_fix.md plus the
# framework's profile and API reference); test_fix_chat checks every framework.
FIX_SYSTEM_PROMPT_MAX_BYTES = 24_000
# The correction turn's own text (the problems found, the instruction).
FIX_RETRY_PROMPT_TOKENS = 1500


def _fix_tier(name: Optional[str]) -> dict:
    key = (name or "").strip().lower()
    if key not in FIX_TIERS:
        raise ValueError(f"tier '{key}' does not offer fixes")
    return FIX_TIERS[key]


def fix_tier_keys() -> tuple:
    """Tiers that offer Fix my script, cheapest first."""
    return tuple(FIX_TIERS)


def fix_brackets(name: Optional[str]) -> "list[dict]":
    """[{max_bytes, credits}] for a tier's fixes, smallest first; [] for a tier
    without fixes (the /models/tiers catalog sends null for those)."""
    cfg = FIX_TIERS.get((name or "").strip().lower())
    return [{"max_bytes": b, "credits": c} for b, c in cfg["brackets"]] if cfg else []


def fix_credits(name: Optional[str], code_bytes: int) -> int:
    """Credits a fix of `code_bytes` bytes of code costs on tier `name`.
    ValueError for a tier without fixes, a negative size or code over
    FIX_MAX_CODE_BYTES — callers refuse those before any hold."""
    cfg = _fix_tier(name)
    if code_bytes < 0:
        raise ValueError("code size can't be negative")
    for max_bytes, credits in cfg["brackets"]:
        if code_bytes <= max_bytes:
            return credits
    raise ValueError(f"{code_bytes} bytes of code is over the {FIX_MAX_CODE_BYTES}-byte limit")


def fix_max_tokens(name: Optional[str]) -> int:
    """The fix's output budget, shared with its correction retry."""
    return _fix_tier(name)["max_tokens"]


def fix_request_tokens(code_bytes: int) -> int:
    """Worst-case input tokens of a fix request carrying `code_bytes` of code."""
    return ceil((code_bytes + FIX_REQUEST_EXTRA_BYTES) / FIX_BYTES_PER_TOKEN)


def fix_first_call_worst_usd(name: Optional[str], code_bytes: int, system_bytes: int) -> float:
    """The most a fix's first call can cost: the system prompt written to a cold
    cache, the whole request at the input price and the whole output budget."""
    _fix_tier(name)
    price = PRICING[tier_model(name)]
    system = ceil(system_bytes / FIX_BYTES_PER_TOKEN)
    return (system * price["cache_write"] + fix_request_tokens(code_bytes) * price["input"]
            + fix_max_tokens(name) * price["output"]) / 1_000_000.0


def fix_cost_limit_usd(credits: int, usd_to_eur: float) -> float:
    """What a fix charged `credits` may spend in USD: COST_FLOOR_PER_CREDIT (EUR)
    for each credit, converted at `usd_to_eur`."""
    return credits * COST_FLOOR_PER_CREDIT / usd_to_eur


def fix_retry_max_tokens(name: Optional[str], limit_usd: float, spent_usd: float,
                         first_usage: Optional[dict]) -> Optional[int]:
    """max_tokens for a fix's correction retry, or None to skip it.

    Budget: like a build's retry, it gets what the first call left of the fix
    budget, and only when that is at least what the first call wrote (it
    answers again in full). Cost: the retry's worst case — its whole input at
    the input price (the first request again, the first answer, the correction
    turn) plus every token it may write — must keep the real spend so far under
    `limit_usd` (fix_cost_limit_usd). The smaller of the two wins."""
    return _guarded_retry_tokens(fix_max_tokens(name), tier_model(name), limit_usd, spent_usd, first_usage)


# ─── UI Preview edits (2026-10-26) ────────────────────────────────────────────
#
# The UI Preview tab lets the owner pick an element of a generated NUI page and
# ask for a change (an element edit), or ask for a whole new look (a
# redesign). Both run on Standard's model and effort. An element edit answers
# with SEARCH/REPLACE edits of the files it was sent (fix_edits), so its output
# is small; a redesign answers with every NUI file in full. Each has its own
# output budget, shared with its one correction retry like a fix's, and its
# input is capped where the request is built — so the worst FIRST call of each
# (the biggest input the caps allow, a cold cache, the whole budget) stays under
# COST_FLOOR_PER_CREDIT for one credit (tests/test_ui_preview.py). Prices
# (the owner's, 2026-10-27, for a good margin at the €0.30 floor): an element
# edit 1 credit (typical cost ~€0.04, worst first call ~€0.20), a new design 2
# (typical ~€0.15, worst ~€0.28). No free edits; the free-edit mechanism stays
# for a later offer (UI_EDIT_FREE_PER_GENERATION > 0).
UI_TIER = "standard"
UI_EDIT_FREE_PER_GENERATION = 0      # the first element edits of a generation that cost nothing
UI_EDIT_CREDITS = 1                  # every element edit after those
UI_REDESIGN_CREDITS = 2              # a new design (a redesign or a restyle), always
UI_EDIT_MAX_TOKENS = 12288
UI_REDESIGN_MAX_TOKENS = 24000
# What an element edit sends: the page, the stylesheets and scripts that name
# the element (nui_preview.relevant_files). A bigger set is refused before any hold.
UI_EDIT_MAX_CODE_BYTES = 60_000
# The NUI files a redesign rewrites in full, and the client Lua lines it is
# shown so the new page keeps the old one's messages and callbacks.
UI_REDESIGN_MAX_CODE_BYTES = 40_000
UI_REDESIGN_LUA_BYTES = 12_000
# A new design of a bigger UI (a phone's 90 KB) is a restyle: the model
# changes the look with SEARCH/REPLACE edits across the NUI files instead of
# writing them out again, so the output stays small at the same price.
UI_RESTYLE_MAX_TOKENS = 16_000
UI_RESTYLE_MAX_CODE_BYTES = 100_000
UI_INSTRUCTION_MAX_CHARS = 2000
# The picked element as the request carries it: selector, text and outerHTML.
UI_ELEMENT_MAX_BYTES = 4_500
# Design mode (2026-10-26) sends every pinned element as ONE edit, each pin
# with its own words: at most this many pins, and at most this many
# characters of instructions in all (the pins' and the one for all of them).
UI_EDIT_MAX_PINS = 5
UI_EDIT_INSTRUCTIONS_MAX_CHARS = 4000
# The request's own wording, file headers and the contract summary.
UI_REQUEST_OVERHEAD_BYTES = 6_000
# The system prompts' ceilings (scriptforge_ui_edit.md; scriptforge_ui_redesign.md
# plus nui_design.md); test_ui_preview checks both.
UI_EDIT_SYSTEM_MAX_BYTES = 8_000
UI_REDESIGN_SYSTEM_MAX_BYTES = 16_000
UI_RESTYLE_SYSTEM_MAX_BYTES = 16_000

_UI_JOBS = {
    "edit": {"max_tokens": UI_EDIT_MAX_TOKENS, "credits": UI_EDIT_CREDITS,
             "code_bytes": UI_EDIT_MAX_CODE_BYTES + UI_EDIT_MAX_PINS * UI_ELEMENT_MAX_BYTES,
             "instruction_chars": UI_EDIT_INSTRUCTIONS_MAX_CHARS,
             "system_bytes": UI_EDIT_SYSTEM_MAX_BYTES},
    "redesign": {"max_tokens": UI_REDESIGN_MAX_TOKENS, "credits": UI_REDESIGN_CREDITS,
                 "code_bytes": UI_REDESIGN_MAX_CODE_BYTES + UI_REDESIGN_LUA_BYTES,
                 "instruction_chars": UI_INSTRUCTION_MAX_CHARS,
                 "system_bytes": UI_REDESIGN_SYSTEM_MAX_BYTES},
    "restyle": {"max_tokens": UI_RESTYLE_MAX_TOKENS, "credits": UI_REDESIGN_CREDITS,
                "code_bytes": UI_RESTYLE_MAX_CODE_BYTES,
                "instruction_chars": UI_INSTRUCTION_MAX_CHARS,
                "system_bytes": UI_RESTYLE_SYSTEM_MAX_BYTES},
}


def ui_model() -> str:
    return tier_model(UI_TIER)


def ui_max_tokens(job: str) -> int:
    """The output budget of an element edit ('edit') or a redesign ('redesign'),
    shared with its correction retry."""
    return _UI_JOBS[job]["max_tokens"]


def ui_redesign_job(nui_bytes: int) -> Optional[str]:
    """How a new design of a UI with `nui_bytes` of NUI code is made: 'redesign'
    (every file written out again), 'restyle' (SEARCH/REPLACE edits — a bigger
    UI) or None (too large for either: change it element by element)."""
    if nui_bytes <= UI_REDESIGN_MAX_CODE_BYTES:
        return "redesign"
    return "restyle" if nui_bytes <= UI_RESTYLE_MAX_CODE_BYTES else None


def ui_job_credits(job: str) -> int:
    """What one paid element edit or redesign costs (a free edit costs 0)."""
    return _UI_JOBS[job]["credits"]


def ui_first_call_worst_usd(job: str) -> float:
    """The most a UI job's first call can cost: its system prompt written to a
    cold cache, the biggest request its caps allow at the input price (code at
    FIX_BYTES_PER_TOKEN, the instruction at 2 bytes a character: Cyrillic) and
    the whole output budget."""
    cfg = _UI_JOBS[job]
    price = PRICING[ui_model()]
    system = ceil(cfg["system_bytes"] / FIX_BYTES_PER_TOKEN)
    request = ceil((cfg["code_bytes"] + 2 * cfg["instruction_chars"] + UI_REQUEST_OVERHEAD_BYTES)
                   / FIX_BYTES_PER_TOKEN)
    return (system * price["cache_write"] + request * price["input"]
            + cfg["max_tokens"] * price["output"]) / 1_000_000.0


def ui_retry_max_tokens(job: str, limit_usd: float, spent_usd: float,
                        first_usage: Optional[dict]) -> Optional[int]:
    """max_tokens for a UI job's correction retry, or None to skip it — the same
    rule as fix_retry_max_tokens, on the job's own budget."""
    return _guarded_retry_tokens(ui_max_tokens(job), ui_model(), limit_usd, spent_usd, first_usage)


# ─── Handling Tuner (2026-11-26) ──────────────────────────────────────────────
#
# One vehicle of a handling.meta, retuned from a form: the model gets that
# item's values (about forty numbers), the request and a field table, and
# answers with a JSON list of changes that handling_tune validates and
# handling_meta writes into the file. Standard's model and effort, 1 credit.
# Nothing of the file but those values reaches the model, so its size never
# moves the cost; what does is capped where the request is built:
# HANDLING_REQUEST_MAX_BYTES (the values, the form, a note of at most
# HANDLING_NOTE_MAX_CHARS) and HANDLING_SYSTEM_MAX_BYTES (the prompt with its
# field table; tests/test_handling_tune.py measures both).
#
# HANDLING_MAX_TOKENS is the output budget of one tune, shared with its one
# retry (an answer that is not the JSON asked for) like a fix's.
# HANDLING_COST_CAP_EUR is the most one request may cost in real API spend:
# the worst first call and the worst retry together stay under it
# (handling_worst_usd, tested), and at run time the retry only gets the
# output tokens that keep the spend so far under it (handling_retry_max_tokens).
HANDLING_TIER = "standard"
HANDLING_CREDITS = 1
HANDLING_MAX_TOKENS = 8000
HANDLING_NOTE_MAX_CHARS = 500
HANDLING_REQUEST_MAX_BYTES = 6_000
HANDLING_SYSTEM_MAX_BYTES = 12_000
HANDLING_COST_CAP_EUR = 0.15


def handling_model() -> str:
    return tier_model(HANDLING_TIER)


def handling_cost_limit_usd(usd_to_eur: float) -> float:
    """What one tune may spend in USD: HANDLING_COST_CAP_EUR at `usd_to_eur`."""
    return HANDLING_COST_CAP_EUR / usd_to_eur


def handling_first_call_worst_usd() -> float:
    """The most a tune's first call can cost: its prompt written to a cold
    cache, the biggest request at the input price and the whole output budget."""
    price = PRICING[handling_model()]
    system = ceil(HANDLING_SYSTEM_MAX_BYTES / FIX_BYTES_PER_TOKEN)
    request = ceil(HANDLING_REQUEST_MAX_BYTES / FIX_BYTES_PER_TOKEN)
    return (system * price["cache_write"] + request * price["input"]
            + HANDLING_MAX_TOKENS * price["output"]) / 1_000_000.0


def handling_worst_usd() -> float:
    """The most a whole tune can cost: the first call's input, then a retry —
    which only runs when the first answer used at most half the budget — with
    everything sent again at the input price (no cache hit assumed), the first
    answer and the correction turn on top, and the two calls' output together
    filling the budget."""
    price = PRICING[handling_model()]
    system = ceil(HANDLING_SYSTEM_MAX_BYTES / FIX_BYTES_PER_TOKEN)
    request = ceil(HANDLING_REQUEST_MAX_BYTES / FIX_BYTES_PER_TOKEN)
    retry_input = system + request + HANDLING_MAX_TOKENS // 2 + FIX_RETRY_PROMPT_TOKENS
    return handling_first_call_worst_usd() + retry_input * price["input"] / 1_000_000.0


def handling_retry_max_tokens(limit_usd: float, spent_usd: float, first_usage: Optional[dict]) -> Optional[int]:
    """max_tokens for a tune's one retry, or None to skip it — the rule of
    fix_retry_max_tokens on the tune's budget and cost cap."""
    return _guarded_retry_tokens(HANDLING_MAX_TOKENS, handling_model(), limit_usd, spent_usd, first_usage)


def _guarded_retry_tokens(budget: int, model: str, limit_usd: float, spent_usd: float,
                          first_usage: Optional[dict]) -> Optional[int]:
    """A correction retry's max_tokens, or None to skip it. Budget: what the
    first call left of `budget`, and only when that is at least what the first
    call wrote (it answers again in full). Cost: the retry's worst case — its
    whole input at the input price (the first request again, the first answer,
    the correction turn) plus every token it may write — must keep the real
    spend so far under `limit_usd`. The smaller of the two wins."""
    usage = first_usage or {}
    used = usage.get("output_tokens") or budget // 2
    price = PRICING[model]
    retry_input = (usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0)
                   + usage.get("cache_creation_input_tokens", 0) + used + FIX_RETRY_PROMPT_TOKENS)
    room_usd = limit_usd - spent_usd - retry_input * price["input"] / 1_000_000.0
    by_cost = int(room_usd * 1_000_000.0 / price["output"]) if room_usd > 0 else 0
    allowed = min(budget - used, by_cost)
    return allowed if allowed >= used else None


# ─── A build's cost cap, continuations and builds in parts (2026-11-30) ───────
#
# Until now a build that reached its tier's output budget was simply cut off:
# never delivered, never charged, its whole budget paid to Anthropic (about
# €0.30 on Standard, €2.25 on RPForge 2.0 — 17 of the 29 real-user failures
# between 10 September and 30 November 2026, €14.8). Three things replace that:
#
# 1. BUILD_COST_CAP_EUR — the most one build at its tier's own price may cost in
#    real API spend, every call counted: the first, each continuation and the
#    correction retry. Standard, Pro and RPForge 2.0 are the owner's numbers;
#    the retired Advanced keeps the one it had, for a run still going.
#
# 2. A continuation: a call that stops at max_tokens is asked to go on from the
#    line it stopped at, at most MAX_CONTINUATIONS times a build and only with
#    the output tokens the cap still pays for (continuation_max_tokens) — at
#    least CONTINUATION_MIN_TOKENS, or it is not worth a call. A continuation's
#    input is everything written so far at the input price, so after a full
#    Standard budget (32,768 tokens, about €0.30) the €0.40 cap pays for some
#    5,000 more; after a full RPForge 2.0 budget (128,000 tokens — the model's
#    own maximum, about €2.24) it pays for none.
#
# 3. A build in parts ("staged"): a build the size estimate says does not fit
#    one generation (build_size) is never run as one. It is written file by
#    file — the manifest and config first, then each file in a call of its own
#    with the files before it as context (ai_generator.stream_build_in_parts) —
#    and priced by its size: staged_credits. Its cap is COST_FLOOR_PER_CREDIT
#    for every credit it charges (build_cost_cap_usd), so the cost per credit
#    stays at or under what a credit nets, continuations and corrections
#    included; the model is told how many lines that pays for
#    (staged_code_tokens) and plans the files inside it.
BUILD_COST_CAP_EUR = {"standard": 0.40, "plus": 0.50, "pro": 2.40, "advanced": 1.60}
MAX_CONTINUATIONS = 2
CONTINUATION_MIN_TOKENS = 1500
# A continuation's or a part's own instruction text, in tokens (an upper bound).
CONTINUE_PROMPT_TOKENS = 600

# What a build in parts costs per token of code it delivers, as a multiple of
# the model's prices: the code itself at the output price with the model's
# reasoning on top (STAGED_THINKING, parts run at low effort), every file
# written to the prompt cache once and read by the parts after it
# (STAGED_READS, half of an average build's parts), and a margin for the
# estimate being wrong (STAGED_MARGIN). STAGED_OVERHEAD_TOKENS is what every
# part reads again: the system prompt, the specification and the instruction.
# Measured on Standard on 2026-11-30 (a tournament system, 9 of its 11 files
# in 8 calls): 22,859 output tokens billed for about 15,300 tokens of files —
# reasoning half as much again — 27,867 tokens written to the cache and
# 135,659 read from it, $0.33 in all.
STAGED_THINKING = 0.5
STAGED_READS = 5
STAGED_MARGIN = 1.25
STAGED_OVERHEAD_TOKENS = 9000
STAGED_AVERAGE_PARTS = 9
# One part's output ceiling — a call of this size ends well inside the prompt
# cache's five minutes, which the next part's read needs — and the most code a
# build in parts may hold on each tier: about three single generations on
# Standard, within the run ceiling (main.RUN_MAX_SECONDS) on every tier.
STAGED_PART_MAX_TOKENS = {"standard": 16000, "plus": 16000, "pro": 20000, "advanced": 20000}
STAGED_MAX_CODE_TOKENS = {"standard": 90000, "plus": 90000, "pro": 160000, "advanced": 110000}
# Code as the model writes it: tokens a line — how a token budget is told to
# the model. The same run's Lua averaged 41 bytes a line, about 14 tokens, and
# its files kept to the line budgets they were given within a quarter.
TOKENS_PER_LINE = 14


def build_cost_cap_usd(tier: Optional[str], usd_to_eur: float, credits: Optional[int] = None) -> float:
    """What one build may spend in USD. At its tier's own price: the tier's
    BUILD_COST_CAP_EUR. A build in parts charged `credits`: COST_FLOOR_PER_CREDIT
    for each of them."""
    key = resolve_tier(tier)
    eur = BUILD_COST_CAP_EUR[key] if credits is None else credits * COST_FLOOR_PER_CREDIT
    return eur / usd_to_eur


def call_input_usd(model: Optional[str], fresh_tokens: int, cached_tokens: int = 0) -> float:
    """What a call's input costs: `cached_tokens` read from the prompt cache,
    `fresh_tokens` at the cache-write price (the dearer of the two prices new
    input can have)."""
    p = PRICING.get(model or "")
    if not p:
        return 0.0
    return (max(0, fresh_tokens) * max(p["input"], p["cache_write"])
            + max(0, cached_tokens) * p["cache_read"]) / 1_000_000.0


def affordable_output_tokens(model: Optional[str], room_usd: float, fresh_tokens: int = 0,
                             cached_tokens: int = 0) -> int:
    """The output tokens a call may write with `room_usd` left of its build's
    cap, once its own input is paid (call_input_usd). 0 when the input alone
    is more than the room, or the model has no price."""
    p = PRICING.get(model or "")
    if not p:
        return 0
    room = room_usd - call_input_usd(model, fresh_tokens, cached_tokens)
    return int(room * 1_000_000.0 / p["output"]) if room > 0 else 0


def continuation_max_tokens(model: Optional[str], cap_usd: float, spent_usd: float, written_tokens: int,
                            request_tokens: int = 0, ceiling: Optional[int] = None) -> Optional[int]:
    """max_tokens for a continuation of a call that stopped at its limit, or
    None when the cap no longer pays for one worth making. Its input is the
    request again (`request_tokens`, read from the cache the first call wrote)
    and everything written so far (`written_tokens`); `ceiling` is the most it
    may write whatever the room (a tier's budget, a part's ceiling)."""
    allowed = affordable_output_tokens(model, cap_usd - spent_usd, written_tokens + CONTINUE_PROMPT_TOKENS,
                                       request_tokens)
    if ceiling is not None:
        allowed = min(allowed, ceiling)
    return allowed if allowed >= CONTINUATION_MIN_TOKENS else None


def _staged_usd_per_code_token(model: str) -> float:
    p = PRICING[model]
    return (p["output"] * (1 + STAGED_THINKING) + p["cache_write"] + STAGED_READS * p["cache_read"]) / 1_000_000.0


def _staged_overhead_usd(model: str) -> float:
    p = PRICING[model]
    return STAGED_OVERHEAD_TOKENS * (p["cache_write"] + STAGED_AVERAGE_PARTS * p["cache_read"]) / 1_000_000.0


def staged_cost_usd(tier: Optional[str], code_tokens: int) -> float:
    """What a build in parts that writes `code_tokens` of code is expected to
    cost, without the margin."""
    model = tier_model(tier)
    return _staged_overhead_usd(model) + max(0, code_tokens) * _staged_usd_per_code_token(model)


def staged_min_credits(tier: Optional[str]) -> int:
    """The least a build in parts costs: one generation of its tier."""
    return tier_credits(tier)


def staged_credits(tier: Optional[str], code_tokens: int, usd_to_eur: float) -> int:
    """Credits a build in parts of about `code_tokens` of code costs on `tier`:
    enough that its expected cost, with STAGED_MARGIN on top, stays at or under
    COST_FLOOR_PER_CREDIT a credit — and never less than staged_min_credits."""
    eur = staged_cost_usd(tier, code_tokens) * STAGED_MARGIN * usd_to_eur
    return max(staged_min_credits(tier), ceil(round(eur / COST_FLOOR_PER_CREDIT, 6)))


def staged_code_tokens(tier: Optional[str], credits: int, usd_to_eur: float) -> int:
    """The code a build in parts charged `credits` has room for, in tokens —
    what staged_credits prices, read the other way — at most the tier's
    STAGED_MAX_CODE_TOKENS. The model is told this (in lines) before it plans
    the files."""
    model = tier_model(tier)
    usd = credits * COST_FLOOR_PER_CREDIT / usd_to_eur / STAGED_MARGIN - _staged_overhead_usd(model)
    tokens = int(usd / _staged_usd_per_code_token(model)) if usd > 0 else 0
    return min(tokens, STAGED_MAX_CODE_TOKENS[resolve_tier(tier)])


def staged_max_credits(tier: Optional[str], usd_to_eur: float) -> int:
    """What the largest build in parts a tier writes costs."""
    return staged_credits(tier, STAGED_MAX_CODE_TOKENS[resolve_tier(tier)], usd_to_eur)


def staged_part_max_tokens(tier: Optional[str]) -> int:
    return STAGED_PART_MAX_TOKENS[resolve_tier(tier)]


# ─── Conversions by their size (2026-12-06) ─────────────────────────────────
#
# The owner's rule after three failed conversions of one [vehicleshops]
# resource (generations #264-#266): a conversion is priced by the lines of Lua
# and JavaScript it holds (ai_generator.convert_lines). Up to
# CONVERT_INCLUDED_LINES it costs what its kind costs — a single file Standard's
# price, a whole resource CONVERT_RESOURCE_CREDITS on Pro — and every further
# CONVERT_STEP_LINES, or part of them, CONVERT_STEP_CREDITS more. Above
# CONVERT_INCLUDED_LINES the user confirms the price before anything runs, and
# a whole resource is converted file by file (ai_generator.
# stream_convert_in_parts) instead of in one blind call. Its cost cap is the
# tier's BUILD_COST_CAP_EUR with COST_FLOOR_PER_CREDIT for every credit over
# the tier's price, so the further credits pay for what they add.
#
# A whole resource ran on Advanced until 2026-12-25 and cost its 4 credits. It
# runs on Pro now at the same price: retiring a build tier was no decision to
# sell conversions for half. Set to TIERS["plus"]["credits"] to do that.
CONVERT_TIER_SINGLE = "standard"
CONVERT_TIER_RESOURCE = "plus"
CONVERT_RESOURCE_CREDITS = 4
CONVERT_INCLUDED_LINES = 800
CONVERT_STEP_LINES = 800
CONVERT_STEP_CREDITS = 2
# The files whose lines are counted (and, in a conversion in parts, the ones
# the model converts; the rest come back as they were sent).
CONVERT_CODE_EXTENSIONS = (".lua", ".js")


def convert_whole_resource(tier: Optional[str]) -> bool:
    """Whether a conversion on `tier` is a whole resource's. Also for the
    retired Advanced: a conversion that was running when the server was
    replaced is one."""
    return resolve_tier(tier) != CONVERT_TIER_SINGLE


def convert_min_credits(tier: Optional[str]) -> int:
    """The least a conversion on `tier` costs: a single file its tier's price,
    a whole resource CONVERT_RESOURCE_CREDITS."""
    return CONVERT_RESOURCE_CREDITS if convert_whole_resource(tier) else tier_credits(tier)


def convert_credits(tier: Optional[str], lines: int) -> int:
    """What converting `lines` lines of Lua and JavaScript costs on `tier`."""
    extra = max(0, lines - CONVERT_INCLUDED_LINES)
    return convert_min_credits(tier) + CONVERT_STEP_CREDITS * ceil(extra / CONVERT_STEP_LINES)


def convert_in_parts(lines: int) -> bool:
    """Whether a conversion is past what one call covers: its price is
    confirmed first, and a whole resource is converted file by file."""
    return lines > CONVERT_INCLUDED_LINES


def convert_cost_cap_usd(tier: Optional[str], credits: int, usd_to_eur: float) -> float:
    """What one conversion charged `credits` may spend in USD: its tier's
    build cap, and COST_FLOOR_PER_CREDIT for each credit over the tier's price."""
    extra = max(0, credits - tier_credits(tier))
    return (BUILD_COST_CAP_EUR[resolve_tier(tier)] + extra * COST_FLOOR_PER_CREDIT) / usd_to_eur


def convert_line_rule() -> dict:
    """The rule as GET /models/tiers sends it, for the composer's price."""
    return {"included": CONVERT_INCLUDED_LINES, "step": CONVERT_STEP_LINES, "step_credits": CONVERT_STEP_CREDITS}


def build_retry_max_tokens(model: Optional[str], cap_usd: float, spent_usd: float,
                           first_usage: Optional[dict]) -> Optional[int]:
    """max_tokens for a build's correction retry under its cost cap, or None to
    skip it: retry_max_tokens' rule — what the first call left of the tier's
    output budget, and only when that is at least what it used — and the
    cap's: the retry's whole input and every token it may write keep the
    build's spend under `cap_usd`."""
    return _guarded_retry_tokens(model_max_tokens(model), model or "", cap_usd, spent_usd, first_usage)
