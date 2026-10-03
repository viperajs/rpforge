local function saveScores(scores)
    SaveResourceFile(GetCurrentResourceName(), 'data/scores.json', json.encode(scores), -1)
end

AddEventHandler('onResourceStop', function(name)
    if name == GetCurrentResourceName() then saveScores({}) end
end)
