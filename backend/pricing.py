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

Price tables (PRICE_TABLES): the prices above are the first of a list of
tables, each in force from its own `valid_from` — a moment on the Sofia clock.
The server charges the table with the latest `valid_from` that has come
(price_table), decided on every request, so a new table takes over by itself
at its moment: no flag, no deploy, no restart. What is already agreed keeps
its price: a checkout or a crypto order opened before the switch, and a
running subscription (docs/pricing/price-tables.md).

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

Credits v2 (CREDITS_V2_*, from 1 January 2027): usage-based credits. One
credit is worth CREDIT_VALUE_EUR, an action costs what its measured p90 cost
needs at TARGET_MARGIN (credits_for_cost), the Builder pack goes, Starter
stays, and the monthly plan becomes Basic / Pro / Max. Everything above is
the catalog until the server has switched (credits_v2_live) — see the
section at the end of this file and backend/credits_v2.py. Once it has, the
2027 prices above no longer apply: they price the old unit.
"""

import json
import os
from datetime import datetime, timezone
from decimal import ROUND_CEILING, Decimal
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

SOFIA = ZoneInfo("Europe/Sofia")

# ─── Price tables ─────────────────────────────────────────────────────────────
# What a pack and a credit of the monthly plan cost, by date. Each table is in
# force from its `valid_from` — an aware datetime on the Sofia clock, written
# datetime(year, month, day, hour, minute, tzinfo=SOFIA) so no UTC offset has
# to be worked out by hand — until the next table's. The server charges the
# table with the latest `valid_from` that is not after now (price_table),
# looked up on every request: the switch needs no flag and no deploy.
#
# The first table is today's prices and carries none of its own: it is
# CREDIT_PACKS and SUBSCRIPTION_PLAN["rates"] above, as they are. Every later
# table spells out its own, in the same shape:
#
#   "packs"               per pack on sale: `regular_cents` (the list price)
#                         and `launch_cents` (what a sale charges while
#                         LAUNCH_PROMO_ENDS_AT is in the future)
#   "subscription_rates"  cents per credit from that many credits a month on,
#                         like SUBSCRIPTION_PLAN["rates"]; the first band must
#                         start at the slider's smallest size
#
# Credit counts, labels and the slider's grid are not prices and stay in
# CREDIT_PACKS / SUBSCRIPTION_PLAN for every table.
#
# A table that is wrong — no time zone, out of order, a pack missing, a price
# that is not a whole number of cents — stops the server at start
# (_check_price_tables): a mistyped table must never quietly become a price.
# tests/test_pricing.py holds every table to the cost floor and the per-credit
# ladder, and frontend-react/buildPricing.ts reads this block as it is written
# (keep one pack per line and the rates on one line).
#
# What a switch never touches: credits already bought; a card checkout or a
# crypto order opened before it (the price is locked on its own row); and a
# subscription that is already running — Stripe goes on billing what it was
# sold at, and a size change is priced on the table the plan started under
# (subscription_rates). Nothing here moves a subscriber to a new price.
#
# The pack promos (Black Friday, Christmas) were sized against the table they
# opened under and end with it, whatever their own end date says (_promo_end).
PRICE_TABLES: tuple = (
    # Today's prices: CREDIT_PACKS and SUBSCRIPTION_PLAN["rates"], unchanged.
    {"id": "2026", "valid_from": datetime(2026, 1, 1, 0, 0, tzinfo=SOFIA)},
    # From 1 January 2027 00:00 in Bulgaria — the moment the Christmas bonus
    # ends. TODO(owner): every figure below is a PLACEHOLDER copied from
    # today's prices. Fill in the 2027 prices before the date; until then the
    # switch happens and changes nothing. Admin → Overview says so.
    {
        "id": "2027-01",
        "valid_from": datetime(2027, 1, 1, 0, 0, tzinfo=SOFIA),
        "packs": {
            "starter": {"regular_cents": 499,  "launch_cents": 349},    # TODO(owner): 2027 price (today's copied)
            "builder": {"regular_cents": 1999, "launch_cents": 1599},   # TODO(owner): 2027 price (today's copied)
        },
        "subscription_rates": ((20, 35), (50, 32), (150, 31)),          # TODO(owner): 2027 rates (today's copied)
    },
)


def table_packs(table: dict) -> dict:
    """A table's pack prices, {pack: {regular_cents, launch_cents}} — the
    first table's are CREDIT_PACKS' own."""
    return table.get("packs") or {key: {"regular_cents": p["regular_cents"], "launch_cents": p["launch_cents"]}
                                  for key, p in CREDIT_PACKS.items()}


def table_rates(table: dict) -> "tuple[tuple[int, int], ...]":
    """A table's rate grid for the monthly plan — the first table's is
    SUBSCRIPTION_PLAN["rates"]."""
    return table.get("subscription_rates") or SUBSCRIPTION_PLAN["rates"]


def _is_cents(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _check_price_tables(tables) -> None:
    """ValueError for a PRICE_TABLES the server must not run on."""
    if not tables:
        raise ValueError("PRICE_TABLES is empty: there is nothing to charge")
    seen, previous = set(), None
    for i, table in enumerate(tables):
        name = table.get("id")
        if not isinstance(name, str) or not name.strip() or name in seen:
            raise ValueError(f"PRICE_TABLES[{i}] needs an id of its own, not {name!r}")
        seen.add(name)
        start = table.get("valid_from")
        if not isinstance(start, datetime) or getattr(start.tzinfo, "key", None) != SOFIA.key:
            raise ValueError(f"price table {name!r}: valid_from must be datetime(..., tzinfo=SOFIA), not {start!r}")
        if start.astimezone(timezone.utc).astimezone(SOFIA).replace(tzinfo=None) != start.replace(tzinfo=None):
            raise ValueError(f"price table {name!r}: {start.replace(tzinfo=None)} does not exist on the Sofia clock "
                             "(the hour skipped when summer time starts)")
        if previous is not None and start <= previous:
            raise ValueError(f"price table {name!r} must start after the table before it")
        previous = start
        if i == 0 and "packs" not in table and "subscription_rates" not in table:
            continue   # today's prices: CREDIT_PACKS and SUBSCRIPTION_PLAN
        packs = table.get("packs")
        if not isinstance(packs, dict) or set(packs) != set(CREDIT_PACKS):
            raise ValueError(f"price table {name!r} must price exactly the packs on sale: {', '.join(CREDIT_PACKS)}")
        for key, prices in packs.items():
            if (not isinstance(prices, dict) or set(prices) != {"regular_cents", "launch_cents"}
                    or not all(_is_cents(v) for v in prices.values())
                    or prices["launch_cents"] > prices["regular_cents"]):
                raise ValueError(f"price table {name!r}: {key} needs regular_cents and launch_cents, whole cents, "
                                 "the launch price not above the regular one")
        rates = table.get("subscription_rates")
        if (not isinstance(rates, tuple) or not rates
                or not all(isinstance(band, tuple) and len(band) == 2 and all(_is_cents(v) for v in band)
                           for band in rates)
                or rates[0][0] != SUBSCRIPTION_PLAN["min_credits"]
                or any(later[0] <= earlier[0] for earlier, later in zip(rates, rates[1:]))):
            raise ValueError(f"price table {name!r}: subscription_rates must be ((credits, cents per credit), …) "
                             f"in rising order of credits, the first from {SUBSCRIPTION_PLAN['min_credits']} credits")


_check_price_tables(PRICE_TABLES)


def price_table(now: Optional[datetime] = None) -> dict:
    """The price table in force at `now`: the one with the latest valid_from
    that is not after it. Before every table's start there is nothing else to
    charge, so the first table answers."""
    now = _aware(_now(now))
    active = PRICE_TABLES[0]
    for table in PRICE_TABLES:
        if table["valid_from"] <= now:
            active = table
    return active


def next_price_table(now: Optional[datetime] = None) -> Optional[dict]:
    """The table that takes over next after `now`, or None when the one in
    force has no successor."""
    now = _aware(_now(now))
    for table in PRICE_TABLES:
        if table["valid_from"] > now:
            return table
    return None


def _table_prices(table: dict) -> dict:
    """Everything a table prices, for comparing two tables and for the admin."""
    return {"packs": {key: dict(p) for key, p in table_packs(table).items()},
            "subscription_rates": [list(band) for band in table_rates(table)]}


def _utc_z(at: datetime) -> str:
    return at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def price_table_catalog(now: Optional[datetime] = None) -> dict:
    """The public block of GET /credits/packs: which table the catalog's
    prices are and when the next one takes over (null when none is set) — the
    moment a page asks the server again. Never the next table's prices."""
    table, coming = price_table(now), next_price_table(now)
    return {"id": table["id"], "valid_from": _utc_z(table["valid_from"]),
            "next_change_at": _utc_z(coming["valid_from"]) if coming else None}


