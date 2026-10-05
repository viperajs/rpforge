local QBCore = exports['qb-core']:GetCoreObject()

-- Player items live in Player.PlayerData.items (qb-core owns them and saves them
-- through SaveInventory). Everything else the server holds itself:
local Drops = {}      -- [id] = container, in memory, expire after Config.DropExpireMinutes
local Stashes = {}    -- [id] = container, persisted in the `inventories` table
local Viewing = {}    -- [src] = { kind = 'ground'|'drop'|'stash'|'player', id, origin }
local Viewers = {}    -- ['kind:id'] = { [src] = true }
local RateWindow = {} -- [src] = { start, count }
local dropCounter = 0

local SQL_SAVE_STASH = 'INSERT INTO inventories (identifier, items) VALUES (?, ?) ON DUPLICATE KEY UPDATE items = VALUES(items)'

-- qb-core rebuilds its shared object when items are added at runtime.
AddEventHandler('QBCore:Server:UpdateObject', function()
    QBCore = exports['qb-core']:GetCoreObject()
end)

-----------------------------------------------------------------------------
-- Small helpers
-----------------------------------------------------------------------------

local function sharedItem(name)
    if type(name) ~= 'string' then return nil end
    return QBCore.Shared.Items[name:lower()]
end

local function toCount(value)
    local n = tonumber(value)
    if not n or n ~= n or n < 1 or n > 1000000000 or n % 1 ~= 0 then return nil end
    return n
end

local function parseSlot(value, maxSlots)
    local n = tonumber(value)
    if not n or n ~= n or n < 1 or n > maxSlots or n % 1 ~= 0 then return nil end
    return n
end

local function isEmptyInfo(info)
    return info == nil or info == '' or (type(info) == 'table' and next(info) == nil)
end

local function sameInfo(a, b)
    if a == b then return true end
    if isEmptyInfo(a) and isEmptyInfo(b) then return true end
    if type(a) ~= 'table' or type(b) ~= 'table' then return false end
    for k, v in pairs(a) do
        if not sameInfo(v, b[k]) then return false end
    end
    for k in pairs(b) do
        if a[k] == nil then return false end
    end
    return true
end

local function deepCopy(value)
    if type(value) ~= 'table' then return value end
    local out = {}
    for k, v in pairs(value) do out[k] = deepCopy(v) end
    return out
end

local function nameIs(item, name)
    return item ~= nil and type(item.name) == 'string' and type(name) == 'string' and item.name:lower() == name:lower()
end

local function canStack(item, proto)
    return item ~= nil and not item.unique and not proto.unique and nameIs(item, proto.name) and sameInfo(item.info, proto.info)
end

local function totalWeight(items)
    local weight = 0
    for _, item in pairs(items or {}) do
        weight = weight + (tonumber(item.weight) or 0) * (tonumber(item.amount) or 0)
    end
    return weight
end

-- A move may leave an inventory heavier than its limit only if it got lighter.
local function fits(maxweight, newWeight, oldWeight)
    return newWeight <= maxweight or newWeight <= oldWeight
end

local function countOf(items, name)
    local count = 0
    for _, item in pairs(items or {}) do
        if nameIs(item, name) then count = count + (tonumber(item.amount) or 0) end
    end
    return count
end

