exports.ox_target:addSphereZone({
    coords = Config.Desk,
    radius = 1.5,
    options = { { label = 'Ring the bell', onSelect = function() TriggerEvent('chat:addMessage', { args = { 'Desk', 'Someone will be with you shortly.' } }) end } },
})
