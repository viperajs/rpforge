RegisterCommand('where', function(source)
    local coords = GetEntityCoords(GetPlayerPed(source))
    print(('%s is at %s'):format(GetPlayerName(source), coords))
end, true)
