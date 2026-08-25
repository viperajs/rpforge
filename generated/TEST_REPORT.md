# Generated scripts — test report

Three FiveM resources generated through the live RP Forge stack (ScriptForge,
**Advanced / Opus** tier, QBCore) on 2026-08-25, then checked.

| Resource | Files | Static checks | Manual review |
|---|---|---|---|
| `rpf_bankheist` | 9 | PASS | 1 exploit, 1 spec deviation — see below |
| `rpf_hud` | 9 | PASS | clean |
| `rpf_mdt` | 9 | PASS | clean |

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

## What was NOT tested — read this before shipping

**None of these scripts has been run on a FiveM server.** There was no FXServer
and no GTA V client in the environment that produced them, so nothing here
proves:

- that the resource starts, or that `ensure` succeeds
- that any client-side code works (client Lua only loads when a real player connects)
- that the NUI renders, that the heist minigame is winnable, or that the HUD draws
- that the SQL schemas import cleanly against a real MySQL instance
- that the QBCore/ox_lib/oxmysql exports called actually exist in *your* versions

Static analysis catches syntax and known-bad patterns. It cannot catch a wrong
export name, a bad coordinate, or a broken game loop. Treat these as
**ready-to-test**, not ready-to-ship.

## Findings from manual review

### 1. `rpf_bankheist` — loot grabbing can be farmed indefinitely (exploit)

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

**Fix:** track claims server-side and clear the crew entry when spent —

```lua
local grabsLeft = {}   -- src -> stacks this player may still claim
-- in ps_heist:drillComplete, after computing sharePerPlayer:
grabsLeft[src] = Config.LootStacks
-- in ps_heist:grabLoot, after the activeCrew check:
if (grabsLeft[src] or 0) <= 0 then return end
grabsLeft[src] = grabsLeft[src] - 1
if grabsLeft[src] == 0 then activeCrew[src] = nil end
```

Clear `grabsLeft[src]` in the existing `playerDropped` handler too.

### 2. `rpf_bankheist` — the crew split never actually splits

The brief asked for the payout to be split across the crew. `activeCrew` only
ever gains the player who started the heist (`activeCrew[src] = true` in
`ps_heist:attemptStart`), so `crewCount` is always 1 and `sharePerPlayer` is
the full `math.random(Config.PayoutMin, Config.PayoutMax)`. Everything else
about the heist works as described; joining a crew was simply never
implemented. Either add a crew-join event or drop the split from the design.

### 3. `rpf_hud`, `rpf_mdt` — no issues found

The MDT re-authorises **every** callback server-side via
`getAuthorisedOfficer`, type-checks its inputs, and uses parameterised SQL
throughout — no injection surface and no NUI-trusted writes. The HUD clamps
`scale` to 0.7–1.3, coerces its booleans, and writes with a prepared statement.

## Dependencies these resources expect

All three assume `qb-core`, `ox_lib` and `oxmysql`. Import each resource's
`sql/install.sql` before first start.
