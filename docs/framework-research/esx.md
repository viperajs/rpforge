# ESX Legacy: verified API fact sheet for code generation

Every rule below is backed by the cited source line. "Not found" means the corpus was searched and the thing does not exist. It never means "probably exists".

## Sources

| Repo (local shallow clone) | Commit | What it is |
|---|---|---|
| `esx_core` | `fe59ca0` (2026-09-07, "Merge pull request #1881 …") | es_extended **1.15.2** (`es_extended/fxmanifest.lua:6`, `version '1.15.2'`), plus esx_lib, esx_inventory, esx_context, esx_notify, esx_textui, esx_progressbar, esx_menu_*, esx_identity, esx_multicharacter … |
| `esx_addons` | `ccda737` (2026-09-01, "Merge pull request #151 from esx-framework/1.15.0") | official addons; they declare `legacyversion '1.15.0'` |
| `esx_holdup` | `a76f861` | legacy (`legacyversion '1.9.1'`). Cited only as an anti-pattern. |

(`esx_phone` `59ad809` is also in the corpus. It is legacy 1.9.1 and is not used here.)

**Citation format.** `path:line`, then the exact quoted source text. Every quote was machine-checked against the cited line.
**Path prefixes.** `es_extended/`, `esx_lib/`, `esx_inventory/`, `esx_notify/`, `esx_textui/`, `esx_progressbar/`, `esx_context/`, `esx_menu_default/` and `esx_multicharacter/` live under `esx_core/[core]/`. `addons/<name>/` means `esx_addons/[esx_addons]/<name>/`. `esx_core/…` are files at that repo's root.
**Tags.** [S] = server, [C] = client, [SH] = shared.

---

## 0. What esx_lib and esx_inventory are

**R1. esx_lib is the official ESX utility library, an ox_lib derivative, and es_extended loads it itself. New code may use it but does not have to.**
- Including `'@esx_lib/imports.lua'` defines a per-resource global `xLib`. Its modules load lazily: callback, game, entity, math, table, timeout, streaming, point/points, interactions, addKeybind, onesync, verify, and more.
- es_extended's `ESX.*` helpers are thin aliases of xLib, so `ESX.Game.SpawnVehicle` and `xLib.game.spawnVehicle` run the same code.
- esx_lib must be started before es_extended.
- 30 of the 36 official addon manifests import it. **No addon file still calls `ESX.TriggerServerCallback` or `ESX.RegisterServerCallback`**: they all use `xLib.callback*` (see R25–R26).
- **Generator guidance:** use the `ESX.*` facade, which works whether or not the resource imports esx_lib. Use `xLib.*` only after adding `'@esx_lib/imports.lua'` before `'@es_extended/imports.lua'`.
- The corpus contains only 1.15.x, so it cannot show whether older ESX Legacy servers have esx_lib. Its manifest says version 0.01 / legacy 1.15.0.
- Sources:
  - `esx_lib/fxmanifest.lua:8`: `description 'Official ESX library'`
  - `esx_lib/fxmanifest.lua:9`: `version '0.01'`
  - `esx_lib/fxmanifest.lua:10`: `legacyversion '1.15.0'`
  - `esx_lib/imports.lua:3`: `https://github.com/overextended/ox_lib`
  - `esx_lib/imports.lua:117`: `_ENV.xLib = xLib`
  - `es_extended/fxmanifest.lua:9`: `'@esx_lib/imports.lua',`
  - `esx_core/server.cfg:56`: `ensure esx_lib`
  - `esx_core/server.cfg:57`: `ensure es_extended`
  - `es_extended/shared/compat.lua:1`: `All shared functions outsourced from the Core to the lib will be stored here for compatability`
  - `es_extended/client/compat.lua:42`: `ESX.Game.SpawnVehicle = xLib.game.spawnVehicle`

**R2. esx_inventory is only the client-side F2 menu for ESX's built-in inventory. Generated code must never call it.**
- It is client-only and has no server API.
- It raises an error at load when the default inventory is disabled, which is the case whenever ox_inventory or another custom inventory is present.
- Its single export is `ShowInventory`. It acts by firing es_extended's server net events `esx:giveInventoryItem`, `esx:removeInventoryItem` and `esx:useItem`.
- Change inventories server-side with xPlayer methods (R16–R21). `ESX.ShowInventory()` [C] opens this menu.
- Sources:
  - `esx_inventory/fxmanifest.lua:4`: `description "Inventory for the ESX framework"`
  - `esx_inventory/client/main.lua:17`: `if not ESX.GetConfig("EnableDefaultInventory") then`
  - `esx_inventory/client/main.lua:212`: `exports("ShowInventory", showInventory)`
  - `esx_inventory/client/main.lua:168`: `TriggerServerEvent("esx:giveInventoryItem", GetPlayerServerId(closestPlayer), itemType, itemName, qty)`
  - `es_extended/shared/config/main.lua:120`: `Config.EnableDefaultInventory = Config.CustomInventory == false`
  - `es_extended/client/functions.lua:487`: `function ESX.ShowInventory()`

---

## 1. Getting the ESX object

**R3. Get ESX with `shared_script '@es_extended/imports.lua'`, which defines a global `ESX`. Alternatively, call the export directly.**
- Official manifest order: `'@esx_lib/imports.lua'` first, then `'@es_extended/imports.lua'`.
- Call form: `local ESX = exports['es_extended']:getSharedObject()`. It returns the ESX table.
- Sources:
  - `es_extended/imports.lua:1`: `ESX = exports["es_extended"]:getSharedObject()`
  - `es_extended/shared/main.lua:3`: `exports("getSharedObject", function()`
  - `addons/esx_policejob/fxmanifest.lua:11`: `'@esx_lib/imports.lua',`
  - `addons/esx_policejob/fxmanifest.lua:12`: `'@es_extended/imports.lua'`

**R4. The legacy `TriggerEvent('esx:getSharedObject', function(obj) ESX = obj end)` still works in 1.15.2, but do not generate it.**
- It is a **local** event (`AddEventHandler`, not a net event). The callback runs synchronously when it is a function or a function reference.
- Nothing in the official corpus uses it; the only hit is the handler itself.
- Do not generate the old `while ESX == nil do TriggerEvent(...) Wait(0) end` loop.
- Sources:
  - `es_extended/shared/main.lua:7`: `AddEventHandler("esx:getSharedObject", function(cb)`
  - `es_extended/shared/main.lua:8`: `if ESX.IsFunctionReference(cb) then`

**R5. What `@es_extended/imports.lua` defines (no xPlayer object helpers beyond these):**
- [SH] Global `ESX`, plus `ESX.currentResourceName`.
- [C] Handlers that keep `ESX.PlayerData` and `ESX.PlayerLoaded` current in your resource:
  - `esx:playerLoaded`;
  - `esx:onPlayerLogout`;
  - `esx:setPlayerData`, applied only when es_extended invoked it;
  - item and loadout events, only when no custom inventory is installed.
- [C] A global hook `OnPlayerData(key, val, last)` that you may redefine, plus `ESX.Class`.
- [S] `ESX.Player(src|identifier)` and `ESX.ExtendedPlayers(key, val)`, which return StaticPlayer handles (R6).
- [SH] If ox_lib is not installed, a `require`/`package` polyfill plus `ESX.require`, `ESX.load` and `ESX.loadJson`.
- Sources:
  - `es_extended/imports.lua:4`: `OnPlayerData = function(key, val, last) end`
  - `es_extended/imports.lua:28`: `if GetInvokingResource() == "es_extended" then`
  - `es_extended/imports.lua:36`: `RegisterNetEvent("esx:playerLoaded", function(xPlayer)`
  - `es_extended/imports.lua:51`: `if not ESX.GetConfig("CustomInventory") then`
  - `es_extended/imports.lua:123`: `function ESX.Player(src)`
  - `es_extended/imports.lua:137`: `function ESX.ExtendedPlayers(key, val)`
  - `es_extended/imports.lua:161`: `if GetResourceState("ox_lib") == "missing" then`
  - `es_extended/imports.lua:345`: `require = ESX.require`

**R6. `ESX.Player(src)` [S] returns a StaticPlayer, which only exposes METHODS.**
- **Methods only.** Every key resolves to a function that forwards to `exports.es_extended:RunStaticPlayerMethod(src, method, ...)`, so each call runs on the live xPlayer.
  - Calls such as `getJob()`, `getMoney()`, `getAccount('bank')` and `getIdentifier()` work.
  - Field reads such as `.job`, `.source` or `.identifier` return a function, not data.
  - The player id is in the `.src` field.
- **Arguments.** A non-number argument is treated as an identifier, so pass `tonumber(src)`.
- **Return value.** It returns `nil` when the player is not loaded.
- `ESX.ExtendedPlayers(key, val)` returns StaticPlayers built from `ESX.GetExtendedPlayers(key, val, true)`.
- Sources:
  - `es_extended/imports.lua:115`: `return exports.es_extended:RunStaticPlayerMethod(self.src, method, ...)`
  - `es_extended/imports.lua:124`: `if type(src) ~= "number" then`
  - `es_extended/imports.lua:125`: `src = ESX.GetPlayerIdFromIdentifier(src)`
  - `es_extended/imports.lua:127`: `elseif not ESX.IsPlayerLoaded(src) then`
  - `es_extended/imports.lua:138`: `local playerIds = ESX.GetExtendedPlayers(key, val, true)`
  - `es_extended/server/classes/player.lua:1066`: `if not ESX.IsFunctionReference(xPlayer[method]) then`
  - `addons/esx_society/server/main.lua:233`: `TriggerClientEvent("esx:showNotification", xPlayer.src, TranslateCap('check_balance', ESX.Math.GroupDigits(account.money)))`
  - `addons/esx_billing/server/main.lua:136`: `local xTarget = ESX.Player(tonumber(targetId))`

**R7. `@es_extended/locale.lua` defines the globals `Locales`, `Translate` (alias `_`) and `TranslateCap` (alias `_U`).**
- **Config.** It reads **your** resource's `Config.Locale` and `Config.LocaleFallback` when a translation is requested, so define `Config = {}` and `Config.Locale = GetConvar('esx:locale', 'en')`.
- **Load order.** Load `'@es_extended/locale.lua'` **before** `'locales/*.lua'`, because it runs `Locales = {}`.
- **Locale file formats.** Either:
  - `Locales['en'] = {...}`, listed as scripts (the addon style); or
  - a `return {...}` file loaded lazily through `LoadResourceFile`, which the client can only read if it is shipped with the resource (the es_extended style).
- **Missing key.** The result is the string "Translation [<locale>][<key>] does not exist", unless the English fallback fills the key in.
- Sources:
  - `es_extended/locale.lua:1`: `Locales = {}`
  - `es_extended/locale.lua:17`: `return assert(load(LoadResourceFile(GetCurrentResourceName(), ("locales/%s.lua"):format(locale))))()`
  - `es_extended/locale.lua:66`: `local translations = loadLocale(Config.Locale)`
  - `es_extended/locale.lua:81`: `return ("Translation [%s][%s] does not exist"):format(Config.Locale, str)`
  - `es_extended/locale.lua:88`: `_ = Translate`
  - `es_extended/locale.lua:90`: `_U = TranslateCap`
  - `addons/esx_policejob/fxmanifest.lua:17`: `'@es_extended/locale.lua',`
  - `addons/esx_policejob/fxmanifest.lua:18`: `'locales/*.lua',`
  - `addons/esx_policejob/locales/en.lua:1`: `Locales['en'] = {`
  - `es_extended/locales/en.lua:1`: `return {`
  - `addons/esx_billing/config.lua:2`: `Config.Locale = GetConvar('esx:locale', 'en')`

---

## 2. Player retrieval

**R8. Look up players with `ESX.GetPlayerFromId` or `ESX.GetPlayerFromIdentifier` [S], and always nil-check the result.**
- **By id.** `ESX.GetPlayerFromId(src)` returns an xPlayer, or `nil` when the player is not loaded. It applies `tonumber` itself.
- **By identifier.**
  - `ESX.GetPlayerFromIdentifier(identifier)` returns an xPlayer or `nil`.
  - `ESX.GetPlayerIdFromIdentifier(identifier)` returns a source or `nil`.
