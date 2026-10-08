local QBCore = exports['qb-core']:GetCoreObject()

CreateThread(function()
    while true do
        local sleep = 1000
        local ped = PlayerPedId()
        local dist = #(GetEntityCoords(ped) - Config.Shop)
        if dist < 2.0 then
            sleep = 0
            QBCore.Functions.DrawText3D(Config.Shop.x, Config.Shop.y, Config.Shop.z, '[E] Corner shop')
            if IsControlJustPressed(0, 38) then
                TriggerServerEvent('qb-broken-shop:server:buy', 1)
        end
        Wait(sleep)
    end
end)
