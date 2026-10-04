RegisterNetEvent('fixture_feed:add', function(name, text)
    SendNUIMessage({ action = 'add', name = name, text = text })
end)
