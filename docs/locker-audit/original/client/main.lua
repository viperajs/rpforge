local QBCore = exports['qb-core']:GetCoreObject()

local loggedIn = false
local uiOpen = false
local requesting = false
local uiState = nil

local function drawText3D(coords, text)
    SetTextScale(0.33, 0.33)
    SetTextFont(4)
    SetTextProportional(true)
    SetTextColour(255, 255, 255, 215)
    SetTextEntry('STRING')
    SetTextCentre(true)
    AddTextComponentString(text)
    SetDrawOrigin(coords.x, coords.y, coords.z, 0)
    DrawText(0.0, 0.0)
    ClearDrawOrigin()
end

-- Immediate teardown: hides the UI and releases focus (used for forced closes).
local function forceHideUI(notifyServer)
    local wasOpen = uiOpen
    uiOpen = false
    uiState = nil
    SetNuiFocus(false, false)
    SendNUIMessage({ action = 'close' })
    if wasOpen and notifyServer then
        TriggerServerEvent('rp_personal_locker:server:endSession')
    end
end

local function openLocker()
    if uiOpen or requesting then return end
    requesting = true
    QBCore.Functions.TriggerCallback('rp_personal_locker:server:getState', function(res)
        requesting = false
        if type(res) ~= 'table' then
            QBCore.Functions.Notify('The locker is not responding.', 'error')
            return
        end
        if not res.ok then
            QBCore.Functions.Notify(res.message or 'You cannot use this locker.', 'error')
            return
        end
        uiState = {
            action = 'open',
            mode = res.hasPin and 'unlock' or 'create',
            maxLength = Config.MaxNoteLength,
            lockout = tonumber(res.lockout) or 0,
            label = Config.Locker.label
        }
        uiOpen = true
        SetNuiFocus(true, true)
        SendNUIMessage(uiState)
    end)
end

CreateThread(function()
    local pd = QBCore.Functions.GetPlayerData()
    if pd and pd.citizenid then
        loggedIn = true
    end
end)

RegisterNetEvent('QBCore:Client:OnPlayerLoaded', function()
    loggedIn = true
end)

RegisterNetEvent('QBCore:Client:OnPlayerUnload', function()
    loggedIn = false
    forceHideUI(false)
end)

CreateThread(function()
    while true do
        local sleep = 750
        if loggedIn then
            local coords = GetEntityCoords(PlayerPedId())
            local dist = #(coords - Config.Locker.coords)
            if uiOpen then
                sleep = 500
                if dist > Config.DrawDistance then
                    forceHideUI(true)
                    QBCore.Functions.Notify('You moved away from the locker.', 'error')
                end
            elseif dist < Config.DrawDistance then
                sleep = 0
                local m = Config.Marker
                DrawMarker(m.type, Config.Locker.coords.x, Config.Locker.coords.y, Config.Locker.coords.z + m.offsetZ,
                    0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                    m.scale, m.scale, m.scale,
                    m.color.r, m.color.g, m.color.b, m.color.a,
                    true, true, 2, false, nil, nil, false)
                if dist < Config.InteractDistance then
                    drawText3D(vector3(Config.Locker.coords.x, Config.Locker.coords.y, Config.Locker.coords.z + 0.25),
                        '[E] ' .. Config.Locker.label)
                    if IsControlJustReleased(0, 38) then
                        openLocker()
                    end
                end
            end
        end
        Wait(sleep)
    end
end)

RegisterNUICallback('uiReady', function(_, cb)
    if uiOpen and uiState then
        SendNUIMessage(uiState)
    else
        SendNUIMessage({ action = 'close' })
    end
    cb({ ok = true })
end)

RegisterNUICallback('createPin', function(data, cb)
    if not uiOpen or type(data) ~= 'table' or type(data.pin) ~= 'string' then
        cb({ ok = false, message = 'Invalid input.' })
        return
    end
    QBCore.Functions.TriggerCallback('rp_personal_locker:server:createPin', function(res)
        if type(res) ~= 'table' then
            cb({ ok = false, message = 'No response from the locker.' })
            return
        end
        if res.ok then
            uiState = {
                action = 'open',
                mode = 'note',
                note = type(res.note) == 'string' and res.note or '',
                session = tonumber(res.session) or Config.SessionSeconds,
                maxLength = Config.MaxNoteLength,
                label = Config.Locker.label
            }
        elseif res.mode == 'unlock' and uiState then
            uiState.mode = 'unlock'
            uiState.note = nil
        end
        cb(res)
    end, data.pin)
end)

RegisterNUICallback('unlock', function(data, cb)
    if not uiOpen or type(data) ~= 'table' or type(data.pin) ~= 'string' then
        cb({ ok = false, message = 'Invalid input.' })
        return
    end
    QBCore.Functions.TriggerCallback('rp_personal_locker:server:unlock', function(res)
        if type(res) ~= 'table' then
            cb({ ok = false, message = 'No response from the locker.' })
            return
        end
        if res.ok then
            uiState = {
                action = 'open',
                mode = 'note',
                note = type(res.note) == 'string' and res.note or '',
                session = tonumber(res.session) or Config.SessionSeconds,
                maxLength = Config.MaxNoteLength,
                label = Config.Locker.label
            }
        elseif res.mode == 'create' and uiState then
            uiState.mode = 'create'
            uiState.note = nil
        end
        cb(res)
    end, data.pin)
end)

RegisterNUICallback('saveNote', function(data, cb)
    if not uiOpen or type(data) ~= 'table' or type(data.note) ~= 'string' then
        cb({ ok = false, message = 'Invalid note.' })
        return
    end
    QBCore.Functions.TriggerCallback('rp_personal_locker:server:saveNote', function(res)
        if type(res) ~= 'table' then
            cb({ ok = false, message = 'No response from the locker.' })
            return
        end
        if res.ok and uiState then
            uiState.note = type(res.note) == 'string' and res.note or data.note
        elseif res.expired and uiState then
            uiState.mode = 'unlock'
            uiState.note = nil
            uiState.session = nil
        end
        cb(res)
    end, data.note)
end)

-- Called by the NUI after its exit animation finished: release focus exactly once.
RegisterNUICallback('close', function(_, cb)
    forceHideUI(true)
    cb({ ok = true })
end)

AddEventHandler('onResourceStop', function(resource)
    if resource == GetCurrentResourceName() then
        SetNuiFocus(false, false)
    end
end)