- **Identifier format.**
  - Identifiers have **no** `license:` prefix. With multichar they are prefixed `charN:`.
  - `xPlayer.license` holds the prefixed form.
  - `ESX.GetIdentifier(src)` raises an assert error when no identifier exists. It returns two values (string and gsub count), so do not use it as the last argument of a call.
- Sources:
  - `es_extended/server/functions.lua:379`: `return ESX.Players[tonumber(source)]`
  - `es_extended/server/functions.lua:385`: `return Core.playersByIdentifier[identifier]`
  - `es_extended/server/functions.lua:391`: `return Core.playersByIdentifier[identifier]?.source`
  - `es_extended/server/functions.lua:414`: `assert(identifier, ("[ESX] GetIdentifier failed: no identifier found for playerId %s with type '%s'"):format(playerId, identifierType))`
  - `es_extended/server/functions.lua:416`: `return identifier:gsub(("%s:"):format(identifierType), "")`
  - `es_extended/server/main.lua:136`: `local identifier = char .. ":" .. ESX.GetIdentifier(src)`
  - `es_extended/server/classes/player.lua:207`: `self.license = ("%s:%s"):format(Config.Identifier, identifier)`
  - `es_extended/shared/config/main.lua:121`: `Config.Identifier = GetConvar("esx:identifier", "license")`

**R9. Use `ESX.GetExtendedPlayers(key?, val?, minimal?)` [S] to list or filter loaded players.**
- **Filtering.**
  - With no key it returns an array of all xPlayers.
  - `key == 'job'` matches `xPlayer.job.name`. Any other key matches `xPlayer[key]`, for example `'group'`.
  - When `val` is a table, the result is a map `{[val] = {...}}`.
  - `minimal = true` returns source ids instead of objects.
- **No duty filter.** `ESX.GetExtendedPlayers('job','police')` includes off-duty officers. Filter on duty yourself (R24).
- Sources:
  - `es_extended/server/functions.lua:311`: `function ESX.GetExtendedPlayers(key, val, minimal)`
  - `es_extended/server/functions.lua:328`: `if type(val) == "table" then`
  - `es_extended/server/functions.lua:337`: `if (key == "job" and xPlayer.job.name == val) or xPlayer[key] == val then`
  - `es_extended/server/functions.lua:338`: `xPlayers[#xPlayers + 1] = (minimal and xPlayer.source or xPlayer)`
  - `addons/esx_policejob/server/main.lua:36`: `return job and job.name == 'police' and job.onDuty ~= false`

**R10. Read players, jobs and items through ESX's functions. Never read the `ESX.Players`, `ESX.Jobs` or `ESX.Items` tables from another resource.**
- **`ESX.GetPlayers()` is the FiveM native `GetPlayers`.** It returns every connected player as string ids, including players who are not loaded yet. Prefer `ESX.GetExtendedPlayers()`.
- **The tables are es_extended internals.** A consumer receives ESX once, at import, through the export. Official consumers therefore re-fetch through functions: esx_multicharacter polls `ESX.GetJobs()`, and esx_society wraps `ESX.GetJobs()` in a metatable.
- **Counts.** Use `ESX.GetNumPlayers('job', 'police')`, or the replicated `GlobalState['police:count']`. Both count job holders, not on-duty players.
- Sources:
  - `es_extended/server/functions.lua:292`: `ESX.GetPlayers = GetPlayers`
  - `esx_lib/imports/verify/shared.lua:65`: `local source = tonumber(players[math.random(1,#players)])`
  - `es_extended/server/common.lua:1`: `ESX.Players = {}`
  - `esx_multicharacter/server/modules/database.lua:67`: `ESX.Jobs = ESX.GetJobs()`
  - `esx_multicharacter/server/modules/database.lua:68`: `while not next(ESX.Jobs) do`
  - `addons/esx_society/server/main.lua:3`: `return ESX.GetJobs()[key]`
  - `es_extended/server/functions.lua:370`: `return (Core.JobsPlayerCount[val] or 0)`
  - `es_extended/server/main.lua:403`: `local jobKey = ("%s:count"):format(job)`
  - `es_extended/server/main.lua:406`: `GlobalState[jobKey] = Core.JobsPlayerCount[job]`

**R11. On the client, use `ESX.PlayerData`, `ESX.GetPlayerData()`, `ESX.PlayerLoaded` and `ESX.IsPlayerLoaded()`, and write initialisation that survives a resource restart.**
- **Payload.** The client `esx:playerLoaded` payload is `(playerData, isNew, skin)`.
  - `playerData` carries accounts, inventory, loadout, job, group, coords, metadata, money, maxWeight, variables, identifier and ssn.
- **Restart safety.** es_extended sends `esx:playerLoaded` once per character load, so a resource started or restarted after that never receives it. The ESX table it imports already carries es_extended's current `PlayerData` and `PlayerLoaded`.
  - Run `if ESX.PlayerLoaded then init() end` at file scope **and** handle `esx:playerLoaded`. This is the official pattern.
- Sources:
  - `es_extended/client/main.lua:5`: `ESX.PlayerData = {}`
  - `es_extended/client/main.lua:6`: `ESX.PlayerLoaded = false`
  - `es_extended/client/functions.lua:3`: `function ESX.IsPlayerLoaded()`
  - `es_extended/client/functions.lua:8`: `function ESX.GetPlayerData()`
  - `es_extended/server/main.lua:375`: `xPlayer.triggerEvent("esx:playerLoaded", userData, isNew, userData.skin)`
  - `es_extended/imports.lua:39`: `ESX.PlayerLoaded = true`
  - `addons/esx_jobs/client/main.lua:498`: `if ESX.PlayerLoaded then refreshBlips() end`

---

## 3. Money and accounts

**R12. The account names are `'money'` (cash), `'bank'` and `'black_money'`. There is no `'cash'` account.**
- `getAccount('cash')` returns `nil`. Adding to or removing from it raises "Tried To Set Add To Invalid Account".
- Account lookup is lowercased.
- New characters start with `bank = 50000`.
- Sources:
  - `es_extended/shared/config/main.lua:15`: `Config.Accounts = {`
  - `es_extended/shared/config/main.lua:16`: `bank = {`
  - `es_extended/shared/config/main.lua:20`: `black_money = {`
  - `es_extended/shared/config/main.lua:24`: `money = {`
  - `es_extended/shared/config/main.lua:30`: `Config.StartingAccountMoney = { bank = 50000 }`
  - `es_extended/server/classes/player.lua:347`: `account = string.lower(account)`
  - `es_extended/server/classes/player.lua:433`: `error(("Tried To Set Invalid Account ^5%s^1 For Player ^5%s^1!"):format(accountName, self.playerId))`
  - `es_extended/server/classes/player.lua:456`: `error(("Tried To Set Add To Invalid Account ^5%s^1 For Player ^5%s^1!"):format(accountName, self.playerId))`

**R13. `addAccountMoney` and `setAccountMoney` (default inventory) raise on bad input and return `true` on success. The cash wrappers sit on top of them.**
- **`xPlayer.addAccountMoney(account, amount, reason?)`**
  - `amount` must be a number `> 0`; otherwise it calls `error()`, which raises.
  - It rounds the amount when `account.round` is set (the default) and returns `true`.
  - It fires the client event `esx:setAccountMoney(account)` and the server-local event `esx:addAccountMoney(src, account, amount, reason)`.
- **`xPlayer.setAccountMoney(account, amount, reason?)`** requires `amount >= 0` and returns `true`.
- **Cash wrappers.** `xPlayer.addMoney(n, reason)`, `removeMoney(n, reason)`, `getMoney()` and `setMoney(n)` act on the `'money'` account. They are **not deprecated**.
  - `getMoney()` returns a number, or 0 when the account is missing.
  - `addMoney` and `removeMoney` call `ESX.Math.Round` first. That function raises on non-numbers, so `xPlayer.addMoney("50")` throws.
- Sources:
  - `es_extended/server/classes/player.lua:440`: `function self.addAccountMoney(accountName, money, reason)`
  - `es_extended/server/classes/player.lua:446`: `if money > 0 then`
  - `es_extended/server/classes/player.lua:449`: `money = account.round and ESX.Math.Round(money) or money`
  - `es_extended/server/classes/player.lua:453`: `TriggerEvent("esx:addAccountMoney", self.source, accountName, money, reason)`
  - `es_extended/server/classes/player.lua:459`: `error(("Tried To Set Account ^5%s^1 For Player ^5%s^1 To An Invalid Number -> ^5%s^1"):format(accountName, self.playerId, money))`
  - `es_extended/server/classes/player.lua:422`: `if money >= 0 then`
  - `es_extended/server/classes/player.lua:283`: `return account and account.money or 0`
  - `es_extended/server/classes/player.lua:287`: `money = ESX.Math.Round(money)`
  - `es_extended/server/classes/player.lua:288`: `return self.addAccountMoney("money", money, reason)`
  - `es_extended/server/classes/player.lua:293`: `return self.removeAccountMoney("money", money, reason)`
  - `esx_lib/imports/math/shared.lua:225`: `xLib.verify(value, 'number', true)`

**R14. `xPlayer.removeAccountMoney(account, amount, reason?)` does NOT check the balance. ALWAYS check it yourself first.**
- **The "underflow" test cannot fire.** It only triggers for a negative amount, which the `> 0` check already rejects. So the balance silently goes negative.
- **Check first.** Use `xPlayer.getAccount(name).money >= amount`, or `xPlayer.getMoney() >= amount` for cash.
  - Every addon call site of `removeMoney` / `removeAccountMoney` was reviewed: esx_society, esx_billing, esx_shops, esx_vehicleshop, esx_policejob, esx_garage, esx_boat, esx_weaponshop, esx_property and others all check first.
  - The one exception is esx_ambulancejob's `payFine` (R47).
  - esx_property's extra `removeAccountMoney(...) == false` guard is dead code, because the function never returns `false`.
- **Round-to-zero trap.** The `> 0` check runs **before** rounding, so `removeAccountMoney('bank', 0.4)` "succeeds" and removes 0.
  - Validate integers `>= 1` server-side, as esx_society's `getValidAmount` does.
- **Behaviour.**
  - It returns `true` on success.
  - `amount <= 0` raises an error.
  - It fires the server-local event `esx:removeAccountMoney(src, account, amount, reason)`.
- Sources:
  - `es_extended/server/classes/player.lua:469`: `if money > 0 then`
  - `es_extended/server/classes/player.lua:474`: `if self.accounts[account.index].money - money > self.accounts[account.index].money then`
  - `es_extended/server/classes/player.lua:478`: `self.accounts[account.index].money = self.accounts[account.index].money - money`
  - `es_extended/server/classes/player.lua:481`: `TriggerEvent("esx:removeAccountMoney", self.source, accountName, money, reason)`
  - `es_extended/server/classes/player.lua:482`: `return true`
  - `addons/esx_society/server/main.lua:295`: `if xPlayer.getMoney() >= amount then`
  - `addons/esx_billing/server/main.lua:264`: `if xPlayer.getMoney() < amount then`
  - `addons/esx_shops/server/functions.lua:92`: `local hasEnough = currentMoney >= total`
  - `addons/esx_society/server/main.lua:16`: `amount = ESX.Math.Round(amount)`
  - `addons/esx_society/server/main.lua:17`: `if amount <= 0 then`

**R15. Under ox_inventory the account functions return NOTHING and silently ignore bad amounts. Never write `if xPlayer.removeAccountMoney(...) then`.**
- `ox_inventory` is detected automatically. When it is present, es_extended swaps in overrides for `addAccountMoney`, `removeAccountMoney` and `setAccountMoney`:
  - they return `nil`;
  - they silently return when `amount < 1` (`setAccountMoney`: `< 0`) instead of raising;
  - they mirror the accounts named in the `inventory:accounts` convar (default `money`, `black_money`) as ox items.
