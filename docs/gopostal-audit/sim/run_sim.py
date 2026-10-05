"""End-to-end simulation of the GoPostal job: real Lua 5.4 (lupa) runs client/main.lua and
server/main.lua with stubbed natives (stubs_*.lua); net events, NUI messages and the
tablet's lib.callback are bridged between the two runtimes in Python.

Covers: one full route per route type (pickup, signature, fragile damage, express),
payment ok / AddMoney false (collect at the depot) / AddMoney error (unknown), the
tracker's auto-show, hide key and pause-menu hiding, the tablet (open, route choice,
active route, tracker switch, close on death) and the server's route-choice guards.
Not covered: FXServer itself, interact/ox_lib/qb-core behaviour, a real database.

Usage (from the repo root, backend requirements installed):
    python3 docs/gopostal-audit/sim/run_sim.py docs/gopostal-audit/improved [route types...]
The scenarios target the improved resource; the original has no tablet and a hidden tracker.
"""
import os
import sys

import lupa
from lupa import LuaRuntime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "backend"))
import lua_ast  # noqa: E402

RES = sys.argv[1]
TYPES = sys.argv[2:] or ["Standard", "Fragile", "Express", "Signature", "Bulk"]


def read(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read()


FORCE_BACKEND = "interact"


def runtime(side):
    rt = LuaRuntime(unpack_returned_tuples=True)
    rt.execute(read(os.path.join(HERE, "stubs_common.lua")))
    rt.execute(read(os.path.join(HERE, f"stubs_{side}.lua")))
    rt.execute(lua_ast.to_lua54(read(os.path.join(RES, "config.lua"))))
    rt.execute(f"Config.interaction = '{FORCE_BACKEND}'")
    rt.execute(lua_ast.to_lua54(read(os.path.join(RES, side, "main.lua"))))
    return rt


def to_py(rt, v):
    if lupa.lua_type(v) != "table":
        return v
    if rt.globals().isvec(v):
        return {"__vec": [v[1], v[2], v[3]]}
    keys = list(v.keys())
    if keys and all(isinstance(k, int) for k in keys) and sorted(keys) == list(range(1, len(keys) + 1)):
        return [to_py(rt, v[k]) for k in sorted(keys)]
    return {k: to_py(rt, v[k]) for k in keys}


def to_lua(rt, v):
    if isinstance(v, dict):
        if "__vec" in v:
            return rt.globals().vec3(*v["__vec"])
        t = rt.table()
        for k, val in v.items():
            t[k] = to_lua(rt, val)
        return t
    if isinstance(v, list):
        t = rt.table()
        for i, val in enumerate(v, 1):
            t[i] = to_lua(rt, val)
        return t
    return v


class Sim:
    def __init__(self, route_type, add_money="ok", xp=2700):
        self.c = runtime("client")
        self.s = runtime("server")
        self.C, self.S = self.c.globals().SIM, self.s.globals().SIM
        # force the route type and the level
        w = self.s.globals().Config.missionWeights
        for k in list(w.keys()):
            w[k] = 100 if k == route_type else 0
        self.S.db["ABC123"] = to_lua(self.s, {"xp": xp, "level": 10})
        self.S.addMoney = add_money
        self.nui_seen = 0
        self.log = []
        self.C.serverCallback = self._server_callback
        self.c.globals().SIM.advance(50)
        self.c.globals().SIM.nuiCallbacks["uiReady"](None, lambda *_: None)
        self.pump()

    # lib.callback.await on the client runs the server's registered callback
    def _server_callback(self, name, *args):
        fn = self.S.callbacks[name]
        result = fn(1, *[to_lua(self.s, to_py(self.c, a)) for a in args])
        return None if result is None else to_lua(self.c, to_py(self.s, result))

    # bridge queued events both ways until quiet
    def pump(self):
        for _ in range(50):
            moved = False
            out = self.C.outbound
            while len(out) > 0:
                ev = out[1]
                self.c.eval("table.remove(SIM.outbound, 1)")
                name = ev[1]
                args = [to_py(self.c, ev[i]) for i in range(2, ev.n + 1)]
                self.log.append(("C->S", name))
                if name == "qb-gopostal:server:vanReady":
                    # the client spawned the model it was told to; mirror it on the server side
                    spawned = self.C.spawned
                    self.S.vanModel = self.s.globals().joaat(spawned[len(spawned)])
                self.s.globals().source = 1
                fire = self.S.fire
                fire(name, *[to_lua(self.s, a) for a in args])
                moved = True
            out = self.S.outbound
            while len(out) > 0:
                ev = out[1]
                self.s.eval("table.remove(SIM.outbound, 1)")
                name = ev[1]
                args = [to_py(self.s, ev[i]) for i in range(3, ev.n + 1)]
                if name == "ox_lib:notify":
                    self.log.append(("notify", args[0]["description"]))
                else:
                    if name == "qb-gopostal:client:start":
                        self.stops = args[0]["stops"]
                    self.log.append(("S->C", name))
                    self.C.fire(name, *[to_lua(self.c, a) for a in args])
                moved = True
            if not moved:
                return
        raise RuntimeError("event storm")

    def advance(self, ms):
        step = 100
        for _ in range(0, ms, step):
            self.C.advance(step)
            self.S.advance(step)
            self.pump()

    def move(self, coords, van_offset=5.0):
        v = self.c.globals().vec3
        self.C.pos = v(*coords)
        self.S.pedPos = self.s.globals().vec3(*coords)
        self.van_at = coords

    def nui(self):
        msgs = self.C.nui
        new = [to_py(self.c, msgs[i]) for i in range(self.nui_seen + 1, len(msgs) + 1)]
        self.nui_seen = len(msgs)
        return new

    def option(self, table, key, label):
        inter = getattr(self.C, table)[key]
        assert inter is not None, f"no interaction {key}"
        for i in range(1, len(inter.options) + 1):
            opt = inter.options[i]
            if opt.label == label:
                ok = opt.canInteract() if opt.canInteract else True
                assert ok, f"{label}: canInteract false"
                opt.action()
                return
        raise AssertionError(f"no option {label} on {key}")

    def errors(self):
        errs = [("client", self.C.errors[i]) for i in range(1, len(self.C.errors) + 1)]
        errs += [("server", self.S.errors[i]) for i in range(1, len(self.S.errors) + 1)]
        return errs


def last(msgs, action):
    for m in reversed(msgs):
        if m.get("action") == action:
            return m
    return None


def run(route_type, add_money="ok"):
    sim = Sim(route_type, add_money)
    depot = (78.86, 111.95, 81.17)
    sim.move(depot)
    sim.option("interactions", "gopostal_clockin", "Clock In & Start Route")
    sim.advance(300)
    # QBCore tells the client about the duty change the server made
    sim.C.playerData.job.onduty = True
    sim.C.fire("QBCore:Player:SetPlayerData", sim.C.playerData)
    sim.advance(1200)
    msgs = sim.nui()
    opened = last(msgs, "trackerShow")
    assert opened, f"tablet did not auto-open: {msgs}"
    d = opened["data"]
    print(f"  open: route={d['route']} step={d['step']} place={d['place']} dist={d['distance']} track={d['track']} expr={d.get('expressRemaining')}")
    assert d["step"] == "drive" and d["mode"] == "route"

    # player hides and shows the tablet
    sim.C.commands["gopostalhud"]()
    sim.advance(100)
    assert last(sim.nui(), "trackerHide"), "toggle did not close"
    sim.C.commands["gopostalhud"]()
    sim.advance(100)
    assert last(sim.nui(), "trackerShow"), "toggle did not reopen"
    # pause menu hides it, closing the menu brings it back
    sim.C.paused = True
    sim.advance(700)
    assert last(sim.nui(), "trackerHide"), "pause menu did not hide"
    sim.C.paused = False
    sim.advance(700)
    assert last(sim.nui(), "trackerShow"), "tracker did not come back after pause"

    stops = sim.stops
    for i, stop in enumerate(stops, 1):
        x, y, z = stop["coords"]["__vec"]
        sim.move((x + 12.0, y, z))
        # the box truck's rear doors stand further from its centre than the van's
        sim.S.vanPos = sim.s.globals().vec3(x + 12.0 + (7.5 if route_type == "Bulk" else 2.0), y, z)
        sim.advance(700)
        d = last(sim.nui(), "trackerUpdate")["data"]
        assert d["step"] == "pickup", (i, d["step"])
        sim.option("entityInteractions", "gopostal_pickup", "Take Package")
        sim.advance(400)
        d = last(sim.nui(), "trackerUpdate")["data"]
        want = "ring" if route_type == "Signature" else "deliver"
        assert d["step"] == want, (i, d["step"], want)
        sim.move((x, y, z))
        if route_type == "Fragile" and i == 2:
            sim.S.vanHealth = sim.S.vanHealth - 300.0
            sim.advance(5200)
            d = last(sim.nui(), "trackerUpdate")["data"]
            assert d["track"][i - 1] == "now-dmg", d["track"]
            assert d["broken"] == 1
        if route_type == "Signature":
            sim.option("interactions", "gopostal_deliver", "Ring for Signature")
            sim.advance(300)
            d = last(sim.nui(), "trackerUpdate")["data"]
            assert d["step"] == "signing", d["step"]
            sim.advance(9500)
        sim.option("interactions", "gopostal_deliver", "Deliver Package")
        sim.advance(600)
    msgs = sim.nui()
    d = last(msgs, "trackerUpdate")["data"]
    print(f"  done: mode={d['mode']} pay={d['payState']} payout={d['payout']} breakdown={d.get('breakdown')} xp+={d['xpGained']} step={d['step']} dist={d['distance']} track={d['track']}")
    assert d["mode"] == "done"
    assert sim.c.eval("SIM.blipRoutes[1]") is True, "no GPS route back to the depot"
    if add_money == "ok":
        assert d["payState"] == "paid" and d["step"] == "return"
        assert sim.S.money == d["payout"], (sim.S.money, d["payout"])
    elif add_money == "false":
        assert d["payState"] == "failed" and d["step"] == "collect", (d["payState"], d["step"])
        sim.S.addMoney = "ok"
        sim.move(depot)
        sim.option("interactions", "gopostal_clockin", "Collect Pending Pay")
        sim.advance(400)
        d = last(sim.nui(), "trackerUpdate")["data"]
        assert d["payState"] == "paid" and d["step"] == "return", (d["payState"], d["step"])
        assert sim.S.money == d["payout"]
        print(f"  retried pay: {d['payState']} money={sim.S.money}")
    else:
        assert d["payState"] == "unknown", d["payState"]
    if add_money == "ok":
        st = to_py(sim.s, sim.S.stats["ABC123"])
        assert st["routes"] == 1 and st["packages"] == len(stops) and st["earned"] == d["payout"], st
        assert st["damaged"] == sum(1 for t in d["track"] if t == "done-dmg"), st
    sim.move(depot)
    sim.option("interactions", "gopostal_clockin", "Clock Out")
    sim.advance(400)
    assert last(sim.nui(), "trackerHide"), "tracker not closed after clock out"
    assert not sim.c.eval("SIM.blipRoutes[1]"), "depot GPS route left on"
    return sim


def noop(*_):
    return None


def run_tablet():
    sim = Sim("Standard")
    depot = (78.86, 111.95, 81.17)
    sim.move(depot)
    # open before any route
    sim.C.commands["gopostal_tablet"]()
    sim.advance(300)
    msgs = sim.nui()
    show = last(msgs, "tabletShow")
    assert show, f"tablet did not open: {msgs}"
    d = show["data"]
    assert d["atDepot"] is True and d["choice"] is True and len(d["routes"]) == 5
    assert all(r["unlocked"] for r in d["routes"]), "level 10 should unlock every route"
    assert sim.C.focus is True and sim.C.blur == 1
    print(f"  tablet: name={d['name']} level={d['level']} rank={d['rank']} board={[r['name'] for r in d['board']]} you={[r.get('you') for r in d['board']]} stats={d['stats']} cooldown={d['cooldown']}")
    # pick Express from the tablet
    sim.C.nuiCallbacks["startRoute"](to_lua(sim.c, {"type": "Express"}), noop)
    sim.advance(300)
    assert sim.C.focus is False and sim.C.blur == 0, "focus/blur not released"
    sim.C.playerData.job.onduty = True
    sim.C.fire("QBCore:Player:SetPlayerData", sim.C.playerData)
    sim.advance(1200)
    msgs = sim.nui()
    assert last(msgs, "tabletHide"), "tablet not hidden on start"
    t = last(msgs, "trackerShow")
    assert t and t["data"]["routeType"] == "Express", "chosen route type not used"
    # open during the route: the tracker hides, the tablet lists the stops
    sim.advance(1100)
    sim.C.commands["gopostal_tablet"]()
    sim.advance(300)
    msgs = sim.nui()
    assert last(msgs, "trackerHide") and last(msgs, "tabletShow"), [m["action"] for m in msgs]
    act = last(msgs, "tabletShow")["data"]["active"]
    assert act["stops"][0]["state"] == "now" and "distance" in act["stops"][0], act["stops"][0]
    assert isinstance(act.get("expressRemaining"), int), act.get("expressRemaining")
    print(f"  active: {act['route']} stops={[x['state'] for x in act['stops']]} dist0={act['stops'][0]['distance']}")
    # switch the tracker off in the tablet, close: it stays hidden; /gopostalhud brings it back
    sim.C.nuiCallbacks["tracker"](to_lua(sim.c, {"visible": False}), noop)
    sim.C.nuiCallbacks["tabletClose"](None, noop)
    sim.advance(700)
    msgs = sim.nui()
    assert not last(msgs, "trackerShow"), "tracker came back although switched off"
    assert sim.C.focus is False and sim.C.blur == 0
    sim.C.commands["gopostalhud"]()
    sim.advance(200)
    assert last(sim.nui(), "trackerShow"), "gopostalhud did not show the tracker"
    # dying with the tablet open closes it
    sim.advance(1100)
    sim.C.commands["gopostal_tablet"]()
    sim.advance(300)
    assert sim.C.focus is True
    sim.C.dead = True
    sim.advance(400)
    assert sim.C.focus is False and sim.C.blur == 0, "tablet stayed open on death"
    sim.C.dead = False
    return sim


def run_choice_guards():
    sim = Sim("Standard", xp=0)
    for choice, want in (("Bulk", "Bulk Freight unlocks at level 8."), ("Hacker", "That route is not available."), ({"x": 1}, "That route is not available.")):
        sim.s.globals().source = 1
        sim.advance(300)  # past the 200 ms anti-spam guard
        sim.S.fire("qb-gopostal:server:clockIn", to_lua(sim.s, choice))
        sim.pump()
        notes = [x[1] for x in sim.log if x[0] == "notify"]
        assert notes and notes[-1] == want, (choice, notes[-1:])
        assert sim.s.eval("next(SIM.callbacks) ~= nil")
    # level 1 can still start an unlocked route right after a refused one (cooldown restored)
    sim.advance(300)
    sim.S.fire("qb-gopostal:server:clockIn", "Fragile")
    sim.pump()
    notes = [x[1] for x in sim.log if x[0] == "notify"]
    assert notes[-1].startswith("Fragile Route assigned"), notes[-1]
    print("  choice guards: locked/unknown/table refused, unlocked accepted")
    return sim


def press_e(sim, choose=None):
    """One E press on the ox_lib text prompt; with several options, pick `choose` from the menu."""
    sim.C.pressE = True
    sim.advance(100)
    sim.C.pressE = False
    if choose:
        ctx = sim.C.context
        assert ctx is not None, "no menu opened"
        for i in range(1, len(ctx.options) + 1):
            if ctx.options[i].title == choose:
                ctx.options[i].onSelect()
                break
        else:
            raise AssertionError(f"menu has no {choose}")
        sim.C.context = None
    sim.advance(600)


def run_textui():
    global FORCE_BACKEND
    FORCE_BACKEND = "textui"
    try:
        sim = Sim("Standard")
    finally:
        FORCE_BACKEND = "interact"
    depot = (78.86, 111.95, 81.17)
    sim.move(depot)
    sim.advance(300)
    assert sim.C.text == "[E] GoPostal", sim.C.text
    press_e(sim, "Clock In & Start Route")
    sim.C.playerData.job.onduty = True
    sim.C.fire("QBCore:Player:SetPlayerData", sim.C.playerData)
    sim.advance(4000)  # keys wait up to 3 s for the plate before the stop interactions go up
    stops = sim.stops
    for i, stop in enumerate(stops, 1):
        x, y, z = stop["coords"]["__vec"]
        rear = (70.0, 114.0, 79.2)  # the stubbed rear-door offset of the van
        sim.move(rear)
        sim.S.vanPos = sim.s.globals().vec3(70.0, 118.0, 79.0)
        sim.advance(300)
        assert sim.C.text == "[E] Take Package", (i, sim.C.text)
        press_e(sim)
        assert sim.C.text != "[E] Take Package"
        sim.move((x, y, z))
        sim.advance(300)
        assert sim.C.text == "[E] Deliver Package", (i, sim.C.text)
        press_e(sim)
    d = last(sim.nui(), "trackerUpdate")["data"]
    assert d["mode"] == "done" and d["payState"] == "paid", (d["mode"], d["payState"])
    print(f"  text prompts: {len(stops)} stops taken and delivered with E, paid {d['payout']}")
    return sim


if __name__ == "__main__":
    bad = 0
    for t in TYPES:
        for mode in (["ok", "false", "error"] if t == "Standard" else ["ok"]):
            print(f"{t} (AddMoney={mode})")
            sim = run(t, mode)
            errs = sim.errors()
            missing = sorted(sim.c.eval("SIM.missing") or {}) + sorted(sim.s.eval("SIM.missing") or {})
            print("  runtime errors:", errs or "none", "| unstubbed natives:", missing or "none")
            bad += len(errs)
    for name, fn in (("Tablet", run_tablet), ("Route choice guards", run_choice_guards), ("ox_lib [E] prompts", run_textui)):
        print(name)
        sim = fn()
        errs = sim.errors()
        print("  runtime errors:", errs or "none")
        bad += len(errs)
    sys.exit(1 if bad else 0)
