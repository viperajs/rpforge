local ESX = exports['es_extended']:getSharedObject()

RegisterNetEvent('fixture_fishmarket:sell', function(fishName)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end

    local price = Config.Prices[fishName]
    if not price then return end

    if #(GetEntityCoords(GetPlayerPed(src)) - Config.Market) > 6.0 then return end

    local item = xPlayer.getInventoryItem(fishName)
    if not item or item.count < 1 then return end

    xPlayer.removeInventoryItem(fishName, 1)
    xPlayer.addAccountMoney('money', price, 'fish-sale')
end)
