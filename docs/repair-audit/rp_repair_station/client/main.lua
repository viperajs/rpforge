local QBCore = exports['qb-core']:GetCoreObject()

local isLoggedIn = false
local menuOpen   = false
local activeOp   = nil -- { opId = string, veh = entity, endAt = ms }

local function buildServices()
    local out = {}
    for _, id in ipairs(Config.ServiceOrder) do
        local s = Config.Services[id]
        if s then
            out[#out + 1] = {
                id          = id,
                label       = s.label,
                description = s.description,
                price       = s.price
            }
        end
    end
    return out
end

local function DrawText3D(x, y, z, text)
    SetTextScale(0.35, 0.35)
    SetTextFont(4)
    SetTextProportional(1)
    SetTextColour(255, 255, 255, 215)
    SetTextEntry('STRING')
    SetTextCentre(true)
    AddTextComponentString(text)
    SetDrawOrigin(x, y, z, 0)
    DrawText(0.0, 0.0)
    ClearDrawOrigin()
end

-- Local eligibility check (driver of a stopped vehicle inside the station).
local function getEligibleVehicle()
    local ped = PlayerPedId()
    if IsPedDeadOrDying(ped, true) then return nil end
    local veh = GetVehiclePedIsIn(ped, false)
    if veh == 0 or not DoesEntityExist(veh) then return nil end
    if GetPedInVehicleSeat(veh, -1) ~= ped then return nil end
    if #(GetEntityCoords(ped) - Config.Station.coords) > Config.Station.radius then return nil end
    if GetEntitySpeed(veh) > Config.MaxSpeed then return nil end
    return veh
end

local function closeMenu()
    if not menuOpen then return end
    menuOpen = false
    SetNuiFocus(false, false)
    SendNUIMessage({ action = 'close' })
end

local function openMenu()
    if menuOpen or activeOp then return end
    menuOpen = true
    SetNuiFocus(true, true)
    SendNUIMessage({
        action   = 'open',
        title    = Config.Station.label,
        services = buildServices()
    })
end

-- NUI callbacks (cb is invoked exactly once on every path) ---------------------

RegisterNUICallback('ready', function(_, cb)
    SendNUIMessage({
        action   = 'config',
        title    = Config.Station.label,
        services = buildServices()
    })
    if activeOp then
        SendNUIMessage({ action = 'progress', duration = math.max(250, activeOp.endAt - GetGameTimer()), label = activeOp.label })
    elseif menuOpen then
        SendNUIMessage({ action = 'open', title = Config.Station.label, services = buildServices() })
    else
        SendNUIMessage({ action = 'close' })
    end
    cb('ok')
end)

RegisterNUICallback('close', function(_, cb)
    closeMenu()
    cb('ok')
end)

RegisterNUICallback('select', function(data, cb)
    local id = (type(data) == 'table') and data.id or nil
    if type(id) ~= 'string' or not Config.Services[id] then
        closeMenu()
        cb('invalid')
        return
    end

    closeMenu()

    if activeOp then
        QBCore.Functions.Notify('A service is already running.', 'error')
        cb('busy')
        return
    end

    local veh = getEligibleVehicle()
    if not veh then
        QBCore.Functions.Notify('You must be the driver of a stopped vehicle inside the station.', 'error')
        cb('ineligible')
        return
    end

    if not NetworkGetEntityIsNetworked(veh) then
        QBCore.Functions.Notify('This vehicle cannot be serviced.', 'error')
        cb('local')
        return
    end

    TriggerServerEvent('rp_repair_station:server:start', id, NetworkGetNetworkIdFromEntity(veh))
    cb('ok')
end)

-- Server driven progress ------------------------------------------------------

