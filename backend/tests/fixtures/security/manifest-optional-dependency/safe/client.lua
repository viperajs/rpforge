local QBCore = exports['qb-core']:GetCoreObject()

local function ringBell()
    QBCore.Functions.Notify('Someone will be with you shortly.', 'primary')
end

local function ownPrompt()
    CreateThread(function()
        while true do
            local near = #(GetEntityCoords(PlayerPedId()) - Config.Desk) < 1.5
            if near then
                BeginTextCommandDisplayHelp('STRING')
                AddTextComponentSubstringPlayerName('~INPUT_CONTEXT~ Ring the bell')
                EndTextCommandDisplayHelp(0, false, true, -1)
                if IsControlJustReleased(0, 38) then ringBell() end
            end
            Wait(near and 0 or 500)
        end
    end)
end

if GetResourceState('ox_target') == 'started' then
    exports.ox_target:addSphereZone({
        coords = Config.Desk,
        radius = 1.5,
        options = { { label = 'Ring the bell', onSelect = ringBell } },
    })
else
    ownPrompt()
end
