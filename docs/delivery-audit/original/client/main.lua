local QBCore = exports['qb-core']:GetCoreObject()

local playerLoaded = false
local uiReady = false
local state = nil
local npcPed = nil
local depotBlip = nil
local routeBlip = nil
local vehBlip = nil
local vehBlipToken = 0
local holding = false

local function notify(msg, kind)
    QBCore.Functions.Notify(msg, kind or 'primary')
end

local function pushState()
    if not uiReady then return end
    SendNUIMessage({ action = 'state', data = state or { active = false } })
end

local function helpText(text)
    BeginTextCommandDisplayHelp('STRING')
    AddTextComponentSubstringPlayerName(text)
    EndTextCommandDisplayHelp(0, false, true, -1)
end

local function clearRouteBlip()
    if routeBlip and DoesBlipExist(routeBlip) then
        SetBlipRoute(routeBlip, false)
        RemoveBlip(routeBlip)
    end
    routeBlip = nil
end

local function setRouteBlip(coords, label)
    clearRouteBlip()
    routeBlip = AddBlipForCoord(coords.x, coords.y, coords.z)
    SetBlipSprite(routeBlip, 478)
    SetBlipColour(routeBlip, 5)
    SetBlipScale(routeBlip, 0.9)
    SetBlipAsShortRange(routeBlip, false)
    SetBlipRoute(routeBlip, true)
    SetBlipRouteColour(routeBlip, 5)
    BeginTextCommandSetBlipName('STRING')
    AddTextComponentSubstringPlayerName(label)
    EndTextCommandSetBlipName(routeBlip)
end

local function clearVehBlip()
    vehBlipToken = vehBlipToken + 1
    if vehBlip and DoesBlipExist(vehBlip) then
        RemoveBlip(vehBlip)
    end
    vehBlip = nil
end

local function attachVehicleBlip(netId)
    clearVehBlip()
    if type(netId) ~= 'number' then return end
    local token = vehBlipToken
    CreateThread(function()
        local tries = 0
        while tries < 100 and token == vehBlipToken do
            if NetworkDoesNetworkIdExist(netId) then
                local veh = NetToVeh(netId)
                if veh ~= 0 and DoesEntityExist(veh) then
                    if token ~= vehBlipToken then return end
                    vehBlip = AddBlipForEntity(veh)
                    SetBlipSprite(vehBlip, 477)
                    SetBlipColour(vehBlip, 3)
                    SetBlipScale(vehBlip, 0.8)
                    BeginTextCommandSetBlipName('STRING')
                    AddTextComponentSubstringPlayerName('Delivery Van')
                    EndTextCommandSetBlipName(vehBlip)
                    return
                end
            end
            tries = tries + 1
            Wait(100)
        end
    end)
end

local function spawnNpc()
    if npcPed and DoesEntityExist(npcPed) then return end
    local model = joaat(Config.NPC.model)
    RequestModel(model)
    local tries = 0
    while not HasModelLoaded(model) and tries < 200 do
        tries = tries + 1
        Wait(10)
    end
    if not HasModelLoaded(model) then return end
    npcPed = CreatePed(4, model, Config.NPC.coords.x, Config.NPC.coords.y, Config.NPC.coords.z - 1.0, Config.NPC.coords.w, false, false)
    FreezeEntityPosition(npcPed, true)
    SetEntityInvincible(npcPed, true)
    SetBlockingOfNonTemporaryEvents(npcPed, true)
    SetPedDiesWhenInjured(npcPed, false)
    SetModelAsNoLongerNeeded(model)
end

local function createDepotBlip()
    if depotBlip and DoesBlipExist(depotBlip) then return end
    depotBlip = AddBlipForCoord(Config.Depot.blipCoords.x, Config.Depot.blipCoords.y, Config.Depot.blipCoords.z)
    SetBlipSprite(depotBlip, 477)
    SetBlipColour(depotBlip, 2)
    SetBlipScale(depotBlip, 0.8)
    SetBlipAsShortRange(depotBlip, true)
    BeginTextCommandSetBlipName('STRING')
    AddTextComponentSubstringPlayerName('Delivery Depot')
    EndTextCommandSetBlipName(depotBlip)
end

local function drawMarker(coords)
    DrawMarker(Config.Marker.type, coords.x, coords.y, coords.z - 0.95, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
        Config.Marker.scale.x, Config.Marker.scale.y, Config.Marker.scale.z,
        Config.Marker.color.r, Config.Marker.color.g, Config.Marker.color.b, Config.Marker.color.a,
        false, false, 2, false, nil, nil, false)
end

local function currentDestination()
    if not state or not state.active or type(state.destination) ~= 'table' then return nil end
    return vector3(state.destination.x + 0.0, state.destination.y + 0.0, state.destination.z + 0.0)
end

