# Qbox (qbx_core) + ox stack: verified API fact sheet for code generation

Every rule below cites the source line(s) it comes from. "Not found" means the corpus was searched and the thing does not exist there. It never means "probably exists".

## Sources

| Repo (local shallow clone) | Commit | Version / note |
|---|---|---|
| `Qbox-project/qbx_core` | `1825a3c` (2026-09-30) | qbx_core **1.24.0** (`fxmanifest.lua:7`) |
| `Qbox-project/qbox-docs` | `260c0ec` (2026-09-24) | official Qbox docs (docs.qbox.re) |
| `Qbox-project/txAdminRecipe` | `7fabe1f` (2026-09-26) | official server recipe (what a stock Qbox server installs) |
| `communityox/ox_lib` | `a8bf225` (2026-02-20) | ox_lib **3.32.3** |
| `communityox/ox_inventory` | `89736ce` (2026-04-02) | ox_inventory **2.45.0** |
| `communityox/ox_target` | `3e676ad` (2026-02-19) | ox_target **1.18.0** |
| `communityox/docs` | `9feeda8` (2026-04-02) | coxdocs.dev source |
| `overextended/oxmysql` | `286b8a2` (2026-10-03) | oxmysql **2.14.2** (the only oxmysql clone in the corpus) |
| `overextended/ox_lib` / `ox_inventory` / `ox_target` | `66906c5` / `488aa6d` / `bf03d52` | 3.40.0 / 2.48.0 / 1.18.1, used only to diff against communityox |
| `overextended/ox_fuel`, `overextended/docs` | `84f93ba`, `aec4415` | ox_fuel (no communityox clone), overextended.dev docs |

Other qbx resources cited, at their cloned commits: qbx_vehiclekeys `898783c`, qbx_management `8e69130`, qbx_hud `bda039d`, qbx_garbagejob `0702c5d`, qbx_taxijob `f386f56`, qbx_policejob `7fa438f` (identical to qbx_police), qbx_crypto `f0a0a8f`, qbx_smallresources `2d295d2`, qbx_ambulancejob `0c2ca3c`, qbx_properties `9bbdb43`, qbx_medical `b5649d2`, qbx_jewelery `1cce647`, qbx_drugs `997e5aa`, qbx_customs `31d6c96`, qbx_towjob `b396db0`, qbx_adminmenu `0dcce39`, qbx_vehicleshop `9502c64`, qbx_phone `d797c2c`.

**Fork situation (read this first).** The task brief calls communityox "the maintained forks". The corpus contradicts that as of these clones. The overextended repos carry the *newer* releases (ox_lib 3.40.0 vs 3.32.3, ox_inventory 2.48.0 vs 2.45.0, ox_target 1.18.1 vs 1.18.0). The official Qbox recipe downloads ox_lib, ox_target, oxmysql, ox_doorlock, ox_inventory and ox_fuel from **overextended**, and the qbx_core README links overextended. qbx_core's code comments link coxdocs.dev (communityox docs) instead. For everything in this sheet the two forks agree, except where a rule says otherwise. See R54.

**Citation format.** `PREFIX:path:line` (or `:start-end`), then the exact quoted source text. Every quote was machine-checked against the cited line(s) after writing (whitespace-normalised substring match).
**Prefixes.** `QB:` = `corpus/Qbox-project/`, `COX:` = `corpus/communityox/`, `OVX:` = `corpus/overextended/`. Corpus root: `<corpus>/`, recreated at the pinned commits by `backend/tools/framework_corpus.py clone <corpus>`.
**Tags.** [S] = server, [C] = client, [SH] = shared.

---

## 1. Imports and manifest

**R1. [SH] Load ox_lib with `'@ox_lib/init.lua'` as the first shared script and set `lua54 'yes'`. ox_lib must already be started.**
- `init.lua` raises an error if Lua 5.4 is off, if ox_lib isn't started, or if it is loaded twice in one resource.
- It defines the globals `lib`, `cache` and `require`. `require` is ox_lib's version: it loads a module path relative to the resource, and `'@resource.module'` loads one from another resource.
- Sources:
  - `COX:ox_lib/init.lua:10-12`: `error('Lua 5.4 must be enabled in the resource manifest!', 2)`
  - `COX:ox_lib/init.lua:26-28`: `error('^1ox_lib must be started before this resource.^0', 0)`
  - `COX:ox_lib/init.lua:227-229`: `_ENV.lib = lib _ENV.cache = cache _ENV.require = lib.require`
  - `COX:docs/pages/ox_lib/Modules/Require/Shared.mdx:14`: `Modules can be loaded from external resources using`

**R2. [SH] `'@qbx_core/modules/lib.lua'` goes in `shared_scripts` *after* ox_lib. It creates the global `qbx` utility table. It is not a framework object.**
- Shared: `qbx.string.trim/capitalize`, `qbx.math.round/isFinite`, `qbx.table.size/mapBySubfield`, `qbx.array.contains`, `qbx.getVehiclePlate`, `qbx.generateRandomPlate`, `qbx.getCardinalDirection`, `qbx.armsWithoutGloves`, `qbx.duffelbagIndexes`.
- Server only: `qbx.spawnVehicle` (R44).
- Client only: `drawText2d/3d`, `getEntityAndNetIdFromBagName`, `entityStateHandler`, `deleteVehicle`, `getVehicleDisplayName/MakeName/ModName/LiveryName`, `getStreetName`, `getZoneName`, `setVehicleExtra(s)`, `resetVehicleExtras`, `isWearingGloves`, `isWearingDuffelbag`, `loadAudioBank`, and `playAudio` (deprecated).
- Do **not** include `@qbx_core/modules/utils.lua`. It is the deprecated predecessor and prints a warning when loaded.
- Sources:
  - `QB:qbox-docs/docs/resources/qbx_core/modules/lib/index.mdx:19`: ``Add `@qbx_core/modules/lib.lua` to `shared_scripts` in your fxmanifest. Make sure it's below the `@ox_lib/init.lua` script.``
  - `QB:qbx_core/modules/lib.lua:262`: `if isServer then`
  - `QB:qbx_core/modules/lib.lua:286`: `function qbx.spawnVehicle(params)`
  - `QB:qbx_core/modules/lib.lua:665`: `_ENV.qbx = qbx`
  - `QB:qbx_core/modules/utils.lua:3`: `lib.print.warn('This resource is still using the deprecated qbx_core utils!')`

**R3. [C] `'@qbx_core/modules/playerdata.lua'` goes in `client_scripts`. It creates the global `QBX.PlayerData`, which stays in sync with the server.**
- Seeded from `exports.qbx_core:GetPlayerData()`.
- Replaced on every `QBCore:Player:SetPlayerData`.
- Reset to `{}` on `QBCore:Client:OnPlayerUnload`.
- On the server the file returns immediately and does nothing.
- Sources:
  - `QB:qbox-docs/docs/resources/qbx_core/modules/playerdata.mdx:14`: ``Add `@qbx_core/modules/playerdata.lua` to `client_scripts` in your fxmanifest.``
  - `QB:qbx_core/modules/playerdata.lua:1`: `if IsDuplicityVersion() then return end`
  - `QB:qbx_core/modules/playerdata.lua:4`: `QBX.PlayerData = exports.qbx_core:GetPlayerData() or {}`
  - `QB:qbx_core/modules/playerdata.lua:11-13`: `RegisterNetEvent('QBCore:Player:SetPlayerData', function(value) QBX.PlayerData = value end)`

**R4. [S] `'@oxmysql/lib/MySQL.lua'` goes in `server_scripts` only and provides the `MySQL` global. Copy the manifest shape of the official resources.**
- Template:
  ```lua
  fx_version 'cerulean'
  game 'gta5'
  lua54 'yes'
  ox_lib 'locale'
  shared_scripts { '@ox_lib/init.lua', '@qbx_core/modules/lib.lua' }
  client_scripts { '@qbx_core/modules/playerdata.lua', 'client/*.lua' }
  server_scripts { '@oxmysql/lib/MySQL.lua', 'server/*.lua' }
  files { 'locales/*.json', 'config/client.lua', 'config/shared.lua' }
  dependencies { 'qbx_core', 'ox_lib', 'ox_inventory' }
  ```
- Any file the client `require`s (for example `config.client`) and every locale JSON must be listed in `files {}`. On the client, `require` loads files with `LoadResourceFile`.
- Sources:
  - `QB:qbx_core/fxmanifest.lua:31`: `'@oxmysql/lib/MySQL.lua',`
  - `OVX:oxmysql/lib/MySQL.lua:155`: `_ENV.MySQL = MySQL`
  - `QB:qbx_ambulancejob/fxmanifest.lua:10-15`: `dependencies { 'qbx_core', 'qbx_medical', 'ox_lib', 'ox_inventory' }`
  - `QB:qbx_ambulancejob/fxmanifest.lua:17-20`: `shared_scripts { '@ox_lib/init.lua', '@qbx_core/modules/lib.lua', }`
  - `QB:qbx_ambulancejob/fxmanifest.lua:32-36`: `files { 'locales/*.json', 'config/client.lua', 'config/shared.lua', }`
  - `COX:docs/pages/ox_lib/Modules/Require/Shared.mdx:22`: ``Client modules must be defined in the `file` section of the resource manifest.``

**R5. [S] A Qbox server requires `setr inventory:framework "qbx"`, OneSync, ox_lib ≥ 3.20.0 and ox_inventory ≥ 2.42.1. If any is missing, qbx_core shuts the server down.**
- This means ox_inventory is always present on Qbox. Generated code may depend on it unconditionally.
- Sources:
  - `QB:qbx_core/server/main.lua:3`: `if not lib.checkDependency('ox_lib', '3.20.0', true) then`
  - `QB:qbx_core/server/main.lua:5`: `elseif not lib.checkDependency('ox_inventory', '2.42.1', true) then`
  - `QB:qbx_core/server/main.lua:7-8`: `startupErrors, errorMessage = true, 'inventory:framework must be set to "qbx" in order to use qbx_core'`
  - `QB:txAdminRecipe/ox.cfg:50`: `setr inventory:framework "qbx"`

**R6. [SH] `exports['qb-core']:GetCoreObject()` still works on Qbox, but only through a deprecated compatibility bridge. Generators must use `exports.qbx_core:*` instead.**
- How it works: qbx_core declares `provide 'qb-core'` and registers `__cfx_export_qb-core_GetCoreObject`.
- The bridge returns early when the convar `qbx:enablebridge` is `'false'`. The recipe sets `qbx:enableBridge "true"`.
- Qbox docs state that the core object "no longer exists" and say not to use deprecated functions.
- The only official resource that still calls `GetCoreObject` is qbx_policejob. It does so behind the bridge convar, only to keep two legacy callback names alive.
- Sources:
  - `QB:qbx_core/fxmanifest.lua:72`: `provide 'qb-core'`
  - `QB:qbx_core/bridge/qb/server/main.lua:1`: `if GetConvar('qbx:enablebridge', 'true') == 'false' then return end`
  - `QB:qbx_core/bridge/qb/server/main.lua:122`: `createQbExport('GetCoreObject', function()`
  - `QB:qbx_core/bridge/qb/shared/export-function.lua:2`: `AddEventHandler(('__cfx_export_qb-core_%s'):format(name), function(setCB)`
  - `QB:qbox-docs/docs/introduction/converting.mdx:61`: `Within Qbox, the core object no longer exists.`
  - `QB:qbox-docs/docs/introduction/developers.mdx:29`: `## Do not use deprecated functions/events`
  - `QB:qbx_policejob/server/main.lua:145-146`: `if GetConvar('qbx:enablebridge', 'true') == 'true' then local QBCore = exports['qb-core']:GetCoreObject()`

## 2. Player retrieval

**R7. [S] Get a player with `local player = exports.qbx_core:GetPlayer(source)`. It returns `nil` when nobody is logged in on that source, so always nil-check.**
- A player is not loaded while still at character select.
- `GetPlayer` also accepts an identifier string (license and so on).
- Other getters:
  - `GetPlayerByCitizenId(citizenid)`: online players only.
  - `GetOfflinePlayer(citizenid)`: builds the player from the DB.
  - `GetPlayerByUserId`, `GetPlayerByPhone`.
  - `GetSource(identifier)`: returns `0`, not `nil`, when not found.
