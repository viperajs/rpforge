local webhook = GetConvar('fixture_join_webhook', '')

AddEventHandler('playerJoining', function()
    if webhook == '' then return end
    PerformHttpRequest(webhook, function() end, 'POST',
        json.encode({ content = GetPlayerName(source) .. ' joined' }), { ['Content-Type'] = 'application/json' })
end)
