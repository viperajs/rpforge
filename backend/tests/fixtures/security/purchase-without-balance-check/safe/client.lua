RegisterCommand('buyphone', function(_, args)
    TriggerServerEvent('fixture_phoneshop:server:buy', args[1] or 'phone')
end, false)
