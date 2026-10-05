# QBCore API fact sheet (verified against source)

- **qb-core commit: `9b3cddc`** (2026-08-24, `version '1.3.0'` in `qb-core/fxmanifest.lua:6`)
- Corpus root: `<corpus>/qbcore-framework/` (`backend/tools/framework_corpus.py clone <corpus>` recreates it at the pinned commits). Every path below is relative to it.
- Other repos cited (short HEAD, manifest version): qb-inventory `dc3d07f` (2.2.3), qb-banking `b2dee4e` (2.0.0), qb-management `67510bb` (2.2.0), qb-target `a3ea78b` (5.5.0), qb-menu `d82abee` (1.5.0), qb-input `379f8b7` (1.2.0), qb-vehiclekeys `36b54c2` (1.6.0), qb-hud `65d102a` (2.2.0), qb-smallresources `e69a957` (1.5.0), qb-policejob `3ad3d19` (1.3.5), qb-shops `16aec23`, qb-pawnshop `698ed1c`, qb-drugs `51052d1`, qb-garbagejob `f489aa1`, qb-docs `930c12e`.
- Every rule cites the code. "Runtime note" marks FiveM runtime behaviour that is **not** in this corpus. The main one: each resource runs in its own Lua state, so anything returned through `exports[...]` or a core-object function crosses a serialisation boundary and arrives as a **copy**, with functions turned into function references and **metatables dropped**. Those rules are inferred from qb-core's own export bridge (`server/player.lua:651-701`) and from how every official resource calls the API.
- **Not in the corpus**, so signatures come only from call sites: oxmysql, PolyZone, LegacyFuel, progressbar. **ox_lib is used by no official resource**: a grep for `ox_lib`, `lib.callback` and `@ox_lib` finds nothing.
- Where the code and qb-docs disagree, the code wins. The stale docs are listed in R48.

---

## 1. Core object, shared data, manifest

**R1. Fetch the core object once per file. An optional filter returns only the namespaces you name.**
- Call: `local QBCore = exports['qb-core']:GetCoreObject()` or `exports['qb-core']:GetCoreObject({ 'Functions', 'Shared' })`.
- Returns: the whole QBCore table, or a new table holding only the listed keys that exist on that side. `Commands` and `Players` exist only server-side. `PlayerData` exists only client-side. With `{ 'Functions' }`, both `QBCore.Shared` and `QBCore.Commands` are nil, so `QBCore.Shared.Items[...]` errors. List every namespace you use.
- The old `TriggerEvent('QBCore:GetObject', function(obj) ... end)` has **no handler** anywhere in the corpus (grep `QBCore:GetObject`: not found), so QBCore stays nil.
- Source: `qb-core/shared/main.lua:5` — `--- @param filters ('Config'|'Shared'|'ClientCallbacks'|'ServerCallbacks'|'PlayerData'|'Functions'|'Players'|'PlayersByCitizenId'|'Player_Buckets'|'Entity_Buckets'|'UsableItems'|'Commands')[]?`. `:8` — `if not filters then return QBCore end`. `:12-13` — `if QBCore[key] then results[key] = QBCore[key]`. `:18` — `exports('GetCoreObject', GetCoreObject)`. `qb-core/server/commands.lua:1` — `QBCore.Commands = {}` (server only). `qb-core/client/functions.lua:1` — `QBCore.PlayerData = {}` (client only).
- Official use: `qb-hud/client.lua:1` — `GetCoreObject({ 'Functions' })`. `qb-banking/server.lua:1` — `GetCoreObject({ 'Functions', 'Commands', 'Shared' })`. Docs: `qb-docs/qb-core/core-object.md:30`.

**R2. Read shared data from `QBCore.Shared.*` or from `exports['qb-core']:GetShared(ns, key?)`. Both are snapshots, so refresh on the UpdateObject events if you depend on runtime additions.**
- Namespaces: `Items`, `Jobs`, `Gangs`, `Vehicles`, `VehicleHashes`, `Weapons`, `Locations`, `StarterItems`.
- Returns: the namespace table, or `ns[key]` (nil when missing), or nil for an unknown namespace.
- Refresh: `AddEventHandler('QBCore:Server:UpdateObject', ...)` (server) and `QBCore:Client:UpdateObject` (client). Both are fired with a local `TriggerEvent` after jobs or items are added at runtime.
- Source: `qb-core/shared/main.lua:23-28` — `function GetShared(namespace, item) local ns = QBCore.Shared[namespace] if not ns then return nil end return item and ns[item] or ns end`. `qb-core/server/exports.lua:10` — `TriggerEvent('QBCore:Server:UpdateObject')`. `qb-core/client/events.lua:262-264` — the OnSharedUpdate handler ends with `TriggerEvent('QBCore:Client:UpdateObject')`.
- Official use: `qb-garbagejob/server.lua:2` — `local sharedItems = exports['qb-core']:GetShared('Items')`. `qb-vehicleshop/server.lua:76-77` — `AddEventHandler('QBCore:Server:UpdateObject', function() QBCore = exports['qb-core']:GetCoreObject({ 'Functions', 'Commands' })`.

**R3. Manifest: use `fx_version 'cerulean'`, `game 'gta5'` and `lua54 'yes'`. Import qb-core's locale helper before your locale files, and oxmysql or PolyZone only when you use them.**
- `'@qb-core/shared/locale.lua'` goes in `shared_scripts`. `'@oxmysql/lib/MySQL.lua'` goes in `server_scripts`. `'@PolyZone/client.lua'` and `'@PolyZone/BoxZone.lua'` (plus `CircleZone`, `ComboZone` or `EntityZone`) go in `client_scripts`.
- `dependency 'qb-core'` is optional. Only 3 of 55 official resources declare it: qb-apartments, qb-houses, qb-multicharacter.
- Tally across official manifests: 56/56 use `lua54 'yes'`, 45 import locale.lua, 24 import MySQL.lua.
- Locale pattern: `Lang = Lang or Locale:new({ phrases = Translations, warnOnMissing = true })`, then `Lang:t('error.not_enough', { value = 5 })`. Placeholders are written `%{value}`.
- Source: `qb-garbagejob/fxmanifest.lua:1-3` (`fx_version 'cerulean'` / `game 'gta5'` / `lua54 'yes'`) and `:9` (`'@qb-core/shared/locale.lua',`). `qb-policejob/fxmanifest.lua:16` (`'@PolyZone/client.lua',`) and `:31` (`'@oxmysql/lib/MySQL.lua',`). `qb-core/shared/locale.lua:23` — `local templateToFind = '%%{' .. k .. '}'`. `:33` — `function Locale.new(_, opts)`. `:95` — `function Locale:t(key, subs)`. `qb-garbagejob/locales/en.lua:56` — `Lang = Lang or Locale:new({`.

## 2. Player retrieval

**R4. Server: `QBCore.Functions.GetPlayer(src)` or `exports['qb-core']:GetPlayer(src)`. Both return nil unless a character is loaded, so always nil-check.**
- No Player object exists for a source at character selection, for console (`0`) or for an unknown id. A numeric string is accepted.
- Source: `qb-core/server/functions.lua:46-48` — `if tonumber(source) ~= nil then ... return QBCore.Players[tonumber(source)]`. `qb-core/server/player.lua:675-676` — `exports('GetPlayer', function(source) return buildInterface(QBCore.Players[tonumber(source)])`. `:654` — `if not internalPlayer then return nil end`. Players are added only at login: `:455` — `QBCore.Players[PlayerData.source] = player`.

**R5. Call form (critical): always write `Player.Functions.Method(...)`, because it works on every player object.**
- The flat form `Player.Method(...)` works only on objects returned by the `exports['qb-core']:GetPlayer`, `GetPlayerByCitizenId`, `GetOfflinePlayerByCitizenId` and `GetPlayerByLicense` exports (the "export bridge").
- The colon form `Player:Method(...)` works only inside qb-core itself.
- Why: `Player` is a metatable class. `Functions` holds closures that already bind `self`. The bridge copies those closures onto a plain table.
- Source: `qb-core/server/player.lua:37` — `Player.__index = Player`. `:40` — `local self = setmetatable({}, Player)`. `:43` — `self.Functions = buildMethodTable(self)`. `:27` — `t[name] = function(...) return fn(player, ...) end`, so calling a Functions entry with `:` passes the table as the first argument and breaks it. `:657-660` — the bridge does `for methodName, handler in pairs(internalPlayer.Functions) do ... iface[methodName] = handler`. `:671` — `iface.Functions = methods`.
- Runtime note: the metatable does not survive the copy. In another resource, `QBCore.Functions.GetPlayer(src):AddMoney(...)` fails with "attempt to call a nil value (method 'AddMoney')", and `QBCore.Functions.GetPlayer(src).AddMoney(...)` hits a nil field.
- Evidence: there are 0 colon-form method calls outside qb-core. Files that use `QBCore.Functions.GetPlayer` call only `.Functions.X`, for example `qb-truckerjob/server/main.lua:6,10`. Files that use `exports['qb-core']:GetPlayer` use flat calls, for example `qb-shops/server/main.lua:105,110` (`Player.AddMoney('bank', payment, 'trucker-salary')`). Official code never mixes the two. The core's own comment, `qb-core/server/functions.lua:9`, reads `-- ex: local example = player.Functions.functionname(parameter)`.
- Core method list: `qb-core/server/player.lua:8-14` (`'GetPlayerData', 'UpdateClient', 'SetJob', 'SetGang', 'Notify', 'HasItem', 'SetJobDuty', 'SetPlayerData', 'SetMetaData', 'GetMetaData', 'AddRep', 'RemoveRep', 'GetRep', 'AddMoney', 'RemoveMoney', 'SetMoney', 'GetMoney', 'AddMethod', 'AddField'` and `{ 'GetName', 'Save', 'Logout' }`). `UpdatePlayerData` is an alias: `:44` — `self.Functions.UpdatePlayerData = self.Functions.UpdateClient`.

