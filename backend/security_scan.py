"""FiveM security + manifest/framework rules for generated resources.

Every rule is a known FiveM failure pattern with a public source (see RULES and
docs/security_rules.md, which tests keep identical to RULES). Rules run over the
parsed `[{name, content}]` files ScriptForge produces, on the AST from lua_ast
for Lua and on plain text for the manifest, HTML and NUI JavaScript.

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
import re
from typing import Iterable, Optional

import lua_ast
from lua_ast import Node, walk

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
            "with `..` or string.format from values other than literals and server Config "
            "(a configured table name cannot be a placeholder). Critical when a "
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
        "detect": "exports['x'] / exports.x is used but x is not in dependencies or imported with @x/.",
        "fix_hint": "Add the resource to dependencies { ... } so it starts first.",
        "source_url": "https://docs.fivem.net/docs/scripting-reference/resource-manifest/resource-manifest/",
        "also": [],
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
_DIRECTIVE_RE = re.compile(
    r"^\s*(client_scripts?|server_scripts?|shared_scripts?|files?|ui_page|dependenc(?:y|ies)|game|games)"
    r"\s*(\{.*?\}|['\"][^'\"]*['\"])",
    re.MULTILINE | re.DOTALL,
)
_QUOTED = re.compile(r"['\"]([^'\"]+)['\"]")


def _find(files: "list[dict]", name: str) -> Optional[dict]:
    name = name.lower()
    return next((f for f in files if (f.get("name") or "").lower() == name), None)


class Manifest:
    """What fxmanifest.lua declares: script roles, imports, dependencies, game."""

    def __init__(self, content: str):
        self.content = content or ""
        self.patterns: "list[tuple[str, str]]" = []   # (glob, role)
        self.imports: "list[tuple[str, str]]" = []    # (@res/path, role)
        self.dependencies: "list[str]" = []
        self.games: "list[tuple[str, int]]" = []      # (value, line)
        self.has_ui_page = False
        for m in _DIRECTIVE_RE.finditer(self.content):
            directive = m.group(1)
            values = _QUOTED.findall(m.group(2))
            line = self.content.count("\n", 0, m.start()) + 1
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

    def role_of(self, name: str) -> Optional[str]:
        roles = {role for pattern, role in self.patterns
                 if fnmatch.fnmatch(name, pattern) or fnmatch.fnmatch(name.lower(), pattern.lower())}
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

def dotted(e: Optional[Node]) -> Optional[str]:
    """'a.b.c' for Name/Index chains with constant string keys
    (exports['qb-core'] -> 'exports.qb-core'); None otherwise."""
    if e is None:
        return None
    if e.kind == "Name":
        return e.name
    if e.kind == "Index" and e.key.kind == "String":
        base = dotted(e.obj)
        return f"{base}.{e.key.value}" if base else None
    if e.kind == "Paren":
        return dotted(e.expr)
    return None


def call_name(c: Node) -> Optional[str]:
    """'RegisterNetEvent', 'QBCore.Functions.GetPlayer', 'exports.qbx_core:GetPlayer'."""
    if c.kind == "Call":
        return dotted(c.func)
    if c.kind == "Method":
        base = dotted(c.obj)
        return f"{base}:{c.name}" if base else f"?:{c.name}"
    return None


def final_name(c: Node) -> Optional[str]:
    if c.kind == "Method":
        return c.name
    if c.kind == "Call":
        f = c.func
        while f.kind == "Paren":
            f = f.expr
        if f.kind == "Name":
            return f.name
        if f.kind == "Index" and f.key.kind == "String":
            return f.key.value
    return None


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


def is_call(n: Node) -> bool:
    return n.kind in ("Call", "Method")


def string_value(e: Optional[Node]) -> Optional[str]:
    return e.value if e is not None and e.kind == "String" else None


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
_DISTANCE_NAME = re.compile(r"dist|^IsEntityAtCoord$|^IsEntityInArea$|^contains$|^isPointInside$|^isInside$",
                            re.I)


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
            "line": c.line}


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
    out: "dict[str, Node]" = {}
    if f.ast is None:
        return out
    for n in walk(f.ast):
        if n.kind == "LocalFunction":
            out[n.name] = n.func
        elif n.kind == "FunctionDecl" and n.target.kind == "Name":
            out[n.target.name] = n.func
        elif n.kind == "Local":
            for name, value in zip(n.names, n.values):
                if value.kind == "Function":
                    out[name] = value
        elif n.kind == "Assign":
            for target, value in zip(n.targets, n.values):
                if target.kind == "Name" and value.kind == "Function":
                    out[target.name] = value
    return out


def _resolve_func(arg: Optional[Node], functions: "dict[str, Node]") -> Optional[Node]:
    if arg is None:
        return None
    if arg.kind == "Function":
        return arg
    if arg.kind == "Name":
        return functions.get(arg.name)
    return None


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
                    perm = string_value(group) or ("restricted" if group.kind == "Table" else None)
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
            {"distance": None, "state": None, "permission": None, "role": None, "item": None}
        self.sinks: "list[dict]" = []
        self.order = bindings["order"] if bindings else 0
        self.uses_source = False
        self.yield_seen_at: Optional[int] = bindings["yield"] if bindings else None
        self.source_after_yield: "list[int]" = []
        self.execute_commands: "list[tuple[Node, set]]" = []
        self.loads: "list[tuple[Node, bool]]" = []
        self.saves: "list[tuple[Node, bool]]" = []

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
                stack.extend(n.args)
                if n.kind == "Method":
                    stack.append(n.obj)
                continue
            if n.kind == "Function":
                continue
            stack.extend(lua_ast.iter_children(n))
        return kinds

    def _mark_validated(self, cond: Node) -> None:
        for n in walk(cond):
            if n.kind == "BinOp" and n.op in ("<", ">", "<=", ">="):
                for side in (n.left, n.right):
                    for name in names_in(side) & self.tainted:
                        self.validated.setdefault(name, set()).add("bounded")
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
                    and sink_info(n) is None:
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
            return names_in(info["amount"]) & self.tainted if info["amount"] is not None else set()
        if n.kind == "Call" and n.func.kind == "Name" and n.func.name in self.ctx.functions \
                and _performs_removal(self.ctx.functions[n.func.name]):
            out: "set[str]" = set()
            for arg in n.args:
                out |= names_in(arg) & self.tainted
            return out
        return None

    def _note_condition(self, cond: Node) -> None:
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
        for n in walk(cond):
            if is_call(n):
                cname = call_name(n) or ""
                fname = final_name(n) or ""
                if fname in _PERMISSION_CALLS:
                    self._guard("permission", idx)
                if cname in _TIME_CALLS or fname in self.ctx.time_helpers:
                    self._guard("state", idx)
                if fname in _ITEM_CHECK_CALLS:
                    self._guard("item", idx)
                if _DISTANCE_NAME.search(fname):
                    self._guard("distance", idx)
            elif n.kind == "Name":
                if n.name in self.time_vars or n.name in self.ctx.mutable_state \
                        or n.name in self.state_aliases:
                    self._guard("state", idx)
            elif n.kind == "Index":
                d = dotted(n) or ""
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
        inner = e
        while inner is not None and inner.kind in ("Index", "Method", "Call", "Paren"):
            if is_call(inner) and final_name(inner) in _PLAYER_LOOKUPS | {"Player"}:
                return self._origin_of(inner.args[0]) if inner.args else "other"
            inner = inner.expr if inner.kind == "Paren" else (inner.func if inner.kind == "Call" else inner.obj)
        if inner is not None and inner.kind == "Name":
            return self._origin_of(inner)
        return "other"

    def _assign(self, names: "list[str]", values: "list[Node]") -> None:
        for i, name in enumerate(names):
            value = values[i] if i < len(values) else (values[-1] if values and is_call(values[-1]) else None)
            if value is None:
                if name not in self.client_args:
                    self.tainted.discard(name)
                continue
            if value.kind == "Name" and value.name in self.source_aliases:
                self.source_aliases.add(name)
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
            elif name in self.tainted and name not in self.client_args:
                self.tainted.discard(name)
            if is_call(value) and final_name(value) in _PLAYER_LOOKUPS | {"Player"} and value.args:
                self.player_origin[name] = self._origin_of(value.args[0])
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
        return self

    def _bindings_for(self, fn: Node, args: "list[Node]") -> dict:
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
        return {"source": source, "tainted": tainted, "players": players, "state": state,
                "validated": validated, "guards": dict(self.guards), "order": self.order,
                "yield": self.yield_seen_at, "paid_for": paid_for}

    def _inline_helper(self, fn: Node, args: "list[Node]") -> None:
        helper = Handler(self.h.kind, self.h.name, fn, self.h.file, self.h.line, self.h.trusted,
                         self.h.restricted, self.h.permission)
        sub = _Analysis(helper, self.ctx, self.depth + 1, self._bindings_for(fn, args)).run()
        for kind, idx in sub.guards.items():
            if idx is not None and self.guards[kind] is None:
                self.guards[kind] = self.order
        for s in sub.sinks:
            s["order"] = self.order
            s["analysis"] = sub
            self.sinks.append(s)
        self.uses_source = self.uses_source or sub.uses_source
        self.source_after_yield.extend(sub.source_after_yield)
        self.execute_commands.extend(sub.execute_commands)
        self.loads.extend(sub.loads)
        self.saves.extend(sub.saves)
        if sub.yield_seen_at is not None and self.yield_seen_at is None:
            self.yield_seen_at = self.order

    def _visit_call(self, n: Node) -> None:
        cname = call_name(n) or ""
        fname = final_name(n) or ""
        if fname == "assert" and n.args:
            self._note_condition(n.args[0])
        if cname in _YIELDING_CALLS or cname.endswith(".await") or cname.startswith("MySQL.Sync."):
            if self.yield_seen_at is None:
                self.yield_seen_at = self.order
        if _DISTANCE_NAME.search(fname) and fname not in ("contains",):
            self._guard("distance", self.order)
        if fname in _PERMISSION_CALLS:
            self._guard("permission", self.order)
        if n.kind == "Call" and n.func.kind == "Name" and n.func.name in self.ctx.functions \
                and self.depth < 2 and self.ctx.functions[n.func.name] is not self.h.func:
            self._inline_helper(self.ctx.functions[n.func.name], n.args)
        info = sink_info(n)
        if info:
            info["order"] = self.order
            info["guards"] = dict(self.guards)
            info["validated"] = {k: set(v) for k, v in self.validated.items()}
            info["tainted"] = set(self.tainted)
            info["paid_for"] = set(self.paid_for)
            info["defs"] = dict(self.defs)
            info["target_origin"] = self._origin_of(info["target"]) if info["target"] is not None else None
            info["analysis"] = self
            self.sinks.append(info)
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
        self.mutable_state = _mutable_state(f)
        self.time_helpers = {name for name, fn in self.functions.items()
                             if any(is_call(n) and call_name(n) in _TIME_CALLS for n in walk(fn.body))
                             and any(n.kind == "Return" for n in walk(fn.body))}


# ─── the rules ───────────────────────────────────────────────────────────────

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


def _handler_findings(a: _Analysis, location_bound: bool) -> "list[dict]":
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
            if _purely_client(amount, tainted):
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
            if is_tainted(amount) and "bounded" not in flags(amount):
                out.append(_finding("client-trusted-value", fname, s["line"],
                                    f"{h.label} removes a client-supplied count via {s['name']} with "
                                    "no bounds check (negative or zero counts).", "medium"))

        if s["target_origin"] == "client" and cat in _PRIVILEGED:
            out.append(_finding("net-event-client-chosen-player", fname, s["line"],
                                f"{h.label} calls {s['name']} on a player picked by a client-supplied id, "
                                "and never checks the caller's permission.", "critical"))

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
            risky = [s for s in a.sinks if s["category"] in _PRIVILEGED and (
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


def _purely_client(e: Node, tainted: "set[str]") -> bool:
    """True when every value in `e` is client data or a literal — no server
    price/config takes part (`price`, `price * 1`), unlike `entry.price * count`."""
    for n in walk(e):
        if n.kind == "Name" and n.name not in tainted:
            return False
        if n.kind == "Index" and not (names_in(n.obj) & tainted):
            return False
    return True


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
            if _dynamic_string(query):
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


def _static_part(e: Node) -> bool:
    """Literals and server configuration (Config.Table) — a configured table
    name cannot be a ? placeholder, and the server owns it."""
    while e.kind == "Paren":
        e = e.expr
    return e.kind in ("String", "Number") or (e.kind == "Index" and base_name(e) == "Config")


def _dynamic_string(e: Optional[Node]) -> bool:
    """A string expression assembled from non-literal, non-config parts."""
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
        return not all(_static_part(p) for p in parts)
    if is_call(e) and final_name(e) == "format":
        if e.kind == "Method":   # ('...'):format(x)
            return not all(_static_part(arg) for arg in e.args)
        return not all(_static_part(arg) for arg in e.args[1:])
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

_TEXT_INPUT_RE = re.compile(
    r"<input\b(?![^>]*\btype\s*=\s*['\"]?(?:checkbox|radio|range|button|submit|reset|hidden|color|file|image)\b)"
    r"[^>]*>|<textarea\b|contenteditable\s*=\s*['\"]?(?:true|plaintext-only)|"
    r"createElement\(\s*['\"](?:input|textarea)['\"]\s*\)",
    re.I,
)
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
        m = _TEXT_INPUT_RE.search(content)
        if m:
            inputs.append((f["name"], _line_of(content, m.start())))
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


def _manifest_findings(files: "list[dict]", lua_files: "list[LuaFile]", manifest: Optional[Manifest],
                       framework: Optional[str]) -> "list[dict]":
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
                    out.append(_finding("framework-wrong-export", file, line,
                                        f"{_FW_LABEL[other]} API used in a {_FW_LABEL[fw]} resource."))

    # library globals without their import
    if manifest is not None:
        has_lib = manifest.has_import("@ox_lib/init.lua")
        has_mysql = any(imp.lower() == "@oxmysql/lib/mysql.lua" and role in ("server", "shared")
                        for imp, role in manifest.imports)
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
            if lib_line and not has_lib:
                out.append(_finding("manifest-missing-import", f.name, lib_line,
                                    "`lib` (ox_lib) is used but '@ox_lib/init.lua' is not loaded in the manifest."))
            if mysql_line and not has_mysql:
                out.append(_finding("manifest-missing-import", f.name, mysql_line,
                                    "`MySQL` is used but '@oxmysql/lib/MySQL.lua' is not in server_scripts."))

        declared = {d.lower() for d in manifest.dependencies}
        builtin = {"chat", "spawnmanager", "mapmanager", "sessionmanager", "baseevents", "hardcap",
                   "rconlog", "monitor", "webpack", "yarn", "screenshot-basic"}
        reported = set()
        for f in lua_files:
            if f.ast is None:
                continue
            for n in walk(f.ast):
                if n.kind != "Method":
                    continue
                res = _export_resource(n)
                if not res or res.lower() in declared or res.lower() in builtin or res in reported:
                    continue
                if manifest.imports_resource(res):
                    continue
                reported.add(res)
                out.append(_finding("manifest-undeclared-dependency", f.name, n.line,
                                    f"exports['{res}'] is used but '{res}' is not in dependencies."))
    return out


_FW_LABEL = {"qbcore": "QBCore", "esx": "ESX", "qbox": "Qbox", "standalone": "Standalone"}


# ─── entry point ─────────────────────────────────────────────────────────────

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
    """Run every rule. Returns {findings, parse_failures} — findings sorted by
    severity; parse_failures lists Lua files the analyser could not parse (their
    AST rules were skipped; syntax itself is the lint stage's job)."""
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
    handlers = find_handlers(lua_files)
    analyses: "dict[int, _Analysis]" = {}
    contexts = {id(f): _FileContext(f) for f in lua_files if f.ast is not None}
    for h in handlers:
        a = _Analysis(h, contexts[id(h.file)]).run()
        analyses[id(h)] = a
        findings.extend(_handler_findings(a, location_bound))
        findings.extend(_sql_tainted_findings(a))
    for f in lua_files:
        findings.extend(_file_level_findings(f, lua_files, manifest, resource_name))
    findings.extend(_internal_event_findings(handlers, lua_files, analyses))
    findings.extend(_nui_findings(files, lua_files))
    findings.extend(_webhook_findings(files, roles))
    findings.extend(_manifest_findings(files, lua_files, manifest, framework))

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
        "# ScriptForge security & manifest rules",
        "",
        "Generated from `backend/security_scan.py` (`RULES`) — edit the code, then run",
        "`python3 backend/tools/render_security_rules.py` to refresh this file.",
        "",
        "Every rule describes a publicly documented FiveM failure pattern and links its",
        "source. No third-party code is copied here or into the test fixtures: the",
        "vulnerable/safe fixtures under `backend/tests/fixtures/security/` were written",
        "for this project.",
        "",
        "Severity: **critical** — a cheat client can mint money/items, run code or commands, or",
        "act on other players with no precondition. **high** — easy exploit or a resource that",
        "breaks at start. **medium** — needs extra conditions, or a correctness bug with security",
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
