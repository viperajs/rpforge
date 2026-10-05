Config = {}

-- Player inventory -----------------------------------------------------------
Config.MaxSlots = 41            -- from the spec: 41 slots
Config.MaxWeight = 120000       -- from the spec: 120000 g (120 kg)
Config.HotbarSlots = 5          -- from the spec: slots 1-5 on the hotbar, keys 1-5

-- Weight bar colours, as a fraction of the carried maximum.
Config.WeightWarningAt = 0.75   -- orange from here
Config.WeightCriticalAt = 0.90  -- from the spec: red at 90 %

-- Keys (RegisterKeyMapping defaults; players rebind them in
-- Settings > Key Bindings > FiveM, and their binding wins over this value).
Config.OpenKey = 'TAB'          -- from the spec: TAB opens the inventory
Config.DisableWeaponWheel = true -- TAB and 1-5 otherwise also open GTA's weapon wheel / switch weapons

-- Look & feel
Config.AccentColor = '#0a84ff'  -- from the spec: accent, configurable

-- Give -------------------------------------------------------------------------
Config.GiveDistance = 3.0       -- from the spec: nearest player within 3 m

-- Ground drops -----------------------------------------------------------------
Config.DropDistance = 5.0       -- from the spec: anyone within 5 m can open a drop
Config.DropExpireMinutes = 30   -- from the spec: drops expire after 30 minutes
Config.DropSlots = 30
Config.DropMaxWeight = 1000000
Config.DropMarker = true        -- small marker above drops within 20 m

-- Stashes opened by other resources: exports['qb-inventory']:OpenInventory(src, id, data)
Config.StashSlots = 50          -- used when the caller passes no data.slots
Config.StashMaxWeight = 1000000 -- used when the caller passes no data.maxweight
Config.StashReachDistance = 10.0 -- metres the player may move from where the stash was opened; 0 = no check
Config.StashSaveInterval = 2000 -- ms between database writes of changed stashes

-- Searching another player: exports['qb-inventory']:OpenInventoryById(src, targetId)
Config.SearchDistance = 3.0

-- Anti-spam (from the spec): at most 10 inventory requests per player per second.
Config.RateLimit = { requests = 10, windowMs = 1000 }

-- Scripts that call AddItem/RemoveItem usually fire qb-inventory:client:ItemBox
-- themselves. Turning this on makes the exports fire it too (double popups for
-- those scripts). Moves, gives, drops, pickups and uses always fire it.
Config.ItemBoxOnExports = false