- Sources:
  - `QB:qbx_core/server/functions.lua:86-92`: `function GetPlayer(source) if tonumber(source) ~= nil then return QBX.Players[tonumber(source)] else return QBX.Players[GetSource(source --[[@as string]])] end end`
  - `QB:qbx_core/server/functions.lua:55`: `---@return integer source of the player with the matching identifier or 0 if no player found`
  - `QB:qbx_core/server/functions.lua:98`: `function GetPlayerByCitizenId(citizenid)`
  - `QB:qbx_core/server/player.lua:132-136`: `function GetOfflinePlayer(citizenid) if not citizenid then return end local playerData = storage.fetchPlayerEntity(citizenid)`

**R8. [S] `GetQBPlayers()` returns a map keyed by source, so iterate it with `pairs`. `GetPlayersData()` returns an array of PlayerData.**
- Never use `#` or `ipairs` on the `GetQBPlayers()` map: sources are sparse.
- Official qbx_policejob makes this mistake in `isPoliceForcePresent`.
- Sources:
  - `QB:qbx_core/server/functions.lua:142-145`: `---@return table<Source, Player> function GetQBPlayers() return QBX.Players end`
  - `QB:qbx_core/server/functions.lua:532-536`: `---@return PlayerData[] local function getPlayersData() local playersData = {} for _, player in pairs(QBX.Players) do`
  - `QB:qbx_policejob/server/main.lua:134-135` (anti-pattern): `local players = exports.qbx_core:GetQBPlayers() for i = 1, #players do`

**R9. [S] A player object has three fields: `PlayerData`, `Functions` and `Offline`. Prefer the exports over `player.Functions.*`.**
- Most `player.Functions.*` members are deprecated wrappers: SetJob, SetGang, SetJobDuty, SetPlayerData, SetMetaData, GetMetaData, AddItem, RemoveItem, Save, Logout, and others. They call the exports.
- The money wrappers (`AddMoney`, `RemoveMoney`, `SetMoney`, `GetMoney`) carry **no** `@deprecated` tag. Official job resources use them heavily, so both forms are valid. The type docs still mark `Functions` as deprecated as a whole.
- `Functions.SetInventory` throws an error. `GetCardSlot`, `AddField` and `AddMethod` exist only as erroring stubs on players fetched through the QB bridge (`QBCore.Functions.GetPlayer`); on players from `exports.qbx_core:GetPlayer` they are absent.
- Sources:
  - `QB:qbx_core/server/player.lua:769-772`: `local self = {} self.Functions = {} self.PlayerData = playerData self.Offline = Offline`
  - `QB:qbx_core/server/player.lua:784`: `---@deprecated use SetJob instead`
  - `QB:qbx_core/server/player.lua:845-849`: `---@param moneytype MoneyType ---@param amount number ---@param reason? string ---@return boolean success if money was added function self.Functions.AddMoney(moneytype, amount, reason)`
  - `QB:qbx_core/server/player.lua:943`: `error('Player.Functions.SetInventory is unsupported for ox_inventory. Try ClearInventory, then add the desired items.')`
  - `QB:qbx_core/bridge/qb/server/player.lua:1-6`: `function AddDeprecatedFunctions(player) if not player then return end ---@deprecated call ox_inventory instead function player.Functions.GetCardSlot()`
  - `QB:qbx_core/bridge/qb/server/functions.lua:548-549`: `function functions.GetPlayer(source) return AddDeprecatedFunctions(exports.qbx_core:GetPlayer(source))`
  - `QB:qbox-docs/docs/resources/qbx_core/types/player.mdx:12-13`: ``- Functions: `table` - Deprecated.``
  - `QB:qbx_garbagejob/server/main.lua:153`: `if not player.Functions.RemoveMoney('bank', sharedConfig.truckPrice, 'garbage-deposit') then`

**R10. [SH] PlayerData shape.**
- `citizenid`, `license`, `name`, `cid`, `source` (online players only).
- `money = { cash, bank, crypto }`.
- `charinfo = { firstname, lastname, birthdate, gender, nationality, phone, account, cid, backstory }`.
- `job`, `jobs`, `gang`, `gangs` (R14).
- `metadata = { health, armor, hunger, thirst, stress, isdead, inlaststand, ishandcuffed, tracker, injail, jailitems, status, bloodtype, dealerrep, craftingrep, jobrep = {tow, trucker, taxi, hotdog}, callsign, fingerprint, walletid, criminalrecord, licences = { id, driver, weapon }, inside, phonedata }`. Note the British spelling **`licences`**.
- `position`.
- On the client, read `QBX.PlayerData` (R3) or `exports.qbx_core:GetPlayerData()`. `QBCore.Functions.GetPlayerData()` is a deprecated bridge alias.
- Sources:
  - `QB:qbx_core/server/player.lua:619`: `playerData.money = playerData.money or {}`
  - `QB:qbx_core/server/player.lua:626-627`: `playerData.charinfo.firstname = playerData.charinfo.firstname or 'Firstname' playerData.charinfo.lastname = playerData.charinfo.lastname or 'Lastname'`
  - `QB:qbx_core/server/player.lua:674-678`: `playerData.metadata.licences = playerData.metadata.licences or { id = true, driver = true, weapon = false, }`
  - `QB:qbx_core/client/functions.lua:41-43`: `function GetPlayerData() return QBX.PlayerData end`
  - `QB:qbox-docs/docs/introduction/converting.mdx:71`: `QBCore.Functions.GetPlayerData() -> QBX.PlayerData -- requires importing the playerdata module`

## 3. Money

**R11. [S] Change money with `exports.qbx_core:AddMoney / RemoveMoney / SetMoney(identifier, moneyType, amount, reason?)`. Each returns a boolean.**
- `identifier` is a source **or a citizenid**. A citizenid works for offline players, whose data is saved via `SaveOffline`.
- Pass the source as a **number**. Any string is treated as a citizenid, so `AddMoney(tostring(src), …)` looks up a character named `'1'` and returns `false`. The same resolver backs `SetMetadata`, `SetJob`, `SetPlayerData` and the other `identifier` exports.
- Amount handling: it goes through `tonumber`, must be finite, and is rounded to an integer with `math.floor(x + 0.5)`.
  - A **negative** amount makes the call return `false`.
  - An unknown `moneyType` makes it return `false`.
  - So never "remove" by adding a negative amount.
- Money hooks:
  - Register with `exports.qbx_core:registerHook('addMoney'|'removeMoney'|'setMoney', function(payload) ... end)`.
  - The payload is `{ source, moneyType, amount }`.
  - Returning `false` from the hook cancels the change, and the call returns `false`.
- Sources:
  - `QB:qbx_core/server/player.lua:1306-1313`: `local function validateMoneyAmount(value) value = tonumber(value)`
  - `QB:qbx_core/server/player.lua:1310-1311`: `value = qbx.math.round(value) if value < 0 then return end`
  - `QB:qbx_core/server/player.lua:1320`: `function AddMoney(identifier, moneyType, amount, reason)`
  - `QB:qbx_core/server/player.lua:28-29`: `local function resolvePlayer(identifier) return type(identifier) == 'string' and (GetPlayerByCitizenId(identifier) or GetOfflinePlayer(identifier)) or GetPlayer(identifier)`
  - `QB:qbx_core/server/player.lua:1328`: `if not validAmount or not player.PlayerData.money[moneyType] then return false end`
  - `QB:qbx_core/server/player.lua:1340-1341`: `if player.Offline then SaveOffline(player.PlayerData)`
  - `QB:qbx_core/server/player.lua:1383`: `if not triggerEventHooks('removeMoney', {`
  - `QB:qbx_core/modules/hooks.lua:35`: `---Registers a callback function to be triggered by a resource. Returning false from the callback function cancels the event`

**R12. [S] Bank balances CAN go negative: `RemoveMoney(src, 'bank', price)` succeeds even when bank < price. Check the balance yourself before charging.**
- Only `cash` and `crypto` are in `dontAllowMinus`. RemoveMoney returns `false` for insufficient funds only for those types.
- qbx_core has no `minusLimit` or equivalent (not found).
- The correct pattern, used by official code:
  ```lua
  if player.PlayerData.money.bank >= price then
      RemoveMoney(...)
  end
  ```
  or check with `GetMoney` first.
- Sources:
  - `QB:qbx_core/config/server.lua:9`: `dontAllowMinus = { 'cash', 'crypto' }, -- Money that is not allowed going in minus`
  - `QB:qbx_core/server/player.lua:1389-1392`: `for _, mType in pairs(config.money.dontAllowMinus) do if mType == moneyType then if (player.PlayerData.money[moneyType] - amount) < 0 then`
  - `QB:qbx_customs/server/main.lua:21-25`: `if cashBalance >= amount then player.Functions.RemoveMoney('cash', amount, locale('general.payReason')) return true elseif bankBalance >= amount then`
  - `QB:qbx_towjob/server/main.lua:72-73`: `paymentMethod = 'cash' elseif player.PlayerData.money.bank >= config.bailPrice then`

**R13. [S] Money types are `cash`, `bank` and `crypto`. Cash is mirrored as the ox_inventory item `money`.**
- Starting amounts: cash 500, bank 5000, crypto 0.
- `exports.qbx_core:GetMoney(identifier, moneyType)` return values:
  - a number when found;
  - `false` when `moneyType` is missing or the player doesn't exist;
  - `nil` for an unknown type (the docs say false).
- The cash mirror runs both ways:
  - qbx_core writes the `money` item on every cash change.
  - ox_inventory's qbx bridge writes item changes back to `PlayerData.money.cash`.
  - So `exports.ox_inventory:GetItemCount(src, 'money')` equals cash, and shops charge the `money` item by default.
- Sources:
  - `QB:qbx_core/config/server.lua:8`: `moneyTypes = { cash = 500, bank = 5000, crypto = 0 },`
  - `QB:qbx_core/server/player.lua:1482-1489`: `function GetMoney(identifier, moneyType) if not moneyType then return false end local player = resolvePlayer(identifier) if not player then return false end return player.PlayerData.money[moneyType]`
  - `QB:qbx_core/server/player.lua:10`: `local accounts = json.decode(GetConvar('inventory:accounts', '["money"]'))`
  - `QB:qbx_core/server/player.lua:1299-1300`: `if accountsAsItems[oxMoneyType] then exports.ox_inventory:SetItem(source, oxMoneyType, playerMoney[moneyType])`
  - `COX:ox_inventory/modules/bridge/qbx/server.lua:65-68`: `for account, amount in pairs(accounts) do account = account == 'money' and 'cash' or account if player.Functions.GetMoney(account) ~= amount then player.Functions.SetMoney(account, amount, ('Sync %s with inventory'):format(account))`
  - `COX:ox_inventory/modules/shops/server.lua:236`: `local currency = fromData.currency or 'money'`

## 4. Jobs, gangs, groups

**R14. [SH] The job shape is `PlayerData.job = { name, label, payment, type, onduty, isboss, bankAuth, grade = { name, level } }`. `grade` is a table, and the number is `grade.level`.**
- Write `job.grade.level >= 2`, never `job.grade >= 2`.
- The gang shape is `PlayerData.gang = { name, label, isboss, bankAuth, grade = { name, level } }`.
- `PlayerData.jobs` and `PlayerData.gangs` are `table<string, integer>` maps (name → grade) of every group the player holds. `unemployed` and `none` are excluded.
- Sources:
  - `QB:qbx_core/server/player.lua:217-230`: `local function toPlayerJob(jobName, job, grade) return { name = jobName, label = job.label, isboss = job.grades[grade].isboss or false,`
  - `QB:qbx_core/server/player.lua:226-229`: `grade = { name = job.grades[grade].name, level = grade }`
  - `QB:qbox-docs/docs/resources/qbx_core/types/player.mdx:51`: ``- jobs: `table<string, integer>` maps job name to job grade that the player has. Unemployed not included.``

**R15. [SH] Job and gang grades are integer keys (`[0]`, `[1]`…), not QBCore's strings (`['0']`). Group names must be lowercase.**
- Jobs live in `qbx_core/shared/jobs.lua` and gangs in `qbx_core/shared/gangs.lua`.
- Runtime `CreateJob` / `CreateJobs` / `CreateGangs` reject grade keys that are not non-negative integers.
- Built-in job `type` values: police/bcso/sasp `'leo'`, ambulance `'ems'`, realestate `'realestate'`, mechanic `'mechanic'`.
- Sources:
  - `QB:qbox-docs/docs/introduction/converting.mdx:26`: `In Qbox, job grades are numbers without quotations, whereas in QBCore they are strings. These will need to be changed.`
  - `QB:qbx_core/shared/jobs.lua:15-17`: `['police'] = { label = 'LSPD', type = 'leo',`
  - `QB:qbx_core/shared/jobs.lua:21`: `[0] = {`
  - `QB:qbx_core/server/groups.lua:52`: `return false, ("Invalid grade '%s': grade keys must be non-negative integers."):format(tostring(grade))`
  - `QB:qbx_core/server/groups.lua:15`: `lib.print.error(('jobs.lua contains a job name with capital letters: %s'):format(name))`

