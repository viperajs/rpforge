-- Server-side natives and libraries
SIM.pedPos = vec3(78.86, 111.95, 81.17)
SIM.vanHealth = 1000.0
SIM.addMoney = 'ok'      -- 'ok' | 'false' | 'error'
SIM.money = 0
SIM.duty = nil
SIM.db = {}

function GetPlayerPed(src) return 10 end
SIM.vanPos = vec3(66.63, 120.65, 79.08)
function GetEntityCoords(ent)
    if ent == 10 then return SIM.pedPos end
    if ent == 300 then return SIM.vanPos end
    return vec3(70.0, 118.0, 79.0)
end
function GetVehiclePedIsIn() return 0 end
function CreateVehicleServerSetter() return 300 end
function DoesEntityExist(e) return e ~= nil and e ~= 0 end
function DeleteEntity() end
function SetVehicleNumberPlateText() end
function GetVehicleBodyHealth() return SIM.vanHealth end
function NetworkGetNetworkIdFromEntity(e) return e + 1000 end
function NetworkGetEntityFromNetworkId(n) return n - 1000 end
SIM.vanModel = nil
function GetEntityModel(e) if e == 300 then return SIM.vanModel end end
function CreatePed() return 400 end
function TaskGoToCoordAnyMeans() end
function TaskPlayAnim() end
function TriggerClientEvent(name, src, ...) SIM.outbound[#SIM.outbound + 1] = table.pack(name, src, ...) end

local Player = {
    PlayerData = { citizenid = 'ABC123', job = { name = 'gopostal', onduty = false }, charinfo = { firstname = 'Tony', lastname = 'Delgado' } },
    Functions = {}
}
function Player.Functions.AddMoney(account, amount)
    if SIM.addMoney == 'error' then error('bank offline') end
    if SIM.addMoney == 'false' then return false end
    SIM.money = SIM.money + amount
    return true
end
function Player.Functions.SetJobDuty(on) SIM.duty = on; Player.PlayerData.job.onduty = on end

local QB = { Functions = {} }
function QB.Functions.GetPlayer(src) if src == 1 then return Player end end

exports = setmetatable({}, { __index = function(_, k)
    if k == 'qb-core' then return { GetCoreObject = function() return QB end } end
end })

-- oxmysql: routed by query text
SIM.stats = {}
SIM.others = {
    { citizenid = 'OTH001', xp = 3120, name = 'Maria Santos', routes = 88 },
    { citizenid = 'OTH002', xp = 150, name = 'Sam Okafor', routes = 4 },
}
local function rowsByXp()
    local rows = {}
    for _, o in ipairs(SIM.others) do rows[#rows + 1] = { citizenid = o.citizenid, xp = o.xp, name = o.name, routes = o.routes } end
    for cid, r in pairs(SIM.db) do
        local st = SIM.stats[cid] or {}
        rows[#rows + 1] = { citizenid = cid, xp = r.xp, name = st.name, routes = st.routes }
    end
    table.sort(rows, function(a, b) return a.xp > b.xp end)
    return rows
end
SIM.queries = {}
MySQL = {
    single = { await = function(q, p)
        SIM.queries[#SIM.queries + 1] = q
        if q:find('FROM gopostal_stats') then return SIM.stats[p[1]] end
        return SIM.db[p[1]]
    end },
    scalar = { await = function(q, p)
        local n = 1
        for _, r in ipairs(rowsByXp()) do if r.xp > p[1] then n = n + 1 end end
        return n
    end },
    query = setmetatable({ await = function(q, p)
        SIM.queries[#SIM.queries + 1] = q
        if q:find('CREATE TABLE') then return {} end
        if q:find('LEFT JOIN gopostal_stats') then
            local rows, out = rowsByXp(), {}
            for i = 1, math.min(#rows, p[1]) do out[i] = rows[i] end
            return out
        end
        return {}
    end }, { __call = function(_, q, p)
        if q:find('INSERT INTO gopostal_progress') then
            local row = SIM.db[p[1]] or { xp = 0, level = 1 }
            row.xp = row.xp + p[2]
            row.level = p[3]
            SIM.db[p[1]] = row
        elseif q:find('INSERT INTO gopostal_stats %(citizenid, name%) VALUES') then
            local st = SIM.stats[p[1]] or { routes = 0, packages = 0, damaged = 0, earned = 0 }
            st.name = p[2]
            SIM.stats[p[1]] = st
        elseif q:find('INSERT INTO gopostal_stats') then
            local st = SIM.stats[p[1]] or { routes = 0, packages = 0, damaged = 0, earned = 0 }
            st.name = p[2]
            st.routes = st.routes + p[3]
            st.packages = st.packages + p[4]
            st.damaged = st.damaged + p[5]
            st.earned = st.earned + p[6]
            SIM.stats[p[1]] = st
        end
    end }),
}

SIM.callbacks = {}
lib = { callback = { register = function(name, fn) SIM.callbacks[name] = fn end } }
