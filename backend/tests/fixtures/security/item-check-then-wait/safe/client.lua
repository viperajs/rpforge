RegisterNetEvent('safe:client:start', function()
    print('cracking')
end)

RegisterCommand('crack', function()
    TriggerServerEvent('safe:crack')
end, false)