**R16. [S] Multi-job exports.**
- `SetJob(identifier, job, grade?)`: replaces the primary job. It lowercases the job name and defaults grade to 0. For an unknown job or grade it returns plain `false` and prints an error.
- `AddPlayerToJob(citizenid, job, grade)` returns `true` or `false, { code, message }`. Codes: `max_jobs`, `job_not_found`, `job_missing_grade`, `unemployed`, `player_not_found`.
- `SetPlayerPrimaryJob(citizenid, job)`: only works for a job the player already holds.
- `RemovePlayerFromJob(citizenid, job)`.
- `SetJobDuty(identifier, bool)`.
- Gang equivalents exist with the same shapes (`SetGang`, `AddPlayerToGang`…).
- **The default limit is 1 job per player** (convar `qbx:max_jobs_per_player`). A second `AddPlayerToJob` fails with `max_jobs` unless the server raises it.
- Sources:
  - `QB:qbx_core/server/player.lua:6`: `local maxJobsPerPlayer = GetConvarInt('qbx:max_jobs_per_player', 1)`
  - `QB:qbx_core/server/player.lua:147-149`: `function SetJob(identifier, jobName, grade) jobName = jobName:lower() grade = tonumber(grade) or 0`
  - `QB:qbx_core/server/player.lua:153-156`: `if not job then lib.print.error(('cannot set job. Job %s does not exist'):format(jobName)) return false`
  - `QB:qbx_core/server/player.lua:314-317`: `if qbx.table.size(player.PlayerData.jobs) >= maxJobsPerPlayer and not player.PlayerData.jobs[jobName] then return false, { code = 'max_jobs',`
  - `QB:qbx_core/server/player.lua:196`: `function SetJobDuty(identifier, onDuty)`

**R17. [SH] Check groups with `HasGroup` / `HasPrimaryGroup`. They never check duty, and the server versions throw an error for an unloaded source.**
- Signatures:
  - [S] `exports.qbx_core:HasGroup(source, filter)`, `HasPrimaryGroup(source, filter)`, `GetGroups(source)`.
  - [C] the same without `source`.
- `filter` can be:
  - `'police'`;
  - `{'police','ambulance'}`;
  - `{ police = 2 }`, meaning grade ≥ 2.
- `HasGroup` checks every job and gang the player holds. `HasPrimaryGroup` checks only the active job and gang.
- **Neither checks duty.** A string filter also matches the player's citizenid.
- The server versions index `QBX.Players[source].PlayerData` directly, so an unloaded source throws an error. Call `GetPlayer` and nil-check first.
- Sources:
  - `QB:qbx_core/server/functions.lua:516-518`: `function HasGroup(source, filter) local playerData = QBX.Players[source].PlayerData return HasPlayerGotGroup(filter, playerData)`
  - `QB:qbx_core/shared/functions.lua:53`: `if job and grade <= playerData.job.grade.level or gang and grade <= playerData.gang.grade.level or group and grade <= group or citizenId then`
  - `QB:qbx_core/shared/functions.lua:38`: `local citizenId = playerData.citizenid == filter`
  - `QB:qbox-docs/docs/resources/qbx_core/exports/client.mdx:47`: `Does not check if player is on or off duty`

**R18. [S] Gate actions on job type plus duty, the way official code does: `job.type == 'leo' and job.onduty`.**
- Duty lives in `PlayerData.job.onduty`.
- At login, duty is reset to the job's `defaultDuty` (police default `true`) because `ForceJobDefaultDutyAtLogin = true`.
- `GetDutyCountJob(name)` and `GetDutyCountType(type)` each return `count, sources[]`.
- The core's toggle is the net event `QBCore:ToggleDuty`.
- Paychecks are skipped for off-duty players unless the job sets `offDutyPay`.
- Sources:
  - `QB:qbx_policejob/server/main.lua:15`: `if job and job.type == 'leo' and job.onduty then`
  - `QB:qbx_core/shared/main.lua:2`: `qbShared.ForceJobDefaultDutyAtLogin = true`
  - `QB:qbx_core/server/functions.lua:171-172`: `function GetDutyCountJob(job) return getDutyCount('name', job)`
  - `QB:qbx_core/server/functions.lua:181-182`: `function GetDutyCountType(type) return getDutyCount('type', type)`
  - `QB:qbx_core/server/events.lua:239`: `RegisterNetEvent('QBCore:ToggleDuty', function()`
  - `QB:qbx_core/server/loops.lua:59`: `if not jobData.offDutyPay and not job.onduty then return end`

**R19. [SH] Job and group update events.**
- Client net events:
  - `QBCore:Client:OnJobUpdate`(job). Fires when the *primary* job is set.
  - `QBCore:Client:OnGangUpdate`(gang).
  - `QBCore:Client:SetDuty`(onDuty).
  - `qbx_core:client:onGroupUpdate`(groupName, grade). `grade` is `nil` when the group was removed.
- Server local events (AddEventHandler):
  - `QBCore:Server:OnJobUpdate`(source, job)
  - `QBCore:Server:OnGangUpdate`(source, gang)
  - `QBCore:Server:SetDuty`(source, onDuty)
  - `qbx_core:server:onGroupUpdate`(source, groupName, grade)
- Sources:
  - `QB:qbx_core/server/player.lua:266-267`: `TriggerEvent('QBCore:Server:OnJobUpdate', player.PlayerData.source, player.PlayerData.job) TriggerClientEvent('QBCore:Client:OnJobUpdate', player.PlayerData.source, player.PlayerData.job)`
  - `QB:qbx_core/server/player.lua:205-206`: `TriggerEvent('QBCore:Server:SetDuty', player.PlayerData.source, player.PlayerData.job.onduty) TriggerClientEvent('QBCore:Client:SetDuty', player.PlayerData.source, player.PlayerData.job.onduty)`
  - `QB:qbx_core/server/player.lua:326-327`: `TriggerEvent('qbx_core:server:onGroupUpdate', player.PlayerData.source, jobName, grade) TriggerClientEvent('qbx_core:client:onGroupUpdate', player.PlayerData.source, jobName, grade)`
  - `QB:qbox-docs/docs/resources/qbx_core/events/client.mdx:80`: `Triggered when the player's groups are updated. If grade is nil then group was removed otherwise group was added`

## 5. Callbacks

**R20. [S]+[C] Register server callbacks with `lib.callback.register`, whose handler gets `source` first. Call them from the client with `lib.callback.await(name, delay, ...)`, where the second argument is a delay, not data.**
- Server: `lib.callback.register(name, function(source, ...) return ... end)`. The handler receives `source` as its first parameter.
- Client: `local a, b = lib.callback.await(name, false, arg1, arg2)`.
  - The **second argument is a rate-limit delay** in milliseconds, or `false`. It is not payload: a table or number passed there is consumed as the delay and never reaches the server.
  - Official qbx client code passes `false` in 148 calls (counted once; qbx_police duplicates qbx_policejob).
  - If the call is rate-limited, `await` returns `nil` immediately.
- Callback-style form: `lib.callback(name, delay, function(...) end, ...)`.
- `QBCore.Functions.CreateCallback` / `TriggerCallback` exist only in the deprecated qb bridge. Never generate them.
- Sources:
  - `COX:ox_lib/imports/callback/server.lua:122`: `TriggerClientEvent(cbEvent:format(resource), source, key, callbackResponse(pcall(cb, source, ...)))`
  - `COX:ox_lib/imports/callback/client.lua:112`: `function lib.callback.await(event, delay, ...)`
  - `COX:ox_lib/imports/callback/client.lua:49`: `if not eventTimer(event, delay) then return end`
  - `COX:docs/pages/ox_lib/Modules/Callback/Lua/Client.mdx:34-35`: ``- delay: `number` or `false` - Amount of time until this callback can be triggered again``
  - `QB:qbx_core/bridge/qb/server/main.lua:87-88`: `---@deprecated use https://coxdocs.dev/ox_lib/Modules/Callback/Lua/Server instead function qbCoreCompat.Functions.CreateCallback(name, cb)`

**R21. [S]→[C] The reverse direction.**
- Server: `lib.callback.await(name, playerId, ...)`. It asserts the player exists.
- Client: `lib.callback.register(name, function(...) end)`. The client handler gets **no** source.
- Timeouts: both sides time out after the convar `ox:callbackTimeout`, default **300000 ms** (5 min). On timeout the promise rejects, which raises an error in the awaiting thread.
- Errors: if a handler throws, the error prints as `SCRIPT ERROR` on the side that ran it, and the caller receives `nil`.
- Sources:
  - `COX:ox_lib/imports/callback/server.lua:93`: `function lib.callback.await(event, playerId, ...)`
  - `COX:ox_lib/imports/callback/server.lua:30`: `assert(DoesPlayerExist(playerId --[[@as string]]), ("target playerId '%s' does not exist"):format(playerId))`
  - `COX:ox_lib/imports/callback/server.lua:11`: `local callbackTimeout = GetConvarInt('ox:callbackTimeout', 300000)`
  - `COX:ox_lib/imports/callback/server.lua:63`: `SetTimeout(callbackTimeout, function() promise:reject(("callback event '%s' timed out"):format(key)) end)`
  - `COX:ox_lib/imports/callback/client.lua:141`: `TriggerServerEvent(cbEvent:format(resource), key, callbackResponse(pcall(cb, ...)))`
  - `QB:qbx_smallresources/qbx_consumables/server.lua:112`: `local ate = lib.callback.await('consumables:client:Eat', source, params.anim, params.prop)`

## 6. Notifications

**R22. [S]/[C] Notify players with `exports.qbx_core:Notify`.**
- Server: `exports.qbx_core:Notify(source, text, notifyType?, duration?, subTitle?, position?, style?, icon?, iconColor?)`. It triggers `ox_lib:notify` on the client.
- Client: the same call without `source`. It calls `lib.notify`.
- `text` is a string or `{ text = title, caption = description }`.
- Documented types: `'inform'` (the default), `'error'`, `'success'`, `'warning'`. Official code uses `'error'` (483×), `'success'` (111×), `'inform'` (33×), `'info'` (8×), `'primary'` (5×) and `'warning'` (1×).
- The legacy net event `QBCore:Notify` still works on the client.
- Default position: `'top-right'` (config).
- Sources:
  - `QB:qbx_core/server/functions.lua:435`: `function Notify(source, text, notifyType, duration, subTitle, notifyPosition, notifyStyle, notifyIcon, notifyIconColor)`
  - `QB:qbx_core/server/functions.lua:448`: `TriggerClientEvent('ox_lib:notify', source, {`
  - `QB:qbx_core/client/functions.lua:12`: `function Notify(text, notifyType, duration, subTitle, notifyPosition, notifyStyle, notifyIcon, notifyIconColor)`
  - `QB:qbox-docs/docs/resources/qbx_core/exports/server.mdx:527-528`: ``- notifyType?: `'inform' | 'error' | 'success' | 'warning'` - Default: `'inform'` ``
  - `QB:qbx_core/client/events.lua:163`: `RegisterNetEvent('QBCore:Notify', function(text, notifyType, duration, subTitle, notifyPosition, notifyStyle, notifyIcon, notifyIconColor)`
  - `QB:qbx_core/config/shared.lua:4`: `notifyPosition = 'top-right',`

**R23. [C] `lib.notify(data)` takes `{ id?, title?, description?, duration?, showDuration?, position?, type?, style?, icon?, iconColor?, iconAnimation?, alignIcon?, sound? }`.**
- Only `error`, `success` and `warning` get special styling. Anything else, including `inform`, `info` or nil, renders as the default blue info notification.
- The default duration is **3000 ms**. The qbx docs say 5000, but the code passes `nil` through to ox_lib's 3000.
- From the server, trigger `TriggerClientEvent('ox_lib:notify', src, data)`.
- A server-side `lib.notify(playerId, data)` exists but is marked `@deprecated`.
- Sources:
  - `COX:ox_lib/resource/interface/client/notify.lua:10`: `---@alias NotificationType 'info' | 'warning' | 'success' | 'error'`
  - `COX:ox_lib/resource/interface/client/notify.lua:66`: `if data.type == 'inform' then data.type = 'info' end`
  - `COX:ox_lib/resource/interface/client/notify.lua:70`: `RegisterNetEvent('ox_lib:notify', lib.notify)`
  - `COX:ox_lib/web/src/features/notifications/NotificationWrapper.tsx:87`: `const duration = data.duration || 3000;`
  - `COX:ox_lib/web/src/features/notifications/NotificationWrapper.tsx:107-108`: `switch (data.type) { case 'error':`
  - `COX:docs/pages/ox_lib/Modules/Interface/Client/notify.mdx:51`: ``- type?: `'inform'` or `'error'` or `'success'`or `'warning'` ``
  - `QB:qbox-docs/docs/resources/qbx_core/exports/client.mdx:31`: ``- Default: `5000` ``
  - `COX:ox_lib/init.lua:257-259`: `---@deprecated ---@diagnostic disable-next-line: duplicate-set-field function lib.notify(playerId, data)`

