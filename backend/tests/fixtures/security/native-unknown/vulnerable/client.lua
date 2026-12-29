local function drawHelp(text)
    SetTextFont(4)
    SetTextScale(0.35, 0.35)
    SetTextProminent(true)
    SetTextEntry('STRING')
    AddTextComponentString(text)
    DrawText(0.5, 0.9)
end

CreateThread(function()
    while true do
        Wait(0)
        drawHelp(Config.Label)
    end
end)
