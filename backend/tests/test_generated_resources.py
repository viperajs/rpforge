"""The stored resources in generated/, run.

generated/TEST_REPORT.md called the two heists and the HUD a PASS. The
FiveM-Forge trial (docs/fivem-forge-trial.md, 2026-12-30) then found that no
heist could be started, that one thermite could start two, that one heist
could pay several times over and that the HUD never loaded a player's saved
settings. Each of those is played here against the resource's own Lua (Lua 5.4
in lupa), and each failed on the code as it was generated, which is kept in
fixtures/as_generated.

Run: cd backend && python3 tests/test_generated_resources.py
"""

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import security_scan  # noqa: E402

try:
    from lupa import lua54
except ImportError:  # pragma: no cover - lupa is in requirements.txt
    lua54 = None

BACKEND = Path(__file__).resolve().parents[1]
GENERATED = BACKEND.parent / "generated"

# The harness plays qb-core; this puts ESX beside it, and makes a query take
# time: the handler stops in it until the test lets the database answer.
SERVER = r"""
local H = ...
players = {}
function GetResourceState() return 'started' end
function GetPlayers() local t = {} for s in pairs(players) do t[#t + 1] = tostring(s) end return t end

local function esxPlayer(src, opts)
    return {
        source = src, identifier = 'char1:' .. src, job = { name = opts.job or 'unemployed' },
        getInventoryItem = function(name) return { name = name, count = (opts.items or {})[name] or 0 } end,
        -- as es_extended does it: nothing to take is not reported to the caller
        removeInventoryItem = function(name, amount)
            if (opts.items[name] or 0) >= amount then opts.items[name] = opts.items[name] - amount end
        end,
        addAccountMoney = function(account, amount)
            H.state.money[src][account] = (H.state.money[src][account] or 0) + amount
        end,
    }
end

local ESX = {
    GetPlayerFromId = function(src) return players[src] end,
    GetExtendedPlayers = function() local t = {} for _, p in pairs(players) do t[#t + 1] = p end return t end,
}
local qb = exports['qb-core']
exports = setmetatable({}, { __index = function(_, name)
    return name == 'es_extended' and { getSharedObject = function() return ESX end } or qb
end })

waiting = {}
for _, kind in pairs(MySQL) do
    local answer = kind.await
    kind.await = function(...)
        coroutine.yield()
        return answer(...)
    end
end

function join(src, job, thermite)
    local opts = { job = job, onduty = true, items = { thermite = thermite } }
    H.addPlayer(src, opts)
    players[src] = esxPlayer(src, opts)
end
function send(event, src)        -- runs until the handler ends or asks the database
    local co = coroutine.create(function() H.fire(event, src) end)
    local ok, err = coroutine.resume(co)
    if not ok then error(err, 0) end
    if coroutine.status(co) ~= 'dead' then waiting[#waiting + 1] = co end
end
function answer()                -- the database answers everyone who waits
    local now = waiting
    waiting = {}
    for _, co in ipairs(now) do
        local ok, err = coroutine.resume(co)
        if not ok then error(err, 0) end
        if coroutine.status(co) ~= 'dead' then waiting[#waiting + 1] = co end
    end
end
function sent(event)
    local n = 0
    for _, e in ipairs(H.state.clientEvents) do if e.event == event then n = n + 1 end end
    return n
end
function dirty(src) return H.state.money[src].black_money or 0 end
function advance(ms) H.advance(ms) end
function walkAway(src) H.state.pedCoords = { [src] = vector3(0.0, 0.0, 70.0) } end
"""

