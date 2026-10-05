# qb-inventory (drop-in replacement)

A slot inventory for QBCore that replaces `qb-inventory` under the same folder
name, so `qb-core` and every script that calls `exports['qb-inventory']` keep
working without edits. Hotbar on keys 1–5, TAB to open, drag-and-drop with
split, right-click use/give/drop, ground drops and stashes. Every action is
decided by the server.

Dependencies: **qb-core** and **oxmysql** (and OneSync, which QBCore already
requires). No ox_lib, no target resource, no other inventory library.

## Installation

1. **Back up first.** Stop the server, then:
   - copy your current `resources/[qb]/qb-inventory` folder somewhere **outside**
     `resources/` (for example `backups/qb-inventory-old`);
   - back up the database tables this touches:
     `mysqldump -u <user> -p <database> players inventories > inventory-backup.sql`
     (leave `inventories` out if your server never had that table).
2. **Keep your item images.** Copy every `.png` from the old
   `qb-inventory/html/images/` into this resource's `html/images/` (see
   [Item images](#item-images)).
3. **Remove the old resource.** Delete (or keep only in your backup) the old
   `qb-inventory` folder. FXServer must never find two folders named
   `qb-inventory`.
4. **Drop this folder in** as `resources/[qb]/qb-inventory` (the folder name has
   to stay `qb-inventory`).
5. **server.cfg** needs nothing new if it already starts qb-inventory. The order
   must be:

       ensure oxmysql
       ensure qb-core
       ensure qb-inventory

6. Start the server and log in. Your items are where they were.

### Check oxmysql before you start

- `ensure oxmysql` must come **before** `ensure qb-core` in `server.cfg`.
- On boot the console must show oxmysql's connection message (`Database server
  connection established`). If it shows a connection error, fix
  `mysql_connection_string` first; this resource cannot load or save items
  without it.
- In the live console, `restart qb-inventory` must print no errors. On start the
  resource creates the `inventories` table if it is missing (same schema as
  qb-inventory 2.x, also in `sql/inventories.sql` if you prefer to import it by
  hand).

### No changes to shared/items.lua

None. Items are read from `QBCore.Shared.Items` exactly as qb-inventory reads
them (`name`, `label`, `weight`, `type`, `unique`, `useable`, `shouldClose`,
`image`, `description`). Items added at runtime through qb-core are picked up
when qb-core refreshes its shared object.

## Item images

- Path: `html/images/<itemname>.png`, for example `html/images/water_bottle.png`.
  Create the `html/images` folder if it is not there yet.
- If that file is missing, the item's `image` field from shared items is tried
  (when it names a different file), then `html/images/default.png`, then a
  built-in box icon. A missing image never breaks the slot.
- This resource ships **no** images (the generator cannot produce image files):
  copy them from your old qb-inventory, and add a `default.png` of your own if you
  want a picture instead of the box icon.
- Images are only read by the browser panel; adding or replacing one needs a
  `restart qb-inventory` (or a game reconnect) to show.

## Controls

| Action | Default |
|---|---|
| Open / close inventory | TAB (rebind: Settings → Key Bindings → FiveM → "Open inventory") |
| Use hotbar slot 1–5 | 1–5 (rebindable the same way) |
| Move or swap | drag a slot onto another slot (or onto the hotbar) |
| Split a stack in half | hold Shift while dragging |
| Move an exact amount | type it in the Amount field, then drag (0 = whole stack) |
| Use / give / drop | right-click an item in your inventory |
| Use | double-click, or Enter on a focused slot for the menu |
| Close | Escape or TAB |

Give and Drop from the menu use the Amount field too (0 = whole stack). GTA's
own weapon wheel on TAB and weapon slots on 1–5 are disabled while you are
logged in (`Config.DisableWeaponWheel`), because they share those keys.

## Configuration (`config.lua`)

| Option | Default | What it does |
|---|---|---|
| `Config.MaxSlots` | `41` | Player inventory slots |
| `Config.MaxWeight` | `120000` | Player carry limit in grams (120 kg) |
| `Config.HotbarSlots` | `5` | Slots 1–N shown on the hotbar and bound to keys 1–N |
| `Config.WeightWarningAt` | `0.75` | Weight bar turns orange from this fraction of the limit |
| `Config.WeightCriticalAt` | `0.90` | Weight bar turns red from this fraction (90 %) |
| `Config.OpenKey` | `'TAB'` | Default key for "Open inventory" (players' own bindings win) |
| `Config.DisableWeaponWheel` | `true` | Blocks GTA's weapon wheel / weapon-slot keys that share TAB and 1–5 |
| `Config.AccentColor` | `'#0a84ff'` | Accent colour: hover border, count flash, drop markers |
| `Config.GiveDistance` | `3.0` | Give goes to the nearest player within this many metres |
| `Config.DropDistance` | `5.0` | Players within this many metres of a drop can open it |
| `Config.DropExpireMinutes` | `30` | Every drop is deleted this long after it was created |
| `Config.DropSlots` | `30` | Slots in a ground drop |
| `Config.DropMaxWeight` | `1000000` | Weight a ground drop holds (grams) |
| `Config.DropMarker` | `true` | Small marker over drops within 20 m |
| `Config.StashSlots` | `50` | Stash slots when the opening script passes no `slots` |
| `Config.StashMaxWeight` | `1000000` | Stash weight when the opening script passes no `maxweight` |
| `Config.StashReachDistance` | `10.0` | How far (m) a player may move from where a stash was opened; `0` = no check |
| `Config.StashSaveInterval` | `2000` | Milliseconds between database writes of changed stashes |
| `Config.SearchDistance` | `3.0` | Distance for `OpenInventoryById` (searching a player) |
| `Config.RateLimit` | `{ requests = 10, windowMs = 1000 }` | Inventory requests allowed per player per second |
| `Config.ItemBoxOnExports` | `false` | Also fire the item popup from `AddItem`/`RemoveItem` (most scripts already fire it themselves) |

## Compatibility

**Server exports** (same signatures as qb-inventory):
`LoadInventory(source, citizenid)`, `SaveInventory(source, offline)`,
`AddItem(identifier, item, amount, slot, info, reason)`,
`RemoveItem(identifier, item, amount, slot, reason)`,
`HasItem(source, items, amount)`, `GetItemCount(source, items)`,
`CanAddItem(identifier, item, amount)`, `GetItemByName(source, item)`,
`GetItemsByName(source, item)`, `GetItemBySlot(source, slot)`,
`GetFirstSlotByItem(items, itemName)`, `SetInventory(identifier, items)`,
`SetItemData(source, itemName, key, val, slot)`,
`ClearInventory(source, filterItems)`, `OpenInventory(source, identifier, data)`.
Also provided because common scripts call them: `GetSlotsByItem`,
`GetTotalWeight`, `GetFreeWeight`, `GetSlots`, `OpenInventoryById`,
`CloseInventory`, `UseItem`.

`identifier` is a player's server id (number) or a stash/drop id (string), as in
qb-inventory. `HasItem` accepts a name, a list of names, or a `{ name = amount }`
table, and counts across all stacks.

**Client:** `exports['qb-inventory']:HasItem(items, amount)` (qb-core's client
`QBCore.Functions.HasItem` calls it), and the events
`qb-inventory:client:ItemBox (itemData, 'add' | 'remove' | 'use', amount)`,
`qb-inventory:client:requiredItems (items, show)` and
`qb-inventory:client:closeInventory`.

**Item use** goes through the callbacks scripts register with
`QBCore.Functions.CreateUseableItem`. Weapons are handed to qb-weapons
(`qb-weapons:client:UseWeapon`), and qb-weapons is told when a weapon leaves your
inventory (`qb-weapons:client:CheckWeapon`).

**Data:** player items stay in `players.inventory` in qb-inventory's exact JSON
(`[{ name, amount, info, type, slot }]`), so everything survives the switch in
both directions. An item that is no longer in shared items is kept as-is (with a
console warning) instead of being deleted on the next save. Stashes use the
qb-inventory 2.x `inventories` table. `Player.PlayerData.items` is updated after
every change.

### Not included

Be sure your other scripts do not need these before switching:

- vehicle trunks and gloveboxes;
- shops (`CreateShop`, `OpenShop`), crafting, item combining and weapon
  attachments;
- the pre-2.0 client events (`inventory:server:OpenInventory`,
  `inventory:client:SetCurrentStash`) and the old `stashitems` table: scripts
  must open stashes with the server export `OpenInventory`;
- ground drops are kept in memory: a server or resource restart clears them.
  Stashes and player items are saved to the database.

## Security

The browser panel only sends requests. For every move, use, give, drop and
pickup the server checks: the player is logged in and not dead, in last stand or
cuffed; slots are inside the inventory's bounds; amounts are whole numbers ≥ 1
and not more than the player holds; the receiving inventory has the weight and a
slot; the player is still within reach of the drop, stash or searched player; and
no more than 10 requests per player per second. The client never names the
inventory it acts on (the server remembers what that player opened) and never
picks who receives a give (the server takes the nearest player within 3 m).
Stash ids from scripts are capped at 50 characters, and all SQL is
parameterised.

## Verification

- RP Forge verification: static validation, Lua 5.4 compile (CfxLua-aware),
  `node --check`, security rules (7 client-reachable handlers analysed), NUI
  wiring and manifest checks: all passed, no findings.
- The server code was run against a stub of the FiveM/qb-core/oxmysql runtime:
  load/save round trip in qb's format, every export, splits, merges, swaps,
  bounds and amount checks, the 10/s rate limit, drop creation, 5 m access,
  immediate deletion when empty, 30-minute expiry, nearest-player give with
  weight refusal, usable-item callbacks, stashes and player search.
- The panel was driven in Chromium (FiveM's NUI engine): drag, shift-split,
  amount field, swap, context menu, tooltip, weight colours, count flash,
  Escape/TAB close, at 720p, 1080p and 1440p.
- Not yet run on a live FXServer with real players: test it on a staging server
  before you put it on your live one.
