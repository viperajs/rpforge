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

2027 prices (PRICES_2027*): from 1 January 2027 00:00 Europe/Sofia the packs
and the monthly plan are priced by a formula from the measured cost of a
credit (docs/pricing/2027-cost-basis.md) and a target margin per product —
only while PRICES_2027_ENABLED is set. Until then, and with the flag off,
every price here is exactly what it was.
"""

import os
from datetime import datetime, timezone
from decimal import ROUND_CEILING, Decimal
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
    return black_friday_status(now) == "live" and not promo_active(now) and not prices_2027_active(now)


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
    the window open, no launch prices, no Black Friday bonus instead and
    never at the 2027 prices — the bonus was sized against 2026's, and the
    window ends where they start (were CHRISTMAS_ENDS_AT moved into January,
    the new prices would still come without it)."""
    return (christmas_status(now) == "live" and not promo_active(now) and not black_friday_active(now)
            and not prices_2027_active(now))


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


def _aware(dt: datetime) -> datetime:
    """A database datetime (naive UTC) as an aware one."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def promo_active(now: Optional[datetime] = None) -> bool:
    return _now(now) < LAUNCH_PROMO_ENDS_AT


# ─── 2027 prices ──────────────────────────────────────────────────────────────
# From 1 January 2027 00:00 in Bulgaria the packs and the monthly plan are
# priced from what a credit really costs, not from a guessed floor. Nothing
# here is a price: PRICES_2027 holds the measured cost of one charged credit
# and the target gross margin per product, and the prices are computed —
#
#   price = ((credits × cost_p90) / (1 − margin) / (1 − VAT_RATE) + €0.25) / (1 − 0.014)
#
# — a pack rounded UP to the next x.99, a plan band rounded UP to the next
# whole cent a credit at the band's smallest size (where Stripe's fixed €0.25
# weighs most). No product is ever priced below what it costs today: the
# change is a raise, so where the formula asks for less, today's price stays
# (prices_2027_table says where). Credit counts are not a knob.
#
# `cost_avg` / `cost_p90`: EUR per charged credit on Standard — the tier a
# credit is defined by (1 credit = 1 Standard build) — with failed runs and
# free plans paid for, measured over 30 days by tools/cost_basis_report.py
# (docs/pricing/2027-cost-basis.md; cost_basis.measure). `pro_generation_*`:
# the same for one delivered RPForge 2.0 build, which pro_build_2027 judges
# against the credits it charges. None until measured: without a cost basis
# there are no 2027 prices and the flag turns nothing on.
#
# VAT_RATE is VAT as a share of the price the customer pays, as the formula
# takes it (default 0: not VAT-registered; 0.20 once registered — slightly
# more than the 20/120 a VAT-inclusive Bulgarian price really carries, so it
# errs toward the higher price).
#
# Runs only while PRICES_2027_ENABLED is 1/true/yes — off by default, the
# owner approves the numbers first — and from PRICES_2027_STARTS_AT on the
# server's clock (a fixed literal, the moment the Christmas bonus ends; a
# naive override is read in Europe/Sofia). There is no end.
#
# What it never touches: credits already bought (a balance is credits, not
# euros); a checkout opened before the switch (Purchase.amount is the locked
# price, paid whenever); and — until PRICES_2027_GRACE_ENDS_AT, the end of
# 31 March 2027 in Bulgaria — a subscription that started before the switch,
# which keeps its 2026 rate, also when its size changes (kept_2026_rate).
# After that date a size change is priced on the 2027 grid; the renewals
# themselves go on billing what Stripe holds until the owner moves them, by
# hand, after the notice email has gone out (docs/pricing/2027-prices.md) —
# nothing here changes what an existing subscriber is charged.
PRICES_2027: dict = {
    # Which of the report's two measurements the figures below are: every
    # account ("all_accounts", what /admin/costs shows) or customers only.
    "measurement": "all_accounts",
    "cost_avg": None,
    "cost_p90": None,
    "pro_generation_avg": None,
    "pro_generation_p90": None,
    "margins": {"starter": 0.50, "builder": 0.40, "subscription": 0.35},
    # The first size of each rate band of the monthly plan (20–40, 50–140,
    # 150–290, 300–500 credits a month).
    "subscription_bands": (20, 50, 150, 300),
}
_DEFAULT_PRICES_2027_START = "2027-01-01T00:00:00+02:00"
# The end of 31 March 2027 in Bulgaria — summer time by then (UTC+3 since
# 28 March), unlike the start's +02:00.
_DEFAULT_PRICES_2027_GRACE_END = "2027-04-01T00:00:00+03:00"
# How long before a running plan's price changes its subscriber must have
# been told (tools/move_subscribers_2027.py refuses a shorter notice). The
# Terms promise the notice, not a number of days; 30 is a full billing month.
PRICES_2027_NOTICE_DAYS = 30

PRICES_2027_STARTS_AT: datetime = _parse_iso(os.getenv("PRICES_2027_STARTS_AT") or _DEFAULT_PRICES_2027_START, SOFIA)
PRICES_2027_GRACE_ENDS_AT: datetime = _parse_iso(
    os.getenv("PRICES_2027_GRACE_ENDS_AT") or _DEFAULT_PRICES_2027_GRACE_END, SOFIA)


def _vat_rate(raw: Optional[str]) -> float:
    """VAT_RATE from the environment: a share of the price, 0 ≤ rate < 1. A
    value that is not one stops the server — a mistyped rate must never
    quietly become a price."""
    if raw is None or not raw.strip():
        return 0.0
    try:
        rate = float(raw)
    except ValueError:
        rate = -1.0
    if not 0 <= rate < 1:
        raise ValueError(f"VAT_RATE must be a share of the price between 0 and 1 (0.20 for 20%), not {raw!r}")
    return rate


VAT_RATE: float = _vat_rate(os.getenv("VAT_RATE"))


def prices_2027_enabled() -> bool:
    """The PRICES_2027_ENABLED flag, read on every call like the promos'."""
    return (os.getenv("PRICES_2027_ENABLED") or "").strip().lower() in ("1", "true", "yes")