## 7. Commands

**R24. [S] Register commands with `lib.addCommand(name | names, { help, params, restricted }, function(source, args, raw) end)`. Arguments arrive keyed by param name.**
- `params = { { name, help, type = 'number' | 'playerId' | 'string' | 'longString', optional } }`.
- Parsing:
  - Arguments arrive **by param name** (`args.target`), not by index.
  - `'playerId'` accepts `me` and must be an online player.
  - `'string'` rejects numeric strings.
  - An invalid or missing required argument aborts the command with a console trace.
- `restricted = 'group.admin'` (or an array of principals) adds the ACE `command.<name>` through `ExecuteCommand('add_ace …')`. That needs `add_ace resource.ox_lib command.add_ace allow`, which the recipe ships.
- `source == 0` means the server console.
- Official qbx admin commands use `restricted = 'group.admin'` (30 uses). Admin-only net events or callbacks check `IsPlayerAceAllowed(source, perm)` on the server.
- Server-only: `imports/addCommand` has no client file.
- Sources:
  - `COX:ox_lib/imports/addCommand/server.lua:12`: `---@field type? 'number' | 'playerId' | 'string' | 'longString'`
  - `COX:ox_lib/imports/addCommand/server.lua:49`: `value = not tonumber(arg) and arg`
  - `COX:ox_lib/imports/addCommand/server.lua:51`: `value = arg == 'me' and source or tonumber(arg)`
  - `COX:ox_lib/imports/addCommand/server.lua:73`: `args[param.name] = arg`
  - `COX:ox_lib/imports/addCommand/server.lua:132`: `RegisterCommand(commandName, commandHandler, restricted and true)`
  - `COX:ox_lib/imports/addCommand/server.lua:138-139`: `if restrictedType == 'string' and not IsPrincipalAceAllowed(restricted, ace) then lib.addAce(restricted, ace)`
  - `QB:txAdminRecipe/permissions.cfg:7`: `add_ace resource.ox_lib command.add_ace allow`
  - `QB:qbx_core/server/commands.lua:240`: `restricted = 'group.admin'`
  - `QB:qbx_adminmenu/server/main.lua:57`: `if not IsPlayerAceAllowed(source, config.commandPerms.reportReply) then exports.qbx_core:Notify(source, locale('error.no_perms'), 'error') return end`

## 8. Lifecycle events and cache

**R25. [C]/[S] Load events come in a pair: a local client event and a client-to-server net event.**
- `QBCore:Client:OnPlayerLoaded` is a **local** client event (`TriggerEvent`). It fires after spawn with no arguments. Both `AddEventHandler` and `RegisterNetEvent` handlers receive it.
- In the same spot, the client fires `TriggerServerEvent('QBCore:Server:OnPlayerLoaded')`. The server receives it as a net event with no arguments, so use `source`.
- `qbx_core:server:playerLoaded` and `qbx_core:client:playerLoaded` do not exist (not found).
- Sources:
  - `QB:qbx_core/client/character.lua:280-281`: `TriggerServerEvent('QBCore:Server:OnPlayerLoaded') TriggerEvent('QBCore:Client:OnPlayerLoaded')`
  - `QB:qbox-docs/docs/resources/qbx_core/events/client.mdx:19-26`: `## Non-Networked Events ### OnPlayerLoaded Triggered when the player finishes spawning.`
  - `QB:qbox-docs/docs/resources/qbx_core/events/server.mdx:115-122`: `## Networked Events ### OnPlayerLoaded Triggered when a player has finished loading.`

**R26. [S] `QBCore:Server:OnPlayerLoaded` is client-triggerable, so never grant rewards in it without an idempotency guard. Use `QBCore:Server:PlayerLoaded` when you need a server-trusted hook.**
- qbx_core guards its own handler with the `isLoggedIn` statebag.
- `QBCore:Server:PlayerLoaded` is a local event fired by `CreatePlayer` with the **player object** as its argument. Clients cannot fire it.
- Sources:
  - `QB:qbx_core/server/events.lua:191-195`: `RegisterNetEvent('QBCore:Server:OnPlayerLoaded', function() local src = source --[[@as Source]] local player = GetPlayer(src) if not player or Player(src).state.isLoggedIn then return end Player(src).state:set('isLoggedIn', true, true)`
  - `QB:qbx_core/server/player.lua:979`: `TriggerEvent('QBCore:Server:PlayerLoaded', self)`

**R27. [SH] Logout fires unload events, but a disconnect does not. Handle `playerDropped` for cleanup too.**
- On logout / character switch, `Logout` fires, in order:
  - client net `QBCore:Client:OnPlayerUnload`;
  - server local `QBCore:Server:OnPlayerUnload`(source);
  - after the player is removed, server local `qbx_core:server:playerLoggedOut`(source) and client net `qbx_core:client:playerLoggedOut`.
- A **disconnect** (`playerDropped`) saves the player and removes them **without** firing `OnPlayerUnload`. Official resources (qbx_vehiclekeys, qbx_management) handle both.
- After a resource restart, `OnPlayerLoaded` does not fire again. Read `LocalPlayer.state.isLoggedIn` (client) or `Player(src).state.isLoggedIn` (server), which qbx_core sets.
- Sources:
  - `QB:qbx_core/server/player.lua:749-750`: `TriggerClientEvent('QBCore:Client:OnPlayerUnload', source) TriggerEvent('QBCore:Server:OnPlayerUnload', source)`
  - `QB:qbx_core/server/player.lua:756-757`: `TriggerClientEvent('qbx_core:client:playerLoggedOut', source) TriggerEvent('qbx_core:server:playerLoggedOut', source)`
  - `QB:qbx_core/server/events.lua:38`: `AddEventHandler('playerDropped', function(reason)`
  - `QB:qbx_core/server/events.lua:53-56`: `player.Functions.Save() QBX.Player_Buckets[player.PlayerData.license] = nil QBX.UnregisterPlayer(src) QBX.Players[src] = nil`
  - `QB:qbx_vehiclekeys/server/keys.lua:43-44`: `AddEventHandler('playerDropped', function() onPlayerUnload(source)`
  - `QB:qbx_core/server/events.lua:189`: ``-- `if LocalPlayer.state.isLoggedIn then` for the client side``

**R28. [C] ox_lib `cache` keeps `cache.ped`, `cache.playerId`, `cache.serverId`, `cache.vehicle`, `cache.seat` and `cache.weapon` current.**
- `cache.vehicle` is `false` (not nil) on foot. `cache.seat` is `-1` for the driver and `false` when not in a vehicle. `cache.weapon` is `false` when unarmed.
- The values refresh every 100 ms.
- `lib.onCache(key, function(value, oldValue) end)` works for ped, vehicle, seat and weapon.
- **Inside the handler, `cache[key]` still holds the OLD value.** Use the `value` argument.
- Sources:
  - `COX:ox_lib/resource/cache/client.lua:10-11`: `cache.playerId = PlayerId() cache.serverId = GetPlayerServerId(cache.playerId)`
  - `COX:ox_lib/resource/cache/client.lua:55`: `cache:set('vehicle', false)`
  - `COX:ox_lib/resource/cache/client.lua:69`: `Wait(100)`
  - `COX:ox_lib/init.lua:193-198`: `Citizen.CreateThreadNow(function() events[i](value, oldValue) end) end self[key] = value`
  - `COX:docs/pages/ox_lib/Modules/Cache/Client.mdx:17-18`: ``- vehicle: `number` or `false` ``

## 9. Metadata and state

**R29. [S] Read and write metadata with `exports.qbx_core:GetMetadata(identifier, key)` and `SetMetadata(identifier, key, value)`.**
- Keys may be nested one level deep (`'jobrep.tow'`). Deeper nesting prints an error and does nothing.
- `hunger`, `thirst` and `stress` are coerced to finite numbers and **clamped to 0–100**.
- SetMetadata also:
  - fires `qbx_core:client:onSetMetaData` / `qbx_core:server:onSetMetaData`(key, old, new[, source]);
  - updates the matching statebag;
  - saves the player.
- Setting `isdead` or `inlaststand` also sets the `canUseWeapons` statebag.
- Write player state only through these exports and the other setters (`SetPlayerData`, `SetCharInfo`, money exports). The setters broadcast `QBCore:Player:SetPlayerData` to the client. `SetMetadata` and the money exports also persist; `SetPlayerData` and `SetCharInfo` only broadcast, and are saved by the periodic or logout save. Official resources finish every change with a setter. For example, qbx_hud computes the new stress and then calls `player.Functions.SetMetaData('stress', newStress)`.
- Sources:
  - `QB:qbx_core/server/player.lua:20-24`: `local numericMetadata = { hunger = { min = 0, max = 100 }, thirst = { min = 0, max = 100 }, stress = { min = 0, max = 100 }, }`
  - `QB:qbx_core/server/player.lua:1162`: `function SetMetadata(identifier, metadata, value)`
  - `QB:qbx_core/server/player.lua:1186`: `lib.print.error('cannot set nested metadata more than 1 level deep')`
  - `QB:qbx_core/server/player.lua:1220-1221`: `if (metadata == 'isdead' or metadata == 'inlaststand') then playerState:set('canUseWeapons', not value, true)`
  - `QB:qbx_core/server/player.lua:1225`: `savePlayer(player)`
  - `QB:qbx_core/server/player.lua:1233`: `function GetMetadata(identifier, metadata)`
  - `QB:qbx_core/server/player.lua:1140-1142`: `player.PlayerData[key] = value UpdatePlayerData(identifier)`
  - `QB:qbx_core/server/player.lua:1153-1154`: `TriggerEvent('QBCore:Player:SetPlayerData', player.PlayerData) TriggerClientEvent('QBCore:Player:SetPlayerData', player.PlayerData.source, player.PlayerData)`
  - `QB:qbx_hud/server/main.lua:51`: `player.Functions.SetMetaData('stress', newStress)`

**R30. [SH] Hunger, thirst and stress live in replicated player statebags. Death state comes from qbx_medical.**
- Read the needs with `LocalPlayer.state.hunger`, `.thirst` and `.stress` on the client, or `Player(src).state.*` on the server.
- qbx_core copies statebag changes back into metadata. Its own comment says a spoofed statebag is clamped, not prevented, so **never treat these values as proof of anything** (rewards, purchases).
- qbx_hud listens with `AddStateBagChangeHandler('hunger', ('player:%s'):format(cache.serverId), …)`.
- Death:
  - qbx_medical syncs `metadata.isdead` / `inlaststand`.
  - It sets `Player(src).state.isDead`, which is true for dead **or** last stand.
  - It exports `exports.qbx_medical:IsDead()` / `IsLaststand()` on the client.
- Sources:
  - `QB:qbx_core/server/player.lua:17-18`: `-- Numeric metadata mirrored from client statebags. Values are validated and -- clamped before being persisted, so a spoofed statebag can't corrupt or crash`
  - `QB:qbx_core/server/events.lua:267-268`: `AddStateBagChangeHandler('hunger', nil, function(bagName, _, value) playerStateBagCheck(bagName, 'hunger', value)`
  - `QB:qbx_hud/client/main.lua:449-450`: `AddStateBagChangeHandler('hunger', ('player:%s'):format(cache.serverId), function(_, _, value) hunger = value`
  - `QB:qbx_medical/server/main.lua:40`: `Player(playerId).state:set("isDead", value == sharedConfig.deathState.DEAD or value == sharedConfig.deathState.LAST_STAND, true)`
  - `QB:qbx_medical/client/main.lua:59-60`: `exports('IsDead', function() return DeathState == sharedConfig.deathState.DEAD`

## 10. Items (ox_inventory)

