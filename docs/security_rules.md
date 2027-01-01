# ScriptForge security, manifest & NUI wiring rules

Generated from `backend/security_scan.py` (`RULES`) — edit the code, then run
`python3 backend/tools/render_security_rules.py` to refresh this file.

Stages: **security** (client-reachable handlers, sandbox, injection), **nui** (NUI wiring:
the messages client Lua sends against the page's `message` listener, the callbacks the page
posts to against `RegisterNUICallback`, NUI focus release paths, and undeclared identifiers in
the page's JavaScript — the JavaScript side needs tree-sitter and is skipped without it),
**manifest** (fxmanifest, framework API and native use).

Every rule describes a publicly documented FiveM failure pattern and links its
source. No third-party code is copied here or into the test fixtures: the
vulnerable/safe fixtures under `backend/tests/fixtures/security/` were written
for this project.

Severity: **critical** — a cheat client can mint money/items, run code or commands, or
act on other players with no precondition. **high** — easy exploit, a resource that
breaks at start, or a UI that cannot work (a menu that never opens, a cursor that never
goes away). **medium** — needs extra conditions, or a correctness bug with security
impact. **low** — hardening.

Critical and high findings are fed back into ScriptForge's correction retry (one retry,
shared with the static validator). Findings never block delivery on their own.

| id | severity | stage | title |
|----|----------|-------|-------|
| `net-event-client-chosen-player` | critical | security | Client-reachable handler acts on a player the client chose |
| `client-trusted-value` | critical | security | Money/item amount, price or item name taken from the client |
| `reward-no-distance-or-cooldown` | high | security | Reward handler without a server-side distance or cooldown/state check |
| `purchase-without-balance-check` | high | security | Purchase charged to an account that can go negative, with no balance read first |
| `exec-command-injection` | critical | security | ExecuteCommand built from client input |
| `dynamic-code-load` | critical | security | load()/loadstring()/dofile() on non-constant code |
| `sql-string-concat` | critical | security | SQL query built by string concatenation |
| `nui-text-input-no-focus` | high | security | NUI text input without SetNuiFocus(true, true) |
| `manifest-game-invalid` | high | manifest | fxmanifest `game` is not gta5/rdr3/common (e.g. 'gtav') |
| `sandbox-restricted-library` | high | security | package / io / os.execute / debug use |
| `save-resource-file-outside` | high | security | SaveResourceFile outside the resource's own folder |
| `framework-wrong-export` | high | manifest | Export or API from the wrong framework |
| `source-after-yield` | medium | security | `source` read after a yield or inside a callback |
| `internal-event-net-exposed` | high | security | Server-internal event registered as a net event |
| `job-management-without-rank-check` | high | security | Job hire/fire/promote checks the caller's job but not their rank |
| `player-action-without-caller-check` | high | security | Acts on a client-chosen player with no check on the caller |
| `stash-without-access-control` | low | security | Inventory stash registered with neither an owner nor groups |
| `command-no-permission` | high | security | Privileged command without a permission check |
| `nui-html-injection` | medium | security | NUI renders dynamic text as HTML (innerHTML / .html()) |
| `webhook-exposed-to-client` | high | security | Discord webhook URL in a client/shared file |
| `manifest-missing-import` | high | manifest | Library global used without its fxmanifest import |
| `manifest-undeclared-dependency` | low | manifest | Export from a resource not listed in dependencies |
| `framework-funcref-type-check` | high | manifest | type() of a cross-resource framework function compared with 'function' |
| `native-unknown` | high | manifest | Call to a native that does not exist |
| `native-wrong-side` | high | manifest | Native called on the side that does not have it |
| `sql-column-missing` | high | manifest | Query names a column its table does not have |
| `net-event-not-registered` | high | manifest | Framework event from the server without RegisterNetEvent |
| `item-check-then-wait` | medium | security | Item or money checked, then taken only after a wait |
| `nui-message-unhandled` | high | nui | Lua sends a NUI message the page never handles |
| `nui-callback-missing` | high | nui | NUI page posts to a callback no client script registers |
| `nui-focus-trap` | high | nui | SetNuiFocus(true) with no reachable release |
| `nui-undeclared-identifier` | high | nui | NUI JavaScript reads a variable that is not declared |

## `net-event-client-chosen-player`

