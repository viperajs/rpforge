-- Fixture for the extension's tests.
RegisterNetEvent('sample:pay', function(amount)
    local src = source
    -- the mocked checker reports the next line
    print(src, amount)
end)
