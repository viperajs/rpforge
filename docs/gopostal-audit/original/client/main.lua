local QBCore = exports['qb-core']:GetCoreObject()

local PlayerData = {}
local route = nil
local routeGen = 0
local carrying = false
local busy = false
local boxProp = nil
local stopBlip, depotBlip = nil, nil
local pickupInter = nil
local deliverId = nil
local tablet = { visible = false, payload = nil, expressEndsAt = nil, escRunning = false }

local CARRY_DICT, CARRY_ANIM = 'anim@heists@box_carry@', 'idle'

local function safe(fn)
    local ok, err = pcall(fn)
    if not ok then print(('[qb-gopostal] interact error: %s'):format(tostring(err))) end
end

local function isGoPostal()
    return PlayerData.job ~= nil and PlayerData.job.name == Config.jobName
end

local function nuiPayload()
    local src = tablet.payload
    if not src then return nil end
    local out = {}
    for k, v in pairs(src) do out[k] = v end
    if tablet.expressEndsAt then
        out.expressRemaining = math.max(0, math.floor((tablet.expressEndsAt - GetGameTimer()) / 1000))
    else
        out.expressRemaining = nil
    end
    return out
end

local function hideTablet()
    if not tablet.visible then return end
    tablet.visible = false
    SendNUIMessage({ action = 'close' })
end

local function showTablet()
    if tablet.visible or not tablet.payload then return end
    tablet.visible = true
    SendNUIMessage({ action = 'open', data = nuiPayload() })
    if tablet.escRunning then return end
    tablet.escRunning = true
    CreateThread(function()
        while tablet.visible do
            if IsControlJustPressed(0, 200) or IsControlJustPressed(0, 322) then hideTablet() end
            Wait(0)
        end
        tablet.escRunning = false
    end)
end

local function stopCarry()
    carrying = false
    if boxProp and DoesEntityExist(boxProp) then
        DetachEntity(boxProp, true, true)
        DeleteEntity(boxProp)
    end
    boxProp = nil
    local ped = PlayerPedId()
    if IsEntityPlayingAnim(ped, CARRY_DICT, CARRY_ANIM, 3) then
        StopAnimTask(ped, CARRY_DICT, CARRY_ANIM, 1.0)
    end
end

local function startCarry()
    if carrying then return end
    local ped = PlayerPedId()
    pcall(lib.requestAnimDict, CARRY_DICT)
    local model = joaat(Config.boxProp)
    pcall(lib.requestModel, model)
    local c = GetEntityCoords(ped)
    boxProp = CreateObject(model, c.x, c.y, c.z + 0.2, true, true, false)
    SetModelAsNoLongerNeeded(model)
    if boxProp and DoesEntityExist(boxProp) then
        AttachEntityToEntity(boxProp, ped, GetPedBoneIndex(ped, 60309), 0.025, 0.08, 0.255, -145.0, 290.0, 0.0, true, true, false, true, 1, true)
    end
    carrying = true
    CreateThread(function()
        while carrying do
            local p = PlayerPedId()
            if not IsEntityPlayingAnim(p, CARRY_DICT, CARRY_ANIM, 3) then
                TaskPlayAnim(p, CARRY_DICT, CARRY_ANIM, 8.0, -8.0, -1, 49, 0, false, false, false)
            end
            DisableControlAction(0, 21, true)
            DisableControlAction(0, 22, true)
            DisableControlAction(0, 23, true)
            DisableControlAction(0, 24, true)
            DisableControlAction(0, 25, true)
            Wait(0)
        end
    end)
end

local function removeStopInteractions()
    if pickupInter then
        local p = pickupInter
        safe(function() exports.interact:RemoveLocalEntityInteraction(p.entity, p.id) end)
        pickupInter = nil
    end
    if deliverId then
        local id = deliverId
        safe(function() exports.interact:RemoveInteraction(id) end)
        deliverId = nil
    end
    if stopBlip then
        RemoveBlip(stopBlip)
        stopBlip = nil
    end
end

local function resolveVan()
    if not route then return 0 end
    if route.van and route.van ~= 0 and DoesEntityExist(route.van) then return route.van end
    if NetworkDoesNetworkIdExist(route.vanNet) then
        local veh = NetToVeh(route.vanNet)
        if veh ~= 0 and DoesEntityExist(veh) then
            route.van = veh
            local minDim = GetModelDimensions(GetEntityModel(veh))
            route.rearOffset = vec3(0.0, minDim.y - 0.4, 0.2)
            return veh
        end
    end
    return 0
end

local function runProgress(duration, label)
    busy = true
    local ok = lib.progressCircle({
        duration = duration,
        label = label,
        position = 'bottom',
        useWhileDead = false,
        canCancel = true,
        disable = { move = true, car = true, combat = true }
    })
    busy = false
    return ok
