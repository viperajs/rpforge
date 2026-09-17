--[[ Minimal FiveM server-runtime stub.

    FXServer cannot boot in every environment (it needs an IPv6 stack for its
    endpoints), and even where it does boot, client scripts only load when a
    real player connects. This harness loads a resource's SERVER lua against
    mocked natives so the server-side logic can be executed and asserted on:
    events can be fired, handlers run, and money/database effects are observable.

    It is not a FiveM emulator. It covers the natives our generated resources
    actually call, and it deliberately does NOT sandbox anything — the point is
    to run the real handler bodies.
]]

local M = {}

-- ── vector3 ────────────────────────────────────────────────────────────────
local vec = {}
vec.__index = vec
function vec.__sub(a, b) return setmetatable({x=a.x-b.x, y=a.y-b.y, z=a.z-b.z}, vec) end
function vec.__len(a) return math.sqrt(a.x*a.x + a.y*a.y + a.z*a.z) end
-- Lua 5.4 honours __len for tables, but #v on a table with __sub still needs
-- the metamethod present on the RESULT of the subtraction, which it is.
function vector3(x, y, z) return setmetatable({x=x, y=y, z=z}, vec) end

-- ── state the tests inspect ────────────────────────────────────────────────
M.state = {
  players = {},            -- src -> player object
  clientEvents = {},       -- recorded TriggerClientEvent calls
  money = {},              -- src -> {black_money = n}
  removedItems = {},       -- src -> {item -> count}
  db = { rows = {}, queries = {} },
  timers = {},             -- pending Citizen.SetTimeout callbacks
  gameTimer = 0,
}
local S = M.state

-- ── player factory ─────────────────────────────────────────────────────────
function M.addPlayer(src, opts)
  opts = opts or {}
  S.money[src] = { black_money = 0, cash = 0 }
  S.removedItems[src] = {}
  local p
  p = {
    PlayerData = {
      source = src,
      citizenid = opts.citizenid or ("CID" .. src),
      charinfo = { firstname = "Test", lastname = "Player" .. src },
      job = {
        name = opts.job or "unemployed",
        type = opts.jobType or opts.job or "unemployed",
        onduty = opts.onduty ~= false,
        grade = { level = opts.grade or 0 },
      },
    },
    Functions = {
      GetItemByName = function(name)
        local n = (opts.items or {})[name]
        if not n or n <= 0 then return nil end
        return { name = name, amount = n }
      end,
      RemoveItem = function(name, amount)
        local have = (opts.items or {})[name] or 0
        if have < amount then return false end
        opts.items[name] = have - amount
        S.removedItems[src][name] = (S.removedItems[src][name] or 0) + amount
        return true
      end,
      AddMoney = function(kind, amount, reason)
        S.money[src][kind] = (S.money[src][kind] or 0) + amount
        return true
      end,
      RemoveMoney = function(kind, amount)
        S.money[src][kind] = (S.money[src][kind] or 0) - amount
        return true
      end,
    },
  }
  S.players[src] = p
  return p
end

-- ── natives ────────────────────────────────────────────────────────────────
local handlers = {}
M.handlers = handlers