**R6. Treat `Player.PlayerData` as a read-only copy. Writes to it are lost, and values read after a method call are stale.**
- Persist changes with `Player.Functions.SetPlayerData(key, val)`, `SetMetaData` and the other setters.
- Re-read with `Player.Functions.GetMoney('cash')` or `GetMetaData(k)`, or fetch the player again.
- Source: qb-inventory mutates its copy and then writes it back. `qb-inventory/server/functions.lua:218-220` — `item[key] = val` / `Player.PlayerData.items[item.slot] = item` / `Player.SetPlayerData('items', Player.PlayerData.items)`. `qb-inventory/server/hooks.lua:179-180` — "Re-fetches a player-type inventory snapshot for the listener, since the snapshot is captured before a mutation." The docs do the same at `qb-docs/qbcore-resources/qb-inventory.md:87` — `Player.Functions.SetPlayerData('items', items)`.

**R7. Other server getters and what they return.**
- `QBCore.Functions.GetPlayerByCitizenId(cid)`: online players only, otherwise nil.
- `QBCore.Functions.GetOfflinePlayerByCitizenId(cid)`: a DB read, so it yields and must run in a thread or handler.
  - Returns a player whose `PlayerData.source` is nil.
  - Changes are **not saved** until you call `.Functions.Save()`.
- `QBCore.Functions.GetPlayers()`: an array of **loaded** sources.
- `QBCore.Functions.GetQBPlayers()`: player objects keyed by source. The table is sparse, so iterate with `pairs`, never `#`. Call methods via `v.Functions.X`.
- `GetPlayersOnDuty(job)`: returns `sources, count`.
- `GetDutyCount(job)`: returns `count`.
- `GetPlayersByJob(jobOrType, onDutyOnly)`: matches `job.name` **or** `job.type`, so `'leo'` matches every police job.
- Server `QBCore.Functions.GetClosestPlayer(src, coords?)` returns `id, dist`, with `-1` when nobody is near. Official code wraps the id in `tonumber()`.
- Client `QBCore.Functions.GetClosestPlayer()` returns a **client player index**. Convert it with `GetPlayerServerId()` before sending it to the server.
- Source: `qb-core/server/functions.lua:58` — `return QBCore.PlayersByCitizenId[citizenid]`. `:65` — `return QBCore.Player.GetOfflinePlayer(citizenid)`. `qb-core/server/player.lua:363` — `return QBCore.Player.CheckPlayerData(nil, PlayerData)`, so there is no source. `:272-273` — Save calls `QBCore.Player.SaveOffline(...)` when Offline. `qb-core/server/functions.lua:127` — `return QBCore.Players`. `:138` — `if playerData.job.name == job or playerData.job.type == job then`. `:150` — `return players, count`. `:175` — `local players = GetPlayers()` (the native).
- Official use: `qb-management/server/sv_boss.lua:79` — `QBCore.Functions.GetPlayerByCitizenId(data.cid) or QBCore.Functions.GetOfflinePlayerByCitizenId(data.cid)`. `:93-95` — `Employee.Functions.Save()` / `if Employee.PlayerData.source then -- Player is online`. `qb-policejob/server/interactions.lua:9-11` — `GetClosestPlayer(src)` then `exports['qb-core']:GetPlayer(tonumber(player))`. `qb-policejob/client/interactions.lua:90-92` — `local playerId = GetPlayerServerId(player)`.
- Do not copy `qb-policejob/server/main.lua:10-11`: `local players = QBCore.Functions.GetQBPlayers()` / `for i = 1, #players do`, which uses `#` on a source-keyed table.

**R8. Client: read player data with `QBCore.Functions.GetPlayerData()`, never `QBCore.PlayerData`. Cache it locally and update it from events.**
- `GetPlayerData()` is the same as `exports['qb-core']:GetPlayerData()`. It returns a fresh copy, which is `{}` before the character loads.
- `QBCore.PlayerData` in another resource is a snapshot taken at import time. Official resources never read it (0 matches) and call `GetPlayerData()` 102 times.
- Check readiness with `LocalPlayer.state.isLoggedIn`.
- A resource (re)started while the player is online gets no OnPlayerLoaded event, so initialise it in `onResourceStart` too.
- Source: `qb-core/client/functions.lua:1` — `QBCore.PlayerData = {}`. `:38-39` — `function QBCore.Functions.GetPlayerData(cb) if not cb then return QBCore.PlayerData end`. `:1128-1130` — every client Function is exported. `qb-core/client/events.lua:3` — `LocalPlayer.state:set('isLoggedIn', true, false)`.
- Official pattern: `qb-target/client.lua:637` — `PlayerData = QBCore.Functions.GetPlayerData()`. The update handler is at `:685-696`. `qb-inventory/client/main.lua:28-31` — `AddEventHandler('onResourceStart', ...) PlayerData = QBCore.Functions.GetPlayerData()`.

## 3. Money

**R9. `Player.Functions.AddMoney(type, amount, reason?)` returns true on success, false for an unknown money type, and nil for a non-numeric or negative amount.**
- `amount` is passed through `tonumber`, so numeric strings and fractions are accepted. Floor the amount yourself.
- `type` is lowercased.
- `0` is accepted.
- For an offline player, AddMoney fires no events and does not save (see R7).
- Source: `qb-core/server/player.lua:188-190` — `amount = tonumber(amount)` / `if not amount or amount < 0 then return end` / `if not self.PlayerData.money[moneytype] then return false end`. `:192` — `if not self.Offline then`. `:206` — `return true`.

**R10. `Player.Functions.RemoveMoney(type, amount, reason?)` follows the same nil/false rules. Bank can go to −5000 by default, so check the bank balance before charging it.**
- It also returns false when a type listed in `DontAllowMinus` would drop below 0, or when any type would drop below `MinusLimit`.
- The defaults are `DontAllowMinus = { 'cash', 'crypto' }` and `MinusLimit = -5000`. So **bank may go negative down to −5000**, and `RemoveMoney('bank', x)` then returns **true**.
- Check `Player.PlayerData.money.bank >= price` first, as official code does.
- `if Player.Functions.RemoveMoney('cash', price, 'reason') then ... end` is safe for cash.
- Source: `qb-core/server/player.lua:215-217` — `for _, mtype in pairs(QBCore.Config.Money.DontAllowMinus) do if mtype == moneytype and (self.PlayerData.money[moneytype] - amount) < 0 then return false`. `:220` — `if self.PlayerData.money[moneytype] - amount < QBCore.Config.Money.MinusLimit then return false end`. `qb-core/config.lua:11` — `QBCore.Config.Money.DontAllowMinus = { 'cash', 'crypto' }`. `:12` — `QBCore.Config.Money.MinusLimit = -5000`.
- Official pre-checks: `qb-garbagejob/server.lua:6` — `return Player.PlayerData.money['bank'] >= Config.TruckPrice`. `qb-banking/server.lua:220-221` — `if accountBalance < withdrawAmount then return cb(...) end` / `Player.RemoveMoney('bank', withdrawAmount, 'bank withdrawal')`.

**R11. `SetMoney` and `GetMoney` have their own return rules. The money types are exactly `cash`, `bank` and `crypto`; there is no `black_money`.**
- `SetMoney(type, amount, reason?)` returns false for a nil or negative amount or an unknown type, and true otherwise.
- `GetMoney(type)` returns the balance, nil for an unknown type, or false when `type` is nil.
- Dirty money is the unique item `markedbills`, carrying `info = { worth = n }`.
- Source: `qb-core/server/player.lua:246` — `if not amount or amount < 0 then return false end`. `:267-268` — `if not moneytype then return false end` / `return self.PlayerData.money[moneytype:lower()]`. `qb-core/config.lua:10` — `QBCore.Config.Money.MoneyTypes = { cash = 500, bank = 5000, crypto = 0 }`. `qb-core/shared/items.lua:378` — `markedbills = { ... unique = true ...`. `qb-storerobbery/server.lua:45-48` — `local info = { worth = math.random(cashA, cashB) }` ... `exports['qb-inventory']:AddItem(src, 'markedbills', bags, false, info, ...)`.

