Config = {
    ThermiteItem   = 'thermite',       -- user spec: required item
    CopsRequired   = 4,                -- user spec: at least 4 police online
    CooldownHours  = 2,                -- user spec: 2 hour per-player cooldown

    VaultDoor      = vector3(253.0, 220.0, 101.0),   -- user spec: vault door location
    InteractDist   = 2.0,

    MinigameTime   = 45000,            -- user spec: 45s timer (ms)
    MinigameAttempts = 3,              -- user spec: three attempts
    DrillTime      = 30000,            -- user spec: 30s drilling (ms)
    LockoutTime    = 600000,           -- user spec: 10 minute door lock on failure (ms)

    PayoutMin      = 15000,            -- user spec: 15000 dirty money
    PayoutMax      = 40000,            -- user spec: 40000 dirty money

    LootStacks     = 6,                -- number of cash stacks to spawn
    LootProp       = 'prop_cash_pile_02',

    -- Police dispatch (job broadcast — see JOB BROADCAST PATTERN)
    JobNames = {
        police = { 'police', 'lspd', 'bcso', 'sheriff' },
    },

    BlipSprite     = 161,
    BlipColor      = 1,
    BlipScale      = 1.2,
    BlipDuration   = 120000,
}