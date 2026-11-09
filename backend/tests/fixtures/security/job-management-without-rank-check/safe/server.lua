local QBCore = exports['qb-core']:GetCoreObject()

RegisterNetEvent('mechjobs:server:setGrade', function(targetId, grade)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    local Target = QBCore.Functions.GetPlayer(tonumber(targetId))
    grade = tonumber(grade)
    if not Player or not Target or not grade then return end
    if grade < 0 or grade > Config.MaxGrade then return end
    if Player.PlayerData.job.name ~= Config.Job or Target.PlayerData.job.name ~= Config.Job then return end
    if Target.PlayerData.source == src then return end
    -- The caller outranks the target and cannot promote anyone above themselves.
    if Target.PlayerData.job.grade.level >= Player.PlayerData.job.grade.level then return end
    if grade > Player.PlayerData.job.grade.level then return end
    Target.Functions.SetJob(Config.Job, grade)
    TriggerClientEvent('QBCore:Notify', src, 'Grade updated')
end)
