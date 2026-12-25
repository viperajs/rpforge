# Credits v2: usage-based credits — rollout and decisions

From **1 January 2027, 00:00 Europe/Sofia** a credit stops being "one Standard
build" and becomes a small unit of real cost. Everything is behind
`CREDITS_V2_ENABLED`; with the flag off nothing changes.

**Every number below comes from a provisional, modelled cost basis**
(`backend/data/credits_v2_basis.json`, `measured: false`). No production data
was read on this branch. The server refuses to switch on a provisional basis,
so step 2 of the rollout is not optional, and the tables here change with it.

## How a price is made

- `CREDIT_VALUE_EUR` = 0.05, `TARGET_MARGIN` = 0.5, `VAT_RATE` = 0
  (`backend/pricing.py`, each overridable in the environment).
- Credits per action = `ceil(cost_p90 / CREDIT_VALUE_EUR / (1 − TARGET_MARGIN))`,
  so one credit pays for €0.025 of API cost.
- `cost_p90` per action is the p90 cost of a delivered run plus that action's
  failed runs spread over its delivered ones (a failed build is charged 0, and
  somebody pays for it). Measured from the last 30 days when an action has 10
  delivered runs; modelled from its token budgets otherwise
  (`backend/cost_basis_v2.py`, `ASSUMPTIONS`). The full table with samples and
  failure rates: `docs/pricing/credits-v2-cost-basis.md`.
- **Flat** actions are charged their price. **Metered** actions (Fix my script,
  the Converter, a large build written in parts) show a quote by input size;
  a delivered run is charged what it really used (plus the share of failed
  runs), never more than the quote. A failed run is charged 0 on every action.

## Credits per action (provisional basis)

"Before" is the old price times the conversion factor (10), i.e. what the same
action costs out of a converted balance today.

| Action | cost_p90 | Credits | Before (old × 10) | Charged |
|---|--:|--:|--:|---|
| Standard build or update | €0.233 | **10** | 10 | flat |
| Pro build or update | €0.286 | **12** | 20 | flat |
| RPForge 2.0 build or update | €0.950 | **39** | 80 | flat |
| Screenshot → script, Standard | €0.296 | **12** | 10 | flat |
| Screenshot → script, Pro | €0.363 | **15** | 20 | flat |
| Screenshot → script, RPForge 2.0 | €1.212 | **49** | 80 | flat |
| Fix my script, Standard, up to 60 KB | €0.113 | **up to 5** | 10 | usage, capped |
| Fix my script, Standard, up to 250 KB | €0.256 | **up to 11** | 20 | usage, capped |
| Fix my script, Pro, up to 60 KB | €0.151 | **up to 7** | 20 | usage, capped |
| Fix my script, Pro, up to 250 KB | €0.295 | **up to 12** | 30 | usage, capped |
| Fix my script, RPForge 2.0, up to 60 KB | €0.380 | **up to 16** | 40 | usage, capped |
| Fix my script, RPForge 2.0, up to 250 KB | €0.668 | **up to 27** | 60 | usage, capped |
| Convert a single file, up to 15k characters | €0.082 | **up to 4** | 10 | usage, capped |
| Convert a single file, up to 60k characters | €0.265 | **up to 11** | 10 | usage, capped |
| Convert a single file, up to 250k characters | €0.466 | **up to 19** | 10 | usage, capped |
| Convert a whole resource, up to 40k characters | €0.205 | **up to 9** | 40 | usage, capped |
| Convert a whole resource, up to 120k characters | €0.502 | **up to 21** | 40 | usage, capped |
| Convert a whole resource, up to 250k characters | €0.573 | **up to 23** | 40 | usage, capped |
| Design mode: change one element | €0.067 | **3** | 10 | flat |
| Design mode: a new design | €0.151 | **7** | 20 | flat |
| Handling Tuner, one vehicle | €0.058 | **3** | 10 | flat |
| Plan (before you build) | – | **0** | 0 | free |
| Large build written in parts | by its size | quote | – | usage, capped |

What costs more than before out of a converted balance: a Standard screenshot
build (12 vs 10) and a single-file conversion over 15k characters. Everything
else costs the same or less.

## What is on sale

