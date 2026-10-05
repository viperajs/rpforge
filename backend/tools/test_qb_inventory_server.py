"""Runs generated/qb-inventory/server/main.lua on Lua 5.4 (lupa) against qb_inventory_harness.lua
and checks exports, moves, drops, give, use, stashes and the rate limit."""
import json, sys
import lupa.lua54 as lupa
from lupa.lua54 import LuaRuntime

import os
HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, '..', '..', 'generated', 'qb-inventory')
lua = LuaRuntime(unpack_returned_tuples=True)

def to_py(v):
    if lupa.lua_type(v) == 'table':
        keys = list(v.keys())
        if keys and all(isinstance(k, int) for k in keys) and sorted(keys) == list(range(1, len(keys) + 1)):
            return [to_py(v[k]) for k in sorted(keys)]
        if not keys:
            return []
        return {str(k): to_py(v[k]) for k in keys}
    return v

def to_lua(v):
    if isinstance(v, list):
        return lua.table_from({i + 1: to_lua(x) for i, x in enumerate(v)})
    if isinstance(v, dict):
        return lua.table_from({k: to_lua(x) for k, x in v.items()})
    return v

json_tbl = lua.table_from({'encode': lambda t: json.dumps(to_py(t)), 'decode': lambda s: to_lua(json.loads(s))})
lua.globals().json = json_tbl
lua.execute(open(os.path.join(HERE, 'qb_inventory_harness.lua')).read())
for f in ['config.lua', 'shared/items.lua', 'server/main.lua']:
    lua.execute(open(f'{RES}/{f}').read())

G = lua.globals()
H = G.H
E = H.exportsTable
failures = []
def check(cond, msg):
    print(('PASS ' if cond else 'FAIL ') + msg)
    if not cond: failures.append(msg)

def items(src):
    return {int(k): (v.name, v.amount) for k, v in H.inv(src).items()}

def count(name):
    return len(list(H.eventsNamed(name).values()))

# ---------------- LoadInventory / SaveInventory -----------------
saved = json.dumps([
    {"name": "water_bottle", "amount": 4, "info": "", "type": "item", "slot": 1},
    {"name": "phone", "amount": 1, "info": {"phone": "555"}, "type": "item", "slot": 3},
    {"name": "removed_item", "amount": 2, "info": {}, "type": "item", "slot": 7},
    {"name": "sandwich", "amount": 2, "info": "", "type": "item", "slot": 3},
])
H.db.scalars['CID1'] = saved
loaded = E.LoadInventory(1, 'CID1')
lk = {int(k): (v.name, v.amount) for k, v in loaded.items()}
check(lk.get(1) == ('water_bottle', 4) and lk.get(3) == ('phone', 1) and lk.get(7) == ('removed_item', 2), 'LoadInventory keeps slots, keeps an item missing from shared items')
check(any(v == ('sandwich', 2) for v in lk.values()), 'LoadInventory moves a slot clash to a free slot instead of dropping it')
check(loaded[3].label == 'Phone' and loaded[3].weight == 700 and loaded[3].info.phone == '555', 'LoadInventory rebuilds label/weight from shared items and keeps info')

H.addPlayer(1, lua.eval('{ coords = vector3(0,0,0) }'))
H.players[1].PlayerData['items'] = loaded
E.SaveInventory(1)
q = H.db.queries[len(H.db.queries)]
rows = json.loads(q.params[1])
check(q.sql.startswith('UPDATE players SET inventory') and q.params[2] == 'CID1', 'SaveInventory writes players.inventory by citizenid')
check(all(set(r) == {'name', 'amount', 'info', 'type', 'slot'} for r in rows) and len(rows) == 4, 'SaveInventory uses the exact qb format {name, amount, info, type, slot}')
E.SaveInventory(lua.eval('{ citizenid = "CID9", items = { [2] = { name = "iron", amount = 3, info = "", type = "item", slot = 2 } } }'), True)
q = H.db.queries[len(H.db.queries)]
check(q.params[2] == 'CID9' and json.loads(q.params[1])[0]['slot'] == 2, 'SaveInventory(PlayerData, true) handles qb-core offline saves')

