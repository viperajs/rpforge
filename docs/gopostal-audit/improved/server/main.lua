local QBCore = exports['qb-core']:GetCoreObject()

local ROUTE_ORDER = { 'Standard', 'Fragile', 'Express', 'Signature', 'Bulk' }

local sessions = {}      -- [src] = session
local lastStart = {}     -- [citizenid] = os.time()
local lastTick = {}      -- [src] = GetGameTimer()
local spamWarn = {}      -- [src] = GetGameTimer()
local tabletTick = {}    -- [src] = GetGameTimer() of the last tablet request
local board = { at = -math.huge, rows = {} }
local sessionCounter = 0

local PROGRESS_TABLE = [[CREATE TABLE IF NOT EXISTS `gopostal_progress` (
    `citizenid` VARCHAR(50) NOT NULL,
    `xp` INT UNSIGNED NOT NULL DEFAULT 0,
    `level` INT UNSIGNED NOT NULL DEFAULT 1,
    PRIMARY KEY (`citizenid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4]]

local STATS_TABLE = [[CREATE TABLE IF NOT EXISTS `gopostal_stats` (
    `citizenid` VARCHAR(50) NOT NULL,
    `name` VARCHAR(64) NOT NULL DEFAULT '',
    `routes` INT UNSIGNED NOT NULL DEFAULT 0,
    `packages` INT UNSIGNED NOT NULL DEFAULT 0,
    `damaged` INT UNSIGNED NOT NULL DEFAULT 0,
    `earned` BIGINT UNSIGNED NOT NULL DEFAULT 0,
    PRIMARY KEY (`citizenid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4]]

math.randomseed(os.time())

local function notify(src, msg, nType)
    TriggerClientEvent('ox_lib:notify', src, { title = 'GoPostal', description = msg, type = nType or 'inform' })
end

local function guard(src)
    local now = GetGameTimer()
    local last = lastTick[src]
    lastTick[src] = now
    if last and now - last < Config.debounceMs then
        if not spamWarn[src] or now - spamWarn[src] > 3000 then
            spamWarn[src] = now
            notify(src, 'Slow down.', 'error')
        end
        return false
    end
    return true
end

local function levelFromXp(xp)
    local level = 1
    for i = 1, #Config.xpPerLevel do
        if xp >= Config.xpPerLevel[i] then level = i end
    end
    return level
end

local function xpProgress(xp, level)
    local cur = Config.xpPerLevel[level] or 0
    local nxt = Config.xpPerLevel[level + 1]
    if not nxt then return 0, 0 end
    return xp - cur, nxt - cur
end

local function deleteEntity(ent)
    if ent and ent ~= 0 and DoesEntityExist(ent) then DeleteEntity(ent) end
end

local function charName(Player)
    local ci = Player.PlayerData.charinfo or {}
    local name = ('%s %s'):format(ci.firstname or '', ci.lastname or '')
    name = name:gsub('^%s+', ''):gsub('%s+$', '')
    if name == '' then return 'Courier' end
    return name:sub(1, 64)
end

-- Lifetime totals for the tablet; fire-and-forget like the XP write
local function addStats(s, routes, packages, damaged, earned)
    MySQL.query('INSERT INTO gopostal_stats (citizenid, name, routes, packages, damaged, earned) VALUES (?, ?, ?, ?, ?, ?) ON DUPLICATE KEY UPDATE name = ?, routes = routes + ?, packages = packages + ?, damaged = damaged + ?, earned = earned + ?',
        { s.citizenid, s.name, routes, packages, damaged, earned, s.name, routes, packages, damaged, earned })
end

local function endSession(src)
    local s = sessions[src]
    if not s then return end
    sessions[src] = nil
    deleteEntity(s.van)
    for _, ped in ipairs(s.peds) do deleteEntity(ped) end
end

local function valid(src, s)
    if sessions[src] ~= s then return nil end
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player or Player.PlayerData.citizenid ~= s.citizenid then return nil end
    return Player
end

local function getActive(src)
    local s = sessions[src]
    if not s or s.status == 'spawning' then return nil end
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player or Player.PlayerData.citizenid ~= s.citizenid then
        endSession(src)
        return nil
    end
    if Player.PlayerData.job.name ~= Config.jobName and not s.payFailed then
        endSession(src)
        TriggerClientEvent('qb-gopostal:client:ended', src)
        notify(src, 'Your GoPostal route was cancelled.', 'error')
        return nil
    end
    return s, Player
end

local function onFoot(src)
    local ped = GetPlayerPed(src)
    if ped == 0 then return nil end
    if GetVehiclePedIsIn(ped, false) ~= 0 then return nil end
    return ped
end

local function weightedPick()
    local total = 0
    for _, t in ipairs(ROUTE_ORDER) do total = total + (Config.missionWeights[t] or 0) end
    if total <= 0 then return 'Standard' end
    local r = math.random() * total
    for _, t in ipairs(ROUTE_ORDER) do
        r = r - (Config.missionWeights[t] or 0)
        if r <= 0 then return t end
    end
    return 'Standard'
end

local function pickRoute(level)
    for _ = 1, 25 do
        local t = weightedPick()
        if level >= (Config.unlockLevels[t] or 1) then return t end
    end
    return 'Standard'
end

-- Addresses: config.lua plus every door saved in-game with /gopostal_addstop (addresses.json)
local ADDRESS_FILE = 'addresses.json'
local addresses = {}
local visited = {}    -- [citizenid] = { routes = n, [addressKey] = route number it was last used on }

local function savedAddresses()
    local raw = LoadResourceFile(GetCurrentResourceName(), ADDRESS_FILE)
    if not raw or raw == '' then return {} end
    local ok, list = pcall(json.decode, raw)
    return (ok and type(list) == 'table') and list or {}
end

local function loadAddresses()
    addresses = {}
    for _, a in ipairs(Config.addresses) do addresses[#addresses + 1] = a end
    for _, a in ipairs(savedAddresses()) do
        if type(a) == 'table' and tonumber(a.x) and tonumber(a.y) and tonumber(a.z) then
            addresses[#addresses + 1] = { coords = vec3(a.x + 0.0, a.y + 0.0, a.z + 0.0), label = tostring(a.label or 'Address') }
        end
    end
end
loadAddresses()

local function addressKey(a) return ('%s@%.1f,%.1f'):format(a.label, a.coords.x, a.coords.y) end

-- Random stops, least recently visited first: a courier sees every address before any repeats
local function buildStops(cid)
    local count = math.min(#addresses, math.random(Config.routeSize.min, Config.routeSize.max))
    local seen = visited[cid] or { routes = 0 }
    visited[cid] = seen
    seen.routes = seen.routes + 1
    local order = {}
    for i, a in ipairs(addresses) do order[i] = { i = i, last = seen[addressKey(a)] or 0, r = math.random() } end
    table.sort(order, function(x, y)
        if x.last ~= y.last then return x.last < y.last end
        return x.r < y.r
    end)
    local stops = {}
    for n = 1, count do
        local a = addresses[order[n].i]
        stops[n] = { coords = a.coords, label = a.label, broken = false }
        seen[addressKey(a)] = seen.routes
    end
    return stops
end

-- Staff stand at a door and save it as a delivery address (ACE: command.gopostal_addstop)
RegisterCommand('gopostal_addstop', function(src, args)
    if src == 0 then return end
    local ped = GetPlayerPed(src)
    if ped == 0 then return end
    local c = GetEntityCoords(ped)
    local label = table.concat(args, ' '):gsub('[^%w%s%-\'%.]', ''):sub(1, 40)
    if label == '' then label = ('Address %d'):format(#addresses + 1) end
    local list = savedAddresses()
    list[#list + 1] = { x = math.floor(c.x * 100 + 0.5) / 100, y = math.floor(c.y * 100 + 0.5) / 100,
        z = math.floor(c.z * 100 + 0.5) / 100, label = label }
    if not SaveResourceFile(GetCurrentResourceName(), ADDRESS_FILE, json.encode(list), -1) then
        notify(src, 'Could not save the address file.', 'error')
        return
    end
    loadAddresses()
    notify(src, ('Saved "%s". %d delivery addresses now.'):format(label, #addresses), 'success')
end, true)

local function brokenCount(s)
    local n = 0
    for _, stop in ipairs(s.stops) do if stop.broken then n = n + 1 end end
    return n
end

local function stopPay(stop)
    if stop.broken then return Config.basePayPerPackage * Config.fragilePayMultiplier end
    return Config.basePayPerPackage
end

-- One state per stop for the tablet's route tracker
local function track(s)
    local out = {}
    for i, stop in ipairs(s.stops) do
        if stop.delivered then
            out[i] = stop.broken and 'done-dmg' or 'done'
        elseif i == s.index and s.status == 'active' then
            out[i] = stop.broken and 'now-dmg' or 'now'
        else
            out[i] = 'todo'
        end
    end
    return out
end

local function payState(s)
    if s.paid then return 'paid' end
    if s.payFailed then return 'failed' end
    if s.payUnknown then return 'unknown' end
    return 'pending'
end

local function payload(s)
    local into, need = xpProgress(s.xp, s.level)
    local done = s.status == 'complete' or s.status == 'awaiting_pay'
    local earned = 0
    for _, stop in ipairs(s.stops) do
        if stop.delivered then earned = earned + stopPay(stop) end
    end
    local p = {
        route = Config.routeLabels[s.routeType] or s.routeType,
        routeType = s.routeType,
        remaining = #s.stops - s.delivered,
        total = #s.stops,
        track = track(s),
        level = s.level,
        xpInto = into,
        xpNeed = need,
        xpGained = s.xpGained or 0,
        broken = brokenCount(s),
        earned = math.floor(earned),
        payout = s.payout or 0,
        breakdown = s.breakdown,
        payState = payState(s),
        payPending = s.payFailed == true,
        mode = done and 'done' or 'route'
    }
    if s.routeType == 'Express' and s.status == 'active' then
        p.expressRemaining = math.max(0, Config.expressTimerSeconds - (os.time() - s.startedAt))
    end
    return p
end

local function push(src, s)
    TriggerClientEvent('qb-gopostal:client:update', src, payload(s))
end

local function addXp(src, s, amount)
    if amount <= 0 then return end
    local before = s.level
    s.xp = s.xp + amount
    s.xpGained = (s.xpGained or 0) + amount
    s.level = levelFromXp(s.xp)
    MySQL.query('INSERT INTO gopostal_progress (citizenid, xp, level) VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE xp = xp + ?, level = ?',
        { s.citizenid, amount, s.level, amount, s.level })
    if s.level > before then
        notify(src, ('Level up! You are now level %d.'):format(s.level), 'success')
    end
end

local function tryPay(src, s, Player)
    if s.paid or s.paying or s.payUnknown then return end
    if s.delivered ~= #s.stops or not s.payout then return end
    s.paying = true
    local ok, res = pcall(Player.Functions.AddMoney, 'bank', s.payout, 'gopostal-delivery')
    s.paying = false
    if not ok then
        s.payUnknown = true
        s.payFailed = false
        print(('[qb-gopostal] RECONCILE: AddMoney errored for %s ($%d): %s'):format(s.citizenid, s.payout, tostring(res)))
        notify(src, 'Payment status unknown. Contact staff for reconciliation.', 'error')
        return
    end
    if res ~= true then
        s.payFailed = true
        s.status = 'awaiting_pay'
        notify(src, 'Payment failed. Return to the depot to collect.', 'error')
        push(src, s)
        return
    end
    s.paid = true
    s.payFailed = false
    s.status = 'complete'
    notify(src, ('Route complete: $%d paid to your bank.'):format(s.payout), 'success')
    addXp(src, s, Config.xpPerRoute)
    addStats(s, 1, 0, 0, s.payout)
    push(src, s)
end

local function completeRoute(src, s, Player)
    local deliveries = 0
    for _, stop in ipairs(s.stops) do deliveries = deliveries + stopPay(stop) end
    local express = 0
    if s.routeType == 'Express' and (os.time() - s.startedAt) <= Config.expressTimerSeconds then
        express = Config.expressBonus
        notify(src, ('Express bonus earned: $%d'):format(Config.expressBonus), 'success')
    end
    s.breakdown = {
        deliveries = math.floor(deliveries),
        lost = math.floor(#s.stops * Config.basePayPerPackage - deliveries),
        routeBonus = Config.routeBonus,
        expressBonus = s.routeType == 'Express' and express or nil
    }
    s.payout = math.floor(deliveries + Config.routeBonus + express)
    s.status = 'awaiting_pay'
    tryPay(src, s, Player)
end

local function removePed(s, npc)
    for i = #s.peds, 1, -1 do
        if s.peds[i] == npc then
            table.remove(s.peds, i)
            deleteEntity(npc)
            return
        end
    end
end

-- The van exists (spawned by the courier's game or by the server): key it and start the route
local function startRoute(src, s, Player, veh)
    local plate = s.plate
    s.van = veh
    -- Never culled while the route runs; endSession deletes it
    pcall(SetEntityOrphanMode, veh, 2)
    SetVehicleNumberPlateText(veh, plate)
    SetVehicleDoorsLocked(veh, 1)
    local keys = Config.vehicleKeys
    local function wants(res) return (keys == 'auto' or keys == res) and GetResourceState(res) == 'started' end
    if wants('qb-vehiclekeys') then
        -- Once a client owns the van the plate has applied: re-set it if not, then key it from the server
        CreateThread(function()
            Wait(1500)
            if sessions[src] ~= s or not DoesEntityExist(veh) then return end
            local shown = (GetVehicleNumberPlateText(veh) or ''):gsub('^%s+', ''):gsub('%s+$', '')
            if shown ~= plate then
                print(('[qb-gopostal] van plate is "%s", expected "%s": setting it again'):format(shown, plate))
                SetVehicleNumberPlateText(veh, plate)
            end
            local ok, err = pcall(function() exports['qb-vehiclekeys']:GiveKeys(src, plate) end)
            print(('[qb-gopostal] qb-vehiclekeys keys for %s (player %s): %s'):format(plate, src, ok and 'given' or ('no server export, the client asks instead (' .. tostring(err) .. ')')))
        end)
    elseif wants('qbx_vehiclekeys') then
        local ok, err = pcall(function() exports.qbx_vehiclekeys:GiveKeys(src, veh) end)
        if not ok then print(('[qb-gopostal] qbx_vehiclekeys GiveKeys failed: %s'):format(tostring(err))) end
    elseif wants('Renewed-Vehiclekeys') then
        local ok, err = pcall(function() exports['Renewed-Vehiclekeys']:addKey(src, plate) end)
        if not ok then print(('[qb-gopostal] Renewed-Vehiclekeys addKey failed: %s'):format(tostring(err))) end
    end
    s.startedAt = os.time()
    s.baseline = GetVehicleBodyHealth(veh)
    s.status = 'active'
    Player.Functions.SetJobDuty(true)
    addStats(s, 0, 0, 0, 0)

    local clientStops = {}
    for i, stop in ipairs(s.stops) do clientStops[i] = { coords = stop.coords, label = stop.label } end

    TriggerClientEvent('qb-gopostal:client:start', src, {
        routeType = s.routeType,
        stops = clientStops,
        vanNet = NetworkGetNetworkIdFromEntity(veh),
        plate = plate
    })
    push(src, s)
    notify(src, ('%s assigned: %d stops.'):format(Config.routeLabels[s.routeType], #s.stops), 'success')
end

RegisterNetEvent('qb-gopostal:server:clockIn', function(choice)
    local src = source
    if not guard(src) then return end
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    if Player.PlayerData.job.name ~= Config.jobName then
        notify(src, 'You do not work for GoPostal.', 'error')
        return
    end
    if sessions[src] then
        notify(src, 'You already have an active route.', 'error')
        return
    end
    local ped = GetPlayerPed(src)
    if ped == 0 or #(GetEntityCoords(ped) - Config.depotCoords) > Config.depotRadius then
        notify(src, 'Go to the GoPostal depot to start a route.', 'error')
        return
    end

    local cid = Player.PlayerData.citizenid
    local now = os.time()
    local prevStart = lastStart[cid]
    if prevStart and now - prevStart < Config.routeCooldown then
        notify(src, ('Wait %ds before starting another route.'):format(Config.routeCooldown - (now - prevStart)), 'error')
        return
    end

    sessionCounter = sessionCounter + 1
    local s = { id = sessionCounter, citizenid = cid, status = 'spawning', peds = {}, stops = {}, index = 1, delivered = 0, carrying = false }
    sessions[src] = s
    lastStart[cid] = now

    local okDb, row = pcall(MySQL.single.await, 'SELECT xp, level FROM gopostal_progress WHERE citizenid = ?', { cid })
    if not valid(src, s) then return end
    if not okDb then
        sessions[src] = nil
        lastStart[cid] = prevStart
        print(('[qb-gopostal] reading gopostal_progress failed: %s'):format(tostring(row)))
        notify(src, 'Dispatch is unavailable, try again later.', 'error')
        return
    end

    s.xp = row and tonumber(row.xp) or 0
    s.level = levelFromXp(s.xp)
    if choice == nil or not Config.allowRouteChoice then
        s.routeType = pickRoute(s.level)
    elseif type(choice) ~= 'string' or not Config.routeLabels[choice] then
        sessions[src] = nil
        lastStart[cid] = prevStart
        notify(src, 'That route is not available.', 'error')
        return
    elseif s.level < (Config.unlockLevels[choice] or 1) then
        sessions[src] = nil
        lastStart[cid] = prevStart
        notify(src, ('%s unlocks at level %d.'):format(Config.routeLabels[choice], Config.unlockLevels[choice]), 'error')
        return
    else
        s.routeType = choice
    end
    s.name = charName(Player)
    s.stops = buildStops(cid)

    local spawn = s.routeType == 'Bulk' and Config.boxTruckSpawn or Config.vanSpawn
    s.model = joaat(s.routeType == 'Bulk' and Config.vehicles.boxTruck or Config.vehicles.van)
    s.spawn = spawn
    s.plate = ('GOPO%04d'):format(math.random(0, 9999))
    s.prevStart = prevStart

    if Config.vehicleSpawn == 'server' then
        local veh = CreateVehicleServerSetter(s.model, 'automobile', spawn.x, spawn.y, spawn.z, spawn.w)
        local tries = 0
        while veh and veh ~= 0 and not DoesEntityExist(veh) and tries < 50 do
            Wait(100)
            tries = tries + 1
        end
        if not valid(src, s) then
            deleteEntity(veh)
            return
        end
        if not veh or veh == 0 or not DoesEntityExist(veh) then
            sessions[src] = nil
            lastStart[cid] = prevStart
            print(('[qb-gopostal] vehicle spawn failed at %s (is OneSync on?)'):format(tostring(spawn)))
            notify(src, 'Could not spawn your vehicle.', 'error')
            return
        end
        startRoute(src, s, Player, veh)
        return
    end

    -- Like /car: the courier's own game creates the van, so it is theirs from the first frame
    -- (a server-created van was deleted on this server the moment the courier got in)
    s.vanToken = math.random(100000, 999999)
    TriggerClientEvent('qb-gopostal:client:spawnVan', src, {
        model = s.routeType == 'Bulk' and Config.vehicles.boxTruck or Config.vehicles.van,
        spawn = spawn,
        plate = s.plate,
        token = s.vanToken
    })
    SetTimeout(15000, function()
        if sessions[src] == s and s.status == 'spawning' then
            sessions[src] = nil
            lastStart[cid] = prevStart
            print(('[qb-gopostal] player %s never reported the van spawn'):format(src))
            notify(src, 'Could not spawn your vehicle.', 'error')
        end
    end)
end)

RegisterNetEvent('qb-gopostal:server:vanReady', function(token, netId)
    local src = source
    local s = sessions[src]
    if not s or s.status ~= 'spawning' or token ~= s.vanToken or type(netId) ~= 'number' then return end
    local Player = valid(src, s)
    if not Player then return end
    local veh = NetworkGetEntityFromNetworkId(netId)
    local tries = 0
    while (not veh or veh == 0 or not DoesEntityExist(veh)) and tries < 30 do
        Wait(100)
        tries = tries + 1
        veh = NetworkGetEntityFromNetworkId(netId)
    end
    if sessions[src] ~= s or s.status ~= 'spawning' then return end
    local base = vec3(s.spawn.x, s.spawn.y, s.spawn.z)
    if not veh or veh == 0 or not DoesEntityExist(veh) or GetEntityModel(veh) ~= s.model
        or #(GetEntityCoords(veh) - base) > 15.0 then
        sessions[src] = nil
        lastStart[s.citizenid] = s.prevStart
        print(('[qb-gopostal] player %s reported a van that is not the job vehicle at the depot'):format(src))
        notify(src, 'Could not spawn your vehicle.', 'error')
        return
    end
    startRoute(src, s, Player, veh)
end)

RegisterNetEvent('qb-gopostal:server:clockOut', function()
    local src = source
    if not guard(src) then return end
    local s, Player = getActive(src)
    if not s then return end
    if s.paying then return end
    if s.payFailed then
        notify(src, 'Collect your pending payment first.', 'error')
        return
    end
    local ped = GetPlayerPed(src)
    if ped == 0 or #(GetEntityCoords(ped) - Config.depotCoords) > Config.depotRadius then return end
    endSession(src)
    Player.Functions.SetJobDuty(false)
    TriggerClientEvent('qb-gopostal:client:ended', src)
    notify(src, 'You clocked out.', 'inform')
end)

RegisterNetEvent('qb-gopostal:server:retryPay', function()
    local src = source
    if not guard(src) then return end
    local s, Player = getActive(src)
    if not s or not s.payFailed then return end
    local ped = GetPlayerPed(src)
    if ped == 0 or #(GetEntityCoords(ped) - Config.depotCoords) > Config.depotRadius then return end
    tryPay(src, s, Player)
end)

RegisterNetEvent('qb-gopostal:server:pickup', function()
    local src = source
    if not guard(src) then return end
    local s = getActive(src)
    if not s or s.status ~= 'active' or s.carrying then return end
    if not s.stops[s.index] then return end
    local ped = onFoot(src)
    if not ped then
        notify(src, 'Step out of the vehicle first.', 'error')
        return
    end
    if not DoesEntityExist(s.van) then
        notify(src, 'Your vehicle is gone.', 'error')
        return
    end
    if #(GetEntityCoords(ped) - GetEntityCoords(s.van)) > Config.vanPickupRadius then
        notify(src, 'Stand at the back of your vehicle.', 'error')
        return
    end
    s.carrying = true
    TriggerClientEvent('qb-gopostal:client:carry', src)
end)

RegisterNetEvent('qb-gopostal:server:signature', function()
    local src = source
    if not guard(src) then return end
    local s = getActive(src)
    if not s or s.status ~= 'active' or s.routeType ~= 'Signature' or not s.carrying then return end
    local stop = s.stops[s.index]
    if not stop or stop.signRequested then return end
    local ped = onFoot(src)
    if not ped then return end
    local pc = GetEntityCoords(ped)
    if #(pc - stop.coords) > Config.deliverRadius then return end

    stop.signRequested = true
    local dir = stop.coords - pc
    local len = #dir
    if len < 0.1 then dir = vector3(1.0, 0.0, 0.0) else dir = dir / len end
    local sp = stop.coords + dir * Config.signature.spawnDistance
    local heading = (math.deg(math.atan(-dir.y, -dir.x)) - 90.0) % 360.0
    local models = Config.signature.models
    local npc = CreatePed(4, joaat(models[math.random(#models)]), sp.x, sp.y, sp.z - 1.0, heading, true, true)
    local tries = 0
    if npc and npc ~= 0 then
        while not DoesEntityExist(npc) and tries < 30 do
            Wait(100)
            tries = tries + 1
        end
    end
    if not valid(src, s) or s.stops[s.index] ~= stop then
        deleteEntity(npc)
        return
    end
    if not npc or npc == 0 or not DoesEntityExist(npc) then
        stop.signRequested = false
        notify(src, 'Nobody answered. Try again.', 'error')
        return
    end

    s.peds[#s.peds + 1] = npc
    stop.signPed = npc
    local walk, sign = Config.signature.walkMs, Config.signature.signMs
    TaskGoToCoordAnyMeans(npc, stop.coords.x, stop.coords.y, stop.coords.z, 1.0, 0, false, 786603, 0.0)
    stop.signReadyAt = GetGameTimer() + walk + sign
    TriggerClientEvent('qb-gopostal:client:signature', src, NetworkGetNetworkIdFromEntity(npc), walk + sign)
    SetTimeout(walk, function()
        if sessions[src] ~= s or not DoesEntityExist(npc) then return end
        TaskPlayAnim(npc, Config.signature.dict, Config.signature.anim, 8.0, -8.0, sign, 49, 0, false, false, false)
    end)
end)

RegisterNetEvent('qb-gopostal:server:deliver', function()
    local src = source
    if not guard(src) then return end
    local s, Player = getActive(src)
    if not s or s.status ~= 'active' or not s.carrying then return end
    local stop = s.stops[s.index]
    if not stop or stop.delivered then return end
    local ped = onFoot(src)
    if not ped then return end
    if #(GetEntityCoords(ped) - stop.coords) > Config.deliverRadius then
        notify(src, 'You are not at the delivery address.', 'error')
        return
    end
    if s.routeType == 'Signature' and (not stop.signReadyAt or GetGameTimer() < stop.signReadyAt) then
        notify(src, 'Wait for the recipient to sign.', 'error')
        return
    end

    s.carrying = false
    stop.delivered = true
    s.delivered = s.delivered + 1
    addStats(s, 0, 1, stop.broken and 1 or 0, 0)
    if stop.signPed then
        local npc = stop.signPed
        SetTimeout(4000, function() removePed(s, npc) end)
    end
    addXp(src, s, Config.xpPerDelivery)

    if s.delivered >= #s.stops then
        TriggerClientEvent('qb-gopostal:client:delivered', src, 0)
        completeRoute(src, s, Player)
    else
        s.index = s.index + 1
        if DoesEntityExist(s.van) then s.baseline = GetVehicleBodyHealth(s.van) end
        TriggerClientEvent('qb-gopostal:client:delivered', src, s.index)
        notify(src, ('Delivered. %d stops left.'):format(#s.stops - s.delivered), 'success')
    end
    push(src, s)
end)

-- Tablet
local function leaderboard()
    local now = os.time()
    if now - board.at < Config.leaderboardCacheSeconds then return board.rows end
    local ok, rows = pcall(MySQL.query.await,
        'SELECT p.citizenid, p.xp, s.name, s.routes FROM gopostal_progress p LEFT JOIN gopostal_stats s ON s.citizenid = p.citizenid ORDER BY p.xp DESC LIMIT ?',
        { Config.leaderboardSize })
    if ok and type(rows) == 'table' then
        board.rows = rows
        board.at = now
    end
    return board.rows
end

local function routeCatalog(level)
    local list = {}
    for i, t in ipairs(ROUTE_ORDER) do
        local unlock = Config.unlockLevels[t] or 1
        list[i] = {
            type = t,
            label = Config.routeLabels[t] or t,
            info = Config.routeInfo[t] or '',
            unlock = unlock,
            unlocked = level >= unlock,
            truck = t == 'Bulk'
        }
    end
    return list
end

-- Everything the tablet shows, for the calling player only
lib.callback.register('qb-gopostal:server:tablet', function(src)
    local now = GetGameTimer()
    if tabletTick[src] and now - tabletTick[src] < 1000 then return { busy = true } end
    tabletTick[src] = now
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player or Player.PlayerData.job.name ~= Config.jobName then return nil end
    local cid = Player.PlayerData.citizenid
    local name = charName(Player)
    local s = sessions[src]
    if s and s.citizenid ~= cid then s = nil end
    -- keep the leaderboard name current even for couriers who have not clocked in since the update
    MySQL.query('INSERT INTO gopostal_stats (citizenid, name) VALUES (?, ?) ON DUPLICATE KEY UPDATE name = ?', { cid, name, name })

    local xp
    if s and s.xp then
        xp = s.xp
    else
        local ok, row = pcall(MySQL.single.await, 'SELECT xp FROM gopostal_progress WHERE citizenid = ?', { cid })
        if not ok then return nil end
        xp = row and tonumber(row.xp) or 0
    end
    local level = levelFromXp(xp)
    local into, need = xpProgress(xp, level)

    local okStats, stats = pcall(MySQL.single.await, 'SELECT routes, packages, damaged, earned FROM gopostal_stats WHERE citizenid = ?', { cid })
    if not okStats or type(stats) ~= 'table' then stats = {} end
    local okRank, rank = pcall(MySQL.scalar.await, 'SELECT COUNT(*) + 1 FROM gopostal_progress WHERE xp > ?', { xp })

    local top = {}
    for i, r in ipairs(leaderboard()) do
        local rxp = tonumber(r.xp) or 0
        local you = r.citizenid == cid
        top[i] = {
            name = you and name or ((type(r.name) == 'string' and r.name ~= '') and r.name or 'Courier'),
            level = levelFromXp(rxp),
            xp = rxp,
            routes = tonumber(r.routes) or 0,
            you = you
        }
    end

    local cooldown = 0
    if lastStart[cid] then cooldown = math.max(0, Config.routeCooldown - (os.time() - lastStart[cid])) end

    local active
    if s and s.status ~= 'spawning' then
        active = payload(s)
        active.stops = {}
        for i, stop in ipairs(s.stops) do active.stops[i] = { label = stop.label, state = active.track[i] } end
    end

    return {
        name = name,
        level = level,
        xp = xp,
        xpInto = into,
        xpNeed = need,
        routes = routeCatalog(level),
        choice = Config.allowRouteChoice == true,
        pay = {
            perPackage = Config.basePayPerPackage,
            routeBonus = Config.routeBonus,
            expressBonus = Config.expressBonus,
            expressSeconds = Config.expressTimerSeconds,
            fragileCut = math.floor((1 - Config.fragilePayMultiplier) * 100 + 0.5),
            minStops = Config.routeSize.min,
            maxStops = Config.routeSize.max
        },
        stats = {
            routes = tonumber(stats.routes) or 0,
            packages = tonumber(stats.packages) or 0,
            damaged = tonumber(stats.damaged) or 0,
            earned = tonumber(stats.earned) or 0
        },
        statsOk = okStats,
        rank = okRank and tonumber(rank) or nil,
        board = top,
        cooldown = cooldown,
        active = active
    }
end)

-- Both tables are created on start, so a missing sql/install.sql import cannot block routes
CreateThread(function()
    for _, sql in ipairs({ PROGRESS_TABLE, STATS_TABLE }) do
        local ok, err = pcall(MySQL.query.await, sql)
        if not ok then
            print(('[qb-gopostal] could not create a table, import sql/install.sql: %s'):format(tostring(err)))
        end
    end
end)

-- Fragile damage sampling (every Config.fragilePollMs; not continuous)
CreateThread(function()
    while true do
        Wait(Config.fragilePollMs)
        for src, s in pairs(sessions) do
            if s.van and not s.vanGoneLogged and s.status ~= 'spawning' and not DoesEntityExist(s.van) then
                s.vanGoneLogged = true
                print(('[qb-gopostal] the van of player %s disappeared during the route; qb-gopostal did not delete it (another resource or the game did)'):format(src))
            end
            if s.status == 'active' and s.routeType == 'Fragile' and s.van and DoesEntityExist(s.van) then
                local health = GetVehicleBodyHealth(s.van)
                local stop = s.stops[s.index]
                if health > (s.baseline or 1000.0) then
                    s.baseline = health
                elseif stop and not stop.broken and (s.baseline - health) > Config.fragileHealthThreshold then
                    stop.broken = true
                    notify(src, 'The package for this stop broke. Payout reduced.', 'error')
                    push(src, s)
                end
            end
        end
    end
end)

AddEventHandler('playerDropped', function()
    local src = source
    endSession(src)
    lastTick[src] = nil
    spamWarn[src] = nil
    tabletTick[src] = nil
end)

AddEventHandler('QBCore:Server:OnPlayerUnload', function(src)
    if not src or not sessions[src] then return end
    endSession(src)
    TriggerClientEvent('qb-gopostal:client:ended', src)
end)

AddEventHandler('onResourceStop', function(res)
    if res ~= GetCurrentResourceName() then return end
    for src, s in pairs(sessions) do
        deleteEntity(s.van)
        for _, ped in ipairs(s.peds) do deleteEntity(ped) end
        local Player = QBCore.Functions.GetPlayer(src)
        if Player and Player.PlayerData.citizenid == s.citizenid then
            Player.Functions.SetJobDuty(false)
        end
    end
    sessions = {}
end)