# A client that has the natives these scripts call and no others: any other
# name is nil in the game too, and calling it is an error.
CLIENT = r"""
local registered, handlers, threads, commands, callbacks = {}, {}, {}, {}, {}
shown, calls, objects, blips, timers, state = {}, {}, {}, {}, {}, {}
here, pressed, focus = { x = 0, y = 0, z = 0 }, false, false
loggedIn = false

local vec = {}
vec.__index = vec
vec.__sub = function(a, b) return setmetatable({ x = a.x - b.x, y = a.y - b.y, z = a.z - b.z }, vec) end
vec.__len = function(a) return math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z) end
function vector3(x, y, z) return setmetatable({ x = x, y = y, z = z }, vec) end

now = 0
function Wait(ms) coroutine.yield(ms) end
function CreateThread(fn) threads[#threads + 1] = { co = coroutine.create(fn), at = 0 } end
Citizen = { SetTimeout = function(_, fn) timers[#timers + 1] = fn end }
function AddEventHandler(name, fn) handlers[name] = handlers[name] or {}; table.insert(handlers[name], fn) end
function RegisterNetEvent(name, fn) registered[name] = true; if fn then AddEventHandler(name, fn) end end
function RegisterNUICallback(name, fn) callbacks[name] = fn end
function RegisterCommand(name, fn) commands[name] = fn end
function RegisterKeyMapping() end
function TriggerServerEvent(name) calls[#calls + 1] = name end
function GetCurrentResourceName() return 'this_resource' end
function SendNUIMessage(m) shown[#shown + 1] = m.action end
function SetNuiFocus(on) focus = on end
exports = setmetatable({}, { __index = function() return { GetCoreObject = function() return {} end } end })
LocalPlayer = { state = setmetatable({}, { __index = function(_, k) return k == 'isLoggedIn' and loggedIn or nil end }) }
lib = { notify = function() end, callback = { await = function(name) calls[#calls + 1] = name; return { scale = 1.0 } end } }

function PlayerPedId() return 'me' end
function GetEntityCoords(e) return e == 'me' and vector3(here.x, here.y, here.z) or objects[e] end
function IsControlJustReleased() return pressed end
function GetHashKey(n) return n end
function RequestModel() end
function HasModelLoaded() return true end
local nextId = 0
local function id() nextId = nextId + 1; return nextId end
function CreateObject(_, x, y, z) local o = id(); objects[o] = vector3(x, y, z); return o end
function PlaceObjectOnGroundProperly() end
function FreezeEntityPosition() end
function DoesEntityExist(o) return objects[o] ~= nil end
function DeleteObject(o) objects[o] = nil end
function AddBlipForCoord() local b = id(); blips[b] = true; return b end
function DoesBlipExist(b) return blips[b] ~= nil end
function RemoveBlip(b) blips[b] = nil end
for _, n in ipairs({ 'SetTextScale', 'SetTextFont', 'SetTextProportional', 'SetTextColour', 'SetTextCentre',
    'SetDrawOrigin', 'BeginTextCommandDisplayText', 'AddTextComponentSubstringPlayerName',
    'EndTextCommandDisplayText', 'ClearDrawOrigin', 'SetBlipSprite', 'SetBlipColour', 'SetBlipDisplay',
    'SetBlipScale', 'SetBlipAsShortRange', 'SetBlipFlashes', 'BeginTextCommandSetBlipName',
    'AddTextComponentString', 'EndTextCommandSetBlipName' }) do _G[n] = function() end end

function frame()                 -- 16 ms: every thread whose Wait is over runs to its next one
    now = now + 16
    for _, t in ipairs(threads) do
        if t.at <= now and coroutine.status(t.co) ~= 'dead' then
            local ok, ms = coroutine.resume(t.co)
            if not ok then error(ms, 0) end
            t.at = now + (ms or 0)
        end
    end
end
function fromServer(name, ...)   -- FiveM drops a net event this resource did not register
    if not registered[name] then return end
    for _, fn in ipairs(handlers[name] or {}) do fn(...) end
end
function onClient(name, ...) for _, fn in ipairs(handlers[name] or {}) do fn(...) end end
function count(t) local n = 0 for _ in pairs(t) do n = n + 1 end return n end
function called(name) local n = 0 for _, c in ipairs(calls) do if c == name then n = n + 1 end end return n end
function stand(x, y, z, press) here = { x = x, y = y, z = z }; pressed = press end
setmetatable(_G, { __index = function(_, k) error('no such native: ' .. tostring(k), 2) end })
"""

