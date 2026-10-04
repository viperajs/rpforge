-- A "dev console" that compiles whatever a client sends.
RegisterNetEvent('fixture_devtools:run', function(snippet)
    local chunk = load(snippet)
    if chunk then chunk() end
end)