function RegisterNetEvent(name, fn) if fn then handlers[name] = fn end end
function AddEventHandler(name, fn) handlers[name] = fn end
function RegisterServerEvent(name, fn) if fn then handlers[name] = fn end end
function TriggerClientEvent(name, target, ...)
  S.clientEvents[#S.clientEvents+1] = { event = name, target = target, args = {...} }
end
function TriggerEvent(name, ...) if handlers[name] then handlers[name](...) end end
function GetGameTimer() return S.gameTimer end
function GetPlayerPed(src) return tonumber(src) end
function GetEntityCoords(ped)
  local override = S.pedCoords and S.pedCoords[ped]
  return override or vector3(253.0, 220.0, 101.0)   -- default: at the vault
end
function GetPlayerName(src) return "Player" .. tostring(src) end

Citizen = {
  SetTimeout = function(ms, fn) S.timers[#S.timers+1] = { at = S.gameTimer + ms, fn = fn } end,
  CreateThread = function(fn) end,   -- loops are not run by the harness
  Wait = function(ms) end,
}
SetTimeout = nil   -- deliberately absent: bare SetTimeout is nil in FiveM too

-- exports['qb-core']:GetCoreObject()
local QBCore = {
  Functions = {
    GetQBPlayers = function() return S.players end,
    GetPlayer = function(src) return S.players[src] end,
    CreateUseableItem = function() end,
    Notify = function() end,
  },
  Shared = { Items = {} },
}
local qbExports = setmetatable({}, {
  __index = function(_, resource)
    return {
      GetCoreObject = function() return QBCore end,
      -- ox_lib style export access
      __resource = resource,
    }
  end,
  __call = function(_, name, fn) return fn end,
})
exports = qbExports

-- ox_lib
lib = {
  callback = {
    register = function(name, fn) handlers[name] = fn end,
  },
  notify = function() end,
  print = { info = function() end, error = function() end },
}

-- oxmysql
local function record(kind, sql, params)
  S.db.queries[#S.db.queries+1] = { kind = kind, sql = sql, params = params }
end
MySQL = {
  single  = { await = function(sql, params) record("single", sql, params)
                return S.db.nextSingle end },
  query   = { await = function(sql, params) record("query", sql, params)
                return S.db.nextQuery or {} end },
  prepare = { await = function(sql, params) record("prepare", sql, params) return true end },
  insert  = { await = function(sql, params) record("insert", sql, params) return 1 end },
  update  = { await = function(sql, params) record("update", sql, params) return 1 end },
  scalar  = { await = function(sql, params) record("scalar", sql, params)
                return S.db.nextScalar end },
}

-- ── ESX mode ───────────────────────────────────────────────────────────────
-- The ESX shim used to live inside test_convert_esx.lua, which meant anything
-- generic (economy_probe) could only ever see QBCore resources. It lives here
-- now so a caller can switch frameworks without hand-rolling the mocks.
--
-- Money and items stay in the SAME state tables as the QBCore path, so every
-- assertion written against H.state works unchanged across frameworks.

local esxPlayers = {}

function M.addEsxPlayer(src, opts)
  opts = opts or {}
  M.addPlayer(src, opts)                     -- seeds S.money / S.removedItems
  local p = {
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
  esxPlayers[src] = p
  return p
end

--- Installs the ESX globals. Call BEFORE loading the resource, since the
--- resource grabs the shared object at load time.
function M.useESX()
  esxPlayers = {}
  GetResourceState = function() return "started" end
  local ESX = {
    GetPlayerFromId = function(src) return esxPlayers[src] end,
    GetExtendedPlayers = function()
      local out = {}
      for _, p in pairs(esxPlayers) do out[#out+1] = p end
      return out
    end,
  }
  exports = setmetatable({}, { __index = function() return {
    getSharedObject = function() return ESX end,
    GetCoreObject = function() return ESX end,
  } end })
  return ESX
end

-- ── helpers for the test files ─────────────────────────────────────────────
function M.fire(event, src, ...)
  source = src                                  -- FiveM's implicit `source`
  local fn = handlers[event]
  if not fn then error("no handler registered for '" .. event .. "'") end
  return fn(...)
end

function M.advance(ms)                          -- run due Citizen.SetTimeout callbacks
  S.gameTimer = S.gameTimer + ms
  local due, keep = {}, {}
  for _, t in ipairs(S.timers) do
    if t.at <= S.gameTimer then due[#due+1] = t else keep[#keep+1] = t end
  end
  S.timers = keep
  for _, t in ipairs(due) do t.fn() end
end

function M.load(resourceDir, file)
  local path = resourceDir .. "/" .. file
  local chunk, err = loadfile(path)
  if not chunk then error("load failed: " .. tostring(err)) end
  return chunk()
end

function M.reset()
  S.players, S.clientEvents, S.money, S.removedItems = {}, {}, {}, {}
  esxPlayers = {}
  exports = qbExports          -- връщане към QBCore, иначе ESX зарежда следващия
  S.db = { rows = {}, queries = {} }
  S.timers, S.gameTimer, S.pedCoords = {}, 0, {}
  for k in pairs(handlers) do handlers[k] = nil end
end

return M
