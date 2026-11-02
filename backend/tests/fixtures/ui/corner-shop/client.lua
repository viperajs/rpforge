local open = false

local function close()
    open = false
    SetNuiFocus(false, false)
    SendNUIMessage({ action = 'close' })
end

RegisterCommand('shop', function()
    open = true
    SetNuiFocus(true, true)
    SendNUIMessage({ action = 'open', title = Config.Title, items = Config.Items, cash = GetPlayerCash() })
end, false)

RegisterNUICallback('close', function(_, cb)
    close()
    cb('ok')
end)

RegisterNUICallback('buy', function(data, cb)
    TriggerServerEvent('corner_shop:server:buy', data.item)
    cb('ok')
end)

function GetPlayerCash()
    return 0
end
