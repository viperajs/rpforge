"""Credit-pack pricing — the single source of truth for what a pack costs.

Two price sets per pack: `regular_cents` and `launch_cents`. Which one applies is
decided here, on the server, from one fixed deadline (LAUNCH_PROMO_ENDS_AT) that
is the same for every visitor. The pricing page's countdown is display-only; the
checkout endpoint calls `current_price_cents()` and records the result on the
Purchase row, which locks the price for that checkout session.

Credit amounts (10/50/150) are not a pricing knob — don't change them here.
"""

import os
from datetime import datetime, timezone
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

CURRENCY = "eur"

# Stripe's standard EEA card fee. Only the cost-floor test uses these.
STRIPE_FEE_PCT = 0.014
STRIPE_FEE_FIXED_CENTS = 25
# Break-even per credit (EUR, after Stripe fees) for heavy generations. Launch
# prices are set at this floor, so tests/test_pricing.py asserts none dips below.
COST_FLOOR_PER_CREDIT = 0.30

CREDIT_PACKS: dict = {
    "starter": {"credits": 10,  "regular_cents": 499,  "launch_cents": 349,  "label": "Starter — 10 credits"},
    "builder": {"credits": 50,  "regular_cents": 1999, "launch_cents": 1599, "label": "Builder — 50 credits"},
    "studio":  {"credits": 150, "regular_cents": 5499, "launch_cents": 4599, "label": "Studio — 150 credits"},
}

# A fixed literal, not "now + N days": a computed default would move the
# deadline on every server restart.
_DEFAULT_PROMO_END = "2026-10-02T12:00:00+00:00"


def _parse_iso(value: str) -> datetime:
    """ISO-8601 → aware UTC datetime. A naive value is taken as UTC."""
    dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


LAUNCH_PROMO_ENDS_AT: datetime = _parse_iso(os.getenv("LAUNCH_PROMO_ENDS_AT") or _DEFAULT_PROMO_END)


def _now(now: Optional[datetime]) -> datetime:
    return now if now is not None else datetime.now(timezone.utc)


def promo_active(now: Optional[datetime] = None) -> bool:
    return _now(now) < LAUNCH_PROMO_ENDS_AT


def current_price_cents(pack_key: str, now: Optional[datetime] = None) -> int:
    p = CREDIT_PACKS[pack_key]
    return p["launch_cents"] if promo_active(now) else p["regular_cents"]


def discount_pct(pack_key: str) -> int:
    """Launch discount vs regular, rounded to a whole percent (30 / 20 / 16)."""
    p = CREDIT_PACKS[pack_key]
    return round((p["regular_cents"] - p["launch_cents"]) * 100 / p["regular_cents"])


def net_per_credit_eur(amount_cents: int, credits: int) -> float:
    """What one credit actually brings in after Stripe's percentage + fixed fee."""
    net_cents = amount_cents * (1 - STRIPE_FEE_PCT) - STRIPE_FEE_FIXED_CENTS
    return net_cents / credits / 100


def catalog(now: Optional[datetime] = None) -> dict:
    """Public catalog for GET /credits/packs. `amount_cents` is the price the
    server will charge right now; the launch fields go null once the promo ends."""
    now = _now(now)
    active = promo_active(now)
    packs = {
        key: {
            "credits":       p["credits"],
            "amount_cents":  current_price_cents(key, now),
            "regular_cents": p["regular_cents"],
            "launch_cents":  p["launch_cents"] if active else None,
            "discount_pct":  discount_pct(key) if active else None,
            "label":         p["label"],
            "currency":      CURRENCY,
        }
        for key, p in CREDIT_PACKS.items()
    }
    return {
        **packs,
        "promo": {
            "active": active,
            "ends_at": LAUNCH_PROMO_ENDS_AT.isoformat().replace("+00:00", "Z"),
            "server_now": now.isoformat().replace("+00:00", "Z"),
        },
    }
