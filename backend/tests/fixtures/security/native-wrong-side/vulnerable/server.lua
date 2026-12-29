RegisterCommand('where', function(source)
    local coords = GetEntityCoords(PlayerPedId())
    print(('%s is at %s'):format(GetPlayerName(source), coords))
end, true)
