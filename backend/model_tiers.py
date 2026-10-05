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

from typing import Optional

# Tier key → Anthropic model + credit cost + output-token ceiling + effort.
#   standard  → Sonnet 5.5 at low effort. MUST stay 1 credit. Moved from
#               Sonnet 4.6 on 2026-09-30. Sonnet 5.5 is cheaper per token ($2/$10
#               vs $3/$15), so a worst-case run at the unchanged 16k ceiling —
#               cold cache + one validation retry — is ~$0.45 real spend, down
#               from ~$0.60 on Sonnet 4.6.
#   advanced  → Opus 4.8. 4 credits (raised from 3 on 2026-08-03). A measured
#               worst-case run — cold cache + one validation retry, 32k ceiling —
#               costs ~$0.92 real Opus spend; at 3 credits (€1.20) that left under
#               30% margin, and with low traffic the cache is cold most of the
#               time, so worst case IS the common case. 4 credits (€1.60) gives
#               ~1.9× on that worst case and ~2.9× on a warm-cache run.
#   pro       → Opus 5.5, 8 credits ("RPForge 2.0"). Moved from Opus 5 on
#               2026-09-23. Raised from 6 to 8 credits on 2026-09-25 together with
#               the 64k ceiling: a worst-case run (64k output + one validation
#               retry) is ~$2.6 real spend, which 6 credits (~€1.80 net) no
#               longer covered. Opus 5.5 is cheaper per token than Advanced's Opus 4.8
#               ($4/$20 vs $5/$25, see PRICING); the premium over Advanced buys
#               Opus 5.5 reasoning. See the `effort` note below.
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
#   advanced  32000 — ~2× the old shared ceiling. Multi-file NUI resources
#             (heist scripts with html/css/js) truncated at 16k; those finish
#             around 25-30k. Deliberately NOT Opus's 128k ceiling: no FiveM
#             resource legitimately needs that, and a runaway 128k generation
#             (~$1.00-1.30 real Opus spend) would lose money even at 4 credits.
#             Above _NONSTREAMING_MAX_TOKENS (21333, ai_generator) the SDK
#             requires streaming, so 32000 is streamed.
#   pro       64000 — shared budget for reasoning and code. Raised 16k → 32k →
#             64k: at 32k, long multi-station specs still exhausted the budget
#             on high-effort reasoning before the files were finished (2026-09-25).
#             Uses medium effort and streaming.
#
# effort is the output_config.effort level sent to the model, or None to omit
# output_config entirely. Advanced stays None so its request payload is
# byte-identical to before this field existed. Standard (Sonnet 5.5) sends
# "medium". Sonnet 5.5 runs adaptive thinking by default ({type: "disabled"} is a
# 400), billed as output and sharing max_tokens with the code, as on Pro. It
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
# On Opus 5.5 thinking is always on (it cannot be disabled — {type: "disabled"} is a 400) and reasoning tokens
# are billed as output AND consume the same max_tokens budget. Opus 5.5's API
# default effort is "medium", so Pro must keep sending effort explicitly. Use
# high rather than xhigh after a production run exhausted all 16k output tokens
# without producing a usable resource. Lowered high → medium on 2026-09-25 (with
# the 64k cap) so less of the budget goes to reasoning and more to code. medium
# is also the API default, but it stays explicit so the choice is visible here.
TIERS = {
    "standard": {"model": "claude-sonnet-5-5", "credits": 1, "label": "Standard",    "max_tokens": 32768,  "effort": "low"},
    "advanced": {"model": "claude-opus-4-8",   "credits": 4, "label": "Advanced",    "max_tokens": 64000,  "effort": None},
    "pro":      {"model": "claude-opus-5-5",    "credits": 8, "label": "RPForge 2.0", "max_tokens": 128000, "effort": "medium"},
}
DEFAULT_TIER = "standard"

# Tiers a tester-trial credit may pay for (see main._reserve_credits). Standard
# only — never Advanced or RPForge 2.0, and so never a whole-resource convert
# (which runs on Advanced). A trial credit pays a whole hold or none of it, which
# only equals "trial first, then paid" while every tier here costs 1 credit.
TRIAL_TIERS = frozenset({"standard"})

# Fallback ceiling for any model not mapped to a tier (keeps callers safe).
_DEFAULT_MAX_TOKENS = 16384

