Config = {}

-- Optional job restriction. Set to false to allow anyone, or e.g. { name = 'trucker', duty = true }
Config.RequiredJob = false

-- Job giver NPC
Config.NPC = {
    model = 's_m_m_trucker_01',
    coords = vector4(890.61, -2113.05, 30.68, 268.0)
}

-- Depot
Config.Depot = {
    blipCoords = vector3(890.61, -2113.05, 30.68),
    -- Van spawn points, first free point is used
    spawnPoints = {
        vector4(897.35, -2103.48, 30.55, 89.5),
        vector4(897.35, -2108.35, 30.55, 89.5),
        vector4(897.35, -2113.20, 30.55, 89.5)
    },
    -- Where the van has to be brought back
    returnPoint = vector3(897.35, -2103.48, 30.55)
}

Config.VanModel = 'boxville2'

-- Delivery destinations (at least 6)
Config.Deliveries = {
    { label = 'Strawberry 24/7',        coords = vector3(25.72, -1347.30, 29.50) },
    { label = 'Vespucci 24/7',          coords = vector3(-1222.94, -906.94, 12.33) },
    { label = 'Little Seoul LTD',       coords = vector3(-707.52, -914.24, 19.22) },
    { label = 'Sandy Shores 24/7',      coords = vector3(1729.22, 6414.11, 35.04) },
    { label = 'Grapeseed Store',        coords = vector3(1697.00, 4924.40, 42.06) },
    { label = 'Paleto Bay 24/7',        coords = vector3(-96.02, 6455.30, 31.63) },
    { label = 'Harmony Liquor',         coords = vector3(1165.90, 2710.90, 38.16) },
    { label = 'Mirror Park LTD',        coords = vector3(1163.43, -323.84, 69.21) }
}

Config.DeliveriesPerShift = 3

-- Payment (server authoritative)
Config.PayPerDelivery = 260
Config.CompletionBonus = 320
Config.PayAccount = 'cash'

-- Timings / distances
Config.DeliveryDuration = 3000        -- ms the player must hold E at a drop-off
Config.DrawDistance = 25.0            -- marker draw distance
Config.InteractDistance = 2.2         -- NPC interaction distance
Config.DeliveryDistance = 3.0         -- drop-off interaction distance
Config.ReturnDistance = 5.0           -- player distance to depot return point
Config.VehicleReturnDistance = 9.0    -- van distance to depot return point
Config.VanNearDeliveryDistance = 60.0 -- van must be this close to the drop-off
Config.SpawnClearRadius = 4.0         -- radius that must be free of vehicles

Config.Cooldowns = {
    start = 5000,
    action = 750,
    sync = 2000
}

Config.Marker = {
    type = 1,
    scale = vector3(1.6, 1.6, 0.8),
    color = { r = 60, g = 180, b = 255, a = 110 }
}
