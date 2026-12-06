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

Credits v2 (CREDITS_V2_*, from 1 January 2027): usage-based credits. One
credit is worth CREDIT_VALUE_EUR, an action costs what its measured p90 cost
needs at TARGET_MARGIN (credits_for_cost), the Builder pack goes, Starter
stays, and the monthly plan becomes Basic / Pro / Max. Everything above is
the catalog until the server has switched (credits_v2_live) — see the
section at the end of this file and backend/credits_v2.py.
"""

import json
import os
from datetime import datetime, timezone
from math import ceil, floor
from pathlib import Path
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
    if credits_v2_live():
        return None, {}   # credits v2 has one price per pack and no promo bonus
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
    # Credits v2 has no launch price (its packs are priced by v2_pack).
    return not credits_v2_live() and _now(now) < LAUNCH_PROMO_ENDS_AT


def packs_on_sale() -> dict:
    """The one-time packs checkout sells right now, by key: CREDIT_PACKS, or
    under credits v2 its packs in the same shape (`credits`, `regular_cents`,
    `launch_cents`, `label`) — Starter alone, the Builder pack is gone."""
    if not credits_v2_live():
        return CREDIT_PACKS
    return {key: {"credits": v2_pack(key)["credits"], "regular_cents": cfg["price_cents"],
                  "launch_cents": cfg["price_cents"], "label": f"{cfg['label']} — {v2_pack(key)['credits']} credits"}
            for key, cfg in CREDITS_V2_PACKS.items()}


def current_price_cents(pack_key: str, now: Optional[datetime] = None) -> int:
    p = packs_on_sale()[pack_key]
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
    """A plan size the slider offers: min..max, on the step grid. Under
    credits v2: the credits of Basic, Pro or Max."""
    if credits_v2_live():
        return (isinstance(credits, int) and not isinstance(credits, bool)
                and any(p["credits"] == credits for p in v2_plans()))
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
    place a subscription price is computed. Under credits v2: the price of the
    plan with that many credits."""
    if credits_v2_live():
        for p in v2_plans():
            if p["credits"] == credits:
                return p["amount_cents"]
        raise ValueError(f"{credits!r} credits a month is not a plan")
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
    server will charge right now; the launch fields go null once the promo ends.
    Once the server has switched to credits v2 it is v2_catalog instead; while
    the switch is only scheduled this catalog carries a `credits_v2` block
    with its start, and with the flag off nothing about it at all."""
    now = _now(now)
    if credits_v2_live():
        return v2_catalog(now)
    return {**_v1_catalog(now), **({"credits_v2": credits_v2_block(now)} if credits_v2_enabled() else {})}


def _v1_catalog(now: datetime) -> dict:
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


# ─── Credits v2: usage-based credits (from 1 January 2027) ────────────────────
#
# Until the switch one credit is one Standard build and every other action a
# fixed multiple of it. From the switch a credit is a small unit of real cost:
#
#   CREDIT_VALUE_EUR   what one credit is worth (what it nets at the target
#                      margin's price) — default €0.05;
#   TARGET_MARGIN      the share of that price that is not API cost — default
#                      0.5, so one credit pays for credit_cost_eur() = €0.025
#                      of Anthropic spend;
#   VAT_RATE           the VAT in the prices charged, as a rate on the net
#                      price (0.20 = Bulgaria's 20%) — default 0 (no VAT).
#
# An action costs credits_for_cost(its cost): ceil(cost_p90 / CREDIT_VALUE_EUR
# / (1 − TARGET_MARGIN)), where cost_p90 comes from the measured cost basis
# (data/credits_v2_basis.json, written by tools/credits_v2_basis.py from the
# production report; cost_basis_v2.py is the math). Actions whose cost depends
# on what is sent (CREDITS_V2_METERED: a fix, a conversion, a build in parts)
# are quoted from the size of the input and then charged what the run really
# cost, never more than the quote (metered_charge). A run that delivers
# nothing costs 0 credits, as before.
#
# On sale: one one-time pack (CREDITS_V2_PACKS, never expires) and three
# monthly plans (CREDITS_V2_PLANS). Their credits are worked out from the
# price: what is left of it after VAT and Stripe's fee (net_cents), divided by
# what a credit costs to serve at the item's own margin (credits_for_price) —
# a bigger plan runs at a lower margin, which is its volume discount. Unused
# plan credits roll over once, at most one month's amount
# (CREDITS_V2_ROLLOVER_PCT). Monthly credits are spent before pack credits
# (main._reserve_credits, unchanged).
#
# The flag, like CHRISTMAS_*: CREDITS_V2_ENABLED (off by default — off, this
# whole section changes nothing) and one start, 1 January 2027 00:00
# Europe/Sofia, the same moment the Christmas bonus ends. CREDITS_V2_STARTS_AT
# in the environment overrides it (a naive value is read in Europe/Sofia).
# The server does not switch on the clock alone: at the first moment the
# window is open it converts every balance (credits_v2.ensure — 1 old credit
# becomes the credits of one Standard build, in one transaction with its own
# idempotency row) and only then sets credits_v2_live(), which is what every
# price here and in credits_v2.py reads. So prices and balances change
# together, and once balances are converted the server stays on v2 even if
# the flag is turned off again (they cannot be converted back).

def _knob(name: str, default: float, lo: float, hi: float) -> float:
    """A pricing knob from the environment: a number in (lo, hi) — or [0, hi)
    when lo is 0 — else the default (a typo must not move a price)."""
    try:
        value = float(os.getenv(name) or default)
    except ValueError:
        return default
    ok = (lo < value < hi) or (lo == 0 and value == 0)
    return value if ok else default


CREDIT_VALUE_EUR: float = _knob("CREDIT_VALUE_EUR", 0.05, 0.001, 10)
TARGET_MARGIN: float = _knob("TARGET_MARGIN", 0.5, 0.01, 0.99)
VAT_RATE: float = _knob("VAT_RATE", 0.0, 0, 1)

_DEFAULT_CREDITS_V2_START = "2027-01-01T00:00:00+02:00"
CREDITS_V2_STARTS_AT: datetime = _parse_iso(os.getenv("CREDITS_V2_STARTS_AT") or _DEFAULT_CREDITS_V2_START, SOFIA)
# Monthly plans from before the switch (a size of the old slider) keep their
# price, their credits — converted like every balance — and their 50%
# carry-over until this moment: the end of 31 March 2027 in Sofia, written as
# the first moment after it. From then tools/move_subscribers_v2.py moves each
# to the v2 plan nearest its price, at its next renewal.
_DEFAULT_LEGACY_PLANS_UNTIL = "2027-04-01T00:00:00+03:00"
CREDITS_V2_LEGACY_PLANS_UNTIL: datetime = _parse_iso(
    os.getenv("CREDITS_V2_LEGACY_PLANS_UNTIL") or _DEFAULT_LEGACY_PLANS_UNTIL, SOFIA)
# What happens then to a plan that costs less than Basic, the cheapest v2
# plan: "cancel" (it ends at its period end — a price never goes up without
# the subscriber's own choice) or "basic" (moved up to Basic — only with their
# agreement to the new price). The Account page says the same.
CREDITS_V2_LEGACY_BELOW_BASIC = "cancel"

# One-time packs under v2. `margin` None = TARGET_MARGIN.
CREDITS_V2_PACKS: dict = {
    "starter": {"price_cents": 499, "margin": None, "label": "Starter"},
}
# Monthly plans under v2, smallest first. Prices end in .99; `margin` is the
# plan's own (a lower one buys more credits per euro).
CREDITS_V2_PLANS: dict = {
    "basic": {"price_cents": 999,  "margin": 0.50, "label": "Basic"},
    "pro":   {"price_cents": 2499, "margin": 0.45, "label": "Pro"},
    "max":   {"price_cents": 4999, "margin": 0.40, "label": "Max"},
}
# Credits on sale are rounded DOWN to a multiple of this (a rounder number,
# and never more credits than the price pays for).
CREDITS_V2_CREDIT_STEP = 10
# Unused plan credits roll over once, at most this share of one month's amount.
CREDITS_V2_ROLLOVER_PCT = 100
# No item on sale may run below this margin over a credit's p90 cost
# (tests/test_credits_v2.py): a typo in a plan's margin fails the tests.
CREDITS_V2_MIN_MARGIN = 0.25

# Actions charged by real usage, capped at the quote shown before the run.
# Every other action is charged its quote.
CREDITS_V2_METERED = ("fix", "convert", "parts")
# What a v2 action is called on the site and in the admin panel.
CREDITS_V2_LABELS: dict = {
    "build": "Build or update", "screenshot": "Screenshot → script", "parts": "Large build, written in parts",
    "fix": "Fix my script", "convert": "Framework Converter", "ui_edit": "Design mode: element edit",
    "ui_redesign": "Design mode: new design", "handling": "Handling Tuner", "plan": "Plan",
}

_V2_LIVE = False


def credits_v2_enabled() -> bool:
    """The CREDITS_V2_ENABLED flag, read on every call like the promos'."""
    return (os.getenv("CREDITS_V2_ENABLED") or "").strip().lower() in ("1", "true", "yes")