def price_schedule(now: Optional[datetime] = None) -> dict:
    """Admin → Overview's "Active prices": the table in force, the next one
    with whether it changes anything (`changes` is false while it still holds
    the placeholder copy of the table before it), every table with its prices,
    and what — if anything — is charged instead of the table (`overridden_by`:
    the 2027 formula prices or credits v2, each behind its own flag)."""
    now = _now(now)
    active, coming = price_table(now), next_price_table(now)

    def row(table: dict) -> dict:
        return {"id": table["id"], "valid_from": _utc_z(table["valid_from"]),
                "valid_from_local": table["valid_from"].astimezone(SOFIA).strftime("%Y-%m-%d %H:%M"),
                **_table_prices(table)}

    return {
        "timezone": SOFIA.key,
        "server_now": _utc_z(now),
        "active": row(active),
        "next": {**row(coming), "changes": _table_prices(coming) != _table_prices(active)} if coming else None,
        "tables": [{**row(t), "state": ("active" if t is active else "scheduled" if t["valid_from"] > _aware(now)
                                        else "past")} for t in PRICE_TABLES],
        "overridden_by": ("credits_v2" if credits_v2_live() else "prices_2027" if prices_2027_active(now) else None),
    }


def _promo_end(starts_at: datetime, ends_at: datetime) -> datetime:
    """When a pack promo really ends: at its own end, or earlier — at the
    first price-table switch after it opened. Its bonus was sized against the
    prices it opened under; the next table's come without it."""
    switch = next_price_table(starts_at)
    return min(ends_at, switch["valid_from"].astimezone(timezone.utc)) if switch else ends_at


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
    if now < black_friday_ends_at():
        return "live"
    return "ended"


