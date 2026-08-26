# Generated scripts — test report

Three FiveM resources generated through the live RP Forge stack (ScriptForge,
**Advanced / Opus** tier, QBCore) on 2026-08-25, then checked.

| Resource | Files | Static checks | Loads on a FiveM runtime | Manual review |
|---|---|---|---|---|
| `rpf_bankheist` | 9 | PASS | PASS | 1 exploit (fixed), 1 design gap (open) |
| `rpf_hud` | 9 | PASS | PASS | clean |
| `rpf_mdt` | 9 | PASS | PASS | clean |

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

All three resources pass all of it.

## Runtime testing

Two further things were done after the first pass.

**The SQL schemas were imported into a real MariaDB.** All three
`sql/install.sql` files applied cleanly against MySQL 10.11 — the generated DDL
is valid, and the tables it creates are the ones the Lua goes on to query.

**The server-side Lua was executed** against `backend/tools/fivem_harness.lua`,
a stub of the FiveM server runtime (qb-core exports, ox_lib callbacks, oxmysql,
`Citizen.SetTimeout`, `vector3`, the implicit `source`). This runs the real
handler bodies, so events can be fired and their effects asserted on:

```
lua5.4 backend/tools/test_resources_load.lua      # all 3 load, handlers register
lua5.4 backend/tools/test_bankheist_server.lua    # heist behaviour + the exploit
```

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

## What is still NOT tested — read this before shipping

**No client-side code has ever run.** Client scripts only load when a real
player connects, and there was no GTA V client, so nothing here proves:

- that the NUI renders, that the heist minigame is winnable, or that the HUD draws
- that the vault coordinates in `config.lua` point at the real Pacific Standard door
- that the MDT opens in game and its tabs populate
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

**This is the one place the shipped resource differs from what the AI
generated.** Everything else in all three resources is untouched model output.

### 2. `rpf_bankheist` — the crew split never actually splits (OPEN — your call)

The brief asked for the payout to be split across the crew. `activeCrew` only
ever gains the player who started the heist (`activeCrew[src] = true` in
`ps_heist:attemptStart`), so `crewCount` is always 1 and `sharePerPlayer` is
the full `math.random(Config.PayoutMin, Config.PayoutMax)`. Everything else
about the heist works as described; joining a crew was simply never
implemented. Either add a crew-join event or drop the split from the design. The test suite
reports this as a `GAP` rather than a failure, since it is an unimplemented
feature rather than a defect, and which way to resolve it is a design decision.

### 3. `rpf_hud`, `rpf_mdt` — no issues found

The MDT re-authorises **every** callback server-side via
`getAuthorisedOfficer`, type-checks its inputs, and uses parameterised SQL
throughout — no injection surface and no NUI-trusted writes. The HUD clamps
`scale` to 0.7–1.3, coerces its booleans, and writes with a prepared statement.

## Dependencies these resources expect

All three assume `qb-core`, `ox_lib` and `oxmysql`. Import each resource's
`sql/install.sql` before first start.