**R31. [S] `exports.ox_inventory:AddItem(inv, item, count, metadata?, slot?, cb?)` returns `success, response`.**
- `inv` is a source, an inventory id, or `{ id, owner }`.
- On success, `response` is the slot data (or an array of slots for non-stacking items).
- On failure, `response` is one of `'invalid_item'`, `'invalid_count'`, `'negative_count'`, `'invalid_inventory'`, `'inventory_full'`.
- `count` is rounded and must be greater than 0.
- **AddItem does not check weight.** Call `CanCarryItem` first. If that fails, use `CustomDrop`, as qbx_jewelery does.
- Sources:
  - `COX:ox_inventory/modules/inventory/server.lua:1105`: `function Inventory.AddItem(inv, item, count, metadata, slot, cb)`
  - `COX:ox_inventory/modules/inventory/server.lua:1111-1112`: `count = math.floor(count + 0.5) if count <= 0 then return false, 'negative_count' end`
  - `COX:ox_inventory/modules/inventory/server.lua:1159`: `if not toSlot then return false, 'inventory_full' end`
  - `COX:ox_inventory/modules/inventory/server.lua:1218`: `return success, response`
  - `COX:docs/pages/ox_inventory/Functions/Server.mdx:119`: `Should be used alongside [CanCarryItem](#cancarryitem) otherwise, the maximum weight may be exceeded.`
  - `QB:qbx_jewelery/server/main.lua:191-192`: `if exports.ox_inventory:CanCarryItem(source, RandomItem.name, quantity) then exports.ox_inventory:AddItem(source, RandomItem.name, quantity)`

**R32. [S] `exports.ox_inventory:RemoveItem(inv, item, count, metadata?, slot?, ignoreTotal?, strict?)` returns `true` or `false, reason`. Check it before paying out.**
- Reasons: `'not_enough_items'`, `'invalid_item'`, `'invalid_count'`, `'negative_count'`, `'invalid_inventory'`.
- `strict` defaults to `true`, which means an exact metadata match.
- overextended 2.48 adds the reasons `'no_item_in_slot'` and `'not_enough_items_in_slot'` when a slot is given.
- **Always check the return value before paying or rewarding.**
- Sources:
  - `COX:ox_inventory/modules/inventory/server.lua:1315`: `function Inventory.RemoveItem(inv, item, count, metadata, slot, ignoreTotal, strict)`
  - `COX:ox_inventory/modules/inventory/server.lua:1329`: `if strict == nil then strict = true end`
  - `COX:ox_inventory/modules/inventory/server.lua:1335`: `if not ignoreTotal then return false, 'not_enough_items' end`
  - `COX:ox_inventory/modules/inventory/server.lua:1395`: `return true`
  - `OVX:ox_inventory/modules/inventory/server.lua:1374`: `return false, 'no_item_in_slot'`
  - `QB:qbx_smallresources/qbx_consumables/server.lua:114`: `if not exports.ox_inventory:RemoveItem(source, item.name, 1, nil, item.slot) then return end`

**R33. [S]/[C] Read APIs, and how their server and client signatures differ.**
- [S] `CanCarryItem(inv, item, count, metadata?)` returns `true`, `false`, or `nil`; treat `nil` as no. It checks both weight and free slots.
- [S] `GetItemCount(inv, item, metadata?, strict?)` returns a number, `0` if none.
- [S] `Search(inv, 'count' | 'slots', item | items, metadata?)`:
  - `'count'` returns a number. That is **0 when the item is absent**, and `false` only when the inventory is invalid.
  - `'slots'` returns a table.
- [S] `GetItem(inv, item, metadata?, returnsCount?)`.
- [S] `Items(name?)`: item definitions.
- [C] The client versions take **no inventory argument**: `exports.ox_inventory:Search('count', 'water')`, `GetItemCount('water')`.
- Sources:
  - `COX:ox_inventory/modules/inventory/server.lua:1406`: `function Inventory.CanCarryItem(inv, item, count, metadata)`
  - `COX:ox_inventory/modules/inventory/server.lua:1426-1428`: `if newWeight > inv.maxWeight then return false end`
  - `COX:ox_inventory/modules/inventory/server.lua:2259`: `function Inventory.GetItemCount(inv, itemName, metadata, strict)`
  - `COX:ox_inventory/modules/inventory/server.lua:2263`: `if not inventory or not item then return 0 end`
  - `COX:ox_inventory/modules/inventory/server.lua:1248`: `returnData[item] = 0`
  - `COX:ox_inventory/modules/items/server.lua:46`: `exports('Items', function(item) return getItem(nil, item) end)`
  - `COX:ox_inventory/modules/inventory/client.lua:130`: `function Inventory.Search(search, item, metadata)`
  - `COX:ox_inventory/modules/inventory/client.lua:277`: `function Inventory.GetItemCount(itemName, metadata, strict)`

**R34. [S] Usable items on Qbox: define the item plainly in `ox_inventory/data/items.lua`, register `exports.qbx_core:CreateUseableItem(name, fn)`, and remove the item inside your callback.**
- The item definition must have **no** `consume`, no `client.status/usetime/export` and no `server.export`.
- The callback is `function(source, item) end`, where `item = { name, label, count, slot, metadata, weight }`.
- ox_inventory reaches it only for items without `consume`, through `server.UseItem` → `exports.qbx_core:CanUseItem`. Nothing consumes the item, so **your callback must call `RemoveItem(source, item.name, 1, nil, item.slot)`**.
- Alternatives:
  - `server = { export = 'myres.myitem' }`: the export gets `(event, item, inventory, slot, data)`, and returning `false` on `'usingItem'` cancels.
  - `client = { export = 'myres.myitem' }` with `exports.ox_inventory:useItem(data, cb)`.
  - Both give the item `consume = 1`, so ox_inventory removes it automatically.
- Items do **not** go in `qbx_core/shared/items.lua` (deprecated).
- Sources:
  - `COX:ox_inventory/modules/items/shared.lua:32-33`: `if not data.consume and (clientData and (clientData.status or clientData.usetime or clientData.export) or serverData?.export) then data.consume = 1`
  - `COX:ox_inventory/server.lua:431`: `data = {name=data.name, label=label, count=data.count, slot=slot, metadata=data.metadata, weight=data.weight}`
  - `COX:ox_inventory/server.lua:456`: `elseif not item.weapon and server.UseItem then`
  - `COX:ox_inventory/server.lua:463`: `return pcall(server.UseItem, source, data.name, data)`
  - `COX:ox_inventory/modules/bridge/qbx/server.lua:39-41`: `function server.UseItem(source, itemName, data) local cb = QBX:CanUseItem(itemName) return cb and cb(source, data)`
  - `QB:qbx_core/server/functions.lua:266-267`: `function CreateUseableItem(item, data) QBX.UsableItems[item] = data`
  - `QB:qbx_smallresources/qbx_consumables/server.lua:111`: `exports.qbx_core:CreateUseableItem(food, function(source, item)`
  - `QB:txAdminRecipe/items.lua:602-605`: `['sandwich'] = { label = 'Sandwich', weight = 200, },`
  - `COX:docs/pages/ox_inventory/Guides/creatingItems.mdx:153`: ``- If you are using QBox, you can continue using `exports.qbx_core:CreateUseableItem`.``
  - `QB:qbx_core/shared/items.lua:1`: `---@deprecated This file is deprecated and will be removed in the future. Please add your items directly in ox_inventory/data/items.lua file.`

**R35. [S] Register stashes and shops on the server and pass their `groups` and `coords`: ox_inventory enforces both server-side when someone opens them.**
- Stashes:
  - `exports.ox_inventory:RegisterStash(id, label, slots, maxWeight, owner?, groups?, coords?)`, called before anyone opens it.
  - `owner`: `true` gives each player their own stash; a string links it to that owner; `nil` makes it shared.
  - `groups` looks like `{ police = 0 }`.
  - `coords` is enforced server-side within `stash.distance or 10`.
  - The client opens it with `exports.ox_inventory:openInventory('stash', id)` or `openInventory('stash', { id = id, owner = owner })`.
- Shops:
  - `exports.ox_inventory:RegisterShop(type, { name, inventory = { { name, price, currency?, count?, license?, grade? } }, locations = { vec3(...) }, groups = { police = 0 } })`, server-side.
  - Runtime shops get no blips, markers or targets.
  - The client opens one with `openInventory('shop', { type = type, id = index })`.
  - The server enforces `groups` and a 10-unit distance from the shop.
- Sources:
  - `COX:ox_inventory/modules/inventory/server.lua:2696`: `local function registerStash(name, label, slots, maxWeight, owner, groups, coords)`
  - `COX:ox_inventory/modules/inventory/server.lua:2733`: `exports('RegisterStash', registerStash)`
  - `COX:ox_inventory/server.lua:94`: `local distance = stash.distance or 10`
  - `COX:ox_inventory/server.lua:241`: `if not ignoreSecurityChecks and right.groups and not server.hasGroup(left, right.groups) then return end`
  - `COX:ox_inventory/server.lua:263-265`: `closestCoords = getClosestStashCoords(playerPed, right) if not closestCoords then return end`
  - `COX:ox_inventory/modules/shops/server.lua:117`: `exports('RegisterShop', function(shopType, shopDetails)`
  - `COX:ox_inventory/modules/shops/server.lua:144`: `if type(shop.coords) == 'vector3' and #(GetEntityCoords(GetPlayerPed(source)) - shop.coords) > 10 then`
  - `COX:docs/pages/ox_inventory/Guides/shops.mdx:84`: ``Shops can be added using `exports.ox_inventory:RegisterShop` on the server, however they cannot utilise any client-only features.``
  - `COX:docs/pages/ox_inventory/Functions/Client.mdx:59`: `exports.ox_inventory:openInventory('stash', { id = 'police_locker', owner = 'license:xxxxxxxx' })`

**R36. [S] Inventory hooks: `exports.ox_inventory:registerHook(event, function(payload) ... end, options?)`. Returning `false` cancels the action, but a hook that errors lets the action through.**
- Events: `swapItems`, `openInventory`, `openShop`, `buyItem`, `craftItem`, `usingItem`, `createItem`.
- Options: `{ itemFilter = { water = true }, inventoryFilter = { '^stash_%w+' }, typeFilter = { stash = true }, print = true }`.
- `createItem` hooks may instead return a metadata table.
- **A hook that throws an error does not cancel anything.** The pcall result is not `false`, so the action proceeds (fails open). Guard nils and return an explicit `false`.
  - qbx_properties' `openInventory` hook indexes `result.id` on a possibly-nil row.
- The hook id is a number in communityox 2.45 and a string (`'res:event:idx'`) in overextended 2.48. Treat it as opaque and remove it with `removeHooks(id)`.
- qbx_core's own hook module (`registerHook` for money) behaves the same way.
- Sources:
  - `COX:ox_inventory/modules/hooks/server.lua:61`: `local _, response = pcall(hooks[i], payload)`
  - `COX:ox_inventory/modules/hooks/server.lua:72-73`: `elseif response == false then return false`
  - `COX:ox_inventory/modules/hooks/server.lua:89`: `exports('registerHook', function(event, cb, options)`
  - `OVX:ox_inventory/modules/hooks/server.lua:138`: `ref.hookId = ('%s:%s:%s'):format(resource, event, idx)`
  - `COX:docs/pages/ox_inventory/Functions/Server/Hooks.mdx:30-31`: ``By returning `false`, you can cancel the action and revert the inventory state.``
  - `QB:qbx_properties/server/property.lua:16-18`: `local result = MySQL.single.await('SELECT `id` FROM `properties` WHERE `property_name` = ? AND `owner` = ?', {propertyName, ownerIdentifier}) return result.id == enteredProperty[source]`
  - `QB:qbx_core/modules/hooks.lua:18`: `local _, response = pcall(hooks[i], payload)`

## 11. ox_target

**R37. [C] Zones and entity targets.**
- Zones:
  - `local id = exports.ox_target:addBoxZone({ coords = vec3(...), size = vec3(...), rotation = 0, name = 'x', debug = false, drawSprite = true, options = { ... } })`.
  - `addSphereZone({ coords, radius, options })` and `addPolyZone({ points, thickness, options })`.
  - Each returns a numeric id. Remove with `exports.ox_target:removeZone(id | name)`.
- Entities:
  - `addLocalEntity(entity | entities, options)` takes entity **handles**.
  - `addEntity(netId | netIds, options)` takes **network ids**.
  - `addModel(models, options)`.
  - `addGlobalVehicle/Ped/Object/Player/Option(options)`.
  - Their `remove*` counterparts take option **names**, so give each option a `name`.