## 4. Items (qb-inventory)

**R12. Change inventories only through the qb-inventory server exports. Both return true or false.**
- Calls: `exports['qb-inventory']:AddItem(source, item, amount, slot?, info?, reason?)` and `exports['qb-inventory']:RemoveItem(source, item, amount, slot?, reason?)`. Pass `false` for an unused slot or info, as official code does.
- AddItem returns false for an unknown item, a missing inventory, an exceeded weight limit, no free slot, or a hook that cancels the add. `amount` defaults to 1.
- RemoveItem returns false for an unknown item, when no slot holds the item or the given slot holds something else, when the slot has fewer than `amount`, or when a hook cancels.
- RemoveItem's `amount` is **required**. Passing nil raises a comparison error.
- **There is no client AddItem or RemoveItem.** The only client export is `HasItem`.
- Source: `qb-inventory/server/functions.lua:711` — `function AddItem(identifier, item, amount, slot, info, reason, isInternalMove)`. `:725` — `amount = tonumber(amount) or 1`. `:799` — `return true`. `:812` — `function RemoveItem(identifier, item, amount, slot, reason, isInternalMove)`. `:849` — `if inventoryItem.amount < amount then`. `qb-inventory/client/main.lua:97` — `exports('HasItem', HasItem)`. `qb-docs/qbcore-resources/qb-inventory.md:14` — "All exports listed are SERVER only unless specified".
- Official use: `qb-smallresources/server/consumables.lua:13` — `if not exports['qb-inventory']:RemoveItem(source, item.name, 1, item.slot, 'qb-smallresources:consumables:eat') then return end`.

**R13. Validate item amounts yourself: whole numbers above 0, below a server-side cap. Neither export rejects negatives, and RemoveItem works on a single slot.**
- **RemoveItem with a negative amount adds items.** AddItem with a negative amount takes them away.
- Use `math.floor` and a cap before calling either export. Contrast this with AddMoney and RemoveMoney, which ignore negatives.
- RemoveItem acts on **one slot**: the slot you pass, or the first slot holding the item. If the item is split across slots (unique items), removing more than that first stack fails.
- To remove across stacks, loop over `GetItemsByName` and remove per `item.slot`.
- Source: `qb-inventory/server/functions.lua:848-849` — `amount = tonumber(amount)` / `if inventoryItem.amount < amount then`. `:861` — `inventoryItem.amount = inventoryItem.amount - amount`. `:725-726` — the AddItem weight check `if totalWeight + (itemInfo.weight * amount) > inventoryWeight then`. `:776` — `currentItem.amount = currentItem.amount + amount`. `:825` — `slot = tonumber(slot) or GetFirstSlotByItem(inventory, item)`.

**R14. `HasItem` checks one stack at a time. Use the server export `GetItemCount` when you need a total.**
- Calls: server `exports['qb-inventory']:HasItem(source, items, amount?)`, client `exports['qb-inventory']:HasItem(items, amount?)`. `items` can be a name, a list of names, or a `{ name = amount }` map.
- The amount test runs against a single slot, not the total.
- `GetItemCount(source, nameOrNames)` sums every slot. It returns nil when the player is missing.
- `GetItemByName(source, name)` returns the first stack or nil. `GetItemsByName(source, name)` returns a list.
- `CanAddItem(source, item, amount)` returns `true`, or `false` plus `'weight'` or `'slots'`. Official code never reads a second return value from an `exports[...]` call (0 matches), so treat that reason as optional.
- `QBCore.Functions.HasItem(src, ...)` and `Player.Functions.HasItem(...)` only forward to the export. The core marks them deprecated, and they return nil when qb-inventory is missing.
- Source: `qb-inventory/server/functions.lua:496` — `if itemData and itemData.name == items and (not amount or (itemData and amount and itemData.amount >= amount)) then`. `:370` — `count = count + item.amount`. `:398` — `return false, 'weight'`. `:411` — `return false, 'slots'`. `qb-core/server/functions.lua:716` — `---Check if a player has an item [deprecated]`. `:722-723` — `if GetResourceState('qb-inventory') == 'missing' then return end` / `return exports['qb-inventory']:HasItem(source, items, amount)`.

**R15. Prefer the exports over `Player.Functions.AddItem` and its siblings. Those are not core methods; qb-inventory injects them per player.**
- Affected methods: `AddItem`, `RemoveItem`, `GetItemByName`, `GetItemsByName`, `GetItemBySlot`, `ClearInventory`, `SetInventory`.
- qb-inventory adds them with `AddPlayerMethod` on `QBCore:Server:PlayerLoaded` and on its own start. They exist only while qb-inventory runs.
- The injected handlers take no `self`, so never call them with `:`.
- Source: the core list at `qb-core/server/player.lua:8-14` has no item methods. `qb-inventory/server/main.lua:81-83` — `AddEventHandler('QBCore:Server:PlayerLoaded', function(Player) QBCore.Functions.AddPlayerMethod(Player.PlayerData.source, 'AddItem', function(item, amount, slot, info, reason) return AddItem(Player.PlayerData.source, item, amount, slot, info, reason)`. Also `:111-145`. `qb-core/server/player.lua:286-287` — `self[methodName] = handler` / `self.Functions[methodName] = handler`.

**R16. `QBCore.Functions.AddItem` and `QBCore.Functions.RemoveItem` edit the shared item definitions, not anyone's inventory. A new item must be defined before qb-inventory will accept it.**
- The same applies to `exports['qb-core']:AddItem` and `exports['qb-core']:RemoveItem`.
- `AddItem(itemName, defTable)` returns `true, 'success'`, or `false, 'invalid_item_name'` or `false, 'item_exists'`. `RemoveItem(itemName)` **deletes the item definition** server-wide. `AddItems(map)` and `UpdateItem(name, def)` also exist.
- A new item must be in `QBCore.Shared.Items` (`qb-core/shared/items.lua`, with its image in `qb-inventory/html/images/`) or registered at runtime. Otherwise qb-inventory refuses it.
- Definition shape: `{ name, label, weight, type = 'item'|'weapon', image, unique, useable, shouldClose, description }`.
- Source: `qb-core/server/exports.lua:111` — `local function AddItem(itemName, item)`. `:120` — `QBCore.Shared.Items[itemName] = item`. `:127` — `QBCore.Functions.AddItem = AddItem`. `:174` — `QBCore.Shared.Items[itemName] = nil`. `:181` — `QBCore.Functions.RemoveItem = RemoveItem`. `qb-core/shared/items.lua:235` — `water_bottle = { name = 'water_bottle', label = 'Bottle of Water', weight = 500, type = 'item', image = 'water_bottle.png', unique = false, useable = true, shouldClose = true, description = 'For all the thirsty out there' },`. `qb-inventory/server/functions.lua:712-715` — `local itemInfo = QBCore.Shared.Items[item:lower()]` / `if not itemInfo then print('AddItem: Invalid item') return false`.

**R17. Show the item popup yourself after a successful add or remove. AddItem and RemoveItem never fire it.**
- Server: `TriggerClientEvent('qb-inventory:client:ItemBox', source, QBCore.Shared.Items[name], 'add'|'remove'|'use', amount?)`.
- Client: `TriggerEvent('qb-inventory:client:ItemBox', itemDef, type, amount?)`.
- Pass the full shared item table, because the UI reads `.label` and `.image`. `amount` defaults to 1. Any type other than `'add'` or `'use'` shows "Removed".
- The legacy name `'inventory:client:ItemBox'` has no handler.
- Source: `qb-inventory/client/main.lua:155` — `RegisterNetEvent('qb-inventory:client:ItemBox', function(itemData, type, amount)`. `qb-inventory/html/app.js:788-791` — `this.notificationText = itemData.item.label; this.notificationImage = "images/" + itemData.item.image; this.notificationType = itemData.type === "add" ? "Received" : itemData.type === "use" ? "Used" : "Removed"; this.notificationAmount = itemData.amount || 1;`.
- Official use: `qb-inventory/server/commands.lua:36-38` — `if AddItem(id, itemData['name'], amount, false, info, 'give item command') then ... TriggerClientEvent('qb-inventory:client:ItemBox', id, itemData, 'add', amount)`. Dead legacy call: `qb-truckerjob/server/main.lua:59` — `TriggerClientEvent('inventory:client:ItemBox', ...)`. No handler exists anywhere in the corpus.

