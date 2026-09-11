Config = {}

-- The single locker location.
Config.Locker = {
    coords = vector3(441.0, -981.5, 30.69),
    label = 'Personal Locker'
}

-- Client interaction / drawing distances.
Config.DrawDistance = 10.0
Config.InteractDistance = 1.6

-- Server-side proximity tolerance (must be >= InteractDistance).
Config.ServerDistance = 4.0

-- Note limits.
Config.MaxNoteLength = 300

-- PIN security.
Config.MaxPinAttempts = 5
Config.LockoutSeconds = 60

-- Editing session lifetime (seconds) created by a successful unlock / PIN creation.
Config.SessionSeconds = 60

-- Minimum delay between server actions per player (milliseconds).
Config.ActionCooldownMs = 500

-- Marker appearance.
Config.Marker = {
    type = 21,
    offsetZ = -0.85,
    scale = 0.35,
    color = { r = 60, g = 160, b = 255, a = 130 }
}