- **Severity:** critical (stage: security)
- **Detect:** A net event / server callback / command handler looks up a player (GetPlayer, GetPlayerFromId, GetPlayerPed, qbx GetPlayer, Player()) from a client-supplied argument instead of `source`, then pays, charges, gives, removes or changes jobs on that player — with no permission or job/role check on the caller. Also (high): a handler that pays/charges without ever resolving the caller from `source`.
- **Fix:** Resolve the acting player from `source` (local src = source; GetPlayer(src)). Only act on another player after checking the caller's permission/job server-side, and never trust a client-sent player id alone.
- **Source:** https://docs.fivem.net/docs/scripting-manual/working-with-events/listening-for-events/
- **Also:** https://docs.fivem.net/docs/developers/server-security/

## `client-trusted-value`

- **Severity:** critical (stage: security)
- **Detect:** A value that arrives as a handler argument (or is derived from one) reaches the amount/price of AddMoney/RemoveMoney/addAccountMoney/removeAccountMoney/SetMoney or the item/count of AddItem/RemoveItem/addInventoryItem/addWeapon, without being matched against server data. Not reported behind an admin check (IsPlayerAceAllowed / group / restricted command) or when a job-checked caller acts on another player; a job check never lets the caller pick their own pay.
- **Fix:** Let the client send only an identifier (e.g. which item); look up the price, reward and limits in server-side Config. Validate counts as positive integers within a maximum, and reject item names that are not in a server-side list.
- **Source:** https://docs.fivem.net/docs/scripting-reference/runtimes/lua/functions/TriggerServerEvent/
- **Also:** https://github.com/qbcore-framework/qb-inventory/issues/461
- **Also:** https://forum.cfx.re/t/how-hackers-can-exploit-your-servers-and-what-to-do-about-it/702213
- **Also:** https://docs.fivem.net/docs/developers/server-security/

## `reward-no-distance-or-cooldown`

- **Severity:** high (stage: security)
- **Detect:** A client-reachable handler gives money/items/weapons that the server decides, is not an exchange (nothing is removed first) and is not permission-gated, but has no distance check (#(coords - target), GetDistanceBetweenCoords, zone contains) and/or no cooldown/state check (timer comparison, per-player busy/cooldown table, job-in-progress flag). Both missing: high; one missing: medium.
- **Fix:** Before paying: check #(GetEntityCoords(GetPlayerPed(src)) - Config.Location) on the server, and gate on server state (an active-job/robbed flag or a per-player cooldown keyed by citizenid/identifier) so the event cannot be fired from anywhere or spammed.
- **Source:** https://docs.fivem.net/docs/developers/server-security/
- **Also:** https://github.com/qbcore-framework/qb-storerobbery/pull/34
- **Also:** https://github.com/qbcore-framework/qb-storerobbery/issues/42

## `purchase-without-balance-check`

- **Severity:** high (stage: security)
- **Detect:** A client-reachable handler charges the calling player and then grants money, an item, a weapon, a job or a database row, without reading that player's balance first, on an account the framework lets go below zero: Qbox 'bank' (qbx_core's dontAllowMinus only covers cash and crypto, so RemoveMoney on bank always returns true), QBCore 'bank' (down to MinusLimit, -5000 by default) and every ESX account (removeAccountMoney/removeMoney subtract without checking). Gating on RemoveMoney's boolean does not stop it there.
- **Fix:** Read the balance first and refuse when it is short: Player.PlayerData.money.bank < price (QBCore/Qbox, or exports.qbx_core:GetMoney(src, 'bank')), xPlayer.getAccount('bank').money < price (ESX). Then remove the money, check RemoveMoney's boolean where it returns one, and grant only after both.
- **Source:** https://github.com/Qbox-project/qbx_core/blob/main/config/server.lua
- **Also:** https://github.com/qbcore-framework/qb-core/blob/main/config.lua
- **Also:** https://github.com/esx-framework/esx_core/blob/main/%5Bcore%5D/es_extended/server/classes/player.lua

## `exec-command-injection`

