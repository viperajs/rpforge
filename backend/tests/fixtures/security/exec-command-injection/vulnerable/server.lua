-- Client text becomes a server console command (and anything after a ';').
RegisterNetEvent('fixture_broadcast:send', function(text)
    ExecuteCommand('announce ' .. text)
end)
