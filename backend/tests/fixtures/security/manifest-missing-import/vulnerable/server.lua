lib.callback.register('fixture_jobinfo:get', function(source)
    local player = exports.qbx_core:GetPlayer(source)
    return player and player.PlayerData.job.label or nil
end)