- **Severity:** critical (stage: security)
- **Detect:** ExecuteCommand's command string contains a client-supplied handler argument (critical) or a player name from GetPlayerName (high, players choose their names). Console commands run with the server's own permissions.
- **Fix:** Never build console commands from client text. Call the API directly (DropPlayer, SetPlayerRoutingBucket, an export) or map the client's choice to a fixed server-side command after validating it against a whitelist.
- **Source:** https://docs.fivem.net/docs/server-manual/server-commands/
- **Also:** https://github.com/citizenfx/fivem/blob/master/ext/native-decls/ExecuteCommand.md

## `dynamic-code-load`

- **Severity:** critical (stage: security)
- **Detect:** load, loadstring, dofile or loadfile is called with something other than a string literal — the shape of remote-code backdoors (PerformHttpRequest + load) and of handlers that execute client-sent code.
- **Fix:** Remove dynamic code loading. Generated resources never need to compile code at runtime; use data (json.decode) instead of code.
- **Source:** https://www.lua.org/manual/5.4/manual.html#pdf-load
- **Also:** https://forum.cfx.re/t/fivem-anti-backdoor-anti-cipher-panel/5179430

## `sql-string-concat`

- **Severity:** critical (stage: security)
- **Detect:** A MySQL.* / exports.oxmysql / ghmattimysql / mysql-async query string is built with `..` or string.format from values other than literals, server Config and what is computed from them alone, file constants included (a configured table or column name cannot be a placeholder). Critical when a client-supplied value is spliced in, high otherwise.
- **Fix:** Use ? placeholders and pass values in the parameter table: MySQL.query.await('SELECT * FROM t WHERE id = ?', { id }).
- **Source:** https://overextended.dev/oxmysql/placeholders

## `nui-text-input-no-focus`

- **Severity:** high (stage: security)
- **Detect:** The NUI page has a text field (<input> of a text type, <textarea>, contenteditable) but no client Lua calls SetNuiFocus(true, true). With no keyboard focus at all the field cannot be typed into (high); with SetNuiFocus(true, false) it gets keys but no cursor to click into it (medium).
- **Fix:** Call SetNuiFocus(true, true) when the panel with the field opens and SetNuiFocus(false, false) on every close path.
- **Source:** https://github.com/citizenfx/fivem/blob/master/ext/native-decls/SetNuiFocus.md
- **Also:** https://github.com/citizenfx/fivem/issues/4079

## `manifest-game-invalid`

- **Severity:** high (stage: manifest)
- **Detect:** fxmanifest.lua declares game/games with a value outside gta5, rdr3, common.
- **Fix:** Use game 'gta5' for FiveM resources.
- **Source:** https://docs.fivem.net/docs/scripting-reference/resource-manifest/resource-manifest/

## `sandbox-restricted-library`

- **Severity:** high (stage: security)
- **Detect:** Calls to os.execute, io.popen, io.tmpfile, package.loadlib or debug.set*/getregistry (high: blocked by the FXServer sandbox and typical of backdoors), or io.open/io.lines, os.remove/os.rename/os.getenv, package.* (medium: restricted to the resource folder or unavailable). Plain `require` without ox_lib's module loader is low.
- **Fix:** Use LoadResourceFile/SaveResourceFile for this resource's own files, json for data, and convars for configuration. Never shell out.
- **Source:** https://docs.fivem.net/docs/developers/sandbox/
- **Also:** https://github.com/citizenfx/fivem/issues/1284

## `save-resource-file-outside`

- **Severity:** high (stage: security)
- **Detect:** SaveResourceFile's resource argument is not GetCurrentResourceName() (writing into another resource is blocked by the sandbox unless add_filesystem_permission grants it), or the path contains '..'/an absolute path, or either comes from the client (critical).
- **Fix:** Write only to SaveResourceFile(GetCurrentResourceName(), 'data/file.json', ...) with a fixed relative path chosen by the server.
- **Source:** https://docs.fivem.net/docs/developers/sandbox/
- **Also:** https://github.com/citizenfx/fivem/blob/master/ext/native-decls/SaveResourceFile.md

## `framework-wrong-export`

