# ScriptForge security & manifest rules

Generated from `backend/security_scan.py` (`RULES`) — edit the code, then run
`python3 backend/tools/render_security_rules.py` to refresh this file.

Every rule describes a publicly documented FiveM failure pattern and links its
source. No third-party code is copied here or into the test fixtures: the
vulnerable/safe fixtures under `backend/tests/fixtures/security/` were written
for this project.

Severity: **critical** — a cheat client can mint money/items, run code or commands, or
act on other players with no precondition. **high** — easy exploit or a resource that
breaks at start. **medium** — needs extra conditions, or a correctness bug with security
impact. **low** — hardening.

Critical and high findings are fed back into ScriptForge's correction retry (one retry,
shared with the static validator). Findings never block delivery on their own.

| id | severity | stage | title |
|----|----------|-------|-------|
| `net-event-client-chosen-player` | critical | security | Client-reachable handler acts on a player the client chose |
| `client-trusted-value` | critical | security | Money/item amount, price or item name taken from the client |
| `reward-no-distance-or-cooldown` | high | security | Reward handler without a server-side distance or cooldown/state check |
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
| `command-no-permission` | high | security | Privileged command without a permission check |
| `nui-html-injection` | medium | security | NUI renders dynamic text as HTML (innerHTML / .html()) |
| `webhook-exposed-to-client` | high | security | Discord webhook URL in a client/shared file |
| `manifest-missing-import` | high | manifest | Library global used without its fxmanifest import |
| `manifest-undeclared-dependency` | low | manifest | Export from a resource not listed in dependencies |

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
- **Detect:** A MySQL.* / exports.oxmysql / ghmattimysql / mysql-async query string is built with `..` or string.format from values other than literals and server Config (a configured table name cannot be a placeholder). Critical when a client-supplied value is spliced in, high otherwise.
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
- **Detect:** exports['x'] / exports.x is used but x is not in dependencies or imported with @x/.
- **Fix:** Add the resource to dependencies { ... } so it starts first.
- **Source:** https://docs.fivem.net/docs/scripting-reference/resource-manifest/resource-manifest/

## Pipeline findings that are not rules

The verification pipeline (`backend/verify_pipeline.py`) also reports tool results in the same format:

- `lua-syntax-error` (high, **blocking**) — the real Lua 5.4 compiler rejects a file after FiveM's CfxLua extensions are rewritten away. A resource that still does not compile after the correction retry is not delivered and not charged.
- `lua-syntax-unloaded` (low) — a Lua file that does not compile on its own but that fxmanifest.lua never loads (and no script loads code by path), such as an items snippet to paste into another resource. It cannot stop the resource from starting, so it never blocks.
- `js-syntax-error` (high) — `node --check` rejects a NUI script (when Node is installed).
- `json-invalid` (medium) — a .json file does not parse.
- `selene:<lint>` (medium for selene errors, low for warnings) — selene lints, when `SELENE_PATH`/`selene` is available. Its parse errors are ignored (the compiler owns syntax).
- `fxserver-boot-error` (high) — console errors while a headless FXServer started the resource (opt-in: `RPFORGE_FXSERVER_BOOT=1`, `FXSERVER_IMAGE`, `FXSERVER_LICENSE_KEY`).