def black_friday_ends_at() -> datetime:
    """The first moment after the promo: BLACK_FRIDAY_ENDS_AT, or the price
    switch that comes before it (_promo_end)."""
    return _promo_end(BLACK_FRIDAY_STARTS_AT, BLACK_FRIDAY_ENDS_AT)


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
    if now < christmas_ends_at():
        return "live"
    return "ended"


def christmas_ends_at() -> datetime:
    """The first moment after the promo: CHRISTMAS_ENDS_AT, or the price
    switch that comes before it (_promo_end) — the bonus ends at 1 January
    2027 00:00 in Bulgaria even if CHRISTMAS_ENDS_AT is moved past it."""
    return _promo_end(CHRISTMAS_STARTS_AT, CHRISTMAS_ENDS_AT)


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
        "ends_at": christmas_ends_at().isoformat().replace("+00:00", "Z"),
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
        "ends_at": black_friday_ends_at().isoformat().replace("+00:00", "Z"),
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
    # Credits v2 has no launch price (its packs are priced by v2_pack).
    return not credits_v2_live() and _now(now) < LAUNCH_PROMO_ENDS_AT


def packs_on_sale(now: Optional[datetime] = None) -> dict:
    """The one-time packs checkout sells at `now`, by key: CREDIT_PACKS with
    the prices of the table in force (price_table), or under credits v2 its
    packs in the same shape (`credits`, `regular_cents`, `launch_cents`,
    `label`) — Starter alone, the Builder pack is gone."""
    if not credits_v2_live():
        table = price_table(now)
        if table is PRICE_TABLES[0]:
            return CREDIT_PACKS                                          # today's prices, as they stand
        prices = table_packs(table)
        return {key: {**pack, **prices[key]} for key, pack in CREDIT_PACKS.items()}
    return {key: {"credits": v2_pack(key)["credits"], "regular_cents": cfg["price_cents"],
                  "launch_cents": cfg["price_cents"], "label": f"{cfg['label']} — {v2_pack(key)['credits']} credits"}
            for key, cfg in CREDITS_V2_PACKS.items()}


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
    'scheduled' (before the window) or 'live' — on the server's clock only.
    Also 'off' once the server is on credits v2: these prices are for the old
    credit, and the v2 catalog has its own."""
    if not prices_2027_enabled() or not prices_2027_ready() or credits_v2_live():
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
    """The rate grid a plan is priced on at `now`: the price table's in force
    — for a subscription that already runs, the table it started under, so a
    switch never reprices a running plan (also when its size changes). With
    the 2027 formula prices live (their own flag) it is their grid instead,
    except for a subscription from before them until the grace ends."""
    if prices_2027_active(now) and not kept_2026_rate(started_at, now):
        return subscription_rates_2027()
    return table_rates(price_table(started_at if started_at is not None else now))


def regular_price_cents(pack_key: str, now: Optional[datetime] = None) -> int:
    """A pack's list price at `now`: the price table's in force, or the 2027
    formula price once that is live."""
    if prices_2027_active(now):
        return pack_price_2027_cents(pack_key)
    return table_packs(price_table(now))[pack_key]["regular_cents"]


def launch_prices_on(now: Optional[datetime] = None) -> bool:
    """Whether the launch (sale) prices are what checkout charges: before
    LAUNCH_PROMO_ENDS_AT and never once the 2027 prices are live — a sale
    price from 2026 would sit under the cost the new prices are set from."""
    return promo_active(now) and not prices_2027_active(now)


def current_price_cents(pack_key: str, now: Optional[datetime] = None) -> int:
    """What checkout charges for a pack at `now` — the only place a pack's
    price is decided: the table in force, its launch price while a sale runs."""
    p = packs_on_sale(now)[pack_key]
    if prices_2027_active(now):
        return pack_price_2027_cents(pack_key)
    return p["launch_cents"] if promo_active(now) else p["regular_cents"]


def discount_pct(pack_key: str, now: Optional[datetime] = None) -> int:
    """Launch discount vs regular, rounded to a whole percent (30 / 20), on
    the price table in force at `now`."""
    p = table_packs(price_table(now))[pack_key]
    return round((p["regular_cents"] - p["launch_cents"]) * 100 / p["regular_cents"])


def net_per_credit_eur(amount_cents: int, credits: int, vat_rate: float = 0.0) -> float:
    """What one credit actually brings in after Stripe's percentage + fixed fee
    and — with a `vat_rate` — after VAT, taken as the 2027 formula takes it: a
    share of what is left of the price once Stripe is paid."""
    net_cents = (amount_cents * (1 - STRIPE_FEE_PCT) - STRIPE_FEE_FIXED_CENTS) * (1 - vat_rate)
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
    place a subscription price is computed. Under credits v2: the price of the
    plan with that many credits."""
    if credits_v2_live():
        for p in v2_plans():
            if p["credits"] == credits:
                return p["amount_cents"]
        raise ValueError(f"{credits!r} credits a month is not a plan")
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
    catalog never carries a 2026 price beside a 2027 one.
    Once the server has switched to credits v2 it is v2_catalog instead; while
    the switch is only scheduled this catalog carries a `credits_v2` block
    with its start, and with the flag off nothing about it at all."""
    now = _now(now)
    if credits_v2_live():
        return v2_catalog(now)
    return {**_v1_catalog(now), **({"credits_v2": credits_v2_block(now)} if credits_v2_enabled() else {})}


def _v1_catalog(now: datetime) -> dict:
    active = launch_prices_on(now)
    prices = table_packs(price_table(now))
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
            "launch_cents":  prices[key]["launch_cents"] if active else None,
            "discount_pct":  discount_pct(key, now) if active else None,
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
        "price_table": price_table_catalog(now),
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
#   VAT_RATE           the VAT in the prices charged, as a share of the
#                      price paid — the 2027 prices' own setting, defined
#                      with them above — default 0 (no VAT).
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
    """A pricing knob from the environment: a number in (lo, hi), else the
    default (a typo must not move a price)."""
    try:
        value = float(os.getenv(name) or default)
    except ValueError:
        return default
    return value if lo < value < hi else default


CREDIT_VALUE_EUR: float = _knob("CREDIT_VALUE_EUR", 0.05, 0.001, 10)
TARGET_MARGIN: float = _knob("TARGET_MARGIN", 0.5, 0.01, 0.99)
# VAT_RATE is the one defined with the 2027 prices above: VAT as a share of
# the price the customer pays (0.20 leaves 80% of it), the same in both.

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
    (VAT_RATE is a share of the price paid, as the 2027 formula takes it)
    minus Stripe's fee, which is taken on everything charged."""
    vat = VAT_RATE if vat_rate is None else vat_rate
    return price_cents * (1 - vat) - (price_cents * STRIPE_FEE_PCT + STRIPE_FEE_FIXED_CENTS)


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