def credits_v2_window_open(now: Optional[datetime] = None) -> bool:
    """The flag is on and the start has passed: the server may switch."""
    return credits_v2_enabled() and _now(now) >= CREDITS_V2_STARTS_AT


def credits_v2_live() -> bool:
    """Whether this server HAS switched: its balances are converted and every
    price is a v2 price. Set by credits_v2.ensure, never by the clock alone."""
    return _V2_LIVE


def set_credits_v2_live(value: bool) -> None:
    """credits_v2.ensure's latch (and the tests' reset)."""
    global _V2_LIVE
    _V2_LIVE = bool(value)


def credits_v2_status(now: Optional[datetime] = None) -> str:
    """'live' (switched), 'scheduled' (the flag is on, the switch has not
    happened) or 'off'."""
    if credits_v2_live():
        return "live"
    return "scheduled" if credits_v2_enabled() else "off"


def credits_v2_block(now: Optional[datetime] = None) -> dict:
    return {
        "status": credits_v2_status(now),
        "live": credits_v2_live(),
        "starts_at": CREDITS_V2_STARTS_AT.isoformat().replace("+00:00", "Z"),
    }


# ── The formula ──

def credit_cost_eur() -> float:
    """The API cost one credit pays for at the target margin."""
    return CREDIT_VALUE_EUR * (1 - TARGET_MARGIN)