end

local function takePackage(i)
    if busy or carrying or not route or route.index ~= i then return end
    if runProgress(Config.pickupMs, 'Grabbing package') and route and route.index == i then
        TriggerServerEvent('qb-gopostal:server:pickup')
    end
end

local function deliverPackage(i)
    if busy or not carrying or not route or route.index ~= i then return end
    if runProgress(Config.deliverMs, 'Delivering package') and route and route.index == i then
        TriggerServerEvent('qb-gopostal:server:deliver')
    end
end

local function signatureReady()
    return route ~= nil and route.signReadyAt ~= nil and GetGameTimer() >= route.signReadyAt
end

local function addStopInteractions()
    removeStopInteractions()
    if not route then return end
    local i = route.index
    local stop = route.stops[i]
    if not stop then return end

    local veh = resolveVan()
    if veh ~= 0 then
        local id = 'gopostal_pickup_' .. i
        safe(function()
            exports.interact:AddLocalEntityInteraction({
                entity = veh,
                name = id,
                id = id,
                distance = 4.0,
                interactDst = 1.5,
                offset = route.rearOffset,
                options = {
                    {
                        label = 'Take Package',
                        action = function() CreateThread(function() takePackage(i) end) end,
                        canInteract = function() return route ~= nil and route.index == i and not carrying and not busy end
                    }
                }
            })
        end)
        pickupInter = { entity = veh, id = id }
    else
        lib.notify({ title = 'GoPostal', description = 'Your vehicle is not nearby.', type = 'error' })
    end

    local options = {}
    if route.routeType == 'Signature' then
        options[#options + 1] = {
            label = 'Ring for Signature',
            action = function()
                if not route or route.index ~= i or route.signRequested then return end
                route.signRequested = true
                local gen = routeGen
                TriggerServerEvent('qb-gopostal:server:signature')
                SetTimeout(3000, function()
                    if route and routeGen == gen and route.index == i and not route.signReadyAt then
                        route.signRequested = false
                    end
                end)
            end,
            canInteract = function() return route ~= nil and route.index == i and carrying and not route.signRequested end
        }
    end
    options[#options + 1] = {
        label = 'Deliver Package',
        action = function() CreateThread(function() deliverPackage(i) end) end,
        canInteract = function()
            if not route or route.index ~= i or not carrying or busy then return false end
            return route.routeType ~= 'Signature' or signatureReady()
        end
    }

    deliverId = 'gopostal_deliver_' .. i
    local id = deliverId
    safe(function()
        exports.interact:AddInteraction({
            coords = stop.coords,
            distance = 8.0,
            interactDst = 1.5,
            id = id,
            name = id,
            options = options
        })
    end)

    stopBlip = AddBlipForCoord(stop.coords.x, stop.coords.y, stop.coords.z)
    SetBlipSprite(stopBlip, 478)
    SetBlipColour(stopBlip, 17)
    SetBlipRoute(stopBlip, true)
    SetBlipRouteColour(stopBlip, 17)
    BeginTextCommandSetBlipName('STRING')
    AddTextComponentSubstringPlayerName('Delivery: ' .. stop.label)
    EndTextCommandSetBlipName(stopBlip)
end

local function clearRoute()
    routeGen = routeGen + 1
    removeStopInteractions()
    stopCarry()
    busy = false
    route = nil
    hideTablet()
    tablet.payload = nil
    tablet.expressEndsAt = nil
end

local function nearInteraction()
    local pc = GetEntityCoords(PlayerPedId())
    if #(pc - Config.depotCoords) < 2.0 then return true end
    if not route then return false end
    local stop = route.stops[route.index]
    if stop and #(pc - stop.coords) < 2.0 then return true end
    if route.van and DoesEntityExist(route.van) and route.rearOffset then
        local rear = GetOffsetFromEntityInWorldCoords(route.van, route.rearOffset.x, route.rearOffset.y, route.rearOffset.z)
        if #(pc - rear) < 2.0 then return true end
    end
    return false
end

-- Server events
RegisterNetEvent('qb-gopostal:client:start', function(data)
    if type(data) ~= 'table' or type(data.stops) ~= 'table' then return end
    clearRoute()
    route = {
        routeType = data.routeType,
        stops = data.stops,
        vanNet = data.vanNet,
        van = 0,
        index = 1,
        payPending = false
    }
    local gen = routeGen
    if data.plate then TriggerEvent('vehiclekeys:client:SetOwner', data.plate) end
    CreateThread(function()
        local deadline = GetGameTimer() + 10000
        while GetGameTimer() < deadline do
            if routeGen ~= gen or not route then return end
            if resolveVan() ~= 0 then break end
            Wait(100)
        end
        if routeGen ~= gen or not route then return end
        addStopInteractions()
    end)
end)

