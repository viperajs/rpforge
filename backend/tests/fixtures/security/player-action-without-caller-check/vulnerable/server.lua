local QBCore = exports['qb-core']:GetCoreObject()

-- Staff tool: bring a player to the caller. Nothing asks whether the caller is staff.
RegisterNetEvent('staff:server:bring', function(targetId)
    local src = source
    local coords = GetEntityCoords(GetPlayerPed(src))
    SetEntityCoords(GetPlayerPed(targetId), coords.x, coords.y, coords.z, false, false, false, false)
end)

-- Police action: the target is told it is cuffed by whoever sent the event, from anywhere.
RegisterNetEvent('custody:server:cuff', function(targetId)
    local src = source
    TriggerClientEvent('custody:client:getCuffed', targetId, src)
end)
