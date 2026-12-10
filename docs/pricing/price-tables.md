# Price tables: prices that switch on a set date

`backend/pricing.py` holds a list of price tables, `PRICE_TABLES`. Each has a
`valid_from` on the Bulgarian clock (`Europe/Sofia`). The server charges the
table with the latest `valid_from` that is not after the current time. Nothing
has to be deployed or restarted at the moment of a switch: the first request
after it reads the next table.

| Table | Takes over (Europe/Sofia) | Prices |
| --- | --- | --- |
| `2026` | 1 January 2026 00:00 | Today's, unchanged: `CREDIT_PACKS` and `SUBSCRIPTION_PLAN["rates"]` |
| `2027-01` | 1 January 2027 00:00 | **Placeholder — a copy of today's. To be filled in.** |

Admin → Overview shows which table is in force and when the next one takes
over (`Active prices: 2026, next change: 1 Jan 2027, 00:00 (Europe/Sofia)`),
every table's prices, and a warning while the next table is still a copy.

## Filling in the 2027 table

Edit the three lines marked `TODO(owner)` in `backend/pricing.py`:

```python
{
    "id": "2027-01",
    "valid_from": datetime(2027, 1, 1, 0, 0, tzinfo=SOFIA),
    "packs": {
        "starter": {"regular_cents": 499,  "launch_cents": 349},
        "builder": {"regular_cents": 1999, "launch_cents": 1599},
    },
    "subscription_rates": ((20, 35), (50, 32), (150, 31)),
},
```

- `regular_cents` is the pack's price in euro cents (€5.99 is `599`).
- `launch_cents` is the pack's sale price. It is charged only while a launch
  sale runs (`LAUNCH_PROMO_ENDS_AT`; none is running). It may equal
  `regular_cents`, never exceed it.
- `subscription_rates` are the monthly plan's rates: `(20, 35)` means "from 20
  credits a month, €0.35 a credit". The first band must start at 20.
- The credits in a pack and the slider's sizes are not part of a table.

Then run, from `backend/`:

```bash
python3 tests/test_price_tables.py     # every table: ladder, cost floor, the switch
python3 tests/test_pricing.py
python3 ../tools/check_claims.py
```

`test_price_tables.py` holds every table to the rules today's prices are held
to: a bigger pack costs less per credit, and every price nets at least
`COST_FLOOR_PER_CREDIT` (€0.30) a credit after Stripe's 1.4% + €0.25. The
server refuses to start on a table it cannot read (a missing pack, euros
instead of cents, dates out of order, a `valid_from` without `tzinfo=SOFIA`).

Deploy the backend before the date. Until the table is filled in, the switch
happens and changes no price.

## What the switch changes

Everything that shows or charges a price reads the table in force when the
request arrives:

- `GET /credits/packs` (the Pricing page, the home page's packs)
- `POST /credits/purchase` (card checkout; a page still showing the old price
  gets a 409 and re-reads)
- `POST /subscription/checkout` and the plan slider's prices
- `GET /crypto/quote`, `GET /crypto/orders`, `POST /crypto/orders` (the USDC
  amounts are worked out from the euro price)
- the lead and account emails (prices are read when the email is written)

The Pricing page and the home page ask the server again at the moment of the
switch if they are open across it: the new prices are on screen about a second
later, without a reload. A page loaded after the switch from a site built before it waits for
the server's answer instead of showing the build's prices.

The December bonus (+1 Starter, +5 Builder) ends at the same moment. A pack
bonus ends with the price table it opened under, whatever its own end date
says. Its banner under the navbar, which quotes the Builder pack's price,
comes down at that moment too, also on a page left open across it.

## What the switch never changes

- **A card checkout opened before it.** The amount is fixed on the purchase
  when checkout opens; paid after the switch, it is granted at that amount,
  with the bonus it showed.
- **A crypto order made before it.** The order keeps its euro price, its USDC
  amount, its credits and its bonus through approval.
- **A running monthly plan.** Stripe goes on billing what the plan was sold
  at. A size change is priced on the table the plan started under, with no
  end date. The Account page says so when a new plan would cost something
  else. Only a new plan (or a cancelled one bought again) is on the new table.
  Nothing in the code moves a subscriber.
- **Credits already bought.**

## Stripe

No Stripe Price IDs are involved: packs and plans are sent to Stripe as inline
amounts (`price_data`) taken from `pricing.py` when checkout opens. There is
nothing to create, edit or archive in the Stripe dashboard for a new table.

## The static pages

The prerendered pages (the text a crawler sees, the JSON-LD offers, the
Pricing meta description) carry the prices of the table in force when the site
was built. **Redeploy the frontend on Vercel after the switch** so they quote
the new table. Until then a crawler reads the old prices there, and a visitor
sees them for the moment before the page's script starts (about a third of a
second on a fast connection); from then on the page shows no price until the
server has answered, and then the server's. Checkout never takes a price from
the page: a stale one is refused.

## Adding another table later

Append an entry with a new `id`, a later `valid_from`
(`datetime(year, month, day, hour, minute, tzinfo=SOFIA)`), `packs` and
`subscription_rates`. Never edit a table that has taken over: running plans
are priced on the table they started under.

## The other two switches in pricing.py

Two older mechanisms are also able to change prices on 1 January 2027. Both
are off unless their flag is set, and both win over the table while on:

| | Flag | What it charges |
| --- | --- | --- |
| Credits v2 | `CREDITS_V2_ENABLED` | Its own catalog (usage-based credits) |
| 2027 formula prices | `PRICES_2027_ENABLED` | Prices computed from a measured cost and a target margin |
| Price tables | none: always on | The table in force |

Order: credits v2, then the formula prices, then the table. Use one. With both
flags off, which is how production runs today, the table decides. Admin →
Overview says so when something else is being charged.

## For developers

- `pricing.price_table(now)`, `next_price_table(now)`, `table_packs(table)`,
  `table_rates(table)`; `packs_on_sale(now)`, `current_price_cents`,
  `regular_price_cents`, `subscription_rates(now, started_at)` read them.
- `pricing.price_table_catalog(now)` is the public block
  (`price_table: {id, valid_from, next_change_at}`); the next table's prices
  are never sent. `pricing.price_schedule(now)` is the admin's.
- The site's build reads `PRICE_TABLES` out of `pricing.py` as text
  (`frontend-react/buildPricing.ts`): keep each pack on one line and the rates
  on one line, as they are.
- `backend/tests/test_price_tables.py` freezes the clock at
  2026-12-31 23:59:59 and 2027-01-01 00:00:00 Europe/Sofia on a table that
  differs in every figure. `frontend-react/tests/priceTable.test.mjs` checks
  the build and the page at the same two moments.
- Every other backend suite that imports `pricing` runs on the first table
  alone (`tests/first_price_table.py`), so it reads the same on any date and
  whatever a later table holds; none may read a price while it is imported
  (`test_price_tables.OtherSuitesTest`). Both test sets were run with the
  2027 table filled in and with the clock in February 2027.
