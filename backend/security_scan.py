"""FiveM security, manifest/framework and NUI wiring rules for generated resources.

Every rule is a known FiveM failure pattern with a public source (see RULES and
docs/security_rules.md, which tests keep identical to RULES). Rules run over the
parsed `[{name, content}]` files ScriptForge produces, on the AST from lua_ast
for Lua and on plain text for the manifest, HTML and NUI JavaScript. The
'nui' stage rules compare client Lua with its NUI page (nui_contract: messages,
callbacks, focus) and scope-check the page's JavaScript (js_scope); both read
JavaScript through tree-sitter (js_ast) and degrade to the Lua-only focus check
when it is not installed.

The core idea is the one Cfx.re's own "Secure your events" page states: a
client-reachable handler (net event, server callback, chat command) is called by
cheat menus with whatever arguments they like. So for each such handler the
scanner tracks which values came from the client ("tainted"), whether they were
checked before use, and what the handler does with them — pays money, gives
items, runs console commands, builds SQL, compiles code, writes files.

Static analysis, so findings are evidence, not proof: each one names the rule,
the line and the fix. Pure — no I/O, nothing executed.
"""

from __future__ import annotations

import fnmatch
import logging
import re
from typing import Iterable, Optional

import held_then_wait
import js_ast
import js_scope
import lua_ast
import manifest_scan
import native_check
import net_events
import nui_contract
import sql_columns
from lua_ast import Node, call_name, dotted, final_name, is_call, string_value, walk

logger = logging.getLogger(__name__)

SEVERITIES = ("critical", "high", "medium", "low")
SEVERITY_RANK = {s: i for i, s in enumerate(SEVERITIES)}

_CFX_SECURE_EVENTS = "https://docs.fivem.net/docs/developers/server-security/"
_CFX_SANDBOX = "https://docs.fivem.net/docs/developers/sandbox/"

# id -> rule. `detect` says how the scanner finds it; `fix_hint` is what the
# retry correction and the UI tell the author to do instead. `stage` is the
# pipeline stage that reports it.
RULES: "dict[str, dict]" = {
    "net-event-client-chosen-player": {
        "severity": "critical",
        "stage": "security",
        "title": "Client-reachable handler acts on a player the client chose",
        "detect": (
            "A net event / server callback / command handler looks up a player "
            "(GetPlayer, GetPlayerFromId, GetPlayerPed, qbx GetPlayer, Player()) from a "
            "client-supplied argument instead of `source`, then pays, charges, gives, "
            "removes or changes jobs on that player — with no permission or job/role check "
            "on the caller. Also (high): a handler that pays/charges without ever resolving "
            "the caller from `source`."
        ),
        "fix_hint": (
            "Resolve the acting player from `source` (local src = source; "
            "GetPlayer(src)). Only act on another player after checking the caller's "
            "permission/job server-side, and never trust a client-sent player id alone."
        ),
        "source_url": "https://docs.fivem.net/docs/scripting-manual/working-with-events/listening-for-events/",
        "also": [_CFX_SECURE_EVENTS],
    },
    "client-trusted-value": {
        "severity": "critical",
        "stage": "security",
        "title": "Money/item amount, price or item name taken from the client",
        "detect": (
            "A value that arrives as a handler argument (or is derived from one) "
            "reaches the amount/price of AddMoney/RemoveMoney/addAccountMoney/"
            "removeAccountMoney/SetMoney or the item/count of AddItem/RemoveItem/"
            "addInventoryItem/addWeapon, without being matched against server data. Not "
            "reported behind an admin check (IsPlayerAceAllowed / group / restricted command) "
            "or when a job-checked caller acts on another player; a job check never lets "
            "the caller pick their own pay."
        ),
        "fix_hint": (
            "Let the client send only an identifier (e.g. which item); look up the price, "
            "reward and limits in server-side Config. Validate counts as positive integers "
            "within a maximum, and reject item names that are not in a server-side list."
        ),
        "source_url": "https://docs.fivem.net/docs/scripting-reference/runtimes/lua/functions/TriggerServerEvent/",
        "also": ["https://github.com/qbcore-framework/qb-inventory/issues/461",
                 "https://forum.cfx.re/t/how-hackers-can-exploit-your-servers-and-what-to-do-about-it/702213",
                 _CFX_SECURE_EVENTS],
    },
    "reward-no-distance-or-cooldown": {
        "severity": "high",
        "stage": "security",
        "title": "Reward handler without a server-side distance or cooldown/state check",
        "detect": (
            "A client-reachable handler gives money/items/weapons that the server decides, "
            "is not an exchange (nothing is removed first) and is not permission-gated, but "
            "has no distance check (#(coords - target), GetDistanceBetweenCoords, zone "
            "contains) and/or no cooldown/state check (timer comparison, per-player busy/"
            "cooldown table, job-in-progress flag). Both missing: high; one missing: medium."
        ),
        "fix_hint": (
            "Before paying: check #(GetEntityCoords(GetPlayerPed(src)) - Config.Location) "
            "on the server, and gate on server state (an active-job/robbed flag or a per-player "
            "cooldown keyed by citizenid/identifier) so the event cannot be fired from anywhere "
            "or spammed."
        ),
        "source_url": _CFX_SECURE_EVENTS,
        "also": ["https://github.com/qbcore-framework/qb-storerobbery/pull/34",
                 "https://github.com/qbcore-framework/qb-storerobbery/issues/42"],
    },
    "purchase-without-balance-check": {
        "severity": "high",
        "stage": "security",
        "title": "Purchase charged to an account that can go negative, with no balance read first",
        "detect": (
            "A client-reachable handler charges the calling player and then grants money, an item, "
            "a weapon, a job or a database row, without reading that player's balance first, on an "
            "account the framework lets go below zero: Qbox 'bank' (qbx_core's dontAllowMinus only "
            "covers cash and crypto, so RemoveMoney on bank always returns true), QBCore 'bank' (down "
            "to MinusLimit, -5000 by default) and every ESX account (removeAccountMoney/removeMoney "
            "subtract without checking). Gating on RemoveMoney's boolean does not stop it there."
        ),
        "fix_hint": (
            "Read the balance first and refuse when it is short: Player.PlayerData.money.bank < price "
            "(QBCore/Qbox, or exports.qbx_core:GetMoney(src, 'bank')), xPlayer.getAccount('bank').money "
            "< price (ESX). Then remove the money, check RemoveMoney's boolean where it returns one, "
            "and grant only after both."
        ),
        "source_url": "https://github.com/Qbox-project/qbx_core/blob/main/config/server.lua",
        "also": ["https://github.com/qbcore-framework/qb-core/blob/main/config.lua",
                 "https://github.com/esx-framework/esx_core/blob/main/%5Bcore%5D/es_extended/server/classes/player.lua"],
    },
    "exec-command-injection": {
        "severity": "critical",
        "stage": "security",
        "title": "ExecuteCommand built from client input",
        "detect": (
            "ExecuteCommand's command string contains a client-supplied handler argument "
            "(critical) or a player name from GetPlayerName (high, players choose their "
            "names). Console commands run with the server's own permissions."
        ),
        "fix_hint": (
            "Never build console commands from client text. Call the API directly "
            "(DropPlayer, SetPlayerRoutingBucket, an export) or map the client's choice to a "
            "fixed server-side command after validating it against a whitelist."
        ),
        "source_url": "https://docs.fivem.net/docs/server-manual/server-commands/",
        "also": ["https://github.com/citizenfx/fivem/blob/master/ext/native-decls/ExecuteCommand.md"],
    },
    "dynamic-code-load": {
        "severity": "critical",
        "stage": "security",
        "title": "load()/loadstring()/dofile() on non-constant code",
        "detect": (
            "load, loadstring, dofile or loadfile is called with something other than a "
            "string literal — the shape of remote-code backdoors (PerformHttpRequest + load) "
            "and of handlers that execute client-sent code."
        ),
        "fix_hint": (
            "Remove dynamic code loading. Generated resources never need to compile code at "
            "runtime; use data (json.decode) instead of code."
        ),
        "source_url": "https://www.lua.org/manual/5.4/manual.html#pdf-load",
        "also": ["https://forum.cfx.re/t/fivem-anti-backdoor-anti-cipher-panel/5179430"],
    },
    "sql-string-concat": {
        "severity": "critical",
        "stage": "security",
        "title": "SQL query built by string concatenation",
        "detect": (
            "A MySQL.* / exports.oxmysql / ghmattimysql / mysql-async query string is built "
            "with `..` or string.format from values other than literals, server Config and "
            "what is computed from them alone, file constants included (a configured table "
            "or column name cannot be a placeholder). Critical when a "
            "client-supplied value is spliced in, high otherwise."
        ),
        "fix_hint": (
            "Use ? placeholders and pass values in the parameter table: "
            "MySQL.query.await('SELECT * FROM t WHERE id = ?', { id })."
        ),
        "source_url": "https://overextended.dev/oxmysql/placeholders",
        "also": [],
    },
    "nui-text-input-no-focus": {
        "severity": "high",
        "stage": "security",
        "title": "NUI text input without SetNuiFocus(true, true)",
        "detect": (
            "The NUI page has a text field (<input> of a text type, <textarea>, "
            "contenteditable) but no client Lua calls SetNuiFocus(true, true). With no "
            "keyboard focus at all the field cannot be typed into (high); with "
            "SetNuiFocus(true, false) it gets keys but no cursor to click into it (medium)."
        ),
        "fix_hint": (
            "Call SetNuiFocus(true, true) when the panel with the field opens and "
            "SetNuiFocus(false, false) on every close path."
        ),
        "source_url": "https://github.com/citizenfx/fivem/blob/master/ext/native-decls/SetNuiFocus.md",
        "also": ["https://github.com/citizenfx/fivem/issues/4079"],
    },
    "manifest-game-invalid": {
        "severity": "high",
        "stage": "manifest",
        "title": "fxmanifest `game` is not gta5/rdr3/common (e.g. 'gtav')",
        "detect": "fxmanifest.lua declares game/games with a value outside gta5, rdr3, common.",
        "fix_hint": "Use game 'gta5' for FiveM resources.",
        "source_url": "https://docs.fivem.net/docs/scripting-reference/resource-manifest/resource-manifest/",
        "also": [],
    },
    "sandbox-restricted-library": {
        "severity": "high",
        "stage": "security",
        "title": "package / io / os.execute / debug use",
        "detect": (
            "Calls to os.execute, io.popen, io.tmpfile, package.loadlib or debug.set*/"
            "getregistry (high: blocked by the FXServer sandbox and typical of backdoors), "
            "or io.open/io.lines, os.remove/os.rename/os.getenv, package.* (medium: "
            "restricted to the resource folder or unavailable). Plain `require` without "
            "ox_lib's module loader is low."
        ),
        "fix_hint": (
            "Use LoadResourceFile/SaveResourceFile for this resource's own files, json for "
            "data, and convars for configuration. Never shell out."
        ),
        "source_url": _CFX_SANDBOX,
        "also": ["https://github.com/citizenfx/fivem/issues/1284"],
    },
    "save-resource-file-outside": {
        "severity": "high",
        "stage": "security",
        "title": "SaveResourceFile outside the resource's own folder",
        "detect": (
            "SaveResourceFile's resource argument is not GetCurrentResourceName() (writing "
            "into another resource is blocked by the sandbox unless add_filesystem_permission "
            "grants it), or the path contains '..'/an absolute path, or either comes from "
            "the client (critical)."
        ),
        "fix_hint": (
            "Write only to SaveResourceFile(GetCurrentResourceName(), 'data/file.json', ...) "
            "with a fixed relative path chosen by the server."
        ),
        "source_url": _CFX_SANDBOX,
        "also": ["https://github.com/citizenfx/fivem/blob/master/ext/native-decls/SaveResourceFile.md"],
    },
    "framework-wrong-export": {
        "severity": "high",
        "stage": "manifest",
        "title": "Export or API from the wrong framework",
        "detect": (
            "An export that does not exist on that resource (exports['es_extended']:"
            "GetCoreObject, exports['qb-core']:getSharedObject, exports.qbx_core:"
            "GetCoreObject) or code for another framework than the one selected (ESX calls "
            "in a QBCore/Qbox script, QBCore/Qbox calls in an ESX script, any framework in "
            "a Standalone script)."
        ),
        "fix_hint": (
            "QBCore: exports['qb-core']:GetCoreObject(). ESX: exports['es_extended']:"
            "getSharedObject(). Qbox: exports.qbx_core:GetPlayer(src) etc. — no core "
            "object. Use only the selected framework's API."
        ),
        "source_url": "https://docs.qbox.re/resources/qbx_core/exports/server",
        "also": ["https://docs.esx-framework.org/en/esx_core/es_extended/server/functions",
                 "https://docs.qbcore.org/qbcore-documentation/qb-core/shared-exports"],
    },
    "source-after-yield": {
        "severity": "medium",
        "stage": "security",
        "title": "`source` read after a yield or inside a callback",
        "detect": (
            "A handler reads the global `source` after Wait/await/a yielding call, or "
            "inside a nested callback function. By then `source` is nil or another player."
        ),
        "fix_hint": "Capture it first: `local src = source`, and use src everywhere after.",
        "source_url": "https://docs.fivem.net/docs/scripting-manual/working-with-events/listening-for-events/",
        "also": ["https://github.com/citizenfx/fivem/issues/1502"],
    },
    "internal-event-net-exposed": {
        "severity": "high",
        "stage": "security",
        "title": "Server-internal event registered as a net event",
        "detect": (
            "An event that this resource only triggers server-side (TriggerEvent) and no "
            "client file triggers (TriggerServerEvent) is registered with RegisterNetEvent/"
            "RegisterServerEvent, and its handler pays, charges or gives items."
        ),
        "fix_hint": (
            "Use AddEventHandler for events meant to stay on the server so clients cannot "
            "fire them, or call a local function directly."
        ),
        "source_url": _CFX_SECURE_EVENTS,
        "also": [],
    },
    "job-management-without-rank-check": {
        "severity": "high",
        "stage": "security",
        "title": "Job hire/fire/promote checks the caller's job but not their rank",
        "detect": (
            "A client-reachable handler sets another player's job or grade (SetJob, setJob, "
            "AddPlayerToJob, RemovePlayerFromJob) after checking only that the caller holds a "
            "job (job name, on duty), with no boss flag, no admin permission and no comparison "
            "of the target's grade with the caller's — any member can fire or promote the chief, "
            "or raise a colleague above themselves."
        ),
        "fix_hint": (
            "Before changing a member: require the boss flag or a management permission, and "
            "compare grades — the target holds a lower grade than the caller and the new grade "
            "is not above the caller's (qb-management: `if not Player.PlayerData.job.isboss`; "
            "esx_society: the caller's grade_name is 'boss')."
        ),
        "source_url": "https://github.com/qbcore-framework/qb-management/blob/main/server/sv_boss.lua",
        "also": ["https://github.com/esx-framework/esx_core/blob/main/%5Baddons%5D/esx_society/server/main.lua",
                 "https://docs.qbox.re/resources/core/exports/server#addplayertojob"],
    },
    "player-action-without-caller-check": {
        "severity": "high",
        "stage": "security",
        "title": "Acts on a client-chosen player with no check on the caller",
        "detect": (
            "A net event or server callback takes a player id from the client and, with no check "
            "on the caller before it (no job, grade or duty; no ACE or admin group; no distance "
            "between the two players; no item or money taken from the caller; no state the server "
            "holds), moves, freezes or disconnects that player (SetEntityCoords, "
            "FreezeEntityPosition, SetPlayerRoutingBucket, DropPlayer, RemoveAllPedWeapons...), "
            "clears their inventory, or sends them a client event whose name says a custody, "
            "medical or staff action (cuff, drag, escort, jail, revive, heal, kill, freeze, "
            "teleport, bring, kick, ban, spectate). Any one check silences it: the rule is about "
            "handlers that have none, where every player can fire the action at anyone from "
            "anywhere. Messages, trade requests and broadcasts are not actions."
        ),
        "fix_hint": (
            "Resolve the caller from `source` and check who they are before touching the other "
            "player: job, grade and duty for a police or EMS action, IsPlayerAceAllowed or the "
            "framework's admin group for a staff tool. Then check on the server that the two "
            "players are close (#(GetEntityCoords(GetPlayerPed(src)) - "
            "GetEntityCoords(GetPlayerPed(target))) < 3.0) and that the target is in the state "
            "the action needs (cuffed, dead, the owner of the report)."
        ),
        "source_url": _CFX_SECURE_EVENTS,
        "also": ["https://github.com/qbcore-framework/qb-policejob/blob/main/server/main.lua",
                 "https://github.com/esx-framework/esx_policejob/blob/main/server/main.lua"],
    },
    "stash-without-access-control": {
        "severity": "low",
        "stage": "security",
        "title": "Inventory stash registered with neither an owner nor groups",
        "detect": (
            "exports.ox_inventory:RegisterStash is called without an owner (nil or false) and "
            "without groups, so every player who learns its name can open it. Fine for a public "
            "drop point; a job's or a player's stash needs one or the other."
        ),
        "fix_hint": (
            "Pass owner = true (one stash per player) or the player's identifier, or groups = "
            "{ [job] = minGrade } for a job stash, so ox_inventory refuses everyone else; a "
            "public stash can stay as it is."
        ),
        "source_url": "https://overextended.dev/ox_inventory/Functions/Server#registerstash",
        "also": [],
    },
    "command-no-permission": {
        "severity": "high",
        "stage": "security",
        "title": "Privileged command without a permission check",
        "detect": (
            "A server command (RegisterCommand with restricted=false, QBCore.Commands.Add "
            "with 'user'/no permission, lib.addCommand without `restricted`) gives money, "
            "items, weapons or jobs from command arguments or to another player, and checks "
            "no ACE/group/job permission."
        ),
        "fix_hint": (
            "Register it restricted (RegisterCommand(name, fn, true) + add_ace), pass an "
            "admin permission to QBCore.Commands.Add / lib.addCommand, or check "
            "IsPlayerAceAllowed(src, 'command.name') before acting."
        ),
        "source_url": "https://docs.fivem.net/docs/scripting-manual/migrating-from-deprecated/creating-commands/",
        "also": ["https://forum.cfx.re/t/is-the-restricted-bool-on-registercommand-supposed-to-not-work/5167272"],
    },
    "nui-html-injection": {
        "severity": "medium",
        "stage": "security",
        "title": "NUI renders dynamic text as HTML (innerHTML / .html())",
        "detect": (
            "NUI JavaScript assigns innerHTML/outerHTML, calls insertAdjacentHTML or "
            "jQuery .html()/.append() with a template literal or concatenation containing "
            "non-literal values (player names, chat, server data)."
        ),
        "fix_hint": (
            "Render text with textContent / document.createTextNode, or escape it before "
            "building HTML."
        ),
        "source_url": "https://nullpt.rs/hacking-gta-servers-using-web-exploitation",
        "also": [],
    },
    "webhook-exposed-to-client": {
        "severity": "high",
        "stage": "security",
        "title": "Discord webhook URL in a client/shared file",
        "detect": (
            "A discord.com/api/webhooks URL appears in a client or shared Lua file, the NUI, "
            "or a shared config (high: every player can read and spam it). In server-only "
            "files it is low (prefer a convar)."
        ),
        "fix_hint": (
            "Keep webhooks server-side, read from a server convar (set, not sets): "
            "GetConvar('myres_webhook', '')."
        ),
        "source_url": "https://forum.cfx.re/t/webhooks/4825146",
        "also": [],
    },
    "manifest-missing-import": {
        "severity": "high",
        "stage": "manifest",
        "title": "Library global used without its fxmanifest import",
        "detect": (
            "Code uses ox_lib's `lib` without '@ox_lib/init.lua', or oxmysql's `MySQL` "
            "without '@oxmysql/lib/MySQL.lua' in a server script — the global is nil at "
            "runtime."
        ),
        "fix_hint": (
            "Add '@ox_lib/init.lua' to shared_scripts and '@oxmysql/lib/MySQL.lua' to "
            "server_scripts, and list the resource in dependencies."
        ),
        "source_url": "https://docs.fivem.net/docs/scripting-reference/resource-manifest/resource-manifest/",
        "also": ["https://overextended.dev/ox_lib", "https://overextended.dev/oxmysql"],
    },
    "manifest-undeclared-dependency": {
        "severity": "low",
        "stage": "manifest",
        "title": "Export from a resource not listed in dependencies",
        "detect": (
            "exports['x'] / exports.x is used but x is not in dependencies or imported with @x/. "
            "Not reported when the code checks GetResourceState('x') first (directly or through a "
            "helper such as started('x')): an optional integration detected at runtime must stay "
            "out of dependencies, or the resource refuses to start without it."
        ),
        "fix_hint": (
            "Add the resource to dependencies { ... } so it starts first, or, if it is optional, "
            "use it only after GetResourceState('x') == 'started'."
        ),
        "source_url": "https://docs.fivem.net/docs/scripting-reference/resource-manifest/resource-manifest/",
        "also": [],
    },
    "framework-funcref-type-check": {
        "severity": "high",
        "stage": "manifest",
        "title": "type() of a cross-resource framework function compared with 'function'",
        "detect": (
            "Client or server Lua compares type(X.member) with 'function' (== or ~=) where X is a "
            "framework object obtained from another resource: ESX / QBCore / QBX, or a name assigned "
            "from exports['es_extended']:getSharedObject(), exports['qb-core']:GetCoreObject(), the "
            "esx:getSharedObject / QBCore:GetObject callback, or any exports[...]:Fn() result (also "
            "through pcall and plain copies), also through a local bound once to the member "
            "(local f = ESX.GetPlayerData; type(f)) or to its type (local t = type(ESX.GetPlayerData)). "
            "Values cross resources through msgpack, so their functions arrive as callable tables "
            "(funcrefs): type() is 'table', the check is always false (== 'function') or always true "
            "(~= 'function'). High when that constant decides the whole and/or condition (the code "
            "behind it never runs / always acts as if the function were missing); medium when another "
            "part of the condition decides instead. Not reported when another part of the same "
            "condition accepts a funcref of the same expression: type(x) compared with 'table' "
            "(type(x) == 'function' or type(x) == 'table'; type(x) ~= 'function' and type(x) ~= 'table'), "
            "type(x) ~= 'nil', IsFunctionReference(x), getmetatable(x), or x itself / x ~= nil. The "
            "message quotes the comparison as written and names what an alias stands for. "
            "type(exports.res.Fn) itself is a real Lua function (the exports proxy) and is not reported."
        ),
        "fix_hint": (
            "Call it instead of type-checking it — through pcall when it may be missing "
            "(local ok, pd = pcall(ESX.GetPlayerData)) — or accept both: "
            "local t = type(x); if t == 'function' or t == 'table' then ... end."
        ),
        "source_url": "https://github.com/citizenfx/fivem/blob/master/data/shared/citizen/scripting/lua/scheduler.lua",
        "also": ["https://github.com/esx-framework/esx_core/blob/main/%5Bcore%5D/es_extended/shared/functions.lua"],
    },
    "native-unknown": {
        "severity": "high",
        "stage": "manifest",
        "title": "Call to a native that does not exist",
        "detect": (
            "A direct call to a global CamelCase name that is no FiveM native, no older name of one and no "
            "function of FiveM's Lua runtime (data/natives_gta5.json), and that no file of the resource "
            "defines: the global is nil and the call errors when the line runs. The message names the "
            "closest real native when one is close. Not reported when something may define the name: a "
            "local or a parameter, a test for it (`if Foo then`) or any other mention that is not a call, "
            "another resource's file in the manifest (ox_lib's, oxmysql's and the frameworks' own are "
            "known), a script the manifest lists and the files do not hold, a file that does not parse, or "
            "globals made at runtime. RedM resources (rdr3, common) are not judged, nor is a file "
            "fxmanifest.lua does not load."
        ),
        "fix_hint": (
            "Call the native that does this (docs.fivem.net/natives), or define the function in this "
            "resource before the call."
        ),
        "source_url": "https://docs.fivem.net/natives/",
        "also": ["https://github.com/overextended/fivem-lls-addon"],
    },
    "native-wrong-side": {
        "severity": "high",
        "stage": "manifest",
        "title": "Native called on the side that does not have it",
        "detect": (
            "A client-only native (PlayerPedId, DrawMarker) called in a server script, or a server-only one "
            "(DropPlayer) in a client script, by the role fxmanifest.lua gives the file: the global is nil on "
            "that side and the call errors. Silent for files both sides load, for files that ask "
            "IsDuplicityVersion(), for a name the resource defines or tests first, and for RedM resources."
        ),
        "fix_hint": (
            "Move the call to the other side and pass what it needs with an event, or use what this side "
            "has: on the server, GetPlayerPed(source) instead of PlayerPedId()."
        ),
        "source_url": "https://docs.fivem.net/docs/scripting-reference/runtimes/lua/",
        "also": ["https://docs.fivem.net/natives/"],
    },
    "sql-column-missing": {
        "severity": "high",
        "stage": "manifest",
        "title": "Query names a column its table does not have",
        "detect": (
            "A literal query in Lua names a column of a table the resource itself creates, and no CREATE TABLE "
            "or ALTER TABLE in its .sql files or its Lua has that column: MySQL refuses the query and the code "
            "after it does not run. The message names the columns the table has. Not reported for a table the "
            "resource does not create or an official framework resource creates too (player_vehicles, users: "
            "data/framework_contracts.json), a table whose columns cannot all be read (LIKE, AS SELECT, a "
            "rename, a migration built at runtime), SELECT *, names given with AS, joins, subqueries, and "
            "queries put together at runtime."
        ),
        "fix_hint": (
            "Use one name in both places: the column the .sql file creates, or the .sql file changed to the name "
            "the Lua uses. Check every other query of that table."
        ),
        "source_url": "https://dev.mysql.com/doc/mysql-errors/8.4/en/server-error-reference.html",
        "also": ["https://overextended.dev/oxmysql"],
    },
    "net-event-not-registered": {
        "severity": "high",
        "stage": "manifest",
        "title": "Framework event from the server without RegisterNetEvent",
        "detect": (
            "A client script uses AddEventHandler for an event its framework's core sends from the server "
            "(QBCore:Client:OnPlayerLoaded, esx:playerLoaded, esx:setJob) and nothing the client runs registers "
            "it: FiveM drops the event (\"was not safe for net\") and the handler never runs. The events are "
            "read from the official resources (data/framework_contracts.json). Not reported for an event one "
            "of them also fires on the client itself (Qbox's OnPlayerLoaded), one the resource fires or names "
            "anywhere else in its client code, one an imported file registers (@es_extended/imports.lua), a "
            "RegisterNetEvent whose name is made at runtime, or a file both sides load."
        ),
        "fix_hint": (
            "Register it: RegisterNetEvent('<event>', function(...) ... end) instead of AddEventHandler, or "
            "RegisterNetEvent('<event>') before it."
        ),
        "source_url": "https://docs.fivem.net/docs/scripting-manual/working-with-events/listening-for-events/",
        "also": ["https://docs.fivem.net/docs/scripting-reference/runtimes/lua/functions/RegisterNetEvent/"],
    },
    "item-check-then-wait": {
        "severity": "medium",
        "stage": "security",
        "title": "Item or money checked, then taken only after a wait",
        "detect": (
            "A server handler checks that the calling player holds an item or a balance, waits (a query, Wait, "
            "lib.callback.await, or a function of the resource that does), and only then takes it in a call "
            "whose result nobody looks at. During the wait the player can drop, use or spend it, and the "
            "handler goes on as if it had been taken. Not reported when it is checked again after the wait, "
            "taken before it, when the removal's result is used, or when the wait is in a branch that returns "
            "or in a thread of its own."
        ),
        "fix_hint": (
            "Take it before the wait (and give it back if the action fails), or check it again right before "
            "taking it. On QBCore, Qbox and ox_inventory also test what the removal returns."
        ),
        "source_url": "https://docs.fivem.net/docs/scripting-reference/runtimes/lua/functions/Citizen.Await/",
        "also": ["https://docs.esx-framework.org/en/esx_core/es_extended/server/xplayer"],
    },
    "nui-message-unhandled": {
        "severity": "high",
        "stage": "nui",
        "title": "Lua sends a NUI message the page never handles",
        "detect": (
            "Each SendNUIMessage / SendNuiMessage(json.encode(...)) payload in client Lua is resolved to "
            "its table (literal, local, payload-builder return, wrapper parameter at every call site) and "
            "its dispatch keys (type, action, event, cmd, method) are matched against the page's "
            "'message' listeners on window (window / self / globalThis / $(window), addEventListener or "
            "onmessage, also Object.assign(window, { onmessage }), resolved lexically, through aliases and "
            "imports) or an onmessage handler on the body element (document.body.onmessage, "
            "<body onmessage>), which is the window's: switch / if-else / membership (includes, indexOf, a Set's "
            "has, through constants) / handler-map dispatch on the same key (maps filled later by "
            "handlers.k = fn count), followed through delegation of the payload or the whole event, "
            "with each branch's guard path (a dispatch nested in another message's branch only applies "
            "to that message). Code after `if (key === 'x') { ...; return; }` is the default for every "
            "other value, and inside a handled message's branch an if on another key next to shared "
            "work only modifies it. High: the branch is empty (`case 'open': break;`), no branch on a "
            "path that takes NUI focus, Lua dispatches on a key the page never reads, or no page script "
            "listens on window at all (every page script is read or a mapped library; a 'message' "
            "listener added to document or any element — $('body').on('message') included — and an "
            "onmessage on document or <html> never fire: NUI messages are posted to the window). Medium: "
            "no branch on a path without focus, or a miss inside a nested dispatch. Silent when a "
            "listener cannot be resolved (an onmessage on an element that may be the body, such as "
            "getElementById('x'); framework directive code such as x-init that may listen), a key is "
            "tested "
            "against values that cannot be read (a variable, a prefix, a computed set) or has a "
            "non-empty default, or the payload or event goes whole to code that is not followed."
        ),
        "fix_hint": (
            "Give every message type Lua sends a JS branch on the same key that does the work — an "
            "'open' message must show the panel it names and reset its view — or stop sending it. Use "
            "one key (type or action) on both sides."
        ),
        "source_url": "https://docs.fivem.net/docs/scripting-manual/nui-development/full-screen-nui/",
        "also": ["https://github.com/citizenfx/fivem/blob/master/ext/native-decls/SendNuiMessage.md"],
    },
    "nui-callback-missing": {
        "severity": "high",
        "stage": "nui",
        "title": "NUI page posts to a callback no client script registers",
        "detect": (
            "The page posts to http(s)://<this resource>/<name> — fetch, $.post / $.get, "
            "$.ajax(url) / $.ajax({ url }), axios, sendBeacon, XMLHttpRequest.open(method, url), with the host from "
            "GetParentResourceName() (or a variable holding it) or the resource's own literal name, the "
            "path as a literal, template or concatenation — directly, through a URL variable or base-URL "
            "variable, a URL builder (nuiUrl('close')), post(name, ...)-style helpers (and helpers of "
            "helpers, also called from onclick= / @click= attributes and handler markup in JS strings; "
            "a parameter's default counts when a call passes fewer arguments) or helpers taking the "
            "whole URL — and no client script registers that exact name: Lua "
            "RegisterNUICallback / RegisterNuiCallbackType + AddEventHandler('__cfx_nui:<name>'), or a "
            "client JS script's RegisterNuiCallback(Type) / on('__cfx_nui:<name>'). A helper call counts "
            "only when its callee resolves to the helper (lexically, through an alias or import, or a "
            "known object's method): a same-named function elsewhere, another object's method "
            "(ws.send) or a call matched by name alone (this.post(...)) is never reported. Silent when "
            "a callback is registered under a computed name or a client file does not parse."
        ),
        "fix_hint": (
            "Register RegisterNUICallback('<name>', function(data, cb) ... cb({ ok = true }) end) in "
            "client Lua with exactly the posted name (names are case-sensitive), or post to the callback "
            "that exists."
        ),
        "source_url": "https://docs.fivem.net/docs/scripting-manual/nui-development/nui-callbacks/",
        "also": ["https://github.com/citizenfx/fivem/blob/master/ext/native-decls/RegisterNuiCallback.md"],
    },
    "nui-focus-trap": {
        "severity": "high",
        "stage": "nui",
        "title": "SetNuiFocus(true) with no reachable release",
        "detect": (
            "Client Lua calls SetNuiFocus with a true argument, but no SetNuiFocus(false, false) is "
            "reachable (through local function calls) from a close path: a command or key mapping, an "
            "event handler other than resource start/stop, an export, a timer, a thread's loop body (a "
            "release before the loop is a startup reset), a function handed to other code as a value, or "
            "a NUI callback the page actually posts to, or a handler registered under a computed name "
            "(in a loop, through a helper, from Config). Every callback counts when the page posts to "
            "names or URLs the scanner cannot read, uses a posting helper other than by calling it "
            "(setTimeout(post, 0, 'close'), post.bind(...), const send = post, window.x = post, an "
            "object holding it handed on), or runs code it cannot read: a JS file no page "
            "loads, an unknown <script> type, a script created at runtime, an event-handler attribute "
            "that does not parse, framework directive code that calls a post function or helper "
            "(Alpine x-data / x-init, petite-vue v-scope); a call matched to a helper by name alone "
            "counts its literal name as posted. Not checked when a client JS script calls SetNuiFocus (a release "
            "there cannot be traced). Toggles such as SetNuiFocus(open, open) count both ways."
        ),
        "fix_hint": (
            "Release focus (SetNuiFocus(false, false)) in the NUI callback the page posts on close "
            "(Escape and the close button) and in any Lua-side close command — not only in onResourceStop."
        ),
        "source_url": "https://github.com/citizenfx/fivem/blob/master/ext/native-decls/SetNuiFocus.md",
        "also": ["https://docs.fivem.net/docs/scripting-manual/nui-development/full-screen-nui/"],
    },
    "nui-undeclared-identifier": {
        "severity": "high",
        "stage": "nui",
        "title": "NUI JavaScript reads a variable that is not declared",
        "detect": (
            "Scope analysis of every script an HTML page runs (<script> elements of a JavaScript type, "
            "quoted or unquoted, outside <!-- comments -->, and the modules they import; classic scripts "
            "share one global scope, modules their own): a bare identifier that resolves to no binding "
            "in its scope chain, no page-level declaration, no window.x / window['x'] / "
            "Object.assign(window, {...}) / Object.defineProperty(window, ...) global (also through an "
            "alias of window, and from modules), no this.x = ... where `this` is or may be the window "
            "(the top level, a sloppy IIFE or plain function, f.call(window), an arrow inside one), no "
            "implicit sloppy global, no element id (in the markup, or created by any page script: "
            "el.id = 'x', setAttribute('id', 'x'), markup in a string) or "
            "form/img/embed/object/iframe name, no browser global (data/browser_globals.json, a "
            "secure-origin Chromium dump), no FiveM NUI global and no global of a mapped CDN or "
            "vendored library (matched on the library's own file, never a plugin of it). Reads always; "
            "writes only in strict code; `typeof x` never. One finding per name and page, listing every "
            "function that reads it. Pages with unknown external scripts or script types, a vendored "
            "bundle that installs its globals through a UMD / CommonJS / AMD wrapper (unless mapped by "
            "name), scripts created at runtime, bare module imports, globals written under computed "
            "names, with/eval or a script that does not parse are skipped with a note."
        ),
        "fix_hint": (
            "Declare the variable in the function that uses it (often it is a local of another function "
            "— read it from the same data there, e.g. `var job = d.job`), or pass it as a parameter. A "
            "ReferenceError stops the handler mid-way."
        ),
        "source_url": "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Errors/Not_defined",
        "also": ["https://docs.fivem.net/docs/scripting-manual/nui-development/full-screen-nui/"],
    },
}

