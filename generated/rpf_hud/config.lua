Config = {
    OpenCommand = 'hud',          -- command to open the settings menu
    UpdateRate  = 200,            -- ms between stat updates

    -- Default preferences applied before the player's saved settings load.
    Defaults = {
        showHealth   = true,
        showArmour   = true,
        showHunger   = true,
        showThirst   = true,
        showStamina  = true,
        showVoice    = true,
        showVehicle  = true,
        useMph       = false,     -- false = km/h, true = mph
        scale        = 1.0,       -- HUD scale multiplier (0.7 - 1.3)
    },
}