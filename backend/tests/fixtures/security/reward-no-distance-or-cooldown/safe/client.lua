RegisterCommand('dropbag', function()
    TriggerServerEvent('fixture_garbage:server:bagCollected')
end, false)