**R18. Usable items: register a server callback that receives `(source, item)`, and remove the item yourself.**
- Call: `QBCore.Functions.CreateUseableItem(name, function(source, item) ... end)`.
- `item` is the **server-side slot table** (`name`, `amount`, `info`, `slot`, `label`, ...).
- Using an item does **not** consume it. Remove it yourself and stop if that fails: `if not exports['qb-inventory']:RemoveItem(source, item.name, 1, item.slot, reason) then return end`.
- The registration is dropped when your resource stops.
- Do not call `QBCore.Functions.UseItem`. It passes its arguments to qb-inventory's `UseItem` in the wrong order.
- Source: `qb-core/server/functions.lua:491` — `function QBCore.Functions.CreateUseableItem(item, data)`. `:507-509` — `QBCore.UsableItems[item] = { func = rawFunc, resource = GetInvokingResource()`. `qb-core/server/events.lua:23-26` — cleanup on `onResourceStop`. `qb-inventory/server/functions.lua:226` — `function UseItem(itemName, source, item, ...)`. `:231` — `itemData.func(source, item, ...)`. `qb-inventory/server/main.lua:246` — `local itemData = GetItemBySlot(src, item.slot)`. `:306` — `UseItem(itemData.name, src, itemData)`. `qb-core/server/functions.lua:526` — `exports['qb-inventory']:UseItem(source, item)`, which has the wrong argument order.

**R19. Open stashes and shops with server exports. The old client stash events are gone.**
- Stash: `exports['qb-inventory']:OpenInventory(source, 'stash_id', { label = 'X', maxweight = 400000, slots = 50 })`.
  - The identifier must be a string.
  - The stash is created if it is missing.
  - It refuses while `Player(source).state.inv_busy` is set.
- `CreateInventory(id, data)` creates or updates a stash without opening it. Use it before you AddItem into a stash.
- Shop: `exports['qb-inventory']:CreateShop({ name, label, coords, slots, items = { { name = 'water_bottle', price = 2, amount = 50 } } })`, then `exports['qb-inventory']:OpenShop(source, name)`.
  - OpenShop requires the player to be within 5.0 of `coords`.
  - Purchases are priced server-side and paid in cash.
- The old `TriggerServerEvent('inventory:server:OpenInventory', 'stash', ...)` and `inventory:client:SetCurrentStash`: not found in the corpus.
- Source: `qb-inventory/server/functions.lua:629` — `function OpenInventory(source, identifier, data)`. `:676` — `function CreateInventory(identifier, data)`. `:608` — `if distance > 5.0 then return end`.
- Official use: `qb-shops/server/main.lua:165-172` (CreateShop then OpenShop). `qb-shops/config.lua:26` — `{ name = 'water_bottle',  price = 2,   amount = 50 },`. `qb-policejob/server/main.lua:117-124` (leo check, then `exports['qb-inventory']:OpenInventory(src, stashName)`).

## 5. Jobs and gangs

**R20. Read the salary from `job.grade.payment`. The runtime job shape is:**
- `PlayerData.job = { name, label, type, onduty, isboss, grade = { name, level, payment, isboss } }`.
- `type` is `'leo'`, `'ems'` or `'none'`. `grade.level` is a **number**.
- SetJob never sets `job.payment`. That field exists only in the unemployed default and in old database rows.
- Paychecks are paid automatically from the grade's payment.
- Source: `qb-core/server/player.lua:73` — `onduty = QBCore.Shared.Jobs[job].defaultDuty,`. `:86` — `self.PlayerData.job.grade.level = tonumber(gradeKey)`. `:87` — `self.PlayerData.job.grade.payment = jobGradeInfo.payment`. `:89` — `self.PlayerData.job.isboss = jobGradeInfo.isboss or false`. `qb-core/config.lua:46` — `payment = 10,` (default job only). `qb-core/server/functions.lua:417-419` — the paycheck reads `gradeData.payment` and falls back to `Player.PlayerData.job.payment`.

**R21. Grade keys in `QBCore.Shared.Jobs[job].grades` (and in Gangs) are strings; levels are compared as numbers.**
- Keys look like `'0'`, `'1'`. Look up a grade with `grades[tostring(level)]`. Compare levels as numbers (`job.grade.level >= 2`).
- Police has `type = 'leo'` and ambulance has `type = 'ems'`. The boss grade carries `isboss = true`.
- Source: `qb-core/shared/jobs.lua:16` — `type = 'leo',`. `:20` — `['0'] = { name = 'Recruit', payment = 50 },`. `:24` — `['4'] = { name = 'Chief', isboss = true, payment = 150 },`. `:29` — `type = 'ems',`. `qb-core/server/player.lua:82-83` — `local gradeKey = tostring(grade)` / `local jobGradeInfo = QBCore.Shared.Jobs[job].grades[gradeKey]`.
- Official comparison: `qb-policejob/server/commands.lua:15` — `if Player.PlayerData.job.type == 'leo' and Player.PlayerData.job.grade.level >= Config.LicenseRank then`.

**R22. Check the grade exists before calling `Player.Functions.SetJob(jobName, grade)`. SetJob returns true even when the grade is missing.**
- `jobName` must be a string; it is lowercased. `grade` can be a number or a string and defaults to `'0'`.
- SetJob returns false only when the **job** does not exist.
- A missing **grade** still returns **true** and leaves `grade = { name = 'No Grades', level = 0, payment = 30 }`.
- So check `QBCore.Shared.Jobs[job] and QBCore.Shared.Jobs[job].grades[tostring(grade)]` first.
- SetJob resets `onduty` to the job's `defaultDuty`.
- `SetGang(gang, grade)` behaves the same way, without a payment field.
- Source: `qb-core/server/player.lua:67-69` — `job = job:lower()` / `grade = grade or '0'` / `if not QBCore.Shared.Jobs[job] then return false end`. `:76-78` — `name = 'No Grades', level = 0, payment = 30,`. `:94` — `return true`. SetGang is at `:97-121`.
- Official calls: `qb-core/server/commands.lua:256` — `Player.Functions.SetJob(tostring(args[2]), tonumber(args[3]))`. `qb-management/server/sv_boss.lua:124` — `Employee.Functions.SetJob('unemployed', '0')`. Official misreading: `qb-management/server/sv_boss.lua:91,99` treats false as "Promotion grade does not exist."

**R23. To toggle duty from the client, send `TriggerServerEvent('QBCore:ToggleDuty')`. Only that event fires `QBCore:Client:SetDuty`.**
- `QBCore:ToggleDuty` flips duty, notifies the player, and fires `QBCore:Server:SetDuty(src, onduty)` (local) and `QBCore:Client:SetDuty(onduty)` (net).
- `Player.Functions.SetJobDuty(bool)` updates `job.onduty` and the job-update events, but **not** `QBCore:Client:SetDuty`.
- At login, duty resets to `defaultDuty`, because `ForceJobDefaultDutyAtLogin = true` by default.
- Source: `qb-core/server/player.lua:138` — `self.PlayerData.job.onduty = not not onDuty`. `qb-core/server/events.lua:177` — `RegisterNetEvent('QBCore:ToggleDuty', function()`. `:189-190` — `TriggerEvent('QBCore:Server:SetDuty', src, Player.PlayerData.job.onduty)` / `TriggerClientEvent('QBCore:Client:SetDuty', src, Player.PlayerData.job.onduty)`. `qb-core/shared/jobs.lua:1` — `QBCore.Shared.ForceJobDefaultDutyAtLogin = true`.
- Official use: `qb-policejob/client/job.lua:468` — `TriggerServerEvent('QBCore:ToggleDuty')`. `qb-policejob/client/main.lua:107` — `RegisterNetEvent('QBCore:Client:SetDuty', function(newDuty)`.

**R24. Do boss, job and gang checks on the server, from `Player.PlayerData`.**
- Checks: `job.isboss`, `gang.isboss`, `job.grade.level >= n`, `job.type == 'leo'`, `job.onduty`.
- Gang shape: `{ name, label, isboss, grade = { name, level, isboss } }`. `name` defaults to `'none'`.
- Source: `qb-management/server/sv_boss.lua:22` — `if not Player.PlayerData.job.isboss then`. `qb-management/server/sv_gang.lua:8` — `if not Player.PlayerData.gang.isboss then`. `qb-core/config.lua:56` — `name = 'none',`. `qb-core/shared/gangs.lua:9` — `['3'] = { name = 'Boss', isboss = true },`. `qb-policejob/server/main.lua:121` — `if Player.PlayerData.job.type ~= 'leo' then return end`.

## 6. Callbacks

**R25. Callback pair: register on the server, trigger from the client. Call `cb` on every server path, and validate every argument.**
- Server: `QBCore.Functions.CreateCallback(name, function(source, cb, ...) cb(result) end)`.
- Client: `QBCore.Functions.TriggerCallback(name, function(result, ...) end, ...args)`.
- **Call `cb` on every code path.** The client resolves only when the reply event arrives.
- Any client can invoke any callback with any arguments, so validate them.
- Source: `qb-core/server/functions.lua:482-483` — `function QBCore.Functions.CreateCallback(name, cb) QBCore.ServerCallbacks[name] = cb`. `qb-core/server/events.lua:147-148` — `QBCore.ServerCallbacks[name](src, function(...) TriggerClientEvent('QBCore:Client:TriggerCallback', src, name, ...)`. `qb-core/client/events.lua:218` — `QBCore.ServerCallbacks[name].promise:resolve(...)`. Official code has 153 CreateCallback calls and 191 callback-form TriggerCallback calls.