def credits_for_cost(cost_eur: float) -> int:
    """Credits an action whose cost is `cost_eur` costs: ceil(cost /
    CREDIT_VALUE_EUR / (1 − TARGET_MARGIN)), at least 1. The rounding to six
    places keeps a float's last digit from adding a credit (0.2 / 0.025 is
    8.000000000000002)."""
    return max(1, ceil(round(max(0.0, cost_eur) / CREDIT_VALUE_EUR / (1 - TARGET_MARGIN), 6)))


def metered_charge(quote: int, cost_eur: float, minimum: int = 1, load: Optional[float] = None) -> int:
    """What a metered run is charged: the credits its real cost needs — with
    the failed runs' share on top (`load`, v2_metered_load() when None: a
    failed run is charged nothing, so the delivered ones carry it) — at least
    `minimum` (and 1), NEVER more than the quote the user was shown."""
    load = v2_metered_load() if load is None else load
    return max(1, min(quote, max(minimum, credits_for_cost(cost_eur * (1 + load)))))


def net_cents(price_cents: int, vat_rate: Optional[float] = None) -> float:
    """What a payment of `price_cents` leaves: the price without its VAT
    (price / (1 + VAT_RATE) — the rate is on the net price) minus Stripe's fee,
    which is taken on everything charged."""
    vat = VAT_RATE if vat_rate is None else vat_rate
    return price_cents / (1 + vat) - (price_cents * STRIPE_FEE_PCT + STRIPE_FEE_FIXED_CENTS)


