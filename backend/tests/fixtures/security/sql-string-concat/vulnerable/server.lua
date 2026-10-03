local QBCore = exports['qb-core']:GetCoreObject()

RegisterNetEvent('fixture_notes:search', function(title)
    local src = source
    local player = QBCore.Functions.GetPlayer(src)
    if not player then return end
    local rows = MySQL.query.await("SELECT body FROM fixture_notes WHERE title = '" .. title .. "'")
    TriggerClientEvent('fixture_notes:results', src, rows)
end)
