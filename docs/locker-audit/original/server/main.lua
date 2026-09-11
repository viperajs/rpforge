local QBCore = exports['qb-core']:GetCoreObject()

-- In-memory only. Restarting this resource (or the server) permanently deletes
-- every stored note and PIN. This is an in-game privacy feature, not secure
-- storage for real passwords or sensitive information.
local Lockers = {}   -- [citizenid] = { pin = '0000', note = '' }
local Security = {}  -- [citizenid] = { fails = 0, lockedUntil = 0 }
local Sessions = {}  -- [citizenid] = { src = 1, expires = os.time() + n }
local Cooldowns = {} -- [source] = GetGameTimer()

local function now()
    return os.time()
end

local function getCitizenId(src)
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player or not Player.PlayerData then return nil end
    local cid = Player.PlayerData.citizenid
    if type(cid) ~= 'string' or cid == '' then return nil end
    return cid
end

local function onCooldown(src)
    local last = Cooldowns[src]
    local t = GetGameTimer()
    if last and (t - last) < Config.ActionCooldownMs then
        return true
    end
    Cooldowns[src] = t
    return false
end

local function isNearLocker(src)
    local ped = GetPlayerPed(src)
    if not ped or ped == 0 then return false end
    local coords = GetEntityCoords(ped)
    if not coords then return false end
    return #(coords - Config.Locker.coords) <= Config.ServerDistance
end

local function getSecurity(cid)
    local s = Security[cid]
    if not s then
        s = { fails = 0, lockedUntil = 0 }
        Security[cid] = s
    end
    return s
end

-- Lockouts survive reconnects because Security is keyed by citizenid only.
local function lockoutRemaining(cid)
    local s = getSecurity(cid)
    local remaining = (s.lockedUntil or 0) - now()
    if remaining > 0 then
        return remaining
    end
    if (s.lockedUntil or 0) ~= 0 then
        s.lockedUntil = 0
        s.fails = 0
    end
    return 0
end

local function isValidPin(pin)
    if type(pin) ~= 'string' then return false end
    if #pin ~= 4 then return false end
    return pin:match('^%d%d%d%d$') ~= nil
end

local function noteLength(text)
    if utf8 and utf8.len then
        local len = utf8.len(text)
        if len then return len end
    end
    return #text
end

local function sanitizeNote(text)
    -- Keep newlines and tabs, strip other control characters.
    return (text:gsub('%c', function(c)
        if c == '\n' or c == '\t' then return c end
        return ''
    end))
end

local function clearSessionsForSource(src)
    for cid, sess in pairs(Sessions) do
        if sess.src == src then
            Sessions[cid] = nil
        end
    end
end

QBCore.Functions.CreateCallback('rp_personal_locker:server:getState', function(source, cb)
    local src = source
    local cid = getCitizenId(src)
    if not cid then
        cb({ ok = false, message = 'Character not loaded.' })
        return
    end
    if not isNearLocker(src) then
        cb({ ok = false, message = 'You are not at the locker.' })
        return
    end
    local rec = Lockers[cid]
    cb({
        ok = true,
        hasPin = (rec ~= nil and type(rec.pin) == 'string'),
        lockout = lockoutRemaining(cid)
    })
end)

QBCore.Functions.CreateCallback('rp_personal_locker:server:createPin', function(source, cb, pin)
    local src = source
    local cid = getCitizenId(src)
    if not cid then
        cb({ ok = false, message = 'Character not loaded.' })
        return
    end
    if onCooldown(src) then
        cb({ ok = false, message = 'Slow down.' })
        return
    end
    if not isNearLocker(src) then
        cb({ ok = false, message = 'You are too far from the locker.' })
        return
    end
    local remaining = lockoutRemaining(cid)
    if remaining > 0 then
        cb({ ok = false, lockout = remaining, message = 'Locker temporarily locked.' })
        return
    end
    if not isValidPin(pin) then
        cb({ ok = false, message = 'PIN must be exactly 4 digits.' })
        return
    end
    local rec = Lockers[cid]
    if rec and type(rec.pin) == 'string' then
        -- Never overwrite an existing PIN or note.
        cb({ ok = false, mode = 'unlock', message = 'A PIN already exists. Unlock instead.' })
        return
    end
    Lockers[cid] = { pin = pin, note = (rec and type(rec.note) == 'string') and rec.note or '' }
    local sec = getSecurity(cid)
    sec.fails = 0
    sec.lockedUntil = 0
    Sessions[cid] = { src = src, expires = now() + Config.SessionSeconds }
    cb({ ok = true, note = Lockers[cid].note, session = Config.SessionSeconds, message = 'PIN created.' })
end)

