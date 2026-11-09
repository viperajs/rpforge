-- No owner and no groups: anyone who sends openInventory('stash', 'police_armory') is in.
CreateThread(function()
    exports.ox_inventory:RegisterStash('police_armory', 'Police armory', 50, 200000)
end)
