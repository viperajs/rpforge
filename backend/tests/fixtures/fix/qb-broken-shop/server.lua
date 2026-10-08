local QBCore = exports['qb-core']:GetCoreObjects()

RegisterNetEvent('qb-broken-shop:server:buy', function(index)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    local item = Config.Items[tonumber(index) or 0]
    if not item then return end
    if Player.Functions.RemoveMoney('cash', item.price, 'corner-shop') then
        Player.Functions.AddItem(item.name, 1)
        TriggerClientEvent('inventory:client:ItemBox', src, QBCore.Shared.Items[item.name], 'add')
    else
        TriggerClientEvent('QBCore:Notify', src, 'Not enough cash', 'error')
    end
end)