# ── Size-based quotes (2026-12-07) ───────────────────────────────────────────
#
# Every flow that takes the user's own files — Convert, Fix my script, a build
# sent with screenshots — is priced from what the run is expected to cost,
# before it runs (size_quote.py does the counting; this is its whole config):
#
#   est_cost_eur = the model's token prices (model_tiers.PRICING) × the
#                  estimated tokens, at USD_TO_EUR: the request counted exactly
#                  by Anthropic's count_tokens endpoint (system prompt
#                  included), the output estimated as the user's content ×
#                  OUTPUT_RATIO, plus a correction pass of QUOTE_CORRECTION_SHARE
#                  of that output
#   credits      = max(the tier's minimum, ceil(est_cost_eur /
#                  (CREDIT_FLOOR_EUR × (1 − QUOTE_TARGET_MARGIN))))
#   run cap      = est_cost_eur × QUOTE_BUDGET_FACTOR, never more than the
#                  credits charged × CREDIT_FLOOR_EUR
#
# Generate from a prompt is not priced this way: it keeps its tier's price.

# The lowest a credit nets (the monthly plan's cheapest rate, after Stripe).
CREDIT_FLOOR_EUR: float = COST_FLOOR_PER_CREDIT
# The margin a quote aims for over the estimated cost at that floor. Its own
# name: TARGET_MARGIN above is credits v2's knob (env, 0.5) and prices a
# different credit.
QUOTE_TARGET_MARGIN: float = 0.40
# Estimated output tokens per token of the user's content, by flow. A build
# sent with screenshots keeps the estimate builds already have (build_size).
OUTPUT_RATIO: dict = {"convert": 1.15, "fix": 1.05}
# The one correction pass, as a share of the estimated output.
QUOTE_CORRECTION_SHARE: float = 0.30
# A run may cost this many times its estimate before it is stopped.
QUOTE_BUDGET_FACTOR: float = 1.5
# A conversion quoted above this many credits is also offered in parts.
QUOTE_PARTS_OVER_CREDITS: int = 40
# What a run costs at least: today's prices (tests/test_size_quote.py holds
# them to model_tiers.TIERS — this module cannot import it). A fix's minimum
# is its size bracket's price (model_tiers.FIX_TIERS), which is lower on
# RPForge 2.0 than a build's.
TIER_MIN_CREDITS: dict = {"standard": 1, "advanced": 4, "pro": 8}
SIZE_QUOTE_FLOWS = ("convert", "fix", "screenshot")


def quote_credits(est_cost_eur: float, min_credits: int) -> int:
    """The credits a run expected to cost `est_cost_eur` is quoted: enough for
    the cost at CREDIT_FLOOR_EUR with QUOTE_TARGET_MARGIN left, never under
    `min_credits`. Rounded to six places first, so a float's last digit never
    adds a credit (0.36 / 0.18 is 2.0000000000000004)."""
    covered = CREDIT_FLOOR_EUR * (1 - QUOTE_TARGET_MARGIN)
    return max(int(min_credits), ceil(round(max(0.0, est_cost_eur) / covered, 6)))


def quote_cap_eur(est_cost_eur: float, credits: int, min_credits: int) -> float:
    """What a quoted run may spend before it is stopped: QUOTE_BUDGET_FACTOR
    times its estimate, never more than the credits charged × CREDIT_FLOOR_EUR.
    A run at its minimum price keeps what that minimum pays for at the floor:
    1.5 × the estimate of a 40-line file is a few cents, less than one
    correction costs, and every small run that works today would lose it."""
    paid = credits * CREDIT_FLOOR_EUR
    return round(min(paid, max(est_cost_eur * QUOTE_BUDGET_FACTOR, min_credits * CREDIT_FLOOR_EUR)), 6)