- Sources:
  - `es_extended/shared/config/main.lua:116`: `if GetResourceState("ox_inventory") ~= "missing" then`
  - `es_extended/shared/config/main.lua:117`: `Config.CustomInventory = "ox"`
  - `es_extended/server/classes/overrides/oxinventory.lua:3`: `if Config.CustomInventory ~= "ox" then`
  - `es_extended/server/classes/overrides/oxinventory.lua:21`: `local convar = GetConvar("inventory:accounts", '["money", "black_money"]')`
  - `es_extended/server/classes/overrides/oxinventory.lua:213`: `if money < 0 then`
  - `es_extended/server/classes/overrides/oxinventory.lua:247`: `if money < 1 then`
  - `es_extended/server/classes/overrides/oxinventory.lua:282`: `if money < 1 then`
  - `es_extended/server/classes/overrides/oxinventory.lua:308`: `inventory.RemoveItem(self.source, accountName, money)`
  - `es_extended/server/classes/player.lua:1053`: `self[fnName] = fn(self)`

---

## 4. Inventory, items and weapons

**R16. Item reads on the default inventory: `getInventoryItem`, `hasItem`, `setInventoryItem` and `canSwapItem`.**
- **`xPlayer.getInventoryItem(name)`** returns `{name, count, label, weight, usable, rare, canRemove}`, or `nil` for an unregistered item. The inventory has an entry, possibly with count 0, for every item in `ESX.Items`.
- **`xPlayer.hasItem(name)`** returns `item, count` when count is at least 1, otherwise `false`.
- **`xPlayer.setInventoryItem(name, count)`** works through add/remove. It returns `nil` when nothing changes and `false` for an unknown item or a negative count.
- **`xPlayer.canSwapItem(firstItem, firstCount, testItem, testCount)`** checks weight for a swap.
- Sources:
  - `es_extended/server/classes/player.lua:491`: `function self.getInventoryItem(itemName)`
  - `es_extended/server/classes/player.lua:497`: `return nil`
  - `es_extended/server/classes/player.lua:883`: `if v.name == item and v.count >= 1 then`
  - `es_extended/server/classes/player.lua:884`: `return v, v.count`
  - `es_extended/server/classes/player.lua:542`: `function self.setInventoryItem(itemName, count)`
  - `es_extended/server/classes/player.lua:587`: `function self.canSwapItem(firstItem, firstItemCount, testItem, testItemCount)`

**R17. `xPlayer.addInventoryItem(name, count)` (default inventory) checks neither weight nor sign. Call `canCarryItem` and validate `count` first.**
- **Return value.** It returns `true` when the item exists and `false` otherwise.
- **No weight check.** Call `xPlayer.canCarryItem(name, count)` first; it returns `false` and prints a warning for unknown items.
- **No sign check.** A negative count subtracts.
- Official code always checks `canCarryItem` before adding.
- Sources:
  - `es_extended/server/classes/player.lua:500`: `function self.addInventoryItem(itemName, count)`
  - `es_extended/server/classes/player.lua:504`: `count = ESX.Math.Round(count)`
  - `es_extended/server/classes/player.lua:505`: `item.count = item.count + count`
  - `es_extended/server/classes/player.lua:513`: `return false`
  - `es_extended/server/classes/player.lua:575`: `function self.canCarryItem(itemName, count)`
  - `es_extended/server/classes/player.lua:580`: `return newWeight <= self.maxWeight`
  - `es_extended/server/main.lua:658`: `if not xPlayer.canCarryItem(pickup.name, pickup.count) then`
  - `addons/esx_policejob/server/main.lua:218`: `if sourceXPlayer.canCarryItem(itemName, amount) then`

**R18. `xPlayer.removeInventoryItem(name, count)` (default inventory) returns `false` when the player has too few, and raises on `count <= 0`.**
- It rounds `count`.
- `count <= 0` calls `error()`.
- It returns `false`, changing nothing, when the player has too few or the item is unknown, and `true` on success.
- Official code still pre-checks `getInventoryItem(name).count >= count`.
- Sources:
  - `es_extended/server/classes/player.lua:516`: `function self.removeInventoryItem(itemName, count)`
  - `es_extended/server/classes/player.lua:521`: `if count > 0 then`
  - `es_extended/server/classes/player.lua:524`: `if newCount >= 0 then`
  - `es_extended/server/classes/player.lua:535`: `error(("Player ID:^5%s Tried remove a Invalid count -> %s of %s"):format(self.playerId, count, itemName))`
  - `addons/esx_policejob/server/main.lua:215`: `if targetItem and targetItem.count >= amount then`

**R19. Under ox_inventory, the xPlayer inventory methods are proxies to ox_inventory, and their return values are ox_inventory's.**
- **Detection.** ox_inventory is detected automatically: `Config.CustomInventory = "ox"`. `Config.OxInventory` remains as a compatibility boolean.
- **Proxied methods.**
  - `addInventoryItem(name, count, metadata, slot)`
  - `removeInventoryItem(name, count, metadata, slot)`
  - `getInventoryItem(name, metadata)`
  - `setInventoryItem(name, count, metadata)`
  - `canCarryItem(name, count, metadata)`
  - `canSwapItem`
  - `hasItem(name, metadata)`, which returns `(item, count)` or `false`
- **Return values.** ox_inventory itself is not in the corpus. Official esx_shops treats AddItem's first return value as the success flag.
- Sources:
  - `es_extended/shared/main.lua:14`: `Config.OxInventory = Config.CustomInventory == "ox"`
  - `es_extended/server/classes/overrides/oxinventory.lua:324`: `return function(name, count, metadata, slot)`
  - `es_extended/server/classes/overrides/oxinventory.lua:325`: `return getOxInventory().AddItem(`
  - `es_extended/server/classes/overrides/oxinventory.lua:337`: `return getOxInventory().RemoveItem(`
  - `es_extended/server/classes/overrides/oxinventory.lua:414`: `if not item or not item.count or item.count < 1 then`
  - `addons/esx_shops/server/modules/inventory.lua:50`: `local success = exports.ox_inventory:AddItem(source, item.name, item.quantity)`
  - `addons/esx_shops/server/modules/inventory.lua:51`: `if not success then`

**R20. The weapon API works only on the default inventory. Under ox_inventory it does nothing, because weapons are items.**
- **Default inventory.**
  - `xPlayer.addWeapon(weaponName, ammo)` takes UPPERCASE names such as `'WEAPON_PISTOL'`. It raises an assert error for unknown names, and returns `false` when the player already owns the weapon.
  - `removeWeapon(name)` returns `true` or `false`.
  - `hasWeapon(name)` is an exact, case-sensitive match.
  - `addWeaponAmmo`, `removeWeaponAmmo` and `addWeaponComponent` are also available.
- **Under ox_inventory.** Every weapon method is a no-op, `hasWeapon` always returns `false`, and `getLoadout` returns `{}`.
- **Removed client events.** `esx:addWeapon`, `esx:removeWeapon` and related events now raise "Has Been Removed".
- Sources:
  - `es_extended/server/classes/player.lua:686`: `function self.addWeapon(weaponName, ammo)`
  - `es_extended/server/classes/player.lua:688`: `local weaponLabel <const> = ESX.GetWeaponLabel(weaponName)`
  - `es_extended/shared/functions.lua:46`: `assert(weaponsByName[weaponName], "Invalid weapon name!")`
  - `es_extended/shared/config/weapons.lua:175`: `name = "WEAPON_PISTOL",`
  - `es_extended/server/classes/player.lua:873`: `if v.name == weaponName then`
  - `es_extended/server/classes/overrides/oxinventory.lua:393`: `addWeapon = emptyMethod,`
  - `es_extended/server/classes/overrides/oxinventory.lua:404`: `hasWeapon = falseMethod,`
  - `es_extended/client/modules/events.lua:219`: `error("event ^5'esx:addWeapon'^1 Has Been Removed. Please use ^5xPlayer.addWeapon^1 Instead!")`

**R21. Register usable items server-side with `ESX.RegisterUsableItem(name, function(source, itemName, ...) end)`. The callback must remove the item itself.**
- **Who calls it.** On the default inventory the call comes from the server net event `esx:useItem`. es_extended checks `count >= 1` but **does not remove the item**.
- **Errors.** Errors in the callback are caught with pcall and printed.
- **Item registry.**
  - On the default inventory, items come from the SQL `items` table. Ship an `INSERT INTO items (name, label, weight, rare, can_remove)`, or call `ESX.AddItems({...})` at runtime; that function exists on the default inventory only.
  - Under ox_inventory, `ESX.Items` mirrors ox's item list, so define items in ox_inventory.
- Sources:
  - `es_extended/server/functions.lua:639`: `function ESX.RegisterUsableItem(item, cb)`
  - `es_extended/server/functions.lua:652`: `local success, result = pcall(itemCallback, source, item, ...)`
  - `es_extended/server/main.lua:625`: `RegisterNetEvent("esx:useItem", function(itemName)`
  - `es_extended/server/main.lua:639`: `ESX.UseItem(source, itemName)`
  - `addons/esx_ambulancejob/server/main.lua:494`: `xPlayer.removeInventoryItem('medikit', 1)`
  - `addons/esx_basicneeds/server/main.lua:4`: `xPlayer.removeInventoryItem(itemName, 1)`
  - `es_extended/server/functions.lua:797`: `local items = MySQL.query.await("SELECT * FROM items")`
  - `es_extended/server/functions.lua:735`: `if not Config.CustomInventory then`
  - `es_extended/server/functions.lua:810`: `function ESX.AddItems(items)`
  - `es_extended/server/bridge/inventory/oxinventory.lua:11`: `ESX.Items = items`

---

## 5. Jobs

**R22. `xPlayer.job` holds the job fields with `grade` as a NUMBER, but `ESX.Jobs[name].grades` is keyed by STRING grade.**
- `xPlayer.job` is `{id, name, label, type, onDuty, grade, grade_name, grade_label, grade_salary, skin_male, skin_female}`.
- **`ESX.GetJobs(jobType?)`** [S] waits until jobs are loaded, then returns the table keyed by job name. `jobType` filters on `jobs.type` (default `'civ'`).
- **Runtime changes.** `ESX.CreateJob(name, label, grades, jobType)` creates a job at runtime. `ESX.RefreshJob(name)` reloads one.
- Sources:
  - `es_extended/server/classes/player.lua:637`: `grade = tonumber(grade) or 0,`
  - `es_extended/server/main.lua:262`: `grade = tonumber(grade),`
  - `es_extended/server/functions.lua:556`: `Jobs[v.job_name].grades[tostring(v.grade)] = v`
  - `es_extended/server/functions.lua:695`: `function ESX.GetJobs(jobType)`
  - `es_extended/server/functions.lua:713`: `if jobTypeLookup[jobObject.type] then`
  - `es_extended/server/modules/createJob.lua:32`: `function ESX.CreateJob(name, label, grades, jobType)`
  - `es_extended/server/functions.lua:600`: `function ESX.RefreshJob(jobName)`

**R23. `xPlayer.setJob(job, grade, onDuty?)` silently ignores an invalid job, so validate it with `ESX.DoesJobExist(job, grade)` first.**
- **Invalid job.** It applies `tostring` to `grade`. For an invalid job or grade it prints a warning and returns `nil`, with no error and no change. Validate with `ESX.DoesJobExist(job, grade)` first, as the official `/setjob` command does.
- **Duty.** `onDuty` defaults to `Config.DefaultJobDuty` (`true`) and is forced to `false` for `'unemployed'`.
- **Events and state.** It fires the server-local event `esx:setJob(src, job, lastJob)` and the client event `esx:setJob(job, lastJob)`. It also updates the replicated `Player(src).state.job`.
- Sources:
  - `es_extended/server/classes/player.lua:613`: `grade = tostring(grade)`
  - `es_extended/server/classes/player.lua:616`: `if not ESX.DoesJobExist(newJob, grade) then`
  - `es_extended/server/classes/player.lua:617`: `return print(("[ESX] [^3WARNING^7] Ignoring invalid ^5.setJob()^7 usage for ID: ^5%s^7, Job: ^5%s^7"):format(self.source, newJob))`
  - `es_extended/server/classes/player.lua:625`: `onDuty = Config.DefaultJobDuty`
  - `es_extended/server/classes/player.lua:647`: `TriggerEvent("esx:setJob", self.source, self.job, lastJob)`
  - `es_extended/server/classes/player.lua:648`: `self.triggerEvent("esx:setJob", self.job, lastJob)`
  - `es_extended/server/classes/player.lua:220`: `stateBag:set("job", self.job, true)`
  - `es_extended/server/functions.lua:897`: `return (ESX.Jobs[job] and ESX.Jobs[job].grades[tostring(grade)] ~= nil) or false`
  - `es_extended/server/modules/commands.lua:38`: `if not ESX.DoesJobExist(args.job, args.grade) then`
  - `es_extended/shared/config/main.lua:104`: `Config.DefaultJobDuty = true -- A players default duty status when changing jobs`

