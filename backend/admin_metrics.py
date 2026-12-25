"""Admin panel metrics: the overview tab, time on site and real profit.

Pure math over plain rows — no I/O, no DB session — so it stays unit-testable.
main.py queries the rows and passes them in.

Time on site: each browser tab sends a heartbeat every HEARTBEAT_INTERVAL
seconds while it is visible and the visitor is active (frontend
lib/presence.ts). credit_heartbeat() adds the gap since the previous heartbeat,
unless the gap is longer than MAX_GAP_SECONDS — that means the tab was hidden or
idle in between, and that time is not counted.

Profit: real EUR revenue from paid purchases, minus estimated Stripe fees
(pricing.STRIPE_FEE_*), minus real Anthropic spend priced from each
generation's recorded token usage (model_tiers.usage_cost_usd), converted with
USD_TO_EUR. Failed generations and free chat plans are included in the cost —
they were never charged, but Anthropic still billed the tokens.

Overview (overview()): the admin panel's first tab — cards per period, the
daily series behind its charts, framework split, failure/retry rates and the
per-tier cost table with its red alerts (COST_ALERTS). Free chat plans are
charged to the build they led to (_attribute_plans).
"""
from __future__ import annotations

import os
import re
from datetime import datetime, timedelta
from statistics import median
from typing import Dict, Iterable, List, NamedTuple, Optional, Tuple

from model_tiers import (FIX_TIERS, HANDLING_COST_CAP_EUR, HANDLING_CREDITS, HANDLING_MAX_TOKENS, PRICING,
                         RETIRED_TIERS, TIERS, UI_EDIT_CREDITS, UI_REDESIGN_CREDITS, fix_brackets, handling_model,
                         tier_config, tier_for_model, tier_label,
                         ui_max_tokens, usage_cost_usd)
import pricing
from pricing import COST_FLOOR_PER_CREDIT, STRIPE_FEE_FIXED_CENTS, STRIPE_FEE_PCT

HEARTBEAT_INTERVAL = 30
# A heartbeat arriving later than this after the previous one means the tab was
# hidden or idle in between; the gap is not counted. 3× the interval leaves room
# for a throttled background timer or a slow network.
MAX_GAP_SECONDS = 90
# One tab left open and active all day should not dominate the average.
MAX_SESSION_SECONDS = 8 * 3600
# Journey steps kept per visit — bounds what one tab can write.
MAX_EVENTS_PER_SESSION = 300
EVENT_KINDS = ("action", "error")

_PATH_RE = re.compile(r"^/[A-Za-z0-9/_.\-]*$")


