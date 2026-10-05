local QBCore = exports['qb-core']:GetCoreObject()

exports('HasItem', function(items, amount)
    local counts = {}
    for _, it in pairs(QBCore.Functions.GetPlayerData().items or {}) do
        counts[it.name] = (counts[it.name] or 0) + (it.amount or 0)
    end
    return (counts[items] or 0) >= (tonumber(amount) or 1)
end)
