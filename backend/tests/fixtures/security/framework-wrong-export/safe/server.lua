local QBCore = exports['qb-core']:GetCoreObject()

QBCore.Functions.CreateCallback('fixture_info:getJob', function(source, cb)
    local player = QBCore.Functions.GetPlayer(source)
    cb(player and player.PlayerData.job.name or nil)
end)
