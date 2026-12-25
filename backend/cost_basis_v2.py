"""What each paid action really costs — the cost basis of credits v2.

Pure math (no I/O, no DB session). tools/credits_v2_basis.py queries the
generations and renders the report (docs/pricing/credits-v2-cost-basis.md);
data/credits_v2_basis.json holds the figures pricing.py prices from.

A generation is one ACTION (action_of), the unit a v2 price is set for:

  build:<tier>        a build or an update written as one generation
  screenshot:<tier>   the same, sent with screenshots
  parts:<tier>        a build written in parts (priced by its size)
  convert:<tier>@N    a conversion of up to N characters (a single file on
                      Standard, a whole resource on Pro)
  fix:<tier>@N        a fix of up to N bytes of code
  ui_edit, ui_redesign, handling
  plan                a free planner call (never charged; its cost is carried
                      by the build it led to)

How an action's cost is counted (measure):

  own cost     a delivered run's API cost — every Claude call it made, priced
               from its recorded token usage (model_tiers.usage_cost_usd, the
               same figure GET /admin/costs shows) at USD_TO_EUR — plus, for a
               build, the free plan calls that led to it
               (admin_metrics._attribute_plans);
  failed load  what the action's failed runs cost (never charged, always
               billed by Anthropic), spread over its delivered runs.

`cost_p90_eur` — the figure the price formula reads — is the nearest-rank p90
of the delivered runs' own cost plus the failed load: nine delivered runs in
ten cost at most this much, the failures paid for. Nearest rank (the smallest
value with at least p% of the runs at or below it) never interpolates, so a
small sample errs upward.

An action with fewer than MIN_SAMPLE delivered runs in the window has no
usable p90. It gets a MODELLED cost instead (modelled): the action's token
budget from model_tiers at the model's list prices, at the share of that
budget ASSUMPTIONS says a p90 run uses. A few runs still say something: with
SMALL_SAMPLE to MIN_SAMPLE − 1 of them, the basis is never below their
AVERAGE cost plus the failed load ("small sample") — a model that says €0.95
is not believed over five real runs that averaged €1.80. The report shows
every figure for every action and says which one the basis took.
"""
from __future__ import annotations

from math import ceil
from typing import Dict, Iterable, List, NamedTuple, Optional

from model_tiers import (
    CONVERT_TIER_RESOURCE, CONVERT_TIER_SINGLE, FIX_BYTES_PER_TOKEN, FIX_SYSTEM_PROMPT_MAX_BYTES, FIX_TIERS, HANDLING_MAX_TOKENS, HANDLING_REQUEST_MAX_BYTES,
    HANDLING_SYSTEM_MAX_BYTES, PRICING, RETIRED_TIERS, TIERS, UI_EDIT_MAX_TOKENS, UI_REDESIGN_MAX_TOKENS, handling_model,
    tier_for_model, tier_model, ui_model, usage_cost_usd,
)

# Below this many delivered runs a p90 is one or two runs' cost.
MIN_SAMPLE = 10
# From this many, the runs' average is a floor under the modelled figure.
SMALL_SAMPLE = 3
PERCENTILES = (50, 90)

# The converter's size brackets, in characters of code sent — what a
# conversion's quote is read from (credits_v2.convert_price). The last one is
# the input cap (abuse_config.CAP_CONVERT_CHARS).
CONVERT_BRACKETS = {CONVERT_TIER_SINGLE: (15_000, 60_000, 250_000),
                    CONVERT_TIER_RESOURCE: (40_000, 120_000, 250_000)}

