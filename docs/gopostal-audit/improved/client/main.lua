local QBCore = exports['qb-core']:GetCoreObject()

local PlayerData = {}
local route = nil
local routeGen = 0
local carrying = false
local busy = false
local boxProp = nil
local stopBlip, depotBlip = nil, nil
local tracker = { visible = false, hidden = false, payload = nil, expressEndsAt = nil, sentKey = nil }
local pad = { open = false, opening = false, prop = nil }

local CARRY_DICT, CARRY_ANIM = 'anim@heists@box_carry@', 'idle'
local PAD_DICT, PAD_ANIM, PAD_PROP = 'amb@code_human_in_bus_passenger_idles@female@tablet@base', 'base', 'prop_cs_tablet'
local NEAR_STOP = 40.0 -- metres: closer than this, the tracker says to grab a package instead of driving

local function safe(fn)
    local ok, err = pcall(fn)
    if not ok then print(('[qb-gopostal] interact error: %s'):format(tostring(err))) end
end

-- Interactions through ox_target, qb-target, interact or ox_lib's text UI ([E]), whichever the
-- server runs (Config.interaction). A point is { coords = vec3, radius } or { entity, offset (local) };
-- its options are { label, icon, action, canInteract }.
local points = {}
local backend = nil
local textLoopOn = false
local shownText = nil
local promptKey, promptSel = nil, 1

local function pickBackend()
    if backend then return backend end
    local want = Config.interaction or 'auto'
    if want ~= 'auto' then
        backend = want
    elseif GetResourceState('ox_target') == 'started' then
        backend = 'ox_target'
    elseif GetResourceState('qb-target') == 'started' then
        backend = 'qb-target'
    else
        backend = 'prompt'
    end
    print(('[qb-gopostal] interactions through %s'):format(backend))
    return backend
end

local function pointCoords(p)
    if p.entity then
        if not DoesEntityExist(p.entity) then return nil end
        local o = p.offset or vec3(0.0, 0.0, 0.0)
        return GetOffsetFromEntityInWorldCoords(p.entity, o.x, o.y, o.z)
    end
    return p.coords
end