**R24. Duty is `xPlayer.job.onDuty`, a boolean stored in `metadata.jobDuty`.**
- **No setter.** es_extended 1.15.2 has **no dedicated duty setter** (not found). Toggle duty with `xPlayer.setJob(job.name, job.grade, true|false)`.
- **The on-duty check is `job.onDuty ~= false`.** Official addons use this form.
- **Pay.** Off-duty paychecks are multiplied by `Config.OffDutyPaycheckMultiplier` (0.5).
- Sources:
  - `es_extended/server/classes/player.lua:211`: `self.metadata.jobDuty = self.job.name ~= "unemployed" and Config.DefaultJobDuty or false`
  - `es_extended/server/classes/player.lua:213`: `job.onDuty = self.metadata.jobDuty`
  - `es_extended/server/classes/player.lua:646`: `self.metadata.jobDuty = onDuty`
  - `addons/esx_policejob/server/main.lua:36`: `return job and job.name == 'police' and job.onDuty ~= false`
  - `es_extended/server/modules/paycheck.lua:9`: `local salary = (job == "unemployed" or onDuty) and xPlayer.job.grade_salary or ESX.Math.Round(xPlayer.job.grade_salary * Config.OffDutyPaycheckMultiplier)`

---

## 6. Callbacks

**R25. `ESX.RegisterServerCallback` and `ESX.TriggerServerCallback` still work, as thin wrappers over esx_lib's compat callbacks.**
- [S] `ESX.RegisterServerCallback(name, function(source, cb, ...) cb(result) end)`.
  - **Call `cb` on every path.** The wrapper blocks on a promise until `cb` is called, and the first call wins. A handler that never calls `cb` never answers the client.
  - If the handler raises an error, the error is printed and the client callback receives no value.
- [C] `ESX.TriggerServerCallback(name, function(...) end, ...)` takes its callback as the second argument. The synchronous form is `local a, b = ESX.AwaitServerCallback(name, ...)`. It rejects with "callback event … timed out" after `xLib:callbackTimeout`, 300000 ms by default.
- **Client callbacks.**
  - [C] `ESX.RegisterClientCallback(name, function(cb, ...) end)`
  - [S] `ESX.TriggerClientCallback(src, name, cb, ...)`
  - [S] `ESX.AwaitClientCallback(src, name, ...)`
- Sources:
  - `es_extended/server/modules/callback.lua:23`: `function ESX.RegisterServerCallback(eventName, callback)`
  - `es_extended/server/modules/callback.lua:25`: `return xLib.callback.registerCompat(eventName, callback, owner)`
  - `esx_lib/imports/callback/server.lua:198`: `cb(source, reply, ...)`
  - `esx_lib/imports/callback/server.lua:200`: `return table.unpack(Citizen.Await(response))`
  - `esx_lib/imports/callback/server.lua:190`: `if not responded then`
  - `esx_lib/imports/callback/server.lua:210`: `TriggerClientEvent(cbEvent:format(resource), source, key, callbackResponse(pcall(compatCb, source, ...)))`
  - `es_extended/client/modules/callback.lua:7`: `function ESX.TriggerServerCallback(eventName, callback, ...)`
  - `es_extended/client/modules/callback.lua:14`: `function ESX.AwaitServerCallback(eventName, ...)`
  - `esx_lib/imports/callback/client.lua:14`: `local callbackTimeout = GetConvarInt('xLib:callbackTimeout', 300000)`
  - `esx_lib/imports/callback/client.lua:130`: `SetTimeout(callbackTimeout, function() promise:reject(("callback event '%s' timed out"):format(key)) end)`
  - `es_extended/client/modules/callback.lua:21`: `function ESX.RegisterClientCallback(eventName, callback)`
  - `es_extended/server/modules/callback.lua:8`: `function ESX.TriggerClientCallback(player, eventName, callback, ...)`
  - `es_extended/server/modules/callback.lua:16`: `function ESX.AwaitClientCallback(player, eventName, ...)`

**R26. Official 1.15 code uses xLib callbacks, which require `'@esx_lib/imports.lua'`.**
- **Call forms.**
  - [S] `xLib.callback.registerCompat(name, function(source, cb, ...) end)`
  - [C] `xLib.callback(name, false, cb, ...)` or `xLib.callback.await(name, false, ...)`
  - [S] Return-value style also exists: `xLib.callback.register(name, function(source, ...) return ... end)`.
- **Rate limit.** The client's second argument is a rate-limit delay in ms. `false` means none. A call made during the delay returns `nil` without contacting the server.
- **Unknown names.** Calling a name nobody registered fails with "callback '<name>' does not exist" after `xLib:callbackValidationGrace`, 15000 ms by default.
- Sources:
  - `addons/esx_joblisting/client/main.lua:5`: `xLib.callback('esx_joblisting:getJobsList', false, function(jobs)`
  - `addons/esx_joblisting/server/main.lua:12`: `xLib.callback.registerCompat('esx_joblisting:getJobsList', function(source, cb)`
  - `esx_lib/imports/callback/server.lua:164`: `function xLib.callback.register(name, cb)`
  - `esx_lib/imports/callback/client.lua:97`: `if not eventTimer(event, delay) then return end`
  - `esx_lib/imports/callback/client.lua:160`: `function xLib.callback.await(event, delay, ...)`
  - `esx_lib/imports/callback/client.lua:110`: `response = ("callback '%s' does not exist"):format(event)`
  - `esx_lib/resource/callback/shared.lua:12`: `local VALIDATION_GRACE_MS <const> = GetConvarInt("xLib:callbackValidationGrace", 15000)`

---

## 7. Notifications, prompts, progress bars, menus

**R27. `ESX.ShowNotification(message, notifyType?, length?, title?, position?)` [C] uses esx_notify, and raises if esx_notify is missing.**
- **Types.** `'info'` (default), `'success'`, `'error'`, `'warning'`.
- **Defaults.** Length 5000 ms. Position is one of top-right, top-left, top-middle, bottom-right, bottom-left, bottom-middle, middle-left or middle-right; `Config.position` defaults to middle-right.
- **Missing resource.** It raises "Resource [esx_notify] is Missing!" when esx_notify is not present.
- **Old 1.x calls.** The ESX 1.x argument shape `(msg, flash, saveToBrief, hudColorIndex)` is now read as type, length and title.
  - esx_notify's own debug command passes `true, false, 140`.
  - It gets an `info` toast titled "140".
- Sources:
  - `es_extended/client/functions.lua:159`: `function ESX.ShowNotification(message, notifyType, length, title, position)`
  - `es_extended/client/functions.lua:160`: `return IsResourceFound('esx_notify') and exports['esx_notify']:Notify(notifyType or "info", length or 5000, message, title, position)`
  - `es_extended/client/functions.lua:48`: `return addonResourcesState[resource] or error(('Resource [^5%s^1] is Missing!'):format(resource))`
  - `esx_notify/nui/js/script.js:4`: `["success"]: {`
  - `esx_notify/nui/js/script.js:11`: `["error"]: {`
  - `esx_notify/nui/js/script.js:18`: `["info"]: {`
  - `esx_notify/nui/js/script.js:25`: `["warning"]: {`
  - `esx_notify/Notify.lua:37`: `position = Config.position or "middle-right"`
  - `esx_notify/Notify.lua:67`: `ESX.ShowNotification('No Waypoint Set.', true, false, 140)`

**R28. Server-to-client notifications go through `xPlayer.showNotification` or the `esx:showNotification` event. The raw esx_notify export takes its arguments in a different order.**
- **Server-to-client forms.** Both take the same arguments as R27:
  - `xPlayer.showNotification(msg, type, length, title, position)`;
  - `TriggerClientEvent('esx:showNotification', src, msg, type, length, title, position)`.
- **Raw export order is different.** `exports['esx_notify']:Notify(type, length, message, title, position)`; the net event `ESX:Notify` takes the same order. Prefer `ESX.ShowNotification`.
- **Other notification helpers.**
  - `ESX.ShowHelpNotification(msg, thisFrame?, beep?, duration?)` [C] shows native help text. With `thisFrame = true` it must be called every frame. The server form is `xPlayer.showHelpNotification(...)`.
  - `ESX.ShowAdvancedNotification(sender, subject, msg, textureDict, iconType, flash, saveToBrief, hudColorIndex)` [C] shows the GTA feed.
- Sources:
  - `es_extended/server/classes/player.lua:901`: `function self.showNotification(msg, notifyType, length, title, position)`
  - `es_extended/server/classes/player.lua:902`: `self.triggerEvent("esx:showNotification", msg, notifyType, length, title, position)`
  - `es_extended/client/functions.lua:495`: `RegisterNetEvent('esx:showNotification', ESX.ShowNotification)`
  - `esx_notify/Notify.lua:19`: `local function Notify(notificatonType, length, message, title, position)`
  - `esx_notify/Notify.lua:63`: `RegisterNetEvent("ESX:Notify", Notify)`
  - `es_extended/client/functions.lua:196`: `function ESX.ShowHelpNotification(msg, thisFrame, beep, duration)`
  - `es_extended/client/functions.lua:199`: `DisplayHelpTextThisFrame("esxHelpNotification", false)`
  - `es_extended/client/functions.lua:181`: `function ESX.ShowAdvancedNotification(sender, subject, msg, textureDict, iconType, flash, saveToBrief, hudColorIndex)`

**R29. `ESX.TextUI(message, type?)` and `ESX.HideUI()` [C] use esx_textui for a persistent prompt that supports ONLY `'info'`, `'success'` and `'error'`.**
- **Types.** `'info'` is the default. Any other string, for example `'warning'`, breaks the NUI, because `types[data.type]` is undefined.
- **Call pattern.** Show the prompt once on enter and hide it on leave. Bind the E key with `xLib.interactions.register(name, onPress, condition)`, also available as `ESX.RegisterInteraction`; it shares the "esx_interact" keybind, E by default. This is the official pattern.
- Sources:
  - `es_extended/client/functions.lua:163`: `function ESX.TextUI(...)`
  - `es_extended/client/functions.lua:168`: `function ESX.HideUI()`
  - `esx_textui/TextUI.lua:5`: `local function TextUI(message, typ)`
  - `esx_textui/TextUI.lua:10`: `type = type(typ) == "string" and typ or "info",`
  - `esx_textui/nui/js/script.js:7`: `["success"]: {`
  - `esx_textui/nui/js/script.js:11`: `["error"]: {`
  - `esx_textui/nui/js/script.js:15`: `["info"]: {`
  - `esx_textui/nui/js/script.js:85`: `doc.getElementById(types[data.type]["id"]).style.display = "block";`
  - `addons/esx_joblisting/client/main.lua:45`: `ESX.TextUI(TranslateCap('access_job_center', xLib.interactions.getInteractKey()))`
  - `addons/esx_joblisting/client/main.lua:84`: `xLib.interactions.register("open_joblisting", function()`
  - `esx_lib/imports/interactions/client.lua:33`: `defaultKey = "e",`
  - `es_extended/client/compat.lua:33`: `ESX.RegisterInteraction = xLib.interactions.register`