- **Severity:** high (stage: manifest)
- **Detect:** An export that does not exist on that resource (exports['es_extended']:GetCoreObject, exports['qb-core']:getSharedObject, exports.qbx_core:GetCoreObject) or code for another framework than the one selected (ESX calls in a QBCore/Qbox script, QBCore/Qbox calls in an ESX script, any framework in a Standalone script).
- **Fix:** QBCore: exports['qb-core']:GetCoreObject(). ESX: exports['es_extended']:getSharedObject(). Qbox: exports.qbx_core:GetPlayer(src) etc. — no core object. Use only the selected framework's API.
- **Source:** https://docs.qbox.re/resources/qbx_core/exports/server
- **Also:** https://docs.esx-framework.org/en/esx_core/es_extended/server/functions
- **Also:** https://docs.qbcore.org/qbcore-documentation/qb-core/shared-exports

## `source-after-yield`

- **Severity:** medium (stage: security)
- **Detect:** A handler reads the global `source` after Wait/await/a yielding call, or inside a nested callback function. By then `source` is nil or another player.
- **Fix:** Capture it first: `local src = source`, and use src everywhere after.
- **Source:** https://docs.fivem.net/docs/scripting-manual/working-with-events/listening-for-events/
- **Also:** https://github.com/citizenfx/fivem/issues/1502

## `internal-event-net-exposed`

- **Severity:** high (stage: security)
- **Detect:** An event that this resource only triggers server-side (TriggerEvent) and no client file triggers (TriggerServerEvent) is registered with RegisterNetEvent/RegisterServerEvent, and its handler pays, charges or gives items.
- **Fix:** Use AddEventHandler for events meant to stay on the server so clients cannot fire them, or call a local function directly.
- **Source:** https://docs.fivem.net/docs/developers/server-security/

## `job-management-without-rank-check`

- **Severity:** high (stage: security)
- **Detect:** A client-reachable handler sets another player's job or grade (SetJob, setJob, AddPlayerToJob, RemovePlayerFromJob) after checking only that the caller holds a job (job name, on duty), with no boss flag, no admin permission and no comparison of the target's grade with the caller's — any member can fire or promote the chief, or raise a colleague above themselves.
- **Fix:** Before changing a member: require the boss flag or a management permission, and compare grades — the target holds a lower grade than the caller and the new grade is not above the caller's (qb-management: `if not Player.PlayerData.job.isboss`; esx_society: the caller's grade_name is 'boss').
- **Source:** https://github.com/qbcore-framework/qb-management/blob/main/server/sv_boss.lua
- **Also:** https://github.com/esx-framework/esx_core/blob/main/%5Baddons%5D/esx_society/server/main.lua
- **Also:** https://docs.qbox.re/resources/core/exports/server#addplayertojob

## `player-action-without-caller-check`

- **Severity:** high (stage: security)
- **Detect:** A net event or server callback takes a player id from the client and, with no check on the caller before it (no job, grade or duty; no ACE or admin group; no distance between the two players; no item or money taken from the caller; no state the server holds), moves, freezes or disconnects that player (SetEntityCoords, FreezeEntityPosition, SetPlayerRoutingBucket, DropPlayer, RemoveAllPedWeapons...), clears their inventory, or sends them a client event whose name says a custody, medical or staff action (cuff, drag, escort, jail, revive, heal, kill, freeze, teleport, bring, kick, ban, spectate). Any one check silences it: the rule is about handlers that have none, where every player can fire the action at anyone from anywhere. Messages, trade requests and broadcasts are not actions.
- **Fix:** Resolve the caller from `source` and check who they are before touching the other player: job, grade and duty for a police or EMS action, IsPlayerAceAllowed or the framework's admin group for a staff tool. Then check on the server that the two players are close (#(GetEntityCoords(GetPlayerPed(src)) - GetEntityCoords(GetPlayerPed(target))) < 3.0) and that the target is in the state the action needs (cuffed, dead, the owner of the report).
- **Source:** https://docs.fivem.net/docs/developers/server-security/
- **Also:** https://github.com/qbcore-framework/qb-policejob/blob/main/server/main.lua
- **Also:** https://github.com/esx-framework/esx_policejob/blob/main/server/main.lua

## `stash-without-access-control`

- **Severity:** low (stage: security)
- **Detect:** exports.ox_inventory:RegisterStash is called without an owner (nil or false) and without groups, so every player who learns its name can open it. Fine for a public drop point; a job's or a player's stash needs one or the other.
- **Fix:** Pass owner = true (one stash per player) or the player's identifier, or groups = { [job] = minGrade } for a job stash, so ox_inventory refuses everyone else; a public stash can stay as it is.
- **Source:** https://overextended.dev/ox_inventory/Functions/Server#registerstash