- Everything a resource registered is removed automatically when that resource stops.
- Sources:
  - `COX:ox_target/client/api.lua:54-59`: `function api.addBoxZone(data) if data.debug then utils.warn('Creating new BoxZone with debug enabled.') end data.resource = GetInvokingResource() data.options = checkOptions(data.options) return lib.zones.box(data).id`
  - `COX:ox_target/client/api.lua:88`: `function api.removeZone(id, suppressWarning)`
  - `COX:ox_target/client/api.lua:278`: `function api.addEntity(arr, options)`
  - `COX:ox_target/client/api.lua:285`: `if NetworkDoesNetworkIdExist(netId) then`
  - `COX:ox_target/client/api.lua:327`: `function api.addLocalEntity(arr, options)`
  - `COX:ox_target/client/api.lua:195-196`: `function api.addGlobalVehicle(options) addTarget(vehicles, options, GetInvokingResource())`
  - `COX:ox_target/client/api.lua:414-416`: `AddEventHandler('onClientResourceStop', function(resource) removeResourceGlobals(resource, { peds, vehicles, objects, players }) removeResourceTargets(resource, { models, entities, localEntities })`

**R38. [C] ox_target option shape, and why `groups` is only a UI filter.**
- Shape: `{ name, label, icon, iconColor, distance, groups, items, anyItem, canInteract = function(entity, distance, coords, name, bone) return bool end, onSelect = function(data) end, export, event, serverEvent, command, bones, offset, menuName, openMenu }`.
- `distance` defaults to **7**.
- `data` is `{ entity, coords, distance, zone }`. Exactly one action fires, in priority order: onSelect > export > event > serverEvent > command.
- With `serverEvent`, `entity` is sent as a **network id**.
- `groups` is evaluated **client-side** with `exports.qbx_core:HasGroup`: all jobs and gangs, no duty check. Treat it as a UI filter and re-check job, duty and distance on the server.
- ox_target only `provide`s `'qtarget'`. `exports['qb-target']` does not exist on stock Qbox.
- Sources:
  - `COX:docs/pages/ox_target/TargetOptions.mdx:31`: ``- canInteract?: `function(entity, distance, coords, name, bone)` ``
  - `COX:ox_target/client/main.lua:48`: `if distance > (option.distance or 7) then`
  - `COX:ox_target/client/main.lua:388-389`: `response.entity = response.entity ~= 0 and NetworkGetEntityIsNetworked(response.entity) and NetworkGetNetworkIdFromEntity(response.entity) or 0`
  - `COX:ox_target/client/main.lua:444-445`: `elseif option.serverEvent then TriggerServerEvent(option.serverEvent, getResponse(option, true))`
  - `COX:ox_target/client/framework/qbx.lua:7-8`: `function utils.hasPlayerGotGroup(filter) return QBX:HasGroup(filter)`
  - `COX:ox_target/fxmanifest.lua:45`: `provide 'qtarget'`
  - `QB:qbx_ambulancejob/client/job.lua:312-314`: `canInteract = function() return QBX.PlayerData.job.type == 'ems' end,`

## 12. ox_lib UI and utilities

**R39. [C] `lib.progressBar(data)` / `lib.progressCircle(data)` return `true` when completed, `false` when cancelled or interrupted, and `nil` when they couldn't start. Branch on the result: `if lib.progressBar({...}) then`.**
- `data` fields: `{ duration, label, position = 'middle' | 'bottom' (circle only), useWhileDead, allowRagdoll, allowCuffed, allowFalling, allowSwimming, canCancel, anim = { dict, clip, flag } | { scenario }, prop = { model, bone, pos, rot } | {...}, disable = { move, sprint, car, combat, mouse } }`.
- A call returns `nil` without starting if the player is already dead, ragdolled, cuffed, falling or swimming and the matching `allow*` flag is off.
- A new call waits for any running progress to finish first.
- While a progress bar runs, ox_lib sets `LocalPlayer.state.invBusy = true`.
- Sources:
  - `COX:ox_lib/resource/interface/client/progress.lua:169`: `function lib.progressBar(data)`
  - `COX:ox_lib/resource/interface/client/progress.lua:170`: `while progress ~= nil do Wait(0) end`
  - `COX:ox_lib/resource/interface/client/progress.lua:172`: `if not interruptProgress(data) then`
  - `COX:ox_lib/resource/interface/client/progress.lua:159-161`: `if progress == false or duration <= data.duration then SendNUIMessage({ action = 'progressCancel' }) return false`
  - `COX:ox_lib/resource/interface/client/progress.lua:164`: `return true`
  - `COX:ox_lib/resource/interface/client/progress.lua:80`: `playerState.invBusy = true`

**R40. [C] Menus and dialogs.**
- Context menus:
  - `lib.registerContext({ id, title, menu?, canClose?, onExit?, onBack?, options = { { title, description, icon, iconColor, image, progress, arrow, disabled, readOnly, metadata, menu = 'submenuId', onSelect = function(args) end, args, event, serverEvent } } })`, then `lib.showContext(id)`.
  - `showContext` **throws** on an unknown id.
  - A `serverEvent` option fires `TriggerServerEvent(serverEvent, args)`, so validate `args` on the server.
- Input dialog: `local input = lib.inputDialog(heading, rows, { allowCancel?, size? })`.
  - It returns an array indexed by row, or **nil when cancelled**.
  - Row types: input, number, checkbox, select, slider, multi-select, date, date-range, time, textarea, color.
- Alert dialog: `lib.alertDialog({ header, content, centered?, size?, cancel?, labels = { confirm, cancel } }, timeout?)`.
  - It returns `'confirm'` or `'cancel'`.
  - With a `timeout`, the dialog is closed with a reason and the promise **rejects**, which throws an error in your thread.
- Text UI:
  - `lib.showTextUI(text, { position = 'right-center' | 'left-center' | 'top-center' | 'bottom-center', icon, iconColor, style, alignIcon })` does nothing if the same text is already shown.
  - `lib.hideTextUI()`.
  - `lib.isTextUIOpen()` returns `isOpen, text`.
- Sources:
  - `COX:ox_lib/resource/interface/client/context.lua:57`: `if not contextMenus[id] then error('No context menu of such id found.') end`
  - `COX:ox_lib/resource/interface/client/context.lua:117-119`: `if data.onSelect then data.onSelect(data.args) end if data.event then TriggerEvent(data.event, data.args) end if data.serverEvent then TriggerServerEvent(data.serverEvent, data.args) end`
  - `COX:ox_lib/resource/interface/client/input.lua:43-44`: `---@return string[] | number[] | boolean[] | nil function lib.inputDialog(heading, rows, options)`
  - `COX:ox_lib/web/src/features/dialog/InputDialog.tsx:77`: `fetchNui('inputData');`
  - `COX:ox_lib/resource/interface/client/alert.lua:24-25`: `---@return 'cancel' | 'confirm' | nil function lib.alertDialog(data, timeout)`
  - `COX:ox_lib/resource/interface/client/alert.lua:59`: `if reason then p:reject(reason) else p:resolve() end`
  - `COX:ox_lib/resource/interface/client/textui.lua:22`: `if currentText == text then return end`

**R41. [C]/[S] Points and zones.**
- Points:
  - `lib.points.new({ coords, distance, onEnter = function(self) end, onExit = function(self) end, nearby = function(self) end })` is **client-only**.
  - Distance is re-checked every 300 ms, and `nearby` then runs **every frame** while the player is in range. That makes it the place for `DrawMarker` / `IsControlJustReleased`.
  - `point:remove()`.
- Zones:
  - `lib.zones.box({ coords, size = vec3 (default vec3(2,2,2)), rotation = degrees, debug, onEnter, onExit, inside })`.
  - `lib.zones.sphere({ coords, radius = 2, ... })`.
  - `lib.zones.poly({ points, thickness = 4, ... })`.
  - `zone:remove()`, `zone:contains(vec3)`.
- Zones are shared. On the **server**, `onEnter`/`onExit`/`inside` don't fire, but `zone:contains(GetEntityCoords(GetPlayerPed(src)))` works, which makes it a good server-side location check.
- Sources:
  - `COX:ox_lib/imports/points/client.lua:149`: `function lib.points.new(...)`
  - `COX:ox_lib/imports/points/client.lua:112-117`: `tick = SetInterval(function() for i = nearbyCount, 1, -1 do local point = nearbyPoints[i] if point and point.nearby then point:nearby()`
  - `COX:ox_lib/imports/points/client.lua:126`: `Wait(300)`
  - `COX:ox_lib/imports/zones/shared.lua:342-345`: `local function setZone(data) ---@cast data CZone data.remove = removeZone data.contains = data.contains or contains`
  - `COX:ox_lib/imports/zones/shared.lua:457-460`: `function lib.zones.box(data) data.id = #Zones + 1 data.coords = convertToVector(data.coords) data.size = data.size and convertToVector(data.size) / 2 or vec3(2)`
  - `COX:docs/pages/ox_lib/Modules/Zones/Shared.mdx:9`: ``Currently zones only have basic support on the server side. Some features will not work such as `onEnter`, `onExit`,``

**R42. [C] Streaming helpers and the "closest" helpers.**
- `lib.requestModel(model, timeout?)` returns the model **hash**. `lib.requestAnimDict(dict, timeout?)` returns the dict name.
  - Both **throw an error** on an invalid asset or a timeout.
  - The real default timeout is 30000 ms, despite the "10000" doc comment.
  - Release what you loaded: `SetModelAsNoLongerNeeded` / `RemoveAnimDict`.
- [C] `lib.getClosestPlayer(coords, maxDistance = 2.0, includePlayer?)` returns `playerId, ped, coords`.
  - **`playerId` is the client player index, not the server id.** Convert it with `GetPlayerServerId(playerId)` before sending it to the server.
- [S] `lib.getClosestPlayer(coords, maxDistance, ignorePlayerId?)` returns a server id.
- [SH] `lib.getClosestVehicle(coords, maxDistance = 2.0, includePlayerVehicle?)` returns `vehicle, coords`.
- Sources:
  - `COX:ox_lib/imports/requestModel/client.lua:12-13`: `---@return number model function lib.requestModel(model, timeout)`
  - `COX:ox_lib/imports/requestModel/client.lua:18`: `error(("attempted to load invalid model '%s'"):format(model))`
  - `COX:ox_lib/imports/streamingRequest/client.lua:26`: `timeout or 30000)`
  - `COX:ox_lib/imports/requestModel/client.lua:11`: `Default is 10000.`
  - `COX:ox_lib/imports/getClosestPlayer/client.lua:16`: `local players = GetActivePlayers()`
  - `COX:ox_lib/imports/getClosestPlayer/client.lua:18`: `maxDistance = maxDistance or 2.0`
  - `COX:ox_lib/imports/getClosestPlayer/server.lua:11`: `---@param ignorePlayerId? number|false The player server ID to ignore.`
  - `COX:ox_lib/imports/getClosestVehicle/shared.lua:14`: `function lib.getClosestVehicle(coords, maxDistance, includePlayerVehicle)`

**R43. [SH] Locale, cron and print.**
- Locale:
  - Put `ox_lib 'locale'` in the manifest, as qbx_core and the qbx jobs do, or call `lib.locale()`.
  - It loads `locales/en.json` and merges the convar language over it. The files must be in `files {}`.
  - `locale('key', ...)` runs `string.format` on the string, and **returns the key itself** when the key is missing.
- Cron:
  - `lib.cron.new('*/5 * * * *', function(task, date) end, { debug = false })` is **server-only**.
  - The day-of-week field is **1–7 starting Sunday**, not cron's 0–6.
- Print: `lib.print.error/warn/info/verbose/debug(...)`, filtered by the convar `ox:printlevel` (default `info`).
- Sources:
  - `QB:qbx_core/fxmanifest.lua:9`: `ox_lib 'locale'`
  - `COX:ox_lib/init.lua:291-292`: `for i = 1, GetNumResourceMetadata(cache.resource, 'ox_lib') do local name = GetResourceMetadata(cache.resource, 'ox_lib', i - 1)`
  - `COX:ox_lib/imports/locale/shared.lua:32-43`: `function locale(str, ...) local lstr = dict[str] if lstr then if ... then return lstr and lstr:format(...) end return lstr end return str`
  - `COX:ox_lib/imports/locale/shared.lua:51`: `local data = LoadResourceFile(cache.resource, ('locales/%s.json'):format(key))`
  - `COX:ox_lib/imports/cron/server.lua:436`: ``---Day of the week is a range of `1-7` starting from Sunday and allows short-names (i.e. sun, mon, tue).``
  - `COX:ox_lib/imports/cron/server.lua:438`: `function lib.cron.new(expression, job, options)`
  - `COX:ox_lib/imports/print/shared.lua:28`: `return printLevel[GetConvar(convarResource, GetConvar(convarGlobal, 'info'))]`

