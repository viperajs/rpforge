local QBCore = exports['qb-core']:GetCoreObject()

local settings = nil          -- loaded per-player preferences
local menuOpen = false
local hudVisible = true

-- Apply settings into the NUI.
local function pushSettings()
    if not settings then return end
    SendNUIMessage({ action = 'settings', settings = settings })
end

-- Fetch saved preferences from the server on load.
local function loadSettings()
    settings = lib.callback.await('qbx_hud:fetchSettings', false)
    if not settings then
        settings = {}
        for k, v in pairs(Config.Defaults) do settings[k] = v end
    end
    pushSettings()
end

RegisterNetEvent('QBCore:Client:OnPlayerLoaded', loadSettings)

CreateThread(function()
    Wait(500)
    if LocalPlayer.state.isLoggedIn then
        loadSettings()
    end
end)

-- ── Settings menu ────────────────────────────────────────────────
RegisterCommand(Config.OpenCommand, function()
    if menuOpen or not settings then return end
    menuOpen = true
    SetNuiFocus(true, true)
    SendNUIMessage({ action = 'openMenu', settings = settings })
end, false)

RegisterNUICallback('saveSettings', function(data, cb)
    if type(data) == 'table' then
        for k, v in pairs(data) do
            settings[k] = v
        end
        pushSettings()
        TriggerServerEvent('qbx_hud:saveSettings', settings)
    end
    cb('ok')
end)

RegisterNUICallback('closeMenu', function(_, cb)
    menuOpen = false
    SetNuiFocus(false, false)
    SendNUIMessage({ action = 'closeMenu' })
    cb('ok')
end)

-- ── Stat loop (all read client-side, no server round-trips) ──────
local function getFuel(veh)
    return GetVehicleFuelLevel(veh)
end

CreateThread(function()
    while true do
        Wait(Config.UpdateRate)

        if not settings then goto continue end

        -- Hide whole HUD while paused or another NUI is focused.
        local focused = IsPauseMenuActive() or (IsNuiFocused() and not menuOpen)
        if focused ~= not hudVisible then
            hudVisible = not focused
            SendNUIMessage({ action = 'visible', visible = hudVisible })
        end
        if not hudVisible then goto continue end

        local ped = PlayerPedId()

        -- Health 0-200 in GTA; normalise to 0-100.
        local rawHealth = GetEntityHealth(ped)
        local health = 0
        if rawHealth > 100 then
            health = ((rawHealth - 100) / 100) * 100
        end
        local armour = GetPedArmour(ped)

        -- Hunger / thirst from QBCore metadata.
        local pd = QBCore.Functions.GetPlayerData()
        local hunger = (pd and pd.metadata and pd.metadata.hunger) or 100
        local thirst = (pd and pd.metadata and pd.metadata.thirst) or 100

        -- Stamina: sprint remaining (native returns 0 = full ... 100 = drained).
        local stamina = 100 - GetPlayerSprintStaminaRemaining(PlayerId())
        if stamina < 0 then stamina = 0 elseif stamina > 100 then stamina = 100 end

        -- Voice range via pma-voice statebag (1/2/3), fall back to 2.
        local voice = LocalPlayer.state.proximity and LocalPlayer.state.proximity.index or 2

        local payload = {
            action  = 'stats',
            health  = health,
            armour  = armour,
            hunger  = hunger,
            thirst  = thirst,
            stamina = stamina,
            voice   = voice,
        }

        -- Vehicle panel.
        local veh = GetVehiclePedIsIn(ped, false)
        if veh ~= 0 and GetPedInVehicleSeat(veh, -1) == ped then
            local speedMs = GetEntitySpeed(veh)
            local speed = settings.useMph and (speedMs * 2.236936) or (speedMs * 3.6)
            payload.vehicle = {
                driving      = true,
                speed        = math.floor(speed + 0.5),
                unit         = settings.useMph and 'mph' or 'km/h',
                fuel         = getFuel(veh),
                engine       = (GetVehicleEngineHealth(veh) / 1000) * 100,
                seatbelt     = IsControlPressed(0, 75) == false, -- placeholder; see notes
            }
        else
            payload.vehicle = { driving = false }
        end

        SendNUIMessage(payload)

        ::continue::
    end
end)

-- Seatbelt: toggled with a keybind, tracked client-side.
local seatbeltOn = false
RegisterKeyMapping('+hud_seatbelt', 'Toggle seatbelt', 'keyboard', 'B')
RegisterCommand('+hud_seatbelt', function()
    local ped = PlayerPedId()
    if GetVehiclePedIsIn(ped, false) ~= 0 then
        seatbeltOn = not seatbeltOn
        SendNUIMessage({ action = 'seatbelt', on = seatbeltOn })
    end
end, false)
RegisterCommand('-hud_seatbelt', function() end, false)