**R30. `ESX.Progressbar(message, length?, options?)` [C] is NON-BLOCKING.**
- **Return value.** It returns `true` immediately, or `false` when a bar is already running.
- **Completion.** The result arrives only through `options.onFinish`. Cancelling with Backspace (the "cancelprog" keybind) or `ESX.CancelProgressbar()` calls `options.onCancel`.
- **Options.** `FreezePlayer`, plus `animation = {type='anim', dict, lib}` or `{type='Scenario', Scenario}`.
- **Do not** write `if ESX.Progressbar(...) then reward() end`.
- It raises when esx_progressbar is missing.
- Sources:
  - `es_extended/client/functions.lua:145`: `function ESX.Progressbar(message, length, options)`
  - `esx_progressbar/Progress.lua:35`: `local function Progressbar(message, length, Options)`
  - `esx_progressbar/Progress.lua:37`: `return false`
  - `esx_progressbar/Progress.lua:67`: `return true;`
  - `esx_progressbar/Progress.lua:24`: `CurrentProgress.onFinish()`
  - `esx_progressbar/Progress.lua:82`: `CurrentProgress.onCancel()`
  - `esx_progressbar/Progress.lua:93`: `defaultKey = "BACK",`

**R31. Build menus with esx_context through `ESX.OpenContext` [C]. `ESX.UI.Menu` still exists but is the older path.**
- **`ESX.OpenContext(position, elements, onSelect(menu, element), onClose(menu), canClose?)`**
  - `position` is `'left'`, `'center'` or `'right'` (default `'right'`). onSelect is invoked as a method call, so its signature is `(menu, element)`.
  - Element fields: `title`, `description`, `icon`, `unselectable`, `disabled`, `name`.
  - Input elements also take `input = true` and `inputType` (`'text'`, `'number'` or `'radio'`), plus `inputPlaceholder`, `inputValue`, `inputMin` and `inputMax`.
- **Related calls.** `ESX.CloseContext()`, `ESX.RefreshContext(eles, position)`, and `ESX.PreviewContext(...)`, which opens without NUI focus.
- **Official usage.** Official addons use esx_context in 20 files and `ESX.UI.Menu.Open` in only 3.
- **`ESX.UI.Menu`.** `ESX.UI.Menu.Open(type, namespace, name, data, submit(data, menu), cancel(data, menu), change, close)` still exists. It needs the menu type registered by esx_menu_default (`"default"`), esx_menu_dialog or esx_menu_list.
- Sources:
  - `es_extended/client/functions.lua:233`: `function ESX.OpenContext(...)`
  - `es_extended/client/functions.lua:234`: `return IsResourceFound('esx_context') and exports['esx_context']:Open(...)`
  - `esx_context/main.lua:14`: `function Open(position, eles, onSelect, onClose, canClose)`
  - `esx_context/main.lua:98`: `activeMenu:onSelect(ele)`
  - `esx_context/main.lua:116`: `if ele.inputType == "number" then`
  - `esx_context/main.lua:64`: `exports("Refresh", function(eles, position)`
  - `esx_context/index.html:243`: `function Open(eles, position = "right") {`
  - `esx_context/index.html:56`: `.left {`
  - `addons/esx_joblisting/client/main.lua:12`: `ESX.OpenContext("right", elements, function(menu, SelectJob)`
  - `es_extended/client/functions.lua:285`: `function ESX.UI.Menu.Open(menuType, namespace, name, data, submit, cancel, change, close)`
  - `es_extended/client/functions.lua:362`: `ESX.UI.Menu.RegisteredTypes[menuType].open(namespace, name, data)`
  - `esx_menu_default/client/main.lua:41`: `ESX.UI.Menu.RegisterType(MenuType, openMenu, closeMenu)`
  - `esx_menu_default/client/main.lua:51`: `menu.submit(data, menu)`

---

## 8. Commands and groups

**R32. `ESX.RegisterCommand(name|{names}, group|{groups}, function(xPlayer, args, showError) end, allowConsole?, suggestion?)` [S] registers a restricted command and grants it to the listed groups via ACE.**
- **Permissions.** It registers a *restricted* FiveM command and runs `add_ace group.<g> command.<name> allow` for each group.
- **The `xPlayer` argument is `false`** when the command comes from the console, and also when the player is not loaded yet.
- **Groups.**
  - The ESX groups are `'user'`, `'admin'` and `'owner'`.
  - The stored group `'superadmin'` is converted to `'admin'`.
  - `xPlayer.getGroup()` returns the group string.
  - `xPlayer.isAdmin()` is true when the ACE `command` is allowed or the group is listed in the deprecated `Config.AdminGroups`.
- Sources:
  - `es_extended/server/functions.lua:32`: `function ESX.RegisterCommand(name, group, cb, allowConsole, suggestion)`
  - `es_extended/server/functions.lua:188`: `end, true)`
  - `es_extended/server/functions.lua:192`: `ExecuteCommand(("add_ace group.%s command.%s allow"):format(v, name))`
  - `es_extended/server/functions.lua:179`: `cb(xPlayer or false, args, function(msg)`
  - `es_extended/server/functions.lua:64`: `if not command.allowConsole and playerId == 0 then`
  - `es_extended/shared/config/main.lua:81`: `{ "user", "admin", "owner" }`
  - `es_extended/server/main.lua:298`: `if result.group == "superadmin" then`
  - `es_extended/server/classes/player.lua:215`: `ExecuteCommand(("add_principal identifier.%s group.%s"):format(self.license, self.group))`
  - `es_extended/server/classes/player.lua:319`: `return self.group`
  - `es_extended/server/functions.lua:907`: `if IsPlayerAceAllowed(playerSrc --[[@as string]], "command") or GetConvar("sv_lan", "") == "true" then`
  - `es_extended/shared/config/main.lua:44`: `--- Will be removed in ESX 1.15.`
  - `esx_core/server.cfg:47`: `add_ace resource.es_extended command.add_ace allow`

**R33. With a `suggestion`, `args` becomes a NAME-keyed table that holds only arguments declaring a `type`.**
- Use `args.playerId` and `args.amount`, not `args[1]`.
- **Types.**
  - `'number'`: parsed with `tonumber`.
  - `'player'`: an xPlayer. `'me'` is accepted.
  - `'playerId'`: a number.
  - `'string'`: **rejects values that parse as a number.**
  - `'item'`: must exist in `ESX.Items`.
  - `'weapon'`: uppercased.
  - `'any'`: passed through.
  - `'merge'`: the rest of the line.
  - `'coordinate'`.
- **Validation.**
  - `validate = true` requires the exact argument count.
  - A per-argument `Validator = {validate = fn, err = msg}` adds custom checks.
  - The parser does not check sign, so `'number'` accepts negatives. Validate amounts yourself.
- Without a suggestion, `args` is the raw array of strings.
- Sources:
  - `es_extended/server/functions.lua:71`: `if #args ~= #command.suggestion.arguments then`
  - `es_extended/server/functions.lua:80`: `if v.type then`
  - `es_extended/server/functions.lua:92`: `if args[k] == "me" then`
  - `es_extended/server/functions.lua:111`: `elseif v.type == "string" then`
  - `es_extended/server/functions.lua:116`: `err = TranslateCap("commanderror_argumentmismatch_string", k)`
  - `es_extended/server/functions.lua:132`: `elseif v.type == "merge" then`
  - `es_extended/server/functions.lua:150`: `if ESX.IsFunctionReference(v.Validator?.validate) and not err then`
  - `es_extended/server/functions.lua:168`: `args = newArgs`
  - `es_extended/server/modules/commands.lua:325`: `validate = function(x) return x > 0 end,`

---

## 9. Lifecycle and data events (direction and payload)

**R34. Load, drop and logout events.**

| Event | Side and kind | Payload | Notes |
|---|---|---|---|
| `esx:playerLoaded` | [S] local | `(playerId, xPlayer, isNew)` | |
| `esx:playerLoaded` | [C] net | `(playerData, isNew, skin)` | |
| `esx:playerDropped` | [S] local | `(playerId, reason)` | Fires **before** the save and removal, so the xPlayer is still retrievable. |
| `esx:playerLogout` | [S] local | `(playerId, cb)` | Multichar relog. es_extended then sends the client net event `esx:onPlayerLogout` with no arguments. |

- Sources:
  - `es_extended/server/main.lua:371`: `TriggerEvent("esx:playerLoaded", playerId, xPlayer, isNew)`
  - `es_extended/client/modules/events.lua:7`: `RegisterNetEvent("esx:playerLoaded", function(xPlayer, _, skin)`
  - `es_extended/server/main.lua:107`: `TriggerEvent("esx:playerDropped", playerId, reason)`
  - `es_extended/server/main.lua:114`: `Core.SavePlayer(xPlayer, function()`
  - `es_extended/server/main.lua:116`: `ESX.Players[playerId] = nil`
  - `es_extended/server/main.lua:424`: `AddEventHandler("esx:playerLogout", function(playerId, cb)`
  - `es_extended/server/main.lua:426`: `TriggerClientEvent("esx:onPlayerLogout", playerId)`

**R35. Data-change events.**

| Event | Side and kind | Payload |
|---|---|---|
| `esx:setJob` | [S] local | `(src, job, lastJob)` |
| `esx:setJob` | [C] net | `(job, lastJob)` |
| `esx:setAccountMoney` | [C] net | `(account)`, the account table |
| `esx:setAccountMoney`, `esx:addAccountMoney`, `esx:removeAccountMoney` | [S] local | `(src, accountName, amount, reason)` |
| `esx:addInventoryItem`, `esx:removeInventoryItem` | [C] net | `(itemName, newCount)` |
| `esx:onAddInventoryItem`, `esx:onRemoveInventoryItem` | [S] local | `(src, itemName, newCount)` |

- **The count is the NEW TOTAL, not a delta.**
- **Name collision.** `esx:removeInventoryItem` is **also a server net event that DROPS the items on the ground as a pickup**. Never `TriggerServerEvent('esx:removeInventoryItem', ...)` to "remove" items.
- Sources:
  - `es_extended/client/modules/events.lua:245`: `ESX.SecureNetEvent("esx:setJob", function(Job)`
  - `es_extended/server/classes/player.lua:452`: `self.triggerEvent("esx:setAccountMoney", account)`
  - `es_extended/server/classes/player.lua:430`: `TriggerEvent("esx:setAccountMoney", self.source, accountName, money, reason)`
  - `es_extended/server/classes/player.lua:508`: `TriggerEvent("esx:onAddInventoryItem", self.source, item.name, item.count)`
  - `es_extended/server/classes/player.lua:509`: `self.triggerEvent("esx:addInventoryItem", item.name, item.count)`
  - `es_extended/client/modules/events.lua:174`: `ESX.UI.ShowInventoryItemNotification(true, v.label, count - v.count)`
  - `es_extended/client/modules/events.lua:175`: `ESX.PlayerData.inventory[k].count = count`
  - `es_extended/server/main.lua:552`: `RegisterNetEvent("esx:removeInventoryItem", function(itemType, itemName, itemCount)`
  - `es_extended/server/main.lua:576`: `ESX.CreatePickup("item_standard", itemName, itemCount, pickupLabel, playerId)`

**R36. Death, spawn and other events.**
- **`esx:onPlayerDeath`** fires as a client-local event **and** as a server net event, carrying `data = {victimCoords, killedByPlayer, deathCause, killerServerId, killerClientId, distance}`.
  - The data is **client-supplied**, so treat it as untrusted on the server.
  - A server handler must `RegisterNetEvent('esx:onPlayerDeath')`.
