local isOpen = false

local function openMDT()
    if isOpen then return end
    isOpen = true
    SetNuiFocus(true, true)              -- BOTH true: text search inputs must accept typing
    SendNUIMessage({ action = 'open' })
end

local function closeMDT()
    if not isOpen then return end
    isOpen = false
    SetNuiFocus(false, false)            -- release focus BEFORE the close message
    SendNUIMessage({ action = 'close' })
end

RegisterCommand(Config.Command, function()
    -- Server decides whether this officer is allowed; it returns a boolean.
    local allowed = lib.callback.await('mdt:canOpen', false)
    if not allowed then
        lib.notify({ type = 'error', description = 'You are not authorised to use the MDT.' })
        return
    end
    openMDT()
end, false)

-- ---- NUI callbacks: each forwards to a server callback and returns the data ----

RegisterNUICallback('close', function(_, cb)
    closeMDT()
    cb('ok')
end)

RegisterNUICallback('searchCitizens', function(data, cb)
    cb(lib.callback.await('mdt:searchCitizens', false, data.query))
end)

RegisterNUICallback('searchVehicle', function(data, cb)
    cb(lib.callback.await('mdt:searchVehicle', false, data.plate))
end)

RegisterNUICallback('listReports', function(_, cb)
    cb(lib.callback.await('mdt:listReports', false))
end)

RegisterNUICallback('createReport', function(data, cb)
    cb(lib.callback.await('mdt:createReport', false, data))
end)

RegisterNUICallback('listWarrants', function(_, cb)
    cb(lib.callback.await('mdt:listWarrants', false))
end)

RegisterNUICallback('serveWarrant', function(data, cb)
    cb(lib.callback.await('mdt:serveWarrant', false, data.id))
end)