for _rid, _rule in RULES.items():
    _rule["id"] = _rid


def rules_for_stage(stage: str) -> "list[dict]":
    return [r for r in RULES.values() if r["stage"] == stage]


# ─── findings ────────────────────────────────────────────────────────────────

def _finding(rule_id: str, file: str, line: Optional[int], message: str,
             severity: Optional[str] = None) -> dict:
    rule = RULES[rule_id]
    return {
        "rule": rule_id,
        "severity": severity or rule["severity"],
        "stage": rule["stage"],
        "file": file,
        "line": line,
        "message": message,
        "fix": rule["fix_hint"],
        "source": rule["source_url"],
    }


def sort_findings(findings: "list[dict]") -> "list[dict]":
    return sorted(findings, key=lambda f: (SEVERITY_RANK.get(f["severity"], 9),
                                           f.get("file") or "", f.get("line") or 0, f["rule"]))


def _dedupe(findings: "Iterable[dict]") -> "list[dict]":
    seen = set()
    out = []
    for f in findings:
        key = (f["rule"], f.get("file"), f.get("line"), f["message"])
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out


# ─── files and roles ─────────────────────────────────────────────────────────

_ROLE_DIRECTIVES = {
    "client_scripts": "client", "client_script": "client",
    "server_scripts": "server", "server_script": "server",
    "shared_scripts": "shared", "shared_script": "shared",
}
_DIRECTIVE_HEAD = manifest_scan.head_pattern(   # the call form server_scripts({ ... }) too
    r"client_scripts?|server_scripts?|shared_scripts?|files?|ui_page|dependenc(?:y|ies)|game|games")
_QUOTED = re.compile(r"['\"]([^'\"]+)['\"]")
_NAME_DIRECTIVE_RE = re.compile(r"^[ \t]*name\s*(?:\(\s*)?['\"]([^'\"]+)['\"]", re.MULTILINE)
_PROVIDE_RE = re.compile(r"^[ \t]*provides?\s*(?:\(\s*)?['\"]([^'\"]+)['\"]", re.MULTILINE)


def _find(files: "list[dict]", name: str) -> Optional[dict]:
    name = name.lower()
    return next((f for f in files if (f.get("name") or "").lower() == name), None)


class Manifest:
    """What fxmanifest.lua declares: script roles, imports, dependencies,
    game, the NUI page and the resource's declared name."""

    def __init__(self, content: str):
        self.content = content or ""
        self.patterns: "list[tuple[str, str]]" = []   # (glob, role)
        self.imports: "list[tuple[str, str]]" = []    # (@res/path, role)
        self.dependencies: "list[str]" = []
        self.games: "list[tuple[str, int]]" = []      # (value, line)
        self.has_ui_page = False
        self.ui_page: Optional[str] = None
        self._roles: "Optional[tuple[dict, list]]" = None   # role_of's index, built on first use
        m = _NAME_DIRECTIVE_RE.search(self.content)
        self.name: Optional[str] = m.group(1) if m else None
        # `provide 'qb-core'`: other names this resource answers to (qbx_core's qb bridge).
        self.provides: "list[str]" = _PROVIDE_RE.findall(self.content)
        for m in manifest_scan.directives(_DIRECTIVE_HEAD, self.content):
            directive = m.name
            values = _QUOTED.findall(m.value)
            line = m.line
            if directive in _ROLE_DIRECTIVES:
                role = _ROLE_DIRECTIVES[directive]
                for v in values:
                    if v.startswith("@"):
                        self.imports.append((v, role))
                    else:
                        self.patterns.append((v.lstrip("./"), role))
            elif directive.startswith("dependenc"):
                self.dependencies.extend(v for v in values if not v.startswith("/"))
            elif directive in ("game", "games"):
                self.games.extend((v, line) for v in values)
            elif directive == "ui_page":
                self.has_ui_page = True
                self.ui_page = self.ui_page or (values[0] if values else None)

    # How many script entries with a wildcard are read for roles. A manifest
    # has a handful; past this the rest are not patterns anyone wrote by hand,
    # and a file only they would place is placed by its name (_guess_role).
    MAX_ROLE_PATTERNS = 2000

    def _role_index(self) -> "tuple[dict, list]":
        """(plain entry, lower-cased → its roles; [(match as written, match
        lower-cased, role)] for the entries with a wildcard), built once. An
        entry is what fnmatch reads it as: a name without `*`, `?` or `[`
        matches only itself."""
        if self._roles is None:
            names: "dict[str, set[str]]" = {}
            globs: "list[tuple]" = []
            seen: "set[tuple[str, str]]" = set()
            for pattern, role in self.patterns:
                if (pattern, role) in seen:
                    continue
                seen.add((pattern, role))
                if not any(c in pattern for c in "*?["):
                    names.setdefault(pattern.lower(), set()).add(role)
                elif len(globs) < self.MAX_ROLE_PATTERNS:
                    globs.append((re.compile(fnmatch.translate(pattern)).match,
                                  re.compile(fnmatch.translate(pattern.lower())).match, role))
            self._roles = (names, globs)
        return self._roles

    def role_of(self, name: str) -> Optional[str]:
        """The role the manifest gives a file: every script entry that names
        it, exactly or by pattern, in either spelling of its case. Until
        2026-11-18 each call tried the name against every entry with fnmatch,
        which compiled each entry as a pattern, twice, for every file."""
        names, globs = self._role_index()
        lowered = name.lower()
        roles = set(names.get(lowered, ()))
        for as_written, in_lower_case, role in globs:
            if role not in roles and (as_written(name) or in_lower_case(lowered)):
                roles.add(role)
        if not roles:
            return None
        if "shared" in roles or roles == {"client", "server"}:
            return "shared"
        return roles.pop()

    def imports_resource(self, resource: str) -> bool:
        prefix = f"@{resource.lower()}/"
        return any(imp.lower().startswith(prefix) for imp, _ in self.imports)

    def has_import(self, path: str) -> bool:
        return any(imp.lower() == path.lower() for imp, _ in self.imports)


def _guess_role(name: str) -> str:
    low = name.lower()
    if "server" in low or low.startswith("sv_") or "/sv_" in low:
        return "server"
    if "client" in low or low.startswith("cl_") or "/cl_" in low:
        return "client"
    return "shared"


class LuaFile:
    def __init__(self, name: str, content: str, role: str):
        self.name = name
        self.content = content or ""
        self.role = role
        self.ast: Optional[Node] = None
        self.parse_error: Optional[str] = None
        try:
            self.ast = lua_ast.parse(self.content)
        except lua_ast.LuaSyntaxError as e:
            self.parse_error = str(e)
        except RecursionError:
            self.parse_error = "nesting too deep to analyse"

    @property
    def server_side(self) -> bool:
        return self.role in ("server", "shared")

    @property
    def client_side(self) -> bool:
        return self.role in ("client", "shared")


# ─── AST helpers ─────────────────────────────────────────────────────────────
# dotted, call_name, final_name, is_call and string_value live in lua_ast
# (nui_contract uses them too) and are imported above.

def base_name(e: Optional[Node]) -> Optional[str]:
    """The root variable of an expression chain: Player.Functions.AddMoney -> Player."""
    while e is not None:
        if e.kind == "Name":
            return e.name
        if e.kind in ("Index",):
            e = e.obj
        elif e.kind == "Method":
            e = e.obj
        elif e.kind == "Call":
            e = e.func
        elif e.kind == "Paren":
            e = e.expr
        else:
            return None
    return None


def names_in(e: Optional[Node]) -> "set[str]":
    if e is None:
        return set()
    return {n.name for n in walk(e) if n.kind == "Name"}


