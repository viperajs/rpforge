local ESX
if GetResourceState('es_extended') == 'started' then
    local ok, shared = pcall(function()
        return exports['es_extended']:getSharedObject()
    end)
    if ok and shared then
        ESX = shared
    else
        TriggerEvent('esx:getSharedObject', function(obj) ESX = obj end)
    end
end

local doorLockout = 0          -- global timestamp until which the door is locked (ms)
local activeCrew = {}          -- src -> true, players allowed to grab loot this run
-- Stacks each player may still claim this run. The grab debounce only limits
-- how FAST grabLoot can be called; without this counter a modded client can
-- keep firing the event and mint dirty money indefinitely.
local grabsLeft = {}
-- src -> true between minigameSuccess and drillComplete. grabsLeft alone is not
-- enough: drillComplete is what GRANTS it, and its only other guard is
-- activeCrew[src], which stays true while the player still has stacks. Without
-- this flag a modded client re-fires drillComplete between grabs, re-grants its
-- own budget and farms indefinitely.
local drilling = {}
local sharePerPlayer = 0       -- computed dirty-money share per crew member

local function getPolicePlayers()
    local out = {}
    if ESX.GetExtendedPlayers then
        for _, xp in ipairs(ESX.GetExtendedPlayers()) do
            table.insert(out, xp)
        end
    else
        for _, src in ipairs(GetPlayers()) do
            local xp = ESX.GetPlayerFromId(tonumber(src))
            if xp then table.insert(out, xp) end
        end
    end
    return out
end

local function isPoliceJob(jobName)
    for _, name in ipairs(Config.JobNames.police) do
        if jobName == name then return true end
    end
    return false
end

local function countPolice()
    local count = 0
    for _, xp in ipairs(getPolicePlayers()) do
        if xp.job and isPoliceJob(xp.job.name) then
            count = count + 1
        end
    end
    return count
end

local function broadcastToPolice(payload)
    for _, xp in ipairs(getPolicePlayers()) do
        if xp.job and isPoliceJob(xp.job.name) then
            TriggerClientEvent(payload.event, xp.source, table.unpack(payload.args))
        end
    end
end

RegisterNetEvent('ps_heist:attemptStart', function()
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end

    -- Distance sanity check
    local pcoords = GetEntityCoords(GetPlayerPed(src))
    if #(pcoords - Config.VaultDoor) > Config.InteractDist + 3.0 then return end

    -- Door lockout after a failure
    if GetGameTimer() < doorLockout then
        TriggerClientEvent('ps_heist:notify', src, {
            type = 'error',
            description = 'The vault door is locked. Try again later.',
        })
        return
    end

    -- Thermite item requirement
    local item = xPlayer.getInventoryItem(Config.ThermiteItem)
    if not item or item.count < 1 then
        TriggerClientEvent('ps_heist:notify', src, {
            type = 'error',
            description = 'You need thermite to breach the vault.',
        })
        return
    end

    -- Police requirement
    if countPolice() < Config.CopsRequired then
        TriggerClientEvent('ps_heist:notify', src, {
            type = 'error',
            description = ('You need at least %d police online.'):format(Config.CopsRequired),
        })
        return
    end

    -- Per-player 2h cooldown (persisted)
    local identifier = xPlayer.identifier
    local row = MySQL.single.await(
        'SELECT last_heist FROM ps_heist_cooldowns WHERE identifier = ?',
        { identifier }
    )
    local cooldownSecs = Config.CooldownHours * 3600
    if row and row.last_heist and (os.time() - row.last_heist) < cooldownSecs then
        local remaining = cooldownSecs - (os.time() - row.last_heist)
        TriggerClientEvent('ps_heist:notify', src, {
            type = 'error',
            description = ('You must wait %d minutes before heisting again.'):format(math.ceil(remaining / 60)),
        })
        return
    end

    -- Consume the thermite
    xPlayer.removeInventoryItem(Config.ThermiteItem, 1)

    -- Fire the police dispatch with exact blip coords the moment the minigame starts
    broadcastToPolice({
        event = 'ps_heist:policeBlip',
        args  = { Config.VaultDoor },
    })
    broadcastToPolice({
        event = 'ps_heist:notify',
        args  = {{
            title = 'Dispatch',
            description = 'Bank alarm triggered at Pacific Standard!',
            type = 'inform',
            duration = 8000,
        }},
    })

    activeCrew[src] = true
    TriggerClientEvent('ps_heist:startMinigame', src)
end)

RegisterNetEvent('ps_heist:minigameSuccess', function()
    local src = source
    if not activeCrew[src] then return end
    if drilling[src] then return end          -- one drill per breach
    drilling[src] = true
    TriggerClientEvent('ps_heist:startDrill', src)
end)

RegisterNetEvent('ps_heist:minigameFailed', function()
    local src = source
    if not activeCrew[src] then return end
    activeCrew[src] = nil
    drilling[src] = nil
    doorLockout = GetGameTimer() + Config.LockoutTime
    TriggerClientEvent('ps_heist:notify', src, {
        type = 'error',
        description = 'Breach failed. The vault door is now locked.',
    })
end)

RegisterNetEvent('ps_heist:drillComplete', function()
    local src = source
    if not activeCrew[src] then return end
    -- Consume the drill BEFORE any work: this handler grants the loot budget,
    -- so it must be reachable exactly once per minigameSuccess.
    if not drilling[src] then return end
    drilling[src] = nil
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end

    -- Record cooldown now (heist committed)
    local identifier = xPlayer.identifier
    MySQL.prepare.await(
        'INSERT INTO ps_heist_cooldowns (identifier, last_heist) VALUES (?, ?) '
        .. 'ON DUPLICATE KEY UPDATE last_heist = VALUES(last_heist)',
        { identifier, os.time() }
    )

    -- Compute total payout and split across the current crew
    local total = math.random(Config.PayoutMin, Config.PayoutMax)
    local crewCount = 0
    for _ in pairs(activeCrew) do crewCount = crewCount + 1 end
    if crewCount < 1 then crewCount = 1 end
    sharePerPlayer = math.floor(total / crewCount)

    grabsLeft[src] = Config.LootStacks

    TriggerClientEvent('ps_heist:spawnLoot', src)
end)

-- Per-player anti-spam guard on loot grabbing
local grabCooldown = {}

RegisterNetEvent('ps_heist:grabLoot', function()
    local src = source
    if not activeCrew[src] then return end

    if (grabsLeft[src] or 0) <= 0 then return end
    if grabCooldown[src] then return end
    grabCooldown[src] = true
    Citizen.SetTimeout(300, function() grabCooldown[src] = nil end)

    grabsLeft[src] = grabsLeft[src] - 1
    if grabsLeft[src] <= 0 then activeCrew[src] = nil end

    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end

    -- Each grabbed stack pays a slice of this player's share
    local stackValue = math.floor(sharePerPlayer / Config.LootStacks)
    if stackValue < 1 then stackValue = 1 end

    xPlayer.addAccountMoney('black_money', stackValue)
    TriggerClientEvent('ps_heist:notify', src, {
        type = 'success',
        description = ('You grabbed $%d in dirty cash.'):format(stackValue),
    })
end)

AddEventHandler('playerDropped', function()
    local src = source
    activeCrew[src] = nil
    grabCooldown[src] = nil
    grabsLeft[src] = nil
    drilling[src] = nil
end)