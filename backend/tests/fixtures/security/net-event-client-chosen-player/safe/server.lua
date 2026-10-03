local QBCore = exports['qb-core']:GetCoreObject()
local lastFine = {}

RegisterNetEvent('fixture_fines:server:issue', function(targetId)
    local src = source
    local officer = QBCore.Functions.GetPlayer(src)
    if not officer then return end
    local job = officer.PlayerData.job
    if job.name ~= 'police' or not job.onduty then return end

    local target = QBCore.Functions.GetPlayer(tonumber(targetId))
    if not target or target.PlayerData.source == src then return end

    local officerCoords = GetEntityCoords(GetPlayerPed(src))
    local targetCoords = GetEntityCoords(GetPlayerPed(target.PlayerData.source))
    if #(officerCoords - targetCoords) > Config.MaxDistance then return end

    local cid = officer.PlayerData.citizenid
    if lastFine[cid] and GetGameTimer() - lastFine[cid] < Config.Cooldown then return end
    lastFine[cid] = GetGameTimer()

    target.Functions.RemoveMoney('bank', Config.FineAmount, 'traffic-fine')
end)
