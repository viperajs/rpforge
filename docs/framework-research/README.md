# Framework research: 170 official resources, 150 verified rules

2026-10-05. What ScriptForge's prompts and verification pipeline say about
QBCore, Qbox and ESX, checked against the frameworks' own source instead of
docs and memory.

## The corpus

`sources.tsv` lists 170 open-source resources, each pinned to the commit that
was reviewed, with its license:

| Organisation | Resources | Notable |
|---|---|---|
| `qbcore-framework` | 56 | qb-core 1.3.0, qb-inventory 2.2.3, qb-banking 2.0.0, every official job |
| `Qbox-project` | 51 | qbx_core 1.24.0, the qbx_* jobs, qbox-docs |
| `esx-framework` | 55 | es_extended 1.15.2, esx_lib, esx_context/notify/textui/progressbar, the 36 esx_addons |
| `overextended` / `communityox` | 8 | ox_lib, ox_inventory, ox_target, oxmysql, ox_doorlock, ox_fuel |

160 are GPL-3.0, 2 LGPL-3.0, 2 MIT; 6 state no license in the resource. They
were read, scanned and quoted (single lines, with their path) — no code from
them was copied into ScriptForge's prompts or its output.

`backend/tools/framework_corpus.py clone <dir>` fetches the corpus at the
pinned commits; `... scan <dir>` runs the verification pipeline over it.

One more row is not open source: `viperajs/-sky-systems-` (2026-11-09), the
owner's rebuilt copy of the Sky Systems job pack (`sky_base`, `sky_jobs_base`,
`sky_mechanicjob`, ~115 000 lines, Tebex escrow originals). It is in the TSV so
`clone`/`scan` run the verifier over a large working job base too, and it was
read for architecture only — what a job with a workplace consists of and what is
validated where (`docs/sky-systems-study.md`). Nothing from it is quoted in the
fact sheets, the prompts or the fixtures.

## The fact sheets

One per framework, every rule with the exact call form, return value and
failure behaviour, and a `path:line` citation quoting the source. Every quote
was machine-checked against its line (0 mismatches).

| File | Rules | Citations |
|---|---|---|
| `qbcore.md` | 48 | qb-core `9b3cddc` and 15 official resources |
| `qbox-ox.md` | 54 | qbx_core `1825a3c`, ox_lib, ox_inventory, ox_target, oxmysql, qbox-docs |
| `esx.md` | 48 | esx_core `fe59ca0` (es_extended 1.15.2), esx_addons `ccda737` |

Each sheet ends with the anti-patterns found in the official code itself
(client-chosen prices in qb-pawnshop/qb-drugs, qbx_policejob's client-chosen
vehicle spawn, esx_status trusting the client) — never copy those.

The Sky Systems job base adds anti-patterns of its own (`docs/sky-systems-study.md`
§1): grade restriction lists applied only to grades that hold the permission
(a grade without it gets everything), boss-menu and duty actions with no
server-side location check, duty that fails open, a garage that persists the
client's vehicle props and re-applies them, an unauthenticated read of any
plate's stored mods, and the customer choosing which company's account is paid.
Two rules came out of it: `job-management-without-rank-check` and
`stash-without-access-control`.

## What the source contradicted

These were wrong or missing in ScriptForge's prompts, and every one of them
produces a script that errors or can be exploited on a current server:

1. **Bank goes negative.** QBCore's `RemoveMoney('bank', ...)` succeeds down to
   `MinusLimit` (-5000); qbx_core's `dontAllowMinus` covers only cash and
   crypto, so in Qbox it succeeds with no floor at all. The prompts' Qbox
   guard gated a bank purchase on the boolean alone — a broke player bought
   anything. The official qbx_properties `buyProperty` has the same bug.
2. **ESX removals never check the balance.** `removeAccountMoney` subtracts
   and returns `true` (nothing under ox_inventory) — the prompts said ESX
   "returns nothing". The balance-first gate they prescribed was right; the
   reason is now stated correctly.
3. **qb-inventory's RemoveItem adds items for a negative count** (`have <
   amount` passes for -5, then `amount - (-5)`).
4. **Society money moved to qb-banking.** qb-management's only exports are
   client menu hooks; `exports['qb-management']:AddMoney` is a runtime error.
   Qbox society money is Renewed-Banking's; qbx_management has none either.
5. **Live QBCore player data arrives as `QBCore:Client:OnPlayerUpdated(key,
   val)`.** `QBCore:Player:SetPlayerData` now fires only on a full sync, so a
   HUD listening to it alone never sees money change.
6. **The build prompt told ESX and Qbox builds to depend on qb-core** (its
   OneSync line was `dependencies { 'qb-core', '/onesync' }`).
7. ESX Legacy has `job.onDuty` (the planner said vanilla ESX has none),
   `setJob` ignores an invalid job silently, `ESX.Progressbar` does not block,
   `lib.callback.await`'s second argument is a delay, qbx_vehiclekeys takes
   the vehicle entity, not the plate.

The build profiles (`backend/script_prompt.py`), the API reference and the
cross-framework money rule (`ai/prompts/scriptforge_system.md`, also sliced
into the planner) and the planner's ECONOMIC/JOB-GATED templates
(`ai/prompt_builder_spec.py`) now carry the verified versions.

## What the corpus did to the verification pipeline

Working code is a test of the verifier: every compile error it reports there
is the verifier's bug, and so is any critical finding on correct code.

| | Before | After |
|---|---|---|
| Lua reported as not compiling (blocking: retried, refused uncharged) | 20 files | 0 |
| critical findings | 128 | 96 |

- CfxLua safe indexing `a?[k]` was not rewritten for the Lua 5.4 compiler
  (qbx_core, ox_inventory, ox_doorlock, qb-target ship it).
- The manifest call form `server_scripts({ ... })` / `game("gta5")` that
  esx_core uses was not read.
- Correct money movement was critical: deposits, withdrawals, transfers and
  gifts funded by the caller, balance-checked ESX removals, prices from a
  lookup helper or a database row, players from a `getPlayer(src)` helper,
  role checks inside predicate helpers, config-group commands.
- New rule `purchase-without-balance-check` (item 1 above); negative
  client counts into `RemoveItem` are high, not medium.
- Closed false negatives: a society withdrawal with no boss check, a client
  price passed through a helper.

What remains critical/high in the corpus is real: client-chosen prices and
payouts, unchecked seizures and robberies, SQL built from client input, and
library loaders using `load()`.

## Designs

Screenshots looked at (the cfx.re forum, Imgur, Tebex and Discord image hosts
are blocked from the research environment, so these are the ones shipped in
GitHub repositories, plus official UIs rendered headless with sample data):
v-hud (apex and square themes), nexus-ui (garage, garage as a phone app,
vehicle HUD), micaOS (phone, tablet, bank), gd_hud2, esx_progressbar,
esx_textui. Patterns that made the strong ones read as premium went into
`ai/prompts/nui_design.md` (Craft): a store header with the paying balance,
an accent-tinted selected row, status pills, a primary button that names the
outcome and the price ("Buy for $28,000"), a segmented RPM row whose last
segments turn critical, a framed gear, E/F fuel bar, dash lamps lit only by
real state, a tick-strip compass; and a lime accent option for CLEAN MINIMAL.
The weak ones confirmed the defaults the module already bans: micaOS's
violet-to-blue balance card, gd_hud2's indigo pill bars.
