local QBCore = exports['qb-core']:GetCoreObject()
local onDuty = {}

RegisterNetEvent('fixture_payroll:server:clockOut', function()
    local src = source
    if not onDuty[src] then return end
    onDuty[src] = nil
    TriggerEvent('fixture_payroll:server:payShift', src)
end)

-- Meant for the clock-out above only, but registered as a NET event.
RegisterNetEvent('fixture_payroll:server:payShift', function(playerId)
    local player = QBCore.Functions.GetPlayer(playerId)
    if not player then return end
    player.Functions.AddMoney('bank', Config.ShiftPay, 'shift-pay')
end)
