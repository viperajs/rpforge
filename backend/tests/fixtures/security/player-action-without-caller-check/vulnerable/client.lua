RegisterNetEvent('custody:client:getCuffed', function(officer)
    local ped = PlayerPedId()
    SetEnableHandcuffs(ped, true)
end)

RegisterCommand('bring', function(_, args)
    TriggerServerEvent('staff:server:bring', tonumber(args[1]))
end, false)

RegisterCommand('cuff', function(_, args)
    TriggerServerEvent('custody:server:cuff', tonumber(args[1]))
end, false)