def prices_2027_ready() -> bool:
    """Whether the cost basis is filled in — without it no price can be computed."""
    return all(isinstance(PRICES_2027.get(k), (int, float)) and not isinstance(PRICES_2027.get(k), bool)
               and PRICES_2027[k] > 0 for k in ("cost_avg", "cost_p90"))


def prices_2027_status(now: Optional[datetime] = None) -> str:
    """'off' (the flag is not set, or there is no cost basis to price from),
    'scheduled' (before the window) or 'live' — on the server's clock only."""
    if not prices_2027_enabled() or not prices_2027_ready():
        return "off"
    return "live" if _now(now) >= PRICES_2027_STARTS_AT else "scheduled"


def prices_2027_active(now: Optional[datetime] = None) -> bool:
    """Whether a pack or a new plan bought at `now` is charged its 2027 price."""
    return prices_2027_status(now) == "live"


def _d(value) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _vat(vat_rate: Optional[float]) -> float:
    return VAT_RATE if vat_rate is None else vat_rate


def formula_price_cents(credits: int, cost_per_credit: float, margin: float, vat_rate: float = 0.0) -> Decimal:
    """The 2027 formula, unrounded, in cents: what `credits` sell for so that
    `margin` of what is left after VAT and Stripe's 1.4% + €0.25 stays over
    their cost."""
    eur = ((_d(credits) * _d(cost_per_credit)) / (1 - _d(margin)) / (1 - _d(vat_rate))
           + _d(STRIPE_FEE_FIXED_CENTS) / 100) / (1 - _d(STRIPE_FEE_PCT))
    return eur * 100


