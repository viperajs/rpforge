local RESOURCE = GetCurrentResourceName()

AddEventHandler('onResourceStart', function(name)
    if name ~= RESOURCE then return end
    SaveResourceFile(RESOURCE, 'data/boot.json', json.encode({ started = os.time() }), -1)
end)