# ---------------- AddItem / RemoveItem / queries ---------------
H.players[1].PlayerData['items'] = lua.table()
check(E.AddItem(1, 'water_bottle', 3) is True, 'AddItem returns true')
check(E.AddItem(1, 'water_bottle', 2) is True and items(1) == {1: ('water_bottle', 5)}, 'AddItem stacks onto the existing stack')
check(E.AddItem(1, 'phone', 2) is True and sum(1 for v in items(1).values() if v[0] == 'phone') == 2, 'unique items get one slot each')
check(E.AddItem(1, 'weapon_pistol', 1) is True, 'AddItem weapon')
w = [v for v in H.inv(1).values() if v.name == 'weapon_pistol'][0]
check(w.info.serie is not None and w.info.quality == 100, 'weapon gets serie + quality 100')
check(E.AddItem(1, 'iron', 1, 20) is True and H.inv(1)[20].name == 'iron', 'AddItem honours a free preferred slot')
check(E.AddItem(1, 'nope', 1) is False, 'AddItem rejects unknown item')
check(E.AddItem(1, 'iron', 0) is False and E.AddItem(1, 'iron', -5) is False and E.AddItem(1, 'iron', 1.5) is False, 'AddItem rejects 0, negative, fractional')
check(E.AddItem(1, 'goldbar', 17) is False and E.GetItemCount(1, 'goldbar') == 0, 'AddItem refuses over max weight (17 x 7000 g > 120 kg)')
ok, why = E.CanAddItem(1, 'goldbar', 17)
check(ok is False and why == 'weight', 'CanAddItem -> false, weight')
check(E.CanAddItem(1, 'goldbar', 1) is True, 'CanAddItem true when it fits')
check(E.HasItem(1, 'water_bottle', 5) is True and E.HasItem(1, 'water_bottle', 6) is False, 'HasItem(string, amount)')
check(E.HasItem(1, lua.eval('{"water_bottle","phone"}')) is True and E.HasItem(1, lua.eval('{"water_bottle","goldbar"}')) is False, 'HasItem(list)')
check(E.HasItem(1, lua.eval('{water_bottle = 5, phone = 2}')) is True and E.HasItem(1, lua.eval('{phone = 3}')) is False, 'HasItem(map name->amount)')
check(E.GetItemCount(1, 'phone') == 2 and E.GetItemCount(1, lua.eval('{"phone","water_bottle"}')) == 7, 'GetItemCount string and list')
check(E.GetItemByName(1, 'iron').slot == 20 and len(list(E.GetItemsByName(1, 'phone').values())) == 2, 'GetItemByName / GetItemsByName')
check(E.GetItemBySlot(1, 1).name == 'water_bottle', 'GetItemBySlot')
check(E.GetFirstSlotByItem(H.inv(1), 'iron') == 20, 'GetFirstSlotByItem(items, name)')
E.AddItem(1, 'sandwich', 2, 30); E.AddItem(1, 'sandwich', 3, 31)  # 30 then stacks? preferred slot 31 is free -> separate stack
before = items(1)
check(E.RemoveItem(1, 'sandwich', 99) is False and items(1) == before, 'RemoveItem fails and changes nothing when short')
check(E.RemoveItem(1, 'sandwich', 4) is True and E.GetItemCount(1, 'sandwich') == 1, 'RemoveItem takes across stacks')
check(E.RemoveItem(1, 'water_bottle', 2, 1) is True and H.inv(1)[1].amount == 3, 'RemoveItem with slot')
check(E.RemoveItem(1, 'water_bottle', 1, 20) is False, 'RemoveItem with a slot holding another item fails')
check(E.SetItemData(1, 'iron', 'info', lua.eval('{ quality = 40 }')) is True and H.inv(1)[20].info.quality == 40, 'SetItemData')
check(count('qb-inventory:client:ItemBox') == 0, 'exports do not fire ItemBox by default (callers do)')
E.ClearInventory(1, 'phone')
check(set(v[0] for v in items(1).values()) == {'phone'}, 'ClearInventory keeps filterItems')

