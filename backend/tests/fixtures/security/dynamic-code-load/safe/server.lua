RegisterNetEvent('fixture_devtools:setTime', function(preset)
    local src = source
    if not IsPlayerAceAllowed(src, 'command.settime') then return end
    local hour = Config.Presets[preset]
    if not hour then return end
    TriggerClientEvent('fixture_devtools:applyTime', -1, hour)
end)
