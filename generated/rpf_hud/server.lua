local QBCore = exports['qb-core']:GetCoreObject()

-- Column keys that are booleans (stored as 0/1 in MySQL).
local BOOL_KEYS = {
    'showHealth', 'showArmour', 'showHunger', 'showThirst',
    'showStamina', 'showVoice', 'showVehicle', 'useMph',
}

local function rowToSettings(row)
    local s = {}
    for k, v in pairs(Config.Defaults) do s[k] = v end
    if row then
        for _, key in ipairs(BOOL_KEYS) do
            if row[key] ~= nil then s[key] = row[key] == 1 end
        end
        if row.scale ~= nil then s.scale = row.scale + 0.0 end
    end
    return s
end

lib.callback.register('qbx_hud:fetchSettings', function(source)
    local player = QBCore.Functions.GetPlayer(source)
    if not player then return nil end
    local cid = player.PlayerData.citizenid

    local row = MySQL.single.await(
        'SELECT * FROM hud_settings WHERE citizenid = ?',
        { cid }
    )
    return rowToSettings(row)
end)

RegisterNetEvent('qbx_hud:saveSettings', function(data)
    local src = source
    local player = QBCore.Functions.GetPlayer(src)
    if not player then return end
    if type(data) ~= 'table' then return end

    local cid = player.PlayerData.citizenid

    -- Sanitise into typed values (never trust client shapes).
    local vals = {}
    for _, key in ipairs(BOOL_KEYS) do
        vals[key] = (data[key] == true) and 1 or 0
    end

    local scale = tonumber(data.scale) or 1.0
    if scale < 0.7 then scale = 0.7 elseif scale > 1.3 then scale = 1.3 end

    MySQL.prepare.await([[
        INSERT INTO hud_settings
            (citizenid, showHealth, showArmour, showHunger, showThirst,
             showStamina, showVoice, showVehicle, useMph, scale)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON DUPLICATE KEY UPDATE
            showHealth = VALUES(showHealth),
            showArmour = VALUES(showArmour),
            showHunger = VALUES(showHunger),
            showThirst = VALUES(showThirst),
            showStamina = VALUES(showStamina),
            showVoice = VALUES(showVoice),
            showVehicle = VALUES(showVehicle),
            useMph = VALUES(useMph),
            scale = VALUES(scale)
    ]], {
        cid,
        vals.showHealth, vals.showArmour, vals.showHunger, vals.showThirst,
        vals.showStamina, vals.showVoice, vals.showVehicle, vals.useMph, scale,
    })
end)