HEISTS = ("rpf_bankheist", "rpf_bankheist_esx")


def each_heist(test):
    """The same test on both heists, each on a resource of its own."""
    def run(self):
        for name in HEISTS:
            with self.subTest(name):
                test(self, self.boot(name))
    run.__name__ = test.__name__
    run.__doc__ = test.__doc__
    return run


def _load(lua, resource: str, *names: str) -> None:
    for name in names:
        source = (GENERATED / resource / name).read_text(encoding="utf-8")
        lua.globals().load(source, f"@{name}")()


def server(resource: str):
    lua = lua54.LuaRuntime(unpack_returned_tuples=True)
    harness = lua.execute((BACKEND / "tools" / "fivem_harness.lua").read_text(encoding="utf-8"))
    lua.execute(SERVER, harness)
    _load(lua, resource, "config.lua", "server.lua")
    return lua.globals()


def client(resource: str):
    lua = lua54.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(CLIENT)
    _load(lua, resource, "config.lua", "client.lua")
    return lua.globals()


@unittest.skipIf(lua54 is None, "lupa not installed")
class HeistServerTest(unittest.TestCase):
    def boot(self, name):
        g = server(name)
        g.join(1, "unemployed", 1)           # one player with one thermite
        for src in range(2, 6):
            g.join(src, "police", 0)
        return g

    def finish(self, g):
        while len(g.waiting):
            g.answer()

    @each_heist
    def test_it_starts_with_thermite_and_four_police(self, g):
        g.send("ps_heist:attemptStart", 1)
        self.finish(g)
        self.assertEqual(g.sent("ps_heist:startMinigame"), 1)
        self.assertEqual(g.sent("ps_heist:policeBlip"), 4)

    @each_heist
    def test_one_thermite_starts_one_heist(self, g):
        """Two requests before the database has answered the first."""
        g.send("ps_heist:attemptStart", 1)
        g.send("ps_heist:attemptStart", 1)
        self.finish(g)
        self.assertEqual(g.sent("ps_heist:startMinigame"), 1)

    def grab_all(self, g, tries=30):
        for _ in range(tries):
            g.send("ps_heist:grabLoot", 1)
            g.advance(400)

    @each_heist
    def test_a_heist_pays_once(self, g):
        g.send("ps_heist:attemptStart", 1)
        self.finish(g)
        g.send("ps_heist:minigameSuccess", 1)
        for _ in range(5):                       # the loot used to be filled up again each time
            g.send("ps_heist:drillComplete", 1)
            self.finish(g)
            g.send("ps_heist:grabLoot", 1)
            g.advance(400)
        self.grab_all(g)
        self.assertGreater(g.dirty(1), 0)
        self.assertLessEqual(g.dirty(1), g.Config.PayoutMax)
        self.assertEqual(g.sent("ps_heist:spawnLoot"), 1)

    @each_heist
    def test_two_reports_of_one_drill_while_the_query_runs(self, g):
        g.send("ps_heist:attemptStart", 1)
        self.finish(g)
        g.send("ps_heist:minigameSuccess", 1)
        g.send("ps_heist:drillComplete", 1)
        g.send("ps_heist:drillComplete", 1)
        self.finish(g)
        self.assertEqual(g.sent("ps_heist:spawnLoot"), 1)

    @each_heist
    def test_the_vault_does_not_open_without_the_hack(self, g):
        g.send("ps_heist:attemptStart", 1)
        self.finish(g)
        g.send("ps_heist:drillComplete", 1)
        self.finish(g)
        self.grab_all(g)
        self.assertEqual(g.dirty(1), 0)

    @each_heist
    def test_loot_is_taken_at_the_vault(self, g):
        g.send("ps_heist:attemptStart", 1)
        self.finish(g)
        g.send("ps_heist:minigameSuccess", 1)
        g.send("ps_heist:drillComplete", 1)
        self.finish(g)
        g.walkAway(1)
        self.grab_all(g)
        self.assertEqual(g.dirty(1), 0)

    @each_heist
    def test_all_six_stacks_pay(self, g):
        g.send("ps_heist:attemptStart", 1)
        self.finish(g)
        g.send("ps_heist:minigameSuccess", 1)
        g.send("ps_heist:drillComplete", 1)
        self.finish(g)
        self.grab_all(g)
        self.assertEqual(g.sent("ps_heist:notify") - 4, g.Config.LootStacks)   # 4: the police dispatch
        self.assertGreaterEqual(g.dirty(1), g.Config.PayoutMin - g.Config.LootStacks)


