--[[ Loads the ESX conversion of the heist against the FiveM harness, with ESX
     stubbed in place of qb-core, and runs the same behavioural checks the
     QBCore original passes. A conversion that parses but does not run is not a
     conversion. Run: lua5.4 backend/tools/test_convert_esx.lua ]]

package.path = "/home/user/rpforge/backend/tools/?.lua;" .. package.path
local H = require("fivem_harness")
local RES = "/home/user/rpforge/generated/rpf_bankheist_esx"

local pass, fail = 0, 0
local function check(name, ok, detail)
  if ok then pass = pass + 1; print(("  PASS  %s"):format(name))
  else fail = fail + 1; print(("  FAIL  %s%s"):format(name, detail and ("  -> " .. detail) or "")) end
end

-- ESX-shaped player on top of the harness's state, so money and items stay
-- observable through the same tables the QBCore suite inspects.
local function esxPlayer(src, opts)
  local p = H.addPlayer(src, opts)
  local S = H.state
  return {
    source = src,
    identifier = "char1:" .. src,
    job = { name = opts.job or "unemployed", grade = opts.grade or 0,
            grade_name = opts.gradeName or (opts.job or "unemployed"),
            onDuty = opts.onduty ~= false },
    getInventoryItem = function(name)
      local n = (opts.items or {})[name]
      return { name = name, count = n or 0, amount = n or 0 }
    end,
    removeInventoryItem = function(name, amount)
      local have = (opts.items or {})[name] or 0
      if have < amount then return false end
      opts.items[name] = have - amount
      S.removedItems[src][name] = (S.removedItems[src][name] or 0) + amount
      return true
    end,
    addAccountMoney = function(account, amount)
      S.money[src][account] = (S.money[src][account] or 0) + amount
      return true
    end,
    addInventoryItem = function() return true end,
  }
end

local players = {}
local function boot()
  H.reset()
  players = {}
  GetResourceState = function() return 'started' end
  local ESX = {
    GetPlayerFromId = function(src) return players[src] end,
    GetExtendedPlayers = function()
      local out = {}
      for _, p in pairs(players) do out[#out + 1] = p end
      return out
    end,
  }
  -- exports['es_extended']:getSharedObject()
  exports = setmetatable({}, { __index = function() return {
      getSharedObject = function() return ESX end,
      GetCoreObject = function() return ESX end,
  } end })
  H.load(RES, "config.lua")
  H.load(RES, "server.lua")
end

print("\n=== rpf_bankheist_esx/server.lua (converted QBCore -> ESX) ===")

local ok, err = pcall(boot)
check("converted server.lua loads on an ESX runtime", ok, err)
if not ok then print("\naborting"); os.exit(1) end

for _, e in ipairs({ "ps_heist:attemptStart", "ps_heist:minigameSuccess",
                     "ps_heist:minigameFailed", "ps_heist:drillComplete",
                     "ps_heist:grabLoot" }) do
  check("registers " .. e, H.handlers[e] ~= nil)
end

-- Cop gate still enforced after conversion.
boot()
players[1] = esxPlayer(1, { items = { thermite = 1 } })
H.state.db.nextSingle = nil
H.fire("ps_heist:attemptStart", 1)
local started = false
for _, e in ipairs(H.state.clientEvents) do
  if e.event == "ps_heist:startMinigame" then started = true end
end
check("still blocks start with 0 police online", not started)

-- Happy path pays out through the ESX money API.
boot()
players[1] = esxPlayer(1, { items = { thermite = 1 } })
for i = 2, 5 do players[i] = esxPlayer(i, { job = "police", onduty = true }) end
H.state.db.nextSingle = nil
H.fire("ps_heist:attemptStart", 1)
local go, dispatch = false, false
for _, e in ipairs(H.state.clientEvents) do
  if e.event == "ps_heist:startMinigame" then go = true end
  if e.event == "ps_heist:policeBlip" then dispatch = true end
end
check("starts with thermite + 4 police", go)
check("still fires police dispatch", dispatch)
check("consumes the thermite via ESX inventory", (H.state.removedItems[1].thermite or 0) == 1)

-- The security fix must have survived the conversion.
H.fire("ps_heist:minigameSuccess", 1)
H.fire("ps_heist:drillComplete", 1)
local before = H.state.money[1].black_money or 0
for _ = 1, 200 do H.fire("ps_heist:grabLoot", 1); H.advance(400) end
local farmed = (H.state.money[1].black_money or 0) - before
check(("loot cap survived conversion (got $%d from 200 calls, ceiling $%d)")
        :format(farmed, Config.PayoutMax),
      farmed <= Config.PayoutMax,
      farmed > Config.PayoutMax and "UNCAPPED after conversion" or nil)

-- The converted resource inherits the ORIGINAL's flaws too. drillComplete is
-- what grants the loot budget, so if it can be re-fired the grabsLeft counter
-- resets and the farm is open again — through a different handler than the one
-- the check above spams. On ESX this pays for real: addAccountMoney('black_money')
-- is a valid ESX account, unlike the QBCore original's AddMoney('black_money').
boot()
players[1] = esxPlayer(1, { items = { thermite = 1 } })
for i = 2, 5 do players[i] = esxPlayer(i, { job = "police", onduty = true }) end
H.state.db.nextSingle = nil
H.fire("ps_heist:attemptStart", 1)
H.fire("ps_heist:minigameSuccess", 1)
H.fire("ps_heist:drillComplete", 1)

local drillBefore = H.state.money[1].black_money or 0
for _ = 1, 200 do
  H.fire("ps_heist:drillComplete", 1)
  H.fire("ps_heist:grabLoot", 1)
  H.advance(400)
end
local drillFarmed = (H.state.money[1].black_money or 0) - drillBefore
check(("re-firing drillComplete cannot re-grant stacks (got $%d from 200 rounds, ceiling $%d)")
        :format(drillFarmed, Config.PayoutMax),
      drillFarmed <= Config.PayoutMax,
      drillFarmed > Config.PayoutMax
        and "UNCAPPED — drillComplete resets grabsLeft with no guard" or nil)

print(("\n%d passed, %d failed\n"):format(pass, fail))
os.exit(fail == 0 and 0 or 1)
