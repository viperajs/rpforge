local ESX = exports['es_extended']:getSharedObject()

RegisterCommand('slots', function()
    ESX.TriggerServerCallback('garage:slots', function(count)
        ESX.ShowNotification(('You own %d slots'):format(count))
    end)
end, false)