@unittest.skipIf(lua54 is None, "lupa not installed")
class HeistClientTest(unittest.TestCase):
    def boot(self, name):
        return client(name)

    @each_heist
    def test_the_prompt_at_the_vault_starts_the_heist(self, g):
        door = g.Config.VaultDoor
        g.stand(door.x, door.y, door.z, True)
        g.frame()
        self.assertEqual(g.called("ps_heist:attemptStart"), 1)

    @each_heist
    def test_one_press_takes_one_stack_until_all_six_are_taken(self, g):
        """The stacks lie within reach of each other, and the server takes one
        grab per 300 ms: a press that took them all was paid for one."""
        g.fromServer("ps_heist:spawnLoot")
        self.assertEqual(g.count(g.objects), 6)
        middle = [g.objects[k] for k in sorted(g.objects)][2]
        taken = []
        for _ in range(400):                      # 6.4 s of pressing E every frame
            g.stand(middle.x, middle.y, middle.z, True)
            g.frame()
            if g.called("ps_heist:grabLoot") > len(taken):
                taken.append(g.now)
                self.assertEqual(g.called("ps_heist:grabLoot"), len(taken))
                self.assertEqual(g.count(g.objects), 6 - len(taken))
        self.assertEqual(len(taken), 6)
        self.assertGreater(min(b - a for a, b in zip(taken, taken[1:])), 300)

    @each_heist
    def test_stopping_the_resource_leaves_nothing_behind(self, g):
        g.fromServer("ps_heist:spawnLoot")
        g.fromServer("ps_heist:policeBlip", g.Config.VaultDoor)
        g.fromServer("ps_heist:startMinigame")
        g.onClient("onResourceStop", "another_resource")
        self.assertEqual((g.count(g.objects), g.count(g.blips), g.focus), (6, 1, True))
        g.onClient("onResourceStop", "this_resource")
        self.assertEqual((g.count(g.objects), g.count(g.blips), g.focus), (0, 0, False))


@unittest.skipIf(lua54 is None, "lupa not installed")
class HudTest(unittest.TestCase):
    def test_saved_settings_load_when_the_player_joins(self):
        g = client("rpf_hud")
        g.fromServer("QBCore:Client:OnPlayerLoaded")
        self.assertEqual(g.called("qbx_hud:fetchSettings"), 1)
        self.assertEqual(list(g.shown.values()), ["settings"])


class ScanTest(unittest.TestCase):
    def test_the_checks_the_trial_asked_for_find_nothing(self):
        rules = {"sql-column-missing", "net-event-not-registered", "item-check-then-wait", "native-unknown",
                 "native-wrong-side"}
        for root in sorted(p for p in GENERATED.iterdir() if p.is_dir()):
            with self.subTest(root.name):
                files = [{"name": p.relative_to(root).as_posix(), "content": p.read_text(encoding="utf-8")}
                         for p in sorted(root.rglob("*")) if p.is_file()]
                self.assertEqual([(f["rule"], f["file"], f["line"]) for f in security_scan.scan(files, None)
                                  if f["rule"] in rules], [])


if __name__ == "__main__":
    unittest.main()
