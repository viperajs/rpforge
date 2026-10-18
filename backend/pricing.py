"""Credit-pack pricing — the single source of truth for what a pack costs.

Two price sets per pack: `regular_cents` and `launch_cents`. Which one applies is
decided here, on the server, from one fixed deadline (LAUNCH_PROMO_ENDS_AT) that
is the same for every visitor. The pricing page's countdown is display-only; the
checkout endpoint calls `current_price_cents()` and records the result on the
Purchase row, which locks the price for that checkout session.

Credit amounts (10/50) are not a pricing knob — don't change them here. The
150-credit Studio pack was taken off sale on 2026-10-18; credits bought with it
stay on the buyers' balances, and a Studio checkout opened before then is still
honoured (the webhook checks a purchase against its own Purchase row).

The monthly subscription (SUBSCRIPTION_PLAN) is priced here too, and only
here: GET /credits/packs sends every plan size already priced, and checkout
refuses any other amount.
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
}

# Packs no longer on sale, by key — only so old purchases keep their name in
# the admin Payments list.
RETIRED_PACK_LABELS = {"studio": "Studio — 150 credits"}

# The monthly subscription: credits a month on a slider (min..max in steps),
# billed every month until cancelled. `rates` are cents per credit from that
# many credits a month on: ≤49 €0.35, 50–149 €0.32, 150–299 €0.31, 300+ €0.30.
# None may go below COST_FLOOR_PER_CREDIT (tests/test_pricing.py). Unused
# credits of a month carry over once, at most `carry_over_pct` of the plan
# (subscriptions.carry_over); the rest expires at the end of the month.
SUBSCRIPTION_PLAN: dict = {
    "min_credits": 20,
    "max_credits": 500,
    "step": 10,
    "rates": ((20, 35), (50, 32), (150, 31), (300, 30)),
    "carry_over_pct": 50,
}

# A fixed literal, not "now + N days": a computed default would move the
# deadline on every server restart. The launch promo ended 2026-10-02; the
# same prices came back on 2026-10-18 as the Halloween sale, which ends with
# 31 October in Bulgaria (midnight EET, UTC+2). The frontend's Halloween decor
# ends at the same moment (frontend-react/src/lib/halloween.ts).
_DEFAULT_PROMO_END = "2026-10-31T22:00:00+00:00"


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
    """Launch discount vs regular, rounded to a whole percent (30 / 20)."""
    p = CREDIT_PACKS[pack_key]
    return round((p["regular_cents"] - p["launch_cents"]) * 100 / p["regular_cents"])


def net_per_credit_eur(amount_cents: int, credits: int) -> float:
    """What one credit actually brings in after Stripe's percentage + fixed fee."""
    net_cents = amount_cents * (1 - STRIPE_FEE_PCT) - STRIPE_FEE_FIXED_CENTS
    return net_cents / credits / 100


def valid_subscription_credits(credits) -> bool:
    """A plan size the slider offers: min..max, on the step grid."""
    plan = SUBSCRIPTION_PLAN
    return (isinstance(credits, int) and not isinstance(credits, bool)
            and plan["min_credits"] <= credits <= plan["max_credits"]
            and (credits - plan["min_credits"]) % plan["step"] == 0)


def subscription_rate_cents(credits: int) -> int:
    """Cents per credit for a plan of `credits` a month. ValueError off the grid."""
    if not valid_subscription_credits(credits):
        raise ValueError(f"{credits!r} credits a month is not a plan size")
    rate = None
    for start, cents in SUBSCRIPTION_PLAN["rates"]:
        if credits >= start:
            rate = cents
    return rate


def subscription_price_cents(credits: int) -> int:
    """The monthly price of a plan of `credits` a month, in cents — the only
    place a subscription price is computed."""
    return credits * subscription_rate_cents(credits)


def subscription_options() -> "list[dict]":
    plan = SUBSCRIPTION_PLAN
    return [
        {"credits": c, "amount_cents": subscription_price_cents(c), "cents_per_credit": subscription_rate_cents(c)}
        for c in range(plan["min_credits"], plan["max_credits"] + 1, plan["step"])
    ]


def subscription_catalog() -> dict:
    plan = SUBSCRIPTION_PLAN
    return {
        "min_credits": plan["min_credits"],
        "max_credits": plan["max_credits"],
        "step": plan["step"],
        "carry_over_pct": plan["carry_over_pct"],
        "currency": CURRENCY,
        "options": subscription_options(),
    }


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
        "subscription": subscription_catalog(),
        "promo": {
            "active": active,
            "ends_at": LAUNCH_PROMO_ENDS_AT.isoformat().replace("+00:00", "Z"),
            "server_now": now.isoformat().replace("+00:00", "Z"),
        },
    }