Net = price × (1 − VAT_RATE) − Stripe's 1.4% + €0.25. Credits = net / (cost per
credit / (1 − the item's margin)), rounded down to 10. `VAT_RATE` is the one
setting the 2027 prices on `main` already read (`pricing.VAT_RATE`): VAT as a
share of the price paid, so 0.20 takes 20% of the price. A VAT-inclusive
Bulgarian price carries 16.7% (20/120); the setting errs toward fewer credits. The Builder pack and the
20–500 slider are no longer sold; Starter stays a one-time pack whose credits
never expire.

**VAT_RATE = 0** (today)

| Item | Price | Net | Margin set | Credits | Net per credit | Margin over cost | Standard builds |
|---|--:|--:|--:|--:|--:|--:|--:|
| Starter (one-time) | €4.99 | €4.67 | 50% | **90** | €0.0519 | 51.8% | 9 |
| Basic (monthly) | €9.99 | €9.60 | 50% | **190** | €0.0505 | 50.5% | 19 |
| Pro (monthly) | €24.99 | €24.39 | 45% | **530** | €0.0460 | 45.7% | 53 |
| Max (monthly) | €49.99 | €49.04 | 40% | **1170** | €0.0419 | 40.4% | 117 |

**VAT_RATE = 0.20** (same prices, fewer credits)

| Item | Price | Net | Margin set | Credits | Net per credit | Margin over cost | Standard builds |
|---|--:|--:|--:|--:|--:|--:|--:|
| Starter (one-time) | €4.99 | €3.67 | 50% | **70** | €0.0525 | 52.3% | 7 |
| Basic (monthly) | €9.99 | €7.60 | 50% | **150** | €0.0507 | 50.7% | 15 |
| Pro (monthly) | €24.99 | €19.39 | 45% | **420** | €0.0462 | 45.9% | 42 |
| Max (monthly) | €49.99 | €39.04 | 40% | **930** | €0.0420 | 40.4% | 93 |

- Monthly credits: unused ones roll over once, capped at one month's amount;
  rolled-over credits never roll again.
- Spend order: trial, then monthly credits (rolled-over first), then pack credits.
- Signup bonus: the credits of one Standard build (10), granted on verification.
- The new-buyer bonus stays what it was, three Standard builds (30 credits),
  for the slots still free among the first 10 paying customers; the floor test
  covers a first purchase with it. The Christmas bonus ends 31.12 23:59 Sofia,
  the moment v2 starts, and a v2 pack carries no promo bonus.

### What a build costs in euros, before and after

| | Old (per credit €0.31–€0.50) | New (per credit €0.043–€0.055) |
|---|--:|--:|
| Standard build | €0.31–€0.50 | €0.43–€0.55 |
| Pro build | €0.62–€1.00 | €0.51–€0.67 |
| RPForge 2.0 build | €2.48–€3.99 | €1.67–€2.16 |
| Fix, Standard, small resource | €0.31–€0.50 | up to €0.21–€0.28 |
| Design mode edit, Handling Tuner | €0.31–€0.50 | €0.13–€0.17 |

**A Standard build gets more expensive for anyone who bought in bulk**: €0.40
on the Builder pack and €0.31–€0.35 on the old plan, against €0.43–€0.53 on the
new plans. That is the formula at a 50% margin over a modelled €0.233 per
Standard build; the measured figure decides. The announcement draft says so.

## Migration

- Every balance (pack, trial, this month's plan credits, carried plan credits)
  is multiplied by the credits of one Standard build at the new rate (10 on the
  provisional basis): one old credit bought one Standard build and still does.
- The server converts by itself at the first request after the start
  (`credits_v2.ensure`): one transaction whose first statement inserts the
  single `credits_v2_state` row, so it can happen only once, whoever gets there
  first. Every converted account gets a `credit_ledger` row
  (`credits_v2_migration`) with each bucket before and after.
- Holds, purchases, generations and ledger rows carry a unit (1 old, 2 new), so
  old entries stay readable: a hold taken before the switch is refunded × the
  factor, a checkout opened before and paid after grants its credits × the factor.
- `backend/tools/migrate_credits_v2.py` is the dry run (default), the report
  and a manual `--apply` under the same rules as the server.

Dry run on a copy of the **development** database (test accounts, not
customers; it shows the report's shape only):

| Bucket | Before | After |
|---|--:|--:|
| Pack credits (never expire) | 153 | 1530 |
| Trial credits | 0 | 0 |
| Plan credits, this month | 0 | 0 |
| Plan credits, carried over | 0 | 0 |

2 accounts hold credits; factor 1 → 10; 0 plans from before, 0 open holds,
0 unpaid checkouts.

## Existing subscribers

A plan started before the switch keeps its price, its credits (converted like
every balance) and its 50% carry-over until `CREDITS_V2_LEGACY_PLANS_UNTIL`
(end of 31 March 2027, Sofia). After that `backend/tools/move_subscribers_v2.py`
(dry run by default; `--apply` is refused before the date) moves each one from
its next renewal to the largest v2 plan that costs no more than it pays now. A
plan cheaper than Basic has no such plan and is set to end at its period end
(`CREDITS_V2_LEGACY_BELOW_BASIC = "cancel"`): a price never goes up without the
subscriber's own choice. The Account page says which of the two applies. The
notice email is drafted in `credits-v2-subscriber-notice.md` and has not been sent.

## Rollout, in order

1. Merge. The flag is off, so nothing changes.
2. **Cost basis from production** (read-only, in your own terminal, from `backend/`):
   `DATABASE_URL='<External Database URL>' .venv/bin/python tools/credits_v2_basis.py --out ../docs/pricing/credits-v2-cost-basis.md --write`
   Commit the two files it writes. Prices follow the file; re-read the tables
   (Admin → Credits shows them) and settle the decisions below.
3. **Migration dry run on production**:
   `DATABASE_URL='…' .venv/bin/python tools/migrate_credits_v2.py --out ../docs/pricing/credits-v2-migration-dry-run.md`
4. Fill the numbers into the announcement and the subscriber notice, then send
   and post them. The notice must reach subscribers at least 30 days before
   their terms change.
5. Before 31 December: set `CREDITS_V2_ENABLED=1` on Render (and `VAT_RATE`,
   `CREDIT_VALUE_EUR`, `TARGET_MARGIN` if they differ from the defaults). The
   switch happens by itself at the start; the Christmas bonus ends at the same
   moment.
6. On 1 January: check Admin → Credits (status Live, the factor, the conversion
   report), then rebuild the frontend on Vercel so the static pages, meta
   description and JSON-LD quote the new catalog. Browsers switch without it.
7. After 31 March 2027: `tools/move_subscribers_v2.py` (dry run), then `--apply`
   with the live Stripe key.

Once balances are converted the server stays on v2 even if the flag is turned
off (it logs an error): they cannot be converted back.

## Decisions for the owner

1. **`CREDIT_VALUE_EUR`** (0.05). Smaller means bigger numbers everywhere
   (0.01 → a Standard build is 47 credits), larger means coarser rounding.
2. **Margins**: `TARGET_MARGIN` (0.5) prices every action; each plan has its
   own (Basic 50%, Pro 45%, Max 40%, Starter 50%), which is the bulk discount.
   `CREDITS_V2_MIN_MARGIN` (25%) is the floor the tests hold every item to.
3. **Plan prices**: €9.99 / €24.99 / €49.99, Starter €4.99.
4. **`VAT_RATE`** (0): at 0.20 the prices stay and the credits drop as in the
   second table. Decide before the switch; changing it later changes what a
   new purchase carries, never a balance. It is one setting for this and for
   the 2027 prices, a share of the price paid; say if you want the exact
   20/120 instead (about 4% more credits at 0.20).
5. **Subscriber grace date** (31 March 2027) and what happens to plans cheaper
   than Basic (end at the period end, or move up to Basic with their consent).
6. **The Standard build's price for bulk buyers** goes up (see the euro table).
   Lower `TARGET_MARGIN`, a lower margin on Pro and Max, or accept it.
7. **Flat vs metered**: builds, screenshot builds, Design mode and the Handling
   Tuner are flat (a quote that is also the charge); Fix, Converter and builds
   in parts are metered. Builds could be metered too, at the cost of a price
   the user cannot know exactly beforehand.
8. **Failed runs' cost** is loaded onto the action that failed. The alternative
   is one overhead percentage on everything.
9. **The modelling assumptions** in `cost_basis_v2.ASSUMPTIONS` (what a p90 run
   is assumed to use) apply to every action without 10 delivered runs in the
   window, which may be most of them.
10. **The new-buyer bonus** carries over as three Standard builds (30 credits)
    while slots are left; say if it should end with the old unit instead.
    Promo bonuses on packs are off under v2.
11. **Terms version 2027-01-01**: the v2 text of "RPForge Credits" and "Monthly
    plans" in `pages/Legal.tsx` / `lib/creditsV2.ts` needs your read before the
    switch, like every Terms change.
12. **The 2027 prices** (`PRICES_2027*`, PR #87, merged 2026-12-06) raise
    prices in the old unit from the same date; this changes the unit instead.
    Both are off by default and both are in the code. Turn on one. If both
    flags are set, the 2027 prices run only until the server has switched to
    credits v2 (or for as long as it refuses to, on a provisional cost basis),
    and from the switch the v2 catalog is the only one
    (`test_credits_v2.Prices2027Test`). Their two production reports are
    separate: `tools/cost_basis_report.py` fills `PRICES_2027`,
    `tools/credits_v2_basis.py` fills this one's basis.
