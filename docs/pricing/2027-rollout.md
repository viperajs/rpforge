# 2027 prices — what turns them on, and what to decide first

Credit prices computed from what a credit really costs, from **1 January 2027 00:00 Europe/Sofia**. Everything is built and **off**: nothing on the site or at checkout changes until the two things in "What turns it on" are both true.

- The numbers: [2027-prices.md](2027-prices.md) (generated; old → new for VAT 0 and VAT 0.20).
- The measurement behind them: [2027-cost-basis.md](2027-cost-basis.md) (from the production database; **not written yet** — step 1).
- The notices to send: [2027-notice-drafts.md](2027-notice-drafts.md) (drafts; nothing has been sent or posted).

## What turns it on

Both, on the **backend** (Render) only:

1. `backend/pricing.py` `PRICES_2027` holds a cost basis (`cost_avg`, `cost_p90`). Today they are `None`, so there are no 2027 prices and the flag does nothing.
2. `PRICES_2027_ENABLED=1` in the backend's environment.

The server then reports `scheduled` until `PRICES_2027_STARTS_AT` (default `2027-01-01T00:00:00+02:00`) and `live` from that moment, on its own clock. Admin → Overview → **2027 prices** shows the state and the table at the server's VAT rate.

The frontend has no switch of its own. Its pages take prices from `GET /credits/packs`, and its build asks the same endpoint once, so the static HTML quotes the 2027 prices only in a build made while the server says they are live.

Turning the flag off again puts new checkouts back on the 2026 list at once. A plan sold at a 2027 price keeps billing that price (its price is locked on the subscription), and credits already granted are never touched either way.

## Steps, in order

