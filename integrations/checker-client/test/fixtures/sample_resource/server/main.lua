-- Reading the license key is not setting it: this file is sent.
local hasKey = GetConvar('sv_licenseKey', '') ~= ''

RegisterNetEvent('sample:server:hello', function()
    print(('hello from %s, key configured: %s'):format(GetPlayerName(source), tostring(hasKey)))
end)