RegisterNetEvent('rp_repair_station:client:begin', function(opId, netId, duration, label)
    if type(opId) ~= 'string' or type(netId) ~= 'number' or type(duration) ~= 'number' then return end
    if activeOp then return end

    local veh = NetworkGetEntityFromNetworkId(netId)
    if not veh or veh == 0 or not DoesEntityExist(veh) then
        TriggerServerEvent('rp_repair_station:server:cancel', opId)
        return
    end

    activeOp = { opId = opId, veh = veh, endAt = GetGameTimer() + duration, label = tostring(label or 'Working...') }
    closeMenu()
    SendNUIMessage({
        action   = 'progress',
        duration = duration,
        label    = tostring(label or 'Working...')
    })

    CreateThread(function()
        while true do
            Wait(200)
            local op = activeOp
            if not op or op.opId ~= opId then return end

            if getEligibleVehicle() ~= op.veh then
                activeOp = nil
                SendNUIMessage({ action = 'progressStop' })
                TriggerServerEvent('rp_repair_station:server:cancel', opId)
                QBCore.Functions.Notify('Service cancelled, you left the station or the driver seat.', 'error')
                return
            end

            if GetGameTimer() >= op.endAt then
                activeOp = nil
                TriggerServerEvent('rp_repair_station:server:complete', opId)
                return
            end
        end
    end)
end)

-- Result: the server has already charged (or refused) before sending this.
RegisterNetEvent('rp_repair_station:client:result', function(ok, service, netId, message)
    activeOp = nil
    SendNUIMessage({ action = 'progressStop' })

    if ok == true and type(service) == 'string' and type(netId) == 'number' then
        local veh = NetworkGetEntityFromNetworkId(netId)
        if veh and veh ~= 0 and DoesEntityExist(veh) then
            if service == 'repair' then
                SetVehicleFixed(veh)
                SetVehicleDeformationFixed(veh)
                SetVehicleUndriveable(veh, false)
                SetVehicleEngineHealth(veh, 1000.0)
                SetVehicleBodyHealth(veh, 1000.0)
                SetVehiclePetrolTankHealth(veh, 1000.0)
                for tyre = 0, 7 do
                    SetVehicleTyreFixed(veh, tyre)
                end
                SetVehicleDirtLevel(veh, 0.0)
                WashDecalsFromVehicle(veh, 1.0)
            elseif service == 'wash' then
                SetVehicleDirtLevel(veh, 0.0)
                WashDecalsFromVehicle(veh, 1.0)
            end
        end
        QBCore.Functions.Notify(tostring(message or 'Service completed.'), 'success')
    else
        QBCore.Functions.Notify(tostring(message or 'Service cancelled.'), 'error')
    end
end)

-- Lifecycle -------------------------------------------------------------------

RegisterNetEvent('QBCore:Client:OnPlayerLoaded', function()
    isLoggedIn = true
end)

RegisterNetEvent('QBCore:Client:OnPlayerUnload', function()
    isLoggedIn = false
    activeOp = nil
    closeMenu()
    SendNUIMessage({ action = 'progressStop' })
end)

CreateThread(function()
    Wait(500)
    local pd = QBCore.Functions.GetPlayerData()
    if pd and pd.citizenid then
        isLoggedIn = true
    end
end)

AddEventHandler('onResourceStop', function(res)
    if res ~= GetCurrentResourceName() then return end
    menuOpen = false
    activeOp = nil
    SetNuiFocus(false, false)
end)

-- Marker / interaction loop
CreateThread(function()
    local st  = Config.Station
    local mk  = st.marker
    while true do
        local wait = 800
        if isLoggedIn then
            local ped   = PlayerPedId()
            local pcs   = GetEntityCoords(ped)
            local dist  = #(pcs - st.coords)

            if dist < mk.drawDistance then
                wait = 0
                DrawMarker(mk.type, st.coords.x, st.coords.y, st.coords.z + mk.zOffset,
                    0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                    mk.size.x, mk.size.y, mk.size.z,
                    mk.color.r, mk.color.g, mk.color.b, mk.color.a,
                    false, false, 2, false, nil, nil, false)

                if not menuOpen and not activeOp and dist <= st.radius then
                    if getEligibleVehicle() then
                        DrawText3D(st.coords.x, st.coords.y, st.coords.z + 0.6, '[E] ' .. st.label)
                        if IsControlJustReleased(0, 38) then
                            openMenu()
                        end
                    end
                end
            end
        end
        Wait(wait)
    end
end)
