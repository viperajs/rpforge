local open = false

RegisterCommand('fixture_menu', function()
    if open then return end
    open = true
    SetNuiFocus(true, true)
    SendNUIMessage({ type = 'open' })
end, false)

RegisterNUICallback('close', function(_, cb)
    open = false
    SetNuiFocus(false, false)
    cb({ ok = true })
end)