def _export_resource(c: Node) -> Optional[str]:
    """'qbx_core' for exports.qbx_core:Fn(...) / exports['qbx_core']:Fn(...)."""
    if c.kind != "Method":
        return None
    d = dotted(c.obj)
    if d and d.startswith("exports.") and d.count(".") == 1:
        return d.split(".", 1)[1]
    return None


# ─── sinks ───────────────────────────────────────────────────────────────────
# final name -> (category, item/account arg index or None, amount arg index)
_SINKS = {
    "AddMoney": ("add_money", 0, 1), "RemoveMoney": ("remove_money", 0, 1),
    "SetMoney": ("set_money", 0, 1),
    "addMoney": ("add_money", None, 0), "removeMoney": ("remove_money", None, 0),
    "setMoney": ("set_money", None, 0),
    "addAccountMoney": ("add_money", 0, 1), "removeAccountMoney": ("remove_money", 0, 1),
    "setAccountMoney": ("set_money", 0, 1),
    "AddItem": ("add_item", 0, 1), "RemoveItem": ("remove_item", 0, 1),
    "addInventoryItem": ("add_item", 0, 1), "removeInventoryItem": ("remove_item", 0, 1),
    "addWeapon": ("give_weapon", 0, 1), "GiveWeaponToPed": ("give_weapon", 1, 2),
    "SetJob": ("set_job", 0, 1), "setJob": ("set_job", 0, 1),
    "AddPlayerToJob": ("set_job", 0, 1), "RemovePlayerFromJob": ("set_job", 0, 1),
}
# Exports whose FIRST argument is the player/inventory the call acts on.
_PLAYER_TARGET_EXPORTS = {"qbx_core", "ox_inventory", "qb-inventory", "qs-inventory",
                          "ps-inventory", "lj-inventory", "core_inventory", "codem-inventory"}
_GRANTS = {"add_money", "add_item", "give_weapon"}
_CHARGES = {"remove_money", "remove_item"}
_PRIVILEGED = _GRANTS | _CHARGES | {"set_money", "set_job"}

_PLAYER_LOOKUPS = {"GetPlayer", "GetPlayerFromId", "GetPlayerPed", "GetPlayerByCitizenId",
                   "GetPlayerFromIdentifier", "GetPlayerByPhone", "GetPlayerByUserId"}
_YIELDING_CALLS = {"Wait", "Citizen.Wait", "Citizen.Await", "lib.callback.await",
                   "PerformHttpRequestAwait", "lib.waitFor"}


def _is_wait(c: Node) -> bool:
    """A call the running handler waits in."""
    name = call_name(c) or ""
    return name in _YIELDING_CALLS or name.endswith(".await") or name.startswith("MySQL.Sync.")


_PERMISSION_CALLS = {"IsPlayerAceAllowed", "IsPrincipalAceAllowed", "HasPermission", "hasPermission",
                     "GetPermission", "getGroup", "IsAdmin", "isAdmin", "HasGroup", "hasGroup",
                     "IsPlayerAdmin", "IsGradeBoss"}
# Role checks (job/grade/gang) authorise acting on OTHER players (police
# fines, mechanic bills) but never choosing your own pay; permission checks
# (_PERMISSION_CALLS: ACE / admin group) authorise both.
_PERMISSION_WORDS = re.compile(r"\b(?:job|grade|gang|group|permission|admin|rank|onduty)\b", re.I)
_TIME_CALLS = {"GetGameTimer", "os.time", "os.clock", "GetCloudTimeAsInt", "GetNetworkTime"}
_ITEM_CHECK_CALLS = {"HasItem", "hasItem", "GetItemByName", "GetItemCount", "Search",
                     "getInventoryItem", "GetItemsByName", "GetMoney", "getMoney", "getAccount",
                     "CanCarryItem", "canCarryItem"}
# Fields and calls that read a player's own balance or stock (holding checks).
_HOLDING_FIELDS = {"money", "amount", "count", "balance"}
_HOLDING_CALLS = {"GetMoney", "getMoney", "getAccount", "GetItemByName", "getInventoryItem",
                  "GetItemCount", "Search", "GetItemsByName"}
# Local predicates named for an admin/allowlist check: isAuthorized(cid), hasPermission...
_PERMISSION_EVIDENCE = re.compile(
    r"authori[sz]|whitelist|allowlist|admin|staff|permission|ace\b|group|identifier|license|citizenid|discord|steam",
    re.I)
_PERMISSION_HELPER = re.compile(
    r"^(?:is|has|can|check)_?(?:authori[sz]ed|admin|staff|permitted|allowed|whitelisted)", re.I)
_DISTANCE_NAME = re.compile(r"dist|^IsEntityAtCoord$|^IsEntityInArea$|^contains$|^isPointInside$|^isInside$",
                            re.I)


# Server natives that move, hold, strip or disconnect a player. The first
# argument of the player ones is a server id; of the entity ones any entity,
# so only a ped got from GetPlayerPed(<client id>) counts — a vehicle or an
# object the client named (a spray booth freezing the car) is not a player.
_PLAYER_NATIVES = frozenset({"DropPlayer", "SetPlayerRoutingBucket", "SetPlayerInvincible", "SetPlayerModel"})
_PED_NATIVES = frozenset({
    "SetEntityCoords", "FreezeEntityPosition", "SetEntityRoutingBucket", "RemoveAllPedWeapons",
    "SetPedIntoVehicle", "TaskWarpPedIntoVehicle", "ClearPedTasksImmediately",
})
# A client event's own name for a custody, medical or staff action, read by
# word ('getCuffed', 'RevivePlayer', 'escort_player'): `bank` is not `ban`,
# `skill` not `kill`, `health` not `heal`.
_ACTION_WORD = re.compile(
    r"(?:un)?(?:soft|hard|hand)?(?:revive|heal|kill|slay|jail|cuff|freeze|teleport|bring|kick|ban|drag|"
    r"escort|frisk|spectate)(?:d|ed|s|ing)?")
_NAME_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")


def _action_event(name: str) -> bool:
    """Whether the last segment of a client event's name ('police:client:getCuffed')
    holds one of the action words as a whole word."""
    last = name.rsplit(":", 1)[-1][:80]
    return any(_ACTION_WORD.fullmatch(w.lower()) for w in _NAME_WORD.findall(last))


def sink_info(c: Node) -> Optional[dict]:
    """Classify a call as a money/item/job sink. Returns {category, target,
    item, amount} with argument nodes (target is the player/inventory argument
    for export calls, the receiver expression for method-style calls)."""
    name = final_name(c)
    if name not in _SINKS:
        return None
    category, item_idx, amount_idx = _SINKS[name]
    args = list(c.args)
    resource = _export_resource(c)
    target = None
    if resource is not None:
        if resource in _PLAYER_TARGET_EXPORTS:
            target = args[0] if args else None
            args = args[1:]
    elif name == "GiveWeaponToPed":
        target = args[0] if args else None
    elif c.kind == "Method":
        target = c.obj
    elif c.kind == "Call" and c.func.kind == "Index":
        target = c.func.obj   # Player.Functions.AddMoney -> Player.Functions
    item = args[item_idx] if item_idx is not None and item_idx < len(args) else None
    amount = args[amount_idx] if amount_idx < len(args) else None
    return {"category": category, "name": name, "target": target, "item": item, "amount": amount,
            "line": c.line, "resource": resource}


# ─── handler discovery ───────────────────────────────────────────────────────

class Handler:
    def __init__(self, kind: str, name: Optional[str], func: Node, file: LuaFile, line: int,
                 trusted: int = 0, restricted: Optional[bool] = None, permission: Optional[str] = None):
        self.kind = kind                 # net | callback | command
        self.name = name
        self.func = func
        self.file = file
        self.line = line
        self.trusted = trusted           # leading params the server supplies (source, cb)
        self.restricted = restricted     # commands: ACE-restricted registration
        self.permission = permission     # commands: framework permission/group string

    @property
    def label(self) -> str:
        if self.name:
            return f"'{self.name}'"
        return f"{self.kind} handler"


def _module_functions(f: LuaFile) -> "dict[str, Node]":
    return lua_ast.module_functions(f.ast)


_resolve_func = lua_ast.resolve_func


def _table_field(table: Optional[Node], key: str) -> Optional[Node]:
    if table is None or table.kind != "Table":
        return None
    for field in table.fields:
        if field.named and field.key is not None and field.key.kind == "String" and field.key.value == key:
            return field.value
    return None


def find_handlers(files: "list[LuaFile]") -> "list[Handler]":
    net_names: "set[str]" = set()
    for f in files:
        if f.ast is None or not f.server_side:
            continue
        for n in walk(f.ast):
            if n.kind == "Call" and call_name(n) in ("RegisterNetEvent", "RegisterServerEvent") and n.args:
                name = string_value(n.args[0])
                if name:
                    net_names.add(name)

    handlers: "list[Handler]" = []
    for f in files:
        if f.ast is None or not f.server_side:
            continue
        functions = _module_functions(f)
        for n in walk(f.ast):
            if n.kind not in ("Call", "Method"):
                continue
            cname = call_name(n) or ""
            args = n.args
            if cname in ("RegisterNetEvent", "RegisterServerEvent") and len(args) >= 2:
                fn = _resolve_func(args[1], functions)
                if fn:
                    handlers.append(Handler("net", string_value(args[0]), fn, f, n.line))
            elif cname == "AddEventHandler" and len(args) >= 2:
                name = string_value(args[0])
                fn = _resolve_func(args[1], functions)
                if fn and name in net_names:
                    handlers.append(Handler("net", name, fn, f, n.line))
            elif cname == "lib.callback.register" and len(args) >= 2:
                fn = _resolve_func(args[1], functions)
                if fn:
                    handlers.append(Handler("callback", string_value(args[0]), fn, f, n.line, trusted=1))
            elif cname.endswith("Functions.CreateCallback") or cname.endswith("RegisterServerCallback"):
                if len(args) >= 2:
                    fn = _resolve_func(args[1], functions)
                    if fn:
                        handlers.append(Handler("callback", string_value(args[0]), fn, f, n.line, trusted=2))
            elif cname == "RegisterCommand" and len(args) >= 2:
                fn = _resolve_func(args[1], functions)
                if fn:
                    restricted = len(args) >= 3 and args[2].kind == "True"
                    handlers.append(Handler("command", string_value(args[0]), fn, f, n.line,
                                            trusted=1, restricted=restricted))
            elif cname.endswith("Commands.Add") and len(args) >= 5:
                fn = _resolve_func(args[4], functions)
                if fn:
                    perm = string_value(args[5]) if len(args) >= 6 else None
                    if perm is None and len(args) >= 6 and args[5].kind not in ("Nil", "False", "Function"):
                        perm = "restricted"   # QBCore.Commands.Add(..., Config.Permission)
                    handlers.append(Handler("command", string_value(args[0]), fn, f, n.line,
                                            trusted=1, permission=perm or "user"))
            elif cname == "lib.addCommand" and len(args) >= 3:
                fn = _resolve_func(args[2], functions)
                if fn:
                    restricted = _table_field(args[1], "restricted")
                    perm = None
                    if restricted is not None and restricted.kind not in ("False", "Nil"):
                        perm = string_value(restricted) or "restricted"
                    handlers.append(Handler("command", string_value(args[0]), fn, f, n.line,
                                            trusted=1, permission=perm or "user"))
            elif cname == "ESX.RegisterCommand" and len(args) >= 3:
                fn = _resolve_func(args[2], functions)
                if fn:
                    group = args[1]
                    # A group from config or a helper (Config.AdminGroups,
                    # FilterGroups(...)) restricts the command like a literal.
                    perm = string_value(group) or ("restricted" if group.kind in
                                                   ("Table", "Name", "Index", "Call", "Method") else None)
                    handlers.append(Handler("command", string_value(args[0]), fn, f, n.line,
                                            trusted=1, permission=perm or "user"))
    return handlers


# ─── per-handler analysis ────────────────────────────────────────────────────

