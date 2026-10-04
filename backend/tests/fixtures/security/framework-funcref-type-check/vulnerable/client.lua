local ESX = exports['es_extended']:getSharedObject()

local function playerJob()
    if type(ESX.GetPlayerData) ~= 'function' then return nil end
    local data = ESX.GetPlayerData()
    return data and data.job and data.job.name
end

RegisterCommand('fixture_job', function()
    print(playerJob() or 'unknown')
end, false)