# What a p90 run is ASSUMED to use where there is no measurement — every
# number here is an assumption the owner can change, and each is replaced by
# the measured p90 as soon as an action has MIN_SAMPLE delivered runs.
ASSUMPTIONS = {
    # Share of the tier's output budget (max_tokens, reasoning included) a p90
    # build writes. Standard: real builds wrote 5,000-23,000 of 32,768 tokens
    # (model_tiers / build_size comments). RPForge 2.0 reasons inside its
    # 128,000, so its share is lower. Pro is assumed like Standard.
    "build_output_share": {"standard": 0.50, "plus": 0.50, "pro": 0.35},
    # A build's input: the system prompt and its framework profile, written to
    # the cache once (tokens), and the request itself.
    "build_system_tokens": 9000,
    "build_request_tokens": 2000,
    # One free plan call before a build (Sonnet 4.6): tokens written and read.
    "plan_output_tokens": 2500,
    "plan_input_tokens": 6000,
    # A screenshot build: a UI resource is larger than an average build, and
    # two screenshots at 1568 px are about 3,300 input tokens each, sent with
    # the first call and with a correction.
    "screenshot_output_factor": 1.25,
    "screenshot_image_tokens": 2 * 3300 * 2,
    # A fix: the code at the tokenizer's typical 2.5 bytes a token (the cost
    # guards use the worst case, 2.0), and a quarter of the fix's output budget.
    "fix_bytes_per_token": 2.5,
    "fix_output_share": 0.25,
    # A conversion writes about what it reads: characters a token, and the
    # reasoning on top of the code it writes.
    "convert_chars_per_token": 3.5,
    "convert_thinking": {"standard": 0.3, "plus": 0.5},
    # Design mode and the Handling Tuner: share of the job's output budget.
    "ui_edit_output_share": 0.35,
    "ui_redesign_output_share": 0.55,
    "ui_input_tokens": 14000,
    "handling_output_share": 0.5,
    # Failed runs, as a share of what delivered runs cost — used for an action
    # with no measured failures of its own.
    "failed_load_share": 0.10,
}


def percentile(values: Iterable[float], pct: float) -> Optional[float]:
    """Nearest-rank percentile; None for no values."""
    ordered = sorted(values)
    if not ordered:
        return None
    return ordered[max(1, ceil(pct / 100 * len(ordered))) - 1]


def _bracket(value: Optional[int], brackets: "tuple[int, ...]") -> int:
    """The smallest bracket that holds `value` (the largest when it is unknown
    or over every one)."""
    for limit in brackets:
        if value is not None and value <= limit:
            return limit
    return brackets[-1]


def fix_brackets_bytes(tier: str) -> "tuple[int, ...]":
    return tuple(b for b, _ in FIX_TIERS[tier]["brackets"])


class Run(NamedTuple):
    """One generation row, reduced to what the basis reads. `params` is its
    input_params (parts / chars / code_bytes / conversation_id)."""
    id: int
    type: str
    model: Optional[str]
    usage: Optional[dict]
    credits_charged: int
    failed: bool
    image_count: int
    params: dict
    created_at: object = None
    user_id: Optional[int] = None


def action_of(run: Run, plan_type: str = "chat_plan") -> Optional[str]:
    """The v2 action a generation is, or None for one that is none (the old
    Prompt Builder, the local-model generators, a row without a model)."""
    tier = tier_for_model(run.model)
    if run.type == plan_type:
        return "plan"
    if run.type in ("ui_edit", "ui_redesign", "handling"):
        return run.type
    if tier is None:
        return None
    if run.type == "fix":
        if tier not in FIX_TIERS:
            return None
        return f"fix:{tier}@{_bracket(run.params.get('code_bytes'), fix_brackets_bytes(tier))}"
    if run.type == "convert":
        # Until 2026-12-25 a whole resource ran on Advanced.
        key = tier if tier in CONVERT_BRACKETS else CONVERT_TIER_RESOURCE
        return f"convert:{key}@{_bracket(run.params.get('chars'), CONVERT_BRACKETS[key])}"
    if run.type == "script":
        if run.params.get("parts"):
            return f"parts:{tier}"
        return f"{'screenshot' if (run.image_count or 0) > 0 else 'build'}:{tier}"
    return None


_TIER_NAMES = {key: cfg["label"] for key, cfg in {**TIERS, **RETIRED_TIERS}.items()}
_ACTION_NAMES = {"build": "Build or update", "screenshot": "Screenshot → script",
                 "parts": "Large build, written in parts", "ui_edit": "Design mode: element edit",
                 "ui_redesign": "Design mode: new design", "handling": "Handling Tuner", "plan": "Plan (free)"}


