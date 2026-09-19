--[[ Runs rpf_bankheist/server.lua against the FiveM harness and asserts on the
     real handler behaviour. Run: lua5.4 backend/tools/test_bankheist_server.lua ]]

package.path = "/home/user/rpforge/backend/tools/?.lua;" .. package.path
local H = require("fivem_harness")
local RES = "/home/user/rpforge/generated/rpf_bankheist"

local pass, fail, gaps = 0, 0, 0
local function check(name, ok, detail)
  if ok then pass = pass + 1; print(("  PASS  %s"):format(name))
  else fail = fail + 1; print(("  FAIL  %s%s"):format(name, detail and ("  -> " .. detail) or "")) end
end
-- A documented design gap: the generated resource simply never implemented
-- this, so it is reported loudly but does not fail the run. Deciding whether
-- to build it or drop it from the design is the author's call.
local function gap(name, ok, detail)
  if ok then pass = pass + 1; print(("  PASS  %s"):format(name))
  else gaps = gaps + 1; print(("  GAP   %s%s"):format(name, detail and ("  -> " .. detail) or "")) end
end

local function boot()
  H.reset()
  H.load(RES, "config.lua")
  H.load(RES, "server.lua")
end

print("\n=== rpf_bankheist/server.lua ===")

-- 1. It loads at all.
local ok, err = pcall(boot)
check("server.lua loads without error", ok, err)
if not ok then print("\naborting: cannot load"); os.exit(1) end

-- 2. Handlers registered.
for _, e in ipairs({ "ps_heist:attemptStart", "ps_heist:minigameSuccess",
                     "ps_heist:minigameFailed", "ps_heist:drillComplete",
                     "ps_heist:grabLoot" }) do
  check("registers " .. e, H.handlers[e] ~= nil)
end

-- 3. Cop requirement is enforced.
boot()
H.addPlayer(1, { items = { thermite = 1 } })
H.state.db.nextSingle = nil
H.fire("ps_heist:attemptStart", 1)
local started = false
for _, e in ipairs(H.state.clientEvents) do
  if e.event == "ps_heist:startMinigame" then started = true end
end
check("blocks start with 0 police online", not started)

-- 4. With 4 cops + thermite it starts, and dispatch fires.
boot()
H.addPlayer(1, { items = { thermite = 1 } })
for i = 2, 5 do H.addPlayer(i, { job = "police", onduty = true }) end
H.state.db.nextSingle = nil
H.fire("ps_heist:attemptStart", 1)
local startedOK, dispatch = false, false
for _, e in ipairs(H.state.clientEvents) do
  if e.event == "ps_heist:startMinigame" then startedOK = true end
  if e.event == "ps_heist:policeBlip" then dispatch = true end
end
check("starts with thermite + 4 police", startedOK)
check("fires police dispatch on start", dispatch)
check("consumes the thermite", (H.state.removedItems[1].thermite or 0) == 1)

-- 5. THE EXPLOIT: can a client farm ps_heist:grabLoot indefinitely?
--    Drive the happy path to the loot stage, then spam the event the way a
--    modded client could, and watch the dirty money.
H.fire("ps_heist:minigameSuccess", 1)
H.fire("ps_heist:drillComplete", 1)
local afterDrill = H.state.money[1].black_money

local GRABS = 200
for _ = 1, GRABS do
  H.fire("ps_heist:grabLoot", 1)
  H.advance(400)          -- clear the 300ms debounce between calls
end
local farmed = H.state.money[1].black_money - afterDrill

-- Config.LootStacks is 6, so at most 6 stacks of pay should ever be granted.
local perStack = math.floor(math.max(Config.PayoutMin, 1) / Config.LootStacks)
local maxLegit = Config.PayoutMax          -- generous ceiling: one full payout
check(("grabLoot is capped (got $%d from %d calls, ceiling $%d)")
        :format(farmed, GRABS, maxLegit),
      farmed <= maxLegit,
      farmed > maxLegit and "UNCAPPED — money can be farmed indefinitely" or nil)

-- 6. Crew split: does more than the initiator ever get paid?
boot()
H.addPlayer(1, { items = { thermite = 1 } })
H.addPlayer(9, {})                          -- a second "crew member"
for i = 2, 5 do H.addPlayer(i, { job = "police", onduty = true }) end
H.state.db.nextSingle = nil
H.fire("ps_heist:attemptStart", 1)
H.fire("ps_heist:minigameSuccess", 1)
H.fire("ps_heist:drillComplete", 1)
H.fire("ps_heist:grabLoot", 9)
gap("a non-initiator can collect a crew share",
      (H.state.money[9].black_money or 0) > 0,
      "crew split never pays anyone but the initiator")

-- 7. THE SECOND DOOR: grabsLeft is the fix from d6528af, but which handler
--    grants it? ps_heist:drillComplete — and that handler's only guard is
--    activeCrew[src], which is still true while the player has stacks left.
--    A modded client can re-fire it between grabs and reset its own budget.
--
--    Test 5 above never caught this because it fires drillComplete exactly
--    once and then spams only the handler that was patched. Testing the path
--    you just fixed is not testing the resource.
boot()
H.addPlayer(1, { items = { thermite = 1 } })
for i = 2, 5 do H.addPlayer(i, { job = "police", onduty = true }) end
H.state.db.nextSingle = nil
H.fire("ps_heist:attemptStart", 1)
H.fire("ps_heist:minigameSuccess", 1)
H.fire("ps_heist:drillComplete", 1)

local before = H.state.money[1].black_money
local REPEATS = 200
for _ = 1, REPEATS do
  H.fire("ps_heist:drillComplete", 1)     -- re-grants Config.LootStacks
  H.fire("ps_heist:grabLoot", 1)
  H.advance(400)
end
local farmedViaDrill = H.state.money[1].black_money - before

check(("re-firing drillComplete cannot re-grant loot stacks (got $%d from %d rounds, ceiling $%d)")
        :format(farmedViaDrill, REPEATS, Config.PayoutMax),
      farmedViaDrill <= Config.PayoutMax,
      farmedViaDrill > Config.PayoutMax
        and "UNCAPPED — drillComplete resets grabsLeft with no guard" or nil)

-- 8. drillComplete must also be unreachable without the minigame. Today its
--    only precondition is activeCrew[src], which attemptStart alone sets, so
--    the minigame can be skipped outright.
boot()
H.addPlayer(1, { items = { thermite = 1 } })
for i = 2, 5 do H.addPlayer(i, { job = "police", onduty = true }) end
H.state.db.nextSingle = nil
H.fire("ps_heist:attemptStart", 1)
H.fire("ps_heist:drillComplete", 1)        -- note: no minigameSuccess
local spawnedLoot = false
for _, e in ipairs(H.state.clientEvents) do
  if e.event == "ps_heist:spawnLoot" then spawnedLoot = true end
end
check("drillComplete without minigameSuccess does not spawn loot",
      not spawnedLoot,
      spawnedLoot and "the minigame can be skipped entirely" or nil)

print(("\n%d passed, %d failed, %d known gaps\n"):format(pass, fail, gaps))
os.exit(fail == 0 and 0 or 1)
