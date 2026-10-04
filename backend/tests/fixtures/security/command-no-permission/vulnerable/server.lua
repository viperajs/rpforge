local QBCore = exports['qb-core']:GetCoreObject()

RegisterCommand('givecash', function(source, args)
    local target = QBCore.Functions.GetPlayer(tonumber(args[1]))
    if not target then return end
    target.Functions.AddMoney('cash', tonumber(args[2]), 'admin-gift')
end, false)