# ---------------- Moves -----------------
H.players[1].PlayerData['items'] = lua.table(); H.timer = 0
E.AddItem(1, 'water_bottle', 10, 1); E.AddItem(1, 'phone', 1, 2)
H.fire('qb-inventory:server:openInventory', 1)
open_ev = H.eventsNamed('qb-inventory:client:open', 1)
check(len(list(open_ev.values())) == 1 and open_ev[1].args[1].other.kind == 'ground', 'open: ground panel when no drop nearby')
H.timer = 2000
def move(src, frm, fs, to, ts, amount=None):
    d = {'from': frm, 'fromSlot': fs, 'to': to, 'toSlot': ts}
    if amount is not None: d['amount'] = amount
    return H.cb('qb-inventory:server:moveItem', src, lua.table_from(d))
r = move(1, 'player', 1, 'player', 5, 4)
check(r.ok and items(1)[1] == ('water_bottle', 6) and items(1)[5] == ('water_bottle', 4), 'split 4 into an empty slot')
r = move(1, 'player', 5, 'player', 1)
check(r.ok and items(1)[1] == ('water_bottle', 10) and 5 not in items(1), 'merge back onto the stack')
r = move(1, 'player', 1, 'player', 2)
check(r.ok and items(1)[2] == ('water_bottle', 10) and items(1)[1] == ('phone', 1), 'swap whole stacks')
r = move(1, 'player', 2, 'player', 1, 3)
check(not r.ok and r.error == 'swap', 'partial stack onto another item is refused')
for bad, label in [(0, 'zero'), (-3, 'negative'), (2.5, 'fraction'), (11, 'more than held')]:
    r = move(1, 'player', 2, 'player', 9, bad)
    check(not r.ok and r.error == 'amount', f'move amount {label} rejected')
H.timer = 4000
r = move(1, 'player', 99, 'player', 3); check(not r.ok and r.error == 'invalid', 'slot out of bounds rejected')
r = move(1, 'player', 2, 'player', 42); check(not r.ok and r.error == 'invalid', 'target slot 42 > 41 rejected')
r = move(1, 'player', 8, 'player', 9); check(not r.ok and r.error == 'empty', 'empty source slot rejected')
r = move(1, 'other', 1, 'player', 9); check(not r.ok, 'taking from an empty ground is rejected')
check(len(list(H.eventsNamed('qb-inventory:client:dropCreated').values())) == 0, 'no drop created by failed moves')
check(H.players[1].PlayerData['items'][2].amount == 10, 'qb-core PlayerData.items in sync after moves')

# rate limit: 10 per second
H.timer = 10000
results = [move(1, 'player', 2, 'player', 2).error for _ in range(12)]
check(results[:10] == [None] * 10 and results[10] == 'rate' and results[11] == 'rate', '11th request in one second hits the rate limit')
H.timer = 11000
check(move(1, 'player', 2, 'player', 2).ok, 'rate limit window resets after 1 s')

# ---------------- Ground drops -----------------
H.timer = 20000
r = move(1, 'player', 2, 'other', 4, 3)
check(r.ok and r.other.kind == 'drop' and r.other['items'][1].amount == 3 and r.other['items'][1].slot == 4, 'drag onto ground creates a drop stash')
drop_ev = H.eventsNamed('qb-inventory:client:dropCreated')
drop_id = drop_ev[1].args[1]
check(drop_id.startswith('drop-') and items(1)[2] == ('water_bottle', 7), f'drop named {drop_id}, player keeps 7')
check(any(e.target == 1 for e in H.eventsNamed('qb-inventory:client:ItemBox').values()), 'ItemBox fired on drop (remove)')