local function usable(p)
    local list = {}
    for _, o in ipairs(p.options) do
        if not o.canInteract or o.canInteract() then list[#list + 1] = o end
    end
    return list
end

-- Entity points only count from where the point is (the van's rear doors), not the whole van
local function atPoint(p)
    local c = pointCoords(p)
    return c ~= nil and #(GetEntityCoords(PlayerPedId()) - c) <= (p.radius or 1.6)
end

local function startTextLoop()
    if textLoopOn then return end
    textLoopOn = true
    CreateThread(function()
        while textLoopOn do
            local wait = 500
            local ped = PlayerPedId()
            local best, bestDist, bestOpts = nil, nil, nil
            if not IsPedInAnyVehicle(ped, false) and not pad.open and not IsEntityDead(ped) then
                local pc = GetEntityCoords(ped)
                for _, p in pairs(points) do
                    local c = pointCoords(p)
                    if c then
                        local d = #(pc - c)
                        if d < 15.0 then wait = 0 end
                        if d <= (p.radius or 1.6) and (not bestDist or d < bestDist) then
                            local opts = usable(p)
                            if #opts > 0 then best, bestDist, bestOpts = p, d, opts end
                        end
                    end
                end
            end
            if best then
                local labels = {}
                for i, o in ipairs(bestOpts) do labels[i] = o.label end
                local key = tostring(best.id) .. '|' .. table.concat(labels, '|')
                local changed = promptKey ~= key
                if changed then
                    promptKey = key
                    promptSel = 1
                end
                if #bestOpts > 1 then
                    -- the mouse wheel (or arrow keys) picks an option instead of switching weapons
                    for _, c in ipairs({ 14, 15, 16, 17 }) do DisableControlAction(0, c, true) end
                    local move = 0
                    if IsDisabledControlJustPressed(0, 14) or IsControlJustPressed(0, 173) then move = 1 end
                    if IsDisabledControlJustPressed(0, 15) or IsControlJustPressed(0, 172) then move = -1 end
                    if move ~= 0 then
                        promptSel = ((promptSel - 1 + move) % #bestOpts) + 1
                        changed = true
                    end
                end
                if changed then
                    if backend == 'textui' then
                        local more = #labels > 1 and ('   %d/%d'):format(promptSel, #labels) or ''
                        lib.showTextUI('[E] ' .. labels[promptSel] .. more)
                        shownText = true
                    else
                        SendNUIMessage({ action = 'promptShow', options = labels, selected = promptSel })
                    end
                end
                if IsControlJustReleased(0, 38) then
                    (bestOpts[promptSel] or bestOpts[1]).action()
                end
            elseif promptKey then
                promptKey = nil
                if backend == 'textui' then
                    lib.hideTextUI()
                    shownText = nil
                else
                    SendNUIMessage({ action = 'promptHide' })
                end
            end
            Wait(wait)
        end
    end)
end

local function removePoint(id)
    local p = points[id]
    if not p then return end
    points[id] = nil
    local b = pickBackend()
    if b == 'ox_target' then
        if p.entity then
            local names = {}
            for i in ipairs(p.options) do names[i] = id .. ':' .. i end
            safe(function() exports.ox_target:removeLocalEntity(p.entity, names) end)
        elseif p.handle then
            safe(function() exports.ox_target:removeZone(p.handle) end)
        end
    elseif b == 'qb-target' then
        if p.entity then
            local labels = {}
            for i, o in ipairs(p.options) do labels[i] = o.label end
            safe(function() exports['qb-target']:RemoveTargetEntity(p.entity, labels) end)
        else
            safe(function() exports['qb-target']:RemoveZone(id) end)
        end
    elseif b == 'interact' then
        if p.entity then
            safe(function() exports.interact:RemoveLocalEntityInteraction(p.entity, id) end)
        else
            safe(function() exports.interact:RemoveInteraction(id) end)
        end
    end
end

local function addPoint(id, p)
    removePoint(id)
    p.id = id
    points[id] = p
    local b = pickBackend()
    local function allowed(o)
        return function() return (not p.entity or atPoint(p)) and (not o.canInteract or o.canInteract()) end
    end
    if b == 'ox_target' then
        local opts = {}
        for i, o in ipairs(p.options) do
            opts[i] = { name = id .. ':' .. i, label = o.label, icon = 'fa-solid fa-' .. (o.icon or 'box'),
                distance = 2.5, canInteract = allowed(o), onSelect = function() o.action() end }
        end
        if p.entity then
            safe(function() exports.ox_target:addLocalEntity(p.entity, opts) end)
        else
            safe(function()
                p.handle = exports.ox_target:addSphereZone({ coords = p.coords, radius = p.radius or 1.6, options = opts })
            end)
        end
    elseif b == 'qb-target' then
        local opts = {}
        for i, o in ipairs(p.options) do
            opts[i] = { label = o.label, icon = 'fas fa-' .. (o.icon or 'box'), canInteract = allowed(o),
                action = function() o.action() end }
        end
        if p.entity then
            safe(function() exports['qb-target']:AddTargetEntity(p.entity, { options = opts, distance = 2.5 }) end)
        else
            safe(function()
                exports['qb-target']:AddCircleZone(id, p.coords, p.radius or 1.6, { name = id, debugPoly = false, useZ = true },
                    { options = opts, distance = 2.5 })
            end)
        end
    elseif b == 'interact' then
        local opts = {}
        for i, o in ipairs(p.options) do opts[i] = { label = o.label, action = o.action, canInteract = o.canInteract } end
        if p.entity then
            safe(function()
                exports.interact:AddLocalEntityInteraction({ entity = p.entity, name = id, id = id, distance = 4.0,
                    interactDst = 1.5, offset = p.offset, options = opts })
            end)
        else
            safe(function()
                exports.interact:AddInteraction({ coords = p.coords, distance = 8.0, interactDst = 1.5, id = id,
                    name = id, options = opts })
            end)
        end
    else
        startTextLoop()
    end
end

local function isGoPostal()
    return PlayerData.job ~= nil and PlayerData.job.name == Config.jobName
end

local function signatureReady()
    return route ~= nil and route.signReadyAt ~= nil and GetGameTimer() >= route.signReadyAt
end

-- Rounded so the tracker only re-renders when the shown distance changes
local function roundDistance(d)
    if d >= 1000.0 then return math.floor(d / 100.0 + 0.5) * 100 end
    if d >= 100.0 then return math.floor(d / 10.0 + 0.5) * 10 end
    return math.floor(d + 0.5)
end

-- What the player should do next, and where
local function objective()
    local pc = GetEntityCoords(PlayerPedId())
    if route.index == 0 then
        local step = route.payPending and 'collect' or 'return'
        return step, 'GoPostal Depot', roundDistance(#(pc - Config.depotCoords))
    end
    local stop = route.stops[route.index]
    if not stop then return nil, nil, nil end
    local dist = #(pc - stop.coords)
    local step
    if carrying then
        if route.routeType == 'Signature' and not signatureReady() then
            step = route.signRequested and 'signing' or 'ring'
        else
            step = 'deliver'
        end
    elseif dist > NEAR_STOP then
        step = 'drive'
    else
        step = 'pickup'
    end
    return step, stop.label, roundDistance(dist)
end

local function nuiPayload()
    local src = tracker.payload
    if not src or not route then return nil end
    local out = {}
    for k, v in pairs(src) do out[k] = v end
    out.step, out.place, out.distance = objective()
    if tracker.expressEndsAt then
        out.expressRemaining = math.max(0, math.floor((tracker.expressEndsAt - GetGameTimer()) / 1000))
    else
        out.expressRemaining = nil
    end
    return out
end

local function hideTracker()
    tracker.sentKey = nil
    if not tracker.visible then return end
    tracker.visible = false
    SendNUIMessage({ action = 'trackerHide' })
end

local function trackerWanted()
    return route ~= nil and tracker.payload ~= nil and not tracker.hidden and not pad.open and isGoPostal()
        and PlayerData.job.onduty == true and not IsPauseMenuActive()
end

-- Opens, closes or refreshes the route tracker; NUI only hears about values that changed
local function syncTracker(force)
    if not trackerWanted() then
        hideTracker()
        return
    end
    local data = nuiPayload()
    if not data then return end
    local key = ('%s|%s|%s'):format(tostring(data.step), tostring(data.place), tostring(data.distance))
    if tracker.visible and not force and key == tracker.sentKey then return end
    tracker.sentKey = key
    SendNUIMessage({ action = tracker.visible and 'trackerUpdate' or 'trackerShow', data = data })
    tracker.visible = true
end

-- Tablet (full screen menu with NUI focus)
local function padBlocked()
    local ped = PlayerPedId()
    local meta = PlayerData.metadata or {}
    if IsEntityDead(ped) or IsPauseMenuActive() or meta.isdead or meta.inlaststand or meta.ishandcuffed then
        return 'You cannot use the tablet right now.'
    end
    if carrying then return 'Deliver the package first.' end
    local veh = GetVehiclePedIsIn(ped, false)
    if veh ~= 0 and GetPedInVehicleSeat(veh, -1) == ped and GetEntitySpeed(veh) > 2.0 then
        return 'Stop the vehicle to use the tablet.'
    end
    return nil
end

local function padProp(on)
    local ped = PlayerPedId()
    if not on then
        if pad.prop and DoesEntityExist(pad.prop) then
            DetachEntity(pad.prop, true, true)
            DeleteEntity(pad.prop)
        end
        pad.prop = nil
        if IsEntityPlayingAnim(ped, PAD_DICT, PAD_ANIM, 3) then StopAnimTask(ped, PAD_DICT, PAD_ANIM, 1.0) end
        return
    end
    if IsPedInAnyVehicle(ped, false) then return end
    pcall(lib.requestAnimDict, PAD_DICT)
    local model = joaat(PAD_PROP)
    pcall(lib.requestModel, model)
    local c = GetEntityCoords(ped)
    pad.prop = CreateObject(model, c.x, c.y, c.z + 0.2, true, true, false)
    SetModelAsNoLongerNeeded(model)
    if pad.prop and DoesEntityExist(pad.prop) then
        AttachEntityToEntity(pad.prop, ped, GetPedBoneIndex(ped, 60309), 0.03, 0.002, -0.0, 10.0, 160.0, 0.0, true, false, false, false, 2, true)
    end
    TaskPlayAnim(ped, PAD_DICT, PAD_ANIM, 3.0, 3.0, -1, 49, 0, false, false, false)
end

local function closePad()
    if not pad.open then return end
    pad.open = false
    SetNuiFocus(false, false)
    SendNUIMessage({ action = 'tabletHide' })
    TriggerScreenblurFadeOut(250)
    padProp(false)
    if route then syncTracker(true) end
end

local function openPad()
    if pad.open or pad.opening then return end
    if not isGoPostal() then
        lib.notify({ title = 'GoPostal', description = 'You do not work for GoPostal.', type = 'error' })
        return
    end
    local blocked = padBlocked()
    if blocked then
        lib.notify({ title = 'GoPostal', description = blocked, type = 'error' })
        return
    end
    pad.opening = true
    local data = lib.callback.await('qb-gopostal:server:tablet', false)
    pad.opening = false
    if type(data) == 'table' and data.busy then return end
    if type(data) ~= 'table' then
        lib.notify({ title = 'GoPostal', description = 'The tablet could not connect. Try again.', type = 'error' })
        return
    end
    if padBlocked() or not isGoPostal() then return end
    local pc = GetEntityCoords(PlayerPedId())
    local toDepot = #(pc - Config.depotCoords)
    data.atDepot = toDepot <= Config.depotRadius
    data.depotDistance = roundDistance(toDepot)
    data.tracker = not tracker.hidden
    if type(data.active) == 'table' and type(data.active.stops) == 'table' and route then
        for i, stop in ipairs(data.active.stops) do
            local own = route.stops[i]
            if own then stop.distance = roundDistance(#(pc - own.coords)) end
        end
    end
    pad.open = true
    hideTracker()
    SetNuiFocus(true, true)
    SendNUIMessage({ action = 'tabletShow', data = data })
    TriggerScreenblurFadeIn(250)
    padProp(true)
    CreateThread(function()
        while pad.open do
            local ped = PlayerPedId()
            local meta = PlayerData.metadata or {}
            if IsEntityDead(ped) or meta.isdead or meta.inlaststand or meta.ishandcuffed or not isGoPostal() then
                closePad()
            end
            Wait(250)
        end
    end)
end

local function startTrackerLoop()
    local gen = routeGen
    CreateThread(function()
        while route and routeGen == gen do
            syncTracker(false)
            Wait(500)
        end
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
    SetCurrentPedWeapon(ped, `WEAPON_UNARMED`, true)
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
    removePoint('gopostal_pickup')
    removePoint('gopostal_deliver')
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
            -- A job vehicle, not ambient traffic: the game's population cleanup must not take it
            SetEntityAsMissionEntity(veh, true, true)
            SetVehicleHasBeenOwnedByPlayer(veh, true)
            SetVehicleNeedsToBeHotwired(veh, false)
            local minDim = GetModelDimensions(GetEntityModel(veh))
            route.rearOffset = vec3(0.0, minDim.y - 0.4, 0.2)
            return veh
        end
    end
    return 0
end

-- Keys for the job vehicle, through whichever key resource the server runs
local function trim(text) return (tostring(text or ''):gsub('^%s+', ''):gsub('%s+$', '')) end

local function giveKeys(veh, plate)
    if veh == 0 or not DoesEntityExist(veh) then return end
    SetVehicleDoorsLocked(veh, 1)
    -- The server sets the plate; wait until it reaches this client, then key the plate the van really has
    local deadline = GetGameTimer() + 3000
    while trim(GetVehicleNumberPlateText(veh)) ~= trim(plate) and GetGameTimer() < deadline do Wait(100) end
    -- Key the server's plate (what the van ends up with); also the one shown now if the sync is late
    local plates = { trim(plate) }
    local shown = trim(GetVehicleNumberPlateText(veh))
    if shown ~= '' and shown ~= plates[1] then plates[#plates + 1] = shown end
    local keys = Config.vehicleKeys
    local function wants(res) return (keys == 'auto' or keys == res) and GetResourceState(res) == 'started' end
    print(('[qb-gopostal] keys for plate(s) %s, qb-vehiclekeys %s'):format(table.concat(plates, ' / '), GetResourceState('qb-vehiclekeys')))
    for _, p in ipairs(plates) do
        if p ~= '' then
            if wants('qb-vehiclekeys') then
                TriggerEvent('vehiclekeys:client:SetOwner', p)
            elseif wants('wasabi_carlock') then
                safe(function() exports.wasabi_carlock:GiveKey(p) end)
            elseif wants('qs-vehiclekeys') then
                safe(function() exports['qs-vehiclekeys']:GiveKeys(p, GetDisplayNameFromVehicleModel(GetEntityModel(veh)), true) end)
            end
        end
    end
    if wants('MrNewbVehicleKeys') then
        safe(function() exports.MrNewbVehicleKeys:GiveKeys(veh) end)
    end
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

local function addStopInteractions()
    removeStopInteractions()
    if not route then return end
    local i = route.index
    local stop = route.stops[i]
    if not stop then return end

    local veh = resolveVan()
    if veh ~= 0 then
        addPoint('gopostal_pickup', {
            entity = veh,
            offset = route.rearOffset,
            radius = 2.0,
            options = {
                {
                    label = 'Take Package',
                    icon = 'box',
                    action = function() CreateThread(function() takePackage(i) end) end,
                    canInteract = function() return route ~= nil and route.index == i and not carrying and not busy end
                }
            }
        })
    else
        lib.notify({ title = 'GoPostal', description = 'Your vehicle is not nearby.', type = 'error' })
    end

    local options = {}
    if route.routeType == 'Signature' then
        options[#options + 1] = {
            label = 'Ring for Signature',
            icon = 'bell',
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
        icon = 'box-open',
        action = function() CreateThread(function() deliverPackage(i) end) end,
        canInteract = function()
            if not route or route.index ~= i or not carrying or busy then return false end
            return route.routeType ~= 'Signature' or signatureReady()
        end
    }

    addPoint('gopostal_deliver', { coords = stop.coords, radius = 2.0, options = options })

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
    hideTracker()
    tracker.payload = nil
    tracker.expressEndsAt = nil
    if depotBlip then SetBlipRoute(depotBlip, false) end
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
    tracker.hidden = false
    startTrackerLoop()
    local gen = routeGen
    CreateThread(function()
        local deadline = GetGameTimer() + 10000
        while GetGameTimer() < deadline do
            if routeGen ~= gen or not route then return end
            if resolveVan() ~= 0 then break end
            Wait(100)
        end
        if routeGen ~= gen or not route then return end
        giveKeys(route.van, data.plate)
        if routeGen ~= gen or not route then return end
        addStopInteractions()
    end)
end)

-- The server picks model, spot and plate; this client creates the van like /car does and reports it
RegisterNetEvent('qb-gopostal:client:spawnVan', function(data)
    if type(data) ~= 'table' or type(data.model) ~= 'string' or not data.spawn then return end
    QBCore.Functions.SpawnVehicle(data.model, function(veh)
        if not veh or veh == 0 then return end
        SetVehicleNumberPlateText(veh, data.plate)
        SetEntityHeading(veh, data.spawn.w)
        SetVehicleDoorsLocked(veh, 1)
        SetEntityAsMissionEntity(veh, true, true)
        SetVehicleHasBeenOwnedByPlayer(veh, true)
        local netId = NetworkGetNetworkIdFromEntity(veh)
        TriggerServerEvent('qb-gopostal:server:vanReady', data.token, netId)
        -- the server refused it or never answered: do not leave a spare van at the depot
        SetTimeout(20000, function()
            if (not route or route.vanNet ~= netId) and DoesEntityExist(veh) then DeleteVehicle(veh) end
        end)
    end, data.spawn, true)
end)

RegisterNetEvent('qb-gopostal:client:carry', function()
    if not route then return end
    startCarry()
    syncTracker(false)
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
        if depotBlip then
            SetBlipRoute(depotBlip, true)
            SetBlipRouteColour(depotBlip, 17)
        end
    end
    syncTracker(false)
end)

RegisterNetEvent('qb-gopostal:client:signature', function(netId, totalMs)
    if not route or type(totalMs) ~= 'number' then return end
    route.signRequested = true
    route.signReadyAt = GetGameTimer() + totalMs
    pcall(lib.requestAnimDict, Config.signature.dict)
    lib.notify({ title = 'GoPostal', description = 'The recipient is coming to sign.', type = 'inform' })
    syncTracker(false)
end)

RegisterNetEvent('qb-gopostal:client:update', function(p)
    if type(p) ~= 'table' or not route then return end
    tracker.payload = p
    route.payPending = p.payPending == true
    if type(p.expressRemaining) == 'number' then
        tracker.expressEndsAt = GetGameTimer() + p.expressRemaining * 1000
    else
        tracker.expressEndsAt = nil
    end
    syncTracker(true)
end)

RegisterNetEvent('qb-gopostal:client:ended', function()
    clearRoute()
end)

-- Framework state
RegisterNetEvent('QBCore:Client:OnPlayerLoaded', function()
    PlayerData = QBCore.Functions.GetPlayerData()
end)

RegisterNetEvent('QBCore:Client:OnPlayerUnload', function()
    closePad()
    clearRoute()
    PlayerData = {}
end)

RegisterNetEvent('QBCore:Player:SetPlayerData', function(val)
    if type(val) ~= 'table' then return end
    PlayerData = val
    if route then syncTracker(false) end
end)

-- Tablet: opens anywhere; starting a route still needs the depot (checked by the server)
RegisterCommand('gopostal_tablet', function()
    if pad.open then
        closePad()
    else
        CreateThread(openPad)
    end
end, false)
RegisterKeyMapping('gopostal_tablet', 'GoPostal: open tablet', 'keyboard', Config.tabletKey)

-- Route tracker: shown for the whole route; the tablet's switch or /gopostalhud hides it
RegisterCommand('gopostalhud', function()
    if not route or not tracker.payload then return end
    tracker.hidden = not tracker.hidden
    syncTracker(true)
end, false)

RegisterNUICallback('tabletClose', function(_, cb)
    closePad()
    cb('ok')
end)

RegisterNUICallback('startRoute', function(data, cb)
    cb('ok')
    local choice = type(data) == 'table' and type(data.type) == 'string' and data.type or nil
    closePad()
    if route then return end
    TriggerServerEvent('qb-gopostal:server:clockIn', choice)
end)

RegisterNUICallback('tracker', function(data, cb)
    tracker.hidden = not (type(data) == 'table' and data.visible == true)
    cb('ok')
end)

RegisterNUICallback('uiReady', function(_, cb)
    SendNUIMessage({ action = 'config', accent = Config.accentColor, closeKey = Config.tabletKey })
    tracker.visible = false
    syncTracker(true)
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

    addPoint('gopostal_clockin', {
            coords = Config.depotCoords,
            radius = 2.0,
            options = {
                {
                    label = 'Open Tablet',
                    icon = 'tablet',
                    action = function() CreateThread(openPad) end,
                    canInteract = function() return isGoPostal() and not pad.open end
                },
                {
                    label = 'Clock In & Start Route',
                    icon = 'clipboard-check',
                    action = function() TriggerServerEvent('qb-gopostal:server:clockIn') end,
                    canInteract = function() return isGoPostal() and route == nil end
                },
                {
                    label = 'Collect Pending Pay',
                    icon = 'money-bill',
                    action = function() TriggerServerEvent('qb-gopostal:server:retryPay') end,
                    canInteract = function() return route ~= nil and route.payPending == true end
                },
                {
                    label = 'Clock Out',
                    icon = 'right-from-bracket',
                    action = function() TriggerServerEvent('qb-gopostal:server:clockOut') end,
                    canInteract = function() return route ~= nil and not route.payPending end
                }
            }
        })
end)

AddEventHandler('onResourceStop', function(res)
    if res ~= GetCurrentResourceName() then return end
    removeStopInteractions()
    stopCarry()
    removePoint('gopostal_clockin')
    textLoopOn = false
    if shownText then lib.hideTextUI() end
    if depotBlip then RemoveBlip(depotBlip) end
    if pad.open then
        SetNuiFocus(false, false)
        TriggerScreenblurFadeOut(0)
    end
    padProp(false)
end)