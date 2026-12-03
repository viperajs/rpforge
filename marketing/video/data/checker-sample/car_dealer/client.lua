local QBCore = exports['qb-core']:GetCoreObject()

RegisterCommand('dealer', function()
    SetNuiFocus(true, true)
    SendNUIMessage({ action = 'open' })
end)

RegisterNUICallback('close', function(_, cb)
    SetNuiFocus(false, false)
    cb('ok')
end)

local function saveFavourites(list)
    local f = io.open('favourites.json', 'w')
    f:write(json.encode(list))
    f:close()
end
