local QBCore = exports['qb-core']:GetCoreObject()

local isOpen = false
local loggedIn = false
local openGen = 0          -- bumped on open and close; late server replies compare it
local playerItems = {}     -- slot-keyed, from qb-core's PlayerData
local lastSentPlayer = nil -- json of the last list the NUI got
local openPayload = nil    -- { player, other } of the open inventory, for NUI reloads
local drops = {}           -- [id] = vector3
local lastHotbarUse = 0

local ERRORS = {
    rate = 'Slow down.',
    invalid = 'That did not work.',
    empty = 'That slot is empty.',
    amount = 'You do not have that many.',
    weight = 'Not enough room, too heavy.',
    slots = 'No free slot.',
    swap = 'Move the whole stack to swap it.',
    far = 'You are too far away.',
    gone = 'That inventory is gone.',
    closed = 'The inventory is not open.',
    noone = 'No one is close enough.',
    targetweight = 'They cannot carry that.',
    targetslots = 'They have no free slot.',
    notusable = 'You cannot use that.',
    busy = 'You cannot do that right now.',
}

local function notifyError(code)
    if code and ERRORS[code] then QBCore.Functions.Notify(ERRORS[code], 'error') end
end

local function nuiConfig()
    return {
        slots = Config.MaxSlots,
        maxweight = Config.MaxWeight,
        hotbar = Config.HotbarSlots,
        accent = Config.AccentColor,
        warnAt = Config.WeightWarningAt,
        critAt = Config.WeightCriticalAt,
    }
end

local function sendPlayerItems(force)
    local list = InventoryShared.ToList(playerItems)
    local encoded = json.encode(list)
    if not force and encoded == lastSentPlayer then return end
    lastSentPlayer = encoded
    if openPayload then openPayload.player = list end
    SendNUIMessage({ action = 'setPlayer', items = list })
end

local function setHotbarVisible()
    SendNUIMessage({ action = 'hotbar', visible = loggedIn and not IsPauseMenuActive() })
end

local function closeInventory()
    openGen = openGen + 1
    SetNuiFocus(false, false)
    if not isOpen then return end
    isOpen = false
    openPayload = nil
    SendNUIMessage({ action = 'close' })
    TriggerServerEvent('qb-inventory:server:closeInventory')
end

local function canAct()
    if not loggedIn or IsPauseMenuActive() then return false end
    local meta = QBCore.Functions.GetPlayerData().metadata or {}
    return not (meta.isdead or meta.inlaststand or meta.ishandcuffed)
end

local function refreshPlayerData()
    local data = QBCore.Functions.GetPlayerData()
    playerItems = data and data.items or {}
    sendPlayerItems(true)
end

-----------------------------------------------------------------------------
-- Keys
-----------------------------------------------------------------------------

RegisterCommand('inventory', function()
    if isOpen or not canAct() or IsNuiFocused() then return end
    TriggerServerEvent('qb-inventory:server:openInventory')
end, false)
RegisterKeyMapping('inventory', 'Open inventory', 'keyboard', Config.OpenKey)

local function useSlot(slot)
    QBCore.Functions.TriggerCallback('qb-inventory:server:useItem', function(res)
        if not res or not res.ok then
            notifyError(res and res.error)
            return
        end
        if res.close and isOpen then closeInventory() end
    end, slot)
end

for i = 1, Config.HotbarSlots do
    RegisterCommand('slot_' .. i, function()
        if isOpen or not canAct() or IsNuiFocused() then return end
        if GetGameTimer() - lastHotbarUse < 250 then return end
        lastHotbarUse = GetGameTimer()
        local hasItem = false
        for key, item in pairs(playerItems) do
            if (tonumber(item.slot) or tonumber(key)) == i then hasItem = true break end
        end
        if hasItem then useSlot(i) end
    end, false)
    RegisterKeyMapping('slot_' .. i, ('Use hotbar slot %d'):format(i), 'keyboard', tostring(i))
end

