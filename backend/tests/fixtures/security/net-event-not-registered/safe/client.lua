local QBCore = exports['qb-core']:GetCoreObject()
local greeted = false

RegisterNetEvent('QBCore:Client:OnPlayerLoaded', function()
    if greeted then return end
    greeted = true
    QBCore.Functions.Notify(Config.Welcome, 'primary', 5000)
end)
