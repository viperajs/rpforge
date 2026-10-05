-- Shared stubs: vectors, scheduler, event registry. Loaded into both runtimes.
local V = {}
V.__index = function(t, k)
    if k == 'x' then return rawget(t, 1) elseif k == 'y' then return rawget(t, 2)
    elseif k == 'z' then return rawget(t, 3) elseif k == 'w' then return rawget(t, 4) end
end
local function vec(x, y, z, w) return setmetatable({ x, y, z or 0.0, w }, V) end
V.__add = function(a, b) return vec(a.x + b.x, a.y + b.y, a.z + b.z) end
V.__sub = function(a, b) return vec(a.x - b.x, a.y - b.y, a.z - b.z) end
V.__mul = function(a, b)
    if type(a) == 'number' then a, b = b, a end
    return vec(a.x * b, a.y * b, a.z * b)
end
V.__div = function(a, b) return vec(a.x / b, a.y / b, a.z / b) end
V.__len = function(a) return math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z) end
V.__eq = function(a, b) return a.x == b.x and a.y == b.y and a.z == b.z end
vec3, vector3, vec4, vector4 = vec, vec, vec, vec
function isvec(v) return getmetatable(v) == V end

-- Scheduler: Wait yields, CreateThread/SetTimeout queue coroutines on a fake clock
SIM = { now = 0, tasks = {}, handlers = {}, commands = {}, nui = {}, nuiCallbacks = {}, outbound = {}, errors = {} }
function GetGameTimer() return SIM.now end
function Wait(ms) coroutine.yield(ms or 0) end
local function spawn(fn, delay)
    SIM.tasks[#SIM.tasks + 1] = { co = coroutine.create(fn), at = SIM.now + (delay or 0) }
end
function CreateThread(fn) spawn(fn, 0) end
Citizen = { CreateThread = CreateThread, Wait = Wait }
function SetTimeout(ms, fn) spawn(fn, ms) end
function SIM.step()
    local due = {}
    for i = #SIM.tasks, 1, -1 do
        local t = SIM.tasks[i]
        if t.at <= SIM.now then
            table.remove(SIM.tasks, i)
            due[#due + 1] = t
        end
    end
    for _, t in ipairs(due) do
        local ok, wait = coroutine.resume(t.co)
        if not ok then
            SIM.errors[#SIM.errors + 1] = tostring(wait)
        elseif coroutine.status(t.co) ~= 'dead' then
            t.at = SIM.now + math.max(wait or 0, 1)
            SIM.tasks[#SIM.tasks + 1] = t
        end
    end
end
function SIM.advance(ms)
    local target = SIM.now + ms
    while SIM.now < target do
        SIM.step()
        SIM.now = SIM.now + 10
    end
    SIM.step()
end
-- Run a handler inside a coroutine (handlers may Wait, e.g. MySQL await / spawn loops)
function SIM.call(fn, ...)
    local args = table.pack(...)
    spawn(function() fn(table.unpack(args, 1, args.n)) end, 0)
    SIM.step()
end

function RegisterNetEvent(name, fn)
    if fn then AddEventHandler(name, fn) end
end
function AddEventHandler(name, fn)
    SIM.handlers[name] = SIM.handlers[name] or {}
    table.insert(SIM.handlers[name], fn)
end
function SIM.fire(name, ...)
    for _, fn in ipairs(SIM.handlers[name] or {}) do SIM.call(fn, ...) end
end
function RegisterCommand(name, fn) SIM.commands[name] = fn end
function RegisterKeyMapping() end
function GetCurrentResourceName() return 'qb-gopostal' end
SIM.files = {}
function LoadResourceFile(_, path) return SIM.files[path] end
function SaveResourceFile(_, path, data) SIM.files[path] = data; return true end
function joaat(s) return #tostring(s) * 7919 end
GetHashKey = joaat

-- Any unknown native returns nil but is recorded, so typos surface
local KNOWN_NIL = {}
setmetatable(_G, { __index = function(_, k)
    if type(k) == 'string' and k:match('^[A-Z]') and not KNOWN_NIL[k] then
        SIM.missing = SIM.missing or {}
        SIM.missing[k] = true
        return function() return nil end
    end
    return nil
end })
