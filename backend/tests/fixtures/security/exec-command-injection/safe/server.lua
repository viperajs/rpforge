RegisterNetEvent('fixture_broadcast:send', function(text)
    local src = source
    if not IsPlayerAceAllowed(src, 'command.broadcast') then return end
    if type(text) ~= 'string' or #text == 0 or #text > Config.MaxLength then return end
    TriggerClientEvent('chat:addMessage', -1, { args = { 'Broadcast', text } })
end)
