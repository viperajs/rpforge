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

# Tier key → Anthropic model + credit cost + output-token ceiling.
#   standard  → Sonnet (the original ScriptForge model). MUST stay 1 credit.
#   advanced  → Opus 4.8. 4 credits (raised from 3 on 2026-08-03). A measured
#               worst-case run — cold cache + one validation retry, 32k ceiling —
#               costs ~$0.92 real Opus spend; at 3 credits (€1.20) that left under
#               30% margin, and with low traffic the cache is cold most of the
#               time, so worst case IS the common case. 4 credits (€1.60) gives
#               ~1.9× on that worst case and ~2.9× on a warm-cache run.
#
# max_tokens is the per-request output ceiling for that tier's model:
#   standard  16384 — the historical value; stays non-streaming.
#   advanced  32000 — ~2× the old shared ceiling. Multi-file NUI resources
#             (heist scripts with html/css/js) truncated at 16k; those finish
#             around 25-30k. Deliberately NOT Opus's 128k ceiling: no FiveM
#             resource legitimately needs that, and a runaway 128k generation
#             (~$1.00-1.30 real Opus spend) would lose money even at 4 credits.
#             Above _NONSTREAMING_MAX_TOKENS (21333, ai_generator) the SDK
#             requires streaming, so 32000 is streamed.
TIERS = {
    "standard": {"model": "claude-sonnet-4-6", "credits": 1, "label": "Standard", "max_tokens": 16384},
    "advanced": {"model": "claude-opus-4-8",   "credits": 4, "label": "Advanced", "max_tokens": 32000},
}
DEFAULT_TIER = "standard"

# Fallback ceiling for any model not mapped to a tier (keeps callers safe).
_DEFAULT_MAX_TOKENS = 16384

# Models on the newer API surface (Opus 4.7/4.8, Sonnet 5, Fable 5) reject the
# sampling parameters temperature/top_p/top_k with a 400. Callers must omit
# temperature for these; Sonnet 4.6 and older still accept it.
NO_SAMPLING_PARAM_MODELS = frozenset({
    "claude-opus-4-8", "claude-opus-4-7", "claude-sonnet-5", "claude-fable-5",
})

# USD per 1M tokens. cache_read ≈ 0.1× input, cache_write ≈ 1.25× input.
PRICING = {
    "claude-sonnet-4-6": {"input": 3.0, "output": 15.0, "cache_read": 0.30, "cache_write": 3.75},
    "claude-opus-4-8":   {"input": 5.0, "output": 25.0, "cache_read": 0.50, "cache_write": 6.25},
}


def resolve_tier(name: Optional[str]) -> str:
    """Normalise a requested tier key; unknown/empty → DEFAULT_TIER."""
    key = (name or "").strip().lower()
    return key if key in TIERS else DEFAULT_TIER


def tier_model(name: Optional[str]) -> str:
    return TIERS[resolve_tier(name)]["model"]


def tier_credits(name: Optional[str]) -> int:
    return TIERS[resolve_tier(name)]["credits"]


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


def model_supports_temperature(model: str) -> bool:
    return model not in NO_SAMPLING_PARAM_MODELS


def tier_for_model(model: Optional[str]) -> Optional[str]:
    """Reverse map an Anthropic model id → tier key (for admin grouping)."""
    for key, cfg in TIERS.items():
        if cfg["model"] == model:
            return key
    return None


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