def action_label(key: str) -> str:
    """An action key in words: 'fix:standard@60000' → 'Fix my script ·
    Standard · up to 60 KB'."""
    name, _, rest = key.partition(":")
    tier, _, size = rest.partition("@")
    if name in ("build", "screenshot", "parts"):
        return f"{_ACTION_NAMES[name]} · {_TIER_NAMES.get(tier, tier)}"
    if name == "fix":
        return f"Fix my script · {_TIER_NAMES.get(tier, tier)} · up to {int(size) // 1000} KB"
    if name == "convert":
        what = "single file" if tier == "standard" else "whole resource"
        return f"Converter · {what} · up to {int(size) // 1000}k characters"
    return _ACTION_NAMES.get(key, key)


def action_keys() -> "list[str]":
    """Every action the basis prices, in the order the tables list them."""
    keys = [f"build:{t}" for t in TIERS] + [f"screenshot:{t}" for t in TIERS]
    keys += [f"fix:{t}@{b}" for t in FIX_TIERS for b in fix_brackets_bytes(t)]
    keys += [f"convert:{t}@{b}" for t, bs in CONVERT_BRACKETS.items() for b in bs]
    return keys + ["ui_edit", "ui_redesign", "handling"]


# ── Measured ──

def measure(runs: Iterable[Run], usd_to_eur: float, plan_type: str = "chat_plan") -> Dict[str, dict]:
    """Per action: delivered and failed runs, the failure rate, the average,
    p50, p90 and largest cost of a delivered run (EUR, attributed plans
    included), what the failed runs cost, and `cost_p90_eur` (p90 + failed
    load). Only rows with a model are counted."""
    runs = [r for r in runs if r.model]
    cost = {r.id: usage_cost_usd(r.model, r.usage) * usd_to_eur for r in runs}
    attributed = _attributed_plans(runs, cost, plan_type)
    out: Dict[str, dict] = {}
    by_action: Dict[str, List[Run]] = {}
    for r in runs:
        key = action_of(r, plan_type)
        if key is not None:
            by_action.setdefault(key, []).append(r)
    for key, rows in by_action.items():
        delivered = [r for r in rows if not r.failed]
        failed = [r for r in rows if r.failed]
        own = [cost[r.id] + attributed.get(r.id, 0.0) for r in delivered]
        failed_cost = sum(cost[r.id] for r in failed)
        load = failed_cost / len(delivered) if delivered else None
        p90 = percentile(own, 90)
        out[key] = {
            "runs": len(rows),
            "delivered": len(delivered),
            "failed": len(failed),
            "failure_rate": len(failed) / len(rows) if rows else None,
            "avg_eur": sum(own) / len(own) if own else None,
            "p50_eur": percentile(own, 50),
            "p90_eur": p90,
            "max_eur": max(own) if own else None,
            "delivered_cost_eur": sum(own),
            "failed_cost_eur": failed_cost,
            "failed_load_eur": load,
            "credits_charged": sum(r.credits_charged or 0 for r in delivered),
            "cost_p90_eur": (p90 + (load or 0.0)) if p90 is not None else None,
        }
    return out


def _attributed_plans(runs: List[Run], cost: Dict[int, float], plan_type: str) -> Dict[int, float]:
    """Free plan calls charged to the delivered chat build that followed them
    in the same conversation (admin_metrics._attribute_plans' rule)."""
    pending: Dict[int, List[float]] = {}
    attributed: Dict[int, float] = {}
    for r in sorted(runs, key=lambda r: (r.created_at is None, r.created_at, r.id)):
        conv = r.params.get("conversation_id")
        if r.type == plan_type:
            if conv is not None:
                pending.setdefault(conv, []).append(cost[r.id])
        elif r.type == "script" and not r.failed and conv is not None and pending.get(conv):
            attributed[r.id] = sum(pending.pop(conv))
    return attributed