## `command-no-permission`

- **Severity:** high (stage: security)
- **Detect:** A server command (RegisterCommand with restricted=false, QBCore.Commands.Add with 'user'/no permission, lib.addCommand without `restricted`) gives money, items, weapons or jobs from command arguments or to another player, and checks no ACE/group/job permission.
- **Fix:** Register it restricted (RegisterCommand(name, fn, true) + add_ace), pass an admin permission to QBCore.Commands.Add / lib.addCommand, or check IsPlayerAceAllowed(src, 'command.name') before acting.
- **Source:** https://docs.fivem.net/docs/scripting-manual/migrating-from-deprecated/creating-commands/
- **Also:** https://forum.cfx.re/t/is-the-restricted-bool-on-registercommand-supposed-to-not-work/5167272

## `nui-html-injection`

- **Severity:** medium (stage: security)
- **Detect:** NUI JavaScript assigns innerHTML/outerHTML, calls insertAdjacentHTML or jQuery .html()/.append() with a template literal or concatenation containing non-literal values (player names, chat, server data).
- **Fix:** Render text with textContent / document.createTextNode, or escape it before building HTML.
- **Source:** https://nullpt.rs/hacking-gta-servers-using-web-exploitation

## `webhook-exposed-to-client`

- **Severity:** high (stage: security)
- **Detect:** A discord.com/api/webhooks URL appears in a client or shared Lua file, the NUI, or a shared config (high: every player can read and spam it). In server-only files it is low (prefer a convar).
- **Fix:** Keep webhooks server-side, read from a server convar (set, not sets): GetConvar('myres_webhook', '').
- **Source:** https://forum.cfx.re/t/webhooks/4825146

## `manifest-missing-import`

- **Severity:** high (stage: manifest)
- **Detect:** Code uses ox_lib's `lib` without '@ox_lib/init.lua', or oxmysql's `MySQL` without '@oxmysql/lib/MySQL.lua' in a server script — the global is nil at runtime.
- **Fix:** Add '@ox_lib/init.lua' to shared_scripts and '@oxmysql/lib/MySQL.lua' to server_scripts, and list the resource in dependencies.
- **Source:** https://docs.fivem.net/docs/scripting-reference/resource-manifest/resource-manifest/
- **Also:** https://overextended.dev/ox_lib
- **Also:** https://overextended.dev/oxmysql

## `manifest-undeclared-dependency`

- **Severity:** low (stage: manifest)
- **Detect:** exports['x'] / exports.x is used but x is not in dependencies or imported with @x/. Not reported when the code checks GetResourceState('x') first (directly or through a helper such as started('x')): an optional integration detected at runtime must stay out of dependencies, or the resource refuses to start without it.
- **Fix:** Add the resource to dependencies { ... } so it starts first, or, if it is optional, use it only after GetResourceState('x') == 'started'.
- **Source:** https://docs.fivem.net/docs/scripting-reference/resource-manifest/resource-manifest/

## `framework-funcref-type-check`

- **Severity:** high (stage: manifest)
- **Detect:** Client or server Lua compares type(X.member) with 'function' (== or ~=) where X is a framework object obtained from another resource: ESX / QBCore / QBX, or a name assigned from exports['es_extended']:getSharedObject(), exports['qb-core']:GetCoreObject(), the esx:getSharedObject / QBCore:GetObject callback, or any exports[...]:Fn() result (also through pcall and plain copies), also through a local bound once to the member (local f = ESX.GetPlayerData; type(f)) or to its type (local t = type(ESX.GetPlayerData)). Values cross resources through msgpack, so their functions arrive as callable tables (funcrefs): type() is 'table', the check is always false (== 'function') or always true (~= 'function'). High when that constant decides the whole and/or condition (the code behind it never runs / always acts as if the function were missing); medium when another part of the condition decides instead. Not reported when another part of the same condition accepts a funcref of the same expression: type(x) compared with 'table' (type(x) == 'function' or type(x) == 'table'; type(x) ~= 'function' and type(x) ~= 'table'), type(x) ~= 'nil', IsFunctionReference(x), getmetatable(x), or x itself / x ~= nil. The message quotes the comparison as written and names what an alias stands for. type(exports.res.Fn) itself is a real Lua function (the exports proxy) and is not reported.
- **Fix:** Call it instead of type-checking it — through pcall when it may be missing (local ok, pd = pcall(ESX.GetPlayerData)) — or accept both: local t = type(x); if t == 'function' or t == 'table' then ... end.
- **Source:** https://github.com/citizenfx/fivem/blob/master/data/shared/citizen/scripting/lua/scheduler.lua
- **Also:** https://github.com/esx-framework/esx_core/blob/main/%5Bcore%5D/es_extended/shared/functions.lua

