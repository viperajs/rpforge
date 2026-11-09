CreateThread(function()
    exports.ox_target:addSphereZone({
        coords = Config.Armory,
        radius = 1.5,
        options = {{
            label = 'Open armory',
            groups = { police = 0 },
            onSelect = function()
                exports.ox_inventory:openInventory('stash', 'police_armory')
            end,
        }},
    })
end)