# Models on the newer API surface (Opus 4.7/4.8/5/5.5, Sonnet 5/5.5, Fable 5) reject
# the sampling parameters temperature/top_p/top_k with a 400 (Sonnet 5.5: any
# non-default value). Callers must omit temperature for these; Sonnet 4.6 and
# older still accept it.
NO_SAMPLING_PARAM_MODELS = frozenset({
    "claude-opus-4-8", "claude-opus-4-7", "claude-sonnet-5", "claude-fable-5",
    "claude-opus-5", "claude-opus-5-5", "claude-sonnet-5-5",
})

# Models that used to back a tier. Generations recorded under them keep grouping
# under that tier in history and /admin/costs (their spend is still priced by
# their own PRICING row, since usage_cost_usd prices by model id).
LEGACY_MODEL_TIERS = {
    "claude-opus-5": "pro",             # Pro ran Opus 5 until 2026-09-23
    "claude-sonnet-4-6": "standard",    # Standard ran Sonnet 4.6 until 2026-09-30
}

# USD per 1M tokens. cache_read ≈ 0.1× input, cache_write ≈ 1.25× input.
# claude-opus-5-5 (Pro) is $4/$20; its cache reads are 0.05× input ($0.20), not
# 0.1×; cache_write is the 5-minute 1.25× rate ($5). claude-opus-5 stays so
# generations recorded before the switch are still priced correctly.
# claude-sonnet-5-5 (Standard) is $2/$10, cache reads $0.20 (0.1×), 5-minute cache
# writes $2.50. claude-sonnet-4-6 stays for older Standard generations and the
# free chat planner, which still runs on it (ai_generator.PLAN_MODEL).
PRICING = {
    "claude-sonnet-5-5": {"input": 2.0, "output": 10.0, "cache_read": 0.20, "cache_write": 2.50},
    "claude-sonnet-4-6": {"input": 3.0, "output": 15.0, "cache_read": 0.30, "cache_write": 3.75},
    "claude-opus-4-8":   {"input": 5.0, "output": 25.0, "cache_read": 0.50, "cache_write": 6.25},
    "claude-opus-5":     {"input": 5.0, "output": 25.0, "cache_read": 0.50, "cache_write": 6.25},
    "claude-opus-5-5":   {"input": 4.0, "output": 20.0, "cache_read": 0.20, "cache_write": 5.00},
}


def resolve_tier(name: Optional[str]) -> str:
    """Normalise a requested tier key; unknown/empty → DEFAULT_TIER."""
    key = (name or "").strip().lower()
    return key if key in TIERS else DEFAULT_TIER


def resolve_tier_strict(name: Optional[str]) -> str:
    """Like resolve_tier, but a non-empty tier key that isn't a real tier raises
    ValueError instead of silently falling back to DEFAULT_TIER. Empty/None still
    default (the request field is optional and defaults to Standard). Callers at
    the HTTP boundary translate the ValueError into a 400."""
    key = (name or "").strip().lower()
    if not key:
        return DEFAULT_TIER
    if key not in TIERS:
        raise ValueError(f"unknown tier '{key}'")
    return key


def tier_model(name: Optional[str]) -> str:
    return TIERS[resolve_tier(name)]["model"]


def tier_credits(name: Optional[str]) -> int:
    return TIERS[resolve_tier(name)]["credits"]


def tier_accepts_trial(name: Optional[str]) -> bool:
    """Whether tester-trial credits may pay for this tier. Strict: an unknown or
    missing tier (the untiered legacy generators) is never trial-payable, rather
    than defaulting to Standard the way resolve_tier does."""
    return (name or "").strip().lower() in TRIAL_TIERS


def tier_max_tokens(name: Optional[str]) -> int:
    return TIERS[resolve_tier(name)]["max_tokens"]


def model_max_tokens(model: Optional[str]) -> int:
    """Output-token ceiling for an Anthropic model id, via its tier. Unknown
    models fall back to _DEFAULT_MAX_TOKENS so a caller never sends an unbounded
    or missing max_tokens."""
    for cfg in TIERS.values():
        if cfg["model"] == model:
            return cfg["max_tokens"]
    return _DEFAULT_MAX_TOKENS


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
    None to omit output_config entirely. Unknown models → None (default surface),
    matching Advanced today. Standard (Sonnet 5.5) returns "low", Pro (Opus 5.5)
    "medium"."""
    for cfg in TIERS.values():
        if cfg["model"] == model:
            return cfg.get("effort")
    return None


def model_supports_temperature(model: str) -> bool:
    return model not in NO_SAMPLING_PARAM_MODELS


def tier_for_model(model: Optional[str]) -> Optional[str]:
    """Reverse map an Anthropic model id → tier key (for admin grouping).
    Models a tier used to run (LEGACY_MODEL_TIERS) still map to that tier."""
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
