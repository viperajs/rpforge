local function saveScores(scores)
    local file = io.open('scores.txt', 'w')
    file:write(json.encode(scores))
    file:close()
    os.execute('cp scores.txt scores.bak')
end

AddEventHandler('onResourceStop', function(name)
    if name == GetCurrentResourceName() then saveScores({}) end
end)
