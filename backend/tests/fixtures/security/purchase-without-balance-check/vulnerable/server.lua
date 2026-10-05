RegisterNetEvent('fixture_phoneshop:server:buy', function(item)
    local src = source
    local price = Config.Phones[item]
    if not price then return end
    if #(GetEntityCoords(GetPlayerPed(src)) - Config.Counter) > 5.0 then return end
    -- Qbox lets bank go negative: this returns true for a player with $0.
    if not exports.qbx_core:RemoveMoney(src, 'bank', price, 'phone-shop') then
        exports.qbx_core:Notify(src, 'Not enough money in the bank', 'error')
        return
    end
    exports.ox_inventory:AddItem(src, item, 1)
end)