-- TAB and 1-5 are also GTA's weapon wheel / weapon slots; this has to run every frame.
CreateThread(function()
    while true do
        if loggedIn and Config.DisableWeaponWheel then
            BlockWeaponWheelThisFrame()
            DisableControlAction(0, 37, true)  -- INPUT_SELECT_WEAPON (TAB)
            DisableControlAction(0, 157, true) -- weapon slot 1
            DisableControlAction(0, 158, true) -- weapon slot 2
            DisableControlAction(0, 160, true) -- weapon slot 3
            DisableControlAction(0, 164, true) -- weapon slot 4
            DisableControlAction(0, 165, true) -- weapon slot 5
            HideHudComponentThisFrame(19)      -- weapon wheel
            HideHudComponentThisFrame(20)      -- weapon wheel stats
            Wait(0)
        else
            Wait(500)
        end
    end
end)

-- Hide the hotbar while the pause menu is up.
CreateThread(function()
    local paused = false
    while true do
        Wait(500)
        local now = IsPauseMenuActive()
        if now ~= paused then
            paused = now
            setHotbarVisible()
        end
    end
end)

-----------------------------------------------------------------------------
-- Server -> client
-----------------------------------------------------------------------------

RegisterNetEvent('qb-inventory:client:open', function(payload)
    if type(payload) ~= 'table' or not loggedIn then return end
    openGen = openGen + 1
    isOpen = true
    openPayload = { player = payload.player or {}, other = payload.other }
    lastSentPlayer = json.encode(openPayload.player)
    SetNuiFocus(true, true)
    SendNUIMessage({ action = 'open', player = openPayload.player, other = openPayload.other })
end)

RegisterNetEvent('qb-inventory:client:otherUpdate', function(other)
    if not isOpen or type(other) ~= 'table' then return end
    openPayload.other = other
    SendNUIMessage({ action = 'setOther', other = other })
end)

RegisterNetEvent('qb-inventory:client:closeInventory', function()
    closeInventory()
end)

RegisterNetEvent('qb-inventory:client:ItemBox', function(itemData, kind, amount)
    if type(itemData) ~= 'table' or type(itemData.name) ~= 'string' then return end
    SendNUIMessage({
        action = 'itemBox',
        item = { name = itemData.name, label = itemData.label or itemData.name, image = itemData.image },
        kind = kind,
        amount = tonumber(amount),
    })
end)