**R26. An await form of TriggerCallback exists, but no official resource uses it. Prefer the callback form.**
- Await: `local result = QBCore.Functions.TriggerCallback(name, ...args)`, with no function as the second argument. It must run in a thread and returns one value (`promise.value`), so return a table if you need several.
- Pending calls are keyed by **name only**. Two concurrent calls to the same name overwrite each other.
- Client-side callbacks: `QBCore.Functions.CreateClientCallback(name, function(cb, ...) end)` on the client, and `QBCore.Functions.TriggerClientCallback(name, source, function(...) end, ...)` on the server (omit the function to await).
- No `lib.callback` / ox_lib anywhere.
- Source: `qb-core/client/functions.lua:14` — `if QBCore.Shared.IsFunction(args[1]) then`. `:19` — `QBCore.ServerCallbacks[name] = {`. `:26-28` — `if cb == nil then Citizen.Await(QBCore.ServerCallbacks[name].promise) return QBCore.ServerCallbacks[name].promise.value`. `:6-7` — CreateClientCallback. `qb-core/server/functions.lua:454` — `function QBCore.Functions.TriggerClientCallback(name, source, ...)`.
- Official use: `qb-inventory/server/commands.lua:120` and `qb-inventory/client/vehicles.lua:33` — `QBCore.Functions.CreateClientCallback('qb-inventory:client:vehicleCheck', function(cb)`.

## 7. Notifications

**R27. Use the core notify; valid types are `success`, `primary`, `warning`, `error`, `police` and `ambulance`.**
- Client: `QBCore.Functions.Notify(text, type?, lengthMs?)`. `text` can be `{ text = '...', caption = '...' }`. Type defaults to `'primary'` and length to `5000`.
- Any other type, such as `'info'`, renders as primary.
- Server, any of: `TriggerClientEvent('QBCore:Notify', src, text, type, length)`, `QBCore.Functions.Notify(src, text, type, length)`, or `Player.Functions.Notify(text, type, length)`.
- A 4th `icon` argument is accepted in Lua but ignored by the UI.
- The text is inserted as HTML, so do not echo raw player input into it.
- Source: `qb-core/client/functions.lua:172` — `function QBCore.Functions.Notify(text, texttype, length, icon)`. `:175-176` — `type = texttype or 'primary',` / `length = length or 5000,`. `qb-core/config.lua:133-157` — VariantDefinitions for success, primary, warning, error, police and ambulance. `qb-core/html/js/app.js:30` — `return NOTIFY_CONFIG.VariantDefinitions[variant] ?? NOTIFY_CONFIG.VariantDefinitions["primary"];`. `:86` — `const { text: message, type, length: duration = 5000, caption } = data;` (no icon). `:98` — `${message}` inside innerHTML. `qb-core/client/events.lua:196` — `RegisterNetEvent('QBCore:Notify', function(text, type, length, icon)`. `qb-core/server/functions.lua:731-732`. `qb-core/server/player.lua:125`.

## 8. Commands

**R28. Register commands server-side with `QBCore.Commands.Add`; the permission argument decides who may run them.**
- Call: `QBCore.Commands.Add(name, help, arguments, argsrequired, function(source, args, rawCommand) end, permission?, ...extraPerms)`.
- `arguments` looks like `{ { name = 'id', help = 'Player ID' } }`.
- With no permission, or `'user'`, anyone can run it, including the console. The console source is 0, and `GetPlayer(0)` is nil.
- Any other permission registers a restricted command and runs `add_ace qbcore.<perm> command.<name> allow`. Default groups are `god`, `admin` and `mod`.
- `'god'` gets no ace; gods rely on `add_ace qbcore.god command allow` in server.cfg.
- With `argsrequired` set and too few args, the player gets a chat error and the callback never runs.
- Source: `qb-core/server/commands.lua:18` — `function QBCore.Commands.Add(name, help, arguments, argsrequired, callback, permission, ...)`. `:20-21` — `if not permission then permission = 'user' end` / `if permission == 'user' then restricted = false end`. `:24` — `if argsrequired and #args < #arguments then`. `:35` — `callback(source, args, rawCommand)`. `:52` — `ExecuteCommand(('add_ace qbcore.%s command.%s allow'):format(permission, name))`. `:3-6` — IgnoreList `['god'] = true`, `['user'] = true`. `qb-core/config.lua:117` — `QBCore.Config.Server.Permissions = { 'god', 'admin', 'mod' }`. `qb-docs/guides/setting-permissions.md:32-37`.

**R29. Inside handlers, check permissions with `QBCore.Functions.HasPermission`. Check job-restricted commands inside the callback.**
- Call: `QBCore.Functions.HasPermission(src, 'admin')` or `HasPermission(src, { 'god', 'admin' })`. Returns a boolean.
- It checks the ace literally named `'admin'`, which qb-core grants to group `qbcore.admin`.
- For a job-restricted command, check the job and grade inside the callback (R21 example).
- Source: `qb-core/server/functions.lua:611-612` — `if type(permission) == 'string' then if IsPlayerAceAllowed(source, permission) then return true end`. `qb-core/server/commands.lua:12` — `ExecuteCommand(('add_ace qbcore.%s %s allow'):format(permission, permission))`. `qb-adminmenu/server/server.lua:53` — `cb(QBCore.Functions.HasPermission(src, 'admin') or IsPlayerAceAllowed(src, 'command'))`.

## 9. Lifecycle and update events

| Event | Side, how it is fired | Register with | Payload | Source |
|---|---|---|---|---|
| `QBCore:Client:OnPlayerLoaded` | client, net from server | `RegisterNetEvent` | none | `qb-core/server/events.lua:196` |
| `QBCore:Client:OnPlayerUnload` | client, net (Logout only; not sent on disconnect) | `RegisterNetEvent` | none | `qb-core/server/player.lua:350` |
| `QBCore:Client:OnPlayerUpdated` | client, net | `RegisterNetEvent` | `key, val` (`'all'` or a PlayerData field) | `qb-core/server/player.lua:58,62` |
| `QBCore:Player:SetPlayerData` | client-local, **only for `'all'`**; server-local, only on a full `UpdateClient()` | `AddEventHandler` | `PlayerData` | `qb-core/client/events.lua:186`, `qb-core/server/player.lua:60` |
| `QBCore:Client:OnJobUpdate` / `QBCore:Client:OnGangUpdate` | client-**local** `TriggerEvent` | either | `job` / `gang` | `qb-core/client/events.lua:187-192` |
| `QBCore:Client:SetDuty` | client, net, **only from `QBCore:ToggleDuty`** | `RegisterNetEvent` | `onduty` | `qb-core/server/events.lua:190` |
| `QBCore:Client:OnMoneyChange` | client, net | `RegisterNetEvent` | `type, amount, 'add'|'remove'|'set', reason` (`'set'`: the new balance) | `qb-core/server/player.lua:203,236,260` |
| `QBCore:Server:PlayerLoaded` | server-local | `AddEventHandler` | Player object (a copy) | `qb-core/server/player.lua:458` |
| `QBCore:Server:OnPlayerUnload` | server-local (Logout and drop) | `AddEventHandler` | `src` | `qb-core/server/player.lua:351`, `qb-core/server/events.lua:17` |
| `QBCore:Server:PlayerDropped` | server-local | `AddEventHandler` | `src` | `qb-core/server/events.lua:16` |
| `QBCore:Server:OnPlayerUpdated` | server-local | `AddEventHandler` | `src, key, val` | `qb-core/server/player.lua:57,61` |
| `QBCore:Server:OnJobUpdate` / `QBCore:Server:OnGangUpdate` | server-local (re-fired from OnPlayerUpdated) | `AddEventHandler` | `src, job` / `src, gang` | `qb-core/server/events.lua:200-208` |
| `QBCore:Server:OnMoneyChange` | server-local | `AddEventHandler` | `src, type, amount, op, reason` | `qb-core/server/player.lua:204,237,261` |
| `QBCore:Server:SetDuty` | server-local, only from ToggleDuty | `AddEventHandler` | `src, onduty` | `qb-core/server/events.lua:189` |
| `QBCore:Server:OnPlayerLoaded` | **client → server net event** | (qb-core handles it) | none | `qb-core/server/events.lua:193-196` |

**R30. Initialise client state on `QBCore:Client:OnPlayerLoaded`, fetching `GetPlayerData()` inside it. Clean up on `QBCore:Client:OnPlayerUnload`.**
- Pattern: `RegisterNetEvent('QBCore:Client:OnPlayerLoaded', function() PlayerData = QBCore.Functions.GetPlayerData() end)`.
- The event carries no payload, and it can fire more than once (R33), so keep the handler idempotent.
- `QBCore:Client:OnPlayerUnload` is sent on logout (to character select), not when the player disconnects.
- Source: `qb-core/server/events.lua:196` — `TriggerClientEvent('QBCore:Client:OnPlayerLoaded', src)`. `qb-core/server/player.lua:350` — `TriggerClientEvent('QBCore:Client:OnPlayerUnload', source)`. `qb-core/server/events.lua:10-20` — playerDropped sends nothing to the client.

