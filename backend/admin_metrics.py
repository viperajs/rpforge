"""Admin panel metrics: time on site and real profit.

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
"""
from __future__ import annotations

import os
import re
from datetime import datetime, timedelta
from statistics import median
from typing import Dict, Iterable, List, Optional, Tuple

from model_tiers import TIERS, tier_for_model, usage_cost_usd
from pricing import STRIPE_FEE_FIXED_CENTS, STRIPE_FEE_PCT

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
        else:
            key = tier_for_model(model) or (model or "unknown")
            label = TIERS.get(key, {}).get("label", model or "unknown")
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
