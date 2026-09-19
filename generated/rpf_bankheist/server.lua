local QBCore = exports['qb-core']:GetCoreObject()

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
-- own budget and farms indefinitely — the same exploit the grabsLeft counter was
-- added to close, reached through the handler that hands the counter out.
local drilling = {}
local sharePerPlayer = 0       -- computed dirty-money share per crew member

local function countPolice()
    local count = 0
    for _, ply in pairs(QBCore.Functions.GetQBPlayers()) do
        local job = ply.PlayerData and ply.PlayerData.job
        if job then
            for _, name in ipairs(Config.JobNames.police) do
                if (job.name == name or job.type == name) and job.onduty then
                    count = count + 1
                    break
                end
            end
        end
    end
    return count
end

local function broadcastToPolice(payload)
    for _, ply in pairs(QBCore.Functions.GetQBPlayers()) do
        local job = ply.PlayerData and ply.PlayerData.job
        if job then
            for _, name in ipairs(Config.JobNames.police) do
                if (job.name == name or job.type == name) and job.onduty then
                    TriggerClientEvent(payload.event, ply.PlayerData.source, table.unpack(payload.args))
                    break
                end
            end
        end
    end
end

RegisterNetEvent('ps_heist:attemptStart', function()
    local src = source
    local player = QBCore.Functions.GetPlayer(src)
    if not player then return end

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
    local item = player.Functions.GetItemByName(Config.ThermiteItem)
    if not item or item.amount < 1 then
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
    local cid = player.PlayerData.citizenid
    local row = MySQL.single.await(
        'SELECT last_heist FROM ps_heist_cooldowns WHERE citizenid = ?',
        { cid }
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
    if not player.Functions.RemoveItem(Config.ThermiteItem, 1) then return end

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
    local player = QBCore.Functions.GetPlayer(src)
    if not player then return end

    -- Record cooldown now (heist committed)
    local cid = player.PlayerData.citizenid
    MySQL.prepare.await(
        'INSERT INTO ps_heist_cooldowns (citizenid, last_heist) VALUES (?, ?) '
        .. 'ON DUPLICATE KEY UPDATE last_heist = VALUES(last_heist)',
        { cid, os.time() }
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

    local player = QBCore.Functions.GetPlayer(src)
    if not player then return end

    -- Each grabbed stack pays a slice of this player's share
    local stackValue = math.floor(sharePerPlayer / Config.LootStacks)
    if stackValue < 1 then stackValue = 1 end

    player.Functions.AddMoney('black_money', stackValue, 'pacific-standard-heist')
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