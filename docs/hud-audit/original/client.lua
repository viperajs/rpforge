local QBCore = exports['qb-core']:GetCoreObject()

local isLoggedIn = false
local hudVisible = false
local lastCash, lastBank

local function pushConfig()
    SendNUIMessage({
        action   = 'config',
        position = Config.Position,
        showCash = Config.ShowCash,
        showBank = Config.ShowBank,
        prefix   = Config.CurrencyPrefix,
        animate  = Config.AnimateNumbers,
    })
end

local function setVisible(state)
    if hudVisible == state then return end
    hudVisible = state
    SendNUIMessage({ action = state and 'show' or 'hide' })
end

local function syncFromPlayerData(pd)
    if not pd or not pd.money then return end

    local cash = pd.money.cash or 0
    local bank = pd.money.bank or 0

    if cash ~= lastCash or bank ~= lastBank then
        lastCash, lastBank = cash, bank
        SendNUIMessage({ action = 'money', cash = cash, bank = bank })
    end
end

CreateThread(function()
    Wait(500)
    pushConfig()

    local pd = QBCore.Functions.GetPlayerData()
    if pd and pd.citizenid then
        isLoggedIn = true
        syncFromPlayerData(pd)
    end
end)

CreateThread(function()
    while true do
        Wait(Config.VisibilityCheck)
        setVisible(isLoggedIn and not IsPauseMenuActive())
    end
end)

RegisterNetEvent('QBCore:Client:OnPlayerLoaded', function()
    isLoggedIn = true
    lastCash, lastBank = nil, nil
    pushConfig()
    syncFromPlayerData(QBCore.Functions.GetPlayerData())
end)

RegisterNetEvent('QBCore:Client:OnPlayerUnload', function()
    isLoggedIn = false
    lastCash, lastBank = nil, nil
    setVisible(false)
end)

-- Fires for every PlayerData mutation, money included.
RegisterNetEvent('QBCore:Player:SetPlayerData', function(pd)
    if not isLoggedIn then return end
    syncFromPlayerData(pd)
end)

-- Supplemental refresh used by some qb-core builds on money changes.
-- Values are re-read from PlayerData, so the payload shape does not matter.
RegisterNetEvent('hud:client:OnMoneyChange', function()
    if not isLoggedIn then return end
    syncFromPlayerData(QBCore.Functions.GetPlayerData())
end)

AddEventHandler('onResourceStop', function(resource)
    if resource == GetCurrentResourceName() then
        SendNUIMessage({ action = 'hide' })
    end
end)
