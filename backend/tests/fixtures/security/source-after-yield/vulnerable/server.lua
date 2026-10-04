local QBCore = exports['qb-core']:GetCoreObject()

RegisterNetEvent('fixture_stats:request', function()
    local player = QBCore.Functions.GetPlayer(source)
    if not player then return end
    local row = MySQL.single.await('SELECT kills FROM fixture_stats WHERE citizenid = ?',
        { player.PlayerData.citizenid })
    TriggerClientEvent('fixture_stats:show', source, row)
end)
