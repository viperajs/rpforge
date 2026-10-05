-- Display helpers shared by client and server: turns a slot-keyed item table
-- into the plain list the NUI renders. Only display fields leave Lua.
InventoryShared = {}

local INFO_KEYS = { 'quality', 'serie', 'ammo' }

local function displayInfo(info)
    if type(info) ~= 'table' then return nil end
    local out, any = {}, false
    for _, key in ipairs(INFO_KEYS) do
        local value = info[key]
        if type(value) == 'number' or type(value) == 'string' then
            out[key] = value
            any = true
        end
    end
    return any and out or nil
end

function InventoryShared.ToList(items)
    local list = {}
    if type(items) ~= 'table' then return list end
    for key, item in pairs(items) do
        if type(item) == 'table' and type(item.name) == 'string' then
            local slot = tonumber(item.slot) or tonumber(key)
            if slot then
                list[#list + 1] = {
                    slot = slot,
                    name = item.name,
                    label = item.label or item.name,
                    amount = tonumber(item.amount) or 0,
                    weight = tonumber(item.weight) or 0,
                    image = type(item.image) == 'string' and item.image or nil,
                    description = type(item.description) == 'string' and item.description or '',
                    useable = item.useable == true or item.type == 'weapon',
                    unique = item.unique == true,
                    info = displayInfo(item.info),
                }
            end
        end
    end
    table.sort(list, function(a, b) return a.slot < b.slot end)
    return list
end
