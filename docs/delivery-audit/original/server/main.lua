local QBCore = exports['qb-core']:GetCoreObject()

local Shifts = {}
local Cooldowns = {}

local function nowMs()
    return GetGameTimer()
end

local function canAct(src, key, ms)
    Cooldowns[src] = Cooldowns[src] or {}
    local last = Cooldowns[src][key] or 0
    if nowMs() - last < ms then return false end
    Cooldowns[src][key] = nowMs()
    return true
end

local function msg(src, text, kind)
    TriggerClientEvent('audit_delivery_job:client:message', src, text, kind or 'primary')
end

local function buildState(shift)
    if not shift then return { active = false } end
    local st = {
        active = true,
        stage = shift.stage,
        delivered = shift.index - 1,
        total = #shift.route,
        earnings = (#shift.route * Config.PayPerDelivery) + Config.CompletionBonus,
        vehicleNet = shift.netId,
        lifetime = shift.lifetime or { deliveries = 0, earnings = 0 }
    }
    if shift.stage == 'deliver' then
        local loc = Config.Deliveries[shift.route[shift.index]]
        st.destination = { x = loc.coords.x, y = loc.coords.y, z = loc.coords.z, label = loc.label }
    else
        st.destination = {
            x = Config.Depot.returnPoint.x,
            y = Config.Depot.returnPoint.y,
            z = Config.Depot.returnPoint.z,
            label = 'Depot'
        }
    end
    return st
end

local function sync(src)
    TriggerClientEvent('audit_delivery_job:client:syncState', src, buildState(Shifts[src]))
end

local function destroyShiftVehicle(shift)
    if shift and shift.vehicle and DoesEntityExist(shift.vehicle) then
        DeleteEntity(shift.vehicle)
    end
    if shift then
        shift.vehicle = nil
        shift.netId = nil
    end
end

local function clearShift(src)
    local shift = Shifts[src]
    if shift then
        destroyShiftVehicle(shift)
        Shifts[src] = nil
    end
end

local function fetchLifetime(citizenid, cb)
    MySQL.single('SELECT deliveries, earnings FROM audit_delivery_stats WHERE citizenid = ?', { citizenid }, function(row)
        cb({
            deliveries = (row and tonumber(row.deliveries)) or 0,
            earnings = (row and tonumber(row.earnings)) or 0
        })
    end)
end

local function jobAllowed(Player)
    if not Config.RequiredJob then return true end
    local job = Player.PlayerData.job
    if not job or job.name ~= Config.RequiredJob.name then return false end
    if Config.RequiredJob.duty and not job.onduty then return false end
    return true
end

local function isSpawnClear(coords)
    local ok, vehicles = pcall(GetAllVehicles)
    if not ok or type(vehicles) ~= 'table' then return true end
    for _, veh in ipairs(vehicles) do
        if DoesEntityExist(veh) then
            if #(GetEntityCoords(veh) - coords) < Config.SpawnClearRadius then
                return false
            end
        end
    end
    return true
end

local function pickRoute()
    local pool = {}
    for i = 1, #Config.Deliveries do pool[i] = i end
    for i = #pool, 2, -1 do
        local j = math.random(i)
        pool[i], pool[j] = pool[j], pool[i]
    end
    local route = {}
    local amount = math.min(Config.DeliveriesPerShift, #pool)
    for i = 1, amount do route[i] = pool[i] end
    return route
end

RegisterNetEvent('audit_delivery_job:server:requestSync', function()
    local src = source
    if not canAct(src, 'sync', Config.Cooldowns.sync) then return end
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    sync(src)
end)

RegisterNetEvent('audit_delivery_job:server:startShift', function()
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end

    if not canAct(src, 'start', Config.Cooldowns.start) then
        msg(src, 'Slow down, the dispatcher is still on the phone.', 'error')
        return
    end

    if Shifts[src] then
        msg(src, 'You already have an active delivery shift.', 'error')
        sync(src)
        return
    end

    if not jobAllowed(Player) then
        msg(src, 'You are not cleared for delivery work right now.', 'error')
        return
    end

    local ped = GetPlayerPed(src)
    if not ped or ped == 0 then return end
    local pcoords = GetEntityCoords(ped)
    local npc = vector3(Config.NPC.coords.x, Config.NPC.coords.y, Config.NPC.coords.z)
    if #(pcoords - npc) > (Config.InteractDistance + 3.0) then
        msg(src, 'You are too far from the dispatcher.', 'error')
        return
    end

    local spawn
    for _, point in ipairs(Config.Depot.spawnPoints) do
        if isSpawnClear(vector3(point.x, point.y, point.z)) then
            spawn = point
            break
        end
    end

    if not spawn then
        msg(src, 'The van spawn is blocked, clear the depot first.', 'error')
        return
    end

    local veh = CreateVehicle(GetHashKey(Config.VanModel), spawn.x, spawn.y, spawn.z, spawn.w, true, true)
    local tries = 0
    while not DoesEntityExist(veh) and tries < 100 do
        tries = tries + 1
        Wait(10)
    end

    if not DoesEntityExist(veh) then
        msg(src, 'The van could not be spawned, try again in a moment.', 'error')
        return
    end

    if Shifts[src] then
        DeleteEntity(veh)
        return
    end

    local netId = NetworkGetNetworkIdFromEntity(veh)
    Entity(veh).state:set('auditDeliveryOwner', Player.PlayerData.citizenid, true)

    Shifts[src] = {
        citizenid = Player.PlayerData.citizenid,
        route = pickRoute(),
        index = 1,
        stage = 'deliver',
        vehicle = veh,
        netId = netId,
        pending = nil,
        paid = false,
        startedAt = nowMs(),
        lifetime = { deliveries = 0, earnings = 0 }
    }

    local cid = Player.PlayerData.citizenid
    fetchLifetime(cid, function(life)
        local shift = Shifts[src]
        if shift and shift.citizenid == cid then
            shift.lifetime = life
            sync(src)
        end
    end)

    msg(src, 'Shift started. Deliver ' .. #Shifts[src].route .. ' packages.', 'success')
    sync(src)
end)

RegisterNetEvent('audit_delivery_job:server:cancelShift', function()
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    if not canAct(src, 'cancel', Config.Cooldowns.action) then return end

    if not Shifts[src] then
        msg(src, 'You have no active shift to cancel.', 'error')
        sync(src)
        return
    end

    clearShift(src)
    msg(src, 'Delivery shift cancelled. No payment was issued.', 'error')
    sync(src)
end)

RegisterNetEvent('audit_delivery_job:server:beginDelivery', function()
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    if not canAct(src, 'begin', Config.Cooldowns.action) then return end

    local shift = Shifts[src]
    if not shift or shift.stage ~= 'deliver' then
        msg(src, 'No delivery is expected here.', 'error')
        return
    end

    local loc = Config.Deliveries[shift.route[shift.index]]
    local ped = GetPlayerPed(src)
    if not ped or ped == 0 then return end
    if #(GetEntityCoords(ped) - loc.coords) > (Config.DeliveryDistance + 2.0) then
        msg(src, 'You are not at the delivery point.', 'error')
        return
    end

    shift.pending = { index = shift.index, at = nowMs() }
end)

RegisterNetEvent('audit_delivery_job:server:completeDelivery', function()
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    if not canAct(src, 'complete', Config.Cooldowns.action) then return end

    local shift = Shifts[src]
    if not shift or shift.stage ~= 'deliver' then
        msg(src, 'Invalid delivery request.', 'error')
        sync(src)
        return
    end

    local pending = shift.pending
    if not pending or pending.index ~= shift.index then
        msg(src, 'Invalid delivery, start unloading at the drop-off first.', 'error')
        return
    end

    local elapsed = nowMs() - pending.at
    if elapsed < (Config.DeliveryDuration - 250) or elapsed > (Config.DeliveryDuration + 60000) then
        shift.pending = nil
        msg(src, 'Delivery rejected, unload the package properly.', 'error')
        return
    end

    local loc = Config.Deliveries[shift.route[shift.index]]
    local ped = GetPlayerPed(src)
    if not ped or ped == 0 then return end
    if #(GetEntityCoords(ped) - loc.coords) > (Config.DeliveryDistance + 2.0) then
        shift.pending = nil
        msg(src, 'You moved away from the delivery point.', 'error')
        return
    end

    if not shift.vehicle or not DoesEntityExist(shift.vehicle) then
        shift.pending = nil
        msg(src, 'Your assigned van is gone, the shift is void.', 'error')
        clearShift(src)
        sync(src)
        return
    end

    if #(GetEntityCoords(shift.vehicle) - loc.coords) > Config.VanNearDeliveryDistance then
        shift.pending = nil
        msg(src, 'Bring the delivery van closer to the drop-off.', 'error')
        return
    end

    shift.pending = nil
    shift.index = shift.index + 1

    if shift.index > #shift.route then
        shift.stage = 'return'
        msg(src, 'All packages delivered. Return the van to the depot.', 'success')
    else
        msg(src, 'Package delivered (' .. (shift.index - 1) .. '/' .. #shift.route .. ').', 'success')
    end

    sync(src)
end)

RegisterNetEvent('audit_delivery_job:server:returnVehicle', function()
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    if not canAct(src, 'return', Config.Cooldowns.action) then return end

    local shift = Shifts[src]
    if not shift then
        msg(src, 'You have no active shift.', 'error')
        sync(src)
        return
    end

    if shift.stage ~= 'return' or shift.paid then
        msg(src, 'Finish all deliveries before returning the van.', 'error')
        return
    end

    if not shift.vehicle or not DoesEntityExist(shift.vehicle) then
        msg(src, 'Your assigned van is missing, no payment issued.', 'error')
        clearShift(src)
        sync(src)
        return
    end

    local ped = GetPlayerPed(src)
    if not ped or ped == 0 then return end

    if #(GetEntityCoords(ped) - Config.Depot.returnPoint) > (Config.ReturnDistance + 2.0) then
        msg(src, 'You are not at the depot return point.', 'error')
        return
    end

    if #(GetEntityCoords(shift.vehicle) - Config.Depot.returnPoint) > Config.VehicleReturnDistance then
        msg(src, 'Park the van on the depot return spot.', 'error')
        return
    end

    -- Mark as fulfilled before granting anything
    shift.paid = true
    local delivered = #shift.route
    local amount = (delivered * Config.PayPerDelivery) + Config.CompletionBonus
    local citizenid = shift.citizenid

    destroyShiftVehicle(shift)
    Shifts[src] = nil

    local added = Player.Functions.AddMoney(Config.PayAccount, amount, 'audit-delivery-job')
    if added == false then
        msg(src, 'Payment failed, contact staff with the shift details.', 'error')
        sync(src)
        return
    end

    MySQL.query([[
        INSERT INTO audit_delivery_stats (citizenid, deliveries, earnings, last_shift)
        VALUES (?, ?, ?, NOW())
        ON DUPLICATE KEY UPDATE deliveries = deliveries + ?, earnings = earnings + ?, last_shift = NOW()
    ]], { citizenid, delivered, amount, delivered, amount })

    msg(src, 'Van returned. You were paid $' .. amount .. '.', 'success')
    sync(src)
end)

AddEventHandler('playerDropped', function()
    local src = source
    clearShift(src)
    Cooldowns[src] = nil
end)

RegisterNetEvent('QBCore:Server:OnPlayerUnload', function(src)
    local target = tonumber(src) or source
    if not target then return end
    clearShift(target)
end)

AddEventHandler('onResourceStop', function(res)
    if res ~= GetCurrentResourceName() then return end
    for src, shift in pairs(Shifts) do
        destroyShiftVehicle(shift)
        Shifts[src] = nil
    end
end)