**R31. Track live changes with `RegisterNetEvent('QBCore:Client:OnPlayerUpdated', function(key, val) ... end)`.**
- `key` is `'all'` (val is the full PlayerData) or one field: `'money'`, `'job'`, `'gang'`, `'metadata'`, `'items'` and so on.
- `QBCore:Player:SetPlayerData` now fires only for `'all'` (login or a full sync). **Do not rely on it for money, metadata or item changes.**
- `QBCore:Client:OnJobUpdate(job)` and `QBCore:Client:OnGangUpdate(gang)` are local events fired from that handler. Both `AddEventHandler` and `RegisterNetEvent` receive them.
- Source: `qb-core/client/events.lua:183-192` — `if key == 'all' then QBCore.PlayerData = val TriggerEvent('QBCore:Player:SetPlayerData', val) ...` / `elseif QBCore.PlayerData and key then QBCore.PlayerData[key] = val if key == 'job' then TriggerEvent('QBCore:Client:OnJobUpdate', val) end`.
- Official listeners: there are 24 `QBCore:Client:OnPlayerUpdated` handlers outside qb-core, and only `qb-radio/client.lua:149` still listens to SetPlayerData. Example: `qb-policejob/client/main.lua:111`.

**R32. Register server-local QBCore events with `AddEventHandler`, never `RegisterNetEvent`, which would let clients fire them. For per-player server setup, use `AddEventHandler('QBCore:Server:PlayerLoaded', function(Player) local src = Player.PlayerData.source ... end)`.**
- `QBCore:Server:OnPlayerUnload(src)` fires **before** the player is removed, so `GetPlayer(src)` still works inside it as long as you have not yielded.
- Runtime note: the Player passed to `PlayerLoaded` is a copy made when the event fired. Methods that other handlers inject during that same event (qb-inventory's AddItem) are not on it. Use the exports.
- Source: `qb-core/server/player.lua:458` — `TriggerEvent('QBCore:Server:PlayerLoaded', player)`. `qb-core/server/events.lua:17` — `TriggerEvent('QBCore:Server:OnPlayerUnload', src)` runs before `:20` — `QBCore.Players[src] = nil`.
- Official use: `qb-multicharacter/server.lua:76` — `AddEventHandler('QBCore:Server:PlayerLoaded', function(Player)`. `qb-inventory/server/main.lua:81`.

**R33. For server-side login logic, use `QBCore:Server:PlayerLoaded` (R32), not `QBCore:Server:OnPlayerLoaded`.**
- `QBCore:Server:OnPlayerLoaded` is a client-to-server net event that qb-multicharacter and qb-spawn send after spawning.
- qb-core's only reaction is to send `QBCore:Client:OnPlayerLoaded` back. Any loaded client can send it again at any time.
- Source: `qb-core/server/events.lua:193-196` — `RegisterNetEvent('QBCore:Server:OnPlayerLoaded', function() ... if not QBCore.Players[src] then return end TriggerClientEvent('QBCore:Client:OnPlayerLoaded', src)`. `qb-multicharacter/client.lua:104` — `TriggerServerEvent('QBCore:Server:OnPlayerLoaded')`.

## 10. Metadata, HUD, state bags

**R34. `Player.Functions.SetMetaData(key, value)` and `GetMetaData(key)` need a string key. To change a nested table, read it, edit it, and write the whole table back.**
- A non-string key is ignored. SetMetaData clamps hunger and thirst to 0–100 and pushes the whole metadata table to the client.
- Nested tables include `licences`, `rep` and `criminalrecord`.
- Default keys: `hunger` 100, `thirst` 100, `stress` 0, `isdead`, `inlaststand`, `ishandcuffed`, `armor`, `injail`, `tracker`, `licences = { driver, business, weapon }`, `rep = {}`, `callsign`, `jailitems`, `inside`, `phonedata`.
- Source: `qb-core/server/player.lua:151-153` — `if not meta or type(meta) ~= 'string' then return end` / `if meta == 'hunger' or meta == 'thirst' then val = math.min(100, math.max(0, val))`. `:156` — `self:UpdateClient('metadata', self.PlayerData.metadata)`. `:161` — `return self.PlayerData.metadata[meta]`. `qb-core/config.lua:64-103`.
- Official nested write: `qb-policejob/server/commands.lua:19` — `local licenseTable = SearchedPlayer.PlayerData.metadata['licences']`. `:25` — `SearchedPlayer.Functions.SetMetaData('licences', licenseTable)`.

**R35. After changing hunger, thirst or stress, also push the matching qb-hud event, because qb-hud does not watch metadata.**
- Hunger and thirst: `TriggerClientEvent('hud:client:UpdateNeeds', src, hunger, thirst)`.
- Stress: `TriggerClientEvent('hud:client:UpdateStress', src, stress)`.
- Clients adjust stress through `hud:server:GainStress(amount)` and `hud:server:RelieveStress(amount)`. RelieveStress accepts only a number from 1 to 100.
- Source: `qb-hud/client.lua:558` — `RegisterNetEvent('hud:client:UpdateNeeds', function(newHunger, newThirst)`. `:563` — `RegisterNetEvent('hud:client:UpdateStress', function(newStress)`. `qb-core/server/events.lua:173` — `TriggerClientEvent('hud:client:UpdateNeeds', src, newHunger, newThirst)`. `qb-hud/server.lua:40-41` — `Player.SetMetaData('stress', newStress)` / `TriggerClientEvent('hud:client:UpdateStress', src, newStress)`. `:48,50` — `if type(amount) ~= 'number' then return end` / `if amount <= 0 or amount > 100 then return end`.

**R36. `isdead`, `inlaststand` and `ishandcuffed` are metadata, not state bags. Read them from PlayerData, and treat them as client-reported.**
- Read: `Player.PlayerData.metadata.isdead` on the server, `QBCore.Functions.GetPlayerData().metadata.isdead` on the client.
- Official resources set them from client-sent events: `hospital:server:SetDeathStatus`, `hospital:server:SetLaststandStatus` and `police:server:SetHandcuffStatus`.
- State bags used officially:
  - `LocalPlayer.state.isLoggedIn` is client-only and not replicated.
  - `Player(src).state.inv_busy` is set by qb-inventory.
  - `Player(src).state.instance` is set by `SetPlayerBucket`.
- Source: `qb-ambulancejob/server/main.lua:129-133` — `RegisterNetEvent('hospital:server:SetDeathStatus', function(isDead) ... Player.SetMetaData('isdead', isDead)`. `qb-policejob/server/main.lua:177-181` — `Player.SetMetaData('ishandcuffed', isHandcuffed)`. `qb-core/client/events.lua:3` — `LocalPlayer.state:set('isLoggedIn', true, false)`. `qb-inventory/server/functions.lua:515` — `Player(source).state.inv_busy = false`. `qb-core/server/functions.lua:274` — `Player(source).state:set('instance', bucket, true)`.

## 11. Vehicles

**R37. Spawn vehicles through the server callback `QBCore:Server:SpawnVehicle`, which 16 official resources use; the server helpers and the client spawner are alternatives.**
- Pattern: `QBCore.Functions.TriggerCallback('QBCore:Server:SpawnVehicle', function(netId) local veh = NetToVeh(netId) ... end, model, vector4(...), warp)`.
- The callback answers **nil** when the vehicle does not exist.
- Server helpers each return an entity handle and take the heading from `coords.w`:
  - `QBCore.Functions.SpawnVehicle(src, model, coords?, warp?)` uses the CreateVehicle RPC, so the player must be near.
  - `QBCore.Functions.CreateVehicle(src, model, vehtype, coords?, warp?)` uses CreateVehicleServerSetter. `vehtype` is a value such as `'automobile'`.
  - `QBCore.Functions.CreateAutomobile(src, model, coords?, warp?)`.
- Client: `QBCore.Functions.SpawnVehicle(model, function(veh) end, coords, isnetworked?, teleportInto?)` returns nothing; the vehicle arrives in the callback. If the model is not in the game files it returns silently and **never calls the callback**.
- Source: `qb-core/server/events.lua:275-277` — `QBCore.Functions.CreateCallback('QBCore:Server:SpawnVehicle', function(source, cb, model, coords, warp)` ... `cb(DoesEntityExist(veh) and NetworkGetNetworkIdFromEntity(veh) or nil)`. `qb-core/server/functions.lua:331` — SpawnVehicle. `:393` — CreateVehicle. `:398` — `CreateVehicleServerSetter(model, vehtype, coords, heading)`. `:367` — CreateAutomobile. `qb-core/client/functions.lua:379` — `function QBCore.Functions.SpawnVehicle(model, cb, coords, isnetworked, teleportInto)`. `:382` — `if not IsModelInCdimage(model) then return end`. `:399` — `if cb then cb(veh) end`.
- Official use: `qb-busjob/client/main.lua:180-186`.

**R38. Plates and keys: trim plates the same way on both sides. Grant keys with the server export or the legacy client event, and note that AcquireVehicleKeys now takes a network id.**
- Plates:
  - Client: `QBCore.Functions.GetPlate(veh)` returns the trimmed plate, or nil for `0`.
  - Server: there is no GetPlate (not found). Use `QBCore.Shared.Trim(GetVehicleNumberPlateText(veh))`.
- Keys:
  - Server: `exports['qb-vehiclekeys']:GiveKeys(src, plate)`, `RemoveKeys(src, plate)` and `HasKeys(src, plate)`. Client: `exports['qb-vehiclekeys']:HasKeys(plate)`.
  - Every one of the 23 official call sites uses the client `TriggerEvent('vehiclekeys:client:SetOwner', QBCore.Functions.GetPlate(veh))`.
  - SetOwner is marked "Backwards Compatibility ONLY". It finds the vehicle by plate and requests keys by its network id, and the server then requires the player to be within 7.5 m.
  - `qb-vehiclekeys:server:AcquireVehicleKeys` takes a **network id**, not a plate.
- Source: `qb-core/client/functions.lua:407-409` — `if vehicle == 0 then return end` / `return QBCore.Shared.Trim(GetVehicleNumberPlateText(vehicle))`. `qb-core/shared/functions.lua:37` — `function QBCore.Shared.Trim(value)`. `qb-vehiclekeys/client.lua:295-296` — `-- Backwards Compatibility ONLY -- Remove at some point --` / `RegisterNetEvent('vehiclekeys:client:SetOwner', function(plate)`. `qb-vehiclekeys/server.lua:43-44` — `if type(vehicleNetId) ~= 'number' then print('AcquireVehicleKeys: expected a vehicle network id. Server side grants should use the GiveKeys export.')`. `:50` — `> 7.5 then return end`. `:106` — `function GiveKeys(id, plate)`. Exports at `:130`, `:148` and `:166`. `qb-vehiclekeys/client.lua:407-411` — client HasKeys export.

**R39. Set fuel through `exports['LegacyFuel']:SetFuel(veh, 100.0)` (client), or make the fuel resource configurable as official resources do.**
- Official config: `Config.FuelResource = 'LegacyFuel'`, with the comment that any resource exposing `GetFuel()` and `SetFuel()` works.
- LegacyFuel is **not in the corpus**, so this signature comes from call sites only. The qb-fuel docs page says only that it is a work in progress meant to replace LegacyFuel.
- Source: `qb-busjob/client/main.lua:183` — `exports['LegacyFuel']:SetFuel(veh, 100.0)`. `qb-policejob/config.lua:9` — `Config.FuelResource = 'LegacyFuel' -- supports any that has a GetFuel() and SetFuel() export`. `qb-smallresources/client/cruise.lua:39-40` — `GetResourceState('LegacyFuel') == 'started'` / `exports['LegacyFuel']:GetFuel(veh)`. `qb-docs/qbcore-resources/qb-fuel.md:10`.

## 12. Society and boss money

**R40. Society, job and gang money lives in qb-banking. qb-management no longer exports any money functions.**
- Exports: `exports['qb-banking']:AddMoney(account, amount, reason?)`, `RemoveMoney(account, amount, reason?)`, `GetAccountBalance(account)` (a number, 0 if the account is missing), `GetAccount(account)` (a row or nil), `CreateJobAccount(name, balance)`, `CreateGangAccount(name, balance)`.
- Gang aliases: `AddGangMoney`, `RemoveGangMoney`, `GetGangAccount`.
- The account name is the job or gang name.
- AddMoney and RemoveMoney return the DB update result, an affected-row count (**0 is truthy**), or false when the account is not loaded.
- **RemoveMoney checks neither the balance nor the sign.** Before calling it, check that `amount > 0` and `GetAccountBalance(job) >= amount`.
- qb-banking creates a job account for every `Shared.Jobs` key when it starts. Gang accounts, and jobs added later, need `CreateGangAccount` or `CreateJobAccount`.
- qb-management's only exports are client menu hooks: `AddBossMenuItem`, `RemoveBossMenuItem`, `AddGangMenuItem`, `RemoveGangMenuItem`.
- The comment in qb-core's config saying society paychecks "require qb-management" is stale; the code calls qb-banking.
- Source: `qb-banking/server.lua:103` — `if Accounts[accountName] then`. `:109-110` — `local updateSuccess = MySQL.update.await('UPDATE bank_accounts SET account_balance = account_balance + ? WHERE account_name = ?', { amount, accountName })` / `return updateSuccess`. `:112` — `return false`. `:127` — `accountToUpdate.account_balance = accountToUpdate.account_balance - amount`. `:150` — `return account and account.account_balance or 0`. `:470-472` — `for job in pairs(QBCore.Shared.Jobs) do if Accounts[job] == nil then CreateJobAccount(job, 0)`. `qb-management/client/cl_boss.lua:20,26` and `qb-management/client/cl_gang.lua:46,52` (its only exports). `qb-core/config.lua:14` (the stale comment). `qb-core/server/functions.lua:422` — `exports['qb-banking']:GetAccountBalance(Player.PlayerData.job.name)`.
- Official use: `qb-policejob/server/interactions.lua:124` — `exports['qb-banking']:AddMoney('police', price, 'Fine paid')`.

## 13. Interaction: qb-target, qb-menu, qb-input, PolyZone

**R41. Register qb-target zones, models and entities on the client. Give every option a unique label, and repeat any `job` or `item` check on the server.**
- Calls:
  - `exports['qb-target']:AddBoxZone(name, center, length, width, { name, heading, debugPoly, minZ, maxZ }, { options = {...}, distance = 2.5 })`.
  - `AddCircleZone(name, center, radius, zoneOpts, targetOpts)`.
  - `AddTargetModel(models, { options = {...}, distance = 2.5 })`.
  - `AddTargetEntity(entities, { options, distance })`.
  - `RemoveZone(name)` and `RemoveTargetModel(models, labels)`.
- Option shape: `{ type = 'client'|'server'|'command'|'qbcommand', event = '...', icon = 'fas fa-...', label = '...', action = function(entity) end, canInteract = function(entity, distance, data) return true end, job = 'police' or { police = 2 }, jobType = 'leo', gang = ..., item = 'name', citizenid = ... }`.
- `action` takes priority over `event`. An event receives the option table, including `entity` and `coords`. Type `'server'` sends `TriggerServerEvent(event, data)` with client-supplied data.
- Options are stored by label, so a duplicate label on the same model or entity overwrites the earlier option.
- The `job`, `item` and `gang` filters are client-side UX only, so check them again on the server.
- Source: `qb-target/registration.lua:12` — `tbl[v.label] = v`. `:18` — `function AddCircleZone(name, center, radius, options, targetoptions)`. `:29` — `function AddBoxZone(name, center, length, width, options, targetoptions)`. `:133` — `function AddTargetEntity(entities, parameters)`. `:186` — `function AddTargetModel(models, parameters)`. `qb-target/client.lua:50` — `if data.job and not JobCheck(data.job) then return false end`. `:56` (item). `:58` (canInteract). `:214-215` — `sendData[slot] = data` / `sendData[slot].entity = entity`. `:505-511` — `if data.action then data.action(data.entity) elseif data.event then ... elseif data.type == 'server' then TriggerServerEvent(data.event, data)`. `:643` — `if job and PlayerData.job.grade.level >= job then return true end`.
- Official use: `qb-banking/client.lua:150-172`. Docs: `qb-docs/qbcore-resources/qb-target.md:94-162`.

**R42. qb-menu opens a list of items that trigger events or functions. qb-input yields until the player submits and returns string values, so convert numbers with `tonumber`.**
- qb-menu: `exports['qb-menu']:openMenu(items, sort?, skipFirst?)`, `closeMenu()`, `showHeader(items)`.
  - Item: `{ header, txt, icon, isMenuHeader = true, disabled, hidden, params = { event, args, isServer, isCommand, isQBCommand, isAction } }`, or an item with `action = function() end`.
  - With `isServer`, it sends `TriggerServerEvent(event, args)`.
- qb-input: `local data = exports['qb-input']:ShowInput({ header, submitText, inputs = { { text, name, type = 'text'|'password'|'number'|'radio'|'select'|'checkbox'|'color', isRequired, default, options = { { value, text } } } } })`.
  - It yields, then returns a table keyed by input `name`, or nil if the menu was closed.
  - Every value is a **string**, including number fields.
- Source: `qb-menu/client.lua:17` — `local function openMenu(data, sort, skipFirst)`. `:76-77` — `if data.action ~= nil then data.action()`. `:82-84` — `if data.params.event then if data.params.isServer then TriggerServerEvent(data.params.event, data.params.args)`. `:121-123` — the exports. `qb-input/client.lua:39` — `local function ShowInput(data)`. `:52` — `return Citizen.Await(properties)`. `:34` — `properties:resolve(nil)` on close. `qb-input/html/script.js:51` — `formInputs[$(event.target).attr("name")] = $(event.target).val();`.
- Official use: `qb-management/client/cl_boss.lua:51-104`.

**R43. PolyZone, text prompts and progress bars.**
- PolyZone is **not in the corpus**; this usage comes from official call sites. Import it in the manifest (R3), then create a zone with `local zone = BoxZone:Create(vector3(x, y, z), length, width, { name = 'id', heading = 0, debugPoly = false, minZ = z - 1, maxZ = z + 1 })` and react with `zone:onPlayerInOut(function(isPointInside) end)`.
- Text prompt: `exports['qb-core']:DrawText(text, 'left')`, `exports['qb-core']:HideText()`, `exports['qb-core']:KeyPressed()`.
- Progress bar: `QBCore.Functions.Progressbar(name, label, durationMs, useWhileDead, canCancel, { disableMovement, disableCarMovement, disableMouse, disableCombat }, anim, prop, propTwo, onFinish, onCancel)`. It **errors** unless the `progressbar` resource is started.
- Source: `qb-drugs/fxmanifest.lua:16-18`. `qb-drugs/client/deliveries.lua:430` — `drugDeliveryZone = BoxZone:Create(vector3(...), 1.5, 1.5, {`. `:437` — `drugDeliveryZone:onPlayerInOut(function(isPointInside)`. `:440` — `exports['qb-core']:DrawText(..., 'left')`. `qb-core/client/drawtext.lua:57-60` — `exports('DrawText', drawText)` … `exports('KeyPressed', keyPressed)`. `qb-core/client/functions.lua:193-194` — `function QBCore.Functions.Progressbar(...)` / `if GetResourceState('progressbar') ~= 'started' then error(...) end`. Example call: `qb-smallresources/client/consumables.lua:147-161`.

## 14. Database

**R44. oxmysql: import `'@oxmysql/lib/MySQL.lua'` and always use parameterised queries.**
- Placeholders: `?` with a values array, or `:name` with a keyed table.
- Forms used by official code, with counts and what the callers treat each one as returning:

  | Form | Uses | Treated as returning |
  |---|---|---|
  | `MySQL.query.await` | 90 | an array of rows |
  | `MySQL.update` (async) | 52 | — |
  | `MySQL.insert` (async) | 50 | — |
  | `MySQL.query(sql, params, cb)` | 29 | rows, via the callback |
  | `MySQL.scalar.await` | 12 | one value |
  | `MySQL.insert.await` | 6 | the insert id |
  | `MySQL.update.await` | 5 | the affected-row count |
  | `MySQL.prepare.await` | 5 | one value for a single-column row, otherwise a row |
  | `MySQL.single.await` | 4 | one row or nil |
  | `MySQL.transaction` | 2 | — |

- `.await` yields, so call it only inside a handler or thread.
- `MySQL.Async.*` and `MySQL.Sync.*` (the old mysql-async API) appear in only 4 official calls. Do not use them.
- oxmysql is not in the corpus; the return types above come from how official code uses the results.
- Source: `qb-core/fxmanifest.lua:31` — `'@oxmysql/lib/MySQL.lua',`. `qb-core/server/functions.lua:661-662` — `local result = MySQL.single.await('SELECT id, reason, expire FROM bans WHERE license = ?', { plicense })` / `if not result then return false end`. `qb-core/server/player.lua:552` (scalar.await). `:559` (transaction). `:493` (named `:citizenid` parameters). `qb-banking/server.lua:41` (insert.await). `:109` (update.await). `:464` (query.await). `qb-inventory/server/main.lua:18` (query with a callback). `qb-inventory/server/functions.lua:82-85` (prepare.await returns a column value).
- Never concatenate client input into SQL, as `qb-management/server/sv_boss.lua:29` does: `"... WHERE `job` LIKE '%" .. jobname .. "%'"`.

## 15. Security

**R45. Patterns to copy from official handlers.**
1. Measure distance from the **server** ped position: `#(GetEntityCoords(GetPlayerPed(src)) - coords)`.
2. Read job, grade and duty from `Player.PlayerData.job`.
3. Look up prices in server config or registered shop data, never in event arguments.
4. Charge or remove first, and reward only when that call returned true.
5. Make every amount a positive whole number below a cap (`tonumber`, `math.floor`).
- Source: `qb-inventory/server/main.lua:413` — `if amount < 0 then cb(false) return end`. `:430` — `if #(playerCoords - shopCoords) > 10 then`. `:453-454` — `local price = shopInfo.items[itemInfo.slot].price * amount` / `if Player.PlayerData.money.cash >= price then`. `qb-policejob/server/interactions.lua:160` — `if #(playerCoords - targetCoords) > 2.5 then return DropPlayer(src, 'Attempted exploit abuse') end`. `:164` — `if Player.PlayerData.job.type ~= 'leo' then return end`. `qb-banking/server.lua:503-507` (givecash: `tonumber`, `amount <= 0`, distance, balance). `qb-smallresources/server/consumables.lua:13` (remove before effect).

**R46. Anti-patterns in official code; do not copy them.**
- Client-chosen sale price. `qb-pawnshop/server.lua:20` — `function(itemName, itemAmount, itemPrice)`. `:23` — `local totalPrice = (tonumber(itemAmount) * itemPrice)`.
- Client-sent price paid out, with RemoveItem's result ignored. `qb-drugs/server/cornerselling.lua:39`, `:48-49` — `exports['qb-inventory']:RemoveItem(...)` / `Player.AddMoney('cash', price, ...)`.
- Payout multiplied by a client-sent count. `qb-shops/server/main.lua:98`, `:109-110` — `local payment = Config.DeliveryPrice * completedDrops`.
- Distance checked against client-sent coordinates. `qb-garbagejob/server.lua:56,61` — `local distance = #(currLocation - currStopCoords)`.
- Society withdraw with no `> 0` check and an inverted access test (any job's boss, or any employee, passes). `qb-banking/server.lua:216` — `local withdrawAmount = tonumber(data.amount)`. `:229` — `job.name ~= accountName and not job.isboss`. A negative withdraw raises the society balance.
- Client-set hunger and thirst. `qb-smallresources/server/consumables.lua:214-218`.
- Any client can spawn any model at any coordinates through the core callback. `qb-core/server/events.lua:275-277`.

## 16. Deprecated, removed and renamed (habits from 2021–2023 code that now break)

**R47. Replacements for APIs that are gone or broken.**
- `TriggerEvent('QBCore:GetObject', ...)`: removed (not found). Use `exports['qb-core']:GetCoreObject()` (R1).
- Item methods moved off the core Player (R15). `QBCore.Functions.AddItem` and `QBCore.Functions.RemoveItem` now edit the item registry (R16). Use `exports['qb-inventory']:AddItem` and `RemoveItem`.
- The `'inventory:client:ItemBox'` event is now `'qb-inventory:client:ItemBox'` (R17).
- The `inventory:server:OpenInventory` and `inventory:client:SetCurrentStash` stash events are gone (not found). Use the server export `OpenInventory` (R19).
- `QBCore:Player:SetPlayerData` is no longer sent on every change. Use `QBCore:Client:OnPlayerUpdated` (R31).
- Society money moved from qb-management's exports to qb-banking's (R40).
- `qb-vehiclekeys:server:AcquireVehicleKeys(plate)` now takes a network id. SetOwner is kept for compatibility only (R38).
- `job.payment` is now `job.grade.payment` (R20).
- `QBCore.Functions.HasItem` is marked deprecated (R14). `QBCore.Functions.UseItem` is broken (R18).
- Server `QBCore:Server:SetMetaData` and client `QBCore:Client:UseItem`: **no handler exists in code** (docs only).
- The `QBCore:HasItem` callback is commented out: `qb-core/server/events.lua:289` — `--QBCore.Functions.CreateCallback('QBCore:HasItem', ...`.
- New in 1.3.0, and safe to use:
  - GetCoreObject filters and `GetShared`.
  - The `exports['qb-core']:GetPlayer` export bridge.
  - Every Function exported on its own, for example `exports['qb-core']:Notify('Hello Player!')` (`qb-core/client/functions.lua:1134-1135`).
  - The Player class with `AddMethod`, `AddField` and `QBCore.Functions.AddPlayerMethod(ids, name, fn)` (`qb-core/server/player.lua:478-480`).

**R48. qb-docs pages that contradict the code; trust the code.**
- `qb-docs/qb-core/player-data.md:141` — `local firstname = Player.PlayerData.firstname`. The real path is `PlayerData.charinfo.firstname`.
- `player-data.md:249` says UpdatePlayerData "triggers the event `QBCore:Player:SetPlayerData`". It does so only for the full sync.
- `player-data.md:164` lists `job.payment`. Use `job.grade.payment` (R20).
- `qb-docs/qb-core/client-function-reference.md:102-117` shows the old callback-only TriggerCallback implementation.
- `qb-docs/qb-core/server-event-reference.md:64-82` documents `QBCore:Server:SetMetaData`, which does not exist.
- `qb-core/config.lua:14` says society paychecks require qb-management; the code calls qb-banking.
