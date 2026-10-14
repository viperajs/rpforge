exports.ox_target:addSphereZone({
    coords = Config.Desk,
    radius = 1.5,
    options = { { label = 'Ring the bell', onSelect = function() TriggerEvent('chat:addMessage', { args = { 'Desk', 'Someone will be with you shortly.' } }) end } },
})

-- Optional: used only when the server runs it, so it is not a dependency.
local function started(name) return GetResourceState(name) == 'started' end

if started('qb-target') then
    exports['qb-target']:AddCircleZone('desk_bell', Config.Desk, 1.5, { name = 'desk_bell' }, {
        options = { { label = 'Ring the bell', action = function() TriggerEvent('chat:addMessage', { args = { 'Desk', 'Someone will be with you shortly.' } }) end } },
        distance = 1.5,
    })
end
