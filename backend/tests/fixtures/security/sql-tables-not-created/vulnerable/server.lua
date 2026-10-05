local function bestAngler()
    return MySQL.scalar.await('SELECT citizenid FROM fishing_stats ORDER BY caught DESC LIMIT 1')
end

AddEventHandler('onResourceStart', function(res)
    if res ~= GetCurrentResourceName() then return end
    print(('[fishing] best angler: %s'):format(tostring(bestAngler())))
end)