## `native-unknown`

- **Severity:** high (stage: manifest)
- **Detect:** A direct call to a global CamelCase name that is no FiveM native, no older name of one and no function of FiveM's Lua runtime (data/natives_gta5.json), and that no file of the resource defines: the global is nil and the call errors when the line runs. The message names the closest real native when one is close. Not reported when something may define the name: a local or a parameter, a test for it (`if Foo then`) or any other mention that is not a call, another resource's file in the manifest (ox_lib's, oxmysql's and the frameworks' own are known), a script the manifest lists and the files do not hold, a file that does not parse, or globals made at runtime. RedM resources (rdr3, common) are not judged, nor is a file fxmanifest.lua does not load.
- **Fix:** Call the native that does this (docs.fivem.net/natives), or define the function in this resource before the call.
- **Source:** https://docs.fivem.net/natives/
- **Also:** https://github.com/overextended/fivem-lls-addon

## `native-wrong-side`

- **Severity:** high (stage: manifest)
- **Detect:** A client-only native (PlayerPedId, DrawMarker) called in a server script, or a server-only one (DropPlayer) in a client script, by the role fxmanifest.lua gives the file: the global is nil on that side and the call errors. Silent for files both sides load, for files that ask IsDuplicityVersion(), for a name the resource defines or tests first, and for RedM resources.
- **Fix:** Move the call to the other side and pass what it needs with an event, or use what this side has: on the server, GetPlayerPed(source) instead of PlayerPedId().
- **Source:** https://docs.fivem.net/docs/scripting-reference/runtimes/lua/
- **Also:** https://docs.fivem.net/natives/

## `sql-column-missing`

- **Severity:** high (stage: manifest)
- **Detect:** A literal query in Lua names a column of a table the resource itself creates, and no CREATE TABLE or ALTER TABLE in its .sql files or its Lua has that column: MySQL refuses the query and the code after it does not run. The message names the columns the table has. Not reported for a table the resource does not create or an official framework resource creates too (player_vehicles, users: data/framework_contracts.json), a table whose columns cannot all be read (LIKE, AS SELECT, a rename, a migration built at runtime), SELECT *, names given with AS, joins, subqueries, and queries put together at runtime.
- **Fix:** Use one name in both places: the column the .sql file creates, or the .sql file changed to the name the Lua uses. Check every other query of that table.
- **Source:** https://dev.mysql.com/doc/mysql-errors/8.4/en/server-error-reference.html
- **Also:** https://overextended.dev/oxmysql

## `net-event-not-registered`

- **Severity:** high (stage: manifest)
- **Detect:** A client script uses AddEventHandler for an event its framework's core sends from the server (QBCore:Client:OnPlayerLoaded, esx:playerLoaded, esx:setJob) and nothing the client runs registers it: FiveM drops the event ("was not safe for net") and the handler never runs. The events are read from the official resources (data/framework_contracts.json). Not reported for an event one of them also fires on the client itself (Qbox's OnPlayerLoaded), one the resource fires or names anywhere else in its client code, one an imported file registers (@es_extended/imports.lua), a RegisterNetEvent whose name is made at runtime, or a file both sides load.
- **Fix:** Register it: RegisterNetEvent('<event>', function(...) ... end) instead of AddEventHandler, or RegisterNetEvent('<event>') before it.
- **Source:** https://docs.fivem.net/docs/scripting-manual/working-with-events/listening-for-events/
- **Also:** https://docs.fivem.net/docs/scripting-reference/runtimes/lua/functions/RegisterNetEvent/

## `item-check-then-wait`