def _float_env(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


# Anthropic bills in USD, customers pay in EUR. Set USD_TO_EUR to the current
# rate for exact profit; the default is only a reasonable approximation.
USD_TO_EUR = _float_env("USD_TO_EUR", 0.86)


def credit_heartbeat(active_seconds: int, last_seen: datetime, now: datetime) -> int:
    """New active_seconds after a heartbeat at `now`."""
    gap = (now - last_seen).total_seconds()
    if 0 < gap <= MAX_GAP_SECONDS:
        active_seconds += int(round(gap))
    return min(active_seconds, MAX_SESSION_SECONDS)


def clean_path(path: Optional[str]) -> Optional[str]:
    """A page path fit to store: no query string or fragment (a reset link's
    token lives there), no trailing slash, ≤120 chars, plain URL characters.
    Anything else → None (the step is skipped, the heartbeat still counts)."""
    if not path:
        return None
    path = path.split("?", 1)[0].split("#", 1)[0]
    if len(path) > 1:
        path = path.rstrip("/")
    if len(path) > 120 or not _PATH_RE.match(path):
        return None
    return path


def clean_label(text: Optional[str]) -> Optional[str]:
    """An action/error label: one line, ≤160 chars."""
    text = " ".join((text or "").split())
    return text[:160] or None


def _periods(now: datetime) -> List[Tuple[str, str, Optional[datetime]]]:
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return [
        ("today", "Today", today),
        ("7d", "Last 7 days", now - timedelta(days=7)),
        ("30d", "Last 30 days", now - timedelta(days=30)),
        ("all", "All time", None),
    ]


def _avg(values: List[int]) -> int:
    return int(round(sum(values) / len(values))) if values else 0


# ─── Time on site ─────────────────────────────────────────────────────────────

def engagement_summary(
    sessions: Iterable[Tuple[Optional[int], datetime, int]],
    now: datetime,
) -> dict:
    """`sessions` are (user_id or None, last_seen_at, active_seconds) rows,
    admins already excluded. A visit belongs to a period when it was last seen
    inside it."""
    rows = list(sessions)
    periods = []
    for key, label, since in _periods(now):
        inside = [r for r in rows if since is None or r[1] >= since]
        secs = [r[2] for r in inside]
        signed_in = [r[2] for r in inside if r[0] is not None]
        visitors = [r[2] for r in inside if r[0] is None]
        periods.append({
            "key": key,
            "label": label,
            "visits": len(inside),
            "signed_in_visits": len(signed_in),
            "unique_signed_in_users": len({r[0] for r in inside if r[0] is not None}),
            "total_seconds": sum(secs),
            "avg_seconds": _avg(secs),
            "median_seconds": int(median(secs)) if secs else 0,
            "avg_seconds_signed_in": _avg(signed_in),
            "avg_seconds_visitors": _avg(visitors),
        })
    online_since = now - timedelta(seconds=MAX_GAP_SECONDS)
    return {
        "online_now": sum(1 for r in rows if r[1] >= online_since),
        "heartbeat_interval": HEARTBEAT_INTERVAL,
        "periods": periods,
    }


# ─── Profit ───────────────────────────────────────────────────────────────────

def stripe_fee_cents(amount_cents: int) -> int:
    return int(round(amount_cents * STRIPE_FEE_PCT + STRIPE_FEE_FIXED_CENTS))


def profit_summary(
    purchases: Iterable[Tuple[datetime, int, int]],
    generations: Iterable[Tuple[datetime, Optional[str], Optional[dict], int, str]],
    now: datetime,
    usd_to_eur: float = USD_TO_EUR,
    plan_type: str = "chat_plan",
) -> dict:
    """`purchases` are paid (paid_at, amount_cents EUR, credits_granted) rows.
    `generations` are (created_at, model, token_usage dict, credits_charged, type)
    rows for every generation that called Anthropic (model is not None)."""
    purchases = list(purchases)
    gens = [(t, m, u, c, typ, usage_cost_usd(m, u) * usd_to_eur) for t, m, u, c, typ in generations]

    # What one credit really brought in, after Stripe, across every paid pack
    # (bonus credits included, so a bonus dilutes it like it does in reality).
    all_net = sum(a - stripe_fee_cents(a) for _, a, _ in purchases)
    all_credits = sum(c for _, _, c in purchases)
    net_per_credit = (all_net / all_credits / 100) if all_credits else 0.0

    periods = []
    for key, label, since in _periods(now):
        p = [r for r in purchases if since is None or r[0] >= since]
        g = [r for r in gens if since is None or r[0] >= since]
        revenue = sum(a for _, a, _ in p) / 100
        fees = sum(stripe_fee_cents(a) for _, a, _ in p) / 100
        ai_cost = sum(r[5] for r in g)
        credits_spent = sum(r[3] for r in g)
        earned = credits_spent * net_per_credit
        periods.append({
            "key": key,
            "label": label,
            "purchases": len(p),
            "revenue_eur": round(revenue, 2),
            "stripe_fees_eur": round(fees, 2),
            "ai_cost_eur": round(ai_cost, 2),
            # Cash view: money in minus money out in the period.
            "profit_eur": round(revenue - fees - ai_cost, 2),
            "generations": sum(1 for r in g if r[4] != plan_type),
            "credits_sold": sum(c for _, _, c in p),
            "credits_spent": credits_spent,
            # Usage view: what the credits spent were worth minus what they cost.
            "generation_earned_eur": round(earned, 2),
            "generation_profit_eur": round(earned - ai_cost, 2),
        })

    tiers: dict = {}
    for _, model, _, credits, typ, cost in gens:
        if typ == plan_type:
            key, label = plan_type, "Free chat plans"
        elif typ == PROMPT_TYPE:
            key, label = PROMPT_TYPE, _KIND_LABELS["prompt"]
        else:
            key = tier_for_model(model) or (model or "unknown")
            label = tier_label(key, model or "unknown")
        b = tiers.setdefault(key, {"tier": key, "label": label, "generations": 0,
                                   "credits_spent": 0, "ai_cost_eur": 0.0})
        b["generations"] += 1
        b["credits_spent"] += credits
        b["ai_cost_eur"] += cost
    tier_rows = []
    for b in tiers.values():
        earned = b["credits_spent"] * net_per_credit
        tier_rows.append({
            **b,
            "ai_cost_eur": round(b["ai_cost_eur"], 2),
            "avg_cost_eur": round(b["ai_cost_eur"] / b["generations"], 3) if b["generations"] else 0.0,
            "earned_eur": round(earned, 2),
            "profit_eur": round(earned - b["ai_cost_eur"], 2),
        })
    tier_rows.sort(key=lambda t: -t["generations"])

    return {
        "usd_to_eur": usd_to_eur,
        "net_per_credit_eur": round(net_per_credit, 4),
        "periods": periods,
        "tiers": tier_rows,
    }


# ─── Journeys: which pages a visit went through, and how it ended ────────────

def _is_online(last_seen: datetime, now: datetime) -> bool:
    return (now - last_seen).total_seconds() <= MAX_GAP_SECONDS


def page_summary(
    sessions: Iterable[Tuple[str, datetime]],
    page_events: Iterable[Tuple[str, str, int]],
    now: datetime,
) -> List[dict]:
    """Per page: views, visits that saw it, average time per view, and exits —
    finished visits whose last page it was. `sessions` are (id, last_seen_at),
    `page_events` are (session_id, path, seconds) in the order they happened."""
    last_seen = dict(sessions)
    pages: Dict[str, dict] = {}
    last_page: Dict[str, str] = {}
    for sid, path, secs in page_events:
        if sid not in last_seen:
            continue
        p = pages.setdefault(path, {"path": path, "views": 0, "sessions": set(), "total_seconds": 0, "exits": 0})
        p["views"] += 1
        p["sessions"].add(sid)
        p["total_seconds"] += secs
        last_page[sid] = path
    for sid, path in last_page.items():
        if not _is_online(last_seen[sid], now):
            pages[path]["exits"] += 1
    out = []
    for p in pages.values():
        visits = len(p.pop("sessions"))
        out.append({
            **p,
            "visits": visits,
            "avg_seconds": int(round(p["total_seconds"] / p["views"])) if p["views"] else 0,
            "exit_rate": round(p["exits"] / visits, 3) if visits else 0.0,
        })
    out.sort(key=lambda p: (-p["views"], p["path"]))
    return out


# The action labels Forge, the helper in the corner, sends (frontend
# lib/buddyBus.ts BUDDY_EVENTS; tests/forgeBuddy.test.mjs keeps them equal).
BUDDY_EVENTS = {
    "opened": "Forge Buddy: tips opened",
    "tip": "Forge Buddy: tip viewed",
    "hidden": "Forge Buddy: hidden",
    "shown": "Forge Buddy: shown again",
}


def buddy_summary(
    sessions: Iterable[Tuple[str, Optional[int]]],
    events: Iterable[Tuple[str, str]],
) -> dict:
    """Forge's tips over the visits given (admins already excluded): how many
    visits opened them and how many signed-in users did, the tips viewed, and
    how often the helper was hidden and shown again. `sessions` are (id,
    user_id or None), `events` (session_id, label) action rows; labels other
    than BUDDY_EVENTS and visits not given are ignored."""
    owner = dict(sessions)
    by_label = {label: key for key, label in BUDDY_EVENTS.items()}
    counts = {key: 0 for key in BUDDY_EVENTS}
    opened_visits: set = set()
    opened_users: set = set()
    for sid, label in events:
        key = by_label.get(label)
        if key is None or sid not in owner:
            continue
        counts[key] += 1
        if key == "opened":
            opened_visits.add(sid)
            if owner[sid] is not None:
                opened_users.add(owner[sid])
    users = {u for u in owner.values() if u is not None}
    visits = len(owner)
    return {
        "visits": visits,
        "opened_visits": len(opened_visits),
        "opened_share": round(len(opened_visits) / visits, 3) if visits else 0.0,
        "users": len(users),
        "opened_users": len(opened_users),
        "opened_user_share": round(len(opened_users) / len(users), 3) if users else 0.0,
        "tips_viewed": counts["tip"],
        "hidden": counts["hidden"],
        "shown_again": counts["shown"],
    }


def visit_journey(
    session: dict,
    events: List[Tuple[str, str, int, datetime]],
    now: datetime,
    max_steps: int = 60,
) -> dict:
    """One visit for the admin list. `session` has id/user_email/started_at/
    last_seen_at/active_seconds; `events` are its (kind, label, seconds,
    created_at) rows in order. `exit_page` and `last_event` (the last action or
    error) are only filled once the visit has ended."""
    online = _is_online(session["last_seen_at"], now)
    pages = [e for e in events if e[0] == "page"]
    others = [e for e in events if e[0] != "page"]
    steps = [{"kind": k, "label": l, "seconds": s, "at": t.isoformat()} for k, l, s, t in events]
    ended = not online
    last_event = others[-1] if others else None
    return {
        **{k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in session.items()},
        "online": online,
        "page_count": len(pages),
        "steps": steps[-max_steps:],
        "steps_truncated": max(0, len(steps) - max_steps),
        "exit_page": pages[-1][1] if ended and pages else None,
        "exit_page_seconds": pages[-1][2] if ended and pages else None,
        "last_event": ({"kind": last_event[0], "label": last_event[1]} if ended and last_event else None),
        # The visit ended right after an error: the most likely reason it did.
        "left_after_error": bool(ended and events and events[-1][0] == "error"),
    }


# ─── Overview: the admin panel's first tab ────────────────────────────────────
#
# Cards per period, the daily series behind its charts, the framework split,
# failure/retry rates and the per-tier cost table, all in EUR. main.py queries
# the rows (GenFact / PurchaseFact) and passes them in.

class GenFact(NamedTuple):
    """One generation row, reduced to what the overview reads. `failed` = no
    output (never charged); `retried` = the delivered output needed the one
    correction retry; `framework` is the build's framework or a convert's
    target; `conversation_id` ties a chat build to the free plans before it;
    `image_count` is how many screenshots it carried; `platform` is named only
    by a generation for another game than GTA V (platforms.GTA6)."""
    id: int
    created_at: datetime
    user_id: int
    type: str
    model: Optional[str]
    usage: Optional[dict]
    credits_charged: int
    failed: bool
    retried: bool
    framework: Optional[str]
    conversation_id: Optional[int]
    image_count: int = 0
    platform: Optional[str] = None


FIX_TYPE = "fix"
# The old Prompt Builder (/generate/expand-prompt, 1 credit when delivered): a
# planner call on the planner's Sonnet 4.6, which LEGACY_MODEL_TIERS maps to
# Standard for old builds — never a build of any tier.
PROMPT_TYPE = "script_prompt"
# The UI Preview's element edits and new designs (2026-10-26, ui_versions):
# changes to a script already built, never builds of their own.
UI_EDIT_TYPE = "ui_edit"
UI_REDESIGN_TYPE = "ui_redesign"
UI_TYPES = (UI_EDIT_TYPE, UI_REDESIGN_TYPE)
# The Handling Tuner (2026-11-26): one vehicle of a handling.meta retuned — a
# paid run of its own kind, never a build ("Handling · Standard").
HANDLING_TYPE = "handling"


def generation_kind(gen_type: str, image_count: int, plan_type: str = "chat_plan",
                    platform: Optional[str] = None) -> str:
    """Which cost row a generation belongs to: 'plan' (free planner calls),
    'prompt' (the old Prompt Builder), 'fix' (Fix my script), 'handling' (the
    Handling Tuner), 'ui_edit' / 'ui_redesign' (the UI Preview), 'screenshot'
    (a build or update sent with screenshots), 'gta6' (a build or update for
    GTA VI) or 'build' (everything else: builds, updates, converts)."""
    if gen_type == plan_type:
        return "plan"
    if gen_type == PROMPT_TYPE:
        return "prompt"
    if gen_type == FIX_TYPE:
        return "fix"
    if gen_type == HANDLING_TYPE:
        return "handling"
    if gen_type in UI_TYPES:
        return gen_type
    if platform:
        return "gta6"
    return "screenshot" if (image_count or 0) > 0 else "build"


_KIND_LABELS = {"fix": "Fix", "screenshot": "Screenshot builds", "prompt": "Prompt Builder (legacy)",
                "handling": "Handling", UI_EDIT_TYPE: "UI edits", UI_REDESIGN_TYPE: "UI redesigns",
                "gta6": "GTA VI"}


class PurchaseFact(NamedTuple):
    """One paid purchase: when it was paid, what was charged (EUR cents), the
    pack's credits, everything granted (pack + launch bonus), and the buyer."""
    paid_at: datetime
    amount_cents: int
    credits_purchased: int
    credits_granted: int
    user_id: int


# Red cost alerts in the tier table (owner's rule, 2026-10-06). The measure is
# the most expensive real paid generation of the tier — its own API cost plus
# the free plan calls that led to it. Standard is judged per credit (€0.30 is
# pricing.COST_FLOOR_PER_CREDIT, what one credit nets at the cheapest price on
# sale); Pro and RPForge 2.0 per generation, at what their credits net at that
# floor — 2 × €0.30 = €0.60 and 8 × €0.30 = €2.40. Until 2026-12 RPForge 2.0's
# was a literal €1.20, half of that, so a build that cost €1.35 and brought in
# at least €2.40 showed in red; they are derived from the tier's credits now
# and follow a change of them. A Pro build's own budget is lower, €0.50
# (model_tiers.BUILD_COST_CAP_EUR): the rest is for the plans that led to it.
# The retired Advanced has no alert.
COST_ALERTS = {
    "standard": {"limit_eur": COST_FLOOR_PER_CREDIT, "basis": "per_credit"},
    **{key: {"limit_eur": round(TIERS[key]["credits"] * COST_FLOOR_PER_CREDIT, 2), "basis": "per_generation",
             "tier": key} for key in ("plus", "pro")},
}
# Fix my script rows (2026-10-08): a fix is priced by code size, so it is
# judged per credit it was charged, at the cost floor, on every tier. Screenshot
# builds cost the same credits as other builds and use their tier's alert.
FIX_COST_ALERT = {"limit_eur": COST_FLOOR_PER_CREDIT, "basis": "per_credit"}
# UI Preview rows: judged per credit at the cost floor too — a free element
# edit as if it were charged one credit (the generation it edits pays for it).
UI_COST_ALERT = {"limit_eur": COST_FLOOR_PER_CREDIT, "basis": "per_credit"}
_UI_JOBS = {UI_EDIT_TYPE: ("edit", [0, UI_EDIT_CREDITS]), UI_REDESIGN_TYPE: ("redesign", [UI_REDESIGN_CREDITS])}
# Handling Tuner rows: red past the tune's own per-request cap
# (model_tiers.HANDLING_COST_CAP_EUR, half the floor a credit nets) — a tune
# that cost more than that got past its guard.
HANDLING_COST_ALERT = {"limit_eur": HANDLING_COST_CAP_EUR, "basis": "per_generation"}



def per_credit_floor() -> float:
    """What a credit's real cost is judged against: COST_FLOOR_PER_CREDIT
    while a credit is a Standard build, and once the server is on credits v2
    what the cheapest credit on sale nets (pricing.v2_floor_per_credit)."""
    return pricing.v2_floor_per_credit() if pricing.credits_v2_live() else COST_FLOOR_PER_CREDIT


def _limit(alert: Optional[dict]) -> Optional[float]:
    """An alert's limit in EUR. Once the server is on credits v2 a per-credit
    one follows the credit's unit, and so does a tier's per-generation one —
    it is what the tier's build credits net at the floor, in either unit. A
    limit that is a cap on real cost (the Handling Tuner's) stays."""
    if not alert:
        return None
    if not pricing.credits_v2_live():
        return alert["limit_eur"]
    if alert["basis"] == "per_credit":
        return per_credit_floor()
    if alert.get("tier"):
        return round(pricing.v2_action_credits(f"build:{alert['tier']}") * per_credit_floor(), 2)
    return alert["limit_eur"]


def _live_prices(kind: str, key: str, cfg: dict) -> "List[int]":
    """The credits a row's action costs today, smallest and largest: the
    tier's / model_tiers' until credits v2, the cost basis's after it."""
    if not pricing.credits_v2_live():
        if kind == "fix":
            return [b["credits"] for b in fix_brackets(key)] or [cfg["credits"]]
        if kind == "handling":
            return [HANDLING_CREDITS]
        if kind in UI_TYPES:
            return _UI_JOBS[kind][1]
        return [cfg["credits"]]
    if key in RETIRED_TIERS:
        return [cfg["credits"]]     # never priced in v2 credits
    if kind == "fix":
        found = [pricing.v2_action_credits(a) for a in pricing.CREDITS_V2_BASIS["actions"] if a.startswith(f"fix:{key}@")]
        return found or [pricing.v2_action_credits(f"build:{key}")]
    if kind == "handling":
        return [pricing.v2_action_credits("handling")]
    if kind in UI_TYPES:
        return [pricing.v2_action_credits(kind)]
    return [pricing.v2_action_credits(f"{'screenshot' if kind == 'screenshot' else 'build'}:{key}")]


FRAMEWORKS = ("QBCore", "ESX", "Qbox", "Standalone")
_FRAMEWORK_KEYS = {fw.lower(): fw for fw in FRAMEWORKS}


def normalize_framework(name: Optional[str]) -> Optional[str]:
    """'esx' → 'ESX', 'qb-core' → 'QBCore'; anything else non-empty → 'Other'."""
    if not name or not str(name).strip():
        return None
    key = re.sub(r"[\s_-]", "", str(name).strip().lower())
    return _FRAMEWORK_KEYS.get(key, "Other")


# How a run is told apart in Admin → Generations and the failure log
# (2026-12-06, after three failed conversions of one resource read as builds):
# its flow — which tool ran — and the stage it ended in, from what every row
# already stores (its type, image_count and last_stage).
FLOWS = ("generate", "screenshot", "convert", "fix", "design", "handling", "plan")


def generation_flow(gen_type: Optional[str], image_count: Optional[int] = 0) -> str:
    """The tool a generation ran: generate (a build or an update, and the
    legacy generators), screenshot (a build sent screenshots), convert, fix,
    design (Design mode's edits and redesigns), handling or plan."""
    if gen_type == "convert":
        return "convert"
    if gen_type == "fix":
        return "fix"
    if gen_type in ("ui_edit", "ui_redesign"):
        return "design"
    if gen_type == HANDLING_TYPE:
        return "handling"
    if gen_type in ("chat_plan", PROMPT_TYPE):
        return "plan"
    return "screenshot" if (image_count or 0) > 0 else "generate"


def run_stage(last_stage: Optional[str]) -> Optional[str]:
    """generate (the model writing the code — a part, a continuation), validate
    (the checks after it) or correct (the one correction) — from the stage a
    run ended in (ai_generator.mark_stage); None when it recorded none."""
    stage = (last_stage or "").strip().lower()
    if not stage:
        return None
    if stage.startswith("correct"):
        return "correct"
    if stage.startswith("check"):
        return "validate"
    return "generate"


def input_tokens(usage: Optional[dict]) -> Optional[int]:
    """Every input token a run's calls were billed for: sent, read from the
    prompt cache and written to it. None for a run with no usage."""
    if not usage:
        return None
    return sum(int(usage.get(k, 0) or 0)
               for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))