RegisterNetEvent('qb-gopostal:client:carry', function()
    if not route then return end
    startCarry()
end)

RegisterNetEvent('qb-gopostal:client:delivered', function(nextIndex)
    if not route then return end
    stopCarry()
    removeStopInteractions()
    route.signReadyAt = nil
    route.signRequested = false
    if type(nextIndex) == 'number' and nextIndex > 0 then
        route.index = nextIndex
        addStopInteractions()
    else
        route.index = 0
    end
end)

RegisterNetEvent('qb-gopostal:client:signature', function(netId, totalMs)
    if not route or type(totalMs) ~= 'number' then return end
    route.signRequested = true
    route.signReadyAt = GetGameTimer() + totalMs
    pcall(lib.requestAnimDict, Config.signature.dict)
    lib.notify({ title = 'GoPostal', description = 'The recipient is coming to sign.', type = 'inform' })
end)

RegisterNetEvent('qb-gopostal:client:update', function(p)
    if type(p) ~= 'table' or not route then return end
    tablet.payload = p
    route.payPending = p.payPending == true
    if type(p.expressRemaining) == 'number' then
        tablet.expressEndsAt = GetGameTimer() + p.expressRemaining * 1000
    else
        tablet.expressEndsAt = nil
    end
    if tablet.visible then SendNUIMessage({ action = 'update', data = nuiPayload() }) end
end)

RegisterNetEvent('qb-gopostal:client:ended', function()
    clearRoute()
end)

-- Framework state
RegisterNetEvent('QBCore:Client:OnPlayerLoaded', function()
    PlayerData = QBCore.Functions.GetPlayerData()
end)

RegisterNetEvent('QBCore:Client:OnPlayerUnload', function()
    clearRoute()
    PlayerData = {}
end)

RegisterNetEvent('QBCore:Player:SetPlayerData', function(val)
    if type(val) ~= 'table' then return end
    PlayerData = val
    if tablet.visible and (not isGoPostal() or not PlayerData.job.onduty) then hideTablet() end
end)

-- Tablet
RegisterCommand('gopostal_tablet', function()
    if not route or not tablet.payload or not isGoPostal() or not PlayerData.job.onduty then return end
    if IsPauseMenuActive() or nearInteraction() then return end
    if tablet.visible then hideTablet() else showTablet() end
end, false)
RegisterKeyMapping('gopostal_tablet', 'GoPostal: toggle delivery tablet', 'keyboard', Config.tabletKey)

RegisterNUICallback('uiReady', function(_, cb)
    SendNUIMessage({ action = 'config', accent = Config.accentColor })
    if tablet.visible and tablet.payload then
        SendNUIMessage({ action = 'open', data = nuiPayload() })
    end
    cb('ok')
end)

RegisterNUICallback('close', function(_, cb)
    tablet.visible = false
    SetNuiFocus(false, false)
    cb('ok')
end)

-- Depot
CreateThread(function()
    if LocalPlayer.state.isLoggedIn then PlayerData = QBCore.Functions.GetPlayerData() end

    depotBlip = AddBlipForCoord(Config.depotCoords.x, Config.depotCoords.y, Config.depotCoords.z)
    SetBlipSprite(depotBlip, 67)
    SetBlipColour(depotBlip, 17)
    SetBlipScale(depotBlip, 0.8)
    SetBlipAsShortRange(depotBlip, true)
    BeginTextCommandSetBlipName('STRING')
    AddTextComponentSubstringPlayerName('GoPostal Depot')
    EndTextCommandSetBlipName(depotBlip)

    safe(function()
        exports.interact:AddInteraction({
            coords = Config.depotCoords,
            distance = 8.0,
            interactDst = 1.0,
            id = 'gopostal_clockin',
            name = 'gopostal_clockin',
            options = {
                {
                    label = 'Clock In & Start Route',
                    action = function() TriggerServerEvent('qb-gopostal:server:clockIn') end,
                    canInteract = function() return isGoPostal() and route == nil end
                },
                {
                    label = 'Collect Pending Pay',
                    action = function() TriggerServerEvent('qb-gopostal:server:retryPay') end,
                    canInteract = function() return route ~= nil and route.payPending == true end
                },
                {
                    label = 'Clock Out',
                    action = function() TriggerServerEvent('qb-gopostal:server:clockOut') end,
                    canInteract = function() return route ~= nil and not route.payPending end
                }
            }
        })
    end)
end)

AddEventHandler('onResourceStop', function(res)
    if res ~= GetCurrentResourceName() then return end
    removeStopInteractions()
    stopCarry()
    safe(function() exports.interact:RemoveInteraction('gopostal_clockin') end)
    if depotBlip then RemoveBlip(depotBlip) end
    SetNuiFocus(false, false)
end)