local ESX = exports['es_extended']:getSharedObject()
local lastUse = {}

RegisterNetEvent('safe:crack', function()
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end
    if #(GetEntityCoords(GetPlayerPed(src)) - Config.Safe) > 3.0 then return end
    if lastUse[src] and GetGameTimer() - lastUse[src] < 5000 then return end
    lastUse[src] = GetGameTimer()

    if xPlayer.getInventoryItem(Config.Tool).count < 1 then return end
    local opened = MySQL.scalar.await('SELECT COUNT(*) FROM safe_log WHERE opened_at > NOW() - INTERVAL 1 HOUR')
    if opened > 0 then return end
    if xPlayer.getInventoryItem(Config.Tool).count < 1 then return end
    xPlayer.removeInventoryItem(Config.Tool, 1)
    TriggerClientEvent('safe:client:start', src)
end)

AddEventHandler('playerDropped', function()
    lastUse[source] = nil
end)