def output_ceiling_usd(tier: str, plan_ceiling_usd: float = 0.0) -> float:
    """The most one generation of `tier` can cost in output tokens: its whole
    output budget (max_tokens, shared by the first call and the correction
    retry since 2026-10-05) at its model's output price, plus one plan call.
    Input tokens come on top, so the real maximum is a bit higher."""
    cfg = tier_config(tier)
    price = PRICING.get(cfg["model"], {}).get("output", 0.0)
    return cfg["max_tokens"] * price / 1_000_000 + plan_ceiling_usd


def fix_output_ceiling_usd(tier: str) -> float:
    """The most one fix can cost in output tokens: the fix budget (shared with
    its retry) at the model's output price. No plan call precedes a fix."""
    price = PRICING.get(TIERS[tier]["model"], {}).get("output", 0.0)
    return FIX_TIERS[tier]["max_tokens"] * price / 1_000_000


def handling_output_ceiling_usd() -> float:
    """The most one handling tune can cost in output tokens: its budget
    (shared with its retry) at its model's output price."""
    return HANDLING_MAX_TOKENS * PRICING.get(handling_model(), {}).get("output", 0.0) / 1_000_000


def ui_output_ceiling_usd(gen_type: str) -> float:
    """The most one UI Preview job can cost in output tokens: its budget
    (shared with its retry) at the UI model's output price."""
    job = _UI_JOBS[gen_type][0]
    return ui_max_tokens(job) * PRICING.get(TIERS["standard"]["model"], {}).get("output", 0.0) / 1_000_000