H.addPlayer(2, lua.eval('{ coords = vector3(4.0, 0, 0) }'))
H.fire('qb-inventory:server:openInventory', 2)
o2 = H.eventsNamed('qb-inventory:client:open', 2)[1].args[1]
check(o2.other.kind == 'drop' and o2.other['items'][1].name == 'water_bottle', 'another player within 5 m sees the drop')
H.addPlayer(3, lua.eval('{ coords = vector3(6.0, 0, 0) }'))
H.fire('qb-inventory:server:openInventory', 3)
o3 = H.eventsNamed('qb-inventory:client:open', 3)[1].args[1]
check(o3.other.kind == 'ground', 'a player 6 m away does not get the drop')
H.coords[2] = lua.eval('vector3(9.0, 0, 0)')
r = move(2, 'other', 4, 'player', 1)
check(not r.ok and r.error == 'far', 'pickup refused after walking out of 5 m')
H.coords[2] = lua.eval('vector3(1.0, 0, 0)')
H.fire('qb-inventory:server:openInventory', 2)
r = move(2, 'other', 4, 'player', 1)
check(r.ok and items(2)[1] == ('water_bottle', 3), 'pickup into player 2')
check(len(list(H.eventsNamed('qb-inventory:client:dropRemoved').values())) == 1, 'empty drop deleted immediately')

# context-menu drop then expiry
H.timer = 30000
r = H.cb('qb-inventory:server:dropItem', 1, 1, None)
check(r.ok and 1 not in items(1), 'context-menu drop of the whole stack')
drops_before = len(list(H.eventsNamed('qb-inventory:client:dropRemoved').values()))
H.resume(1)
H.clock = H.clock + 29 * 60
H.resume(1)
check(len(list(H.eventsNamed('qb-inventory:client:dropRemoved').values())) == drops_before, 'drop still there at 29 minutes')
H.clock = H.clock + 2 * 60
H.resume(1)
check(len(list(H.eventsNamed('qb-inventory:client:dropRemoved').values())) == drops_before + 1, 'drop expires after 30 minutes')

# ---------------- Give -----------------
H.timer = 40000
H.players[1].PlayerData['items'] = lua.table(); E.AddItem(1, 'iron', 10, 1)
H.coords[1] = lua.eval('vector3(0,0,0)'); H.coords[2] = lua.eval('vector3(2.5,0,0)'); H.coords[3] = lua.eval('vector3(2.0,0,0)')
H.players[3].PlayerData['items'] = lua.table()
r = H.cb('qb-inventory:server:giveItem', 1, 1, 4)
check(r.ok and items(1)[1] == ('iron', 6) and E.GetItemCount(3, 'iron') == 4 and E.GetItemCount(2, 'iron') == 0, 'give goes to the NEAREST player within 3 m (P3 at 2.0 m, not P2 at 2.5 m)')
check(any(e.target == 3 for e in H.eventsNamed('qb-inventory:client:ItemBox').values()), 'receiver gets ItemBox add')
H.coords[2] = lua.eval('vector3(3.5,0,0)'); H.coords[3] = lua.eval('vector3(8,0,0)')
r = H.cb('qb-inventory:server:giveItem', 1, 1, 1)
check(not r.ok and r.error == 'noone' and items(1)[1] == ('iron', 6), 'nobody within 3 m: refused, giver keeps item')
H.coords[3] = lua.eval('vector3(1,0,0)')
E.AddItem(3, 'goldbar', 16); E.AddItem(3, 'sandwich', 28)  # 112 + 2 + 5.6 = 119.6 kg
r = H.cb('qb-inventory:server:giveItem', 1, 1, 6)
check(not r.ok and r.error == 'targetweight' and items(1)[1] == ('iron', 6), 'receiver over weight: refused, giver keeps item')
r = H.cb('qb-inventory:server:giveItem', 1, 1, 7)
check(not r.ok and r.error == 'amount', 'give more than held refused')