class _Analysis:
    """Source-ordered pass over one handler: taint, validation, guards, sinks.

    Local helper functions the handler calls are analysed in place (two levels
    deep) with their parameters bound to the call's arguments, so a cooldown in
    `canAct(src)` or a payout in `payPlayer(src, amount)` counts where it is
    called."""

    def __init__(self, handler: Handler, ctx: "_FileContext", depth: int = 0,
                 bindings: Optional[dict] = None):
        self.h = handler
        self.ctx = ctx
        self.depth = depth
        params = handler.func.params
        if bindings is not None:
            self.source_aliases = {"source"} | bindings["source"]
            self.tainted = set(bindings["tainted"])
            self.player_origin = dict(bindings["players"])
            self.state_aliases = set(bindings["state"])
        elif handler.kind == "command":
            self.source_aliases = {"source"} | ({params[0]} if params else set())
            self.tainted = set(params[1:])
            self.player_origin = {}
            self.state_aliases = set()
        else:
            self.source_aliases = {"source"} | set(params[:handler.trusted][:1])
            self.tainted = set(params[handler.trusted:])
            self.player_origin = {}
            self.state_aliases = set()
        self.client_args = set(self.tainted)
        self.validated: "dict[str, set[str]]" = (
            {k: set(v) for k, v in bindings["validated"].items()} if bindings else {})
        self.time_vars: "set[str]" = set()
        # var -> client values it was looked up by (`local e = Config.Items[item]`):
        # a later `if not e` check validates those values against server data.
        self.lookups: "dict[str, set[str]]" = {}
        # Client values the player was charged for before this point: the
        # quantity of a removal whose success is checked (`if not
        # RemoveItem(src, item, amount)`, a `local ok = RemoveMoney(...)` that
        # is tested, a helper doing one). Paying money for these is a sale or a
        # refund, not money from nothing. A count check alone is not enough:
        # without the removal the player keeps the items and can sell again.
        self.paid_for: "set[str]" = set(bindings.get("paid_for", ())) if bindings else set()
        self.removal_vars: "dict[str, set[str]]" = {}
        self.defs: "dict[str, Node]" = {}   # last value assigned to each local
        self.guards = dict(bindings["guards"]) if bindings else \
            {"distance": None, "state": None, "permission": None, "role": None, "item": None,
             "rank": None}
        self.sinks: "list[dict]" = []
        self.order = bindings["order"] if bindings else 0
        self.uses_source = False
        self.yield_seen_at: Optional[int] = bindings["yield"] if bindings else None
        self.last_yield: Optional[int] = bindings.get("last_yield") if bindings else None
        # client value -> when it was checked against a holding (a helper gets
        # its parameters' entries, so a check made before the call still counts)
        self.held_at: "dict[str, int]" = dict(bindings.get("held_at", {})) if bindings else {}
        self.held_other: "dict[str, tuple[str, int]]" = {}   # ... against another account: (its base, when)
        # First comparison against the caller's own balance (a read alone —
        # a print, a log line — refuses nothing); parameters bound to one.
        self.money_check_at: Optional[int] = None
        self.money_params: "set[str]" = set(bindings.get("money", ())) if bindings else set()
        self.db_writes: "list[int]" = []           # orders of grant-like INSERT/UPDATE calls
        # A helper's own checks only gate its caller when the caller tests
        # what it returns: `if not isNear(src) then return end`, or a local
        # tested later. Calls inside conditions, and locals awaiting a test.
        self.tested = bindings.get("tested", False) if bindings else False
        self.tested_calls: "set[int]" = set()
        self.pending_calls: "dict[int, str]" = {}   # id(call) -> local it is stored in
        self.pending_guards: "dict[str, tuple[dict, Optional[int]]]" = {}
        self.source_after_yield: "list[int]" = []
        self.execute_commands: "list[tuple[Node, set]]" = []
        self.loads: "list[tuple[Node, bool]]" = []
        self.saves: "list[tuple[Node, bool]]" = []
        # things done to a player the client named: {line, what, guards, order}
        self.player_actions: "list[dict]" = []
        # locals holding GetPlayerPed(<a client-supplied id>)
        self.client_peds: "set[str]" = set(bindings.get("peds", ())) if bindings else set()

    # -- taint
    def taint_of(self, e: Optional[Node]) -> "set[str]":
        """Kinds of untrusted data an expression carries: 'client' (handler
        argument) and/or 'name' (a player-chosen name)."""
        if e is None:
            return set()
        kinds: "set[str]" = set()
        stack = [e]
        while stack:
            n = stack.pop()
            if n.kind == "Name":
                if n.name in self.tainted:
                    kinds.add("client")
                continue
            if n.kind == "Index":
                # Server data looked up BY a client key is server data.
                stack.append(n.obj)
                continue
            if n.kind == "BinOp" and n.op in ("==", "~=", "<", ">", "<=", ">="):
                continue  # a boolean, not the value
            if n.kind in ("Call", "Method"):
                fname = final_name(n)
                if fname == "GetPlayerName":
                    kinds.add("name")
                    continue
                if fname == "type":
                    continue
                if self._server_data_helper(n):
                    continue
                stack.extend(n.args)
                if n.kind == "Method":
                    stack.append(n.obj)
                continue
            if n.kind == "Function":
                continue
            stack.extend(lua_ast.iter_children(n))
        return kinds

    def _server_data_helper(self, n: Node) -> bool:
        """A call whose result is server data even when its arguments are
        client data: a parameterised database read (the row looked up by a
        client id) or a local lookup helper (_returns_server_data)."""
        if _is_db_read(n):
            return True
        if n.kind != "Call" or n.func.kind != "Name":
            return False
        fn = self.ctx.functions.get(n.func.name)
        if fn is None:
            return False
        cache = self.ctx.server_data_helpers
        if n.func.name not in cache:
            cache[n.func.name] = _returns_server_data(fn)
        return cache[n.func.name]

    def _player_helper_origin(self, n: Node) -> Optional[str]:
        """Origin of the player a local player-lookup helper returns, or None."""
        if n.kind != "Call" or n.func.kind != "Name":
            return None
        fn = self.ctx.functions.get(n.func.name)
        if fn is None:
            return None
        cache = self.ctx.player_helpers
        if n.func.name not in cache:
            cache[n.func.name] = _player_helper_param(fn)
        idx = cache[n.func.name]
        if idx is None or idx >= len(n.args):
            return None
        return self._origin_of(n.args[idx])

    def _caller_money_read(self, n: Node) -> bool:
        """n reads the calling player's own balance: PlayerData.money.bank,
        xPlayer.getAccount('bank').money, GetMoney('bank'), getMoney()."""
        if n.kind == "Index":
            key = n.key.value if n.key is not None and n.key.kind == "String" else None
            if key not in ("money", "balance"):
                return False
        elif not (is_call(n) and final_name(n) in ("GetMoney", "getMoney", "getAccount")):
            return False
        return self._holder_origin(n) == "source"

    def _money_expr(self, e: Optional[Node], depth: int = 0) -> bool:
        """e carries the caller's own balance: a direct read, a local holding
        one, or a helper parameter the caller bound to one."""
        if e is None or depth > 3:
            return False
        for n in walk(e, skip_functions=True):
            if n.kind in ("Index", "Call", "Method") and self._caller_money_read(n):
                return True
            if n.kind == "Name":
                if n.name in self.money_params:
                    return True
                d = self.defs.get(n.name)
                if d is not None and self._money_expr(d, depth + 1):
                    return True
        return False

    def _holder_origin(self, e: Optional[Node], depth: int = 0) -> Optional[str]:
        """Whose balance or stock an expression reads ('source' for the calling
        player): Player.PlayerData.money.cash, xPlayer.getAccount('bank').money,
        exports.qbx_core:GetMoney(src, 'bank'), GetItemByName(item).amount, a
        local holding one of those. None when it reads neither."""
        while e is not None and e.kind == "Paren":
            e = e.expr
        if e is None or depth > 3:
            return None
        if e.kind == "Name":
            d = self.defs.get(e.name)
            return self._holder_origin(d, depth + 1) if d is not None else None
        if e.kind == "Index":
            key = e.key.value if e.key is not None and e.key.kind == "String" else None
            if key in _HOLDING_FIELDS:
                if is_call(e.obj) or (e.obj.kind == "Name" and e.obj.name in self.defs):
                    inner = self._holder_origin(e.obj, depth + 1)
                    if inner is not None:
                        return inner
                return self._origin_of(e.obj)
            return self._holder_origin(e.obj, depth + 1)
        if is_call(e) and final_name(e) in _HOLDING_CALLS:
            if _export_resource(e) in _PLAYER_TARGET_EXPORTS:
                return self._origin_of(e.args[0]) if e.args else None
            if e.kind == "Method":
                return self._origin_of(e.obj)
            if e.kind == "Call" and e.func.kind == "Index":
                return self._origin_of(e.func.obj)
        return None

    def _mark_validated(self, cond: Node) -> None:
        in_sink_args: "set[int]" = set()
        for n in walk(cond):
            if is_call(n) and sink_info(n) is not None:
                for arg in n.args:
                    in_sink_args.update(id(x) for x in walk(arg))
        for n in walk(cond):
            if n.kind == "BinOp" and n.op in ("<", ">", "<=", ">="):
                if self.money_check_at is None and (self._money_expr(n.left) or self._money_expr(n.right)):
                    self.money_check_at = self.order   # a balance compared: it can refuse
                for side, other in ((n.left, n.right), (n.right, n.left)):
                    holder = self._holder_origin(other)
                    lower = _small_number(other)
                    for name in names_in(side) & self.tainted:
                        self.validated.setdefault(name, set()).add("bounded")
                        if lower:
                            # amount > 0 / amount < 1 / 0 >= amount: no negatives
                            self.validated[name].add("positive")
                        if holder == "source":
                            # compared against the caller's own balance/stock
                            self.validated[name].add("held")
                            self.held_at[name] = self.order
                        elif holder is not None and base_name(other):
                            # against another account (a society's): it pays
                            # only for a removal from that same account by a
                            # role/permission-checked caller
                            self.held_other[name] = (base_name(other), self.order)
            elif n.kind == "BinOp" and n.op in ("==", "~="):
                sides = (n.left, n.right)
                if any(s.kind == "Call" and final_name(s) == "type" for s in sides):
                    continue
                for a, b in (sides, sides[::-1]):
                    if a.kind == "Name" and a.name in self.tainted and b.kind != "Nil":
                        self.validated.setdefault(a.name, set()).add("checked")
            elif n.kind == "Index" and n.key is not None:
                for name in names_in(n.key) & self.tainted:
                    self.validated.setdefault(name, set()).add("checked")
            elif n.kind in ("Call", "Method") and final_name(n) not in ("type", "tonumber", "tostring") \
                    and sink_info(n) is None and id(n) not in in_sink_args:
                # A validating helper (isValidItem(item), Config.Items[item]...),
                # never the sink itself: `if RemoveMoney(price)` checks nothing.
                for arg in n.args:
                    for name in names_in(arg) & self.tainted:
                        self.validated.setdefault(name, set()).add("checked")

    def _is_state_ref(self, e: Node) -> bool:
        b = base_name(e)
        return b is not None and (b in self.ctx.mutable_state or b in self.state_aliases)

    def _removal_quantities(self, n: Node) -> "Optional[set[str]]":
        """Client values a call takes from the player when it is a removal —
        RemoveItem/RemoveMoney (their count or price) or a local helper that
        performs one (its client-valued arguments); None for any other call."""
        if not is_call(n):
            return None
        info = sink_info(n)
        if info is not None:
            if info["category"] not in _REMOVAL_CATEGORIES:
                return None
            origin = self._origin_of(info["target"]) if info["target"] is not None else None
            if origin != "source" and self.guards["role"] is None and self.guards["permission"] is None:
                return set()   # someone else's money/items (a society account, another player)
            out = names_in(info["amount"]) & self.tainted if info["amount"] is not None else set()
            if info["category"] == "remove_item" and info["item"] is not None:
                out |= names_in(info["item"]) & self.tainted   # the stack the player gave up
            return out
        if n.kind == "Call" and n.func.kind == "Name" and n.func.name in self.ctx.functions \
                and _performs_removal(self.ctx.functions[n.func.name]):
            out: "set[str]" = set()
            for arg in n.args:
                out |= names_in(arg) & self.tainted
            return out
        return None

    def _note_condition(self, cond: Node) -> None:
        for x in walk(cond, skip_functions=True):
            if is_call(x):
                self.tested_calls.add(id(x))
            elif x.kind == "Name" and x.name in self.pending_guards:
                guards, money_at = self.pending_guards.pop(x.name)
                self._adopt_helper_checks(guards, money_at)
        self._mark_validated(cond)
        for n in walk(cond):
            if n.kind == "Function":
                continue
            quantities = self._removal_quantities(n) if is_call(n) else None
            if quantities:
                self.paid_for |= quantities
            elif n.kind == "Name" and n.name in self.removal_vars:
                self.paid_for |= self.removal_vars[n.name]
        for n in walk(cond):
            if n.kind == "Name" and n.name in self.lookups:
                for key in self.lookups[n.name]:
                    self.validated.setdefault(key, set()).add("checked")
        idx = self.order
        if _rank_check(cond):
            self._guard("rank", idx)
        for n in walk(cond):
            if is_call(n):
                cname = call_name(n) or ""
                fname = final_name(n) or ""
                if fname in _PERMISSION_CALLS or self.ctx.permission_helper(fname):
                    self._guard("permission", idx)
                if cname in _TIME_CALLS or fname in self.ctx.time_helpers or _is_db_claim(n):
                    self._guard("state", idx)
                if fname in _ITEM_CHECK_CALLS:
                    self._guard("item", idx)
                if _DISTANCE_NAME.search(fname):
                    self._guard("distance", idx)
            elif n.kind == "Name":
                if n.name in self.time_vars or n.name in self.ctx.mutable_state \
                        or n.name in self.state_aliases:
                    self._guard("state", idx)
                elif _is_db_claim(self.defs.get(n.name)):
                    # `local ok = MySQL.update.await('DELETE ... WHERE owner = ?')`
                    # tested: the row is claimed once, like a server state flag
                    self._guard("state", idx)
            elif n.kind == "Index":
                d = dotted(n) or _chain_words(n)
                if _PERMISSION_WORDS.search(d.replace(".", " ")):
                    self._guard("role", idx)
                if ".state." in f".{d}." or d.endswith(".state"):
                    self._guard("state", idx)
            elif n.kind == "UnOp" and n.op == "#" and self._is_vector_diff(n.operand):
                self._guard("distance", idx)

    def _guard(self, kind: str, idx: int) -> None:
        if self.guards[kind] is None:
            self.guards[kind] = idx

    @staticmethod
    def _is_vector_diff(e: Node) -> bool:
        while e.kind == "Paren":
            e = e.expr
        return e.kind == "BinOp" and e.op == "-"

    def _origin_of(self, e: Optional[Node]) -> str:
        """'source' | 'client' | 'other' for an expression naming a player."""
        if e is None:
            return "other"
        while e.kind == "Paren":
            e = e.expr
        if e.kind == "Name":
            if e.name in self.source_aliases:
                return "source"
            if e.name in self.player_origin:
                return self.player_origin[e.name]
            if e.name in self.tainted:
                return "client"
            return "other"
        if e.kind == "Call" and final_name(e) in ("tonumber", "tostring", "floor") and e.args:
            return self._origin_of(e.args[0])
        if is_call(e) and final_name(e) in _PLAYER_LOOKUPS | {"Player"} and e.args:
            return self._origin_of(e.args[0])
        if is_call(e):
            helper_origin = self._player_helper_origin(e)
            if helper_origin is not None:
                return helper_origin
        inner = e
        while inner is not None and inner.kind in ("Index", "Method", "Call", "Paren"):
            if is_call(inner) and final_name(inner) in _PLAYER_LOOKUPS | {"Player"}:
                return self._origin_of(inner.args[0]) if inner.args else "other"
            inner = inner.expr if inner.kind == "Paren" else (inner.func if inner.kind == "Call" else inner.obj)
        if inner is not None and inner.kind == "Name":
            return self._origin_of(inner)
        return "other"

    def _is_source_alias(self, value: Node) -> bool:
        """`source`, a copy of it, or it as a number (`tonumber(source)`,
        `math.floor(source)`: the Qbox profile asks for a number) — the caller's
        id, as _origin_of reads it. Never a player object looked up by it."""
        while value.kind == "Paren":
            value = value.expr
        if value.kind == "Name":
            return value.name in self.source_aliases
        return (value.kind == "Call" and final_name(value) in ("tonumber", "floor") and bool(value.args)
                and self._is_source_alias(value.args[0]))

    def _assign(self, names: "list[str]", values: "list[Node]") -> None:
        for i, name in enumerate(names):
            value = values[i] if i < len(values) else (values[-1] if values and is_call(values[-1]) else None)
            if value is None:
                if name not in self.client_args:
                    self.tainted.discard(name)
                continue
            if self._is_source_alias(value):
                self.source_aliases.add(name)
            if i == 0 and value.kind == "Call" and value.func.kind == "Name" \
                    and value.func.name in self.ctx.functions:
                self.pending_calls[id(value)] = name
            self.pending_guards.pop(name, None)
            self.defs[name] = value
            quantities = self._removal_quantities(value) if i == 0 else None
            if quantities is not None:
                self.removal_vars[name] = quantities
            else:
                self.removal_vars.pop(name, None)
            lookup = value
            while lookup.kind in ("Index", "Paren") and not (lookup.kind == "Index" and lookup.key is not None
                                                            and names_in(lookup.key) & self.tainted):
                lookup = lookup.obj if lookup.kind == "Index" else lookup.expr
            if lookup.kind == "Index" and not (names_in(lookup.obj) & self.tainted):
                self.lookups[name] = names_in(lookup.key) & self.tainted
            kinds = self.taint_of(value)
            if "client" in kinds:
                self.tainted.add(name)
                for s in names_in(value) & self.tainted:
                    if s in self.validated:
                        self.validated.setdefault(name, set()).update(self.validated[s])
                if is_call(value) and final_name(value) in ("min", "max", "clamp"):
                    self.validated.setdefault(name, set()).add("bounded")
                if is_call(value) and (final_name(value) == "abs" or (
                        final_name(value) in ("max", "clamp") and any(_small_number(x) for x in value.args))):
                    self.validated.setdefault(name, set()).add("positive")
            elif name in self.tainted and name not in self.client_args:
                self.tainted.discard(name)
            if self._is_client_ped(value):
                self.client_peds.add(name)
            else:
                self.client_peds.discard(name)
            if is_call(value) and final_name(value) in _PLAYER_LOOKUPS | {"Player"} and value.args:
                self.player_origin[name] = self._origin_of(value.args[0])
            elif i == 0 and is_call(value):
                helper_origin = self._player_helper_origin(value)
                if helper_origin is not None:
                    self.player_origin[name] = helper_origin
            if i == 0 and is_call(value) and self._server_data_helper(value):
                keys = set()
                for arg in value.args:
                    keys |= names_in(arg) & self.tainted
                if keys:
                    self.lookups[name] = keys   # `if not price` checks the item it was looked up by
            if any(n.kind in ("Index", "Name") and self._is_state_ref(n) for n in walk(value)
                   if n.kind != "Function"):
                self.state_aliases.add(name)
            if any(is_call(n) and (call_name(n) in _TIME_CALLS or final_name(n) in self.ctx.time_helpers)
                   for n in walk(value)):
                self.time_vars.add(name)

    def run(self) -> "_Analysis":
        body = self.h.func.body
        nested = set()
        for fn_node in walk(body):
            if fn_node.kind == "Function":
                for inner in walk(fn_node.body):
                    nested.add(id(inner))
        for n in walk(body):
            self.order += 1
            k = n.kind
            if k == "Local":
                self._assign(n.names, n.values)
            elif k == "Assign":
                for t, v in zip(n.targets, n.values):
                    if t.kind == "Name":
                        self._assign([t.name], [v])
            elif k == "Forin":
                if any("client" in self.taint_of(e) for e in n.exprs):
                    self.tainted.update(n.names)
            elif k == "If":
                for cond, _ in n.clauses:
                    self._note_condition(cond)
            elif k in ("While", "Repeat"):
                self._note_condition(n.cond)
            elif k == "UnOp" and n.op == "#" and self._is_vector_diff(n.operand):
                self._guard("distance", self.order)
            elif k == "Name" and n.name == "source":
                self.uses_source = True
                if self.yield_seen_at is not None or id(n) in nested:
                    self.source_after_yield.append(n.line)
            elif k in ("Call", "Method"):
                self._visit_call(n)
            elif k == "Return" and self.depth > 0 and self.tested:
                # A predicate helper (isPolice(xPlayer), isNear(src, coords)):
                # what it returns is the condition its caller tests.
                for v in n.values:
                    if _is_predicate(v):
                        self._note_condition(v)
        return self

    def _bindings_for(self, fn: Node, args: "list[Node]", tested: bool = False) -> dict:
        source, tainted, players, state = set(), set(), {}, set()
        for param, arg in zip(fn.params, args):
            if arg.kind == "Name" and arg.name in self.source_aliases:
                source.add(param)
            if "client" in self.taint_of(arg):
                tainted.add(param)
            origin = self._origin_of(arg)
            if origin != "other":
                players[param] = origin
            if self._is_state_ref(arg):
                state.add(param)
        validated = {}
        for param, arg in zip(fn.params, args):
            flags = set()
            for name in names_in(arg) & self.tainted:
                flags |= self.validated.get(name, set())
            if flags:
                validated[param] = flags
        paid_for = {param for param, arg in zip(fn.params, args)
                    if _earned(arg, self.tainted, self.paid_for, self.defs)}
        held_at = {}
        for param, arg in zip(fn.params, args):
            when = [self.held_at[x] for x in names_in(arg) & self.tainted if x in self.held_at]
            if when:
                held_at[param] = min(when)
        money = {param for param, arg in zip(fn.params, args) if self._money_expr(arg)}
        peds = {param for param, arg in zip(fn.params, args) if self._is_client_ped(arg)}
        return {"peds": peds, "source": source, "tainted": tainted, "players": players, "state": state,
                "validated": validated, "guards": dict(self.guards), "order": self.order,
                "yield": self.yield_seen_at, "last_yield": self.last_yield, "paid_for": paid_for,
                "held_at": held_at, "money": money, "tested": tested}

    def _adopt_helper_checks(self, guards: dict, money_at: Optional[int]) -> None:
        for kind, idx in guards.items():
            if idx is not None and self.guards[kind] is None:
                self.guards[kind] = self.order
        if money_at is not None and self.money_check_at is None:
            self.money_check_at = self.order

    def _inline_helper(self, fn: Node, args: "list[Node]", call: Optional[Node] = None) -> None:
        helper = Handler(self.h.kind, self.h.name, fn, self.h.file, self.h.line, self.h.trusted,
                         self.h.restricted, self.h.permission)
        tested = call is not None and id(call) in self.tested_calls
        stored = self.pending_calls.pop(id(call), None) if call is not None else None
        home = self.ctx.home.get(id(fn))          # the file that defines it, when that is another one
        foreign = home is not None and home is not self.ctx
        sub = _Analysis(helper, home or self.ctx, self.depth + 1,
                        self._bindings_for(fn, args, tested or stored is not None)).run()
        # Guards and balance checks inside the helper stop the caller only
        # when the caller tests its result (now, or through the local later).
        own = {k: v for k, v in sub.guards.items() if v is not None and self.guards.get(k) is None}
        if tested:
            self._adopt_helper_checks(own, sub.money_check_at)
        elif stored is not None:
            self.pending_guards[stored] = (own, sub.money_check_at)
        for s in sub.sinks:
            s["order"] = self.order
            s["analysis"] = sub
            if foreign and call is not None:
                s["line"] = call.line     # findings name the handler's file: point at the call in it
            s["money_read"] = s.get("money_read") or self.money_check_at is not None
            self.sinks.append(s)
        if sub.db_writes:
            self.db_writes.append(self.order)
        self.uses_source = self.uses_source or sub.uses_source
        if foreign:
            # Its lines are another file's and these findings name this one:
            # a `source` read after a yield is reported at the call, and what
            # it runs, loads or saves stays with the rules of its own file.
            self.source_after_yield.extend([call.line] * len(sub.source_after_yield) if call is not None else [])
        else:
            self.source_after_yield.extend(sub.source_after_yield)
            self.execute_commands.extend(sub.execute_commands)
            self.loads.extend(sub.loads)
            self.saves.extend(sub.saves)
        for act in sub.player_actions:
            self.player_actions.append(dict(act, order=self.order, line=call.line if foreign and call is not None
                                            else act["line"]))
        if sub.yield_seen_at is not None and self.yield_seen_at is None:
            self.yield_seen_at = self.order
        if sub.last_yield is not None:
            self.last_yield = self.order

    @staticmethod
    def _removal_target_is_caller(n: Node, info: dict) -> bool:
        return info["target_origin"] == "source"

    def _is_client_ped(self, e: Node) -> bool:
        """GetPlayerPed(<client-supplied id>), or a local holding one."""
        while e.kind == "Paren":
            e = e.expr
        if e.kind == "Name":
            return e.name in self.client_peds
        return e.kind == "Call" and final_name(e) == "GetPlayerPed" and bool(e.args) \
            and self._origin_of(e.args[0]) == "client"

    def _player_action(self, n: Node, fname: str) -> Optional[str]:
        """What a call does to a player the CLIENT named, in words, or None:
        a server native on them or their ped, their inventory cleared, or a
        client event named for a custody / medical / staff action sent to
        them. -1 (everyone) and the caller are nobody's choice of target."""
        args = n.args
        if n.kind == "Call" and n.func.kind == "Name" and args:
            if fname in _PLAYER_NATIVES:
                return f"calls {fname} on" if self._origin_of(args[0]) == "client" else None
            if fname in _PED_NATIVES:
                return f"calls {fname} on" if self._is_client_ped(args[0]) else None
        if fname == "TriggerClientEvent" and len(args) >= 2 and args[0].kind == "String":
            if self._origin_of(args[1]) == "client" and _action_event(args[0].value):
                return f"sends '{args[0].value}' to"
            return None
        if fname == "ClearInventory":
            if _export_resource(n) in _PLAYER_TARGET_EXPORTS:
                target = args[0] if args else None
            elif n.kind == "Method":
                target = n.obj
            else:
                target = n.func.obj if n.kind == "Call" and n.func.kind == "Index" else None
            if target is not None and self._origin_of(target) == "client":
                return "clears the inventory of"
        return None

    def _visit_call(self, n: Node) -> None:
        fname = final_name(n) or ""
        if fname == "assert" and n.args:
            self._note_condition(n.args[0])
        if _is_wait(n):
            if self.yield_seen_at is None:
                self.yield_seen_at = self.order
            self.last_yield = self.order
        if _DISTANCE_NAME.search(fname) and fname not in ("contains",):
            self._guard("distance", self.order)
        if fname in _PERMISSION_CALLS:
            self._guard("permission", self.order)
        if n.kind == "Call" and n.func.kind == "Name" and n.func.name in self.ctx.functions \
                and self.depth < 2 and self.ctx.functions[n.func.name] is not self.h.func:
            self._inline_helper(self.ctx.functions[n.func.name], n.args, n)
        info = sink_info(n)
        if info:
            info["order"] = self.order
            info["guards"] = dict(self.guards)
            info["validated"] = {k: set(v) for k, v in self.validated.items()}
            info["tainted"] = set(self.tainted)
            info["paid_for"] = set(self.paid_for)
            info["defs"] = dict(self.defs)
            info["target_origin"] = self._origin_of(info["target"]) if info["target"] is not None else None
            if info["category"] in _REMOVAL_CATEGORIES and not self._removal_target_is_caller(n, info) \
                    and (self.guards["role"] is not None or self.guards["permission"] is not None):
                held = names_in(info["amount"]) & self.tainted if info["amount"] is not None else set()
                target = base_name(info["target"]) if info["target"] is not None else None
                if held and target and all(
                        self.held_other.get(x, (None, 0))[0] == target
                        and (self.last_yield is None or self.held_other[x][1] > self.last_yield)
                        for x in held):
                    # a boss taking from the society account it just checked
                    self.paid_for |= held
                    info["paid_for"] = set(self.paid_for)
            if info["category"] in _REMOVAL_CATEGORIES and self._removal_target_is_caller(n, info):
                held = names_in(info["amount"]) & self.tainted if info["amount"] is not None else set()
                if held and all("held" in self.validated.get(x, ()) for x in held) and (
                        self.last_yield is None
                        or all(self.held_at.get(x, 0) > self.last_yield for x in held)):
                    # Balance/stock checked first, then taken (the ESX shape,
                    # whose removals report nothing): paid like a checked removal.
                    self.paid_for |= held
                    if info["category"] == "remove_item" and info["item"] is not None:
                        self.paid_for |= names_in(info["item"]) & self.tainted
                    info["paid_for"] = set(self.paid_for)
            info["money_read"] = self.money_check_at is not None
            info["target_player"] = info["target_origin"] in ("source", "client") or (
                info["target"] is not None and base_name(info["target"]) in self.player_origin)
            info["analysis"] = self
            self.sinks.append(info)
        action = self._player_action(n, fname)
        if action:
            self.player_actions.append({"line": n.line, "what": action, "guards": dict(self.guards),
                                        "order": self.order})
        if _is_db_grant(n):
            self.db_writes.append(self.order)
        if fname == "ExecuteCommand" and n.args:
            self.execute_commands.append((n, self.taint_of(n.args[0])))
        if fname in ("load", "loadstring", "dofile", "loadfile") and n.kind == "Call" and n.args:
            self.loads.append((n, "client" in self.taint_of(n.args[0])))
        if fname == "SaveResourceFile":
            self.saves.append((n, any("client" in self.taint_of(a) for a in n.args[:2])))


class _FileContext:
    """Per-file facts the handler analysis needs."""

    def __init__(self, f: LuaFile):
        self.file = f
        self.functions = _module_functions(f)
        # id(function) -> the context of the file that defines it, for global
        # functions adopted from the resource's other server files
        self.home: "dict[int, _FileContext]" = {}
        self.mutable_state = _mutable_state(f)
        self.server_data_helpers: "dict[str, bool]" = {}
        self.player_helpers: "dict[str, Optional[int]]" = {}
        self._permission_helpers: "dict[str, bool]" = {}
        self._waiting: "dict[str, bool]" = {}
        self.time_helpers = {name for name, fn in self.functions.items()
                             if any(is_call(n) and call_name(n) in _TIME_CALLS for n in walk(fn.body))
                             and any(n.kind == "Return" for n in walk(fn.body))}

    def adopt(self, name: str, fn: Node, home: "_FileContext") -> None:
        """A global function another server file of the resource defines
        (a bridge's AddMoneyFunction, a utils file's IsNearCounter). The
        file's own function of that name wins: it is the one that runs here."""
        if name in self.functions:
            return
        self.functions[name] = fn
        self.home[id(fn)] = home
        if name in home.time_helpers:
            self.time_helpers.add(name)

    def waits(self, c: Node, depth: int = 0) -> bool:
        """Whether a handler waits in this call: itself, or in the resource's
        own function it calls (two levels deep, as helpers are analysed)."""
        if _is_wait(c):
            return True
        if c.kind != "Call" or c.func.kind != "Name" or depth >= 2 or c.func.name not in self.functions:
            return False
        name = c.func.name
        if name not in self._waiting:
            fn = self.functions[name]
            self._waiting[name] = False   # while it is looked at: it may call itself
            home = self.home.get(id(fn), self)
            self._waiting[name] = any(is_call(n) and home.waits(n, depth + 1)
                                      for n in walk(fn.body, skip_functions=True))
        return self._waiting[name]

    def permission_helper(self, name: str) -> bool:
        """A local predicate named for an admin/allowlist check whose body
        actually does one (an ACE/group call, an admin or allowlist table, an
        identifier compared): isAuthorized(cid). isAllowedItem(item) is not."""
        fn = self.functions.get(name)
        if fn is None or not _PERMISSION_HELPER.match(name):
            return False
        if name not in self._permission_helpers:
            evidence = False
            for n in walk(fn.body):
                if is_call(n) and final_name(n) in _PERMISSION_CALLS:
                    evidence = True
                elif n.kind in ("Name", "Index", "String"):
                    text = n.name if n.kind == "Name" else (n.value if n.kind == "String" else
                                                           (n.key.value if n.key is not None and n.key.kind == "String" else ""))
                    if isinstance(text, str) and _PERMISSION_EVIDENCE.search(text):
                        evidence = True
                if evidence:
                    break
            self._permission_helpers[name] = evidence
        return self._permission_helpers[name]