local function slotsOf(items, name)
    local slots = {}
    for slot, item in pairs(items or {}) do
        if nameIs(item, name) then slots[#slots + 1] = slot end
    end
    table.sort(slots)
    return slots
end

local function firstFreeSlot(items, maxSlots)
    for slot = 1, maxSlots do
        if not items[slot] then return slot end
    end
    return nil
end

local function isArray(t)
    local n = #t
    for k in pairs(t) do
        if type(k) ~= 'number' or k < 1 or k > n or k % 1 ~= 0 then return false end
    end
    return true
end

-- Item record in qb-inventory's in-memory shape.
local function newItem(def, amount, info, slot)
    return {
        name = def.name,
        amount = amount,
        info = info == nil and {} or info,
        label = def.label or def.name,
        description = def.description or '',
        weight = tonumber(def.weight) or 0,
        type = def.type or 'item',
        unique = def.unique == true,
        useable = def.useable,
        image = def.image,
        shouldClose = def.shouldClose,
        slot = slot,
        combinable = def.combinable,
    }
end

local function copyItem(item, amount, slot)
    local copy = deepCopy(item)
    copy.amount = amount
    copy.slot = slot
    return copy
end

-- Player data crosses the export boundary as a copy; rebuild it slot-keyed.
local function normalize(items)
    local out = {}
    if type(items) ~= 'table' then return out end
    for key, item in pairs(items) do
        if type(item) == 'table' and type(item.name) == 'string' then
            local slot = tonumber(item.slot) or tonumber(key)
            if slot and not out[slot] then
                item.slot = slot
                out[slot] = item
            end
        end
    end
    return out
end

-- qb-inventory's stored format: [{ name, amount, info, type, slot }, ...]
local function serialize(items)
    local list = {}
    for slot, item in pairs(items or {}) do
        list[#list + 1] = { name = item.name, amount = item.amount, info = item.info, type = item.type, slot = slot }
    end
    table.sort(list, function(a, b) return a.slot < b.slot end)
    return json.encode(list)
end

local function decodeItems(raw, owner, maxSlots)
    local out = {}
    if type(raw) ~= 'string' or raw == '' then return out end
    local ok, list = pcall(json.decode, raw)
    if not ok or type(list) ~= 'table' then
        print(('[qb-inventory] could not read the saved items of %s'):format(owner))
        return out
    end
    local overflow = {}
    for _, entry in pairs(list) do
        if type(entry) == 'table' and type(entry.name) == 'string' then
            local amount = math.floor(tonumber(entry.amount) or 0)
            if amount > 0 then
                local def = sharedItem(entry.name)
                if not def then
                    -- Kept as-is so a missing shared item never deletes a player's item on the next save.
                    print(('[qb-inventory] %s holds "%s", which is not in QBCore.Shared.Items'):format(owner, entry.name))
                    def = { name = entry.name, label = entry.name, weight = 0, type = entry.type or 'item', unique = true }
                end
                local item = newItem(def, amount, entry.info == nil and '' or entry.info, nil)
                local slot = tonumber(entry.slot)
                if slot and slot >= 1 and slot % 1 == 0 and not out[slot] then
                    item.slot = slot
                    out[slot] = item
                else
                    overflow[#overflow + 1] = item
                end
            end
        end
    end
    -- Items whose slot was missing or taken go to the next free slots (even past
    -- maxSlots) rather than being lost.
    for _, item in ipairs(overflow) do
        local slot = firstFreeSlot(out, maxSlots) or 1
        while out[slot] do slot = slot + 1 end
        item.slot = slot
        out[slot] = item
    end
    return out
end

local function log(title, color, message)
    TriggerEvent('qb-log:server:CreateLog', 'playerinventory', title, color, message)
end

local function playerCoords(src)
    local ped = GetPlayerPed(src)
    if not ped or ped == 0 then return nil end
    return GetEntityCoords(ped)
end

local function allowRequest(src)
    local now = GetGameTimer()
    local window = RateWindow[src]
    if not window or now - window.start >= Config.RateLimit.windowMs then
        RateWindow[src] = { start = now, count = 1 }
        return true
    end
    if window.count >= Config.RateLimit.requests then return false end
    window.count = window.count + 1
    return true
end

local function incapacitated(Player)
    local meta = Player.PlayerData.metadata or {}
    return meta.isdead == true or meta.inlaststand == true or meta.ishandcuffed == true
end

-----------------------------------------------------------------------------
-- Inventory references: one shape for players, drops and stashes
-----------------------------------------------------------------------------

local function playerRef(src, Player)
    Player = Player or QBCore.Functions.GetPlayer(src)
    if not Player then return nil end
    return {
        kind = 'player', id = src, player = Player,
        items = normalize(Player.PlayerData.items),
        slots = Config.MaxSlots, maxweight = Config.MaxWeight,
        label = ('%s %s'):format(Player.PlayerData.charinfo and Player.PlayerData.charinfo.firstname or 'Player', Player.PlayerData.charinfo and Player.PlayerData.charinfo.lastname or src),
    }
end

local function containerRef(c)
    return { kind = c.kind, id = c.id, container = c, items = c.items, slots = c.slots, maxweight = c.maxweight, label = c.label }
end

local function loadStash(id, data)
    if type(id) ~= 'string' or id == '' or #id > 50 then return nil end
    data = type(data) == 'table' and data or {}
    local c = Stashes[id]
    if c then
        local waited = 0
        while c.loading and waited < 10000 do
            Wait(50)
            waited = waited + 50
        end
        if not c.loaded then return nil end
        if tonumber(data.slots) then c.slots = math.floor(tonumber(data.slots)) end
        if tonumber(data.maxweight) then c.maxweight = tonumber(data.maxweight) end
        if type(data.label) == 'string' then c.label = data.label end
        return c
    end
    c = {
        id = id, kind = 'stash', items = {}, loading = true,
        label = type(data.label) == 'string' and data.label or id,
        slots = math.floor(tonumber(data.slots) or Config.StashSlots),
        maxweight = tonumber(data.maxweight) or Config.StashMaxWeight,
    }
    Stashes[id] = c
    local raw = MySQL.scalar.await('SELECT items FROM inventories WHERE identifier = ?', { id })
    c.items = decodeItems(raw, 'stash ' .. id, c.slots)
    c.loading = nil
    c.loaded = true
    return c
end

-- Players are numbers (qb-core's convention); strings are drops or stashes.
local function resolve(identifier)
    if type(identifier) == 'number' then
        return playerRef(identifier)
    end
    if type(identifier) ~= 'string' then return nil end
    if Drops[identifier] then return containerRef(Drops[identifier]) end
    local stash = loadStash(identifier)
    return stash and containerRef(stash) or nil
end

-----------------------------------------------------------------------------
-- Viewers and pushes
-----------------------------------------------------------------------------

local function viewKey(view)
    return view.kind .. ':' .. tostring(view.id)
end

local function groundPayload()
    return { kind = 'ground', label = 'Ground', slots = Config.DropSlots, maxweight = Config.DropMaxWeight, items = {} }
end

local function refPayload(ref)
    return { kind = ref.kind, label = ref.label, slots = ref.slots, maxweight = ref.maxweight, items = InventoryShared.ToList(ref.items) }
end

local function setView(src, view)
    local old = Viewing[src]
    if old and old.kind ~= 'ground' then
        local set = Viewers[viewKey(old)]
        if set then
            set[src] = nil
            if next(set) == nil then Viewers[viewKey(old)] = nil end
        end
    end
    Viewing[src] = view
    if view and view.kind ~= 'ground' then
        local key = viewKey(view)
        Viewers[key] = Viewers[key] or {}
        Viewers[key][src] = true
    end
end

local function pushToViewers(kind, id, ref, exceptSrc)
    local set = Viewers[kind .. ':' .. tostring(id)]
    if not set then return end
    local payload = ref and refPayload(ref) or groundPayload()
    for viewer in pairs(set) do
        if viewer ~= exceptSrc then
            if not ref then Viewing[viewer] = { kind = 'ground' } end
            TriggerClientEvent('qb-inventory:client:otherUpdate', viewer, payload)
        end
    end
    if not ref then Viewers[kind .. ':' .. tostring(id)] = nil end
end

local function deleteDrop(id)
    if not Drops[id] then return end
    Drops[id] = nil
    pushToViewers('drop', id, nil)
    TriggerClientEvent('qb-inventory:client:dropRemoved', -1, id)
end

-- Write a mutated reference back to its owner.
local function commit(ref)
    if ref.kind == 'player' then
        ref.player.Functions.SetPlayerData('items', ref.items)
        pushToViewers('player', ref.id, ref)
        return
    end
    local c = ref.container
    c.items = ref.items
    if c.kind == 'drop' and next(c.items) == nil then
        deleteDrop(c.id)
        return
    end
    if c.kind == 'stash' then c.dirty = true end
    pushToViewers(c.kind, c.id, ref)
end

-- The viewer's "other" inventory, re-validated on every request.
local function otherRef(src)
    local view = Viewing[src]
    if not view then return nil, 'closed' end
    if view.kind == 'ground' then return nil, 'ground' end
    local coords = playerCoords(src)
    if not coords then return nil, 'invalid' end
    local ref, why
    if view.kind == 'drop' then
        local c = Drops[view.id]
        if not c then why = 'gone'
        elseif c.bucket ~= GetPlayerRoutingBucket(src) or #(coords - c.coords) > Config.DropDistance then why = 'far'
        else ref = containerRef(c) end
    elseif view.kind == 'stash' then
        local c = Stashes[view.id]
        if not c or not c.loaded then why = 'gone'
        elseif Config.StashReachDistance > 0 and view.origin and #(coords - view.origin) > Config.StashReachDistance then why = 'far'
        else ref = containerRef(c) end
    elseif view.kind == 'player' then
        local targetCoords = playerCoords(view.id)
        ref = playerRef(view.id)
        if not ref then why = 'gone'
        elseif not targetCoords or #(coords - targetCoords) > Config.SearchDistance then ref, why = nil, 'far' end
    end
    if not ref then setView(src, { kind = 'ground' }) end
    return ref, why
end

local function otherPayloadFor(src)
    local view = Viewing[src]
    if not view or view.kind == 'ground' then return groundPayload() end
    local ref = otherRef(src)
    return ref and refPayload(ref) or groundPayload()
end

-----------------------------------------------------------------------------
-- Placement (shared by AddItem, give, drop)
-----------------------------------------------------------------------------

-- Plans where `amount` of `proto` lands in `ref`; returns { {slot, amount, stack} } or nil, reason.
local function planPlacement(ref, proto, amount, preferredSlot)
    local items = ref.items
    if totalWeight(items) + (tonumber(proto.weight) or 0) * amount > ref.maxweight then return nil, 'weight' end
    if preferredSlot and (preferredSlot < 1 or preferredSlot > ref.slots or preferredSlot % 1 ~= 0) then preferredSlot = nil end

    if not proto.unique then
        local target
        if preferredSlot and (not items[preferredSlot] or canStack(items[preferredSlot], proto)) then target = preferredSlot end
        if not target then
            for slot = 1, ref.slots do
                if canStack(items[slot], proto) then target = slot break end
            end
        end
        target = target or firstFreeSlot(items, ref.slots)
        if not target then return nil, 'slots' end
        return { { slot = target, amount = amount, stack = items[target] ~= nil } }
    end

    local plan = {}
    if preferredSlot and not items[preferredSlot] then plan[1] = { slot = preferredSlot, amount = 1 } end
    for slot = 1, ref.slots do
        if #plan >= amount then break end
        if not items[slot] and slot ~= preferredSlot then plan[#plan + 1] = { slot = slot, amount = 1 } end
    end
    if #plan < amount then return nil, 'slots' end
    return plan
end

local function applyPlan(ref, plan, proto)
    local created = {}
    for _, step in ipairs(plan) do
        if step.stack then
            ref.items[step.slot].amount = ref.items[step.slot].amount + step.amount
        else
            ref.items[step.slot] = copyItem(proto, step.amount, step.slot)
            created[#created + 1] = step.slot
        end
    end
    return created
end

local function takeFrom(items, name, amount, slot)
    if slot then
        local item = items[slot]
        if not nameIs(item, name) or item.amount < amount then return false end
        item.amount = item.amount - amount
        if item.amount <= 0 then items[slot] = nil end
        return true
    end
    if countOf(items, name) < amount then return false end
    local left = amount
    for _, s in ipairs(slotsOf(items, name)) do
        local item = items[s]
        local take = math.min(item.amount, left)
        item.amount = item.amount - take
        left = left - take
        if item.amount <= 0 then items[s] = nil end
        if left == 0 then break end
    end
    return true
end

local function weaponLeft(src, item)
    if item and item.type == 'weapon' then
        TriggerClientEvent('qb-weapons:client:CheckWeapon', src, item.name)
    end
end

local function itemBox(src, item, kind, amount)
    TriggerClientEvent('qb-inventory:client:ItemBox', src, sharedItem(item.name) or item, kind, amount)
end

-----------------------------------------------------------------------------
-- Exports (qb-inventory signatures)
-----------------------------------------------------------------------------

local function LoadInventory(source, citizenid)
    if type(citizenid) ~= 'string' then return {} end
    local raw = MySQL.scalar.await('SELECT inventory FROM players WHERE citizenid = ?', { citizenid })
    return decodeItems(raw, 'player ' .. citizenid, Config.MaxSlots)
end

local function SaveInventory(source, offline)
    local data
    if offline then
        data = type(source) == 'table' and source or nil
    else
        local Player = QBCore.Functions.GetPlayer(source)
        data = Player and Player.PlayerData
    end
    if not data or type(data.citizenid) ~= 'string' then return end
    MySQL.prepare('UPDATE players SET inventory = ? WHERE citizenid = ?', { serialize(normalize(data.items)), data.citizenid })
end

local function GetTotalWeight(items)
    return totalWeight(items)
end

local function GetSlotsByItem(items, itemName)
    return slotsOf(items, itemName)
end

local function GetFirstSlotByItem(items, itemName)
    return slotsOf(items, itemName)[1]
end

local function GetItemBySlot(source, slot)
    local ref = resolve(source)
    slot = tonumber(slot)
    if not ref or not slot then return nil end
    return ref.items[slot]
end

local function GetItemByName(source, item)
    local ref = resolve(source)
    if not ref then return nil end
    local slot = slotsOf(ref.items, item)[1]
    return slot and ref.items[slot] or nil
end

local function GetItemsByName(source, item)
    local ref = resolve(source)
    local list = {}
    if not ref then return list end
    for _, slot in ipairs(slotsOf(ref.items, item)) do list[#list + 1] = ref.items[slot] end
    return list
end

local function GetItemCount(source, items)
    local ref = resolve(source)
    if not ref then return 0 end
    if type(items) == 'string' then return countOf(ref.items, items) end
    if type(items) ~= 'table' then return 0 end
    local total = 0
    for key, value in pairs(items) do
        total = total + countOf(ref.items, type(key) == 'string' and key or value)
    end
    return total
end

local function GetFreeWeight(source)
    local ref = resolve(source)
    if not ref then return 0 end
    return ref.maxweight - totalWeight(ref.items)
end

local function GetSlots(identifier)
    local ref = resolve(identifier)
    if not ref then return 0, 0 end
    local used = 0
    for _ in pairs(ref.items) do used = used + 1 end
    return used, ref.slots - used
end

local function HasItem(source, items, amount)
    local ref = resolve(source)
    if not ref then return false end
    local need = tonumber(amount)
    if type(items) == 'string' then
        return countOf(ref.items, items) >= (need or 1)
    end
    if type(items) ~= 'table' or next(items) == nil then return false end
    if isArray(items) then
        for _, name in ipairs(items) do
            if countOf(ref.items, name) < (need or 1) then return false end
        end
        return true
    end
    for name, count in pairs(items) do
        if countOf(ref.items, name) < (need or tonumber(count) or 1) then return false end
    end
    return true
end

local function CanAddItem(identifier, item, amount)
    local def = sharedItem(item)
    amount = toCount(amount or 1)
    if not def or not amount then return false, 'invalid' end
    local ref = resolve(identifier)
    if not ref then return false, 'invalid' end
    local plan, why = planPlacement(ref, newItem(def, 1, nil, nil), amount, nil)
    if not plan then return false, why end
    return true
end

local function AddItem(identifier, item, amount, slot, info, reason)
    local def = sharedItem(item)
    if not def then
        print(('[qb-inventory] AddItem: "%s" is not in QBCore.Shared.Items'):format(tostring(item)))
        return false
    end
    amount = toCount(amount or 1)
    if not amount then return false end
    local ref = resolve(identifier)
    if not ref then return false end

    if def.type == 'weapon' and type(info) ~= 'table' then info = {} end
    local proto = newItem(def, 1, info, nil)
    local plan = planPlacement(ref, proto, amount, tonumber(slot))
    if not plan then return false end
    local created = applyPlan(ref, plan, proto)
    if def.type == 'weapon' then
        for _, s in ipairs(created) do
            local itemInfo = ref.items[s].info
            itemInfo.serie = itemInfo.serie or (tostring(QBCore.Shared.RandomInt(2)) .. QBCore.Shared.RandomStr(3) .. tostring(QBCore.Shared.RandomInt(1)) .. QBCore.Shared.RandomStr(2) .. tostring(QBCore.Shared.RandomInt(3)) .. QBCore.Shared.RandomStr(4))
            itemInfo.quality = itemInfo.quality or 100
        end
    end
    commit(ref)

    log('Item Added', 'green', ('**%s** got %dx %s. Reason: %s (%s)'):format(ref.label or tostring(identifier), amount, def.name, reason or 'none', GetInvokingResource() or 'qb-inventory'))
    if Config.ItemBoxOnExports and ref.kind == 'player' then itemBox(ref.id, def, 'add', amount) end
    return true
end

local function RemoveItem(identifier, item, amount, slot, reason)
    if type(item) ~= 'string' then return false end
    amount = toCount(amount or 1)
    if not amount then return false end
    local ref = resolve(identifier)
    if not ref then return false end
    slot = tonumber(slot)
    local removed = slot and ref.items[slot] or ref.items[slotsOf(ref.items, item)[1] or 0]
    if not takeFrom(ref.items, item, amount, slot) then return false end
    commit(ref)

    log('Item Removed', 'red', ('**%s** lost %dx %s. Reason: %s (%s)'):format(ref.label or tostring(identifier), amount, item, reason or 'none', GetInvokingResource() or 'qb-inventory'))
    if ref.kind == 'player' then
        if countOf(ref.items, item) == 0 then weaponLeft(ref.id, removed) end
        if Config.ItemBoxOnExports then itemBox(ref.id, removed or { name = item, label = item }, 'remove', amount) end
    end
    return true
end

local function SetInventory(identifier, items)
    local ref = resolve(identifier)
    if not ref then return false end
    ref.items = normalize(items)
    commit(ref)
    return true
end

local function SetItemData(source, itemName, key, val, slot)
    if type(itemName) ~= 'string' or key == nil then return false end
    local ref = resolve(source)
    if not ref then return false end
    local target = slot and tonumber(slot) or slotsOf(ref.items, itemName)[1]
    local item = target and ref.items[target]
    if not nameIs(item, itemName) then return false end
    item[key] = val
    commit(ref)
    return true
end

local function ClearInventory(source, filterItems)
    local ref = resolve(source)
    if not ref then return false end
    local keep = {}
    if type(filterItems) == 'string' then keep[filterItems:lower()] = true
    elseif type(filterItems) == 'table' then
        for _, name in pairs(filterItems) do
            if type(name) == 'string' then keep[name:lower()] = true end
        end
    end
    local kept = {}
    for slot, item in pairs(ref.items) do
        if keep[item.name:lower()] then kept[slot] = item end
    end
    ref.items = kept
    commit(ref)
    log('Inventory Cleared', 'red', ('**%s** inventory cleared (%s)'):format(ref.label or tostring(source), GetInvokingResource() or 'qb-inventory'))
    return true
end

local function sendOpen(src)
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    TriggerClientEvent('qb-inventory:client:open', src, {
        player = InventoryShared.ToList(normalize(Player.PlayerData.items)),
        other = otherPayloadFor(src),
    })
end

local function nearestDrop(src)
    local coords = playerCoords(src)
    if not coords then return nil end
    local bucket = GetPlayerRoutingBucket(src)
    local best, bestDist = nil, Config.DropDistance
    for _, c in pairs(Drops) do
        if c.bucket == bucket then
            local dist = #(coords - c.coords)
            if dist <= bestDist then best, bestDist = c, dist end
        end
    end
    return best
end

local function OpenInventory(source, identifier, data)
    local src = tonumber(source)
    local Player = src and QBCore.Functions.GetPlayer(src)
    if not Player or incapacitated(Player) then return false end
    if identifier == nil then
        local drop = nearestDrop(src)
        setView(src, drop and { kind = 'drop', id = drop.id } or { kind = 'ground' })
    elseif Drops[identifier] then
        setView(src, { kind = 'drop', id = identifier })
    else
        local stash = loadStash(identifier, data)
        if not stash or not QBCore.Functions.GetPlayer(src) then return false end
        setView(src, { kind = 'stash', id = stash.id, origin = playerCoords(src) })
    end
    sendOpen(src)
    return true
end

local function OpenInventoryById(source, targetId)
    local src, target = tonumber(source), tonumber(targetId)
    if not src or not target or src == target then return false end
    local Player, Target = QBCore.Functions.GetPlayer(src), QBCore.Functions.GetPlayer(target)
    if not Player or not Target then return false end
    local a, b = playerCoords(src), playerCoords(target)
    if not a or not b or #(a - b) > Config.SearchDistance then return false end
    setView(src, { kind = 'player', id = target })
    sendOpen(src)
    return true
end

local function CloseInventory(source)
    local src = tonumber(source)
    if not src then return end
    setView(src, nil)
    TriggerClientEvent('qb-inventory:client:closeInventory', src)
end

local function UseItem(itemName, ...)
    local usable = QBCore.Functions.CanUseItem(itemName)
    if not usable then return false end
    -- Cross-resource functions arrive as callable tables: qb-core stores either the
    -- function reference itself or { func = ref } (older builds: cb / callback).
    local fn = usable
    if type(usable) == 'table' and not rawget(usable, '__cfx_functionReference') then
        fn = usable.func or usable.cb or usable.callback
    end
    if not fn then return false end
    local ok, err = pcall(fn, ...)
    if not ok then print(('[qb-inventory] usable item "%s" errored: %s'):format(itemName, tostring(err))) end
    return true
end

exports('LoadInventory', LoadInventory)
exports('SaveInventory', SaveInventory)
exports('AddItem', AddItem)
exports('RemoveItem', RemoveItem)
exports('HasItem', HasItem)
exports('GetItemCount', GetItemCount)
exports('CanAddItem', CanAddItem)
exports('GetItemByName', GetItemByName)
exports('GetItemsByName', GetItemsByName)
exports('GetItemBySlot', GetItemBySlot)
exports('GetFirstSlotByItem', GetFirstSlotByItem)
exports('GetSlotsByItem', GetSlotsByItem)
exports('GetTotalWeight', GetTotalWeight)
exports('GetFreeWeight', GetFreeWeight)
exports('GetSlots', GetSlots)
exports('SetInventory', SetInventory)
exports('SetItemData', SetItemData)
exports('ClearInventory', ClearInventory)
exports('OpenInventory', OpenInventory)
exports('OpenInventoryById', OpenInventoryById)
exports('CloseInventory', CloseInventory)
exports('UseItem', UseItem)

-----------------------------------------------------------------------------
-- Ground drops
-----------------------------------------------------------------------------

local function createDrop(src)
    local coords = playerCoords(src)
    if not coords then return nil end
    dropCounter = dropCounter + 1
    local id = ('drop-%d'):format(dropCounter)
    local c = {
        id = id, kind = 'drop', label = 'Ground', items = {}, loaded = true,
        slots = Config.DropSlots, maxweight = Config.DropMaxWeight,
        coords = coords, bucket = GetPlayerRoutingBucket(src), createdAt = os.time(),
    }
    Drops[id] = c
    TriggerClientEvent('qb-inventory:client:dropCreated', -1, id, coords)
    return c
end

CreateThread(function()
    while true do
        Wait(30000)
        local cutoff = os.time() - Config.DropExpireMinutes * 60
        local expired = {}
        for id, c in pairs(Drops) do
            if c.createdAt <= cutoff then expired[#expired + 1] = id end
        end
        for _, id in ipairs(expired) do deleteDrop(id) end
    end
end)

-----------------------------------------------------------------------------
-- Client requests: every one is rate-limited and validated here
-----------------------------------------------------------------------------

local function requestPlayer(src)
    if not allowRequest(src) then return nil, 'rate' end
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return nil, 'invalid' end
    if incapacitated(Player) then return nil, 'busy' end
    return Player
end

local function leftPlayer(ref, item)
    if ref.kind == 'player' and item and countOf(ref.items, item.name) == 0 then weaponLeft(ref.id, item) end
end

local function moveItem(src, data)
    local Player, err = requestPlayer(src)
    if not Player then return false, err end
    if type(data) ~= 'table' then return false, 'invalid' end
    local fromSide, toSide = data.from, data.to
    if (fromSide ~= 'player' and fromSide ~= 'other') or (toSide ~= 'player' and toSide ~= 'other') then return false, 'invalid' end

    local mine = playerRef(src, Player)
    local other
    if fromSide == 'other' or toSide == 'other' then
        local view = Viewing[src]
        if view and view.kind == 'ground' then
            -- Nothing on the ground yet: only putting an item down is possible, and
            -- the drop is created once the move has passed every check.
            if fromSide ~= 'player' then return false, 'empty' end
            other = { kind = 'drop', pending = true, items = {}, slots = Config.DropSlots, maxweight = Config.DropMaxWeight, label = 'Ground' }
        else
            other, err = otherRef(src)
            if not other then return false, err end
        end
    end
    local fromRef = fromSide == 'player' and mine or other
    local toRef = toSide == 'player' and mine or other
    local fromSlot, toSlot = parseSlot(data.fromSlot, fromRef.slots), parseSlot(data.toSlot, toRef.slots)
    if not fromSlot or not toSlot then return false, 'invalid' end

    local item = fromRef.items[fromSlot]
    if not item then return false, 'empty' end
    local amount = item.amount
    if data.amount ~= nil then amount = toCount(data.amount) end
    if not amount or amount > item.amount then return false, 'amount' end
    local same = fromRef == toRef
    if same and fromSlot == toSlot then return true end

    local dest = toRef.items[toSlot]
    local fromOld, toOld = totalWeight(fromRef.items), totalWeight(toRef.items)
    local moved = amount * (tonumber(item.weight) or 0)
    local swapped = nil

    -- Every check happens before the first write below.
    if not dest or canStack(dest, item) then
        if not same and not fits(toRef.maxweight, toOld + moved, toOld) then return false, 'weight' end
    else
        if amount ~= item.amount then return false, 'swap' end
        if not same then
            local back = (tonumber(dest.amount) or 0) * (tonumber(dest.weight) or 0)
            if not fits(toRef.maxweight, toOld - back + moved, toOld) or not fits(fromRef.maxweight, fromOld - moved + back, fromOld) then
                return false, 'weight'
            end
        end
        swapped = dest
    end
    if other and other.pending then
        local drop = createDrop(src)
        if not drop then return false, 'invalid' end
        drop.items = other.items
        other.container, other.id, other.pending = drop, drop.id, nil
        setView(src, { kind = 'drop', id = drop.id })
    end

    if swapped then
        fromRef.items[fromSlot], toRef.items[toSlot] = swapped, item
        swapped.slot, item.slot = fromSlot, toSlot
    else
        if dest then
            dest.amount = dest.amount + amount
        else
            toRef.items[toSlot] = copyItem(item, amount, toSlot)
        end
        item.amount = item.amount - amount
        if item.amount <= 0 then fromRef.items[fromSlot] = nil end
    end

    commit(fromRef)
    if same then return true end
    commit(toRef)

    leftPlayer(fromRef, item)
    leftPlayer(toRef, swapped)
    if fromRef.kind == 'player' and fromRef.id == src then
        itemBox(src, item, 'remove', amount)
        if swapped then itemBox(src, swapped, 'add', swapped.amount) end
        log('Item Moved', 'orange', ('**%s** put %dx %s into %s %s'):format(GetPlayerName(src), amount, item.name, toRef.kind, tostring(toRef.id)))
    else
        itemBox(src, item, 'add', amount)
        if swapped then itemBox(src, swapped, 'remove', swapped.amount) end
        log('Item Moved', 'orange', ('**%s** took %dx %s from %s %s'):format(GetPlayerName(src), amount, item.name, fromRef.kind, tostring(fromRef.id)))
    end
    return true
end

local function useItem(src, slot)
    local Player, err = requestPlayer(src)
    if not Player then return { ok = false, error = err } end
    slot = parseSlot(slot, Config.MaxSlots)
    if not slot then return { ok = false, error = 'invalid' } end
    local item = normalize(Player.PlayerData.items)[slot]
    if not item then return { ok = false, error = 'empty' } end
    local def = sharedItem(item.name) or item

    if item.type == 'weapon' then
        local quality = type(item.info) == 'table' and tonumber(item.info.quality) or nil
        TriggerClientEvent('qb-weapons:client:UseWeapon', src, item, quality == nil or quality > 0)
        TriggerClientEvent('qb-inventory:client:ItemBox', src, def, 'use')
        return { ok = true, close = true }
    end
    if not UseItem(item.name, src, item) then return { ok = false, error = 'notusable' } end
    TriggerClientEvent('qb-inventory:client:ItemBox', src, def, 'use')
    return { ok = true, close = item.shouldClose == true }
end

local function giveItem(src, slot, amount)
    local Player, err = requestPlayer(src)
    if not Player then return false, err end
    slot = parseSlot(slot, Config.MaxSlots)
    if not slot then return false, 'invalid' end
    local coords = playerCoords(src)
    if not coords then return false, 'invalid' end

    -- The server picks the receiver: the nearest player within GiveDistance.
    local bucket = GetPlayerRoutingBucket(src)
    local target, bestDist = nil, Config.GiveDistance
    for _, id in ipairs(GetPlayers()) do
        local other = tonumber(id)
        if other and other ~= src and GetPlayerRoutingBucket(other) == bucket then
            local theirCoords = playerCoords(other)
            if theirCoords then
                local dist = #(coords - theirCoords)
                if dist <= bestDist then target, bestDist = other, dist end
            end
        end
    end
    local Target = target and QBCore.Functions.GetPlayer(target)
    if not Target then return false, 'noone' end

    local mine, theirs = playerRef(src, Player), playerRef(target, Target)
    local item = mine.items[slot]
    if not item then return false, 'empty' end
    amount = amount == nil and item.amount or toCount(amount)
    if not amount or amount > item.amount then return false, 'amount' end

    local plan, why = planPlacement(theirs, item, amount, nil)
    if not plan then return false, why == 'weight' and 'targetweight' or 'targetslots' end
    item.amount = item.amount - amount
    if item.amount <= 0 then mine.items[slot] = nil end
    applyPlan(theirs, plan, item)
    commit(mine)
    commit(theirs)

    itemBox(src, item, 'remove', amount)
    itemBox(target, item, 'add', amount)
    if countOf(mine.items, item.name) == 0 then weaponLeft(src, item) end
    TriggerClientEvent('QBCore:Notify', src, ('You gave %dx %s'):format(amount, item.label or item.name), 'success')
    TriggerClientEvent('QBCore:Notify', target, ('You received %dx %s'):format(amount, item.label or item.name), 'success')
    log('Item Given', 'blue', ('**%s** gave %dx %s to **%s**'):format(GetPlayerName(src), amount, item.name, GetPlayerName(target)))
    return true
end

local function dropItem(src, slot, amount)
    local Player, err = requestPlayer(src)
    if not Player then return false, err end
    slot = parseSlot(slot, Config.MaxSlots)
    if not slot then return false, 'invalid' end
    local mine = playerRef(src, Player)
    local item = mine.items[slot]
    if not item then return false, 'empty' end
    amount = amount == nil and item.amount or toCount(amount)
    if not amount or amount > item.amount then return false, 'amount' end

    -- Into the drop the player is looking at when it is still in reach, else the
    -- nearest drop, else a new one at the player's feet.
    local view = Viewing[src]
    local drop
    if view and view.kind == 'drop' then
        local ref = otherRef(src)
        drop = ref and ref.container
    end
    drop = drop or nearestDrop(src)
    local plan = drop and planPlacement(containerRef(drop), item, amount, nil)
    if not plan then
        drop = createDrop(src)
        if not drop then return false, 'invalid' end
        plan = planPlacement(containerRef(drop), item, amount, nil)
        if not plan then
            deleteDrop(drop.id)
            return false, 'weight'
        end
    end
    local dropRef = containerRef(drop)
    item.amount = item.amount - amount
    if item.amount <= 0 then mine.items[slot] = nil end
    applyPlan(dropRef, plan, item)
    commit(mine)
    commit(dropRef)
    local current = Viewing[src]
    if not current or current.kind == 'ground' or current.kind == 'drop' then
        setView(src, { kind = 'drop', id = drop.id })
    end

    itemBox(src, item, 'remove', amount)
    if countOf(mine.items, item.name) == 0 then weaponLeft(src, item) end
    log('Item Dropped', 'red', ('**%s** dropped %dx %s (%s)'):format(GetPlayerName(src), amount, item.name, drop.id))
    return true
end

QBCore.Functions.CreateCallback('qb-inventory:server:moveItem', function(source, cb, data)
    local src = source
    local ok, err = moveItem(src, data)
    cb({ ok = ok, error = err, other = otherPayloadFor(src) })
end)

QBCore.Functions.CreateCallback('qb-inventory:server:useItem', function(source, cb, slot)
    local src = source
    cb(useItem(src, slot))
end)

QBCore.Functions.CreateCallback('qb-inventory:server:giveItem', function(source, cb, slot, amount)
    local src = source
    local ok, err = giveItem(src, slot, amount)
    cb({ ok = ok, error = err })
end)

QBCore.Functions.CreateCallback('qb-inventory:server:dropItem', function(source, cb, slot, amount)
    local src = source
    local ok, err = dropItem(src, slot, amount)
    cb({ ok = ok, error = err, other = otherPayloadFor(src) })
end)

QBCore.Functions.CreateCallback('qb-inventory:server:getDrops', function(source, cb)
    local list = {}
    for id, c in pairs(Drops) do list[#list + 1] = { id = id, coords = c.coords } end
    cb(list)
end)

RegisterNetEvent('qb-inventory:server:openInventory', function()
    local src = source
    local Player = requestPlayer(src)
    if not Player then return end
    local drop = nearestDrop(src)
    setView(src, drop and { kind = 'drop', id = drop.id } or { kind = 'ground' })
    sendOpen(src)
end)

RegisterNetEvent('qb-inventory:server:closeInventory', function()
    local src = source
    setView(src, nil)
end)

-----------------------------------------------------------------------------
-- Persistence and lifecycle
-----------------------------------------------------------------------------

local function flushStashes(await)
    local dirty = {}
    for id, c in pairs(Stashes) do
        if c.dirty and c.loaded then
            c.dirty = false
            dirty[#dirty + 1] = { id, serialize(c.items) }
        end
    end
    for _, row in ipairs(dirty) do
        if await then
            MySQL.query.await(SQL_SAVE_STASH, row)
        else
            MySQL.query(SQL_SAVE_STASH, row)
        end
    end
end

MySQL.ready(function()
    MySQL.query([[
        CREATE TABLE IF NOT EXISTS `inventories` (
            `id` INT(11) NOT NULL AUTO_INCREMENT,
            `identifier` VARCHAR(50) NOT NULL,
            `items` LONGTEXT NULL DEFAULT NULL,
            PRIMARY KEY (`identifier`),
            KEY `id` (`id`)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    ]])
end)

CreateThread(function()
    while true do
        Wait(Config.StashSaveInterval)
        flushStashes(true)
    end
end)

local function forget(src)
    setView(src, nil)
    Viewing[src] = nil
    RateWindow[src] = nil
    -- Anyone searching this player loses the view.
    pushToViewers('player', src, nil)
end

AddEventHandler('playerDropped', function()
    forget(source)
end)

AddEventHandler('QBCore:Server:OnPlayerUnload', function(src)
    forget(src)
end)

AddEventHandler('onResourceStop', function(resource)
    if resource ~= GetCurrentResourceName() then return end
    flushStashes(false)
end)