## 13. Vehicles

**R44. [S] Spawn vehicles on the server with `qbx.spawnVehicle(params)`. It returns `netId, entity` and throws on failure, so wrap it in `pcall` the way official jobs do.**
- Call shape:
  ```lua
  local ok, netId, veh = pcall(qbx.spawnVehicle, {
      model = joaat('name'), -- or a backtick hash
      spawnSource = vec4(...) | vec3(...) | ped,
      warp = ped | true,
      props = { plate = 'ABC123', ... },
      bucket = n,
  })
  ```
- Pass properties (including the plate) **in `props`** instead of setting them after spawn, as the developer guide says.
- For an owned vehicle, set `Entity(veh).state.vehicleid` to its `player_vehicles` id.
- Spawning needs a connected client to own the entity. It waits up to 5 s for an owner and errors if none appears. When `props.plate` is set, it re-spawns up to 3 times if the plate doesn't apply within 1 s.
- On the client, wait for the vehicle with `lib.waitFor(function() if NetworkDoesEntityExistWithNetworkId(netId) then return NetToVeh(netId) end end)`.
- Sources:
  - `QB:qbx_core/modules/lib.lua:286`: `function qbx.spawnVehicle(params)`
  - `QB:qbx_core/modules/lib.lua:344`: `end, 'client never set as owner', 5000)`
  - `QB:qbx_core/modules/lib.lua:347`: `error('Deleting vehicle which timed out finding an owner')`
  - `QB:qbx_core/modules/lib.lua:369`: `end, 'Failed to set vehicle properties within 1 second', 1000)`
  - `QB:qbx_core/modules/lib.lua:383`: `error('unable to successfully spawn vehicle after 3 attempts')`
  - `QB:qbx_core/modules/lib.lua:389`: `return netId, veh`
  - `QB:qbox-docs/docs/introduction/developers.mdx:36-37`: `Do not manually set the properties after the vehicle exists. This is an anti-pattern and may cause issues if the client is not the entity owner.`
  - `QB:qbox-docs/docs/introduction/developers.mdx:34`: `the vehicle's vehicleid statebag should be set to the id from the player_vehicles table.`
  - `QB:qbx_garbagejob/server/main.lua:159`: `local success, netId, vehicle = pcall(qbx.spawnVehicle, {`

**R45. [S]/[C] qbx_vehiclekeys works on the vehicle entity, not the plate.**
- [S] `exports.qbx_vehiclekeys:GiveKeys(source, vehicle, skipNotification?)` and `RemoveKeys(source, vehicle, skipNotification?)` return `true` on change or `nil`. `HasKeys(source, vehicle)` returns a boolean.
- [C] `exports.qbx_vehiclekeys:HasKeys(vehicle?)` defaults to `cache.vehicle`.
- Keys are tracked per vehicle `sessionId` statebag in the player statebag `keysList`.
- Plate-based QB calls (`TriggerEvent('vehiclekeys:client:SetOwner', plate)`, `exports['qb-vehiclekeys']:*`) exist only in qbx_vehiclekeys' bridge, behind the convar `qbx_vehiclekeys:enableBridge`, and are proximity-checked. Don't generate them.
- Sources:
  - `QB:qbx_vehiclekeys/server/keys.lua:89`: `function GiveKeys(source, vehicle, skipNotification)`
  - `QB:qbx_vehiclekeys/server/keys.lua:93`: `local sessionId = Entity(vehicle).state.sessionId or exports.qbx_core:CreateSessionId(vehicle)`
  - `QB:qbx_vehiclekeys/server/keys.lua:63`: `function RemoveKeys(source, vehicle, skipNotification)`
  - `QB:qbx_vehiclekeys/server/keys.lua:111`: `function HasKeys(src, vehicle)`
  - `QB:qbx_vehiclekeys/client/functions.lua:32-33`: `function HasKeys(vehicle) vehicle = vehicle or cache.vehicle`
  - `QB:qbx_vehiclekeys/bridge/qb/server.lua:1`: `if GetConvar('qbx_vehiclekeys:enableBridge', 'true') ~= 'true' then return end`
  - `QB:qbx_core/config/server.lua:120-121`: `giveVehicleKeys = function(src, plate, vehicle) return exports.qbx_vehiclekeys:GiveKeys(src, vehicle)`
  - `QB:qbx_garbagejob/server/main.lua:173`: `exports.qbx_vehiclekeys:GiveKeys(source, vehicle)`

**R46. [SH] Plates and fuel.**
- `qbx.getVehiclePlate(vehicle)` returns the plate **trimmed**. GTA pads plates with spaces, so compare trimmed plates.
- `qbx.generateRandomPlate(pattern?)` uses `lib.string.random` (default pattern 8 characters), upper-cases the result, and does **not** check uniqueness.
- Fuel (ox_fuel): the level lives in the entity statebag **`Entity(veh).state.fuel`** (0–100).
  - Read it there; official qbx code does `Entity(vehicle).state.fuel or 100`.
  - Set it through the statebag, for example server-side `Entity(veh).state.fuel = 100`.
- Sources:
  - `QB:qbx_core/modules/lib.lua:207-210`: `function qbx.getVehiclePlate(vehicle) local plate = GetVehicleNumberPlateText(vehicle) if not plate then return end return qbx.string.trim(plate)`
  - `QB:qbx_core/modules/lib.lua:214`: `---Note that the generated plate may or may not be already used by an existing vehicle.`
  - `QB:qbx_core/modules/lib.lua:219-220`: `pattern = pattern or '........' return lib.string.random(pattern):upper()`
  - `OVX:docs/content/docs/ox_fuel/Shared.mdx:8`: `local fuel = Entity(vehicleId).state.fuel`
  - `OVX:docs/content/docs/ox_fuel/Shared.mdx:14`: `Entity(vehicleId).state.fuel = fuelAmount`
  - `OVX:ox_fuel/server.lua:18-20`: `fuel = math.clamp(fuel, 0, reduceOnly and state.fuel or 100) state:set('fuel', fuel, true)`
  - `QB:qbx_smallresources/qbx_vehiclepush/client.lua:71`: `(Entity(vehicle).state.fuel or 100) < 3`

## 14. Society / boss money

**R47. [S] Society money goes through Renewed-Banking, not qbx_management.**
- Calls used by official resources:
  - `exports['Renewed-Banking']:addAccountMoney(account, amount)`
  - `exports['Renewed-Banking']:removeAccountMoney(account, amount)`
  - `exports['Renewed-Banking']:getAccountMoney(account)`
- Renewed-Banking is **not in the corpus**, so its return values can't be verified. qbx_vehicleshop annotates its wrapper `@return boolean` and checks `GetResourceState` first. qbx_policejob wraps the call in `pcall` and refunds on failure. Do the same.
- qbx_management:
  - Server export: only `RegisterBossMenu({ groupName, type = 'job' | 'gang', coords, size?, rotation? })`.
  - Client exports: `OpenBossMenu`, `AddBossMenuItem`, `AddGangMenuItem`, `RemoveBossMenuItem`, `RemoveGangMenuItem`.
  - **`exports.qbx_management:AddMoney` does not exist.** qbx_phone still calls it, which is a stale call.
- Sources:
  - `QB:qbx_core/config/server.lua:128-129`: `getSocietyAccount = function(accountName) return exports['Renewed-Banking']:getAccountMoney(accountName)`
  - `QB:qbx_core/config/server.lua:132-133`: `removeSocietyMoney = function(accountName, payment) return exports['Renewed-Banking']:removeAccountMoney(accountName, payment)`
  - `QB:qbx_vehicleshop/config/server.lua:21-24`: `---@return boolean addSocietyFunds = function(society, amount) -- function to add funds to society if GetResourceState('Renewed-Banking'):find('started') then return exports['Renewed-Banking']:addAccountMoney(society, amount)`
  - `QB:qbx_policejob/server/main.lua:630-634`: `local success, deposited = pcall(function() return exports['Renewed-Banking']:addAccountMoney('police', fineAmount) end) if not success or not deposited then targetPlayer.Functions.AddMoney('bank', fineAmount, 'police-fine-refund')`
  - `QB:qbx_management/server/main.lua:408`: `exports('RegisterBossMenu', registerBossMenu)`
  - `QB:qbx_management/client/main.lua:255`: `exports('OpenBossMenu', OpenBossMenu)`
  - `QB:qbx_phone/server/main.lua:275`: `exports.qbx_management:AddMoney(society, amount)`

## 15. Database (oxmysql)

**R48. [S] What each oxmysql call returns from `.await`.**
- `MySQL.query.await(sql, params)` → an array of rows. A SELECT with no rows gives an empty table. Non-SELECT statements give the result header (`affectedRows`, `insertId`).
- `MySQL.single.await` → the first row, or `nil`.
- `MySQL.scalar.await` → the first column of the first row, or `nil`.
- `MySQL.insert.await` → `insertId`.
- `MySQL.update.await` → **`affectedRows`** (a number; 0 when nothing matched). Use it for "did my conditional UPDATE apply".
- Parameters: an array for `?` placeholders, or a table for named `@name` / `:name` placeholders.
- `MySQL.Async.*` and `MySQL.Sync.*` (`fetchAll`, `execute`…) are legacy aliases. Generate `MySQL.<method>.await`.
- Sources:
  - `OVX:oxmysql/src/utils/parseResponse.ts:6-17`: `case 'insert': return (result as ResultSetHeader)?.insertId ?? null; case 'update': return (result as ResultSetHeader)?.affectedRows ?? null; case 'single': return (result as RowDataPacket[])?.[0] ?? null; case 'scalar':`
  - `OVX:oxmysql/lib/MySQL.lua:87-88`: `for _, method in pairs({ 'scalar', 'single', 'query', 'insert', 'update', 'prepare', 'transaction', 'rawExecute',`
  - `OVX:oxmysql/lib/MySQL.lua:99-105`: `local alias = { fetchAll = 'query', fetchScalar = 'scalar', fetchSingle = 'single', insert = 'insert', execute = 'update',`
  - `OVX:oxmysql/src/utils/parseArguments.ts:8`: `if (query.includes(':') || query.includes('@')) {`
  - `OVX:docs/content/docs/oxmysql/Functions/update.mdx:5`: `Returns the number of rows affected by the query.`

**R49. [S] SQL errors throw from `.await` and are silent in callback form. Transactions return a boolean instead of throwing.**
- **`.await` throws** on an SQL error: the promise is rejected and the error is raised in your thread.
- The callback form prints the error and **never calls your callback**, unless the resource sets `mysql_option 'return_callback_errors'`.
- `MySQL.transaction.await(queries, sharedParams?)` returns `true` (committed) or `false` (rolled back). It never throws.
  - `queries` is `{ { query = sql, values = {...} }, ... }`, or `{ { sql, {...} }, ... }`, or an array of SQL strings with shared named params.
- Sources:
  - `OVX:oxmysql/lib/MySQL.lua:18-23`: `fn(nil, query, parameters, function(result, error) if error then return p:reject(error) end p:resolve(result)`
  - `OVX:oxmysql/src/logger/index.ts:56-58`: `if (cb && isPromise) { try { return cb(null, output);`
  - `OVX:oxmysql/src/logger/index.ts:64`: `console.error(output);`
  - `OVX:oxmysql/src/database/rawTransaction.ts:54-58`: `await connection.commit(); response = true; } catch (err: any) { await connection.rollback().catch(() => {});`
  - `OVX:docs/content/docs/oxmysql/Functions/transaction.mdx:8`: `The return value is a boolean, which is the result of the transaction.`

**R50. [S] `MySQL.prepare.await(sql, params)` has different placeholder rules and return shapes from `query`.**
- Only `?` placeholders work. Named placeholders "will throw an error".
- What a SELECT returns depends on the result:
  - 1 row with 1 column → the **value**;
  - 1 row → the **row**;
  - more than 1 row → an **array of rows**;
  - 0 rows → `nil`.
