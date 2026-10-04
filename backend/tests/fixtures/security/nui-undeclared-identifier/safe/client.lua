RegisterNetEvent('fixture_card:show', function(label)
    SendNUIMessage({ action = 'show', label = label })
end)
