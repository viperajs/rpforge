local function bestAngler()
    return MySQL.scalar.await('SELECT citizenid FROM fishing_stats ORDER BY caught DESC LIMIT 1')
end

AddEventHandler('onResourceStart', function(res)
    if res ~= GetCurrentResourceName() then return end
    local ok, err = pcall(MySQL.query.await, [[
        CREATE TABLE IF NOT EXISTS `fishing_stats` (
            `citizenid` VARCHAR(50) NOT NULL,
            `caught` INT NOT NULL DEFAULT 0,
            PRIMARY KEY (`citizenid`)
        )
    ]])
    if not ok then print(('[fishing] could not create fishing_stats: %s'):format(tostring(err))) return end
    print(('[fishing] best angler: %s'):format(tostring(bestAngler())))
end)
