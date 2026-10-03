RegisterCommand('platecheck', function()
    SendNUIMessage({ action = 'open' })
end, false)

RegisterNUICallback('search', function(data, cb)
    cb('ok')
end)
