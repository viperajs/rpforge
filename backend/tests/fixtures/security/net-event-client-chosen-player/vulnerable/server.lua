local QBCore = exports['qb-core']:GetCoreObject()

-- The fined player comes straight from the client: any player can fine anyone.
RegisterNetEvent('fixture_fines:server:issue', function(targetId)
    local target = QBCore.Functions.GetPlayer(targetId)
    if not target then return end
    target.Functions.RemoveMoney('bank', Config.FineAmount, 'traffic-fine')
end)