def _round(value: Optional[float], places: int = 4) -> Optional[float]:
    return None if value is None else round(value, places)


def _attribute_plans(window: List[GenFact], cost: Dict[int, float], plan_type: str):
    """Free plan calls are charged to the chat build they led to: the next
    delivered build in the same conversation takes every plan made since the
    previous one. A failed build takes none (the user builds again). Returns
    ({build id: plan cost}, plan calls, plan cost, plans attributed)."""
    pending: Dict[int, List[float]] = {}
    attributed: Dict[int, float] = {}
    calls, total, used = 0, 0.0, 0
    for g in sorted(window, key=lambda g: (g.created_at, g.id)):
        if g.type == plan_type:
            calls += 1
            total += cost[g.id]
            if g.conversation_id is not None:
                pending.setdefault(g.conversation_id, []).append(cost[g.id])
        elif (g.type == "script" and not g.failed and g.conversation_id is not None
              and pending.get(g.conversation_id)):
            plans = pending.pop(g.conversation_id)
            attributed[g.id] = sum(plans)
            used += len(plans)
    return attributed, calls, total, used


def _cost_row(key: str, label: str, kind: str, model: str, credits: int, credits_label: str,
              runs: List[GenFact], cost: Dict[int, float], attributed: Dict[int, float],
              alert: Optional[dict], ceiling_eur: Optional[float]) -> dict:
    """One row of the tier cost table. Per credit is each paid generation's
    cost over the credits it was actually charged (a fix's price depends on
    its size; a build's is its tier's)."""
    paid = [g for g in runs if not g.failed]
    spend = sum(cost[g.id] for g in runs) + sum(attributed.get(g.id, 0.0) for g in paid)
    per_gen = [(cost[g.id] + attributed.get(g.id, 0.0), g.id) for g in paid]
    worst, worst_id = max(per_gen) if per_gen else (None, None)
    per_credit = max(((cost[g.id] + attributed.get(g.id, 0.0)) / (g.credits_charged or credits or 1)
                      for g in paid), default=None)
    measure = None
    if alert and worst is not None:
        measure = per_credit if alert["basis"] == "per_credit" else worst
    return {
        "tier": key,
        "kind": kind,
        "label": label,
        "model": model,
        "credits": credits,
        "credits_label": credits_label,
        "generations": len(paid),
        "failed": len(runs) - len(paid),
        "images": sum(g.image_count for g in runs),
        "api_cost_eur": _round(spend),
        "avg_cost_eur": _round(spend / len(paid)) if paid else None,
        "worst_cost_eur": _round(worst),
        "worst_generation_id": worst_id,
        "worst_per_credit_eur": _round(per_credit),
        "ceiling_eur": _round(ceiling_eur),
        "limit_eur": _limit(alert),
        "limit_basis": alert["basis"] if alert else None,
        "over_limit": bool(measure is not None and measure > _limit(alert)),
    }


