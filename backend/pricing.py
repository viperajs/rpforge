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

Black Friday 2026 (BLACK_FRIDAY_*): bonus credits on the one-time packs at the
same prices, inside one window decided here on the server, and only while
BLACK_FRIDAY_ENABLED is set. The subscription is not part of it.

Christmas 2026 (CHRISTMAS_*): the same kind of promo, smaller, for December —
Starter +1, Builder +5 at the same prices — only while CHRISTMAS_ENABLED is
set. No subscription perk.
"""

import os
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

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
# many credits a month on: ≤49 €0.35, 50–149 €0.32, 150 and up €0.31. Every
# size must net COST_FLOOR_PER_CREDIT after Stripe's fee, like the packs
# (tests/test_pricing.py): a 300+ step at €0.30 netted €0.295 and was dropped
# on 2026-11-09. A plan sold before that keeps its price — the webhook checks
# an invoice against the subscription's own `allowed_plans`. Unused
# credits of a month carry over once, at most `carry_over_pct` of the plan
# (subscriptions.carry_over); the rest expires at the end of the month.
SUBSCRIPTION_PLAN: dict = {
    "min_credits": 20,
    "max_credits": 500,
    "step": 10,
    "rates": ((20, 35), (50, 32), (150, 31)),
    "carry_over_pct": 50,
}

# A fixed literal, not "now + N days": a computed default would move the
# deadline on every server restart. The launch promo ended 2026-10-02; the
# same prices came back on 2026-10-18 as the Halloween sale, which ends with
# 31 October in Bulgaria (midnight EET, UTC+2). The frontend's Halloween decor
# ends at the same moment (frontend-react/src/lib/halloween.ts).
_DEFAULT_PROMO_END = "2026-10-31T22:00:00+00:00"


def _parse_iso(value: str, naive_tz=timezone.utc) -> datetime:
    """ISO-8601 → aware UTC datetime. A naive value is taken in `naive_tz`
    (UTC unless the caller says otherwise)."""
    dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=naive_tz)
    return dt.astimezone(timezone.utc)


LAUNCH_PROMO_ENDS_AT: datetime = _parse_iso(os.getenv("LAUNCH_PROMO_ENDS_AT") or _DEFAULT_PROMO_END)

# ─── Black Friday 2026 ────────────────────────────────────────────────────────
# Bonus credits on the one-time packs, same prices: Starter 10 + 2, Builder
# 50 + 10. The window is Friday 27 November 00:00 to Monday 30 November
# 23:59:59 in Bulgaria — written as the first moment that is NOT in the sale
# (1 December 00:00 Europe/Sofia), so `starts_at <= now < ends_at` on the
# server's clock is the whole test. Both are fixed literals with their offset
# (Sofia is UTC+2 in winter); tests/test_black_friday.py checks them against
# Europe/Sofia. BLACK_FRIDAY_STARTS_AT / BLACK_FRIDAY_ENDS_AT in the
# environment override them (a naive value is read in Europe/Sofia). The promo
# runs only while BLACK_FRIDAY_ENABLED is 1/true/yes — off by default, the
# owner turns it on after checking the costs — and never while the launch
# prices are on (promo_active): a bonus on a discounted pack would take
# Starter under COST_FLOOR_PER_CREDIT. The bonus credits are ordinary pack
# credits: they never expire. The monthly plan's rates and credits are
# untouched; its Black Friday perk is a rollover one: a NEW subscription
# started in the window carries its unused credits over at 100% of the plan
# instead of SUBSCRIPTION_PLAN["carry_over_pct"] (50%) for its first
# BLACK_FRIDAY_ROLLOVER_MONTHS renewals — still once (a carried credit never
# carries again), ended by a cancellation, kept through a size change, one
# per customer (main.subscription_checkout decides and records it, the
# invoice webhook applies it: subscriptions.full_rollover_months_left).
BLACK_FRIDAY_PROMO_ID = "black_friday_2026"
BLACK_FRIDAY_BONUS: dict = {"starter": 2, "builder": 10}
BLACK_FRIDAY_ROLLOVER_MONTHS = 3
BLACK_FRIDAY_ROLLOVER_PCT = 100
_DEFAULT_BLACK_FRIDAY_START = "2026-11-27T00:00:00+02:00"
_DEFAULT_BLACK_FRIDAY_END = "2026-12-01T00:00:00+02:00"
SOFIA = ZoneInfo("Europe/Sofia")

BLACK_FRIDAY_STARTS_AT: datetime = _parse_iso(os.getenv("BLACK_FRIDAY_STARTS_AT") or _DEFAULT_BLACK_FRIDAY_START, SOFIA)
BLACK_FRIDAY_ENDS_AT: datetime = _parse_iso(os.getenv("BLACK_FRIDAY_ENDS_AT") or _DEFAULT_BLACK_FRIDAY_END, SOFIA)


def black_friday_enabled() -> bool:
    """The BLACK_FRIDAY_ENABLED flag, read on every call so a change in the
    environment needs only a restart, never a deploy."""
    return (os.getenv("BLACK_FRIDAY_ENABLED") or "").strip().lower() in ("1", "true", "yes")


def black_friday_status(now: Optional[datetime] = None) -> str:
    """'off' (the flag is not set), 'scheduled' (before the window), 'live'
    (in it, the bonus is granted) or 'ended' — on the server's clock only."""
    if not black_friday_enabled():
        return "off"
    now = _now(now)
    if now < BLACK_FRIDAY_STARTS_AT:
        return "scheduled"
    if now < BLACK_FRIDAY_ENDS_AT:
        return "live"
    return "ended"