# ---------------- Use -----------------
H.timer = 50000
used = []
H.usables['water_bottle'] = lua.table_from({'func': lambda src, item: used.append((src, item.name, item.slot))})
H.players[1].PlayerData['items'] = lua.table(); E.AddItem(1, 'water_bottle', 2, 3); E.AddItem(1, 'sandwich', 1, 4)
r = H.cb('qb-inventory:server:useItem', 1, 3)
check(r.ok and used == [(1, 'water_bottle', 3)] and r.close is True, 'use routes through QBCore usable callback {func=...}, honours shouldClose')
fnref = lua.eval('function(t) return setmetatable({ __cfx_functionReference = "ref" }, { __call = function(_, src, item) t[#t+1] = item.name end }) end')
log = lua.table()
H.usables['sandwich'] = fnref(log)
r = H.cb('qb-inventory:server:useItem', 1, 4)
check(r.ok and log[1] == 'sandwich', 'use works with a raw cross-resource funcref table')
r = H.cb('qb-inventory:server:useItem', 1, 9)
check(not r.ok and r.error == 'empty', 'use of empty slot refused')
E.AddItem(1, 'iron', 1, 5)
r = H.cb('qb-inventory:server:useItem', 1, 5)
check(not r.ok and r.error == 'notusable', 'use of non-usable item refused')
E.AddItem(1, 'weapon_pistol', 1, 6)
r = H.cb('qb-inventory:server:useItem', 1, 6)
check(r.ok and len(list(H.eventsNamed('qb-weapons:client:UseWeapon', 1).values())) == 1, 'weapon use goes to qb-weapons:client:UseWeapon')

# ---------------- Incapacitated -----------------
H.timer = 60000
H.players[1].PlayerData.metadata = lua.table_from({'isdead': True})
r = H.cb('qb-inventory:server:useItem', 1, 3)
check(not r.ok and r.error == 'busy', 'dead player cannot use items')
r = H.cb('qb-inventory:server:dropItem', 1, 3, None)
check(not r.ok and r.error == 'busy', 'dead player cannot drop items')
H.players[1].PlayerData.metadata = lua.table()

# ---------------- Stash via export -----------------
H.timer = 70000
H.db.scalars['police_evidence'] = json.dumps([{"name": "goldbar", "amount": 1, "info": "", "type": "item", "slot": 2}])
check(E.OpenInventory(1, 'police_evidence', lua.table_from({'label': 'Evidence', 'slots': 10, 'maxweight': 8000})) is True, 'OpenInventory(src, id, data) opens a stash')
op = list(H.eventsNamed('qb-inventory:client:open', 1).values())[-1].args[1]
check(op.other.kind == 'stash' and op.other.label == 'Evidence' and op.other.slots == 10 and op.other['items'][1].name == 'goldbar', 'stash loaded from the inventories table')
r = move(1, 'player', 3, 'other', 1)
check(r.ok and r.other['items'][1].name == 'water_bottle', 'move into stash')
r = move(1, 'player', 5, 'other', 11)
check(not r.ok and r.error == 'invalid', 'stash slot 11 > 10 rejected')
E.AddItem(1, 'goldbar', 1, 7)
r = move(1, 'player', 7, 'other', 3)
check(not r.ok and r.error == 'weight', 'stash weight limit (8 kg) enforced')
H.resume(2); H.resume(2)
saves = [qq for qq in H.db.queries.values() if 'INSERT INTO inventories' in (qq.sql or '')]
check(len(saves) == 1 and saves[0].params[1] == 'police_evidence' and {r['name'] for r in json.loads(saves[0].params[2])} == {'goldbar', 'water_bottle'}, 'changed stash saved to inventories in qb format')
H.coords[1] = lua.eval('vector3(15,0,0)')
r = move(1, 'other', 1, 'player', 3)
check(not r.ok and r.error == 'far', 'stash refused after moving 15 m away')

# ---------------- Search another player -----------------
H.timer = 80000
H.coords[1] = lua.eval('vector3(0,0,0)'); H.coords[3] = lua.eval('vector3(1,0,0)')
check(E.OpenInventoryById(1, 3) is True, 'OpenInventoryById near target')
gold_slot = int(E.GetItemByName(3, 'goldbar').slot)
H.players[1].PlayerData['items'] = lua.table()
r = move(1, 'other', gold_slot, 'player', 1, 2)
check(r.ok and E.GetItemCount(1, 'goldbar') == 2 and E.GetItemCount(3, 'goldbar') == 14, 'searcher takes 2 gold bars; both PlayerData updated')
check(E.OpenInventoryById(1, 1) is False, 'cannot search yourself')

# ---------------- Cleanup -----------------
H.fire('playerDropped', 3)
check(any(e.target == 1 for e in H.eventsNamed('qb-inventory:client:otherUpdate').values()), 'searcher view reset when target disconnects')

print()
print(f'{len(failures)} failure(s)')
sys.exit(1 if failures else 0)
