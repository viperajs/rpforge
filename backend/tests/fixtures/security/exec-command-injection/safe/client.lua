RegisterCommand('broadcast', function(_, args)
    TriggerServerEvent('fixture_broadcast:send', table.concat(args, ' '))
end, false)