def groups(measured: Dict[str, dict]) -> "list[dict]":
    """The measured actions folded into the rows the owner asked for —
    Standard build, RPForge 2.0, Screenshot → script (per tier), Fix my
    script, Converter, Handling Tuner, Plan and the rest — each with its
    delivered runs, failure rate and what its failed runs cost. Percentiles
    are not folded (a p90 of p90s means nothing): the per-action table has them."""
    def fold(label: str, keys: "list[str]") -> dict:
        rows = [measured[k] for k in keys if k in measured]
        delivered = sum(r["delivered"] for r in rows)
        runs = sum(r["runs"] for r in rows)
        spend = sum(r["delivered_cost_eur"] for r in rows)
        failed = sum(r["failed_cost_eur"] for r in rows)
        return {"label": label, "runs": runs, "delivered": delivered,
                "failure_rate": (runs - delivered) / runs if runs else None,
                "avg_eur": spend / delivered if delivered else None,
                "failed_cost_eur": failed, "total_cost_eur": spend + failed}
    prefix = lambda p: [k for k in measured if k == p or k.startswith(p + "@") or k.startswith(p + ":")]
    return [
        fold("Standard build", ["build:standard"]),
        fold("Pro build", ["build:plus"]),
        fold("Advanced build (retired)", ["build:advanced"]),
        fold("RPForge 2.0 build", ["build:pro"]),
        fold("Screenshot → script · Standard", ["screenshot:standard"]),
        fold("Screenshot → script · Pro", ["screenshot:plus"]),
        fold("Screenshot → script · RPForge 2.0", ["screenshot:pro"]),
        fold("Large build in parts", prefix("parts")),
        fold("Fix my script", prefix("fix")),
        fold("Converter", prefix("convert")),
        fold("Design mode (edits and new designs)", ["ui_edit", "ui_redesign"]),
        fold("Handling Tuner", ["handling"]),
        fold("Plan (free)", ["plan"]),
    ]


# ── Modelled ──

def _usd(model: str, fresh_in: float = 0, cached_write: float = 0, out: float = 0) -> float:
    p = PRICING[model]
    return (fresh_in * p["input"] + cached_write * p["cache_write"] + out * p["output"]) / 1_000_000.0


def _plan_usd() -> float:
    a = ASSUMPTIONS
    return _usd("claude-sonnet-4-6", fresh_in=a["plan_input_tokens"], out=a["plan_output_tokens"])


def modelled_usd(action: str) -> float:
    """What a p90 run of `action` is assumed to cost in USD, before the failed
    load: its token budget at list prices, at ASSUMPTIONS' shares. ValueError
    for an action the model has no rule for."""
    a = ASSUMPTIONS
    name, _, rest = action.partition(":")
    tier, _, size = rest.partition("@")
    if name in ("build", "screenshot"):
        model = tier_model(tier)
        out = TIERS[tier]["max_tokens"] * a["build_output_share"][tier]
        fresh = a["build_request_tokens"]
        if name == "screenshot":
            out *= a["screenshot_output_factor"]
            fresh += a["screenshot_image_tokens"]
        out = min(out, TIERS[tier]["max_tokens"])
        return _usd(model, fresh_in=fresh, cached_write=a["build_system_tokens"], out=out) + _plan_usd()
    if name == "fix":
        model = tier_model(tier)
        code = int(size) / a["fix_bytes_per_token"]
        system = FIX_SYSTEM_PROMPT_MAX_BYTES / FIX_BYTES_PER_TOKEN
        return _usd(model, fresh_in=code, cached_write=system, out=FIX_TIERS[tier]["max_tokens"] * a["fix_output_share"])
    if name == "convert":
        model = tier_model(tier)
        code = int(size) / a["convert_chars_per_token"]
        out = min(code * (1 + a["convert_thinking"][tier]), TIERS[tier]["max_tokens"])
        return _usd(model, fresh_in=code, cached_write=a["build_system_tokens"], out=out)
    if action == "ui_edit":
        return _usd(ui_model(), fresh_in=a["ui_input_tokens"], out=UI_EDIT_MAX_TOKENS * a["ui_edit_output_share"])
    if action == "ui_redesign":
        return _usd(ui_model(), fresh_in=a["ui_input_tokens"], out=UI_REDESIGN_MAX_TOKENS * a["ui_redesign_output_share"])
    if action == "handling":
        return _usd(handling_model(), fresh_in=HANDLING_REQUEST_MAX_BYTES / FIX_BYTES_PER_TOKEN,
                    cached_write=HANDLING_SYSTEM_MAX_BYTES / FIX_BYTES_PER_TOKEN,
                    out=HANDLING_MAX_TOKENS * a["handling_output_share"])
    if action == "plan":
        return _plan_usd()
    raise ValueError(f"no cost model for action {action!r}")


