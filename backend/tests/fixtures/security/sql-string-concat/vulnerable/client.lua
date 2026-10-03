RegisterCommand('findnote', function(_, args)
    TriggerServerEvent('fixture_notes:search', table.concat(args, ' '))
end, false)
