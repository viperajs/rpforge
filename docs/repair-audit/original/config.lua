Config = {}

-- Single configurable station.
Config.Station = {
    label   = 'Repair Station',
    coords  = vector3(-337.3, -136.8, 39.01), -- ground level of the marker
    radius  = 5.0,                            -- client interaction radius
    marker  = {
        type         = 1,
        size         = vector3(5.0, 5.0, 0.7),
        color        = { r = 40, g = 160, b = 255, a = 90 },
        zOffset      = -0.95,
        drawDistance = 25.0
    }
}

-- Services. Prices are authoritative and are only read server side for charging.
Config.Services = {
    repair = {
        label       = 'Full Repair',
        description = 'Body, engine, tires and paint',
        price       = 500
    },
    wash = {
        label       = 'Vehicle Wash',
        description = 'Removes dirt and decals',
        price       = 100
    }
}

-- Display order in the NUI menu.
Config.ServiceOrder = { 'repair', 'wash' }

Config.Duration = 5000 -- service duration in milliseconds (server enforced)

Config.MaxSpeed = 1.0 -- vehicle must be stopped (m/s)

-- Server side leniency (network position / speed drift).
Config.ServerDistanceTolerance = 3.0
Config.ServerSpeedTolerance    = 1.5

Config.StartCooldown = 3000 -- ms between two start requests from the same player