local function holdDelivery()
    if holding then return end
    if not state or not state.active or state.stage ~= 'deliver' then return end
    local dest = currentDestination()
    if not dest then return end

    holding = true
    TriggerServerEvent('audit_delivery_job:server:beginDelivery')

    local ped = PlayerPedId()
    TaskStartScenarioInPlace(ped, 'WORLD_HUMAN_CLIPBOARD', 0, true)

    local startT = GetGameTimer()
    local lastSend = 0
    local ok = true

    while true do
        local elapsed = GetGameTimer() - startT
        if elapsed >= Config.DeliveryDuration then break end
        ped = PlayerPedId()
        if not IsControlPressed(0, 38) then ok = false break end
        if IsPedInAnyVehicle(ped, false) then ok = false break end
        if IsEntityDead(ped) then ok = false break end
        if #(GetEntityCoords(ped) - dest) > (Config.DeliveryDistance + 0.5) then ok = false break end
        if GetGameTimer() - lastSend > 60 then
            lastSend = GetGameTimer()
            SendNUIMessage({ action = 'hold', value = elapsed / Config.DeliveryDuration })
        end
        Wait(0)
    end

    ClearPedTasks(PlayerPedId())
    SendNUIMessage({ action = 'hold', value = 0 })
    holding = false

    if ok then
        TriggerServerEvent('audit_delivery_job:server:completeDelivery')
    else
        notify('Delivery interrupted, hold E to try again.', 'error')
    end
end

RegisterNUICallback('uiReady', function(_, cb)
    uiReady = true
    pushState()
    cb('ok')
end)

RegisterNetEvent('audit_delivery_job:client:syncState', function(data)
    if type(data) ~= 'table' then return end
    if data.active then
        state = data
        if state.stage == 'deliver' and type(state.destination) == 'table' then
            setRouteBlip(vector3(state.destination.x + 0.0, state.destination.y + 0.0, state.destination.z + 0.0),
                'Delivery: ' .. tostring(state.destination.label or 'Drop-off'))
        else
            setRouteBlip(Config.Depot.returnPoint, 'Return the van')
        end
        attachVehicleBlip(state.vehicleNet)
    else
        state = nil
        clearRouteBlip()
        clearVehBlip()
    end
    pushState()
end)

RegisterNetEvent('audit_delivery_job:client:message', function(text, kind)
    if type(text) ~= 'string' then return end
    notify(text, kind)
    if uiReady then
        SendNUIMessage({ action = 'message', text = text, kind = kind or 'info' })
    end
end)

RegisterNetEvent('QBCore:Client:OnPlayerLoaded', function()
    playerLoaded = true
    TriggerServerEvent('audit_delivery_job:server:requestSync')
end)

RegisterNetEvent('QBCore:Client:OnPlayerUnload', function()
    playerLoaded = false
    state = nil
    clearRouteBlip()
    clearVehBlip()
    pushState()
end)

CreateThread(function()
    spawnNpc()
    createDepotBlip()
    local pd = QBCore.Functions.GetPlayerData()
    if pd and pd.citizenid then
        playerLoaded = true
        TriggerServerEvent('audit_delivery_job:server:requestSync')
    end
end)

CreateThread(function()
    local npcCoords = vector3(Config.NPC.coords.x, Config.NPC.coords.y, Config.NPC.coords.z)
    while true do
        local wait = 700
        if playerLoaded then
            local ped = PlayerPedId()
            local coords = GetEntityCoords(ped)

            local dNpc = #(coords - npcCoords)
            if dNpc < Config.DrawDistance then
                wait = 0
                drawMarker(npcCoords)
                if dNpc < Config.InteractDistance then
                    if state and state.active then
                        helpText('Press ~INPUT_CONTEXT~ to cancel your delivery shift')
                    else
                        helpText('Press ~INPUT_CONTEXT~ to start a delivery shift')
                    end
                    if IsControlJustReleased(0, 38) then
                        if state and state.active then
                            TriggerServerEvent('audit_delivery_job:server:cancelShift')
                        else
                            TriggerServerEvent('audit_delivery_job:server:startShift')
                        end
                    end
                end
            end

            if state and state.active then
                if state.stage == 'deliver' then
                    local dest = currentDestination()
                    if dest then
                        local dd = #(coords - dest)
                        if dd < Config.DrawDistance then
                            wait = 0
                            drawMarker(dest)
                            if dd < Config.DeliveryDistance and not holding then
                                if IsPedInAnyVehicle(ped, false) then
                                    helpText('Exit the van to unload the delivery')
                                else
                                    helpText('Hold ~INPUT_CONTEXT~ to unload the delivery')
                                    if IsControlJustPressed(0, 38) then
                                        holdDelivery()
                                    end
                                end
                            end
                        end
                    end
                else
                    local ret = Config.Depot.returnPoint
                    local dr = #(coords - ret)
                    if dr < Config.DrawDistance then
                        wait = 0
                        drawMarker(ret)
                        if dr < Config.ReturnDistance then
                            helpText('Press ~INPUT_CONTEXT~ to return the delivery van')
                            if IsControlJustReleased(0, 38) then
                                TriggerServerEvent('audit_delivery_job:server:returnVehicle')
                            end
                        end
                    end
                end
            end
        end
        Wait(wait)
    end
end)

AddEventHandler('onResourceStop', function(res)
    if res ~= GetCurrentResourceName() then return end
    if npcPed and DoesEntityExist(npcPed) then DeletePed(npcPed) end
    clearRouteBlip()
    clearVehBlip()
    if depotBlip and DoesBlipExist(depotBlip) then RemoveBlip(depotBlip) end
    SetNuiFocus(false, false)
end)
