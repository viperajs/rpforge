# Generated scripts — test report

Three FiveM resources generated through the live RP Forge stack (ScriptForge,
**Advanced / Opus** tier, QBCore) on 2026-08-25, then checked.

> **Corrected on 2027-01-01.** This report first said PASS for both heists and
> "clean" for the HUD. That was wrong: as generated, neither heist could be
> started in the game, the ESX one could not have been started even then, and
> the HUD never loaded a player's saved settings. See
> [What the first report missed](#what-the-first-report-missed). The resources
> are fixed; the files as the model wrote them are kept in
> `backend/tests/fixtures/as_generated/`.

| Resource | Files | As generated | Now |
|---|---|---|---|
| `rpf_bankheist` | 9 | **Broken**: 1 error that stops it, 2 payout exploits, 1 loot bug | Fixed, 1 design gap open |
| `rpf_bankheist_esx` | 9 | **Broken**: the same, and 2 more from the conversion | Fixed, same gap open |
| `rpf_hud` | 9 | **Broken**: saved settings never loaded on joining | Fixed |
| `rpf_mdt` | 9 | No defect found | Unchanged |

"Fixed" means the resource's own Lua passes
`backend/tests/test_generated_resources.py`, which plays the server and the
client scripts against stand-ins for the framework and the game. None of it has
run in the game itself.

Real Anthropic spend for the three generations: **$1.39**. Credits charged by
RP Forge itself: 12 (3 × Advanced).

## What "static checks" actually covers

Run with `python3 backend/tools/fivem_lint.py generated/*`:

- `luac5.4 -p` on every `.lua` — real Lua syntax errors
- `node --check` on every `.js` — real NUI script syntax errors
- `json.loads` on every `.json`
- `script_validator.validate_script_files` — `game 'gta5'`, bare `SetTimeout`,
  duplicate framework locals, Qbox idioms, non-atomic SQL decrements, …
- `find_missing_manifest_files` — every file the manifest declares exists
- `find_incomplete_files` — no file ends mid-construct

All three resources passed all of it, **and that was not enough**: none of
these checks knows which functions FiveM has, which columns a table has, or
which events come from the server. `security_scan.py` now checks all three
(`native-unknown`, `sql-column-missing`, `net-event-not-registered`).

## What the first report missed

Found by the FiveM-Forge trial (2026-12-30), which ran the resources on a
simulated server and client, except where noted.

| Where | What was wrong | Fix |
|---|---|---|
| Both heists, `client.lua` | `SetTextProminent` is not a FiveM native. The prompt at the vault threw an error as soon as a player came close, so **the heist could not be started** | `SetTextProportional` |
| `rpf_bankheist_esx`, `server.lua` | The converter asked for the column `identifier`; `sql/install.sql` still created `citizenid`. MySQL refuses the query, so **the heist could not start on ESX at all** | The `.sql` creates `identifier` |
| `rpf_bankheist_esx`, `server.lua` | The thermite was counted, a query waited, then it was taken. Two requests at once started two heists for one thermite | Counted again after the query |
| Both heists, `server.lua` | `ps_heist:drillComplete` could be sent again and filled the loot up each time: $237,685 from one heist, where the most it should pay is $40,000. It could also be sent without playing the minigame | Each step is accepted once, in order |
| Both heists, `client.lua` | Found while fixing the rest: the six stacks lie within reach of each other, so one press of E took all of them, and the server, which takes one grab per 300 ms, paid for one. **An honest player got about a sixth of the loot** | One press takes one stack |
| Both heists, `server.lua` | Reported by our own check (`reward-no-distance-or-cooldown`): loot could be taken from anywhere on the map once the vault was open | The server checks the distance to the vault |
| Both heists, `client.lua` | Stopping the resource left the cash props, the police blip and the mouse cursor behind | Cleaned up in `onResourceStop` |
| `rpf_hud`, `client.lua` | `AddEventHandler` alone for `QBCore:Client:OnPlayerLoaded`. qb-core sends it from the server and FiveM drops it unless the resource registers it, so **saved settings were not loaded when a player joined** | `RegisterNetEvent` |

## Runtime testing

Two further things were done after the first pass.

**The SQL schemas were imported into a real MariaDB.** All three
`sql/install.sql` files applied cleanly against MySQL 10.11 — the generated DDL
is valid. This report also said that the tables are the ones the Lua goes on to
query; for the ESX heist's columns that was not true (see above).

**The server-side Lua was executed** against `backend/tools/fivem_harness.lua`,
a stub of the FiveM server runtime (qb-core exports, ox_lib callbacks, oxmysql,
`Citizen.SetTimeout`, `vector3`, the implicit `source`). This runs the real
handler bodies, so events can be fired and their effects asserted on:

```
lua5.4 backend/tools/test_resources_load.lua      # all 3 load, handlers register
lua5.4 backend/tools/test_bankheist_server.lua    # heist behaviour + the exploit
```

Since 2027-01-01 `backend/tests/test_generated_resources.py` runs with the
backend suites. It also plays the **client** scripts, lets a query take time (so
two requests can overlap), and drops a server event nobody registered, as FiveM
does. Every test in it but two failed on the resources as they were generated.

All three resources load cleanly and register their handlers
(bankheist 6, hud 2, mdt 7). The heist's legitimate gates all behave: it
refuses to start with no police online, starts with thermite plus four
officers, fires the police dispatch, and consumes the thermite.

**A real FXServer boot was attempted and could not complete here.** The licence
key authenticates and all 23 resources are found, but the server dies at
`Could not bind on 127.0.0.1:30120`: this kernel has no IPv6 stack
(no `/proc/net/if_inet6`), and FXServer creates AF_INET6 sockets for its
endpoints even on IPv4 addresses. That is an environment limit, not a fault in
the scripts — on any normal host the boot would proceed.

## NUI testing (the client-side UI)

FiveM's NUI is a Chromium browser, which is the one piece of the client side
that *can* be exercised without the game. `backend/tools/nui_harness.js` stubs
what FiveM injects into an NUI page — `GetParentResourceName()` and the
`fetch`-based callback bridge — so each resource's `html/` can be loaded,
driven with the same messages `client.lua` posts, and its callbacks captured.

```
node backend/tools/test_nui_heist.js     # plays the vault minigame, 13 assertions
node backend/tools/record_nui.js <slug>  # records the UI being used
```

All three NUIs load with **zero JavaScript errors**, and:

- **The vault minigame is winnable.** It opens on `{action:'open'}`, builds the
  5x5 grid, marks the node columns, rejects a disconnected path and decrements
  the attempt counter, clears the selection, accepts a genuinely connected
  path, posts `minigameResult {success:true}` back to the resource, and closes.
  13/13 assertions pass.
- **The HUD renders and animates** — six status rings plus the vehicle panel
  with speedometer, fuel, engine and seatbelt. Note `updateVehicle()` requires
  `v.driving` and `v.unit`; the panel stays hidden without them.
- **The MDT works end to end** — citizen search renders cards with licences,
  criminal record and registered vehicles (including the STOLEN flag), plate
  lookup, the incident-report list and filing form, and active warrants with
  Mark as Served.

Recordings of all three are in `promo/nui-demos/`.

## What is still NOT tested — read this before shipping

**No client-side Lua has run in the game**, only against stand-ins (the heists
and the HUD; the MDT's has not run at all), and the NUI was driven by mocked
data rather than a live server. Nothing here proves:

- that the vault coordinates in `config.lua` point at the real Pacific Standard door
- that `client.lua` opens the NUI at the right moment, or handles the result
- that the ped/prop/blip natives the client uses behave as intended
- that any of the client/server round trips behave under real latency

The harness mocks qb-core and ox_lib, so it proves the code *calls* those APIs
in a shape that runs — not that it matches the exact version on your server.
Treat these as **ready-to-test on your own dev server**, not ready-to-ship.

## Findings from manual review

### 1. `rpf_bankheist` — loot grabbing could be farmed indefinitely (FIXED)

**Confirmed by execution, then fixed.** Driving the resource to the loot stage
and firing `ps_heist:grabLoot` 200 times (spacing each call past the 300 ms
debounce) paid out **$978,400** of dirty money against a maximum legitimate
payout of $40,000 — unbounded, and linear in the number of calls. After the fix
the same 200 calls pay ~$18-25k: six stacks, then nothing.

The original defect:

`server.lua`'s `ps_heist:grabLoot` handler pays out on every call and never
counts how many times a player has claimed:

```lua
RegisterNetEvent('ps_heist:grabLoot', function()
    local src = source
    if not activeCrew[src] then return end
    if grabCooldown[src] then return end
    grabCooldown[src] = true
    Citizen.SetTimeout(300, function() grabCooldown[src] = nil end)
    ...
    player.Functions.AddMoney('black_money', stackValue, 'pacific-standard-heist')
end)
```

`client.lua` only ever fires this once per spawned stack (`Config.LootStacks`,
6), but a modded client can trigger the net event directly. `activeCrew[src]`
is never cleared after the loot is exhausted, and the 300 ms debounce only
limits *rate*, not *total*. A cheater can call it every 300 ms forever and mint
unlimited dirty money.

**The fix, applied to `server.lua`:** a per-player claim counter granted when
the loot spawns, decremented on each grab, closing the run out when spent —
and cleared alongside the other per-player state in `playerDropped`.

```lua
local grabsLeft = {}   -- src -> stacks this player may still claim
-- ps_heist:drillComplete, after computing sharePerPlayer:
grabsLeft[src] = Config.LootStacks
-- ps_heist:grabLoot, before the debounce:
if (grabsLeft[src] or 0) <= 0 then return end
grabsLeft[src] = grabsLeft[src] - 1
if grabsLeft[src] <= 0 then activeCrew[src] = nil end
```

Note the declaration must sit with `activeCrew` at the top of the file, not
beside `grabCooldown` lower down — `ps_heist:drillComplete` writes to it, and a
`local` declared after that handler is still `nil` when it runs. The first
attempt at this patch made exactly that mistake and the harness caught it.

This was not the whole of it: `drillComplete` itself could be sent again and
handed out six new stacks each time. Fixed on 2027-01-01.

**The heists and the HUD are no longer untouched model output**; the files as
generated (with this first fix in them) are in
`backend/tests/fixtures/as_generated/`. `rpf_mdt` is unchanged.

### 2. `rpf_bankheist` — the crew split never actually splits (OPEN — your call)

The brief asked for the payout to be split across the crew. `activeCrew` only
ever gains the player who started the heist (`activeCrew[src] = true` in
`ps_heist:attemptStart`), so `crewCount` is always 1 and `sharePerPlayer` is
the full `math.random(Config.PayoutMin, Config.PayoutMax)`. Everything else
about the heist works as described; joining a crew was simply never
implemented. Either add a crew-join event or drop the split from the design. The test suite
reports this as a `GAP` rather than a failure, since it is an unimplemented
feature rather than a defect, and which way to resolve it is a design decision.

The server also does not check how long the drilling took: a modded client can
report it done at once. It is still one drill, for one payout.

### 3. `rpf_hud`, `rpf_mdt`

The review found no issue in either. It missed the HUD's settings not loading
(see above). What it did check still holds:

The MDT re-authorises **every** callback server-side via
`getAuthorisedOfficer`, type-checks its inputs, and uses parameterised SQL
throughout — no injection surface and no NUI-trusted writes. The HUD clamps
`scale` to 0.7–1.3, coerces its booleans, and writes with a prepared statement.

## Dependencies these resources expect

All three assume `qb-core`, `ox_lib` and `oxmysql`. Import each resource's
`sql/install.sql` before first start.

## Framework conversion — QBCore → ESX

`generated/rpf_bankheist_esx/` is the bank heist run back through RP Forge's
Framework Converter as a whole-resource paste (8 delimited files in, 9 out —
it adds its own README). Advanced tier, **4 credits, one charge**, **$0.531**
of real Anthropic spend.

Checked rather than assumed:

| Check | Result |
|---|---|
| `fivem_lint.py` | PASS |
| QBCore idioms remaining in code | **none** (the only `QBCore` string is the README's own title) |
| ESX idioms present | `es_extended` ×4, `ESX` ×13, `xPlayer` ×11 |
| `sql/install.sql` vs source | byte-identical — listed here as a pass, and it was **the defect**: the Lua had renamed the column |
| Loads + behaves on an ESX runtime | 11/11 (`backend/tools/test_convert_esx.lua`), on a stand-in database that answers any query |

The framework calls were converted throughout:

```lua
exports['qb-core']:GetCoreObject()        -->  exports['es_extended']:getSharedObject()
player.Functions.GetItemByName(item)      -->  xPlayer.getInventoryItem(item)
player.Functions.AddMoney('black_money')  -->  xPlayer.addAccountMoney('black_money')
dependencies { 'qb-core' }                -->  dependencies { 'es_extended' }
```

Notably the `grabsLeft` loot-claim counter — the fix for the money dupe in
finding 1 — survived the conversion intact, comment and all, and the ESX suite
re-proves the cap holds (200 grab calls pay $36,396 against a $40,000 ceiling).

The converter's rules now say that a column renamed in the Lua is renamed in the
`.sql` files too, and `sql-column-missing` sends a conversion that does not
back for correction.

`test_convert_esx.lua` stubs ESX (`GetResourceState`, `getSharedObject`,
`ESX.GetPlayerFromId`, `ESX.GetExtendedPlayers`, and the `xPlayer` money/item
methods) on top of the same harness, so the converted code runs through the
identical scenarios the QBCore original passes.

## Deploy to Server — what was exercised

Filming the deploy flow required draining the queue, which on a real setup is
the companion resource's job. `scratchpad/mock_companion.py` stands in for it,
speaking the same three endpoints (`/deploy/pending`, `/deploy/files/{id}`,
`/deploy/status/{id}`) with the same path and size rules server.lua enforces.

Exercised for real: pairing, the code exchange, queueing, the status moving
`queued → installing → action_required`, and the file payload — 9 files,
22,174 bytes, staged under `deployed/a-pacific-standard-bank/`. The slug is
24 chars with no `rpforge_` prefix, matching `deploy.slugify_resource`.

**Deploying cost 0 credits** — the balance was 84 before and after, confirming
nothing in `/deploy/*` touches the credit ledger.

**Still unverified:** the companion resource itself. Nothing here ran
`server.lua` in a FiveM Lua runtime, so `SaveResourceFile` behaviour, the
sandbox's filesystem permissions and the resource scanner are all as
un-exercised as before. The stand-in proves the *server-side API contract*, not
the FiveM side.
