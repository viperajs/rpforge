local onShift = {}
local lastBag = {}

RegisterNetEvent('fixture_garbage:server:startShift', function()
    local src = source
    local player = exports.qbx_core:GetPlayer(src)
    if not player then return end
    onShift[player.PlayerData.citizenid] = true
end)

RegisterNetEvent('fixture_garbage:server:bagCollected', function()
    local src = source
    local player = exports.qbx_core:GetPlayer(src)
    if not player then return end
    local cid = player.PlayerData.citizenid
    if not onShift[cid] then return end
    if lastBag[cid] and GetGameTimer() - lastBag[cid] < Config.BagCooldown then return end
    if #(GetEntityCoords(GetPlayerPed(src)) - Config.Depot) > 8.0 then return end
    lastBag[cid] = GetGameTimer()
    exports.qbx_core:AddMoney(src, 'cash', Config.PayPerBag, 'garbage-run')
end)

AddEventHandler('playerDropped', function()
    local player = exports.qbx_core:GetPlayer(source)
    if player then
        onShift[player.PlayerData.citizenid] = nil
        lastBag[player.PlayerData.citizenid] = nil
    end
end)
