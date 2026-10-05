local QBCore = exports['qb-core']:GetCoreObject()

exports.interact:AddInteraction({
    coords = Config.Desk,
    distance = 4.0,
    interactDst = 1.5,
    id = 'desk_bell',
    options = { { label = 'Ring the bell', action = function()
        QBCore.Functions.Notify('Someone will be with you shortly.', 'primary')
    end } },
})