def _credits_label(credits: "List[int]") -> str:
    lo, hi = min(credits), max(credits)
    return f"{lo} credit{'s' if lo != 1 else ''}" if lo == hi else f"{lo}–{hi} credits"


def _tiers_seen(gens: Iterable[GenFact]) -> Dict[str, dict]:
    """The tiers on sale, then every retired one that `gens` has a run of."""
    ran = {tier_for_model(g.model) for g in gens}
    return {**TIERS, **{key: cfg for key, cfg in RETIRED_TIERS.items() if key in ran}}


def _tier_rows(window: List[GenFact], cost: Dict[int, float], attributed: Dict[int, float],
               plan_type: str, usd_to_eur: float, plan_ceiling_usd: float) -> List[dict]:
    """Every tier's builds (always listed; a retired tier's only when there
    are any), then — only when there are any — its fixes, its screenshot builds, its GTA VI builds and the UI
    Preview's edits and new designs, each on a row of their own."""
    kinds = {g.id: generation_kind(g.type, g.image_count, plan_type, g.platform) for g in window}
    rows = []
    tiers = _tiers_seen(window)
    for key, cfg in tiers.items():
        runs = [g for g in window if kinds[g.id] == "build" and tier_for_model(g.model) == key]
        if key in RETIRED_TIERS and not runs:
            continue
        price = _live_prices("build", key, cfg)
        rows.append(_cost_row(key, cfg["label"], "build", cfg["model"], price[0],
                              _credits_label(price), runs, cost, attributed, COST_ALERTS.get(key),
                              output_ceiling_usd(key, plan_ceiling_usd) * usd_to_eur))
    for kind in ("fix", "screenshot", "gta6", "handling", *UI_TYPES):
        for key, cfg in tiers.items():
            runs = [g for g in window if kinds[g.id] == kind and tier_for_model(g.model) == key]
            if not runs:
                continue
            prices = _live_prices(kind, key, cfg)
            if kind == "fix":
                alert = FIX_COST_ALERT
                ceiling = fix_output_ceiling_usd(key) if key in FIX_TIERS else None
            elif kind == "handling":
                alert = HANDLING_COST_ALERT
                ceiling = handling_output_ceiling_usd()
            elif kind in UI_TYPES:
                alert = UI_COST_ALERT
                ceiling = ui_output_ceiling_usd(kind)
            else:
                alert = COST_ALERTS.get(key)
                ceiling = output_ceiling_usd(key, plan_ceiling_usd)
            rows.append(_cost_row(f"{kind}:{key}", f"{_KIND_LABELS[kind]} · {cfg['label']}", kind, cfg["model"],
                                  min(prices), _credits_label(prices), runs, cost, attributed, alert,
                                  ceiling * usd_to_eur if ceiling is not None else None))
    return rows


