local ESX = exports['es_extended']:getSharedObject()

-- The client names the fish AND the price it is paid.
RegisterNetEvent('fixture_fishmarket:sell', function(fishName, price)
    local xPlayer = ESX.GetPlayerFromId(source)
    if not xPlayer then return end
    xPlayer.removeInventoryItem(fishName, 1)
    xPlayer.addAccountMoney('money', price, 'fish-sale')
end)
