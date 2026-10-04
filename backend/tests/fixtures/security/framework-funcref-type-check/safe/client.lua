local ESX = exports['es_extended']:getSharedObject()

local function playerJob()
    local ok, data = pcall(ESX.GetPlayerData)
    if not ok or type(data) ~= 'table' then return nil end
    return data.job and data.job.name
end

RegisterCommand('fixture_job', function()
    print(playerJob() or 'unknown')
end, false)