def cost_table(rows: Iterable[Tuple],
               price_per_credit_eur: float, usd_to_eur: float = USD_TO_EUR,
               plan_type: str = "chat_plan") -> List[dict]:
    """GET /admin/costs: every generation that called Anthropic, grouped into
    rows — free plans (overhead), the old Prompt Builder's calls, each tier's
    builds, its fixes, its screenshot builds and its GTA VI builds (GTA VI's
    plans are a row of their own too) — with token sums, real USD
    cost, estimated revenue, the margin (EUR: the cost converted at
    `usd_to_eur`) and the average and worst cost per credit charged (USD and
    EUR) against the cost floor. `rows` are (id, type, model, usage,
    credits_charged, failed, image_count) and, for a generation of another
    game than GTA V, its platform."""
    buckets: Dict[str, dict] = {}
    for gen_id, gen_type, model, usage, credits, failed, image_count, *platform in rows:
        platform = platform[0] if platform else None
        kind = generation_kind(gen_type, image_count, plan_type, platform)
        # Planner calls belong to no tier, whatever their model maps to.
        tier = None if kind in ("plan", "prompt") else tier_for_model(model)
        if kind == "plan":
            key, label = plan_type, "Free chat plans (overhead)"
            if platform:
                key, label = f"gta6:{key}", f"{_KIND_LABELS['gta6']} · {label}"
        elif kind == "prompt":
            key, label = PROMPT_TYPE, _KIND_LABELS[kind]
        else:
            base = tier or model or "unknown"
            name = tier_label(base, model or "unknown")
            key, label = (base, name) if kind == "build" else (f"{kind}:{base}", f"{_KIND_LABELS[kind]} · {name}")
        b = buckets.setdefault(key, {
            "tier": key, "kind": kind, "base_tier": tier, "model": model, "label": label,
            "generations": 0, "successes": 0, "failures": 0, "credits_charged": 0, "images": 0,
            "input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
            "usd_cost": 0.0, "_worst": None,
        })
        usd = usage_cost_usd(model, usage)
        b["generations"] += 1
        b["failures" if failed else "successes"] += 1
        b["credits_charged"] += credits or 0
        b["images"] += image_count or 0
        for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
            b[k] += (usage or {}).get(k, 0)
        b["usd_cost"] += usd
        if not failed and credits:
            per_credit = usd / credits
            if b["_worst"] is None or per_credit > b["_worst"][0]:
                b["_worst"] = (per_credit, gen_id)

    out = []
    for b in buckets.values():
        worst = b.pop("_worst")
        usd_cost = round(b["usd_cost"], 4)
        revenue_eur = round(b["credits_charged"] * price_per_credit_eur, 4)
        avg_usd = b["usd_cost"] / b["credits_charged"] if b["credits_charged"] else None
        worst_usd = worst[0] if worst else None
        worst_eur = worst_usd * usd_to_eur if worst_usd is not None else None
        out.append({
            **b,
            "usd_cost": usd_cost,
            "usd_cost_per_generation": round(usd_cost / b["generations"], 4) if b["generations"] else 0.0,
            "avg_input_tokens": round((b["input_tokens"] + b["cache_read_input_tokens"]
                                       + b["cache_creation_input_tokens"]) / b["generations"])
            if b["generations"] else 0,
            "revenue_eur": revenue_eur,
            "gross_margin_eur": round(revenue_eur - b["usd_cost"] * usd_to_eur, 4),
            "avg_usd_per_credit": _round(avg_usd),
            "worst_usd_per_credit": _round(worst_usd),
            "avg_eur_per_credit": _round(avg_usd * usd_to_eur if avg_usd is not None else None),
            "worst_eur_per_credit": _round(worst_eur),
            "worst_generation_id": worst[1] if worst else None,
            "cost_floor_eur": round(per_credit_floor(), 4),
            "over_floor": bool(worst_eur is not None and worst_eur > per_credit_floor()),
        })
    out.sort(key=lambda r: r["label"])
    return out


