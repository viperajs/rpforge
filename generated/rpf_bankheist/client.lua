local QBCore = exports['qb-core']:GetCoreObject()
local heistActive = false
local nuiOpen = false
local lootProps = {}

local function drawText3D(coords, text)
    SetTextScale(0.35, 0.35)
    SetTextFont(4)
    SetTextProminent(true)
    SetTextColour(255, 255, 255, 215)
    SetTextCentre(true)
    SetDrawOrigin(coords.x, coords.y, coords.z, 0)
    BeginTextCommandDisplayText('STRING')
    AddTextComponentSubstringPlayerName(text)
    EndTextCommandDisplayText(0.0, 0.0)
    ClearDrawOrigin()
end

-- Prompt loop near the vault door
CreateThread(function()
    while true do
        local sleep = 1000
        local ped = PlayerPedId()
        local coords = GetEntityCoords(ped)
        local dist = #(coords - Config.VaultDoor)

        if dist < 10.0 then
            sleep = 0
            if dist < Config.InteractDist then
                drawText3D(Config.VaultDoor, '[E] Start Vault Hack')
                if IsControlJustReleased(0, 38) and not heistActive and not nuiOpen then
                    TriggerServerEvent('ps_heist:attemptStart')
                end
            end
        end
        Wait(sleep)
    end
end)

-- Server approved the start (item + cops + cooldown + lockout all validated server-side)
RegisterNetEvent('ps_heist:startMinigame', function()
    if nuiOpen then return end
    heistActive = true
    nuiOpen = true
    SetNuiFocus(true, true)
    SendNUIMessage({
        action   = 'open',
        time     = Config.MinigameTime,
        attempts = Config.MinigameAttempts,
    })
end)

-- NUI reports the outcome of the tracing minigame
RegisterNUICallback('minigameResult', function(data, cb)
    nuiOpen = false
    SetNuiFocus(false, false)
    SendNUIMessage({ action = 'close' })

    if data and data.success then
        TriggerServerEvent('ps_heist:minigameSuccess')
    else
        heistActive = false
        TriggerServerEvent('ps_heist:minigameFailed')
    end
    cb({ ok = true })
end)

RegisterNUICallback('close', function(_, cb)
    nuiOpen = false
    heistActive = false
    SetNuiFocus(false, false)
    SendNUIMessage({ action = 'close' })
    cb({ ok = true })
end)

-- Drilling progress bar after a successful hack
RegisterNetEvent('ps_heist:startDrill', function()
    local success = lib.progressBar({
        duration    = Config.DrillTime,
        label       = 'Drilling vault...',
        useWhileDead = false,
        canCancel   = false,
        disable     = { car = true, move = true, combat = true },
        anim        = { dict = 'anim@heists@fleeca_bank@drilling', clip = 'drill_straight_idle' },
    })

    if success then
        TriggerServerEvent('ps_heist:drillComplete')
    else
        heistActive = false
        TriggerServerEvent('ps_heist:minigameFailed')
    end
end)

-- Spawn lootable cash stacks
RegisterNetEvent('ps_heist:spawnLoot', function()
    heistActive = false
    RequestModel(GetHashKey(Config.LootProp))
    while not HasModelLoaded(GetHashKey(Config.LootProp)) do Wait(10) end

    for i = 1, Config.LootStacks do
        local offset = vector3(Config.VaultDoor.x + (i * 0.4) - 1.2, Config.VaultDoor.y + 1.0, Config.VaultDoor.z - 1.0)
        local prop = CreateObject(GetHashKey(Config.LootProp), offset.x, offset.y, offset.z, false, false, false)
        PlaceObjectOnGroundProperly(prop)
        FreezeEntityPosition(prop, true)
        lootProps[#lootProps + 1] = prop
    end

    lib.notify({ type = 'success', description = 'The vault is open! Grab the cash.' })

    -- Loot pickup loop
    CreateThread(function()
        while #lootProps > 0 do
            Wait(0)
            local ped = PlayerPedId()
            local pcoords = GetEntityCoords(ped)
            for idx, prop in pairs(lootProps) do
                if DoesEntityExist(prop) then
                    local pc = GetEntityCoords(prop)
                    if #(pcoords - pc) < 1.5 then
                        drawText3D(pc, '[E] Grab Cash')
                        if IsControlJustReleased(0, 38) then
                            TriggerServerEvent('ps_heist:grabLoot')
                            DeleteObject(prop)
                            lootProps[idx] = nil
                        end
                    end
                end
            end
        end
    end)
end)

-- Police dispatch: draw a temporary blip at the vault
RegisterNetEvent('ps_heist:policeBlip', function(coords)
    local blip = AddBlipForCoord(coords.x, coords.y, coords.z)
    SetBlipSprite(blip, Config.BlipSprite)
    SetBlipColour(blip, Config.BlipColor)
    SetBlipDisplay(blip, 4)
    SetBlipScale(blip, Config.BlipScale)
    SetBlipAsShortRange(blip, false)
    SetBlipFlashes(blip, true)
    BeginTextCommandSetBlipName('STRING')
    AddTextComponentString('Bank Heist In Progress')
    EndTextCommandSetBlipName(blip)

    Citizen.SetTimeout(Config.BlipDuration, function()
        if DoesBlipExist(blip) then RemoveBlip(blip) end
    end)
end)

RegisterNetEvent('ps_heist:notify', function(payload)
    lib.notify(payload)
end)