# ─── the rules ───────────────────────────────────────────────────────────────

def _global_functions(f: LuaFile) -> "dict[str, Node]":
    """name -> Function for every `function Name(...)` a file declares on a
    name it never makes local: the functions its sibling files can call."""
    out: "dict[str, Node]" = {}
    if f.ast is None:
        return out
    local_names: "set[str]" = set()
    for n in walk(f.ast):
        if n.kind == "Local":
            local_names.update(n.names)
        elif n.kind == "LocalFunction":
            local_names.add(n.name)
    for n in walk(f.ast):
        if n.kind == "FunctionDecl" and n.target.kind == "Name" and n.target.name not in local_names:
            out[n.target.name] = n.func
    return out


def _share_globals(lua_files: "list[LuaFile]", contexts: "dict[int, _FileContext]") -> None:
    """Server and shared files of one resource run in one Lua state: each
    sees the global functions of the others."""
    server = [f for f in lua_files if f.server_side and id(f) in contexts]
    exported = [(contexts[id(f)], _global_functions(f)) for f in server]
    if sum(1 for _, fns in exported if fns) == 0 or len(server) < 2:
        return
    for f in server:
        ctx = contexts[id(f)]
        for home, fns in exported:
            if home is ctx:
                continue
            for name, fn in fns.items():
                ctx.adopt(name, fn, home)


def _mutable_state(f: LuaFile) -> "set[str]":
    """Module-level names written from inside a function body: cooldown tables,
    busy/robbed flags, active-job registries — the server state a gate reads."""
    out: "set[str]" = set()
    if f.ast is None:
        return out
    local_scopes: "set[str]" = set()
    for fn in walk(f.ast):
        if fn.kind != "Function":
            continue
        local_scopes = set(fn.params)
        for n in walk(fn.body):
            if n.kind == "Local":
                local_scopes.update(n.names)
            if n.kind in ("Assign", "CompoundAssign"):
                targets = n.targets if n.kind == "Assign" else [n.target]
                for t in targets:
                    b = base_name(t)
                    if b and b not in local_scopes:
                        out.add(b)
    return out


def _location_bound(files: "list[LuaFile]") -> bool:
    return any(re.search(r"\b(?:vector[34]|vec[34])\s*\(", f.content) for f in files)


def _amount_role(category: str) -> str:
    return {"add_money": "amount paid", "remove_money": "price charged", "set_money": "balance set",
            "add_item": "count given", "remove_item": "count removed", "give_weapon": "ammo given",
            "set_job": "grade set"}.get(category, "amount")


def _handler_findings(a: _Analysis, location_bound: bool, qb_inventory: bool = True) -> "list[dict]":
    h = a.h
    fname = h.file.name
    out: "list[dict]" = []

    admin_command = h.kind == "command" and (h.restricted or h.permission not in (None, "user"))

    # client-trusted-value + client-chosen player
    for s in a.sinks:
        cat = s["category"]
        validated = s["validated"]
        tainted = s["tainted"]
        g = s["guards"]
        authorised = admin_command or g["permission"] is not None or (
            s["target_origin"] == "client" and g["role"] is not None)
        if authorised:
            continue

        owner = s.get("analysis") or a

        def is_tainted(node):
            return node is not None and bool(names_in(node) & tainted) and "client" in owner.taint_of(node)

        def flags(node):
            res: "set[str]" = set()
            for name in names_in(node) & tainted:
                res |= validated.get(name, set())
            return res

        item, amount = s["item"], s["amount"]
        earned = cat == "add_money" and bool(flags(amount)) and _earned(
            amount, tainted, s.get("paid_for", set()), s.get("defs", {}))
        if cat in ("add_money", "set_money") and is_tainted(amount) and not earned:
            sev = "high" if "bounded" in flags(amount) or "checked" in flags(amount) else "critical"
            out.append(_finding("client-trusted-value", fname, s["line"],
                                f"{h.label} passes a client-supplied value as the {_amount_role(cat)} "
                                f"to {s['name']} — the client decides how much money it gets.", sev))
        elif cat == "remove_money" and is_tainted(amount) and "checked" not in flags(amount):
            if "bounded" in flags(amount) and _own_or_managed(s) and _moves_money(s, a.sinks, tainted):
                pass   # deposit / withdrawal / transfer: the player picks how much of their own money moves
            elif _purely_client(amount, tainted, s.get("defs")):
                out.append(_finding("client-trusted-value", fname, s["line"],
                                    f"{h.label} charges a client-supplied price via {s['name']} — the "
                                    "client decides what it pays (0 or negative).", "critical"))
            elif "bounded" not in flags(amount):
                out.append(_finding("client-trusted-value", fname, s["line"],
                                    f"{h.label} multiplies the price in {s['name']} by a client value "
                                    "with no bounds check (negative quantities refund money).", "high"))
        if cat in ("add_item", "give_weapon", "set_job"):
            if is_tainted(item) and "checked" not in flags(item):
                what = {"add_item": "item name", "give_weapon": "weapon", "set_job": "job"}[cat]
                out.append(_finding("client-trusted-value", fname, s["line"],
                                    f"{h.label} gives a client-chosen {what} via {s['name']} "
                                    "without checking it against a server-side list.", "critical"))
            if cat != "set_job" and is_tainted(amount) and "bounded" not in flags(amount):
                out.append(_finding("client-trusted-value", fname, s["line"],
                                    f"{h.label} uses a client-supplied {_amount_role(cat)} in "
                                    f"{s['name']} with no bounds check.", "high"))
            if cat == "set_job" and is_tainted(amount) and not flags(amount):
                out.append(_finding("client-trusted-value", fname, s["line"],
                                    f"{h.label} sets a client-chosen job grade via {s['name']}.", "critical"))
        if cat == "remove_item":
            if is_tainted(amount) and "positive" not in flags(amount):
                if qb_inventory and s["name"] == "RemoveItem" and s.get("resource") != "ox_inventory":
                    # qb-inventory's RemoveItem subtracts whatever it is given:
                    # a count of -5 passes its "enough items" check, adds five
                    out.append(_finding("client-trusted-value", fname, s["line"],
                                        f"{h.label} removes a client-supplied count via {s['name']} "
                                        "without requiring it to be at least 1 — a negative count adds "
                                        "items (qb-inventory) instead of removing them.", "high"))
                else:
                    # ESX raises and ox_inventory refuses on a count below 1
                    out.append(_finding("client-trusted-value", fname, s["line"],
                                        f"{h.label} removes a client-supplied count via {s['name']} with "
                                        "no lower bound (zero or negative counts error out).", "medium"))

        if s["target_origin"] == "client" and cat in _PRIVILEGED and not _paid_grant(s):
            out.append(_finding("net-event-client-chosen-player", fname, s["line"],
                                f"{h.label} calls {s['name']} on a player picked by a client-supplied id, "
                                "and never checks the caller's permission.", "critical"))

    # an action on a player the client named, with nothing asked of the caller
    if h.kind in ("net", "callback"):
        for act in a.player_actions:
            if any(at is not None for at in act["guards"].values()):
                continue
            if any(s["category"] in _CHARGES and s["order"] <= act["order"] for s in a.sinks):
                continue   # the caller paid for it (a medkit used up before the revive)
            out.append(_finding("player-action-without-caller-check", fname, act["line"],
                                f"{h.label} {act['what']} a player picked by a client-supplied id and never "
                                "checks the caller first: no job, grade or permission, no distance between "
                                "the two players, no state the server holds. Any player can fire it at "
                                "anyone, from anywhere."))
            break

    # job management: a job check alone is not a rank check
    if h.kind in ("net", "callback") and not admin_command:
        for s in a.sinks:
            g = s["guards"]
            if s["category"] != "set_job" or s["target_origin"] == "source":
                continue
            if g["permission"] is not None or g["rank"] is not None:
                continue
            if g["role"] is None and s["target_origin"] == "client":
                continue   # net-event-client-chosen-player already says there is no check at all
            out.append(_finding("job-management-without-rank-check", fname, s["line"],
                                f"{h.label} changes another player's job via {s['name']} after checking "
                                "only the caller's job — never that the caller is the boss or holds a "
                                "higher grade than the target, so any member can fire or promote the "
                                "chief or raise a colleague above themselves.", "high"))
            break

    if a.sinks and not any(s["target_origin"] == "source" for s in a.sinks) and h.kind != "command":
        privileged = [s for s in a.sinks if s["category"] in _PRIVILEGED]
        if privileged and not a.uses_source and not (a.source_aliases - {"source"}) \
                and all(s["target_origin"] != "client" for s in privileged):
            s = privileged[0]
            out.append(_finding("net-event-client-chosen-player", fname, s["line"],
                                f"{h.label} calls {s['name']} without ever resolving the calling "
                                "player from `source`.", "high"))

    # reward gating
    grants = [s for s in a.sinks if s["category"] in _GRANTS and s["target_origin"] != "client"]
    charges = [s for s in a.sinks if s["category"] in _CHARGES]
    if grants and h.kind in ("net", "callback", "command"):
        first = grants[0]
        g = first["guards"]
        exchange = any(c["order"] < first["order"] for c in charges) or g["item"] is not None
        gated_by_permission = g["permission"] is not None or admin_command
        if not exchange and not gated_by_permission:
            has_distance = g["distance"] is not None
            has_state = g["state"] is not None
            if not has_distance and not has_state:
                out.append(_finding("reward-no-distance-or-cooldown", fname, first["line"],
                                    f"{h.label} gives a reward via {first['name']} with no server-side "
                                    "distance check and no cooldown/state check — it can be fired "
                                    "from anywhere, any number of times.", "high"))
            elif not has_state:
                out.append(_finding("reward-no-distance-or-cooldown", fname, first["line"],
                                    f"{h.label} checks distance but has no cooldown or job-state gate "
                                    f"before {first['name']} — standing at the spot and firing the "
                                    "event repeatedly farms the reward.", "medium"))
            elif not has_distance and location_bound:
                out.append(_finding("reward-no-distance-or-cooldown", fname, first["line"],
                                    f"{h.label} pays via {first['name']} without checking the player "
                                    "is at the job location server-side.", "medium"))

    # purchases on an account that can go negative, with no balance read
    for s in a.sinks:
        if s["category"] != "remove_money" or s["target_origin"] != "source" or s.get("money_read"):
            continue
        account = string_value(s["item"]) if s["item"] is not None else None
        if s["name"] == "RemoveMoney":
            negative = account == "bank"            # QBCore -5000, Qbox unlimited
        elif s["name"] in ("removeAccountMoney", "removeMoney"):
            negative = True                          # ESX never checks the balance
        else:
            negative = False
        if not negative:
            continue
        # Goods, money to a player (a transfer or a withdrawal to cash) or a
        # row; a bill or fine paid into a society account is debt by design.
        granted = any(o is not s and o["order"] >= s["order"] and (
            o["category"] in ("add_item", "give_weapon", "set_job")
            or (o["category"] == "add_money" and o.get("target_player")))
            for o in a.sinks) or any(w >= s["order"] for w in a.db_writes)
        if granted:
            where = f"'{account}'" if account else "the account"
            out.append(_finding("purchase-without-balance-check", fname, s["line"],
                                f"{h.label} charges {where} via {s['name']} and then grants something, "
                                "without reading the player's balance first — that account can go "
                                "negative, so a broke player still gets it.", "high"))

    # ExecuteCommand / load / SaveResourceFile with client data
    for call, kinds in a.execute_commands:
        if "client" in kinds:
            out.append(_finding("exec-command-injection", fname, call.line,
                                f"{h.label} builds an ExecuteCommand string from client input.", "critical"))
        elif "name" in kinds:
            out.append(_finding("exec-command-injection", fname, call.line,
                                f"{h.label} puts a player name (GetPlayerName) into ExecuteCommand.", "high"))
    for call, client in a.loads:
        if client:
            out.append(_finding("dynamic-code-load", fname, call.line,
                                f"{h.label} compiles client-supplied code with {final_name(call)}.", "critical"))
    for call, client in a.saves:
        if client:
            out.append(_finding("save-resource-file-outside", fname, call.line,
                                f"{h.label} lets the client choose the resource or path of "
                                "SaveResourceFile.", "critical"))

    # source after a yield
    if a.source_after_yield:
        out.append(_finding("source-after-yield", fname, a.source_after_yield[0],
                            f"{h.label} reads `source` after a yield or inside a callback "
                            "(capture `local src = source` first)."))

    # commands without a permission check
    if h.kind == "command":
        if not admin_command and a.guards["permission"] is None and a.guards["role"] is None:
            risky = [s for s in a.sinks if s["category"] in _PRIVILEGED and not _paid_grant(s) and (
                s["target_origin"] == "client"
                or s["category"] in ("set_job", "give_weapon", "set_money")
                or (s["category"] in _GRANTS and (is_tainted_any(s.get("analysis") or a, s["amount"])
                                                  or is_tainted_any(s.get("analysis") or a, s["item"]))))]
            if risky:
                s = risky[0]
                out.append(_finding("command-no-permission", fname, s["line"],
                                    f"command {h.label} calls {s['name']} with argument-controlled "
                                    "values or targets and no permission check — any player can run it."))
    return out


def _paid_grant(s: dict) -> bool:
    """Money or items the caller paid for in this handler (a transfer, a
    gift of their own stack): the client chose amounts the caller gave up."""
    if s["category"] not in ("add_money", "add_item"):
        return False
    tainted, paid, defs = s["tainted"], s.get("paid_for", set()), s.get("defs", {})
    if not _earned(s["amount"], tainted, paid, defs):
        return False
    item = s["item"]
    return s["category"] == "add_money" or item is None or not (names_in(item) & tainted) \
        or _earned(item, tainted, paid, defs)


def _own_or_managed(s: dict) -> bool:
    """The sink takes from the calling player, or from an account the caller
    passed a role/permission check for (a boss and the society account)."""
    g = s["guards"]
    return s["target_origin"] == "source" or g["role"] is not None or g["permission"] is not None


def _moves_money(s: dict, sinks: "list[dict]", tainted: "set[str]") -> bool:
    """The removal's client amount is credited again as money later in the same
    handler (a deposit, withdrawal, transfer to a player or a society account)
    and no goods are granted for it: the player chose how much of their own
    money to move, not the price of something."""
    names = names_in(s["amount"]) & tainted
    credited = False
    for o in sinks:
        if o is s or o["order"] < s["order"]:
            continue
        if o["category"] in ("add_item", "give_weapon", "set_job"):
            return False
        if o["category"] == "add_money" and names & names_in(o["amount"]):
            credited = True
    return credited


_COMPARISONS = ("==", "~=", "<", ">", "<=", ">=")

_BOSS_WORD = re.compile(r"(?:^|[^a-z])(?:is_?boss|boss)(?:$|[^a-z])", re.I)
_GRADE_WORD = re.compile(r"grade|rank", re.I)
# A grade compared with a configured minimum is a role gate, not a rank check.
_GRADE_CONSTANT = re.compile(r"config|min|max|required|needed|allowed", re.I)


def _node_words(e: Node) -> "list[str]":
    """Every identifier, field name and string literal under e."""
    out: "list[str]" = []
    for n in walk(e):
        if n.kind == "Function":
            continue
        if n.kind == "Name":
            out.append(n.name)
        elif n.kind == "Method":
            out.append(n.name)
        elif n.kind == "String" and isinstance(n.value, str):
            out.append(n.value)
        elif n.kind == "Index" and n.key is not None and n.key.kind == "String":
            out.append(n.key.value)
    return out


def _mentions_grade(e: Node) -> bool:
    words = _node_words(e)
    return any(_GRADE_WORD.search(w) for w in words) and not any(_GRADE_CONSTANT.search(w) for w in words)


def _rank_check(cond: Node) -> bool:
    """The condition reads a boss flag (job.isboss, grade_name == 'boss',
    IsGradeBoss) or compares one player's grade with another's — what
    authorises changing a colleague's job, where a job-name check alone
    lets any member fire or promote the chief."""
    for n in walk(cond):
        if n.kind == "Function":
            continue
        if n.kind in ("Name", "Method") and _BOSS_WORD.search(n.name):
            return True
        if n.kind == "String" and isinstance(n.value, str) and _BOSS_WORD.search(n.value):
            return True
        if n.kind == "Index" and n.key is not None and n.key.kind == "String" and _BOSS_WORD.search(n.key.value):
            return True
        if n.kind == "BinOp" and n.op in _COMPARISONS and _mentions_grade(n.left) and _mentions_grade(n.right):
            return True
    return False


def _is_predicate(e: Node) -> bool:
    """A boolean-shaped expression: a comparison, not/and/or over one, or a
    permission call — never a bare value a helper hands back."""
    while e.kind == "Paren":
        e = e.expr
    if e.kind == "BinOp":
        if e.op in _COMPARISONS:
            return True
        if e.op in ("and", "or"):
            return _is_predicate(e.left) or _is_predicate(e.right)
        return False
    if e.kind == "UnOp" and e.op == "not":
        return True
    return is_call(e) and final_name(e) in _PERMISSION_CALLS


