local open = false

RegisterCommand('shop', function()
    open = not open
    SetNuiFocus(open, open)
    SendNUIMessage({ action = open and 'open' or 'close' })
end, false)

RegisterNUICallback('close', function(_, cb)
    open = false
    SetNuiFocus(false, false)
    cb('ok')
end)