def modelled_eur(action: str, usd_to_eur: float, failed_load_share: Optional[float] = None) -> float:
    """modelled_usd in EUR with the failed load on top (`failed_load_share` of
    the cost; ASSUMPTIONS' when None)."""
    share = ASSUMPTIONS["failed_load_share"] if failed_load_share is None else failed_load_share
    return modelled_usd(action) * usd_to_eur * (1 + share)


def overall_failed_share(measured: Dict[str, dict]) -> Optional[float]:
    """What every measured action's failed runs cost over what its delivered
    runs cost — the failed load a modelled action gets when the window has
    enough runs to say (MIN_SAMPLE delivered in all)."""
    delivered = sum(m["delivered"] for k, m in measured.items() if k != "plan")
    spend = sum(m["delivered_cost_eur"] for k, m in measured.items() if k != "plan")
    failed = sum(m["failed_cost_eur"] for k, m in measured.items() if k != "plan")
    return failed / spend if delivered >= MIN_SAMPLE and spend > 0 else None


def metered_load(measured: Optional[Dict[str, dict]]) -> float:
    """The share added to a metered run's real cost before it is turned into
    credits (a fix, a conversion, a build in parts are charged by usage, so
    their failed runs — charged nothing — must be carried by the delivered
    ones): the metered actions' own failed cost over their delivered cost when
    they have MIN_SAMPLE delivered runs between them, else every action's
    (overall_failed_share), else the assumption."""
    measured = measured or {}
    own = {k: m for k, m in measured.items() if k.split(":")[0] in ("fix", "convert", "parts")}
    delivered = sum(m["delivered"] for m in own.values())
    spend = sum(m["delivered_cost_eur"] for m in own.values())
    if delivered >= MIN_SAMPLE and spend > 0:
        return round(sum(m["failed_cost_eur"] for m in own.values()) / spend, 4)
    overall = overall_failed_share(measured)
    return round(ASSUMPTIONS["failed_load_share"] if overall is None else overall, 4)


def build_basis(measured: Optional[Dict[str, dict]], usd_to_eur: float, min_sample: int = MIN_SAMPLE) -> Dict[str, dict]:
    """The basis's `actions`: for every priced action its `cost_p90_eur` and
    where it comes from — "measured" (the action has `min_sample` delivered
    runs), "small sample" (SMALL_SAMPLE or more runs whose average, failed
    load included, is above the model) or "modelled" — with every figure and
    the sample beside it. A bracket's figure is never below a smaller
    bracket's of the same action (a bigger input cannot be quoted less), nor a
    screenshot build's below its tier's plain build."""
    measured = measured or {}
    share = overall_failed_share(measured)
    out: Dict[str, dict] = {}
    for key in action_keys():
        m = measured.get(key) or {}
        model = modelled_eur(key, usd_to_eur, share)
        n = m.get("delivered") or 0
        use_measured = n >= min_sample and m.get("cost_p90_eur")
        small = (m["avg_eur"] + (m.get("failed_load_eur") or 0.0)) if SMALL_SAMPLE <= n < min_sample else 0.0
        cost, source = (m["cost_p90_eur"], "measured") if use_measured else (model, "modelled")
        if not use_measured and small > model:
            cost, source = small, "small sample"
        out[key] = {
            "cost_p90_eur": round(cost, 4),
            "source": source,
            "n": n,
            "measured_p90_eur": round(m["cost_p90_eur"], 4) if m.get("cost_p90_eur") else None,
            "measured_avg_eur": round(m["avg_eur"], 4) if m.get("avg_eur") else None,
            "failure_rate": round(m["failure_rate"], 4) if m.get("failure_rate") is not None else None,
            "modelled_eur": round(model, 4),
        }
    previous: Dict[str, float] = {}
    for key, row in out.items():
        family = key.split("@")[0]
        if "@" in key:
            row["cost_p90_eur"] = max(row["cost_p90_eur"], previous.get(family, 0.0))
            previous[family] = row["cost_p90_eur"]
    for tier in TIERS:
        shot, plain = out[f"screenshot:{tier}"], out[f"build:{tier}"]
        shot["cost_p90_eur"] = max(shot["cost_p90_eur"], plain["cost_p90_eur"])
    return out