def black_friday_active(now: Optional[datetime] = None) -> bool:
    """Whether a pack bought at `now` gets its Black Friday bonus: the flag on,
    the window open, and the launch prices off (never a bonus on a discount)."""
    return black_friday_status(now) == "live" and not promo_active(now)


# ─── Christmas 2026 ───────────────────────────────────────────────────────────
# Bonus credits on the one-time packs, same prices: Starter 10 + 1, Builder
# 50 + 5 — half of Black Friday's, for a whole month (the owner's choice on
# 2026-11-30, from the margins: Builder nets €0.354 a credit, Starter €0.425).
# The window is 1 December 00:00 to 31 December 23:59:59 in Bulgaria, written
# like Black Friday's as the first moment NOT in it (1 January 00:00
# Europe/Sofia), so it starts exactly where Black Friday ends and the two never
# overlap; were they made to, Black Friday wins. CHRISTMAS_STARTS_AT /
# CHRISTMAS_ENDS_AT in the environment override the window (a naive value is
# read in Europe/Sofia). Runs only while CHRISTMAS_ENABLED is 1/true/yes — off
# by default — and never while the launch prices are on. The bonus credits are
# ordinary pack credits: they never expire. The monthly plan is untouched and
# has no Christmas perk (subscription_perk_months is Black Friday's alone).
# The frontend's Christmas decor runs in the same window
# (frontend-react/src/lib/christmas.ts, tests/christmas.test.mjs).
CHRISTMAS_PROMO_ID = "christmas_2026"
CHRISTMAS_BONUS: dict = {"starter": 1, "builder": 5}
_DEFAULT_CHRISTMAS_START = "2026-12-01T00:00:00+02:00"
_DEFAULT_CHRISTMAS_END = "2027-01-01T00:00:00+02:00"

CHRISTMAS_STARTS_AT: datetime = _parse_iso(os.getenv("CHRISTMAS_STARTS_AT") or _DEFAULT_CHRISTMAS_START, SOFIA)
CHRISTMAS_ENDS_AT: datetime = _parse_iso(os.getenv("CHRISTMAS_ENDS_AT") or _DEFAULT_CHRISTMAS_END, SOFIA)


def christmas_enabled() -> bool:
    """The CHRISTMAS_ENABLED flag, read on every call like Black Friday's."""
    return (os.getenv("CHRISTMAS_ENABLED") or "").strip().lower() in ("1", "true", "yes")