- **`esx:onPlayerSpawn`** fires client-locally and as a server net event, with no arguments.
- **Other events.** `esx:setGroup` ([S] `(src, group, lastGroup)`, [C] `(group, lastGroup)`) and `esx:playerSaved` ([S] `(playerId, xPlayer)`).
- **SecureNetEvent.** `ESX.SecureNetEvent(name, fn)` [C] is RegisterNetEvent that ignores locally triggered calls. es_extended uses it for its own client events.
- Sources:
  - `es_extended/client/modules/death.lua:28`: `TriggerEvent("esx:onPlayerDeath", data)`
  - `es_extended/client/modules/death.lua:29`: `TriggerServerEvent("esx:onPlayerDeath", data)`
  - `es_extended/client/modules/death.lua:24`: `killerServerId = self.killerServerId,`
  - `addons/esx_ambulancejob/server/main.lua:189`: `RegisterNetEvent('esx:onPlayerDeath')`
  - `es_extended/client/modules/events.lua:14`: `TriggerServerEvent("esx:onPlayerSpawn")`
  - `es_extended/server/common.lua:5`: `RegisterNetEvent("esx:onPlayerSpawn", function()`
  - `es_extended/server/classes/player.lua:311`: `TriggerEvent("esx:setGroup", self.source, self.group, lastGroup)`
  - `es_extended/client/functions.lua:27`: `if source == '' then`

---

## 10. Status: hunger and thirst

**R37. esx_status values run from 0 to 1,000,000 (`Config.StatusMax`), and the client owns them.**
- **Change status from the server.** Use `TriggerClientEvent('esx_status:add'|'esx_status:remove'|'esx_status:set', src, 'hunger'|'thirst', amount)`. esx_basicneeds adds 200000 for bread.
- **Client-local events.**
  - `esx_status:onTick` fires every `Config.TickTime` (1000 ms) with an array of `{name, val, percent}`.
  - `TriggerEvent('esx_status:getStatus', name, function(status) ... end)` returns a status object with `status.val` and `status.getPercent()`.
- **Server-local read.** `TriggerEvent('esx_status:getStatus', src, name, function(status) end)` returns only the client's last sync, which arrives every 30 s through the **client-authoritative** net event `esx_status:update`.
- **New statuses.** Register on the client inside `esx_status:loaded` with `TriggerEvent('esx_status:registerStatus', name, default, color, visibleFn, tickFn)`.
- Sources:
  - `addons/esx_status/config.lua:3`: `Config.StatusMax      = 1000000`
  - `addons/esx_status/config.lua:4`: `Config.TickTime       = 1000`
  - `addons/esx_status/config.lua:5`: `Config.UpdateInterval = 30000`
  - `addons/esx_status/client/main.lua:186`: `if ESX.PlayerLoaded then TriggerServerEvent('esx_status:update', GetStatusData(true)) end`
  - `addons/esx_status/client/main.lua:112`: `RegisterNetEvent('esx_status:add', function(name, val)`
  - `addons/esx_status/client/main.lua:127`: `RegisterNetEvent('esx_status:remove', function(name, val)`
  - `addons/esx_status/client/main.lua:97`: `RegisterNetEvent('esx_status:set', function(name, val)`
  - `addons/esx_status/client/main.lua:90`: `TriggerEvent('esx_status:onTick', data)`
  - `addons/esx_status/client/main.lua:142`: `AddEventHandler('esx_status:getStatus', function(name, cb)`
  - `addons/esx_status/server/main.lua:27`: `AddEventHandler('esx_status:getStatus', function(src, statusName, cb)`
  - `addons/esx_status/server/main.lua:42`: `RegisterNetEvent('esx_status:update', function(status)`
  - `addons/esx_status/client/main.lua:62`: `TriggerEvent('esx_status:loaded')`
  - `addons/esx_status/client/main.lua:27`: `AddEventHandler('esx_status:registerStatus', function(name, default, color, visible, tickCallback)`
  - `addons/esx_basicneeds/server/main.lua:19`: `TriggerClientEvent("esx_status:add", source, statusType, itemConfig.status)`
  - `addons/esx_basicneeds/config.lua:9`: `status = 200000,`
  - `addons/esx_basicneeds/client/main.lua:35`: `TriggerEvent('esx_status:registerStatus', name, 1000000, color,`

---

## 11. Society, shared accounts, billing

**R38. Shared (society) accounts come from esx_addonaccount [S], and their methods do no validation.**
- **Getting an account.**
  - `TriggerEvent('esx_addonaccount:getSharedAccount', 'society_police', function(account) ... end)` is a synchronous local event. `account` can be `nil`.
  - Or call the export `exports.esx_addonaccount:GetSharedAccount('society_police')`.
- **Methods.** `account.money`, plus `account.addMoney(n)`, `account.removeMoney(n)` and `account.setMoney(n)`. The methods do **no validation**, return nothing, and `removeMoney` can go negative. Check `account.money >= n` first, as es_extended's society paycheck and esx_society do.
- **Shared inventories.** `esx_addoninventory` shared inventories do not exist under ox_inventory. The resource registers ox stashes and returns **before** registering its `getSharedInventory` handler.
- Sources:
  - `addons/esx_addonaccount/server/main.lua:82`: `AddEventHandler('esx_addonaccount:getSharedAccount', function(name, cb)`
  - `addons/esx_addonaccount/server/main.lua:83`: `cb(GetSharedAccount(name))`
  - `addons/esx_addonaccount/fxmanifest.lua:18`: `'GetSharedAccount',`
  - `addons/esx_addonaccount/server/classes/addonaccount.lua:14`: `function self.removeMoney(amount)`
  - `addons/esx_addonaccount/server/classes/addonaccount.lua:15`: `self.money = self.money - amount`
  - `es_extended/server/modules/paycheck.lua:27`: `if account.money >= salary then -- does the society money to pay its employees?`
  - `addons/esx_society/server/main.lua:264`: `if account.money >= amount then`
  - `addons/esx_addoninventory/server/main.lua:1`: `if ESX.GetConfig().OxInventory then`
  - `addons/esx_addoninventory/server/main.lua:9`: `exports.ox_inventory:RegisterStash(stash.name, stash.label, 100, 200000, stash.shared == 0 and true or false, jobStash)`
  - `addons/esx_addoninventory/server/main.lua:114`: `AddEventHandler('esx_addoninventory:getSharedInventory', function(name, cb)`

**R39. Societies are named `society_<job>`, registered by each job resource, and their boss menu is restricted to boss grades.**
- **Registration.**
  - `TriggerEvent('esx_society:registerSociety', 'police', label, 'society_police', 'society_police', 'society_police', {type = 'public'})`;
  - or `exports.esx_society:registerSociety(...)`.
- **Lookup.** `exports.esx_society:GetSociety(name)`, or `TriggerEvent('esx_society:getSociety', name, cb)`.
- **Boss menu.** [C] `TriggerEvent('esx_society:openBossMenu', 'police', function(data, menu) ... end, options)`. The server grants access only when `Config.BossGrades[job.grade_name]` is set (default `'boss'`) **and** the player belongs to that job.
- Sources:
  - `addons/esx_policejob/server/main.lua:8`: `TriggerEvent('esx_society:registerSociety', 'police', TranslateCap('society_police'), 'society_police', 'society_police', 'society_police', {type = 'public'})`
  - `addons/esx_society/server/main.lua:212`: `exports("registerSociety", registerSociety)`
  - `addons/esx_society/server/main.lua:191`: `exports("GetSociety", GetSociety)`
  - `addons/esx_society/server/main.lua:218`: `AddEventHandler('esx_society:getSociety', function(name, cb)`
  - `addons/esx_society/client/main.lua:415`: `AddEventHandler('esx_society:openBossMenu', function(society, close, options)`
  - `addons/esx_society/server/main.lua:107`: `return job and society and job.name == society.name and Config.BossGrades[job.grade_name] and true or false`
  - `addons/esx_society/config.lua:22`: `['boss'] = true,`

**R40. Send bills with esx_billing's `sendBill` net event from the client, or with its exports from the server.**
- **From the client.** `TriggerServerEvent('esx_billing:sendBill', targetServerId, 'society_<job>', label, amount)`. The server accepts **only society bills** issued by that job's members, and checks:
  - grade `>= Config.MinimumBillingGrade` (1);
  - target within 10 m;
  - a 3 s cooldown;
  - an amount from 1 to 100000;
  - a daily quota.
- **Player-to-player bills.** The net event rejects them.
- **From the server.** `exports.esx_billing:BillPlayer(targetId, senderIdentifier, sharedAccountName, label, amount)` or `BillPlayerByIdentifier(...)`. Both return an insert id or `false`.
- Sources:
  - `addons/esx_billing/server/main.lua:143`: `RegisterNetEvent('esx_billing:sendBill', function(targetId, sharedAccountName, label, amount)`
  - `addons/esx_billing/server/main.lua:40`: `return sharedAccountName:match('^society_([%w_]+)$')`
  - `addons/esx_billing/server/main.lua:57`: `if not jobName then return false end`
  - `addons/esx_billing/server/main.lua:63`: `local minimumGrade = tonumber(minimumGrades[jobName]) or tonumber(Config.MinimumBillingGrade) or 1`
  - `addons/esx_billing/server/main.lua:162`: `if not isNearPlayer(src, xTarget.src) then return end`
  - `addons/esx_billing/server/main.lua:14`: `if amount < 1 or amount > maxAmount then`
  - `addons/esx_billing/config.lua:6`: `Config.MaxBillAmount = 100000`
  - `addons/esx_billing/server/main.lua:186`: `exports("BillPlayer", billPlayer)`
  - `addons/esx_billing/server/main.lua:193`: `exports("BillPlayerByIdentifier", billPlayerByIdentifier)`

---

## 12. Vehicles

**R41. Spawn vehicles with `ESX.Game.SpawnVehicle` on the client or `ESX.OneSync.SpawnVehicle` on the server.**
- **[C] `ESX.Game.SpawnVehicle(model, coords, heading, cb?(vehicle), networked?)`**
  - `model` is a name or a hash. `networked` defaults to `true`.
  - It **raises** when `coords` is more than 424 units from the player.
  - Without `cb` it blocks and returns the entity.
- **[S] `ESX.OneSync.SpawnVehicle(model, coords, heading, props, cb?(netId), vehicleType?)`**
  - It uses `CreateVehicleServerSetter` and returns or calls back with a **netId**.
  - It needs a player online to detect the vehicle type, otherwise it raises, unless you pass `vehicleType`.
  - `props` are applied by the owning client through the `VehicleProperties` state bag.
  - The official vehicle shop uses it with `{plate = plate}`.
- Sources:
  - `es_extended/client/compat.lua:42`: `ESX.Game.SpawnVehicle = xLib.game.spawnVehicle`
  - `esx_lib/imports/game/client.lua:68`: `function xLib.game.spawnVehicle(vehicleModel, coords, heading, cb, networked)`
  - `esx_lib/imports/game/client.lua:83`: `if dist > 424 then -- Onesync infinity Range (https://docs.fivem.net/docs/scripting-reference/onesync/)`
  - `esx_lib/imports/game/client.lua:124`: `return Citizen.Await(promise)`
  - `es_extended/server/modules/onesync.lua:10`: `function ESX.OneSync.SpawnVehicle(vehicleModel, coords, heading, vehicleProperties, cb, vehicleType)`
  - `es_extended/server/modules/onesync.lua:45`: `return reject("No players online to check vehicle type! Alternatively, you can specify the vehicle type manually.")`
  - `es_extended/server/modules/onesync.lua:48`: `local createdVehicle = CreateVehicleServerSetter(vehicleModel, vehicleType, coords.x, coords.y, coords.z, heading)`
  - `es_extended/server/modules/onesync.lua:68`: `Entity(createdVehicle).state:set("VehicleProperties", vehicleProperties, true)`
  - `es_extended/client/modules/events.lua:152`: `if NetworkGetEntityOwner(vehicle) ~= ESX.playerId then`
  - `addons/esx_vehicleshop/server/main.lua:317`: `ESX.OneSync.SpawnVehicle(joaat(model), Config.Zones.ShopOutside.Pos, Config.Zones.ShopOutside.Heading,{plate = plate}, function(vehicle)`

**R42. Save and restore vehicles with `ESX.Game.GetVehicleProperties` and `SetVehicleProperties` [C]. Generate plates on the server.**
- **Properties.**
  - `GetVehicleProperties(vehicle)` returns a table, or `nil` when the entity does not exist.
  - The table holds model, plate (trimmed), plateIndex, health, fuel and dirt, colours, extras and every mod.
  - Restore it with `SetVehicleProperties(vehicle, props)`.
