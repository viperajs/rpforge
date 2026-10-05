local QBCore = exports['qb-core']:GetCoreObject()

local function spawnVan()
    QBCore.Functions.SpawnVehicle('speedo', function(veh)
        SetVehicleNumberPlateText(veh, 'WORK' .. GetPlayerServerId(PlayerId()))
        SetEntityHeading(veh, Config.Heading)
        TaskWarpPedIntoVehicle(PlayerPedId(), veh, -1)
        local plate = QBCore.Functions.GetPlate(veh)
        TriggerEvent('vehiclekeys:client:SetOwner', plate)
        SetVehicleDoorsLocked(veh, 1)
    end, Config.Depot, true)
end

CreateThread(function()
    while true do
        local near = #(GetEntityCoords(PlayerPedId()) - Config.Depot) < 3.0
        if near and IsControlJustReleased(0, 38) then spawnVan() end
        Wait(near and 0 or 500)
    end
end)
