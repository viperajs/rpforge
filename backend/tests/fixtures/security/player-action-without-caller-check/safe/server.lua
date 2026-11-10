local QBCore = exports['qb-core']:GetCoreObject()

local Cuffed = {}

-- Staff tool: the caller's permission is checked on the server before the target moves.
RegisterNetEvent('staff:server:bring', function(targetId)
    local src = source
    if not IsPlayerAceAllowed(src, Config.StaffAce) then return end
    targetId = tonumber(targetId)
    if not targetId or not GetPlayerName(targetId) then return end
    local coords = GetEntityCoords(GetPlayerPed(src))
    SetEntityCoords(GetPlayerPed(targetId), coords.x, coords.y, coords.z, false, false, false, false)
end)

-- Police action: job, duty and the distance between the two players, all read on the server.
RegisterNetEvent('custody:server:cuff', function(targetId)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    targetId = tonumber(targetId)
    if not Player or not targetId or targetId == src then return end
    if Player.PlayerData.job.name ~= Config.PoliceJob or not Player.PlayerData.job.onduty then return end
    local Target = QBCore.Functions.GetPlayer(targetId)
    if not Target then return end
    local distance = #(GetEntityCoords(GetPlayerPed(src)) - GetEntityCoords(GetPlayerPed(targetId)))
    if distance > Config.CuffDistance then return end
    Cuffed[targetId] = not Cuffed[targetId]
    TriggerClientEvent('custody:client:getCuffed', targetId, src)
end)

AddEventHandler('playerDropped', function()
    Cuffed[source] = nil
end)
