AddEventHandler('playerJoining', function()
    PerformHttpRequest(Config.LogWebhook, function() end, 'POST',
        json.encode({ content = GetPlayerName(source) .. ' joined' }), { ['Content-Type'] = 'application/json' })
end)