def _chain_words(e: Node) -> str:
    """'xPlayer get Job name' for xPlayer.getJob().name — the words of an
    index/method chain dotted() cannot spell, camelCase split."""
    words = []
    while e is not None:
        if e.kind == "Index":
            if e.key is not None and e.key.kind == "String":
                words.append(e.key.value)
            e = e.obj
        elif e.kind == "Method":
            words.append(e.name)
            e = e.obj
        elif e.kind == "Call":
            e = e.func
        elif e.kind == "Paren":
            e = e.expr
        elif e.kind == "Name":
            words.append(e.name)
            break
        else:
            break
    return " ".join(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", w) for w in reversed(words))


def _small_number(e: Optional[Node]) -> bool:
    """A numeric literal 0 or 1 (or -0): what a lower-bound check compares to."""
    while e is not None and e.kind == "Paren":
        e = e.expr
    if e is None:
        return False
    if e.kind != "Number":
        return False
    try:
        return 0 <= float(str(e.value).replace("_", "")) <= 1
    except ValueError:
        return False


def _client_in(e: Optional[Node], tainted: "set[str]") -> bool:
    """Whether a value carries one of `tainted` (the taint_of rules: a table
    looked up BY a client key is server data, a comparison is a boolean)."""
    stack = [e] if e is not None else []
    while stack:
        n = stack.pop()
        if n.kind == "Name":
            if n.name in tainted:
                return True
            continue
        if n.kind == "Index":
            stack.append(n.obj)
            continue
        if n.kind == "BinOp" and n.op in _COMPARISONS:
            continue
        if n.kind == "Function" or (is_call(n) and final_name(n) == "type"):
            continue
        stack.extend(lua_ast.iter_children(n))
    return False


def _returns_server_data(fn: Node) -> bool:
    """A local helper whose every return value is server data even when its
    arguments are client data: getPrice(item) returning Config.Items[item].price.
    Its result is a lookup, like an index into a config table."""
    tainted = set(fn.params)
    returns = []
    for n in walk(fn.body, skip_functions=True):
        if n.kind == "Local":
            for name, v in zip(n.names, n.values):
                if _client_in(v, tainted):
                    tainted.add(name)
        elif n.kind == "Assign":
            for t, v in zip(n.targets, n.values):
                if t.kind == "Name" and _client_in(v, tainted):
                    tainted.add(t.name)
        elif n.kind == "CompoundAssign":
            if n.target.kind == "Name" and _client_in(n.value, tainted):
                tainted.add(n.target.name)
        elif n.kind == "Forin" and any(_client_in(x, tainted) for x in n.exprs):
            tainted.update(n.names)
        elif n.kind == "Fornum" and any(_client_in(x, tainted) for x in (n.start, n.stop, n.step)):
            return False   # `for i = 1, n do t = t + 100 end`: the client sets the count
        elif n.kind in ("While", "Repeat") and _client_in(n.cond, tainted):
            return False   # a loop the client controls can build any value
        elif n.kind == "Return":
            returns.append(n)
    return bool(returns) and not any(_client_in(v, tainted) for r in returns for v in r.values)


def _is_db_read(n: Node) -> bool:
    """MySQL.single.await(query, {id}) / exports.oxmysql:scalar(...): the row is
    server data looked up by its parameters. A query string built from client
    data is the sql-string-concat rule's business, not taint."""
    if not is_call(n):
        return False
    name = call_name(n) or ""
    if name.startswith("MySQL.") and not name.startswith(("MySQL.update", "MySQL.insert", "MySQL.Async.execute",
                                                          "MySQL.Sync.execute", "MySQL.transaction")):
        return not n.args or not _dynamic_query(n.args[0])
    return _export_resource(n) in ("oxmysql", "ghmattimysql") and final_name(n) in (
        "single", "scalar", "query", "fetch", "single_async", "scalar_async", "query_async")


_DB_WRITE_SQL = re.compile(r"^\s*(?:UPDATE|DELETE|INSERT)\b", re.I)


def _is_db_write(n: Optional[Node]) -> bool:
    """A parameterised UPDATE/DELETE/INSERT whose result (affected rows, insert
    id) the handler then tests: `DELETE ... WHERE plate = ? AND citizenid = ?`
    succeeding once is a server-side claim, like a busy flag."""
    if n is None or not is_call(n):
        return False
    name = call_name(n) or ""
    if not (name.startswith("MySQL.") or _export_resource(n) == "oxmysql") or not n.args:
        return False
    q = n.args[0]
    return q.kind == "String" and bool(_DB_WRITE_SQL.match(q.value))


_DB_OWNER_UPDATE = re.compile(   # the SET clause only: `WHERE citizenid = ?` changes no owner
    r"^\s*UPDATE\b[^;]*?\bSET\b(?:(?!\bWHERE\b)[^;])*?\b(?:owner|citizenid|identifier|license)\s*=", re.I)
_DB_INSERT = re.compile(r"^\s*INSERT\s+(?:IGNORE\s+)?INTO\s+`?(\w+)`?\s*\(([^)]*)\)", re.I)
_DB_LOG_TABLE = re.compile(r"log|history|statement|transaction|audit|record|stat", re.I)
_DB_OWNER_COLUMN = re.compile(r"\b(?:owner|citizenid|identifier|license)\b", re.I)


def _is_db_grant(n: Optional[Node]) -> bool:
    """A database write that hands the player something: a row they own (a
    bought vehicle, a property, a license) or an ownership change — never a
    row in a log or history table."""
    if not _is_db_write(n):
        return False
    q = n.args[0].value
    if _DB_OWNER_UPDATE.match(q):
        return True
    m = _DB_INSERT.match(q)
    return bool(m) and not _DB_LOG_TABLE.search(m.group(1)) and bool(_DB_OWNER_COLUMN.search(m.group(2)))


def _is_db_claim(n: Optional[Node]) -> bool:
    """A write that succeeds once and then fails, so testing its result is a
    server-side state gate: a DELETE, or an UPDATE whose WHERE carries more
    than a key (`... WHERE id = ? AND claimed = 0`). An INSERT into a log, or
    an UPDATE keyed only by the player, succeeds every time."""
    if not _is_db_write(n):
        return False
    q = n.args[0].value
    if re.match(r"^\s*DELETE\b[^;]*\bWHERE\b", q, re.I):
        return True
    m = re.match(r"^\s*UPDATE\b[^;]*?\bWHERE\b(.*)$", q, re.I | re.S)
    return bool(m) and bool(re.search(r"\bAND\b|\bIS\s+NULL\b", m.group(1), re.I))


def _dynamic_query(e: Optional[Node]) -> bool:
    """A query string that is not a plain literal (concatenation, format...)."""
    return e is not None and e.kind != "String"


def _lookup_param(e: Optional[Node], params: "list[str]") -> Optional[int]:
    """Index of the parameter a player-lookup call is made with:
    QBCore.Functions.GetPlayer(src) / GetPlayerFromId(tonumber(id))."""
    if e is None or not is_call(e) or final_name(e) not in _PLAYER_LOOKUPS or not e.args:
        return None
    a = e.args[0]
    if a.kind == "Call" and final_name(a) == "tonumber" and a.args:
        a = a.args[0]
    return params.index(a.name) if a.kind == "Name" and a.name in params else None


def _player_helper_param(fn: Node) -> Optional[int]:
    """For a local helper that returns a framework player looked up by one of
    its parameters (`local function getPlayer(src) return QBCore.Functions.
    GetPlayer(src) end`, or via a local, with nil early returns), that
    parameter's index — the player is whoever that argument names."""
    params = list(fn.params)
    locals_: "dict[str, int]" = {}
    found: "set[int]" = set()
    for n in walk(fn.body, skip_functions=True):
        if n.kind == "Local":
            for name, v in zip(n.names, n.values):
                idx = _lookup_param(v, params)
                if idx is not None:
                    locals_[name] = idx
        elif n.kind == "Return":
            if not n.values or n.values[0].kind in ("Nil", "False"):
                continue
            v = n.values[0]
            idx = locals_.get(v.name) if v.kind == "Name" else _lookup_param(v, params)
            if idx is None:
                return None
            found.add(idx)
    return found.pop() if len(found) == 1 else None


def _purely_client(e: Node, tainted: "set[str]", defs: "Optional[dict[str, Node]]" = None,
                   depth: int = 0) -> bool:
    """True when every value in `e` is client data or a literal — no server
    price/config takes part (`price`, `price * 1`), unlike `entry.price * count`.
    A local is judged by its last assignment (`local total = entry.price *
    count`, as _earned follows them): a tainted local only says that some
    client value went into it. In an assignment a call's own name is not data
    (`tonumber(price)` is the client's price), only its arguments are."""
    for n in walk(e):
        if n.kind == "Name" and n.name not in tainted:
            return False
        if n.kind == "Name" and defs and depth < 3 and n.name in defs \
                and not _purely_client_value(defs[n.name], tainted, defs, depth + 1):
            return False
        if n.kind == "Index" and not (names_in(n.obj) & tainted):
            return False
    return True


def _purely_client_value(e: Node, tainted: "set[str]", defs: "dict[str, Node]", depth: int) -> bool:
    """_purely_client for a local's assigned value, where a call's callee
    (`tonumber`, `math.floor`, `exports.qbx_core:GetPlayer`) is skipped and only
    what is passed to it counts."""
    if e.kind in ("Call", "Method"):
        return all(_purely_client_value(a, tainted, defs, depth) for a in e.args)
    if e.kind in ("BinOp", "UnOp", "Paren"):
        return all(_purely_client_value(c, tainted, defs, depth) for c in lua_ast.iter_children(e))
    return _purely_client(e, tainted, defs, depth)


_REMOVAL_CATEGORIES = ("remove_item", "remove_money")


def _performs_removal(fn: Node) -> bool:
    """A local helper whose body takes items or money from a player."""
    return any(is_call(c) and (sink_info(c) or {}).get("category") in _REMOVAL_CATEGORIES
               for c in walk(fn.body))


def _earned(e: Optional[Node], tainted: "set[str]", paid_for: "set[str]", defs: "dict[str, Node]",
            depth: int = 0) -> bool:
    """True when every client value in `e` is a quantity the player was first
    charged for (see _Analysis.paid_for), following locals through their last
    assignment (`total = price * amount`): a sale or a refund."""
    if e is None:
        return False
    names = names_in(e) & tainted
    if not names:
        return False
    for name in names:
        if name in paid_for:
            continue
        d = defs.get(name)
        if d is None or depth >= 3 or not _earned(d, tainted, paid_for, defs, depth + 1):
            return False
    return True


def is_tainted_any(a: _Analysis, node: Optional[Node]) -> bool:
    return node is not None and "client" in a.taint_of(node)


def _file_level_findings(f: LuaFile, files: "list[LuaFile]", manifest: Optional[Manifest],
                         resource_name: Optional[str]) -> "list[dict]":
    out: "list[dict]" = []
    if f.ast is None:
        return out
    uses_ox_lib = manifest is not None and manifest.imports_resource("ox_lib")
    resource_vars = set()
    for n in walk(f.ast):
        if n.kind == "Local":
            for name, value in zip(n.names, n.values):
                if is_call(value) and final_name(value) == "GetCurrentResourceName":
                    resource_vars.add(name)
    sql_bound: "dict[str, Node]" = {}
    consts = _server_constants(f.ast)
    for n in walk(f.ast):
        if n.kind == "Local":
            for name, value in zip(n.names, n.values):
                sql_bound[name] = value
        if n.kind == "Index":
            d = dotted(n) or ""
            root = d.split(".", 1)[0] if d else ""
            member = d.split(".")[1] if d.count(".") >= 1 else ""
            if root == "os" and member in ("execute", "exit"):
                out.append(_finding("sandbox-restricted-library", f.name, n.line,
                                    f"os.{member} is blocked by the FXServer sandbox (and a backdoor signature).",
                                    "high"))
            elif root == "os" and member in ("remove", "rename", "tmpname", "getenv"):
                out.append(_finding("sandbox-restricted-library", f.name, n.line,
                                    f"os.{member} is restricted by the FXServer sandbox.", "medium"))
            elif root == "io" and member in ("popen", "tmpfile"):
                out.append(_finding("sandbox-restricted-library", f.name, n.line,
                                    f"io.{member} is blocked by the FXServer sandbox.", "high"))
            elif root == "io" and member:
                out.append(_finding("sandbox-restricted-library", f.name, n.line,
                                    f"io.{member} — use LoadResourceFile/SaveResourceFile for the "
                                    "resource's own files.", "medium"))
            elif root == "package" and member == "loadlib":
                out.append(_finding("sandbox-restricted-library", f.name, n.line,
                                    "package.loadlib loads native code — never in a FiveM resource.", "high"))
            elif root == "package" and member:
                out.append(_finding("sandbox-restricted-library", f.name, n.line,
                                    f"package.{member} is not available to FiveM resources.", "medium"))
            elif root == "debug" and member in ("sethook", "setupvalue", "setlocal", "setmetatable",
                                                 "getregistry", "upvaluejoin", "setuservalue"):
                out.append(_finding("sandbox-restricted-library", f.name, n.line,
                                    f"debug.{member} tampers with the Lua VM — typical of backdoors.", "high"))
        elif n.kind == "Call":
            fname = final_name(n) or ""
            cname = call_name(n) or ""
            if cname == "require" and not uses_ox_lib:
                out.append(_finding("sandbox-restricted-library", f.name, n.line,
                                    "require() needs a module loader (ox_lib's lib.require); plain "
                                    "FiveM Lua has none.", "low"))
            if cname in ("load", "loadstring", "dofile", "loadfile") and n.args \
                    and n.args[0].kind != "String":
                sev = "critical" if f.server_side else "high"
                out.append(_finding("dynamic-code-load", f.name, n.line,
                                    f"{cname}() compiles code that is not a constant string — remove it.",
                                    sev))
            if fname == "SaveResourceFile" and n.args:
                res = n.args[0]
                own = (is_call(res) and final_name(res) == "GetCurrentResourceName") or \
                      (res.kind == "Name" and res.name in resource_vars) or \
                      (res.kind == "String" and resource_name is not None and res.value == resource_name)
                if not own:
                    out.append(_finding("save-resource-file-outside", f.name, n.line,
                                        "SaveResourceFile writes into a resource other than "
                                        "GetCurrentResourceName().", "high"))
                if len(n.args) > 1 and n.args[1].kind == "String":
                    path = n.args[1].value
                    if ".." in path or path.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", path):
                        out.append(_finding("save-resource-file-outside", f.name, n.line,
                                            f"SaveResourceFile path '{path}' leaves the resource folder.",
                                            "high"))
        if n.kind in ("Call", "Method") and _is_sql_call(n) and n.args:
            query = n.args[0]
            if query.kind == "Name" and query.name in sql_bound:
                query = sql_bound[query.name]
            if _dynamic_string(query, consts):
                out.append(_finding("sql-string-concat", f.name, n.line,
                                    f"{call_name(n)} builds its query by concatenation — use ? placeholders.",
                                    "high"))
    return out


_SQL_CALL = re.compile(r"^(?:MySQL\.|exports\.(?:oxmysql|ghmattimysql|mysql-async)[.:])")


def _is_sql_call(n: Node) -> bool:
    cname = call_name(n) or ""
    if not _SQL_CALL.search(cname):
        return False
    return (final_name(n) or "") not in ("ready", "Ready")


# Builtins whose result is made of their arguments alone.
_PURE_CALLS = {"type", "tostring", "tonumber", "string.format", "string.lower", "string.upper",
               "string.match", "string.gsub", "string.sub"}


def _static_part(e: Optional[Node], consts: "frozenset[str]" = frozenset()) -> bool:
    """Literals, server configuration (Config.Table) and what is computed from
    them alone — `Config.Table or 'stashes'`, a configured column name checked
    with :match and defaulted, a file constant holding one (_server_constants).
    A configured table or column name cannot be a ? placeholder, and the
    server owns it."""
    stack = [e]
    while stack:
        e = stack.pop()
        if e is None:
            return False
        while e.kind == "Paren":
            e = e.expr
        k = e.kind
        if k in ("String", "Number", "Hash", "True", "False", "Nil"):
            continue
        if k == "Name":
            if e.name not in consts:
                return False
        elif k == "Index":
            if base_name(e) != "Config":
                return False
        elif k == "BinOp":
            stack.extend([e.left, e.right])
        elif k == "UnOp":
            stack.append(e.operand)
        elif k == "Method":
            stack.append(e.obj)
            stack.extend(e.args)
        elif k == "Call" and call_name(e) in _PURE_CALLS:
            stack.extend(e.args)
        else:
            return False
    return True


def _server_constants(ast: Node) -> "frozenset[str]":
    """Names every binding of which, anywhere in the file, is a `local` holding
    a _static_part value. A parameter, loop variable, function or assignment
    of the same name keeps it out — client data could reach it there."""
    values: "dict[str, list[Optional[Node]]]" = {}
    for n in walk(ast):
        k = n.kind
        if k == "Local":
            for i, name in enumerate(n.names):
                value = None if n.unpack or i >= len(n.values) else n.values[i]
                values.setdefault(name, []).append(value)
        bound = []
        if k == "Assign":
            bound = [t.name for t in n.targets if t.kind == "Name"]
        elif k == "CompoundAssign" and n.target.kind == "Name":
            bound = [n.target.name]
        elif k == "Function":
            bound = list(n.params)
        elif k == "Fornum":
            bound = [n.var]
        elif k == "Forin":
            bound = list(n.names)
        elif k == "LocalFunction":
            bound = [n.name]
        elif k == "FunctionDecl" and n.target.kind == "Name":
            bound = [n.target.name]
        for name in bound:
            values.setdefault(name, []).append(None)
    consts: "set[str]" = set()
    grew = True
    while grew:
        grew = False
        for name, bindings in values.items():
            if name not in consts and all(_static_part(v, frozenset(consts)) for v in bindings):
                consts.add(name)
                grew = True
    return frozenset(consts)


def _dynamic_string(e: Optional[Node], consts: "frozenset[str]" = frozenset()) -> bool:
    """A string expression assembled from parts that are not _static_part."""
    if e is None:
        return False
    while e.kind == "Paren":
        e = e.expr
    if e.kind == "BinOp" and e.op == "..":
        parts = []
        stack = [e]
        while stack:
            x = stack.pop()
            while x.kind == "Paren":
                x = x.expr
            if x.kind == "BinOp" and x.op == "..":
                stack.extend([x.left, x.right])
            else:
                parts.append(x)
        return not all(_static_part(p, consts) for p in parts)
    if is_call(e) and final_name(e) == "format":
        if e.kind == "Method":   # ('...'):format(x)
            return not all(_static_part(arg, consts) for arg in e.args)
        return not all(_static_part(arg, consts) for arg in e.args[1:])
    return False


def _sql_tainted_findings(a: _Analysis) -> "list[dict]":
    out = []
    bound: "dict[str, Node]" = {}
    for n in walk(a.h.func.body):
        if n.kind == "Local":
            for name, value in zip(n.names, n.values):
                bound[name] = value
        if is_call(n) and _is_sql_call(n) and n.args:
            q = n.args[0]
            if q.kind == "Name" and q.name in bound:
                q = bound[q.name]
            if _dynamic_string(q) and "client" in a.taint_of(q):
                out.append(_finding("sql-string-concat", a.h.file.name, n.line,
                                    f"{a.h.label} splices client input into an SQL string — "
                                    "SQL injection.", "critical"))
    return out


# ─── text rules: manifest, NUI, webhooks, framework ─────────────────────────

# Where a page takes typed text: an <input> that is not a checkbox, button or
# other non-text type, a <textarea>, a contenteditable element, or one a
# script creates. Until 2026-11-18 this was one expression,
#
#   <input\b(?![^>]*\btype\s*=\s*['"]?(?:checkbox|…)\b)[^>]*>|<textarea\b|…
#
# which read every <input that never closes to the end of the file, twice:
# 8,000 lines of `<input type='text` took 8 s and a megabyte of them minutes,
# on the public Script Checker and on every paid build's verification.
# text_input_offset finds what it found, reading the file once.
_TEXT_ENTRY_RE = re.compile(
    r"<input\b|<textarea\b|contenteditable\s*=\s*['\"]?(?:true|plaintext-only)|"
    r"createElement\(\s*['\"](?:input|textarea)['\"]\s*\)",
    re.I,
)
_NON_TEXT_TYPE_RE = re.compile(
    r"\btype\s*=\s*['\"]?(?:checkbox|radio|range|button|submit|reset|hidden|color|file|image)\b", re.I)


def text_input_offset(content: str) -> Optional[int]:
    """Where the first text field of a page starts, or None."""
    tag_end = -1          # the '>' that closes the <input tags being looked at
    last_type = -1        # where the last non-text type= before it starts
    unclosed = False      # no '>' from here on: no later <input is a tag
    for m in _TEXT_ENTRY_RE.finditer(content):
        if m.end() - m.start() != 6 or content[m.start() + 1:m.end()].lower() != "input":
            return m.start()
        if unclosed:
            continue
        if m.end() > tag_end:
            tag_end = content.find(">", m.end())
            if tag_end == -1:
                unclosed = True
                continue
            last_type = -1
            for t in _NON_TEXT_TYPE_RE.finditer(content, m.end(), tag_end):
                last_type = t.start()
        if last_type < m.end():
            return m.start()
    return None


_WEBHOOK_RE = re.compile(r"https?://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+", re.I)
# innerHTML/outerHTML, insertAdjacentHTML, document.write, and jQuery's HTML-
# parsing methods. DOM Element.append/prepend take text, not HTML, so they only
# count on a jQuery receiver: $(...).append(...) / $list.append(...).
_HTML_SINK_RE = re.compile(
    r"\.(?:innerHTML|outerHTML)\s*\+?=\s*"
    r"|insertAdjacentHTML\s*\(\s*[^,]+,\s*"
    r"|document\.write(?:ln)?\s*\(\s*"
    r"|(?:\$|jQuery)\([^()]*\)\s*\.(?:html|append|prepend|before|after|replaceWith)\s*\(\s*"
    r"|\$[\w$]+\s*\.(?:html|append|prepend|before|after|replaceWith)\s*\(\s*"
)
_ESCAPE_CALL_RE = re.compile(
    r"^(?:esc|escape|escapeHtml|escapeHTML|htmlEscape|encodeHTML|sanitize|sanitizeHtml|"
    r"DOMPurify\.sanitize|_\.escape|encodeURIComponent)\s*\(.*\)$", re.S)
_NUMERIC_PART_RE = re.compile(
    r"^(?:[ijkn]|idx|index|\d+(?:\.\d+)?|[\w.$]+\.length|"
    r"(?:Number|parseInt|parseFloat|Math\.\w+)\s*\(.*\)|.+\.(?:toFixed|toLocaleString)\s*\(.*\))$", re.S)


def _js_expression(src: str, start: int) -> str:
    """The JS expression starting at `start`: up to a top-level ';', newline or
    unmatched closing bracket, with strings and template literals (including
    multi-line ones and ${...} nesting) skipped as units."""
    depth = 0
    i = start
    n = len(src)
    stack: "list[str]" = []   # open template literals / ${ } frames
    while i < n:
        c = src[i]
        if stack and stack[-1] == "`":
            if c == "\\":
                i += 2
                continue
            if c == "`":
                stack.pop()
            elif src.startswith("${", i):
                stack.append("${")
                i += 2
                continue
            i += 1
            continue
        if c in "'\"":
            j = i + 1
            while j < n and src[j] != c and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            i = j + 1
            continue
        if c == "`":
            stack.append("`")
        elif c == "}" and stack and stack[-1] == "${":
            stack.pop()
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            if depth == 0:
                break
            depth -= 1
        elif c in ";\n" and depth == 0 and not stack:
            break
        i += 1
    return src[start:i]


def _template_spans(expr: str) -> "list[tuple[int, int]]":
    """(start, end) of each top-level template literal in `expr`."""
    spans = []
    i, n = 0, len(expr)
    while i < n:
        c = expr[i]
        if c in "'\"":
            j = i + 1
            while j < n and expr[j] != c:
                j += 2 if expr[j] == "\\" else 1
            i = j + 1
            continue
        if c == "`":
            j = i + 1
            depth = 0
            while j < n:
                if expr[j] == "\\":
                    j += 2
                    continue
                if depth == 0 and expr[j] == "`":
                    break
                if expr.startswith("${", j):
                    depth += 1
                    j += 2
                    continue
                if depth and expr[j] == "}":
                    depth -= 1
                elif depth and expr[j] == "`":   # nested template inside ${ }
                    k = j + 1
                    while k < n and expr[k] != "`":
                        k += 2 if expr[k] == "\\" else 1
                    j = k
                j += 1
            spans.append((i, min(j + 1, n)))
            i = j + 1
            continue
        i += 1
    return spans


def _interpolations(template: str) -> "list[str]":
    """The ${...} expressions of one template literal (outer level only)."""
    parts = []
    i, n = 1, len(template) - 1
    while i < n:
        if template[i] == "\\":
            i += 2
            continue
        if template.startswith("${", i):
            depth, k = 1, i + 2
            while k < len(template) and depth:
                ch = template[k]
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                elif ch in "'\"`":
                    q, m = ch, k + 1
                    while m < len(template) and template[m] != q:
                        m += 2 if template[m] == "\\" else 1
                    k = m
                k += 1
            parts.append(template[i + 2:k - 1])
            i = k
            continue
        i += 1
    return parts


def _mask_literals(expr: str) -> str:
    """Replace every string/template literal with "" so operators can be read."""
    out, i, n = [], 0, len(expr)
    spans = dict(_template_spans(expr))
    while i < n:
        if i in spans:
            out.append('""')
            i = spans[i]
            continue
        c = expr[i]
        if c in "'\"":
            j = i + 1
            while j < n and expr[j] != c:
                j += 2 if expr[j] == "\\" else 1
            out.append('""')
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _split_top(expr: str, sep: str) -> "list[str]":
    """Split a literal-masked expression on `sep` outside brackets."""
    parts, depth, cur = [], 0, []
    for c in expr:
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
            continue
        cur.append(c)
    parts.append("".join(cur))
    return parts


def _safe_part(part: str) -> bool:
    """Whether an interpolated/concatenated value is safe to render as HTML:
    escaped, numeric, a literal, a literal-only helper call, a ternary of safe
    branches, or a template whose own interpolations are all safe."""
    p = part.strip()
    while _wrapped_in_parens(p):
        p = p[1:-1].strip()
    if not p:
        return True
    if _ESCAPE_CALL_RE.match(p) or _NUMERIC_PART_RE.match(p):
        return True
    if re.fullmatch(r"'[^']*'|\"[^\"]*\"", p):
        return True
    masked = _mask_literals(p)
    # cond ? a : b — the condition is never rendered, the branches are.
    q = _split_top(masked, "?")
    if len(q) == 2:
        branches = _split_top(q[1], ":")
        if len(branches) == 2:
            offset = len(q[0]) + 1
            a_end = offset + len(branches[0])
            # map masked offsets back is not needed when branches are literals
            raw_a, raw_b = _unmask_slices(p, masked, offset, a_end)
            return _safe_part(raw_a) and _safe_part(raw_b)
    m = re.fullmatch(r"[A-Za-z_$][\w$.]*\s*\((.*)\)", p, re.S)
    if m and re.fullmatch(r'\s*(?:"")?\s*', _mask_literals(m.group(1))):
        return True   # helper called with a literal only: emptyMsg('No rows')
    spans = _template_spans(p)
    if spans and spans[0] == (0, len(p)):
        return all(_safe_part(x) for x in _interpolations(p))
    operands = _raw_operands(p, masked) if "+" in masked else []
    if len(operands) > 1:
        return all(_safe_part(x) for x in operands)
    return False


def _wrapped_in_parens(p: str) -> bool:
    """'(a + b)' yes; '(a) + (b)' no."""
    if not (p.startswith("(") and p.endswith(")")):
        return False
    masked = _mask_literals(p)
    depth = 0
    for i, c in enumerate(masked):
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0 and i != len(masked) - 1:
                return False
    return True


def _unmask_slices(raw: str, masked: str, a_start: int, a_end: int) -> "tuple[str, str]":
    """Raw text of the two ternary branches. Masking shrinks literals to "",
    so walk both strings in step to translate masked offsets."""
    mapping = _offset_map(raw, masked)
    return raw[mapping[a_start]:mapping[a_end]], raw[mapping[a_end + 1]:]


def _offset_map(raw: str, masked: str) -> "list[int]":
    """mapping[i] = index in raw of masked[i] (literals map to their start)."""
    out = []
    i, n = 0, len(raw)
    spans = dict(_template_spans(raw))
    while i < n:
        if i in spans:
            out.extend([i, i + 1])
            i = spans[i]
            continue
        c = raw[i]
        if c in "'\"":
            j = i + 1
            while j < n and raw[j] != c:
                j += 2 if raw[j] == "\\" else 1
            out.extend([i, i + 1])
            i = j + 1
            continue
        out.append(i)
        i += 1
    out.append(n)
    out.append(n)
    return out


def _raw_operands(raw: str, masked: str) -> "list[str]":
    mapping = _offset_map(raw, masked)
    ops, start = [], 0
    for piece in _split_top(masked, "+"):
        end = start + len(piece)
        ops.append(raw[mapping[start]:mapping[end]])
        start = end + 1
    return ops


def _dynamic_html(expr: str) -> bool:
    expr = expr.strip()
    if not re.search(r"['\"`]", expr):
        return False   # a DOM node or a plain variable, not markup being built
    for a, b in _template_spans(expr):
        if not all(_safe_part(x) for x in _interpolations(expr[a:b])):
            return True
    masked = _mask_literals(expr)
    if "=>" in masked or re.search(r"\bfunction\b", masked):
        # A callback body: only look for markup glued to a raw value.
        return bool(re.search(r'""\s*\+\s*(?!(?:esc|escape\w*|sanitize\w*|encode\w*|DOMPurify)\b)[A-Za-z_$]', masked)
                    or re.search(r'(?<![)\w$])[A-Za-z_$][\w$.]*\s*\+\s*""', masked))
    operands = _raw_operands(expr, masked) if "+" in masked else []
    if len(operands) > 1:
        return not all(_safe_part(x) for x in operands)
    return False


_JS_DECL_RE = re.compile(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*")


def _mark_safe_html_vars(src: str) -> str:
    """Variables assigned markup whose own interpolations are all safe
    (`const rows = items.map(x => `<b>${esc(x)}</b>`).join('')`) are safe to
    interpolate later; rewrite `${rows}` as `${esc(rows)}` so the HTML check
    reads them that way. Only the analysis copy changes."""
    safe = set()
    for m in _JS_DECL_RE.finditer(src):
        expr = _js_expression(src, m.end())
        if re.search(r"['\"`]", expr) and not _dynamic_html(expr):
            safe.add(m.group(1))
    for name in safe:
        src = re.sub(r"\$\{\s*" + re.escape(name) + r"\s*\}", "${esc(" + name + ")}", src)
    return src


def _strip_js_comments(src: str) -> str:
    src = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group()), src, flags=re.S)
    return re.sub(r"(?m)(^|[^:'\"\\])//[^\n]*", r"\1", src)


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def _nui_findings(files: "list[dict]", lua_files: "list[LuaFile]") -> "list[dict]":
    out: "list[dict]" = []
    web = [f for f in files if (f.get("name") or "").lower().endswith((".html", ".htm", ".js"))]
    inputs = []
    for f in web:
        content = f.get("content") or ""
        at = text_input_offset(content)
        if at is not None:
            inputs.append((f["name"], _line_of(content, at)))
    if inputs:
        focus_calls = []
        for lf in lua_files:
            if lf.ast is None or not lf.client_side:
                continue
            for n in walk(lf.ast):
                if n.kind == "Call" and final_name(n) == "SetNuiFocus" and n.args:
                    focus_calls.append(n)
        def kind(e):
            return e.kind if e is not None else "Nil"
        full = any(kind(c.args[0]) == "True" and (len(c.args) > 1 and kind(c.args[1]) == "True")
                   for c in focus_calls)
        dynamic = any(kind(c.args[0]) not in ("True", "False", "Nil")
                      or (len(c.args) > 1 and kind(c.args[1]) not in ("True", "False", "Nil"))
                      for c in focus_calls)
        keyboard = any(kind(c.args[0]) == "True" for c in focus_calls)
        name, line = inputs[0]
        if not full and not dynamic:
            if keyboard:
                out.append(_finding("nui-text-input-no-focus", name, line,
                                    "The NUI has a text field but focus is only ever SetNuiFocus(true, false) "
                                    "— no cursor to click into it.", "medium"))
            else:
                out.append(_finding("nui-text-input-no-focus", name, line,
                                    "The NUI has a text field but no client script calls "
                                    "SetNuiFocus(true, true) — typing goes to the game.", "high"))
    for f in files:
        if not (f.get("name") or "").lower().endswith(".js"):
            continue
        content = _mark_safe_html_vars(_strip_js_comments(f.get("content") or ""))
        for m in _HTML_SINK_RE.finditer(content):
            expr = _js_expression(content, m.end())
            if _dynamic_html(expr):
                out.append(_finding("nui-html-injection", f["name"], _line_of(content, m.start()),
                                    "Dynamic text is inserted as HTML — use textContent."))
    return out


