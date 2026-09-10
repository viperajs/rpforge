local QBCore = exports['qb-core']:GetCoreObject()

-- In-memory session state only (no database by design; everything is lost on
-- resource restart, which simply invalidates all pending operations).
local ops          = {} -- [src]   = { opId, netId, service, price, startedAt, citizenid, state }
local vehicleLocks = {} -- [netId] = src
local lastStart    = {} -- [src]   = GetGameTimer()

local function notify(src, msg, kind)
    QBCore.Functions.Notify(src, msg, kind or 'error')
end

local function clearOp(src)
    local op = ops[src]
    if op then
        if vehicleLocks[op.netId] == src then
            vehicleLocks[op.netId] = nil
        end
        ops[src] = nil
    end
end

-- Server side validation using OneSync server entity natives.
local function validate(src, netId)
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return nil end

    local ped = GetPlayerPed(src)
    if not ped or ped == 0 or not DoesEntityExist(ped) then return nil end

    local veh = NetworkGetEntityFromNetworkId(netId)
    if not veh or veh == 0 or not DoesEntityExist(veh) then return nil end

    -- must be inside that exact vehicle and in the driver seat
    if GetVehiclePedIsIn(ped) ~= veh then return nil end
    if GetPedInVehicleSeat(veh, -1) ~= ped then return nil end

    local pcs = GetEntityCoords(ped)
    if #(pcs - Config.Station.coords) > (Config.Station.radius + Config.ServerDistanceTolerance) then
        return nil
    end

    if GetEntitySpeed(veh) > (Config.MaxSpeed + Config.ServerSpeedTolerance) then
        return nil
    end

    return Player, veh
end

RegisterNetEvent('rp_repair_station:server:start', function(serviceId, netId)
    local src = source

    if type(serviceId) ~= 'string' then return end
    if type(netId) ~= 'number' or netId <= 0 or netId ~= math.floor(netId) then return end

    local service = Config.Services[serviceId]
    if not service then return end

    local now = GetGameTimer()
    if lastStart[src] and (now - lastStart[src]) < Config.StartCooldown then
        notify(src, 'Please wait a moment before requesting another service.')
        return
    end

    if ops[src] then
        notify(src, 'You already have a service in progress.')
        return
    end

    if vehicleLocks[netId] then
        notify(src, 'This vehicle is already being serviced.')
        return
    end

    local Player = validate(src, netId)
    if not Player then
        notify(src, 'You must be the driver of a stopped vehicle inside the station.')
        return
    end

    local money = Player.PlayerData.money or {}
    if (money.cash or 0) < service.price and (money.bank or 0) < service.price then
        notify(src, ('You need $%s in either cash or bank (balances are not combined).'):format(service.price))
        return
    end

    lastStart[src] = now

    local opId = ('%d:%d:%d'):format(src, now, math.random(100000, 999999))
    ops[src] = {
        opId      = opId,
        netId     = netId,
        service   = serviceId,
        price     = service.price,
        startedAt = now,
        citizenid = Player.PlayerData.citizenid,
        state     = 'active'
    }
    vehicleLocks[netId] = src

    TriggerClientEvent('rp_repair_station:client:begin', src, opId, netId, Config.Duration, service.label)
end)

RegisterNetEvent('rp_repair_station:server:cancel', function(opId)
    local src = source
    if type(opId) ~= 'string' then return end
    local op = ops[src]
    -- Only the owner of the operation can cancel it, and only while it is unpaid.
    if not op or op.opId ~= opId or op.state ~= 'active' then return end
    clearOp(src)
end)

RegisterNetEvent('rp_repair_station:server:complete', function(opId)
    local src = source
    if type(opId) ~= 'string' then return end

    local op = ops[src]
    if not op or op.opId ~= opId then return end
    if op.state ~= 'active' then return end -- duplicate / already finalizing or paid

    -- Server enforced elapsed time (small tolerance for network jitter).
    local elapsed = GetGameTimer() - op.startedAt
    if elapsed < Config.Duration or elapsed > Config.Duration + 15000 then
        clearOp(src)
        TriggerClientEvent('rp_repair_station:client:result', src, false, nil, nil, 'Service cancelled.')
        return
    end

    op.state = 'finalizing' -- lock before any money movement

    local Player = validate(src, op.netId)
    if not Player or Player.PlayerData.citizenid ~= op.citizenid then
        clearOp(src)
        TriggerClientEvent('rp_repair_station:client:result', src, false, nil, nil,
            'Service cancelled, conditions were no longer met.')
        return
    end

    local service = Config.Services[op.service]
    if not service or service.price ~= op.price then
        clearOp(src)
        TriggerClientEvent('rp_repair_station:client:result', src, false, nil, nil, 'Service unavailable.')
        return
    end

    local money   = Player.PlayerData.money or {}
    local account = ((money.cash or 0) >= op.price) and 'cash' or 'bank'
    local paid    = Player.Functions.RemoveMoney(account, op.price, 'repair-station-' .. op.service)

    if not paid then
        -- Definite failure: nothing was charged and nothing was applied.
        clearOp(src)
        TriggerClientEvent('rp_repair_station:client:result', src, false, nil, nil,
            'Payment failed, you were not charged.')
        return
    end

    op.state = 'paid'
    local netId, sid = op.netId, op.service
    clearOp(src)

    -- NOTE ON VERIFICATION LIMITS:
    -- Vehicle body/engine/dirt state is simulated by the owning client. The server
    -- can validate identity, seat, distance, assigned vehicle and elapsed time, and
    -- it charges exactly once per operation id, but it cannot prove that the client
    -- actually applied SetVehicleFixed / SetVehicleDirtLevel. A client acknowledgement
    -- is not proof of success; it is only a UI signal. Payment is therefore committed
    -- on the server against a validated, single-use operation, not on client feedback.
    TriggerClientEvent('rp_repair_station:client:result', src, true, sid, netId,
        ('%s completed for $%s.'):format(service.label, op.price))
end)

-- Lifecycle (server-only hooks) ----------------------------------------------

AddEventHandler('playerDropped', function()
    local src = source
    clearOp(src)
    lastStart[src] = nil
end)

AddEventHandler('QBCore:Server:OnPlayerUnload', function(src)
    if type(src) ~= 'number' then return end
    clearOp(src)
    lastStart[src] = nil
end)

AddEventHandler('onResourceStop', function(res)
    if res ~= GetCurrentResourceName() then return end
    ops          = {}
    vehicleLocks = {}
    lastStart    = {}
end)

-- Sweep abandoned operations (client crashed / stopped responding).
CreateThread(function()
    while true do
        Wait(200)
        local now = GetGameTimer()
        for src, op in pairs(ops) do
            local Player = validate(src, op.netId)
            if op.state == 'active' and ((now - op.startedAt) > (Config.Duration + 15000)
                or not Player or Player.PlayerData.citizenid ~= op.citizenid) then
                clearOp(src)
                TriggerClientEvent('rp_repair_station:client:result', src, false, nil, nil, 'Service cancelled: conditions changed or time expired.')
            end
        end
    end
end)
