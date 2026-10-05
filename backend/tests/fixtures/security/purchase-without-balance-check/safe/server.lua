RegisterNetEvent('fixture_phoneshop:server:buy', function(item)
    local src = source
    local price = Config.Phones[item]
    if not price then return end
    if #(GetEntityCoords(GetPlayerPed(src)) - Config.Counter) > 5.0 then return end
    local player = exports.qbx_core:GetPlayer(src)
    if not player then return end
    if player.PlayerData.money.bank < price then
        exports.qbx_core:Notify(src, 'Not enough money in the bank', 'error')
        return
    end
    if not exports.ox_inventory:CanCarryItem(src, item, 1) then return end
    if not exports.qbx_core:RemoveMoney(src, 'bank', price, 'phone-shop') then return end
    exports.ox_inventory:AddItem(src, item, 1)
end)