def _outcomes(gens: List[GenFact]) -> Tuple[int, int, int]:
    """(delivered on the first try, delivered after the retry, failed)."""
    first = sum(1 for g in gens if not g.failed and not g.retried)
    retried = sum(1 for g in gens if not g.failed and g.retried)
    return first, retried, sum(1 for g in gens if g.failed)


def overview(
    purchases: Iterable[PurchaseFact],
    generations: Iterable[GenFact],
    users: Iterable[Tuple[Optional[datetime], bool]],
    now: datetime,
    days: int = 30,
    usd_to_eur: float = USD_TO_EUR,
    plan_type: str = "chat_plan",
    plan_ceiling_usd: float = 0.0,
) -> dict:
    """The admin overview, all money in EUR.

    `users` are (created_at, is_admin) rows. Periods (today / 7d / 30d) feed
    the cards; `days` (the last N calendar days, UTC, today included) is the
    window for the daily series, the framework split, failure/retry rates and
    the tier cost table. A generation is "delivered" when it has output — what
    the user was charged for. API cost always counts every call: failed runs
    and free plans included, because Anthropic bills them all."""
    purchases = list(purchases)
    gens = list(generations)
    users = list(users)
    cost = {g.id: usage_cost_usd(g.model, g.usage) * usd_to_eur for g in gens}
    # A generation — not a planner call, nor a UI Preview change to one.
    real = lambda g: g.type not in (plan_type, PROMPT_TYPE, *UI_TYPES)  # noqa: E731

    periods = []
    for key, label, since in _periods(now)[:3]:
        p = [x for x in purchases if x.paid_at >= since]
        g = [x for x in gens if x.created_at >= since]
        revenue = sum(x.amount_cents for x in p) / 100
        fees = sum(stripe_fee_cents(x.amount_cents) for x in p) / 100
        api = sum(cost[x.id] for x in g)
        profit = revenue - fees - api
        periods.append({
            "key": key,
            "label": label,
            "since": since.isoformat(),
            "revenue_eur": round(revenue, 2),
            "stripe_fees_eur": round(fees, 2),
            # Not to the cent: below €1 the card shows a tenth of a cent, as
            # the chart note and the tier table beside it do.
            "api_cost_eur": _round(api),
            "profit_eur": _round(profit),
            "margin_pct": round(profit / revenue * 100, 1) if revenue > 0 else None,
            "purchases": len(p),
            "new_users": sum(1 for created, is_admin in users
                             if created is not None and created >= since and not is_admin),
            "paying_users": len({x.user_id for x in p}),
            "credits_sold": sum(x.credits_purchased for x in p),
            "credits_used": sum(x.credits_charged for x in g),
            "generations": sum(1 for x in g if real(x) and not x.failed),
        })

    start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)
    window = [g for g in gens if g.created_at >= start]
    runs = [g for g in window if real(g)]

    gens_by_day: Dict[object, List[GenFact]] = {}
    for g in window:
        gens_by_day.setdefault(g.created_at.date(), []).append(g)
    revenue_by_day: Dict[object, int] = {}
    for x in purchases:
        revenue_by_day[x.paid_at.date()] = revenue_by_day.get(x.paid_at.date(), 0) + x.amount_cents

    daily = []
    tiers_seen = _tiers_seen(runs)
    for i in range(days):
        day = (start + timedelta(days=i)).date()
        on_day = gens_by_day.get(day, [])
        delivered = [g for g in on_day if real(g) and not g.failed]
        first, retried, failed = _outcomes([g for g in on_day if real(g)])
        by_tier = {key: 0 for key in tiers_seen}
        for g in delivered:
            tier = tier_for_model(g.model)
            if tier in by_tier:
                by_tier[tier] += 1
        daily.append({
            "date": day.isoformat(),
            "revenue_eur": round(revenue_by_day.get(day, 0) / 100, 2),
            "api_cost_eur": round(sum(cost[g.id] for g in on_day), 4),
            "by_tier": by_tier,
            "other": len(delivered) - sum(by_tier.values()),
            "ok_first_try": first,
            "ok_after_retry": retried,
            "failed": failed,
        })

    split: Dict[str, int] = {}
    for g in runs:
        fw = normalize_framework(g.framework)
        if fw and not g.failed:
            split[fw] = split.get(fw, 0) + 1
    total_split = sum(split.values())
    frameworks = [{"framework": fw, "generations": n, "share": round(n / total_split, 4)}
                  for fw, n in sorted(split.items(), key=lambda kv: (-kv[1], kv[0]))]

    first, retried, failed = _outcomes(runs)
    delivered = first + retried
    reliability = {
        "attempts": len(runs),
        "delivered": delivered,
        "retried": retried,
        "failed": failed,
        "failure_rate": round(failed / len(runs), 4) if runs else None,
        "retry_rate": round(retried / delivered, 4) if delivered else None,
    }

    # Where the window's API money went: delivered runs per tier, failed runs,
    # free plans, the old Prompt Builder. Disjoint buckets, biggest first, empty
    # ones left out.
    sources: Dict[str, float] = {}
    for g in window:
        if g.type == plan_type:
            key = "plans"
        elif g.type == PROMPT_TYPE:
            key = "prompts"
        elif g.type in UI_TYPES:
            key = "ui"
        elif g.failed:
            key = "failed"
        else:
            key = tier_for_model(g.model) or "other"
        sources[key] = sources.get(key, 0.0) + cost[g.id]
    source_labels = {**{k: cfg["label"] for k, cfg in {**TIERS, **RETIRED_TIERS}.items()},
                     "failed": "Failed runs", "plans": "Free plans", "prompts": "Prompt Builder",
                     "ui": "UI Preview edits",
                     "other": "Other models"}
    spent = sum(sources.values())
    cost_split = [{"key": k, "label": source_labels.get(k, k), "cost_eur": _round(v),
                   "share": round(v / spent, 4) if spent else 0.0}
                  for k, v in sorted(sources.items(), key=lambda kv: -kv[1]) if v > 0]

    attributed, calls, plan_cost, used = _attribute_plans(window, cost, plan_type)
    plans = {
        "calls": calls,
        "cost_eur": _round(plan_cost),
        "avg_cost_eur": _round(plan_cost / calls) if calls else None,
        "attributed": used,
        "unattributed": calls - used,
        "unattributed_cost_eur": _round(plan_cost - sum(attributed.values())),
    }

    return {
        "currency": "EUR",
        "usd_to_eur": usd_to_eur,
        "generated_at": now.isoformat(),
        "days": days,
        "window_start": start.isoformat(),
        "periods": periods,
        "daily": daily,
        "frameworks": frameworks,
        "reliability": reliability,
        "cost_split": cost_split,
        "tiers": _tier_rows(window, cost, attributed, plan_type, usd_to_eur, plan_ceiling_usd),
        "plans": plans,
    }
