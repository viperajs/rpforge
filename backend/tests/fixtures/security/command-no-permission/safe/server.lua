local QBCore = exports['qb-core']:GetCoreObject()

RegisterCommand('givecash', function(source, args)
    if source ~= 0 and not IsPlayerAceAllowed(source, 'command.givecash') then return end
    local target = QBCore.Functions.GetPlayer(tonumber(args[1]))
    local amount = tonumber(args[2])
    if not target or not amount or amount < 1 or amount > Config.MaxGift then return end
    target.Functions.AddMoney('cash', amount, 'admin-gift')
end, true)