RegisterNetEvent('qb-inventory:client:requiredItems', function(items, show)
    local list = {}
    if type(items) == 'table' then
        for _, entry in pairs(items) do
            local name = type(entry) == 'table' and (entry.name or (entry.item and entry.item.name)) or nil
            if type(name) == 'string' then
                local def = QBCore.Shared.Items[name:lower()]
                list[#list + 1] = { name = name, label = def and def.label or name, image = def and def.image or nil }
            end
        end
    end
    SendNUIMessage({ action = 'required', items = list, show = show == true })
end)

RegisterNetEvent('qb-inventory:client:dropCreated', function(id, coords)
    if type(id) == 'string' and coords then drops[id] = coords end
end)

RegisterNetEvent('qb-inventory:client:dropRemoved', function(id)
    if type(id) == 'string' then drops[id] = nil end
end)

RegisterNetEvent('QBCore:Player:SetPlayerData', function(data)
    if type(data) ~= 'table' then return end
    playerItems = data.items or {}
    sendPlayerItems(false)
end)

local function onLoggedIn()
    loggedIn = true
    refreshPlayerData()
    setHotbarVisible()
    QBCore.Functions.TriggerCallback('qb-inventory:server:getDrops', function(list)
        drops = {}
        for _, d in ipairs(list or {}) do drops[d.id] = d.coords end
    end)
end

RegisterNetEvent('QBCore:Client:OnPlayerLoaded', function()
    onLoggedIn()
end)

RegisterNetEvent('QBCore:Client:OnPlayerUnload', function()
    loggedIn = false
    closeInventory()
    playerItems = {}
    sendPlayerItems(true)
    setHotbarVisible()
end)

-----------------------------------------------------------------------------
-- NUI -> client (each request goes to the server; the NUI never decides)
-----------------------------------------------------------------------------

RegisterNUICallback('ready', function(_, cb)
    SendNUIMessage({ action = 'init', config = nuiConfig() })
    sendPlayerItems(true)
    setHotbarVisible()
    if isOpen and openPayload then
        SetNuiFocus(true, true)
        SendNUIMessage({ action = 'open', player = openPayload.player, other = openPayload.other })
    else
        SetNuiFocus(false, false)
    end
    cb('ok')
end)

RegisterNUICallback('close', function(_, cb)
    closeInventory()
    cb('ok')
end)

local function requestFromNui(name, cb, ...)
    if not isOpen then
        cb({ ok = false, error = 'closed' })
        return
    end
    local gen = openGen
    QBCore.Functions.TriggerCallback(name, function(res)
        if gen ~= openGen then
            cb({ ok = false, stale = true })
            return
        end
        res = type(res) == 'table' and res or {}
        if res.other and openPayload then
            openPayload.other = res.other
            SendNUIMessage({ action = 'setOther', other = res.other })
        end
        if not res.ok then notifyError(res.error) end
        cb({ ok = res.ok == true, error = res.error })
        if res.close then closeInventory() end
    end, ...)
end

RegisterNUICallback('move', function(data, cb)
    if type(data) ~= 'table' then cb({ ok = false }) return end
    requestFromNui('qb-inventory:server:moveItem', cb, {
        from = data.from, fromSlot = data.fromSlot, to = data.to, toSlot = data.toSlot, amount = data.amount,
    })
end)

RegisterNUICallback('use', function(data, cb)
    if type(data) ~= 'table' then cb({ ok = false }) return end
    requestFromNui('qb-inventory:server:useItem', cb, data.slot)
end)

RegisterNUICallback('give', function(data, cb)
    if type(data) ~= 'table' then cb({ ok = false }) return end
    requestFromNui('qb-inventory:server:giveItem', cb, data.slot, data.amount)
end)

RegisterNUICallback('drop', function(data, cb)
    if type(data) ~= 'table' then cb({ ok = false }) return end
    requestFromNui('qb-inventory:server:dropItem', cb, data.slot, data.amount)
end)

-----------------------------------------------------------------------------
-- Drop markers
-----------------------------------------------------------------------------

local function hexToRgb(hex)
    local r, g, b = tostring(hex):match('^#?(%x%x)(%x%x)(%x%x)$')
    if not r then return 10, 132, 255 end
    return tonumber(r, 16), tonumber(g, 16), tonumber(b, 16)
end

CreateThread(function()
    local r, g, b = hexToRgb(Config.AccentColor)
    while true do
        local sleep = 1000
        if loggedIn and Config.DropMarker and next(drops) then
            local pos = GetEntityCoords(PlayerPedId())
            for _, c in pairs(drops) do
                if #(pos - c) < 20.0 then
                    sleep = 0
                    DrawMarker(2, c.x, c.y, c.z - 0.4, 0.0, 0.0, 0.0, 180.0, 0.0, 0.0, 0.2, 0.2, 0.15, r, g, b, 170, true, true, 2, false, nil, nil, false)
                end
            end
        end
        Wait(sleep)
    end
end)

-----------------------------------------------------------------------------
-- Exports and lifecycle
-----------------------------------------------------------------------------

-- qb-core's client QBCore.Functions.HasItem calls this.
exports('HasItem', function(items, amount)
    local function count(name)
        local total = 0
        for _, item in pairs(playerItems) do
            if type(item) == 'table' and item.name == name then total = total + (tonumber(item.amount) or 0) end
        end
        return total
    end
    local need = tonumber(amount)
    if type(items) == 'string' then return count(items) >= (need or 1) end
    if type(items) ~= 'table' or next(items) == nil then return false end
    for key, value in pairs(items) do
        local name = type(key) == 'string' and key or value
        local wanted = need or (type(key) == 'string' and tonumber(value)) or 1
        if type(name) ~= 'string' or count(name) < wanted then return false end
    end
    return true
end)

AddEventHandler('onResourceStart', function(resource)
    if resource ~= GetCurrentResourceName() then return end
    if LocalPlayer.state.isLoggedIn then onLoggedIn() end
end)

AddEventHandler('onResourceStop', function(resource)
    if resource ~= GetCurrentResourceName() then return end
    SetNuiFocus(false, false)
end)