- For INSERT/UPDATE/DELETE it returns `insertId` / `affectedRows`. That only works when the statement **starts with an uppercase** `INSERT ` / `UPDATE ` / `DELETE ` keyword; lowercase falls through and returns `nil`.
- An array of parameter arrays runs a batch.
- Sources:
  - `OVX:docs/content/docs/oxmysql/Functions/prepare.mdx:9`: `You can only use ? value placeholders, ?? column placeholders and named placeholders will throw an error`
  - `OVX:oxmysql/src/database/rawExecute.ts:73-77`: `if (response.length === 1) { if (unpack && type === null) { if (response[0][0] && Object.keys(response[0][0]).length === 1) { cb(Object.values(response[0][0])[0]); } else cb(response[0][0]);`
  - `OVX:oxmysql/src/utils/parseExecute.ts:6-12`: `switch (query.substring(0, query.indexOf(' '))) { case 'INSERT': return 'insert'; case 'UPDATE': return 'update'; case 'DELETE': return 'update';`

## 16. Security patterns

**R51. [S] The official server-side validation pattern: every client-reachable handler (net event or `lib.callback.register`) re-checks everything.**
- The checks, in order:
  - `GetPlayer` nil check;
  - job (and duty);
  - distance between `GetEntityCoords(GetPlayerPed(source))` and a server-known coordinate;
  - strict argument types (`type(...)`, `math.type(x) == 'integer'`, bounds, index into a server table instead of trusting coords);
  - per-player state and a re-entrancy guard;
  - charge, act, refund on failure.
- Cooldowns use `os.time()` per source.
- Client handlers for events only the server should fire start with `if GetInvokingResource() then return end`.
- ox_inventory already enforces stash and shop `groups`/`coords` (R35), as long as you pass them.
- Sources:
  - `QB:qbx_garbagejob/server/main.lua:18-20`: `local function isNear(source, coords, maxDistance) local ped = GetPlayerPed(source) return ped > 0 and #(GetEntityCoords(ped) - coords) <= maxDistance`
  - `QB:qbx_garbagejob/server/main.lua:136`: `if type(spawnIndex) ~= 'number' or spawnIndex % 1 ~= 0 then return end`
  - `QB:qbx_garbagejob/server/main.lua:141-143`: `local player = exports.qbx_core:GetPlayer(source) if not player or not isGarbageWorker(player) then return end if not isNear(source, sharedConfig.locations.paycheck.coords, 5.0) then return end`
  - `QB:qbx_garbagejob/server/main.lua:166-167`: `if not success or not netId or not vehicle or vehicle == 0 or not DoesEntityExist(vehicle) then player.Functions.AddMoney('bank', sharedConfig.truckPrice, 'garbage-deposit-refund')`
  - `QB:qbx_management/server/main.lua:119`: `if not group or not group.isboss or type(citizenId) ~= 'string' or math.type(newGrade) ~= 'integer' or newGrade < 0 then return end`
  - `QB:qbx_taxijob/server/main.lua:126-128`: `local now = os.time() local last = lastPayTime[src] if last and (now - last) < config.payCooldownSeconds then`
  - `QB:qbx_vehiclekeys/server/keys.lua:146-148`: `lib.callback.register('qbx_vehiclekeys:server:giveKeys', function(source, netId) local vehicle = NetworkGetEntityFromNetworkId(netId) if not IsPlayerNearVehicle(source, vehicle) then return end`
  - `QB:qbx_core/client/events.lua:48-49`: `RegisterNetEvent('QBCore:Command:TeleportToPlayer', function(coords) if GetInvokingResource() then return end`

**R52. [S] Anti-patterns that appear in official code. Do not copy them.**
- `qbx_policejob:server:spawnVehicle`: the client picks model, coords, plate, the keys flag and `vehicleid`, and there is no job or distance check.
- qbx_crypto `ExchangeSuccess`: it checks `amount < 0` where `Search` returns 0 for none, ignores the `RemoveItem` result, then pays crypto. Use `< 1` and check the removal first.
- ox_fuel `ox_fuel:pay`: the client chooses both the price and the fuel amount.
- qbx_hud `hud:server:RelieveStress`: the client chooses the amount (bounded to 1–100).
- qbx_vehiclekeys registers the server-local `QBCore:Server:OnPlayerUnload` as a **net** event, which any client can then fire.
- qbx_taxijob `NpcPay` still accepts a client-chosen fare. It is bounded by `maxFare = 2000`, a 5 s cooldown, a job check and a location check, but the payout should be server-computed.
- Sources:
  - `QB:qbx_policejob/server/main.lua:108-109`: `lib.callback.register('qbx_policejob:server:spawnVehicle', function(source, model, coords, plate, giveKeys, vehId) local netId, veh = qbx.spawnVehicle({`
  - `QB:qbx_crypto/server/main.lua:242-244`: `local amount = exports.ox_inventory:Search(src, 'count', 'cryptostick') if amount < 0 then`
  - `QB:qbx_crypto/server/main.lua:252-253`: `exports.ox_inventory:RemoveItem(src, 'cryptostick', 1) Player.Functions.AddMoney('crypto', Amount)`
  - `OVX:ox_fuel/server.lua:45-48`: `RegisterNetEvent('ox_fuel:pay', function(price, fuel, netid) assert(type(price) == 'number', ('Price expected a number, received %s'):format(type(price))) local source = source if not payMoney(source, price) then return end`
  - `QB:qbx_hud/server/main.lua:56`: `RegisterNetEvent('hud:server:RelieveStress', function(amount)`
  - `QB:qbx_vehiclekeys/server/keys.lua:41`: `RegisterNetEvent('QBCore:Server:OnPlayerUnload', onPlayerUnload)`
  - `QB:qbx_taxijob/server/main.lua:120-121`: `local paymentAmount = tonumber(payment) if paymentAmount == nil or paymentAmount <= 0 or paymentAmount > config.maxFare then`

## 17. Renamed / deprecated (what 2021–2023 training data gets wrong)

**R53. Replacement map (Qbox docs + bridge deprecations).**

| QBCore-era code | Qbox replacement |
|---|---|
| `QBCore.Functions.*` | `exports.qbx_core:*` |
| `QBCore.Functions.GetPlayerData()` | `QBX.PlayerData` |
| `QBCore.Functions.GetPlate` | `qbx.getVehiclePlate` |
| `QBCore.Shared.Jobs` / `QBCore.Shared.Gangs` | `exports.qbx_core:GetJobs()` / `GetGangs()` |
| `QBCore.Shared.Vehicles` | `exports.qbx_core:GetVehiclesByName()` |
| `QBCore.Shared.Items` | `exports.ox_inventory:Items()` |
| `exports['qb-core']:DrawText` | `lib.showTextUI` |
| `exports['qb-core']:HideText` / `KeyPressed` | `lib.hideTextUI` |
| `QBCore.Functions.Progressbar` | `lib.progressBar` |
| `QBCore.Functions.SpawnVehicle` | server `qbx.spawnVehicle` |
| `QBCore.Commands.Add` | `lib.addCommand` |
| `QBCore.Functions.HasItem` | ox_inventory `Search` / `GetItemCount` |
| `Player.Functions.AddItem` / `RemoveItem` | ox_inventory exports |
| `QBCore.Functions.LoadModel` / `RequestAnimDict` | `lib.requestModel` / `lib.requestAnimDict` |
| `CreateCallback` / `TriggerCallback` | `lib.callback` |

- **qb-inventory is incompatible**: qbx_core asserts it is not running.
- Items live in `ox_inventory/data/items.lua` (R34). Jobs and gangs live in `qbx_core/shared/jobs.lua` / `gangs.lua`, with lowercase names and integer grades (R15).
- Across the ~50 official qbx resources there are 0 uses of qb-menu, qb-input, qb-inventory, `QBCore.Functions.Progressbar` or `TriggerCallback`.
- There are 34 files using `lib.progressBar`/`lib.progressCircle`, 20 using `lib.registerContext`, 11 using `lib.inputDialog`, 27 using `exports.ox_target:` and 34 using `lib.zones`.
- The single `qb-target` call left (qbx_drugs) carries a "Move to ox_target" TODO.
- Sources:
  - `QB:qbox-docs/docs/introduction/converting.mdx:70`: `QBCore.Functions. -> exports.qbx_core:`
  - `QB:qbox-docs/docs/introduction/converting.mdx:78`: `QBCore.Shared.Items -> exports.ox_inventory:Items()`
  - `QB:qbox-docs/docs/introduction/converting.mdx:82`: `exports['qb-core']:DrawText(text, position) -> lib.showTextUI(text, { position = position })`
  - `QB:qbx_core/bridge/qb/client/functions.lua:83`: `---@deprecated use lib.progressBar from ox_lib`
  - `QB:qbx_core/bridge/qb/server/functions.lua:48`: `---@deprecated use qbx.spawnVehicle from modules/lib.lua`
  - `QB:qbx_core/bridge/qb/server/commands.lua:3-4`: `---@deprecated function commands.Add(name, help, arguments, argsrequired, callback, permission)`
  - `QB:qbx_core/server/player.lua:890`: `---@deprecated use ox_inventory exports directly`
  - `QB:qbx_core/server/player.lua:1105`: `assert(GetResourceState('qb-inventory') ~= 'started', 'qb-inventory is not compatible with qbx_core. use ox_inventory instead')`
  - `QB:qbx_drugs/client/deliveries.lua:208-210`: `---@todo Move to ox_target exports['qb-target']:AddBoxZone(`

**R54. ox fork choice: write code that runs on both communityox and overextended ox_lib / ox_inventory / ox_target.**
- What each side points to:
  - The official Qbox recipe downloads the **overextended** builds.
  - The qbx_core README lists overextended.
  - qbx_core code comments link coxdocs.dev (communityox).
  - At these clones, overextended is ahead: ox_lib 3.40.0 vs 3.32.3, ox_inventory 2.48.0 vs 2.45.0, ox_target 1.18.1 vs 1.18.0.
- Everything in R1–R52 holds on both, apart from the differences already noted: RemoveItem's extra reasons, the hookId type, and the extra 4th return value (vehicle) of the overextended client `lib.getClosestPlayer`.
- ox_lib modules present only in overextended 3.40.0 (`imports/` dirs): `gameEntity`, `heap`, `hook`, `lru`, `map`, `ped`, `player`, `prop`, `registerHook`, `ringbuffer`, `set`, `uuid`, `vehicle`. Don't use them in portable code.
- ox_target's `client/api.lua`, `client/main.lua` and `framework/qbx.lua` are byte-identical in both forks.
- Sources:
  - `QB:txAdminRecipe/qbox.yaml:425`: `url: https://github.com/overextended/ox_lib/releases/latest/download/ox_lib.zip`
  - `QB:txAdminRecipe/qbox.yaml:453`: `url: https://github.com/overextended/ox_inventory/releases/latest/download/ox_inventory.zip`
  - `QB:qbx_core/README.md:31`: `- [ox_lib](https://github.com/overextended/ox_lib)`
  - `QB:qbx_core/modules/lib.lua:215`: `https://coxdocs.dev/ox_lib/Modules/String/Shared#stringrandom`
  - `COX:ox_lib/fxmanifest.lua:9`: `version '3.32.3'`
  - `OVX:ox_lib/fxmanifest.lua:9`: `version '3.40.0'`
  - `COX:ox_inventory/fxmanifest.lua:7`: `version '2.45.0'`
  - `OVX:ox_inventory/fxmanifest.lua:7`: `version '2.48.0'`
  - `OVX:ox_lib/imports/getClosestPlayer/client.lua:44`: `return closestId, closestPed, closestCoords, closestVehicle`

---

## Not found / not verifiable in the corpus

- `qbx_core:server:playerLoaded` / `qbx_core:client:playerLoaded` events: not found. Use the names in R25–R27.
- A `minusLimit` (or any bank overdraft limit) in qbx_core: not found. Only `dontAllowMinus` exists (R12).
- `exports.qbx_management:AddMoney` / society-money exports in qbx_management: not found (R47).
- Renewed-Banking source (return values of `addAccountMoney` / `removeAccountMoney` / `getAccountMoney`): not in the corpus.
- qbx_vehicles source: not in the corpus. Only its docs are (`QB:qbox-docs/docs/resources/qbx_vehicles/exports/server.mdx`: `CreatePlayerVehicle(request)` → `vehicleId?, errorResult?`, `GetPlayerVehicle(vehicleId, filters)`, `GetVehicleIdByPlate(plate)`…).
- A `qb-target` provider on stock Qbox: not found. ox_target provides only `qtarget` (R38).
- Convar name case: qbx_core reads `qbx:enablebridge` while the docs and recipe write `qbx:enableBridge`. The corpus does not show whether FXServer convar lookup is case-insensitive.
- Whether tables returned through `exports.qbx_core:GetPlayer()` are copies (cross-resource export serialisation): not documented in the corpus. Official resources route every change through a setter export or `player.Functions.*` (R29); generated code should do the same and never rely on assigning into `PlayerData`.