def round_up_to_99(cents) -> int:
    """Up to the next price that ends in .99 (499 stays 499, 500 becomes 599)."""
    whole = int(_d(cents).to_integral_value(rounding=ROUND_CEILING))
    return -(-(whole + 1) // 100) * 100 - 1


def _rate_at(rates, credits: int) -> int:
    """Cents per credit for `credits` a month on a rate grid: its last band reached."""
    rate = None
    for start, cents in rates:
        if credits >= start:
            rate = cents
    return rate


def pack_formula_cents(pack_key: str, vat_rate: Optional[float] = None) -> int:
    """What the formula asks for a pack, rounded up to x.99 — before the
    never-below-today rule (pack_price_2027_cents)."""
    pack = CREDIT_PACKS[pack_key]
    return round_up_to_99(formula_price_cents(
        pack["credits"], PRICES_2027["cost_p90"], PRICES_2027["margins"][pack_key], _vat(vat_rate)))


def pack_price_2027_cents(pack_key: str, vat_rate: Optional[float] = None) -> int:
    """A pack's 2027 price: the formula's, never below today's regular price."""
    return max(pack_formula_cents(pack_key, vat_rate), CREDIT_PACKS[pack_key]["regular_cents"])


def subscription_formula_rates(vat_rate: Optional[float] = None) -> "tuple[tuple[int, int], ...]":
    """What the formula asks per credit in each band of the monthly plan,
    rounded up to a whole cent at the band's first (smallest) size."""
    margin = PRICES_2027["margins"]["subscription"]
    rates = []
    for start in PRICES_2027["subscription_bands"]:
        per_credit = formula_price_cents(start, PRICES_2027["cost_p90"], margin, _vat(vat_rate)) / start
        rates.append((start, int(per_credit.to_integral_value(rounding=ROUND_CEILING))))
    return tuple(rates)


def subscription_rates_2027(vat_rate: Optional[float] = None) -> "tuple[tuple[int, int], ...]":
    """The monthly plan's 2027 rate grid: the formula's rate per band, never
    below what that band costs today."""
    return tuple((start, max(cents, _rate_at(SUBSCRIPTION_PLAN["rates"], start)))
                 for start, cents in subscription_formula_rates(vat_rate))


def kept_2026_rate(started_at: Optional[datetime], now: Optional[datetime] = None) -> bool:
    """Whether a subscription that started at `started_at` is still priced on
    the 2026 grid at `now`: it started before the 2027 prices and the grace
    (PRICES_2027_GRACE_ENDS_AT, the end of 31 March 2027) is not over."""
    if started_at is None:
        return False
    return _aware(started_at) < PRICES_2027_STARTS_AT and _now(now) < PRICES_2027_GRACE_ENDS_AT


def subscription_rates(now: Optional[datetime] = None,
                       started_at: Optional[datetime] = None) -> "tuple[tuple[int, int], ...]":
    """The rate grid a plan is priced on at `now`: 2026's until the 2027
    prices are live, and after that still for a subscription that started
    before them, until the grace ends."""
    if prices_2027_active(now) and not kept_2026_rate(started_at, now):
        return subscription_rates_2027()
    return SUBSCRIPTION_PLAN["rates"]


def regular_price_cents(pack_key: str, now: Optional[datetime] = None) -> int:
    """A pack's list price at `now`: the 2027 price once it is live."""
    if prices_2027_active(now):
        return pack_price_2027_cents(pack_key)
    return CREDIT_PACKS[pack_key]["regular_cents"]


def launch_prices_on(now: Optional[datetime] = None) -> bool:
    """Whether the launch (sale) prices are what checkout charges: before
    LAUNCH_PROMO_ENDS_AT and never once the 2027 prices are live — a sale
    price from 2026 would sit under the cost the new prices are set from."""
    return promo_active(now) and not prices_2027_active(now)


def current_price_cents(pack_key: str, now: Optional[datetime] = None) -> int:
    p = CREDIT_PACKS[pack_key]
    if prices_2027_active(now):
        return pack_price_2027_cents(pack_key)
    return p["launch_cents"] if promo_active(now) else p["regular_cents"]


def discount_pct(pack_key: str) -> int:
    """Launch discount vs regular, rounded to a whole percent (30 / 20)."""
    p = CREDIT_PACKS[pack_key]
    return round((p["regular_cents"] - p["launch_cents"]) * 100 / p["regular_cents"])


def net_per_credit_eur(amount_cents: int, credits: int, vat_rate: float = 0.0) -> float:
    """What one credit actually brings in after Stripe's percentage + fixed fee
    and — with a `vat_rate` — after VAT, taken as the 2027 formula takes it: a
    share of what is left of the price once Stripe is paid."""
    net_cents = (amount_cents * (1 - STRIPE_FEE_PCT) - STRIPE_FEE_FIXED_CENTS) * (1 - vat_rate)
    return net_cents / credits / 100


def valid_subscription_credits(credits) -> bool:
    """A plan size the slider offers: min..max, on the step grid."""
    plan = SUBSCRIPTION_PLAN
    return (isinstance(credits, int) and not isinstance(credits, bool)
            and plan["min_credits"] <= credits <= plan["max_credits"]
            and (credits - plan["min_credits"]) % plan["step"] == 0)


def subscription_rate_cents(credits: int, now: Optional[datetime] = None,
                            started_at: Optional[datetime] = None) -> int:
    """Cents per credit for a plan of `credits` a month at `now` — for a
    subscription that already runs, pass when it started (subscription_rates).
    ValueError off the grid."""
    if not valid_subscription_credits(credits):
        raise ValueError(f"{credits!r} credits a month is not a plan size")
    return _rate_at(subscription_rates(now, started_at), credits)


def subscription_price_cents(credits: int, now: Optional[datetime] = None,
                             started_at: Optional[datetime] = None) -> int:
    """The monthly price of a plan of `credits` a month, in cents — the only
    place a subscription price is computed."""
    return credits * subscription_rate_cents(credits, now, started_at)


def subscription_options(now: Optional[datetime] = None, started_at: Optional[datetime] = None) -> "list[dict]":
    plan = SUBSCRIPTION_PLAN
    rates = subscription_rates(now, started_at)
    return [
        {"credits": c, "amount_cents": c * _rate_at(rates, c), "cents_per_credit": _rate_at(rates, c)}
        for c in range(plan["min_credits"], plan["max_credits"] + 1, plan["step"])
    ]


def subscription_catalog(now: Optional[datetime] = None) -> dict:
    plan = SUBSCRIPTION_PLAN
    return {
        "min_credits": plan["min_credits"],
        "max_credits": plan["max_credits"],
        "step": plan["step"],
        "carry_over_pct": plan["carry_over_pct"],
        "currency": CURRENCY,
        "options": subscription_options(now),
    }


def prices_2027_catalog(now: Optional[datetime] = None) -> dict:
    """The public block of GET /credits/packs: whether the 2027 prices are
    on, since when, and whether they raise anything on sale (`rises` — false
    with the flag off, and when the formula keeps every price where it is, so
    no page announces a rise that is none). The prices themselves are the
    catalog's own amount_cents — never an old price beside a new one."""
    now = _now(now)
    status = prices_2027_status(now)
    return {
        "status": status,
        "active": status == "live",
        "starts_at": PRICES_2027_STARTS_AT.isoformat().replace("+00:00", "Z"),
        "rises": status != "off" and any(row["raised"] for row in prices_2027_table()),
    }


def _margin(net_per_credit: float, cost_per_credit: float) -> Optional[float]:
    """The share of what a credit nets that is left over its cost."""
    return None if net_per_credit <= 0 else 1 - cost_per_credit / net_per_credit


def _price_row(product: str, label: str, credits: int, old_cents: int, new_cents: int, formula_cents: int,
               vat_rate: float) -> dict:
    avg, p90 = PRICES_2027["cost_avg"], PRICES_2027["cost_p90"]
    old_net = net_per_credit_eur(old_cents, credits, vat_rate)
    new_net = net_per_credit_eur(new_cents, credits, vat_rate)
    return {
        "product": product, "label": label, "credits": credits,
        "old_cents": old_cents, "new_cents": new_cents, "formula_cents": formula_cents,
        # False where the formula asked for less than today's price and today's stays.
        "raised": new_cents > old_cents,
        "old_net_per_credit_eur": old_net, "net_per_credit_eur": new_net,
        "old_margin_avg": _margin(old_net, avg), "old_margin_p90": _margin(old_net, p90),
        "margin_avg": _margin(new_net, avg), "margin_p90": _margin(new_net, p90),
    }


def prices_2027_table(vat_rate: Optional[float] = None) -> "list[dict]":
    """Old price → 2027 price for every product, with what a credit nets after
    Stripe and VAT and the margin that leaves at the average and the p90 cost
    of a credit. A plan band is judged at its first size, where it nets least.
    Needs the cost basis (prices_2027_ready)."""
    vat = _vat(vat_rate)
    rows = []
    for key, pack in CREDIT_PACKS.items():
        rows.append(_price_row(key, pack["label"], pack["credits"], pack["regular_cents"],
                               pack_price_2027_cents(key, vat), pack_formula_cents(key, vat), vat))
    bands = PRICES_2027["subscription_bands"]
    formula = dict(subscription_formula_rates(vat))
    for i, (start, cents) in enumerate(subscription_rates_2027(vat)):
        last = (bands[i + 1] - SUBSCRIPTION_PLAN["step"]) if i + 1 < len(bands) else SUBSCRIPTION_PLAN["max_credits"]
        old_rate = _rate_at(SUBSCRIPTION_PLAN["rates"], start)
        row = _price_row("subscription", f"Monthly — {start}–{last} credits", start, start * old_rate,
                         start * cents, start * formula[start], vat)
        row.update(band=[start, last], old_rate_cents=old_rate, new_rate_cents=cents, formula_rate_cents=formula[start])
        rows.append(row)
    return rows


def lowest_net_per_credit_2027(vat_rate: Optional[float] = None) -> float:
    """The least one credit nets at the 2027 prices, after Stripe and VAT:
    over both packs and every size of the monthly plan."""
    vat = _vat(vat_rate)
    plan = SUBSCRIPTION_PLAN
    rates = subscription_rates_2027(vat)
    nets = [net_per_credit_eur(pack_price_2027_cents(k, vat), p["credits"], vat) for k, p in CREDIT_PACKS.items()]
    nets += [net_per_credit_eur(c * _rate_at(rates, c), c, vat)
             for c in range(plan["min_credits"], plan["max_credits"] + 1, plan["step"])]
    return min(nets)


def pro_build_2027(credits_per_build: int, vat_rate: Optional[float] = None) -> Optional[dict]:
    """Whether an RPForge 2.0 build pays for itself at the 2027 prices: what
    its credits net at the cheapest credit on sale against what one delivered
    build costs (average and p90, failed runs and plans paid for).
    `credits_to_break_even` is what a build would have to charge to cover a
    p90 build, `credits_for_margin` to leave the monthly plan's target margin
    over it (the cheapest credit is a plan's). None until the 2.0 cost is
    measured."""
    avg, p90 = PRICES_2027.get("pro_generation_avg"), PRICES_2027.get("pro_generation_p90")
    if not prices_2027_ready() or not avg or not p90:
        return None
    net = lowest_net_per_credit_2027(vat_rate)
    revenue = credits_per_build * net
    margin = PRICES_2027["margins"]["subscription"]

    def credits_for(cost) -> int:
        return max(1, int((_d(cost) / _d(net)).to_integral_value(rounding=ROUND_CEILING)))

    return {
        "credits": credits_per_build,
        "lowest_net_per_credit_eur": net,
        "revenue_eur": revenue,
        "cost_avg_eur": avg, "cost_p90_eur": p90,
        "margin_avg": _margin(revenue, avg), "margin_p90": _margin(revenue, p90),
        "profitable_at_avg": revenue >= avg, "profitable_at_p90": revenue >= p90,
        "credits_to_break_even": credits_for(p90),
        "target_margin": margin,
        "credits_for_margin": credits_for(_d(p90) / (1 - _d(margin))),
    }


def catalog(now: Optional[datetime] = None) -> dict:
    """Public catalog for GET /credits/packs. `amount_cents` is the price the
    server will charge right now; the launch fields go null once the promo ends.
    Once the 2027 prices are live `regular_cents` is the 2027 price too: the
    catalog never carries a 2026 price beside a 2027 one."""
    now = _now(now)
    active = launch_prices_on(now)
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
            "regular_cents": regular_price_cents(key, now),
            "launch_cents":  p["launch_cents"] if active else None,
            "discount_pct":  discount_pct(key) if active else None,
            "label":         p["label"],
            "currency":      CURRENCY,
        }
        for key, p in CREDIT_PACKS.items()
    }
    return {
        **packs,
        "subscription": subscription_catalog(now),
        "promo": {
            "active": active,
            "ends_at": LAUNCH_PROMO_ENDS_AT.isoformat().replace("+00:00", "Z"),
            "server_now": now.isoformat().replace("+00:00", "Z"),
        },
        "black_friday": black_friday_catalog(now),
        "christmas": christmas_catalog(now),
        "prices_2027": prices_2027_catalog(now),
    }
