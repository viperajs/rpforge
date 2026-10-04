-- Pays whoever fires the event, from anywhere, as often as they like.
RegisterNetEvent('fixture_garbage:server:bagCollected', function()
    local src = source
    local player = exports.qbx_core:GetPlayer(src)
    if not player then return end
    exports.qbx_core:AddMoney(src, 'cash', Config.PayPerBag, 'garbage-run')
end)