1. **Measure** (read-only; the owner's terminal, the connection string never goes into a file):

   ```bash
   cd backend
   DATABASE_URL='<Render → External Database URL>' .venv/bin/python tools/cost_basis_report.py --out ../docs/pricing/2027-cost-basis.md
   ```

   Only `SELECT`s. It prints no emails and writes one file: the report.

2. **Preview the prices** that measurement gives, without changing anything:

   ```bash
   .venv/bin/python tools/render_prices_2027.py --basis ../docs/pricing/2027-cost-basis.md
   # the other measurement in the report:
   .venv/bin/python tools/render_prices_2027.py --basis ../docs/pricing/2027-cost-basis.md --measurement customers_only
   ```

3. **Decide** — the list at the end of this file.

4. **Fill in** `PRICES_2027` in `backend/pricing.py` (the preview prints the four lines to paste, plus `measurement`; change a margin there too if you decided to), then:

   ```bash
   .venv/bin/python tools/render_prices_2027.py --write     # docs/pricing/2027-prices.md
   .venv/bin/python tests/test_prices_2027.py                # fails if any price nets below cost_p90
   ```

   Commit, merge, deploy. Still nothing changes for anyone: the flag is off.

5. **Set the flag** on Render: `PRICES_2027_ENABLED=1`, and `VAT_RATE=0.20` if prices must carry VAT. Check Admin → Overview → 2027 prices: *Scheduled*, the start date, the table.

6. **Redeploy the frontend twice** (Vercel → Redeploy; no code change needed):
   - once after step 5 — the build log says `[prices-2027] the API has the 2027 prices scheduled for …`. From then on a page opened after the switch waits for the server's prices instead of painting the build's 2026 ones first;
   - once after 1 January 00:00 Sofia — the log says `[prices-2027] the API says the 2027 prices are live`. That build puts the new prices into the static HTML, the Pricing meta description and the JSON-LD offers. Until it runs, visitors already see the right prices (the page reads the API); only crawlers read the old static text.

7. **Notices** ([2027-notice-drafts.md](2027-notice-drafts.md)) — only after step 5, so nothing announces a rise the server will not make. With the flag on, the Pricing page itself says "Prices go up on January 1. Pack credits you buy before then keep working and never expire." until the switch (only when the new prices are in fact higher).

## What changes at the switch, and what does not

| | |
|---|---|
| Pack prices (Starter 10, Builder 50) | the 2027 price, from the server; a checkout page still showing the 2026 price gets "the price has changed" (409) and reloads |
| New monthly plans | the 2027 rate for their size |
| Credits already bought | **nothing** — no column of any account is touched; pack credits never expire |
| A checkout opened before the switch and paid after it | honoured at the price, and with the Christmas bonus, it showed (both are locked on the purchase row) |
| What a build costs in credits (1 / 4 / 8) | unchanged — see the RPForge 2.0 decision below |
| Christmas bonus | ends at 31 December 23:59:59 Sofia as before — the same second the new prices start; no promo bonus is ever granted on a 2027 price, even if a promo window were moved into January |
| Launch ("Halloween") prices | never offered beside a 2027 price |
| Stripe | nothing to edit by hand: packs are charged with inline prices from our backend, a plan's price is created under the same Product as today |
| No price is lowered | where the formula asks for less than today, today's price stays (shown as *kept* in the table) |

On the page: one price per pack and plan, no crossed-out price, no "was/now" — once live, the API no longer sends any 2026 price, so there is none to show.

## Existing subscribers

**Policy as built** (date in `PRICES_2027_GRACE_ENDS_AT`, default the end of 31 March 2027):

- A plan started before the switch keeps its 2026 rate. Stripe goes on billing the price the subscription holds; **nothing in the app changes a running plan's charge by itself — not at the switch and not when the grace ends.**
- Until the grace ends, such a plan's size change is also priced at the 2026 rate, and the Account page says so: "New plans now cost more. Yours keeps its price until March 31, 2027, also when you change its size. We’ll email you before it changes."
- After the grace, a size change is priced at the 2027 rate.
- Moving the plans themselves is a deliberate step, after the notice email:

  ```bash
  cd backend
  .venv/bin/python tools/move_subscribers_2027.py                         # dry run: who, what size, € old → € new (no emails printed)
  .venv/bin/python tools/move_subscribers_2027.py --apply --notice-sent 2027-02-26
  ```

  `--apply` refuses unless the 2027 prices are live, the grace is over and the notice went out at least 30 days ago (`PRICES_2027_NOTICE_DAYS`). Each plan moves from its **next renewal**, without proration — the same Stripe call a size change in the account makes. Plans that are ending or have a failed payment are left alone and listed. It calls the live Stripe API, so it is the owner's to run; the tests use a stand-in.

- The Terms already promise this notice ("We will tell you before any change to the price of your plan takes effect, and you can cancel before it does."). The email draft is in the drafts file; get the amounts from the dry run.
- If the tool is never run, those plans simply stay on their 2026 price.

## Decide before 1 January

1. **The margins** — Starter 0.50, Builder 0.40, monthly plan 0.35 (`PRICES_2027["margins"]`). They are margins at the **p90** cost; at the average cost every product earns more (both columns are in the table).
2. **`VAT_RATE`** — 0 (default) or 0.20. Note the formula divides by `(1 − VAT_RATE)`, i.e. it treats the rate as a share of the price the customer pays. Bulgarian VAT of 20% on top of a net price is 16.7% of the gross price, so `0.20` prices slightly above what VAT alone needs; `0.1667` would be the exact figure if you want VAT-inclusive prices with unchanged margins.
3. **The subscriber grace date** — 31 March 2027 as asked; and when to send the notice (at least 30 days before the move).
4. **Which measurement prices are computed from** — the report has two: all accounts (what /admin/costs shows, admin test runs included) and customers only. `PRICES_2027["measurement"]` names the one used.
5. **The sample** — with few paying customers the 30-day p90 rests on few runs; the report marks a tier with fewer than 30 delivered runs as a small sample and prints the 90-day figures beside it. Decide whether 30 days is enough to set prices from.
6. **"Never below today's price"** — if the measured cost is low, the formula asks for less than €4.99 / €19.99 / today's plan rates and the tool keeps today's price. If you would rather lower a price, say so; the rule is two `max(...)` calls in pricing.py.
7. **RPForge 2.0** — the price table ends with the verdict: whether 8 credits cover an average and a p90 build at the cheapest 2027 price per credit, and if not, how many credits a build would need (to break even, and for the plan's 0.35 margin). Nothing changes the credit cost automatically. The admin's red alert for a 2.0 build is now its 8 credits at the €0.30 floor (€2.40), not the old €1.20.
8. **The free signup credit** — the report gives its cost per bonus granted and per credit sold. It is not in the price formula; add it to `cost_p90` by hand if paying customers should carry it.

## What the tests hold

`backend/tests/test_prices_2027.py`: the cost math by hand and the report on a SQLite database; the formula by hand and over costs from €0.01 to €0.80 a credit at VAT 0 and 0.20 (every pack the smallest .99 price the formula allows, every product at or above its target margin at p90, no plan band under `cost_p90 / 0.65`, no price under today's); **no price nets below `cost_p90`**, with the new-buyer bonus on top, on the real basis once it is filled in; the switch (off by default, off without a basis, the exact second, never with a promo bonus or the launch prices, no 2026 price in a live catalog); the grace; checkout, webhook, plan change and the admin block with Stripe faked; the move tool; and that `2027-prices.md` and the cost figures in pricing.py match what the tools produce. `frontend-react/tests/prices2027.test.mjs`: the build takes the server's word only, refuses an answer that does not fit pricing.py, and the page's notice, wait and re-read.

`COST_FLOOR_PER_CREDIT` stays €0.30: it is not a measured cost but what a credit nets at least at the 2026 prices, and the spend guards in `model_tiers.py` (retry budgets) are sized by it. The measured cost lives in `PRICES_2027`.