def credits_for_price(price_cents: int, margin: Optional[float] = None, vat_rate: Optional[float] = None) -> int:
    """Credits a pack or plan sold for `price_cents` carries: its net revenue
    over what a credit costs to serve at `margin` (TARGET_MARGIN when None) —
    credit_cost_eur() / (1 − margin) — rounded down to CREDITS_V2_CREDIT_STEP."""
    m = TARGET_MARGIN if margin is None else margin
    per_credit_cents = credit_cost_eur() / (1 - m) * 100
    credits = floor(round(net_cents(price_cents, vat_rate) / per_credit_cents, 6))
    return max(0, credits // CREDITS_V2_CREDIT_STEP * CREDITS_V2_CREDIT_STEP)


def v2_pack(key: str, vat_rate: Optional[float] = None) -> dict:
    cfg = CREDITS_V2_PACKS[key]
    return {"key": key, "label": cfg["label"], "amount_cents": cfg["price_cents"], "currency": CURRENCY,
            "credits": credits_for_price(cfg["price_cents"], cfg["margin"], vat_rate)}


def v2_plans(vat_rate: Optional[float] = None) -> "list[dict]":
    """Basic, Pro and Max as checkout sells them: credits a month for the
    price, and the most that rolls over."""
    out = []
    for key, cfg in CREDITS_V2_PLANS.items():
        credits = credits_for_price(cfg["price_cents"], cfg["margin"], vat_rate)
        out.append({"key": key, "label": cfg["label"], "amount_cents": cfg["price_cents"], "currency": CURRENCY,
                    "credits": credits, "rollover_cap": credits * CREDITS_V2_ROLLOVER_PCT // 100})
    return out


def v2_plan_for_legacy(amount_cents: int, below_basic: Optional[str] = None) -> Optional[dict]:
    """Where a plan from before the switch goes after
    CREDITS_V2_LEGACY_PLANS_UNTIL: the biggest v2 plan that costs no more than
    it does now. A plan cheaper than Basic has none — None (it ends at its
    period end) unless `below_basic` (default CREDITS_V2_LEGACY_BELOW_BASIC)
    is "basic"."""
    plans = v2_plans()
    fits = [p for p in plans if p["amount_cents"] <= (amount_cents or 0)]
    if fits:
        return max(fits, key=lambda p: p["amount_cents"])
    return plans[0] if (below_basic or CREDITS_V2_LEGACY_BELOW_BASIC) == "basic" else None


def v2_plan_key(credits: int, amount_cents: int) -> Optional[str]:
    """The v2 plan sold as [credits, amount], or None (a plan from before)."""
    for p in v2_plans():
        if p["credits"] == credits and p["amount_cents"] == amount_cents:
            return p["key"]
    return None


def net_per_credit_v2(price_cents: int, credits: int, vat_rate: Optional[float] = None) -> float:
    """EUR one credit of a v2 pack or plan nets after VAT and Stripe's fee."""
    return net_cents(price_cents, vat_rate) / credits / 100 if credits else 0.0


def v2_floor_per_credit(vat_rate: Optional[float] = None) -> float:
    """EUR the cheapest credit on sale under v2 nets (the biggest plan's): what
    a credit's real cost must stay under — v2's COST_FLOOR_PER_CREDIT."""
    items = [v2_pack(k, vat_rate) for k in CREDITS_V2_PACKS] + v2_plans(vat_rate)
    return min(net_per_credit_v2(i["amount_cents"], i["credits"], vat_rate) for i in items if i["credits"])


# ── The cost basis ──

_BASIS_PATH = Path(__file__).resolve().parent / "data" / "credits_v2_basis.json"


def load_cost_basis(path: Optional[Path] = None) -> dict:
    """data/credits_v2_basis.json: {"measured": bool, "source": str,
    "actions": {key: {"cost_p90_eur": float, ...}}}. `measured` is False for
    the provisional file this branch ships (modelled costs, no production
    data) and True once tools/credits_v2_basis.py --write applied the
    production report. A missing or unreadable file is an empty, unmeasured
    basis — and then the server never switches (credits_v2_ready)."""
    try:
        data = json.loads((path or _BASIS_PATH).read_text())
        actions = {k: v for k, v in (data.get("actions") or {}).items()
                   if isinstance(v, dict) and isinstance(v.get("cost_p90_eur"), (int, float))
                   and v["cost_p90_eur"] > 0}
        return {**data, "measured": data.get("measured") is True, "actions": actions}
    except (OSError, ValueError, AttributeError):
        return {"measured": False, "source": "missing", "actions": {}}


CREDITS_V2_BASIS: dict = load_cost_basis()

# Every action the server prices; the basis must carry each one's p90 cost.
CREDITS_V2_ACTION_KEYS = (
    "build:standard", "build:advanced", "build:pro",
    "screenshot:standard", "screenshot:advanced", "screenshot:pro",
    "ui_edit", "ui_redesign", "handling",
)


def credits_v2_ready() -> "tuple[bool, str]":
    """Whether the switch may happen, and why not: the basis must be the
    measured one and price every action. CREDITS_V2_ALLOW_PROVISIONAL=1 lets a
    development server switch on the provisional figures."""
    missing = [k for k in CREDITS_V2_ACTION_KEYS if k not in CREDITS_V2_BASIS["actions"]]
    if missing:
        return False, f"the cost basis has no figure for: {', '.join(missing)}"
    if not CREDITS_V2_BASIS["measured"] and (os.getenv("CREDITS_V2_ALLOW_PROVISIONAL") or "").strip() != "1":
        return False, ("the cost basis is provisional — run tools/credits_v2_basis.py on production and apply it "
                       "(docs/pricing/credits-v2-rollout.md)")
    return True, ""


# The failed-run share of a metered charge when the basis file carries none.
CREDITS_V2_DEFAULT_METERED_LOAD = 0.10


def v2_metered_load() -> float:
    """The basis's `metered_load` (cost_basis_v2.metered_load: what failed
    metered runs cost over what delivered ones did), within 0..1."""
    value = CREDITS_V2_BASIS.get("metered_load")
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 1:
        return CREDITS_V2_DEFAULT_METERED_LOAD
    return float(value)


def v2_cost_p90_eur(action: str) -> float:
    """The p90 cost (EUR) the basis has for `action`. KeyError when it has none."""
    return float(CREDITS_V2_BASIS["actions"][action]["cost_p90_eur"])


def v2_action_credits(action: str) -> int:
    """What a flat-priced v2 action costs, from its p90 cost."""
    return credits_for_cost(v2_cost_p90_eur(action))


def v2_standard_build_credits() -> int:
    """The credits of one Standard build at the new rate: what 1 old credit is
    converted into, the signup bonus, and the unit of every old price."""
    return v2_action_credits("build:standard")


def v2_catalog(now: Optional[datetime] = None) -> dict:
    """GET /credits/packs once the server has switched: the Starter pack, the
    three plans and the credit's value. main adds `actions` (what common
    actions cost — it knows the size brackets) and `tiers`."""
    now = _now(now)
    return {
        "credits_v2": credits_v2_block(now),
        "currency": CURRENCY,
        "credit_value_cents": round(CREDIT_VALUE_EUR * 100, 4),
        "packs": [v2_pack(key) for key in CREDITS_V2_PACKS],
        "plans": v2_plans(),
        "rollover_pct": CREDITS_V2_ROLLOVER_PCT,
        "signup_credits": v2_standard_build_credits(),
        "server_now": now.isoformat().replace("+00:00", "Z"),
    }
