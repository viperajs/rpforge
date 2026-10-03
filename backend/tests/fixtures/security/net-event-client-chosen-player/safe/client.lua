RegisterCommand('fine', function(_, args)
    TriggerServerEvent('fixture_fines:server:issue', tonumber(args[1]))
end, false)
