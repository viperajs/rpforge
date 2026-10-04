RegisterCommand('fixture_board', function()
    SetNuiFocus(true, true)
    SendNUIMessage({ action = 'show' })
end, false)

RegisterNUICallback('close', function(_, cb)
    SetNuiFocus(false, false)
    cb({ ok = true })
end)
