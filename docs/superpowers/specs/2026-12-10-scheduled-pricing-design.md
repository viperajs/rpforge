# Scheduled pricing: price tables with a start date

2026-12-10. Owner's guide: `docs/pricing/price-tables.md`.

## Intent

Prices have to change on 1 January 2027 00:00 in Bulgaria without anyone at a
keyboard. The owner writes the new prices into `backend/pricing.py` ahead of
time; at the moment itself the server starts charging them, the December
bonus ends, and nothing already sold changes.

## Goals

- A list of price tables in `pricing.py`, each with a timezone-aware
  `valid_from` on the `Europe/Sofia` clock. The table in force is the one with
  the latest `valid_from` at or before now.
- Today's prices stay exactly as they are (table `2026`). A second table
  (`2027-01`) starts on 2027-01-01 00:00 Europe/Sofia with placeholder values
  copied from today's, marked `TODO(owner)`.
- Everything that shows or charges a price reads the table in force when the
  request arrives: the catalog, card checkout, the plan slider, the crypto
  quote and orders, the emails.
- The December pack bonus ends at the switch.
- A card checkout or crypto order opened before the switch keeps its price.
- Admin → Overview: `Active prices: <table>, next change: <date>`.

## Non-goals

- Moving existing subscribers to new prices. Nothing does; see Subscribers.
- Per-table credit counts, pack names or slider sizes. A table holds prices.
- A UI for editing tables. They are code, reviewed and tested like prices
  always were.
- Removing the two older 2027 mechanisms (below).

## Anti-goals

- A price read once and kept: no module-level price constants computed at
  import, no cached catalog, no price in browser storage.
- The next table's prices reaching the browser before its date.

## Approaches

1. **Tables as the base layer, the older switches layered on top (chosen).**
   `PRICE_TABLES` is what the price functions read. The 2027 formula prices
   (`PRICES_2027_ENABLED`) and credits v2 (`CREDITS_V2_ENABLED`) stay as they
   are behind their own flags and win while on. Nothing is deleted; with both
   flags off, which is how production runs, the table decides.
2. Replace the 2027 formula prices with the table. Cleaner, but it deletes a
   merged, tested feature the owner has not retired, with its grace period
   and subscriber tool.
3. Express the second table through the formula (a table whose prices are
   computed). Couples "the owner types a price" to a cost basis that is still
   unmeasured.

## Design

**The tables.** `PRICE_TABLES` is a tuple of dicts: `id`, `valid_from`
(`datetime(..., tzinfo=SOFIA)`), and for every table after the first `packs`
(`{pack: {regular_cents, launch_cents}}`) and `subscription_rates`. The first
table writes no prices: it is `CREDIT_PACKS` and `SUBSCRIPTION_PLAN["rates"]`
as they stand, so nothing about today's prices moved or was copied.
`_check_price_tables` runs at import and raises on anything it cannot charge
from (naive or non-Sofia `valid_from`, a wall time the Sofia clock skips,
order, duplicate ids, a missing or extra pack, non-integer cents, a sale price
above the list price, rates not starting at the slider's smallest size).

**Reading them.** `price_table(now)` / `next_price_table(now)`.
`packs_on_sale(now)`, `current_price_cents`, `regular_price_cents`,
`discount_pct`, `subscription_rates(now, started_at)` and the catalog go
through them. Every endpoint already called these per request; none held a
price. `/credits/packs` and `/subscription` are now sent `no-store`
(`/crypto/*` already was).

**Promos.** `_promo_end(starts_at, ends_at)`: a pack promo ends at its own end
or at the first table switch after it opened, whichever is first. Its bonus
was sized against the prices it opened under. The Christmas banner quotes the
Builder pack's price, so it now comes down at the bonus's end on the server's
clock (`lib/christmas.ts` `christmasBonusEndsIn`) instead of at the next
navigation: found at the real UI, where a page left open across the switch
kept "55 credits for €19.99" beside the new prices.

**What is locked at creation (unchanged code, now tested across a switch).**
`Purchase.amount` for a card checkout; `CryptoOrder.eur_cents`, `usdc_cents`,
`credits`, `bonus_credits`, `promo` for a crypto order; a subscription's
`allowed_plans`.

**Subscribers.** A running plan is priced on the table it started under
(`subscription_rates(now, started_at)` → `price_table(started_at)`), also for
a size change, with no end date. Stripe keeps billing renewals at what was
sold. `GET /subscription` carries `price_kept: true` while a new plan would
cost something else; the Account card says "Prices for new plans have
changed. Yours keeps its price, also when you change its size." This is the
default that changes nothing for anyone; whether and how to move subscribers
is the owner's decision.

**Stripe.** No Price IDs exist: packs and plans go to Stripe as inline
`price_data`. A new table needs nothing in the dashboard.

**The catalog.** `GET /credits/packs` gains
`price_table: {id, valid_from, next_change_at}`. Never the next prices.

**The site.** `buildPricing.ts` parses `PRICE_TABLES` from `pricing.py`
(Sofia wall time → UTC instant via `Intl`), prices the build from the table in
force at build time and emits the same `price_table` block.
`lib/priceTable.ts`: past `next_change_at` the Pricing page waits for the
server instead of painting the build's prices (`buildTableMayBeStale`), and an
open page re-reads the catalog at that moment on the server's clock
(`tableSwitchAt`). The crypto quote follows the catalog object, as before.
The prerendered text needs a rebuild after the switch, like every static price
change before this one.

**Admin.** `/admin/overview` → `price_schedule` (`pricing.price_schedule` plus
the count of live plans started under an earlier table). The Overview panel's
title is the line itself; under it, warnings (something else is being charged;
the next table is still a copy) and every table's prices.

## Tests

- `backend/tests/test_price_tables.py`: the tables as written; every table
  held to the ladder and the cost floor; the switch with the clock frozen at
  2026-12-31 23:59:59 and 2027-01-01 00:00:00 Europe/Sofia on a table that
  differs in every figure (functions, catalog, card checkout, new plan, crypto
  quote, emails, admin); the bonus ending at the switch; a checkout, a crypto
  order and a running plan keeping their price; the older switches still
  winning behind their flags.
- `frontend-react/tests/priceTable.test.mjs`: the parser against the real
  `pricing.py`, the build either side of the switch, the page's wait and
  re-read, the admin line.
- Every other suite that imports `pricing` runs on the first table alone
  (`tests/first_price_table.py`) and may not read a price at import, so a
  filled-in 2027 table and the date itself leave it green. Checked by running
  every backend suite and the frontend's tests four ways: as written, with
  the 2027 table holding other prices, and each with the clock in February
  2027.
- At the real UI (a demo stack on a throwaway database): the pricing page,
  checkout's refusals, the Account card and the admin panel before and after
  the switch, and switches taken live — an open pricing page showed the new
  prices 1.1 s after the moment and an open home page 1.0 s after it, both
  without a reload and with the December banner gone.

## Left to the owner

- The 2027 prices.
- What happens to existing subscribers.
- Redeploying the frontend after the switch.