def _webhook_findings(files: "list[dict]", roles: "dict[str, str]") -> "list[dict]":
    out = []
    for f in files:
        name = f.get("name") or ""
        content = f.get("content") or ""
        m = _WEBHOOK_RE.search(content)
        if not m:
            continue
        low = name.lower()
        role = roles.get(name, "shared" if low.endswith((".html", ".js", ".htm")) else None)
        if low.endswith((".html", ".js", ".htm")) or role in ("client", "shared"):
            out.append(_finding("webhook-exposed-to-client", name, _line_of(content, m.start()),
                                "A Discord webhook URL ships to every player's client.", "high"))
        else:
            out.append(_finding("webhook-exposed-to-client", name, _line_of(content, m.start()),
                                "Webhook URL hard-coded in server code — read it from a convar.", "low"))
    return out


_VALID_GAMES = {"gta5", "rdr3", "common"}

_FRAMEWORK_KEY = {"qbcore": "qbcore", "qb-core": "qbcore", "qb": "qbcore", "esx": "esx",
                  "qbox": "qbox", "qbx": "qbox", "qbx_core": "qbox", "standalone": "standalone"}


def _qb_inventory_semantics(framework: Optional[str], lua_files: "list[LuaFile]") -> bool:
    """Whether a RemoveItem here can be qb-inventory's, which adds items for a
    negative count. Qbox's player.Functions.RemoveItem wraps ox_inventory and
    ESX's removal raises, both refusing counts below 1."""
    fw = (framework or "").strip().lower()
    if fw:
        return fw == "qbcore"
    signals = _framework_signals(lua_files)
    return not (("qbox" in signals or "esx" in signals) and "qbcore" not in signals)


def _framework_signals(lua_files: "list[LuaFile]") -> "dict[str, int]":
    """First line each framework's API is used on (qbcore / esx / qbox)."""
    seen: "dict[str, int]" = {}
    for f in lua_files:
        if f.ast is None:
            continue
        for n in walk(f.ast):
            if n.kind == "Method":
                res = _export_resource(n)
                fw = {"qb-core": "qbcore", "es_extended": "esx", "qbx_core": "qbox"}.get(res or "")
                if fw:
                    seen.setdefault(fw, n.line)
            if n.kind == "Index" and n.obj.kind == "Name":
                fw = {"QBCore": "qbcore", "ESX": "esx", "QBX": "qbox"}.get(n.obj.name)
                if fw:
                    seen.setdefault(fw, n.line)
    return seen


def _assigned_globals(lua_files: "list[LuaFile]") -> "set[str]":
    """Names any file assigns as globals (`lib = …`, `_ENV.lib = …`): ox_lib
    defines `lib` itself, so inside it `lib` needs no @ox_lib/init.lua."""
    names: "set[str]" = set()
    for f in lua_files:
        if f.ast is None:
            continue
        for n in walk(f.ast):
            if n.kind != "Assign":
                continue
            for t in n.targets:
                if t.kind == "Name":
                    names.add(t.name)
                elif (t.kind == "Index" and t.obj.kind == "Name" and t.obj.name == "_ENV"
                      and t.key.kind == "String"):
                    names.add(t.key.value)
    return names


def own_names(manifest: Optional[Manifest], resource_name: Optional[str]) -> "frozenset[str]":
    """The names a resource's own exports are reached by: its folder name, its
    manifest `name` and what it `provide`s (es_extended's imports.lua calls
    exports['es_extended']; qbx_core provides 'qb-core')."""
    names = [resource_name] + ([manifest.name, *manifest.provides] if manifest else [])
    return frozenset(n.lower() for n in names if n)


def _manifest_findings(files: "list[dict]", lua_files: "list[LuaFile]", manifest: Optional[Manifest],
                       framework: Optional[str], own: "frozenset[str]" = frozenset()) -> "list[dict]":
    out: "list[dict]" = []
    if manifest is not None:
        for value, line in manifest.games:
            if value.lower() not in _VALID_GAMES:
                out.append(_finding("manifest-game-invalid", "fxmanifest.lua", line,
                                    f"game '{value}' is not a valid FiveM game name — use 'gta5'."))

    # wrong exports
    for f in lua_files:
        if f.ast is None:
            continue
        for n in walk(f.ast):
            if n.kind != "Method":
                continue
            res = _export_resource(n)
            if (res, n.name) in (("es_extended", "GetCoreObject"), ("qb-core", "getSharedObject"),
                                 ("qbx_core", "GetCoreObject"), ("es_extended", "GetPlayerFromId"),
                                 ("qb-core", "GetPlayerFromId")):
                out.append(_finding("framework-wrong-export", f.name, n.line,
                                    f"exports['{res}']:{n.name}() does not exist."))

    fw = _FRAMEWORK_KEY.get((framework or "").strip().lower())
    if fw:
        signals = _framework_signals(lua_files)
        bridge = any("GetResourceState" in f.content for f in lua_files)
        allowed = {"qbcore": {"qbcore"}, "esx": {"esx"}, "qbox": {"qbox", "qbcore"},
                   "standalone": set()}[fw]
        if not bridge:
            for other, line in sorted(signals.items(), key=lambda kv: kv[1]):
                if other not in allowed:
                    file = next((f.name for f in lua_files if f.ast is not None and
                                 other in _framework_signals([f])), None)
                    label = _FW_LABEL[fw]
                    article = "an" if label[:1] in ("A", "E", "I", "O", "U") else "a"   # an ESX resource
                    out.append(_finding("framework-wrong-export", file, line,
                                        f"{_FW_LABEL[other]} API used in {article} {label} resource."))

    # library globals without their import
    if manifest is not None:
        has_lib = manifest.has_import("@ox_lib/init.lua")
        # '@mysql-async/lib/MySQL.lua' defines the global too: mysql-async's
        # own file, or oxmysql's through its `provide 'mysql-async'`.
        has_mysql = any(imp.lower() in ("@oxmysql/lib/mysql.lua", "@mysql-async/lib/mysql.lua")
                        and role in ("server", "shared") for imp, role in manifest.imports)
        defined = _assigned_globals(lua_files)
        for f in lua_files:
            if f.ast is None:
                continue
            local_names = {name for n in walk(f.ast) if n.kind == "Local" for name in n.names}
            lib_line = mysql_line = None
            for n in walk(f.ast):
                if n.kind == "Index" and n.obj.kind == "Name":
                    if n.obj.name == "lib" and lib_line is None and "lib" not in local_names:
                        lib_line = n.line
                    if n.obj.name == "MySQL" and mysql_line is None and "MySQL" not in local_names \
                            and f.server_side:
                        mysql_line = n.line
            if lib_line and not has_lib and "lib" not in defined:
                out.append(_finding("manifest-missing-import", f.name, lib_line,
                                    "`lib` (ox_lib) is used but '@ox_lib/init.lua' is not loaded in the manifest."))
            if mysql_line and not has_mysql and "MySQL" not in defined:
                out.append(_finding("manifest-missing-import", f.name, mysql_line,
                                    "`MySQL` is used but '@oxmysql/lib/MySQL.lua' is not in server_scripts."))

        declared = {d.lower() for d in manifest.dependencies}
        builtin = {"chat", "spawnmanager", "mapmanager", "sessionmanager", "baseevents", "hardcap",
                   "rconlog", "monitor", "webpack", "yarn", "screenshot-basic"}
        optional = _runtime_checked_resources(lua_files)
        reported = set()
        for f in lua_files:
            if f.ast is None:
                continue
            for n in walk(f.ast):
                if n.kind != "Method":
                    continue
                res = _export_resource(n)
                if (not res or res.lower() in declared or res.lower() in builtin
                        or res.lower() in optional or res.lower() in own or res in reported):
                    continue
                if manifest.imports_resource(res):
                    continue
                reported.add(res)
                out.append(_finding("manifest-undeclared-dependency", f.name, n.line,
                                    f"exports['{res}'] is used but '{res}' is not in dependencies."))
    return out


def _runtime_checked_resources(lua_files: "list[LuaFile]") -> "set[str]":
    """Resources the code looks up with GetResourceState('name') first, directly
    or through a helper such as started('ox_target'): integrations it detects
    at runtime. Listing one in dependencies would stop the resource from
    starting without it (qb-gopostal hard-depended on an `interact` the server
    did not have), so its exports are not reported as undeclared."""
    names: "set[str]" = set()
    helpers: "set[str]" = set()
    for f in lua_files:
        if f.ast is None:
            continue
        for fname, func in _module_functions(f).items():
            params = set(func.params)
            if any(n.kind == "Call" and final_name(n) == "GetResourceState" and n.args
                   and n.args[0].kind == "Name" and n.args[0].name in params
                   for n in walk(func.body)):
                helpers.add(fname)
    for f in lua_files:
        if f.ast is None:
            continue
        for n in walk(f.ast):
            if n.kind == "Call" and n.args and final_name(n) in helpers | {"GetResourceState"}:
                name = string_value(n.args[0])
                if name:
                    names.add(name.lower())
    return names


_FW_LABEL = {"qbcore": "QBCore", "esx": "ESX", "qbox": "Qbox", "standalone": "Standalone"}


# ─── cross-resource function references ─────────────────────────────────────
# A value that crosses resources (an export's return value, an event callback's
# arguments) is packed with msgpack, and its functions come out as callable
# tables (funcrefs — citizen scheduler.lua: funcref_mt.__unpack). type() of
# such a member is 'table', never 'function'.

_FRAMEWORK_OBJECTS = ("ESX", "QBCore", "QBX")
_SHARED_OBJECT_EVENTS = ("esx:getSharedObject", "QBCore:GetObject")


def _remote_names(lua_files: "list[LuaFile]") -> "set[str]":
    """Names holding a value obtained from another resource.

    ESX / QBCore / QBX are remote unless the resource builds them itself (a
    table constructor or functions defined on them). Any other name is remote
    when every value it is bound to anywhere is remote or nil: an
    exports[...]:Fn() result, a member or call result of a remote value, the
    second result of pcall over one, or the shared-object event callback's
    parameter. Scoping is ignored: a name bound to anything else anywhere
    (including as a plain parameter) is not remote."""
    bound: "dict[str, list]" = {}       # name -> [("expr", node) | ("pcall", fn arg) | ("root",) | ("unknown",)]
    self_built: "set[str]" = set()

    def bind(name: str, desc: tuple) -> None:
        bound.setdefault(name, []).append(desc)

    def bind_list(names: "list[str]", values: "list[Node]") -> None:
        last = values[-1] if values else None
        for i, name in enumerate(names):
            if i < len(values):
                bind(name, ("expr", values[i]))
            elif last is not None and last.kind == "Call" and call_name(last) == "pcall" \
                    and i == len(values) and last.args:
                bind(name, ("pcall", last.args[0]))      # local ok, obj = pcall(fn)
            elif last is not None and is_call(last):
                bind(name, ("unknown",))                 # another call's extra results
            # else: no value at all — nil, neutral

    callback_params: "set[int]" = set()
    for f in lua_files:
        if f.ast is None:
            continue
        for n in walk(f.ast):
            k = n.kind
            if k == "Call" and call_name(n) == "TriggerEvent" and len(n.args) > 1 \
                    and string_value(n.args[0]) in _SHARED_OBJECT_EVENTS and n.args[1].kind == "Function" \
                    and n.args[1].params:
                bind(n.args[1].params[0], ("root",))
                callback_params.add(id(n.args[1]))
            elif k == "Local":
                bind_list(n.names, n.values)
            elif k == "Assign":
                names = [t.name if t.kind == "Name" else None for t in n.targets]
                for t, value in zip(n.targets, n.values):
                    if t.kind == "Index" and base_name(t) in _FRAMEWORK_OBJECTS and value.kind == "Function":
                        self_built.add(base_name(t))
                if all(names):
                    bind_list(names, n.values)
            elif k == "FunctionDecl" and n.target.kind == "Index" and base_name(n.target) in _FRAMEWORK_OBJECTS:
                self_built.add(base_name(n.target))
            elif k == "Function" and id(n) not in callback_params:
                for p in n.params:
                    bind(p, ("unknown",))
            elif k in ("Forin", "Fornum"):
                for name in (n.names if k == "Forin" else [n.var]):
                    bind(name, ("unknown",))

    def remote(e: Optional[Node], names: "set[str]") -> Optional[bool]:
        """True / False, or None for nil (neutral). Walks member / call
        chains and and/or chains without recursing per link."""
        through = False          # below a member / call: nil there is not neutral
        while True:
            while e is not None and e.kind == "Paren":
                e = e.expr
            if e is None or e.kind == "Nil":
                return False if through else None
            if e.kind == "Name":
                return e.name in names
            if e.kind == "Index":
                e, through = e.obj, True
            elif e.kind == "Method":
                if _export_resource(e) is not None:
                    return True
                e, through = e.obj, True
            elif e.kind == "Call":
                e, through = e.func, True
            elif e.kind == "BinOp" and e.op in ("and", "or"):
                sides = [remote(leaf, names) for leaf in _value_leaves(e)]
                result = False if any(x is False for x in sides) else True if any(sides) else None
                return bool(result) if through else result
            else:
                return False

    def desc_remote(desc: tuple, names: "set[str]") -> Optional[bool]:
        if desc[0] == "root":
            return True
        if desc[0] == "unknown":
            return False
        if desc[0] == "pcall":
            fn = desc[1]
            if fn.kind == "Function":
                results = [remote(r.values[0], names) for r in walk(fn.body, skip_functions=True)
                           if r.kind == "Return" and r.values]
                return bool(results) and all(r is not False for r in results) and any(results)
            return bool(remote(fn, names))
        return remote(desc[1], names)

    framework = {n for n in _FRAMEWORK_OBJECTS if n not in self_built}
    # Greatest fixpoint: drop names with any non-remote binding ...
    names = framework | set(bound)
    changed = True
    while changed:
        changed = False
        for name in list(names - framework):
            if any(desc_remote(d, names) is False for d in bound[name]):
                names.discard(name)
                changed = True
    # ... then keep only those grounded in a real remote value (no `a = b; b = a`).
    grounded = set(framework)
    changed = True
    while changed:
        changed = False
        for name in names - grounded:
            if any(desc_remote(d, grounded) for d in bound.get(name, ())):
                grounded.add(name)
                changed = True
    return grounded