- **Severity:** medium (stage: security)
- **Detect:** A server handler checks that the calling player holds an item or a balance, waits (a query, Wait, lib.callback.await, or a function of the resource that does), and only then takes it in a call whose result nobody looks at. During the wait the player can drop, use or spend it, and the handler goes on as if it had been taken. Not reported when it is checked again after the wait, taken before it, when the removal's result is used, or when the wait is in a branch that returns or in a thread of its own.
- **Fix:** Take it before the wait (and give it back if the action fails), or check it again right before taking it. On QBCore, Qbox and ox_inventory also test what the removal returns.
- **Source:** https://docs.fivem.net/docs/scripting-reference/runtimes/lua/functions/Citizen.Await/
- **Also:** https://docs.esx-framework.org/en/esx_core/es_extended/server/xplayer

## `nui-message-unhandled`

- **Severity:** high (stage: nui)
- **Detect:** Each SendNUIMessage / SendNuiMessage(json.encode(...)) payload in client Lua is resolved to its table (literal, local, payload-builder return, wrapper parameter at every call site) and its dispatch keys (type, action, event, cmd, method) are matched against the page's 'message' listeners on window (window / self / globalThis / $(window), addEventListener or onmessage, also Object.assign(window, { onmessage }), resolved lexically, through aliases and imports) or an onmessage handler on the body element (document.body.onmessage, <body onmessage>), which is the window's: switch / if-else / membership (includes, indexOf, a Set's has, through constants) / handler-map dispatch on the same key (maps filled later by handlers.k = fn count), followed through delegation of the payload or the whole event, with each branch's guard path (a dispatch nested in another message's branch only applies to that message). Code after `if (key === 'x') { ...; return; }` is the default for every other value, and inside a handled message's branch an if on another key next to shared work only modifies it. High: the branch is empty (`case 'open': break;`), no branch on a path that takes NUI focus, Lua dispatches on a key the page never reads, or no page script listens on window at all (every page script is read or a mapped library; a 'message' listener added to document or any element — $('body').on('message') included — and an onmessage on document or <html> never fire: NUI messages are posted to the window). Medium: no branch on a path without focus, or a miss inside a nested dispatch. Silent when a listener cannot be resolved (an onmessage on an element that may be the body, such as getElementById('x'); framework directive code such as x-init that may listen), a key is tested against values that cannot be read (a variable, a prefix, a computed set) or has a non-empty default, or the payload or event goes whole to code that is not followed.
- **Fix:** Give every message type Lua sends a JS branch on the same key that does the work — an 'open' message must show the panel it names and reset its view — or stop sending it. Use one key (type or action) on both sides.
- **Source:** https://docs.fivem.net/docs/scripting-manual/nui-development/full-screen-nui/
- **Also:** https://github.com/citizenfx/fivem/blob/master/ext/native-decls/SendNuiMessage.md

## `nui-callback-missing`

- **Severity:** high (stage: nui)
- **Detect:** The page posts to http(s)://<this resource>/<name> — fetch, $.post / $.get, $.ajax(url) / $.ajax({ url }), axios, sendBeacon, XMLHttpRequest.open(method, url), with the host from GetParentResourceName() (or a variable holding it) or the resource's own literal name, the path as a literal, template or concatenation — directly, through a URL variable or base-URL variable, a URL builder (nuiUrl('close')), post(name, ...)-style helpers (and helpers of helpers, also called from onclick= / @click= attributes and handler markup in JS strings; a parameter's default counts when a call passes fewer arguments) or helpers taking the whole URL — and no client script registers that exact name: Lua RegisterNUICallback / RegisterNuiCallbackType + AddEventHandler('__cfx_nui:<name>'), or a client JS script's RegisterNuiCallback(Type) / on('__cfx_nui:<name>'). A helper call counts only when its callee resolves to the helper (lexically, through an alias or import, or a known object's method): a same-named function elsewhere, another object's method (ws.send) or a call matched by name alone (this.post(...)) is never reported. Silent when a callback is registered under a computed name or a client file does not parse.
- **Fix:** Register RegisterNUICallback('<name>', function(data, cb) ... cb({ ok = true }) end) in client Lua with exactly the posted name (names are case-sensitive), or post to the callback that exists.
- **Source:** https://docs.fivem.net/docs/scripting-manual/nui-development/nui-callbacks/
- **Also:** https://github.com/citizenfx/fivem/blob/master/ext/native-decls/RegisterNuiCallback.md

## `nui-focus-trap`

- **Severity:** high (stage: nui)
- **Detect:** Client Lua calls SetNuiFocus with a true argument, but no SetNuiFocus(false, false) is reachable (through local function calls) from a close path: a command or key mapping, an event handler other than resource start/stop, an export, a timer, a thread's loop body (a release before the loop is a startup reset), a function handed to other code as a value, or a NUI callback the page actually posts to, or a handler registered under a computed name (in a loop, through a helper, from Config). Every callback counts when the page posts to names or URLs the scanner cannot read, uses a posting helper other than by calling it (setTimeout(post, 0, 'close'), post.bind(...), const send = post, window.x = post, an object holding it handed on), or runs code it cannot read: a JS file no page loads, an unknown <script> type, a script created at runtime, an event-handler attribute that does not parse, framework directive code that calls a post function or helper (Alpine x-data / x-init, petite-vue v-scope); a call matched to a helper by name alone counts its literal name as posted. Not checked when a client JS script calls SetNuiFocus (a release there cannot be traced). Toggles such as SetNuiFocus(open, open) count both ways.
- **Fix:** Release focus (SetNuiFocus(false, false)) in the NUI callback the page posts on close (Escape and the close button) and in any Lua-side close command — not only in onResourceStop.
- **Source:** https://github.com/citizenfx/fivem/blob/master/ext/native-decls/SetNuiFocus.md
- **Also:** https://docs.fivem.net/docs/scripting-manual/nui-development/full-screen-nui/

## `nui-undeclared-identifier`

- **Severity:** high (stage: nui)
- **Detect:** Scope analysis of every script an HTML page runs (<script> elements of a JavaScript type, quoted or unquoted, outside <!-- comments -->, and the modules they import; classic scripts share one global scope, modules their own): a bare identifier that resolves to no binding in its scope chain, no page-level declaration, no window.x / window['x'] / Object.assign(window, {...}) / Object.defineProperty(window, ...) global (also through an alias of window, and from modules), no this.x = ... where `this` is or may be the window (the top level, a sloppy IIFE or plain function, f.call(window), an arrow inside one), no implicit sloppy global, no element id (in the markup, or created by any page script: el.id = 'x', setAttribute('id', 'x'), markup in a string) or form/img/embed/object/iframe name, no browser global (data/browser_globals.json, a secure-origin Chromium dump), no FiveM NUI global and no global of a mapped CDN or vendored library (matched on the library's own file, never a plugin of it). Reads always; writes only in strict code; `typeof x` never. One finding per name and page, listing every function that reads it. Pages with unknown external scripts or script types, a vendored bundle that installs its globals through a UMD / CommonJS / AMD wrapper (unless mapped by name), scripts created at runtime, bare module imports, globals written under computed names, with/eval or a script that does not parse are skipped with a note.
- **Fix:** Declare the variable in the function that uses it (often it is a local of another function — read it from the same data there, e.g. `var job = d.job`), or pass it as a parameter. A ReferenceError stops the handler mid-way.
- **Source:** https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Errors/Not_defined
- **Also:** https://docs.fivem.net/docs/scripting-manual/nui-development/full-screen-nui/

## Pipeline findings that are not rules

The verification pipeline (`backend/verify_pipeline.py`) also reports tool results in the same format:

- `lua-syntax-error` (high, **blocking**) — the real Lua 5.4 compiler rejects a file after FiveM's CfxLua extensions are rewritten away. A resource that still does not compile after the correction retry is not delivered and not charged.
- `lua-syntax-unloaded` (low) — a Lua file that does not compile on its own but that fxmanifest.lua never loads (and no script loads code by path), such as an items snippet to paste into another resource. It cannot stop the resource from starting, so it never blocks.
- `js-syntax-error` (high) — `node --check` rejects a NUI script (when Node is installed).
- `json-invalid` (medium) — a .json file does not parse.
- `selene:<lint>` (medium for selene errors, low for warnings) — selene lints, when `SELENE_PATH`/`selene` is available. Its parse errors are ignored (the compiler owns syntax).
- `fxserver-boot-error` (high) — console errors while a headless FXServer started the resource (opt-in: `RPFORGE_FXSERVER_BOOT=1`, `FXSERVER_IMAGE`, `FXSERVER_LICENSE_KEY`).
