-- Stub of the FiveM server runtime + qb-core + oxmysql for generated/qb-inventory.
-- Used by test_qb_inventory_server.py (python3 backend/tools/test_qb_inventory_server.py; needs lupa).
-- GetPlayer returns a deep copy of PlayerData, like a real cross-resource export call.
-- FiveM server + qb-core + oxmysql stub for executing qb-inventory/server/main.lua
H = { events = {}, handlers = {}, callbacks = {}, exportsTable = {}, threads = {}, db = { queries = {}, scalars = {} },
      coords = {}, buckets = {}, players = {}, usables = {}, clock = 1000000, timer = 0 }

local vec = {}
vec.__index = vec
vec.__sub = function(a, b) return setmetatable({ x = a.x - b.x, y = a.y - b.y, z = a.z - b.z }, vec) end
vec.__len = function(a) return math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z) end
function vector3(x, y, z) return setmetatable({ x = x, y = y, z = z }, vec) end

-- msgpack-like copy across the resource boundary
local function deepcopy(v)
    if type(v) ~= 'table' then return v end
    if getmetatable(v) == vec then return vector3(v.x, v.y, v.z) end
    local o = {}
    for k, x in pairs(v) do o[k] = deepcopy(x) end
    return o
end
H.deepcopy = deepcopy

os.time = function() return H.clock end
function GetGameTimer() return H.timer end
function GetPlayerPed(src) return tonumber(src) end
function GetEntityCoords(ped) return H.coords[ped] or vector3(0, 0, 0) end
function GetPlayerRoutingBucket(src) return H.buckets[src] or 0 end
function GetPlayers() local l = {} for src in pairs(H.players) do l[#l + 1] = tostring(src) end table.sort(l) return l end
function GetPlayerName(src) return 'Player' .. tostring(src) end
function GetInvokingResource() return nil end
function GetCurrentResourceName() return 'qb-inventory' end
function CreateThread(fn) H.threads[#H.threads + 1] = fn end
function Wait(ms) if coroutine.isyieldable() then coroutine.yield(ms) end end
function RegisterNetEvent(name, fn) if fn then H.handlers[name] = fn end end
function AddEventHandler(name, fn) H.handlers[name] = fn end
function TriggerClientEvent(name, target, ...) H.events[#H.events + 1] = { name = name, target = target, args = { ... } } end
function TriggerEvent(name, ...) if H.handlers[name] then H.handlers[name](...) end end

local function call(fn) return setmetatable({}, { __call = function(_, ...) return fn(...) end }) end
local function q(kind, ret)
    local t = call(function(sql, params) H.db.queries[#H.db.queries + 1] = { kind = kind, sql = sql, params = params } end)
    t.await = function(sql, params)
        H.db.queries[#H.db.queries + 1] = { kind = kind .. '.await', sql = sql, params = params }
        if kind == 'scalar' then return H.db.scalars[params[1]] end
        return ret
    end
    return t
end
MySQL = { scalar = q('scalar'), prepare = q('prepare', true), query = q('query', {}), ready = function(fn) fn() end }

local Items = {
    water_bottle = { name = 'water_bottle', label = 'Bottle of Water', weight = 500, type = 'item', image = 'water_bottle.png', unique = false, useable = true, shouldClose = true },
    sandwich = { name = 'sandwich', label = 'Sandwich', weight = 200, type = 'item', image = 'sandwich.png', unique = false, useable = true },
    phone = { name = 'phone', label = 'Phone', weight = 700, type = 'item', image = 'phone.png', unique = true, useable = true },
    weapon_pistol = { name = 'weapon_pistol', label = 'Walther P99', weight = 1000, type = 'weapon', image = 'weapon_pistol.png', unique = true, useable = false },
    goldbar = { name = 'goldbar', label = 'Gold Bar', weight = 7000, type = 'item', image = 'goldbar.png', unique = false, useable = false },
    iron = { name = 'iron', label = 'Iron', weight = 500, type = 'item', image = 'iron.png', unique = false, useable = false },
}

QBCore = {
    Shared = {
        Items = Items,
        RandomInt = function(n) return string.rep('7', n) end,
        RandomStr = function(n) return string.rep('Q', n) end,
    },
    Functions = {
        GetPlayer = function(src)
            local p = H.players[src]
            if not p then return nil end
            return {
                PlayerData = deepcopy(p.PlayerData),
                Functions = {
                    SetPlayerData = function(key, val)
                        p.PlayerData[key] = deepcopy(val)
                        H.events[#H.events + 1] = { name = 'QBCore:Player:SetPlayerData', target = src }
                    end,
                },
            }
        end,
        CreateCallback = function(name, fn) H.callbacks[name] = fn end,
        CanUseItem = function(name) return H.usables[name] end,
    },
}

exports = setmetatable({}, {
    __index = function(_, res) return { GetCoreObject = function() return deepcopy(QBCore) end } end,
    __call = function(_, name, fn) H.exportsTable[name] = fn end,
})
-- functions survive deepcopy as references (that is what funcrefs are)

function H.addPlayer(src, opts)
    opts = opts or {}
    H.players[src] = { PlayerData = { source = src, citizenid = 'CID' .. src, items = opts.items or {}, metadata = opts.metadata or {},
        charinfo = { firstname = 'Test', lastname = 'P' .. src } } }
    H.coords[src] = opts.coords or vector3(0, 0, 0)
end

function H.cb(name, src, ...)
    local result
    H.callbacks[name](src, function(...) result = { ... } end, ...)
    return table.unpack(result)
end

function H.fire(name, src, ...)
    source = src
    return H.handlers[name](...)
end

function H.eventsNamed(name, target)
    local out = {}
    for _, e in ipairs(H.events) do
        if e.name == name and (target == nil or e.target == target) then out[#out + 1] = e end
    end
    return out
end

function H.inv(src) return H.players[src].PlayerData.items end

H.cos = {}
function H.resume(i)
    if not H.cos[i] then H.cos[i] = coroutine.create(H.threads[i]) end
    local ok, err = coroutine.resume(H.cos[i])
    if not ok then error(err) end
end
