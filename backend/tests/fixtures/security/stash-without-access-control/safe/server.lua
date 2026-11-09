-- ox_inventory itself refuses players outside the group.
CreateThread(function()
    exports.ox_inventory:RegisterStash('police_armory', 'Police armory', 50, 200000, false,
                                       { [Config.Job] = 0 })
end)