- **Plates.**
  - Keep plates at 8 characters or fewer; the vehicle shop rejects anything longer. `owned_vehicles.plate` is `varchar(12)`.
  - Trim and uppercase plates before comparing them.
  - Generate plates on the server and check uniqueness in `owned_vehicles`, as the vehicle shop does. A client export `exports['esx_vehicleshop']:GeneratePlate()` also exists.
- **Owned vehicles.** [S] `ESX.CreateExtendedVehicle(owner, plate, coords_vector4)` spawns a **stored** `owned_vehicles` row.
- Sources:
  - `es_extended/client/compat.lua:57`: `ESX.Game.GetVehicleProperties = xLib.game.getVehicleProperties`
  - `esx_lib/imports/game/client.lua:268`: `if not DoesEntityExist(vehicle) then`
  - `esx_lib/imports/game/client.lua:333`: `plate = trim(GetVehicleNumberPlateText(vehicle)),`
  - `esx_lib/imports/game/client.lua:421`: `function xLib.game.setVehicleProperties(vehicle, props)`
  - `addons/esx_vehicleshop/server/main.lua:30`: `if plate == "" or #plate > 8 then`
  - `addons/esx_vehicleshop/server/main.lua:40`: `local owned = MySQL.scalar.await('SELECT plate FROM owned_vehicles WHERE plate = ?', {plate})`
  - `addons/esx_vehicleshop/fxmanifest.lua:30`: `export 'GeneratePlate'`
  - `esx_core/[SQL]/legacy.sql:347`: `varchar(12) NOT NULL,`
  - `es_extended/server/functions.lua:969`: `function ESX.CreateExtendedVehicle(owner, plate, coords)`
  - `es_extended/server/classes/vehicle.lua:27`: `assert(type(coords) == "vector4", "Expected 'coords' to be a vector4")`

---

## 13. Utility

**R43. Proximity helpers and small utilities.**
- **Closest player [C].** `ESX.Game.GetClosestPlayer(coords?)` returns `(playerIndex, distance)`, or `(-1, -1)` when there is no one.
  - The index is a **client player index**: convert it with `GetPlayerServerId()` before sending it to the server.
  - Official check: `closestPlayer ~= -1 and closestDistance <= 3.0`.
- **Nearby vehicles and players [C].** `ESX.Game.GetClosestVehicle(coords?, modelFilter?)` returns `(vehicle, distance)`, and `ESX.Game.GetPlayersInArea(coords, maxDistance)` returns player indexes.
- **Closest player [S].** `ESX.OneSync.GetClosestPlayer(srcOrCoords, maxDistance?, ignore?, bucket?)` returns `{id, ped = netId, coords, dist}`; `GetPlayersInArea` returns a list of those tables.
- **3D text [C].** `ESX.Game.Utils.DrawText3D(coords, text, size?, font?)` must be called every frame.
- **Maths.**
  - `ESX.Math.Round(v, decimals?)` uses floor(x+0.5) and **raises on non-numbers**.
  - `ESX.Math.GroupDigits(v)` uses es_extended's locale separator, `","` in English.
- **Other helpers.**
  - `ESX.GetConfig(key?)` returns es_extended's Config.
  - `ESX.SetTimeout(ms, cb)` returns an id, and `ESX.ClearTimeout(id)` cancels it.
  - `ESX.Streaming.RequestModel(model, cb?)` blocks until the model loads, and returns `nil` for models not in the cdimage.
- Sources:
  - `esx_lib/imports/entity/client.lua:9`: `local closestEntity, closestEntityDistance, filteredEntities = -1, -1, nil`
  - `esx_lib/imports/game/client.lua:212`: `return xLib.entity.closest(xLib.game.getPlayers(true, true), true, coords, nil)`
  - `addons/esx_policejob/client/main.lua:278`: `if closestPlayer ~= -1 and closestDistance <= 3.0 then`
  - `esx_inventory/client/main.lua:168`: `TriggerServerEvent("esx:giveInventoryItem", GetPlayerServerId(closestPlayer), itemType, itemName, qty)`
  - `es_extended/client/compat.lua:52`: `ESX.Game.GetClosestVehicle = xLib.game.getClosestVehicle`
  - `esx_lib/imports/onesync/server.lua:51`: `result[count] = { id = xPlayer.source, ped = NetworkGetNetworkIdFromEntity(entity), coords = coords, dist = dist }`
  - `es_extended/client/functions.lua:451`: `function ESX.Game.Utils.DrawText3D(coords, text, size, font)`
  - `esx_lib/imports/math/shared.lua:231`: `return math.floor(value + 0.5)`
  - `esx_lib/imports/math/shared.lua:242`: `return left .. (num:reverse():gsub("(%d%d%d)", "%1" .. TranslateCap("locale_digit_grouping_symbol")):reverse()) .. right`
  - `es_extended/locales/en.lua:133`: `["locale_digit_grouping_symbol"] = ",",`
  - `es_extended/shared/functions.lua:33`: `function ESX.GetConfig(key)`
  - `es_extended/shared/compat.lua:6`: `ESX.SetTimeout = xLib.timeout.setTimeout`
  - `esx_lib/imports/streaming/client.lua:10`: `if not IsModelInCdimage(modelHash) then return end`

---

## 14. Database

**R44. Use oxmysql only, loaded through `'@oxmysql/lib/MySQL.lua'` in `server_scripts`, with `?` placeholders.**
- es_extended itself depends on `oxmysql`.
- **Calls the official code uses.**
  - `MySQL.query.await`: rows
  - `MySQL.single.await`: one row or `nil`
  - `MySQL.scalar.await`: first column or `nil`
  - `MySQL.update.await`: affected rows
  - `MySQL.insert.await`: insert id
  - `MySQL.prepare(.await)` and `MySQL.transaction(.await)`, plus the callback forms such as `MySQL.insert(sql, params, function(id) end)`
- **Across the corpus:** 37 `query.await`, 39 `update.await`, 33 `scalar.await`, 6 `insert.await` and 5 `single.await` calls.
- **Legacy APIs.** The legacy `MySQL.Async.*` appears once, in esx_addoninventory. mysql-async and ghmattimysql: not found.
- Sources:
  - `es_extended/fxmanifest.lua:22`: `'@oxmysql/lib/MySQL.lua',`
  - `es_extended/server/functions.lua:797`: `local items = MySQL.query.await("SELECT * FROM items")`
  - `addons/esx_vehicleshop/server/main.lua:40`: `local owned = MySQL.scalar.await('SELECT plate FROM owned_vehicles WHERE plate = ?', {plate})`
  - `addons/esx_addoninventory/server/main.lua:101`: `MySQL.Async.execute('INSERT INTO addon_inventory (name, label, shared) VALUES (@name, @label, @shared)', {`

**R45. Know the core schema, and never write a loaded player's ESX-owned `users` columns directly.**
- **Tables.**
  - `users`: identifier, accounts (JSON), job, job_grade, group, inventory, loadout, metadata, position.
  - `items`.
  - `jobs`: name, label, type, whitelisted.
  - `job_grades`.
  - `owned_vehicles`: owner, plate, vehicle (JSON props), type, job, stored, parking, pound.
- **In-memory state wins.** ESX periodically writes its in-memory state over those columns (`Core.SavePlayer`, every 10 minutes and on drop), so a direct SQL write for a loaded player is overwritten. Use xPlayer methods instead.
- Sources:
  - `es_extended/es_extended.sql:14`: `LONGTEXT NULL DEFAULT NULL,`
  - `es_extended/es_extended.sql:18`: `INT NULL DEFAULT 0,`
  - `esx_core/[SQL]/legacy.sql:239`: `varchar(50) NOT NULL DEFAULT 'civ',`
  - `es_extended/server/functions.lua:209`: `function Core.SavePlayer(xPlayer, cb)`
  - `es_extended/server/functions.lua:216`: `json.encode(xPlayer.getAccounts(true)),`
  - `es_extended/server/common.lua:16`: `local interval <const> = 10 * 60 * 1000`
  - `es_extended/server/main.lua:114`: `Core.SavePlayer(xPlayer, function()`

---

## 15. Security patterns

**R46. Follow the official server-side handler pattern, in this order:**
1. `local source = source`, then fetch the player and return early when it is missing.
2. Validate type and range: `tonumber`, round, `>= 1`, a maximum.
3. Check the job, and duty as `job.onDuty ~= false`.
4. Check **distance with server-side coordinates**: `GetEntityCoords(GetPlayerPed(src))` or `xPlayer.getCoords(true)`. ESX requires OneSync.
5. Take **prices and rewards from server config**. Compare the client total only as a sanity check.
6. Check the balance before removing money, and `canCarryItem` before adding items.
7. Refund when the add fails.
8. Apply cooldowns.

- Sources:
  - `addons/esx_society/server/main.lua:239`: `local source = source`
  - `addons/esx_policejob/server/main.lua:16`: `local function getValidCount(count)`
  - `addons/esx_policejob/server/main.lua:198`: `if not isPolice(sourceXPlayer) or not targetXPlayer or not isNearPlayer(source, target, 5.0) or not cuffedPlayers[tonumber(target)] then`
  - `addons/esx_policejob/server/main.lua:71`: `return #(GetEntityCoords(sourcePed) - GetEntityCoords(targetPed)) <= distance`
  - `es_extended/server/main.lua:443`: `if not sourceXPlayer or not targetXPlayer or distance > Config.DistanceGive then`
  - `es_extended/server/main.lua:172`: `if not isEnhanced and (oneSyncState == "off" or oneSyncState == "legacy") then`
  - `addons/esx_shops/server/modules/validation.lua:111`: `local exists, serverPrice, label = GetItemFromShop(itemName, zone)`
  - `addons/esx_shops/server/modules/validation.lua:122`: `serverTotal = serverTotal + (serverPrice * quantity)`
  - `addons/esx_shops/server/modules/validation.lua:146`: `if math.abs(serverTotal - clientTotal) > Config.PriceTolerance then`
  - `addons/esx_shops/server/modules/transactions.lua:24`: `if not ValidatePlayerDistance(source, zone) then`
  - `addons/esx_shops/server/modules/transactions.lua:77`: `RefundMoney(xPlayer, paymentMethod, actualTotal)`
  - `addons/esx_billing/server/main.lua:159`: `if BillingCooldowns[src] and now - BillingCooldowns[src] < cooldown then return end`
  - `addons/esx_joblisting/server/main.lua:41`: `if not ESX.DoesJobExist(job, 0) then`
  - `addons/esx_joblisting/server/main.lua:45`: `if xPlayer and IsJobAvailable(job) and IsNearCentre(source) then`
  - `addons/esx_jobs/server/main.lua:14`: `local distance = #(xPlayer.getCoords(true) - data.zoneCoords)`
  - `es_extended/server/classes/player.lua:256`: `coordinates = (heading and vector4(entityCoords.x, entityCoords.y, entityCoords.z, entityHeading) or entityCoords)`

