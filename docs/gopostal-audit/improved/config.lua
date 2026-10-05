Config = {}

Config.jobName = 'gopostal'
-- 'auto': ox_target if started, else qb-target, else the job's own [E] prompt (scroll to pick an option).
-- 'prompt' forces that prompt, 'textui' uses ox_lib's text UI, 'interact' darktrovx/interact,
-- 'ox_target' / 'qb-target' force a target resource.
Config.interaction = 'auto'
Config.accentColor = '#3b7cff'    -- GoPostal blue; any #rrggbb
Config.tabletKey = 'F7'           -- hides/shows the route tablet (players can rebind it; avoid E: interact + horn)

-- Depot and vehicle spawns
Config.depotCoords = vec3(78.86, 111.95, 81.17)
Config.depotRadius = 4.0
Config.vanSpawn = vec4(66.63, 120.65, 79.08, 160.0)
Config.boxTruckSpawn = vec4(60.95, 124.80, 79.20, 160.0)
Config.vehicles = { van = 'boxville2', boxTruck = 'mule' }
Config.boxProp = 'hei_prop_heist_box'

-- Vehicle keys: 'auto' finds qb-vehiclekeys, qbx_vehiclekeys, wasabi_carlock, qs-vehiclekeys,
-- MrNewbVehicleKeys or Renewed-Vehiclekeys; or name one of them; 'none' only unlocks the doors
Config.vehicleKeys = 'auto'
Config.vehicleSpawn = 'client'    -- 'client': the courier's game spawns the van like /car (recommended); 'server': CreateVehicleServerSetter

-- Route generation
Config.routeSize = { min = 5, max = 8 }
Config.routeCooldown = 30          -- seconds between route starts (per character)
Config.debounceMs = 200            -- server-side anti-spam per interact event
Config.deliverRadius = 8.0         -- metres from the address coord
Config.vanPickupRadius = 8.0       -- metres from the vehicle's centre (the box truck's rear doors are ~5-6 m from it)
Config.pickupMs = 1500
Config.deliverMs = 2500

-- Pay
Config.basePayPerPackage = 85
Config.routeBonus = 250
Config.expressTimerSeconds = 600
Config.expressBonus = 300
Config.fragileHealthThreshold = 200.0
Config.fragilePayMultiplier = 0.5
Config.fragilePollMs = 5000

-- Route types
Config.missionWeights = {
    Standard = 50,
    Fragile = 20,
    Express = 15,
    Signature = 10,
    Bulk = 5
}
Config.unlockLevels = { Standard = 1, Fragile = 1, Express = 3, Signature = 5, Bulk = 8 }
Config.routeLabels = {
    Standard = 'Standard Route',
    Fragile = 'Fragile Route',
    Express = 'Express Route',
    Signature = 'Signature Route',
    Bulk = 'Bulk Freight'
}
Config.routeInfo = {
    Standard = 'Door-to-door parcels around the city.',
    Fragile = 'Crashing the van damages the next package and cuts its pay.',
    Express = 'Beat the clock for an express bonus.',
    Signature = 'The recipient comes out to sign for each parcel.',
    Bulk = 'Heavy freight in a box truck.'
}

-- Tablet (opened anywhere with Config.tabletKey; starting a route still needs the depot)
Config.allowRouteChoice = true     -- false: the tablet starts a random route for your level
Config.leaderboardSize = 10
Config.leaderboardCacheSeconds = 60

-- Signature recipient
Config.signature = {
    models = { 'a_m_y_business_01', 'a_f_y_business_02', 'a_m_m_bevhills_01', 'a_f_m_bevhills_02' },
    spawnDistance = 3.0,
    walkMs = 5000,
    signMs = 4000,
    dict = 'amb@medic@standing@timeofdeath@base',
    anim = 'base'
}

-- Progression (xpPerLevel[n] = total XP required to reach level n)
Config.xpPerDelivery = 10
Config.xpPerRoute = 50
Config.xpPerLevel = { 0, 100, 250, 450, 700, 1000, 1350, 1750, 2200, 2700 }

-- Addresses (door coordinates)
Config.addresses = {
    { coords = vec3(-14.10, -1441.90, 31.10), label = 'Forum Drive' },
    { coords = vec3(-64.52, -1449.47, 32.52), label = 'Forum Drive West' },
    { coords = vec3(126.64, -1929.78, 21.38), label = 'Grove Street' },
    { coords = vec3(85.90, -1959.70, 21.12), label = 'Grove Street South' },
    { coords = vec3(1229.49, -725.43, 60.95), label = 'Mirror Park Blvd' },
    { coords = vec3(1265.85, -648.42, 68.12), label = 'Mirror Park Terrace' },
    { coords = vec3(1302.90, -527.90, 71.46), label = 'Nikola Avenue' },
    { coords = vec3(7.97, 538.48, 176.03), label = 'Whispymound Drive' },
    { coords = vec3(-174.60, 502.50, 137.40), label = 'Hillcrest Avenue' },
    { coords = vec3(346.60, 440.70, 147.70), label = 'Didion Drive' },
    { coords = vec3(-1150.70, -1520.80, 10.63), label = 'Magellan Avenue' },
    { coords = vec3(-1896.30, 642.50, 130.20), label = 'Richman Glen' },
    { coords = vec3(1273.90, -1719.40, 54.77), label = 'Amarillo Vista' },
    { coords = vec3(-817.60, 178.20, 72.22), label = 'Portola Drive' }
}
-- More doors: stand at one in game and run /gopostal_addstop <name> (saved to addresses.json)