QBCore.Functions.CreateCallback('rp_personal_locker:server:unlock', function(source, cb, pin)
    local src = source
    local cid = getCitizenId(src)
    if not cid then
        cb({ ok = false, message = 'Character not loaded.' })
        return
    end
    if onCooldown(src) then
        cb({ ok = false, message = 'Slow down.' })
        return
    end
    if not isNearLocker(src) then
        cb({ ok = false, message = 'You are too far from the locker.' })
        return
    end
    local remaining = lockoutRemaining(cid)
    if remaining > 0 then
        cb({ ok = false, lockout = remaining, message = 'Locker temporarily locked.' })
        return
    end
    if not isValidPin(pin) then
        cb({ ok = false, message = 'PIN must be exactly 4 digits.' })
        return
    end
    local rec = Lockers[cid]
    if not rec or type(rec.pin) ~= 'string' then
        cb({ ok = false, mode = 'create', message = 'No PIN set yet. Create one.' })
        return
    end
    if rec.pin ~= pin then
        local sec = getSecurity(cid)
        sec.fails = (sec.fails or 0) + 1
        Sessions[cid] = nil
        if sec.fails >= Config.MaxPinAttempts then
            sec.fails = Config.MaxPinAttempts
            sec.lockedUntil = now() + Config.LockoutSeconds
            cb({ ok = false, lockout = Config.LockoutSeconds, message = 'Too many failed attempts.' })
        else
            cb({
                ok = false,
                attemptsLeft = Config.MaxPinAttempts - sec.fails,
                message = 'Incorrect PIN.'
            })
        end
        return
    end
    local sec = getSecurity(cid)
    sec.fails = 0
    sec.lockedUntil = 0
    Sessions[cid] = { src = src, expires = now() + Config.SessionSeconds }
    cb({
        ok = true,
        note = type(rec.note) == 'string' and rec.note or '',
        session = Config.SessionSeconds
    })
end)

QBCore.Functions.CreateCallback('rp_personal_locker:server:saveNote', function(source, cb, note)
    local src = source
    local cid = getCitizenId(src)
    if not cid then
        cb({ ok = false, message = 'Character not loaded.' })
        return
    end
    if onCooldown(src) then
        cb({ ok = false, message = 'Slow down.' })
        return
    end
    if not isNearLocker(src) then
        cb({ ok = false, message = 'You are too far from the locker.' })
        return
    end
    local sess = Sessions[cid]
    if not sess or sess.src ~= src then
        cb({ ok = false, expired = true, message = 'Unlock the locker before saving.' })
        return
    end
    if sess.expires <= now() then
        Sessions[cid] = nil
        cb({ ok = false, expired = true, message = 'Editing session expired. Unlock again.' })
        return
    end
    if type(note) ~= 'string' then
        cb({ ok = false, message = 'Invalid note.' })
        return
    end
    if #note > (Config.MaxNoteLength * 4) then
        cb({ ok = false, message = 'Note too long.' })
        return
    end
    local clean = sanitizeNote(note)
    if noteLength(clean) > Config.MaxNoteLength then
        cb({ ok = false, message = ('Note may not exceed %d characters.'):format(Config.MaxNoteLength) })
        return
    end
    local rec = Lockers[cid]
    if not rec or type(rec.pin) ~= 'string' then
        Sessions[cid] = nil
        cb({ ok = false, expired = true, message = 'Locker unavailable. Unlock again.' })
        return
    end
    rec.note = clean
    cb({ ok = true, note = clean, message = 'Note saved.' })
end)

RegisterNetEvent('rp_personal_locker:server:endSession', function()
    local src = source
    local cid = getCitizenId(src)
    if not cid then return end
    local sess = Sessions[cid]
    if sess and sess.src == src then
        Sessions[cid] = nil
    end
end)

AddEventHandler('playerDropped', function()
    local src = source
    Cooldowns[src] = nil
    clearSessionsForSource(src)
end)

AddEventHandler('QBCore:Server:OnPlayerUnload', function(src)
    local psrc = tonumber(src)
    if not psrc then return end
    Cooldowns[psrc] = nil
    clearSessionsForSource(psrc)
end)

AddEventHandler('onResourceStop', function(resource)
    if resource ~= GetCurrentResourceName() then return end
    Lockers, Security, Sessions, Cooldowns = {}, {}, {}, {}
end)

CreateThread(function()
    while true do
        Wait(10000)
        local t = now()
        for cid, sess in pairs(Sessions) do
            if sess.expires <= t then
                Sessions[cid] = nil
            end
        end
    end
end)