**R47. Anti-patterns that appear in official code. Do NOT copy them.**
- **esx_status trusts the client.** `esx_status:update` stores whatever status the client sends.
- **esx_jobs trusts client choices.** `esx_jobs:caution` lets the client choose the deposit amount, and echoes a client-chosen spawn point and vehicle back.
- **es_extended ammo transfer.** The ammo branch of `esx:giveInventoryItem` never rejects a negative `itemCount`. Its only check is `weapon.ammo >= itemCount`, so a negative transfer moves ammo the other way.
- **esx_ambulancejob splits check and debit across two client calls.** The balance check is a separate callback (`esx_ambulancejob:checkBalance`). The debit is a client-triggered net event (`esx_ambulancejob:payFine`) that does not re-check, so the client decides whether to pay at all and the bank can go negative. Do the check and the debit in one server handler.
- **esx_holdup (legacy 1.9.1).** It starts a robbery and pays out with no server-side proximity check.
- **Death data.** `esx:onPlayerDeath` data is client-supplied (R36).
- Sources:
  - `addons/esx_status/server/main.lua:48`: `xPlayer.set('status', status)`
  - `addons/esx_jobs/server/main.lua:108`: `if cautionAmount <= Config.MaxCaution and cautionAmount >= 0 then`
  - `addons/esx_jobs/server/main.lua:114`: `TriggerClientEvent('esx_jobs:spawnJobVehicle', xPlayer.src, spawnPoint, vehicle)`
  - `es_extended/server/main.lua:542`: `if weapon.ammo >= itemCount then`
  - `addons/esx_ambulancejob/server/main.lua:346`: `cb(bankBalance >= Config.EarlyRespawnFineAmount)`
  - `addons/esx_ambulancejob/server/main.lua:350`: `AddEventHandler('esx_ambulancejob:payFine', function()`
  - `addons/esx_ambulancejob/server/main.lua:355`: `xPlayer.removeAccountMoney('bank', fineAmount, "Respawn Fine")`
  - `esx_holdup/server/main.lua:21`: `AddEventHandler('esx_holdup:robberyStarted', function(currentStore)`
  - `esx_holdup/server/main.lua:49`: `xPlayer.addAccountMoney('black_money', store.reward, "Robbery")`
  - `esx_holdup/fxmanifest.lua:8`: `legacyversion '1.9.1'`

**R48. Across resources, `type(fn) == 'function'` is FALSE for ESX and xPlayer functions. Use `ESX.IsFunctionReference(v)`.**
- **Why.** These functions arrive as function-reference tables that carry a `__call` metamethod.
- **Applies to:**
  - every `ESX.*` function, such as `ESX.RefreshJob`. esx_society probes those with `ESX.IsFunctionReference`.
  - every method of an xPlayer obtained with `ESX.GetPlayerFromId` or `GetExtendedPlayers`.
- **The one exception.** `ESX.Player(src)` StaticPlayer methods are real local closures created by imports.lua's `__index`, so `type(...) == 'function'` happens to be true for them. esx_weaponshop and esx_banking rely on that.
  - Do not copy their `type(...)` check onto a `GetPlayerFromId` xPlayer: the paid branch would silently never run.
  - `ESX.IsFunctionReference` accepts both kinds.
- Sources:
  - `addons/esx_society/server/main.lua:87`: `if ESX.IsFunctionReference(ESX.RefreshJob) and ESX.RefreshJob(job) then`
  - `es_extended/imports.lua:115`: `return exports.es_extended:RunStaticPlayerMethod(self.src, method, ...)`
  - `addons/esx_weaponshop/server/functions.lua:5`: `local xPlayer = ESX.Player(source)`
  - `addons/esx_weaponshop/server/functions.lua:116`: `elseif type(xPlayer.removeMoney) == 'function' then`
  - `addons/esx_banking/server/main.lua:40`: `return ESX.Player(playerId)`
  - `addons/esx_banking/server/main.lua:104`: `if not xPlayer or type(xPlayer.removeAccountMoney) ~= "function" then`
  - `es_extended/shared/functions.lua:175`: `function ESX.IsFunctionReference(val)`
  - `es_extended/shared/functions.lua:178`: `return typeVal == "function" or (typeVal == "table" and type(getmetatable(val)?.__call) == "function")`
  - `addons/esx_adminmenu/server/helpers.lua:89`: `--- ESX arrives through exports["es_extended"]:getSharedObject(), so every`
  - `addons/esx_adminmenu/server/helpers.lua:91`: `--- reference*: a table carrying a __call metamethod, not a real function.`
  - `addons/esx_adminmenu/server/helpers.lua:93`: `--- must never be used to probe them.`

---

## 16. Deprecated, removed or renamed things a 2019–2022 ESX 1.x model gets wrong

The "Then" column describes 1.x as recalled; this corpus contains only 1.15.x. Each row's "Now" is verified.

| Then (1.x habit) | Now (1.15.2, verified) | Source |
|---|---|---|
| `TriggerEvent('esx:getSharedObject', cb)` plus a wait loop | Still handled as a local event, but unused by any official resource. Use imports or the export (R3, R4). | `es_extended/shared/main.lua:7`: `AddEventHandler("esx:getSharedObject", function(cb)` |
| Client events `esx:addWeapon`, `esx:removeWeapon`, `esx:addWeaponComponent`, `esx:setWeaponAmmo` | **Removed.** The handlers raise "Has Been Removed". Use xPlayer methods. | `es_extended/client/modules/events.lua:236`: `error("event ^5'esx:removeWeapon'^1 Has Been Removed. Please use ^5xPlayer.removeWeapon^1 Instead!")` |
| `esx:spawnVehicle` server callback | Deprecated warning. Use `ESX.OneSync.SpawnVehicle`. | `es_extended/server/main.lua:750`: `print('[^3WARNING^7] esx:spawnVehicle callback is deprecated and will be removed in a future update.')` |
| `ESX.UI.HUD.*` (built-in HUD) | **Not found** in es_extended. Removed. | (searched `ESX.UI.HUD`: 0 hits) |
| `ESX.SavePlayer` / `ESX.SavePlayers` | **Not found** on ESX. Internal `Core.SavePlayer` only. | `es_extended/server/functions.lua:209`: `function Core.SavePlayer(xPlayer, cb)` |
| `xPlayer.getBank/addBank/removeBank/getQuantity/getMissingAccounts/getPermissions` | **Not found** (0 hits). Use `getAccount('bank').money`, `add/removeAccountMoney('bank', …)`, `getInventoryItem(n).count`, `getGroup()`. | (searched: 0 hits) |
| A `'cash'` account | Does not exist. Use `'money'` (R12). | `es_extended/shared/config/main.lua:24`: `money = {` |
| `superadmin` group | Converted to `admin` at load and on `/setgroup`. | `es_extended/server/main.lua:299`: `userData.group = "admin"` |
| `Config.AdminGroups` | Deprecated in favour of `Config.CommandPermissions`. It says "Will be removed in ESX 1.15" yet is still present in 1.15.2. | `es_extended/shared/config/main.lua:44`: `--- Will be removed in ESX 1.15.` |
| `ESX.ShowNotification(msg)` as a GTA feed toast | Now the esx_notify NUI with `(msg, type, length, title, position)`. Raises if esx_notify is missing (R27). | `es_extended/client/functions.lua:160`: `return IsResourceFound('esx_notify') and exports['esx_notify']:Notify(notifyType or "info", length or 5000, message, title, position)` |
| `ESX.TriggerServerCallback` / `ESX.RegisterServerCallback` everywhere | Still work. Official addons switched to `xLib.callback*` (R25, R26). | `es_extended/client/modules/callback.lua:8`: `return xLib.callback(eventName, false, callback, ...)` |
| `ESX.UI.Menu.Open('default', …)` menus | Still available through esx_menu_default. Official addons use esx_context (R31). | `esx_menu_default/client/main.lua:1`: `local GUI, MenuType, OpenedMenus, CurrentNameSpace = {}, "default", 0, nil` |
| `esx_basicneeds:onEat` / `onDrink` | Deprecated with a warning. Use `esx_basicneeds:onUse`. | `addons/esx_basicneeds/client/main.lua:106`: `RegisterNetEvent('esx_basicneeds:onEat', function(propName)` |
| `ESX.GetPlayers()` meaning "loaded ESX players" | It is the native `GetPlayers`: string ids, including unloaded players (R10). | `es_extended/server/functions.lua:292`: `ESX.GetPlayers = GetPlayers` |
| Weapons in `loadout` with ox_inventory | Weapons are ox items. The xPlayer weapon methods do nothing (R20). | `es_extended/server/classes/overrides/oxinventory.lua:393`: `addWeapon = emptyMethod,` |
| OneSync optional | OneSync is required: connections are refused when it is off or set to legacy. | `es_extended/server/main.lua:172`: `if not isEnhanced and (oneSyncState == "off" or oneSyncState == "legacy") then` |

---

## Not found or not verifiable in this corpus

These are deliberately **not** stated as rules above.

- **ox_inventory return values** (`AddItem`, `RemoveItem`, `GetItem`, `CanCarryItem`). es_extended only forwards them, and ox_inventory is not in the corpus. The only evidence is that esx_shops treats AddItem's first return value as success.
- **A dedicated duty setter** (`xPlayer.setDuty`, `toggleDuty`, …): not found. Use `setJob(name, grade, bool)`.
- **The exact FiveM serialisation of the ESX object across resources.** The corpus only shows the adminmenu comment (R48) and that consumers re-fetch through functions (R10). It is a corollary, not a cited fact, that **fields** read from an `ESX.GetPlayerFromId` result can go stale after a mutation in the same handler. Re-read them through methods (`getJob()`, `getAccount()`), or use `ESX.Player(src)`.
- **`ESX.GetPlayerData` / `PlayerData` field `ped`:** it is set on the client by es_extended's spawn handling, not by the server payload. Observed in `es_extended/client/modules/events.lua:64-67`; it is not part of `esx:playerLoaded`.
- **lib.callback / ox_lib:** not part of ESX. esx_lib provides the ox_lib-style `xLib.callback` instead (R26).
- **TextUI `'warning'` type:** not supported (R29).

---

## The 10 rules a generator most often gets wrong

1. **R14 / R15.** Treating `removeAccountMoney` or `removeMoney` as a balance check, or branching on its return value. It has no balance check, returns `true` on the default inventory and `nil` under ox_inventory. Check `getAccount(name).money` or `getMoney()` first.
2. **R13 / R17 / R18 / R33.** Passing client values straight in:
   - account add/remove and `removeInventoryItem` raise on `<= 0` or on non-numbers (default inventory);
   - ox_inventory's account overrides silently ignore amounts below 1;
   - fractions round to 0;
   - `addInventoryItem` accepts negative counts and ignores weight.

   Always apply `tonumber`, floor, `>= 1` and a maximum, and call `canCarryItem`.
3. **R27 / R28 / R29.** Notification signatures and types.
   - `ESX.ShowNotification(msg, type, length, title, position)` with `info`, `success`, `error` or `warning`.
   - The raw export is `Notify(type, length, msg, …)`.
   - `ESX.TextUI` supports only `info`, `success` and `error`.
   - Both raise if their resource is missing.
4. **R30.** Treating `ESX.Progressbar` as blocking. It returns immediately; put the logic in `onFinish` and `onCancel`, and still validate on the server.
5. **R25 / R26.** Callback shape. Use `(source, cb, ...)` and call `cb` on every path. On the client use `ESX.TriggerServerCallback(name, cb, ...)` or `ESX.AwaitServerCallback`. Official 1.15 code uses `xLib.callback*`.
6. **R22 / R23 / R24 / R9.** Job details.
   - `xPlayer.job.grade` is a number, but `ESX.Jobs` grades are keyed by string.
   - `setJob` silently ignores an invalid job, so call `ESX.DoesJobExist` first.
   - Duty is `job.onDuty ~= false`.
   - `GetExtendedPlayers('job', 'police')` ignores duty.
7. **R3 / R4 / R7.** Bootstrapping. Use `'@esx_lib/imports.lua'` and then `'@es_extended/imports.lua'`, not the `esx:getSharedObject` wait loop. Load `@es_extended/locale.lua` before `locales/*.lua`, and define `Config.Locale`.
8. **R15 / R19 / R20 / R38.** Ignoring ox_inventory differences:
   - weapons are items, so `addWeapon` is a no-op;
   - account functions return `nil`;
   - esx_addoninventory shared inventories do not exist;
   - items are defined in ox_inventory, not in SQL.
9. **R6 / R48.** Handles and function checks.
   - `ESX.Player(src)` exposes only methods: no `.job`, and it needs a numeric id.
   - `type(x) == 'function'` is false for `ESX.*` functions and for `GetPlayerFromId` xPlayer methods; use `ESX.IsFunctionReference`.
10. **R35 / R36 / R12.** Event direction and payload.
    - Client `esx:addInventoryItem` carries the new total, not the delta.
    - `TriggerServerEvent('esx:removeInventoryItem')` drops a pickup on the ground.
    - `esx:onPlayerDeath` data is client-supplied.
    - The account is `'money'`, never `'cash'`.
