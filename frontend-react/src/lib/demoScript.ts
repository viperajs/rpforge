/**
 * Real ScriptForge output — the police-alert resource from the docs, generated
 * from a one-line description. Kept as data so the demo shows actual code
 * rather than a screenshot.
 */
export const SCRIPT_FILES = [
  {
    name: 'server.lua',
    content: `local QBCore = exports['qb-core']:GetCoreObject()
local cooldowns = {}

RegisterNetEvent('pdalert:send', function(description, coords, streetName)
    local src = source
    local player = QBCore.Functions.GetPlayer(src)
    if not player then return end

    local job = player.PlayerData.job
    if job.name ~= 'police' or not job.onduty then
        TriggerClientEvent('ox_lib:notify', src, {
            type = 'error',
            description = 'You must be on-duty police.',
        })
        return
    end

    if type(description) ~= 'string' then return end
    description = description:match('^%s*(.-)%s*$') or ''
    if description == '' then return end
    if #description > Config.MaxDescriptionLength then return end

    if type(coords) ~= 'vector3' and type(coords) ~= 'table' then return end
    if type(streetName) ~= 'string' then streetName = 'Unknown' end

    local cid = player.PlayerData.citizenid
    if cooldowns[cid] and (GetGameTimer() - cooldowns[cid]) < Config.Cooldown then
        TriggerClientEvent('ox_lib:notify', src, {
            type = 'error',
            description = 'You are on cooldown.',
        })
        return
    end
    cooldowns[cid] = GetGameTimer()

    local senderName = player.PlayerData.charinfo.firstname
        .. ' ' .. player.PlayerData.charinfo.lastname

    for _, ply in pairs(QBCore.Functions.GetQBPlayers()) do
        if ply.PlayerData.job.name == 'police' and ply.PlayerData.job.onduty then
            TriggerClientEvent('pdalert:receive', ply.PlayerData.source,
                senderName, description, streetName, coords)
        end
    end
end)

AddEventHandler('playerDropped', function()
    local src = source
    local player = QBCore.Functions.GetPlayer(src)
    if player then
        cooldowns[player.PlayerData.citizenid] = nil
    end
end)`,
  },
  {
    name: 'client.lua',
    content: `RegisterCommand('pdalert', function(source, args)
    local description = table.concat(args, ' ')
    if description == '' then
        lib.notify({ type = 'error', description = 'Usage: /pdalert [description]' })
        return
    end
    if #description > Config.MaxDescriptionLength then
        lib.notify({ type = 'error', description = 'Description too long' })
        return
    end

    local coords     = GetEntityCoords(PlayerPedId())
    local streetHash = GetStreetNameAtCoord(coords.x, coords.y, coords.z)
    local streetName = GetStreetNameFromHashKey(streetHash)

    TriggerServerEvent('pdalert:send', description, coords, streetName)
end, false)

RegisterNetEvent('pdalert:receive', function(senderName, description, streetName, coords)
    lib.notify({
        title       = 'Police Alert - ' .. senderName,
        description = description .. '\\nLocation: ' .. streetName,
        type        = 'inform',
        duration    = Config.NotificationDuration,
        position    = 'top',
    })

    local blip = AddBlipForCoord(coords.x, coords.y, coords.z)
    SetBlipSprite(blip, Config.BlipSprite)
    SetBlipColour(blip, Config.BlipColor)
    SetBlipDisplay(blip, 4)
    SetBlipScale(blip, Config.BlipScale)
    SetBlipAsShortRange(blip, false)
    SetBlipFlashes(blip, true)
    BeginTextCommandSetBlipName('STRING')
    AddTextComponentString('Police Alert: ' .. streetName)
    EndTextCommandSetBlipName(blip)

    SetTimeout(Config.BlipDuration, function()
        if DoesBlipExist(blip) then RemoveBlip(blip) end
    end)
end)`,
  },
  {
    name: 'fxmanifest.lua',
    content: `fx_version 'cerulean'
game 'gta5'
lua54 'yes'

author 'ScriptForge'
description 'Police Alert'
version '1.0.0'

shared_scripts { '@ox_lib/init.lua', 'config.lua' }
client_scripts { 'client.lua' }
server_scripts { 'server.lua' }

dependencies { 'ox_lib', 'qb-core' }`,
  },
];