def christmas_status(now: Optional[datetime] = None) -> str:
    """'off' / 'scheduled' / 'live' / 'ended', on the server's clock only."""
    if not christmas_enabled():
        return "off"
    now = _now(now)
    if now < CHRISTMAS_STARTS_AT:
        return "scheduled"
    if now < CHRISTMAS_ENDS_AT:
        return "live"
    return "ended"


def christmas_active(now: Optional[datetime] = None) -> bool:
    """Whether a pack bought at `now` gets its Christmas bonus: the flag on,
    the window open, no launch prices and no Black Friday bonus instead."""
    return christmas_status(now) == "live" and not promo_active(now) and not black_friday_active(now)


def christmas_catalog(now: Optional[datetime] = None) -> dict:
    now = _now(now)
    return {
        "status": christmas_status(now),
        "active": christmas_active(now),
        "starts_at": CHRISTMAS_STARTS_AT.isoformat().replace("+00:00", "Z"),
        "ends_at": CHRISTMAS_ENDS_AT.isoformat().replace("+00:00", "Z"),
        "bonus": dict(CHRISTMAS_BONUS),
    }


def subscription_perk_months(now: Optional[datetime] = None) -> int:
    """The renewals a subscription started at `now` carries over at
    BLACK_FRIDAY_ROLLOVER_PCT: BLACK_FRIDAY_ROLLOVER_MONTHS while the promo is
    live (it creates no credits, so the launch prices don't bar it), else 0."""
    return BLACK_FRIDAY_ROLLOVER_MONTHS if black_friday_status(now) == "live" else 0


def _live_pack_promo(now: Optional[datetime] = None) -> "tuple[Optional[str], dict]":
    """The pack promo a pack bought at `now` is under and its bonus table:
    Black Friday, else Christmas, else none."""
    if black_friday_active(now):
        return BLACK_FRIDAY_PROMO_ID, BLACK_FRIDAY_BONUS
    if christmas_active(now):
        return CHRISTMAS_PROMO_ID, CHRISTMAS_BONUS
    return None, {}


def pack_bonus_credits(pack_key: str, now: Optional[datetime] = None) -> int:
    """The bonus credits a pack bought at `now` brings — 0 outside the promos."""
    return int(_live_pack_promo(now)[1].get(pack_key, 0))


def pack_promo_id(pack_key: str, now: Optional[datetime] = None) -> Optional[str]:
    """The promo a pack bought at `now` is under, or None."""
    promo, bonus = _live_pack_promo(now)
    return promo if int(bonus.get(pack_key, 0)) else None


def black_friday_catalog(now: Optional[datetime] = None) -> dict:
    now = _now(now)
    return {
        "status": black_friday_status(now),
        "active": black_friday_active(now),
        "starts_at": BLACK_FRIDAY_STARTS_AT.isoformat().replace("+00:00", "Z"),
        "ends_at": BLACK_FRIDAY_ENDS_AT.isoformat().replace("+00:00", "Z"),
        "bonus": dict(BLACK_FRIDAY_BONUS),
        # The monthly plan's perk: how many renewals a plan started now carries
        # over at rollover_pct (0 outside the promo), against the usual pct.
        "rollover_months": subscription_perk_months(now),
        "rollover_pct": BLACK_FRIDAY_ROLLOVER_PCT,
        "usual_rollover_pct": SUBSCRIPTION_PLAN["carry_over_pct"],
    }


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
            # Black Friday: the bonus the server grants on a pack bought now
            # (0 outside the promo) and what the buyer gets in all. `credits`
            # stays the pack's own count — what checkout sends and what the
            # webhook checks the metadata against.
            "bonus_credits": pack_bonus_credits(key, now),
            "total_credits": p["credits"] + pack_bonus_credits(key, now),
            "promo":         pack_promo_id(key, now),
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
        "black_friday": black_friday_catalog(now),
        "christmas": christmas_catalog(now),
    }