_FUNCTION_STRING_RE = re.compile(r"""['"]function['"]""")


def _value_leaves(e: Node) -> "list[Node]":
    """The values an and/or expression can evaluate to (`a and b` -> b,
    `a or b` -> a, b), through parentheses, without recursing per term."""
    out, stack = [], [e]
    while stack:
        x = stack.pop()
        while x is not None and x.kind == "Paren":
            x = x.expr
        if x is None:
            continue
        if x.kind == "BinOp" and x.op in ("and", "or"):
            stack.append(x.right)
            if x.op == "or":
                stack.append(x.left)
            continue
        out.append(x)
    return out


def _single_locals(lua_files: "list[LuaFile]") -> "dict[str, Node]":
    """Names bound exactly once in the whole resource, by a `local x = <value>`
    (any other binding — a parameter, a loop variable, a second local or an
    assignment — makes the name ambiguous): name -> value."""
    count: "dict[str, int]" = {}
    value: "dict[str, Node]" = {}

    def bind(name: str, v: Optional[Node] = None) -> None:
        count[name] = count.get(name, 0) + 1
        if v is not None:
            value[name] = v

    for f in lua_files:
        if f.ast is None:
            continue
        for n in walk(f.ast):
            k = n.kind
            if k == "Local":
                for i, name in enumerate(n.names):
                    bind(name, n.values[i] if i < len(n.values) and len(n.names) == len(n.values) else None)
            elif k == "Assign":
                for t in n.targets:
                    if t.kind == "Name":
                        bind(t.name)
            elif k == "LocalFunction":
                bind(n.name)
            elif k == "FunctionDecl" and n.target.kind == "Name":
                bind(n.target.name)
            elif k == "Function":
                for p in n.params:
                    bind(p)
            elif k == "Forin":
                for name in n.names:
                    bind(name)
            elif k == "Fornum":
                bind(n.var)
    return {name: v for name, v in value.items() if count.get(name) == 1}


def _funcref_findings(lua_files: "list[LuaFile]") -> "list[dict]":
    out: "list[dict]" = []
    if not any(_FUNCTION_STRING_RE.search(f.content) for f in lua_files if f.ast is not None):
        return out   # no comparison with 'function' anywhere
    remote = _remote_names(lua_files)
    if not remote:
        return out
    singles = _single_locals(lua_files)

    def unparen(e: Node) -> Node:
        while e.kind == "Paren":
            e = e.expr
        return e

    def is_remote_member(e: Node) -> bool:
        e = unparen(e)
        if e.kind == "Index":
            return base_name(e) in remote and not (dotted(e) or "").startswith("exports.")
        return False

    def canon(e: Node) -> Node:
        """`local f = ESX.GetPlayerData` -> f stands for ESX.GetPlayerData."""
        e = unparen(e)
        if e.kind == "Name" and e.name in singles and is_remote_member(singles[e.name]):
            return unparen(singles[e.name])
        return e

    def type_arg(e: Node) -> Optional[Node]:
        """X for type(X), or for a name bound once to type(X) (`local t = type(X)`)."""
        e = unparen(e)
        if e.kind == "Name" and e.name in singles:
            e = unparen(singles[e.name])
        if e.kind == "Call" and call_name(e) == "type" and e.args:
            return canon(e.args[0])
        return None

    def key(e: Node) -> Optional[str]:
        return dotted(canon(e))

    def written(e: Node, expr: str) -> "tuple[str, str]":
        """The comparison's left side as the line reads it, and what an alias
        in it stands for: ("type(getData)", " (getData = ESX.GetPlayerData)")."""
        e = unparen(e)
        if e.kind == "Name" and e.name in singles:          # local t = type(X); if t ~= 'function'
            raw = unparen(singles[e.name]).args[0]
            via = dotted(unparen(raw))
            inner = f"type({via}), {via} = {expr}" if via and via != expr else f"type({expr})"
            return e.name, f" ({e.name} = {inner})"
        via = dotted(unparen(e.args[0])) if e.kind == "Call" and e.args else None
        if via and via != expr:
            return f"type({via})", f" ({via} = {expr})"
        return f"type({expr})", ""

    def accepts(x: Node, expr: str) -> bool:
        """A leaf that lets a funcref of `expr` (a callable table) through,
        in either polarity: IsFunctionReference(expr), getmetatable(expr)...,
        type(expr) compared with 'table' (`== 'table'` in an or-chain,
        `~= 'table'` in `type(x) ~= 'function' and type(x) ~= 'table'`),
        type(expr) ~= 'nil', expr itself or expr ~= nil."""
        x = unparen(x)
        if x.kind in ("Index", "Name") and key(x) == expr:
            return True
        for m in walk(x):
            if m.kind in ("Call", "Method") and (final_name(m) or "") in ("IsFunctionReference", "getmetatable") \
                    and m.args and key(m.args[0]) == expr:
                return True
        if x.kind == "BinOp" and x.op in ("==", "~="):
            for a, b in ((x.left, x.right), (x.right, x.left)):
                arg = type_arg(a)
                if arg is not None and key(arg) == expr and unparen(b).kind == "String" and \
                        (unparen(b).value == "table" or (unparen(b).value == "nil" and x.op == "~=")):
                    return True
                if key(a) == expr and unparen(b).kind == "Nil" and x.op == "~=":
                    return True
        return False

    for f in lua_files:
        if f.ast is None:
            continue
        in_chain: "set[int]" = set()
        chains: "list[tuple]" = []      # (root, leaves, parent of each node by id)
        for n in walk(f.ast):
            if n.kind == "BinOp" and n.op in ("and", "or") and id(n) not in in_chain:
                leaves, stack, parent = [], [n], {}
                while stack:          # the whole and/or chain, through parens and `not`
                    x = stack.pop()
                    if x.kind == "BinOp" and x.op in ("and", "or"):
                        in_chain.add(id(x))
                        for c in (x.right, x.left):
                            parent[id(c)] = x
                            stack.append(c)
                    elif x.kind == "Paren":
                        parent[id(x.expr)] = x
                        stack.append(x.expr)
                    elif x.kind == "UnOp" and x.op == "not":
                        parent[id(x.operand)] = x
                        stack.append(x.operand)
                    else:
                        in_chain.add(id(x))
                        leaves.append(x)
                chains.append((n, leaves, parent))
            elif n.kind == "BinOp" and n.op in ("==", "~=") and id(n) not in in_chain:
                chains.append((n, [n], {}))
        for root, leaves, parent in chains:
            for x in leaves:
                if x.kind != "BinOp" or x.op not in ("==", "~="):
                    continue
                for a, b in ((x.left, x.right), (x.right, x.left)):
                    arg = type_arg(a)
                    b = unparen(b)
                    if arg is None or b.kind != "String" or b.value != "function" or not is_remote_member(arg):
                        continue
                    expr = dotted(arg) or f"{base_name(arg)}[...]"
                    shown, alias = written(a, expr)
                    # Follow the comparison's constant value up the chain: does it
                    # decide the whole condition, or does another leaf?
                    value, node, decides = x.op != "==", x, True
                    while node is not root:
                        up = parent.get(id(node))
                        if up is None:
                            break
                        if up.kind == "UnOp":
                            value = not value
                        elif up.kind == "BinOp" and ((up.op == "and" and value) or (up.op == "or" and not value)):
                            decides = False      # `false or y` / `true and y`: y decides
                            break
                        node = up
                    if not decides and any(accepts(o, expr) for o in leaves if o is not x):
                        continue                 # funcrefs are accepted by another leaf
                    base = base_name(arg)
                    reason = (f"{base} comes from another resource, so its functions arrive as callable "
                              "tables and type() returns 'table'.")
                    if decides:
                        outcome = ("always false — the code behind it never runs" if x.op == "==" else
                                   "always true — the code behind it always acts as if the function were missing")
                        out.append(_finding("framework-funcref-type-check", f.name, x.line,
                                            f"{shown} {x.op} 'function'{alias} is {outcome}: {reason}"))
                    else:
                        out.append(_finding(
                            "framework-funcref-type-check", f.name, x.line,
                            f"{shown} {x.op} 'function'{alias} is always {'false' if x.op == '==' else 'true'}, so "
                            f"only the rest of this condition decides: {reason}", "medium"))
                    break
    return out


# ─── entry point ─────────────────────────────────────────────────────────────

def _held_then_wait_findings(a: _Analysis) -> "list[dict]":
    facts = held_then_wait.Facts(a._origin_of, sink_info, a.ctx.waits)
    return [_finding(held_then_wait.RULE, a.h.file.name, f.line, held_then_wait.message(a.h.label, f))
            for f in held_then_wait.judge(a.h.func.body, facts)]


def _internal_event_findings(handlers: "list[Handler]", lua_files: "list[LuaFile]",
                             analyses: "dict[int, _Analysis]") -> "list[dict]":
    client_triggered: "set[str]" = set()
    server_triggered: "set[str]" = set()
    for f in lua_files:
        if f.ast is None:
            continue
        for n in walk(f.ast):
            if n.kind != "Call" or not n.args:
                continue
            name = string_value(n.args[0])
            cname = call_name(n)
            if not name:
                continue
            if cname == "TriggerServerEvent" and f.client_side:
                client_triggered.add(name)
            elif cname == "TriggerEvent" and f.server_side:
                server_triggered.add(name)
    out = []
    for h in handlers:
        if h.kind != "net" or not h.name:
            continue
        if h.name in client_triggered or h.name not in server_triggered:
            continue
        a = analyses.get(id(h))
        if a and any(s["category"] in _PRIVILEGED for s in a.sinks):
            out.append(_finding("internal-event-net-exposed", h.file.name, h.line,
                                f"'{h.name}' is only triggered server-side but is registered as a "
                                "net event — clients can fire it."))
    return out


def analyse(files: "list[dict]", framework: Optional[str] = None,
            resource_name: Optional[str] = None) -> dict:
    """Run every rule. Returns {findings, parse_failures, handlers, nui} —
    findings sorted by severity; parse_failures lists Lua files the analyser
    could not parse (their AST rules were skipped; syntax itself is the lint
    stage's job); nui is the NUI wiring stage's {status, note}."""
    files = [f for f in (files or []) if (f.get("name") or "").lower() != "readme.md"]
    manifest_file = _find(files, "fxmanifest.lua")
    manifest = Manifest(manifest_file["content"]) if manifest_file else None
    roles: "dict[str, str]" = {}
    lua_files: "list[LuaFile]" = []
    for f in files:
        name = f.get("name") or ""
        if not name.lower().endswith(".lua") or name.lower() == "fxmanifest.lua":
            continue
        role = (manifest.role_of(name) if manifest else None) or _guess_role(name)
        roles[name] = role
        lua_files.append(LuaFile(name, f.get("content") or "", role))

    findings: "list[dict]" = []
    location_bound = _location_bound(lua_files)
    qb_inventory = _qb_inventory_semantics(framework, lua_files)
    handlers = find_handlers(lua_files)
    analyses: "dict[int, _Analysis]" = {}
    contexts = {id(f): _FileContext(f) for f in lua_files if f.ast is not None}
    _share_globals(lua_files, contexts)
    for h in handlers:
        a = _Analysis(h, contexts[id(h.file)]).run()
        analyses[id(h)] = a
        findings.extend(_handler_findings(a, location_bound, qb_inventory))
        findings.extend(_sql_tainted_findings(a))
        try:
            findings.extend(_held_then_wait_findings(a))
        except Exception:
            logger.exception("item-check-then-wait analysis failed")
    for f in lua_files:
        findings.extend(_file_level_findings(f, lua_files, manifest, resource_name))
    findings.extend(_internal_event_findings(handlers, lua_files, analyses))
    findings.extend(_nui_findings(files, lua_files))
    try:
        nui = _nui_wiring(files, lua_files, manifest, resource_name)
    except Exception:   # an analyser bug must never fail the generation: skip the stage, say so
        logger.exception("NUI wiring analysis failed")
        nui = {"status": "skipped", "note": "not analysed (internal analyser error)", "findings": []}
    findings.extend(nui.pop("findings"))
    findings.extend(_webhook_findings(files, roles))
    findings.extend(_stash_findings(lua_files))
    findings.extend(_manifest_findings(files, lua_files, manifest, framework,
                                       own_names(manifest, resource_name)))
    try:
        findings.extend(_funcref_findings(lua_files))
    except Exception:
        logger.exception("framework-funcref-type-check analysis failed")
    try:
        findings.extend(_finding(f.rule, f.file, f.line, f.message)
                        for f in native_check.judge(lua_files, manifest).findings)
    except Exception:
        logger.exception("native check failed")
    try:
        used = net_events.frameworks(framework, _framework_signals(lua_files), manifest)
        findings.extend(_finding(f.rule, f.file, f.line, f.message)
                        for f in net_events.judge(lua_files, manifest, used))
    except Exception:
        logger.exception("net event check failed")
    try:
        findings.extend(_finding(f.rule, f.file, f.line, f.message) for f in sql_columns.judge(files, lua_files))
    except Exception:
        logger.exception("SQL column check failed")

    # One finding per call for these rules: the handler-level (client input)
    # message wins over the file-level generic one for the same line.
    single = {"dynamic-code-load", "sql-string-concat", "exec-command-injection", "save-resource-file-outside"}
    kept: "list[dict]" = []
    seen_lines: "set[tuple]" = set()
    for f in sort_findings(_dedupe(findings)):
        if f["rule"] in single:
            key = (f["rule"], f["file"], f["line"])
            if key in seen_lines:
                continue
            seen_lines.add(key)
        kept.append(f)
    return {
        "findings": kept,
        "parse_failures": [{"file": f.name, "error": f.parse_error} for f in lua_files if f.parse_error],
        "handlers": len(handlers),
        "nui": nui,
    }


def manifest_findings(files: "list[dict]", resource_name: Optional[str] = None) -> "list[dict]":
    """The manifest-stage rules alone — game value, wrong core exports, library
    globals without their import, exports of undeclared dependencies — with the
    framework unknown, so the framework-mismatch branch never runs. For the
    public Script Checker, which keeps its own framework rule. `resource_name`
    is the folder's name, one of the names its own exports are reached by."""
    files = [f for f in (files or []) if (f.get("name") or "").lower() != "readme.md"]
    manifest_file = _find(files, "fxmanifest.lua")
    manifest = Manifest(manifest_file["content"]) if manifest_file else None
    lua_files: "list[LuaFile]" = []
    for f in files:
        name = f.get("name") or ""
        if not name.lower().endswith(".lua") or name.lower() == "fxmanifest.lua":
            continue
        role = (manifest.role_of(name) if manifest else None) or _guess_role(name)
        lua_files.append(LuaFile(name, f.get("content") or "", role))
    return sort_findings(_dedupe(_manifest_findings(files, lua_files, manifest, None,
                                                    own_names(manifest, resource_name))))


def _stash_findings(lua_files: "list[LuaFile]") -> "list[dict]":
    """RegisterStash(name, label, slots, weight, owner, groups) with owner nil
    or false and no groups: ox_inventory lets every player open it."""
    out: "list[dict]" = []
    for f in lua_files:
        if f.ast is None or not f.server_side:
            continue
        for n in walk(f.ast):
            if n.kind != "Method" or n.name != "RegisterStash" or _export_resource(n) != "ox_inventory":
                continue
            args = list(n.args)
            owner = args[4] if len(args) > 4 else None
            groups = args[5] if len(args) > 5 else None
            if owner is not None and owner.kind not in ("Nil", "False"):
                continue
            if groups is not None and groups.kind != "Nil":
                continue
            label = string_value(args[0]) if args else None
            out.append(_finding("stash-without-access-control", f.name, n.line,
                                f"RegisterStash {label!r} has neither an owner nor groups — every player "
                                "who learns its name can open it. Pass owner (true or the identifier) or "
                                "groups = { [job] = minGrade } unless it is meant to be public.",
                                "low"))
    return out


def _nui_wiring(files: "list[dict]", lua_files: "list[LuaFile]", manifest: Optional[Manifest],
                resource_name: Optional[str]) -> dict:
    """The 'nui' stage rules (nui_contract + js_scope). Returns {status,
    note, findings}: 'skipped' when the resource has no ui_page or tree-sitter
    is missing (the focus check still runs then — it only needs Lua)."""
    if manifest is None or not manifest.has_ui_page:
        return {"status": "skipped", "note": "no ui_page in fxmanifest.lua", "findings": []}
    pages = js_ast.Pages(files, manifest) if js_ast.available() else None
    contract = nui_contract.findings(files, lua_files, manifest, resource_name, pages)
    scope = js_scope.findings(files, manifest, pages)
    notes = list(dict.fromkeys(contract.notes + scope.notes))
    return {
        "status": "ran" if js_ast.available() else "skipped",
        "note": "; ".join(notes),
        "findings": [_finding(rule, file, line, message, severity)
                     for rule, file, line, message, severity in contract.findings + scope.findings],
    }


def scan(files: "list[dict]", framework: Optional[str] = None,
         resource_name: Optional[str] = None) -> "list[dict]":
    """Findings only (see analyse)."""
    return analyse(files, framework, resource_name)["findings"]


def counts(findings: "Iterable[dict]") -> "dict[str, int]":
    out = {s: 0 for s in SEVERITIES}
    for f in findings:
        out[f["severity"]] = out.get(f["severity"], 0) + 1
    return out


def render_rules_markdown() -> str:
    """docs/security_rules.md — generated from RULES so the two never drift
    (tests/test_security_scan.py compares them)."""
    lines = [
        "# ScriptForge security, manifest & NUI wiring rules",
        "",
        "Generated from `backend/security_scan.py` (`RULES`) — edit the code, then run",
        "`python3 backend/tools/render_security_rules.py` to refresh this file.",
        "",
        "Stages: **security** (client-reachable handlers, sandbox, injection), **nui** (NUI wiring:",
        "the messages client Lua sends against the page's `message` listener, the callbacks the page",
        "posts to against `RegisterNUICallback`, NUI focus release paths, and undeclared identifiers in",
        "the page's JavaScript — the JavaScript side needs tree-sitter and is skipped without it),",
        "**manifest** (fxmanifest, framework API and native use).",
        "",
        "Every rule describes a publicly documented FiveM failure pattern and links its",
        "source. No third-party code is copied here or into the test fixtures: the",
        "vulnerable/safe fixtures under `backend/tests/fixtures/security/` were written",
        "for this project.",
        "",
        "Severity: **critical** — a cheat client can mint money/items, run code or commands, or",
        "act on other players with no precondition. **high** — easy exploit, a resource that",
        "breaks at start, or a UI that cannot work (a menu that never opens, a cursor that never",
        "goes away). **medium** — needs extra conditions, or a correctness bug with security",
        "impact. **low** — hardening.",
        "",
        "Critical and high findings are fed back into ScriptForge's correction retry (one retry,",
        "shared with the static validator). Findings never block delivery on their own.",
        "",
        "| id | severity | stage | title |",
        "|----|----------|-------|-------|",
    ]
    for rid, r in RULES.items():
        lines.append(f"| `{rid}` | {r['severity']} | {r['stage']} | {r['title']} |")
    lines.append("")
    for rid, r in RULES.items():
        lines += [
            f"## `{rid}`",
            "",
            f"- **Severity:** {r['severity']} (stage: {r['stage']})",
            f"- **Detect:** {r['detect']}",
            f"- **Fix:** {r['fix_hint']}",
            f"- **Source:** {r['source_url']}",
        ]
        for extra in r.get("also") or []:
            lines.append(f"- **Also:** {extra}")
        lines.append("")
    lines += [
        "## Pipeline findings that are not rules",
        "",
        "The verification pipeline (`backend/verify_pipeline.py`) also reports tool results "
        "in the same format:",
        "",
        "- `lua-syntax-error` (high, **blocking**) — the real Lua 5.4 compiler rejects a file "
        "after FiveM's CfxLua extensions are rewritten away. A resource that still does not "
        "compile after the correction retry is not delivered and not charged.",
        "- `lua-syntax-unloaded` (low) — a Lua file that does not compile on its own but that "
        "fxmanifest.lua never loads (and no script loads code by path), such as an items snippet to "
        "paste into another resource. It cannot stop the resource from starting, so it never blocks.",
        "- `js-syntax-error` (high) — `node --check` rejects a NUI script (when Node is installed).",
        "- `json-invalid` (medium) — a .json file does not parse.",
        "- `selene:<lint>` (medium for selene errors, low for warnings) — selene lints, when "
        "`SELENE_PATH`/`selene` is available. Its parse errors are ignored (the compiler owns syntax).",
        "- `fxserver-boot-error` (high) — console errors while a headless FXServer started the "
        "resource (opt-in: `RPFORGE_FXSERVER_BOOT=1`, `FXSERVER_IMAGE`, `FXSERVER_LICENSE_KEY`).",
        "",
    ]
    return "\n".join(lines)
