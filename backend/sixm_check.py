"""Checks a generated GTA VI (SixM) resource against SixM's own API catalogue.

The FiveM checks (script_validator, security_scan, nui_contract) know nothing
about SixM and would refuse every correct resource, so a gta6-sixm build runs
this instead. Findings have the shape verify_pipeline uses. `blocking` means the
resource can not work as written: it is corrected once and never charged if it
still fails. Every case the code can not decide stays silent.

Pure: reads the catalogue under ai/platforms/, runs nothing.
"""
from __future__ import annotations

import json
import re
import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Iterator, Optional

import lua_ast

_API = Path(__file__).resolve().parent.parent / "ai" / "platforms" / "gta6-sixm" / "source" / "api"
_DOCS = "https://github.com/PlaySixM/docs/blob/main/"

_ID = re.compile(r"[a-z][a-z0-9_-]*(?:\.[a-z][a-z0-9_-]*)*")
_VERSION = re.compile(r"\d+\.\d+\.\d+")
_COMMAND = re.compile(r"[a-z0-9_-]{1,32}")
_SERVER_EVENTS = ("session.", "resource.", "player.", "server.", "host.", "gameplay.")
_MOVES_VALUE = ("msix.economy.transfer", "msix.economy.deposit", "msix.economy.withdraw",
                "msix.economy.grant", "msix.economy.take", "msix.shops.purchase")
# FiveM names that do not exist in a SixM sandbox, called as plain globals.
_FIVEM_GLOBALS = frozenset("""
RegisterNetEvent RegisterServerEvent AddEventHandler TriggerEvent TriggerServerEvent TriggerClientEvent
CreateThread Wait SetTimeout RegisterCommand RegisterKeyMapping SendNUIMessage SetNuiFocus RegisterNUICallback
GetPlayerPed PlayerPedId GetEntityCoords GetPlayers GetPlayerName GetPlayerIdentifiers GetCurrentResourceName
GetHashKey RequestModel CreateVehicle CreatePed PerformHttpRequest IsPlayerAceAllowed LoadResourceFile
SaveResourceFile GetGameTimer GetConvar vector3 vector4 vec3 DropPlayer
""".split())
_FIVEM_ROOTS = ("Citizen", "exports", "QBCore", "ESX", "MySQL", "lib", "Config")
# Real, but missing from SixM's own catalogue: its official resources use them (0.2.47).
_UNLISTED_EVENTS = frozenset({"gameplay.player.downed"})
_UNLISTED_FIELDS = {"msix.vehicles.spawn_driven": {"flight_speed"}}
_UI_SEND_NAME = re.compile(r"online\.[a-z0-9_.]{1,60}")     # gameplay.json, msix.ui.send's name
_UI_ERROR_CODE = re.compile(r"[a-z0-9_]{1,64}")             # and msix.ui.error's code
# Every field the map events have, and one icon of online.blips (developers/reach-players.md).
_UI_SEND_FIELDS = {"online.player.waypoint": {"x", "y", "z", "name"}, "online.objective": {"text", "x", "y", "z"},
                   "online.blips": {"layer", "blips"}}
_ICON_FIELDS = {"id", "kind", "as", "x", "y", "z"}
_REMOVED = ("io", "debug", "package", "dofile", "loadfile")
_OS_KEPT = ("time", "clock", "date", "difftime")


@lru_cache(maxsize=1)
def catalogue() -> dict:
    core = json.loads((_API / "core.json").read_text(encoding="utf-8"))
    functions = {f["name"]: {"permission": f["permission"], "input": None} for f in core["functions"]}
    for m in json.loads((_API / "gameplay.json").read_text(encoding="utf-8"))["methods"]:
        named = m.get("args") != "positional"
        functions[m["name"]] = {"permission": m["permission"],
                                "input": set(m["input"]) | _UNLISTED_FIELDS.get(m["name"], set()) if named else None}
    return {
        "functions": functions,
        "permissions": {f["permission"] for f in functions.values()} - {"none"},
        "baseline": set(core["baseline"]),
        "fields": {f["name"] for f in core["fields"]},
        "events": {e["name"] for e in json.loads((_API / "events.json").read_text(encoding="utf-8"))["events"]} | _UNLISTED_EVENTS,
    }


def _finding(rule: str, severity: str, file: str, line: Optional[int], message: str, fix: str,
             source: str, blocking: bool = False) -> dict:
    return {"rule": rule, "severity": severity, "stage": "sixm", "file": file, "line": line,
            "message": message, "fix": fix, "source": _DOCS + source, "blocking": blocking}


def _error(rule, file, line, message, fix, source="developers/resources.md") -> dict:
    return _finding(rule, "critical", file, line, message, fix, source, True)


def _calls(ast) -> "Iterator[tuple[str, object, list]]":
    """(dotted name, node, arguments) of every call, `pcall(fn, ...)` read as a call of fn."""
    for n in lua_ast.walk(ast):
        if n.kind == "Method":
            yield lua_ast.call_name(n) or "", n, n.args
        elif n.kind == "Call":
            name = lua_ast.dotted(n.func) or ""
            yield name, n, n.args
            if name == "pcall" and n.args and lua_ast.dotted(n.args[0]):
                yield lua_ast.dotted(n.args[0]), n, n.args[1:]


def _table_keys(arg) -> "Optional[set[str]]":
    """The keys of a table literal, None when it is not one or a key is computed."""
    if arg is None or arg.kind != "Table":
        return None
    keys = set()
    for f in arg.fields:
        if not f.named or f.key is None or f.key.kind != "String":
            return None
        keys.add(f.key.value)
    return keys


def _table_value(arg, key: str):
    """The value a table literal gives `key`, None when it is not one or has no such key."""
    fields = arg.fields if arg is not None and arg.kind == "Table" else []
    return next((f.value for f in fields if f.named and lua_ast.string_value(f.key) == key), None)


def _error_code(text: str) -> str:
    """`text` as a code msix.ui.error takes: "too-far" and "tooFar" -> "too_far"."""
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", text).lower()
    return re.sub(r"[^a-z0-9]+", "_", words).strip("_")[:64] or "refused"


def _locals(ast) -> "set[str]":
    """Every name the file binds itself: such a name is not FiveM's."""
    out = set()
    for n in lua_ast.walk(ast):
        if n.kind in ("Local", "Forin"):
            out.update(n.names)
        elif n.kind == "LocalFunction":
            out.add(n.name)
        elif n.kind == "Function":
            out.update(n.params)
        elif n.kind == "FunctionDecl" and n.target.kind == "Name":
            out.add(n.target.name)
        elif n.kind == "Assign":
            out.update(t.name for t in n.targets if t.kind == "Name")
    return out


class _Lua:
    """What the scripts use, gathered over all files."""

    def __init__(self):
        self.permissions: "dict[str, tuple[str, int, str]]" = {}
        self.dynamic = False          # msix[name] or `local m = msix`: usage not fully known
        self.asked: "set[str]" = set()   # msix.has_permission("x"): an optional feature
        self.calls_out: "set[str]" = set()
        self.ui_sends: "list[tuple[str, int, Optional[str]]]" = []   # msix.ui.send: file, line, literal name
        self.words: "set[str]" = set()   # every string in the scripts, but a name written into msix.ui.send itself


def _check_lua(file: str, ast, use: _Lua) -> "list[dict]":
    cat, out = catalogue(), []
    bound = _locals(ast)
    spaces = {".".join(name.split(".")[:i]) for name in cat["functions"] for i in range(1, name.count(".") + 1)}
    seen: "set[tuple]" = set()
    sent = {id(_table_value(args[0], "name")) for name, _, args in _calls(ast) if name == "msix.ui.send" and args}
    use.words |= {n.value for n in lua_ast.walk(ast) if n.kind == "String" and id(n) not in sent}

    def add(finding: dict, key) -> None:
        if (finding["rule"], key) not in seen:
            seen.add((finding["rule"], key))
            out.append(finding)

    # Every msix.x.y chain, called or passed on; only the longest one of a chain.
    inner = {id(n.obj) for n in lua_ast.walk(ast) if n.kind == "Index"}
    for n in lua_ast.walk(ast):
        if n.kind == "Name" and n.name == "msix" and id(n) not in inner:
            use.dynamic = True
        if n.kind != "Index" or id(n) in inner:
            continue
        name = lua_ast.dotted(n)
        if name is None:
            root = n
            while root.kind == "Index":
                root = root.obj
            if root.kind == "Name" and root.name == "msix" and not (lua_ast.dotted(n.obj) or "").startswith("msix.config"):
                use.dynamic = True
            continue
        if not name.startswith("msix.") or "msix" in bound:
            continue
        if name in cat["functions"]:
            permission = cat["functions"][name]["permission"]
            if permission not in cat["baseline"] and permission != "none":
                use.permissions.setdefault(permission, (file, n.line, name))
        elif name in spaces:
            use.dynamic = use.dynamic or name not in ("msix.json",)
        elif not name.startswith(tuple(cat["fields"])) and not name.startswith("msix.json"):
            use.dynamic = True  # what it was meant to be may need a permission
            add(_error("sixm-unknown-function", file, n.line, f"{name} does not exist in SixM.",
                       "Use a function from the API index, or drop the feature and say so in NOTES.",
                       "reference/README.md"), name)

    for name, node, args in _calls(ast):
        first = args[0] if args else None
        root = re.split(r"[.:]", name, maxsplit=1)[0]
        if root not in bound:
            if name in _FIVEM_GLOBALS or (root in _FIVEM_ROOTS and name != root) or name.startswith("exports"):
                add(_error("sixm-fivem-api", file, node.line, f"{name} is FiveM. SixM has no such function.",
                           "Use msix.* only: commands, page methods, msix.on and msix.timer.",
                           "developers/from-fivem.md"), name)
            elif root in _REMOVED or (root == "os" and name.count(".") == 1 and name.split(".")[1] not in _OS_KEPT):
                add(_error("sixm-sandbox", file, node.line, f"{name} is not in the SixM sandbox.",
                           "Use msix.files.read for the resource's own files, msix.store for data."), name)
        spec = cat["functions"].get(name)
        if spec and spec["input"] is not None:
            keys = _table_keys(first)
            for key in sorted((keys or set()) - spec["input"]):
                add(_finding("sixm-unknown-field", "high", file, node.line,
                             f"{name} has no field '{key}'.",
                             f"Its fields: {', '.join(sorted(spec['input'])) or 'none'}.", "reference/README.md"),
                    (name, key))
            if name in _MOVES_VALUE and keys is not None and "request_key" not in keys:
                add(_finding("sixm-no-request-key", "medium", file, node.line,
                             f"{name} without a request_key can apply twice after a retry.",
                             "Give it a request_key that names the operation, the character and the occasion.",
                             "developers/performance.md"), (name, node.line))
        value = lua_ast.string_value(first)
        if name == "msix.on" and value and value.startswith(("session.", "gameplay.")) and value not in cat["events"]:
            add(_finding("sixm-unknown-event", "high", file, node.line, f"The server never sends '{value}'.",
                         "Use an event from the list of server events.", "reference/events.md"), value)
        elif name == "msix.emit" and value and value.startswith(_SERVER_EVENTS):
            add(_error("sixm-reserved-event", file, node.line, f"Only the server may emit '{value}'.",
                       "Start your own events with the resource id.", "developers/events.md"), value)
        elif name == "msix.commands.register" and value is not None:
            if not _COMMAND.fullmatch(value):
                add(_error("sixm-command-name", file, node.line, f"'{value}' is not a valid command name.",
                           "1-32 of a-z, 0-9, _ and -.", "developers/commands-and-permissions.md"), value)
        elif name == "msix.resources.call" and value:
            use.calls_out.add(value)
        elif name == "msix.has_permission" and value:
            use.asked.add(value)
        elif name == "msix.ui.error" and value is not None and not _UI_ERROR_CODE.fullmatch(value):
            # The correction gets a blocking finding's message alone: the code to write is in it too.
            code = _error_code(value)
            add(_error("ui-error-code", file, node.line,
                       f"msix.ui.error raises on the code '{value[:80]}' (only a-z, 0-9 and _ are allowed: \"{code}\"), "
                       "so the page gets handler_failed instead of the refusal, and 20 errors in 10 seconds stop the "
                       "resource. The page's script and test.lua compare the same code.",
                       f'Write "{code}" here and wherever the page or test.lua compares it.',
                       "reference/msix.ui.md"), (value, node.line))
        elif name == "msix.ui.send":
            event = lua_ast.string_value(_table_value(first, "name"))
            use.ui_sends.append((file, node.line, event))
            if event in _UI_SEND_FIELDS:
                data = _table_value(first, "data")
                tables = [(event, data, _UI_SEND_FIELDS[event])]
                icons = _table_value(data, "blips") if event == "online.blips" else None
                if icons is not None and icons.kind == "Table":
                    tables += [(f"An icon of {event}", f.value, _ICON_FIELDS) for f in icons.fields]
                for what, table, fields in tables:
                    for key in sorted((_table_keys(table) or set()) - fields):
                        add(_finding("ui-send-unknown-field", "medium", file, node.line,
                                     f"{what} has no field '{key}' in SixM's docs: the game most likely ignores it.",
                                     f"Its fields: {', '.join(sorted(fields))}.", "developers/reach-players.md"),
                            (what, key))
    return out


_PAGE_ID = re.compile(r"[a-z0-9-]{1,40}")
_SIXM_PAGES = frozenset("hud menus notifications character bank inventory online freeroam creator launcher sixm".split())
_INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc\s*=)(?![^>]*\btype\s*=\s*[\"']application/json)[^>]*>\s*\S", re.I)
_INLINE_HANDLER = re.compile(r"<[a-z][^>]*\son[a-z]+\s*=\s*[\"']", re.I)
_PAGE_REQUEST = re.compile(r"\bmsix\.request\(\s*(['\"])([a-z0-9_.-]+)\1\s*[,)]")


def _check_page(folder: str, files: "dict[str, str]", resource: str) -> "list[dict]":
    guide, out = "developers/ui-pages.md", []
    inside = {n[len(folder) + 1:]: c for n, c in files.items() if n.startswith(folder + "/")}
    if not inside:
        return [_error("sixm-page-missing", "resource.toml", None, f"[client] ui names {folder}, which has no files.",
                       "Write the page folder or remove it from [client] ui.", guide)]
    data = {}
    for name in ("manifest.json", "api.json"):
        try:
            data[name] = json.loads(inside[name]) if name in inside else None
        except ValueError:
            out.append(_error("sixm-page-json", f"{folder}/{name}", None, "Not valid JSON.", "Write valid JSON.", guide))
            data[name] = {}
    manifest, api = data["manifest.json"], data["api.json"]
    if manifest is None:
        out.append(_error("sixm-page-manifest", folder, None, "The page has no manifest.json.",
                          "Add id, version, title, entry, permissions and sixm.", guide))
    elif manifest and str(manifest.get("entry", "")) not in inside:
        out.append(_error("sixm-page-entry", f"{folder}/manifest.json", None, "entry names a file that does not exist.",
                          "Point entry at the page's HTML file.", guide))
    if manifest:
        page = str(manifest.get("id") or "")
        if not _PAGE_ID.fullmatch(page) or page in _SIXM_PAGES:
            out.append(_error("sixm-page-id", f"{folder}/manifest.json", None, f"'{page}' can not be a page id.",
                              f'Use "{resource.replace(".", "-")[:40]}".', "developers/client-content.md"))
        allowed = {f"app.call:{resource}.*", f"app.events:{resource}.*", "ui.focus"}
        for permission in manifest.get("permissions") or []:
            if permission not in allowed:
                out.append(_error("sixm-page-permission", f"{folder}/manifest.json", None,
                                  f"A server page may not request '{permission}'.",
                                  f"Allowed: {', '.join(sorted(allowed))}.", "developers/client-content.md"))
    called = {m.group(2) for n, c in inside.items() if n.endswith((".js", ".mjs")) for m in _PAGE_REQUEST.finditer(c)}
    listed = set(((api or {}).get("methods") or {}).keys())
    for method in sorted(called - listed):
        out.append(_error("sixm-page-api", f"{folder}/api.json", None, f"The page calls {method}, which api.json does not list.",
                          f'Add "{method}": {{"permission": "app.call:{method}"}}.', guide))
    for name, content in inside.items():
        if name.endswith((".html", ".htm")):
            for rule in (_INLINE_SCRIPT, _INLINE_HANDLER):
                hit = rule.search(re.sub(r"<!--.*?-->", lambda m: " " * len(m.group()), content, flags=re.S))
                if hit:
                    out.append(_error("sixm-page-inline-code", f"{folder}/{name}", content.count("\n", 0, hit.start()) + 1,
                                      "Inline scripts and on...= attributes never run in a SixM page.",
                                      "Move the code to a .js file in the page folder.", guide))
                    break
    return out


# ─── test.lua ─────────────────────────────────────────────────────────────────
#
# Nobody runs the generated tests here, so three ways to misuse SixM's offline kit
# (sixm-server --test-resource; PlaySixM/sdk lua/sixm_test.lua) are read off the
# code. Medium: the resource itself works, the owner is told.

_UI_ANSWER = frozenset({"ok", "result", "code", "message", "error"})   # what s:ui returns
_KIT_SENDS = ("ui.emit", "ui.send", "players.notify")   # the kit checks these as the server does
_KIT = "developers/testing.md"


def _for_console(e, invoker: str) -> Optional[bool]:
    """A condition's value when the console runs the command (the kit's default
    invoker is {name = "console", console = true}); None when it depends on more."""
    if e.kind == "Paren":
        return _for_console(e.expr, invoker)
    if e.kind in ("True", "False", "Nil"):
        return e.kind == "True"
    if lua_ast.dotted(e) in (invoker, f"{invoker}.console"):
        return True
    if e.kind == "UnOp" and e.op == "not":
        value = _for_console(e.operand, invoker)
        return None if value is None else not value
    if e.kind != "BinOp":
        return None
    left, right = _for_console(e.left, invoker), _for_console(e.right, invoker)
    if e.op in ("and", "or"):
        decides = e.op == "or"
        if decides in (left, right):
            return decides
        return None if None in (left, right) else not decides
    if e.op in ("==", "~=") and lua_ast.dotted(e.left) == f"{invoker}.console" and right is not None:
        return right == (e.op == "==")
    return None


def _console_answers(ast, config: dict) -> "dict[str, set[str]]":
    """Command -> what it may answer the console, for every command whose handler
    returns early when the console runs it: a player's command. A handler that
    gives the console something made from the arguments is not one."""
    functions, out = lua_ast.module_functions(ast), {}
    for name, _, args in _calls(ast):
        command = lua_ast.string_value(args[0]) if args else None
        handler = lua_ast.resolve_func(args[2], functions) if len(args) > 2 else None
        if name != "msix.commands.register" or command is None or handler is None or len(handler.params) < 2:
            continue
        for n in handler.body:
            if n.kind != "If":
                continue
            condition, body = n.clauses[0]
            if body and body[-1].kind == "Return" and _for_console(condition, handler.params[1]):
                used = list(lua_ast.walk(body))
                if not any(u.kind == "Name" and u.name == handler.params[0] for u in used):
                    words = {u.value for u in used if u.kind == "String"}
                    out[command] = words | {text for key, text in _config_texts(config) if key in words}
                break
    return out


def _config_texts(table: dict) -> "Iterator[tuple[str, str]]":
    for key, value in table.items():
        if isinstance(value, dict):
            yield from _config_texts(value)
        elif isinstance(value, str):
            yield key, value


def _bound(root) -> "Iterator[tuple[str, object]]":
    """(name, value) of every name bound under `root`; None for a value that is
    not a plain expression of its own (a parameter, a loop, one call for many)."""
    for n in lua_ast.walk(root):
        names, values = [], []
        if n.kind == "Local":
            names, values = n.names, n.values
            if not values:
                continue                    # `local r` alone: what is assigned later decides
        elif n.kind == "Assign":
            names, values = [t.name if t.kind == "Name" else None for t in n.targets], n.values
        elif n.kind == "Forin":
            names = n.names
        elif n.kind == "Fornum":
            names = [n.var]
        elif n.kind == "Function":
            names = n.params
        elif n.kind == "LocalFunction":
            names = [n.name]
        for i, name in enumerate(names):
            if name is not None:
                yield name, values[i] if len(names) == len(values) else None


def _check_tests(file: str, ast, answers: "dict[str, set[str]]") -> "list[dict]":
    out: "list[dict]" = []
    functions = [n for n in lua_ast.walk(ast) if n.kind == "Function"]
    # The fake server is a parameter: test("...", function(s) ... end).
    servers = {name for f in functions for name in f.params} - {name for name, value in _bound(ast) if value is not None}

    def drives(n, method: str) -> bool:
        return n is not None and n.kind == "Method" and n.name == method and n.obj.kind == "Name" and n.obj.name in servers

    for n in lua_ast.walk(ast):
        name = lua_ast.string_value(n.args[0]) if drives(n, "stub") and n.args else None
        if name in _KIT_SENDS and not any(f["message"].startswith(f"The stub of {name} ") for f in out):
            out.append(_finding("test-stubs-events", "medium", file, n.line,
                                f"The stub of {name} hides what the server refuses: these tests can pass while nothing "
                                "reaches the player.",
                                's:messages({kind = "ui.emit", to = "s1"}) returns what was sent; remove the stub.', _KIT))

    sessions = {lua_ast.string_value(n.value) for n in lua_ast.walk(ast)
                if n.kind == "Field" and n.named and lua_ast.string_value(n.key) == "session"} - {None}
    for call in lua_ast.walk(ast):
        if call.kind != "Call" or lua_ast.dotted(call.func) not in ("test", "test.case") or len(call.args) < 2:
            continue
        title, case = lua_ast.string_value(call.args[0]) or "", call.args[1]
        if case.kind != "Function" or "console" in title.lower():
            continue
        inside = list(lua_ast.walk(case))
        words = {n.value for n in inside if n.kind == "String"}
        told = set()
        for n in inside:
            if not drives(n, "command") or len(n.args) != 2 or n.args[1].kind != "Table" or not n.args[1].fields:
                continue
            command, first = lua_ast.string_value(n.args[0]), n.args[1].fields[0]
            if (command not in answers or command in told or first.named
                    or lua_ast.string_value(first.value) not in sessions or words & answers[command]):
                continue
            told.add(command)
            out.append(_finding("test-command-as-console", "medium", file, n.line,
                                f"s:command(\"{command}\", ...) without a third argument runs as the console, which "
                                f"{command} turns away: the test never reaches the player's part.",
                                'Pass the player: s:command(name, {"s1"}, {name = "Ada", console = false}).', _KIT))

    def result_field(n, line: int, read: str) -> None:
        field = lua_ast.string_value(n.key)
        out.append(_finding("test-ui-result", "medium", file, line,
                            f"{read}.{field} is always nil: s:ui returns {{ok, result}} or {{ok, code, message}}.",
                            f"Read {read}.result.{field}.", _KIT))

    written = {id(t) for n in lua_ast.walk(ast) if n.kind == "Assign" for t in n.targets}
    reads = [n for n in lua_ast.walk(ast) if n.kind == "Index" and id(n) not in written
             and lua_ast.string_value(n.key) not in _UI_ANSWER | {None}]
    for n in reads:
        if drives(n.obj, "ui"):
            result_field(n, n.line, "s:ui(...)")
    for f in functions:
        bound: "dict[str, list]" = {}
        for name, value in _bound(f.body):
            bound.setdefault(name, []).append(value)
        own = {name for n in lua_ast.walk(f.body, skip_functions=True) if n.kind == "Local" for name in n.names}
        under = {id(n) for n in lua_ast.walk(f.body)}
        for name in sorted(own):
            if bound.get(name) and all(drives(value, "ui") for value in bound[name]):
                first = next((n for n in reads if id(n) in under and n.obj.kind == "Name" and n.obj.name == name), None)
                if first is not None:
                    result_field(first, first.line, name)
    return out


def check(files: "list[dict]") -> "list[dict]":
    """Findings for one resource: [{name, content}], names relative to its folder."""
    text = {(f.get("name") or "").replace("\\", "/"): f.get("content") or "" for f in files or []}
    out: "list[dict]" = []
    for name in text:
        if name.rsplit("/", 1)[-1].lower() in ("fxmanifest.lua", "__resource.lua"):
            out.append(_error("sixm-fivem-manifest", name, None, "This is a FiveM manifest.",
                              "Write resource.toml and remove it.", "developers/from-fivem.md"))
    parsed = {}
    for name, content in text.items():
        if name.endswith(".toml"):
            try:
                parsed[name] = tomllib.loads(content)
            except tomllib.TOMLDecodeError as e:
                out.append(_error("sixm-toml", name, None, f"Not valid TOML: {e}", "Fix the TOML syntax."))
    if "resource.toml" not in text:
        return out + [_error("sixm-no-manifest", "resource.toml", None, "The resource has no resource.toml.",
                             "Write the manifest.")]
    manifest = parsed.get("resource.toml")
    if manifest is None:
        return out
    head = manifest.get("resource") if isinstance(manifest.get("resource"), dict) else {}

    def bad(message: str, fix: str) -> None:
        out.append(_error("sixm-manifest", "resource.toml", None, message, fix))

    resource = str(head.get("id") or "")
    if not (3 <= len(resource) <= 64 and _ID.fullmatch(resource)):
        bad(f"id '{resource}' is not valid.", 'Lower-case parts such as "forge.taxi".')
    if not _VERSION.fullmatch(str(head.get("version") or "")):
        bad("version must be MAJOR.MINOR.PATCH.", 'For example "1.0.0".')
    scripts = head.get("scripts") if isinstance(head.get("scripts"), list) else []
    if not scripts:
        bad("scripts is empty.", 'List the Lua files in order: ["main.lua"].')
    for s in scripts:
        if s not in text:
            bad(f"scripts lists {s}, which does not exist.", "Write the file or remove the entry.")
        elif str(s).rsplit("/", 1)[-1] == "test.lua":
            bad("test.lua is listed in scripts.", "The server must not run the tests: remove it.")
    if head.get("config") and head["config"] not in text:
        bad(f"config names {head['config']}, which does not exist.", "Write the file or remove the line.")

    use, tests, answers = _Lua(), None, {}
    for name, content in text.items():
        base = name.rsplit("/", 1)[-1]
        if not name.endswith(".lua") or base == "fxmanifest.lua":
            continue
        try:
            ast = lua_ast.parse(content)
        except (lua_ast.LuaSyntaxError, RecursionError):
            continue  # lua_lint owns syntax
        if base == "test.lua":
            tests = (name, ast) if name == "test.lua" else tests
            continue
        out += _check_lua(name, ast, use)
        answers.update(_console_answers(ast, parsed.get(str(head.get("config") or ""), {})))
    if tests:
        out += _check_tests(*tests, answers)

    # A name that comes from a variable is wrong for certain only when nothing
    # in the resource could make an online.* one.
    known = use.words | {t for c in parsed.values() for _, t in _config_texts(c)}
    could_be = any(w.startswith("online.") for w in known)
    for file, line, event in use.ui_sends:
        if not (_UI_SEND_NAME.fullmatch(event) if event is not None else could_be):
            out.append(_error("ui-send-own-event", file, line,
                              "msix.ui.send takes SixM's own online.* events only: the server refuses "
                              + (f"'{event}'" if event else "every name used here") + " and the page never gets it.",
                              f'Use msix.ui.emit({{to = session, name = "{resource}.changed", data = data}}) with the '
                              'permission "ui.events".', "reference/msix.ui.md"))

    wanted = [p for p in head.get("permissions") or [] if isinstance(p, str)]
    cat = catalogue()
    for permission, (file, line, function) in sorted(use.permissions.items()):
        if permission not in wanted and permission not in use.asked:
            out.append(_error("sixm-missing-permission", file, line,
                              f"{function} needs the permission '{permission}', which resource.toml does not request.",
                              f'Add "{permission}" to permissions and to the [grants] line.',
                              "developers/commands-and-permissions.md"))
    for permission in wanted:
        if permission not in cat["permissions"] | cat["baseline"]:
            out.append(_finding("sixm-unknown-permission", "high", "resource.toml", None,
                                f"'{permission}' is not a SixM permission.", "Remove it.", "reference/permissions.md"))
        elif permission not in use.permissions and permission not in cat["baseline"] and not use.dynamic:
            out.append(_finding("sixm-unused-permission", "low", "resource.toml", None,
                                f"'{permission}' is requested but no call needs it.", "Remove it.",
                                "developers/commands-and-permissions.md"))
    needs = manifest.get("dependencies") if isinstance(manifest.get("dependencies"), dict) else {}
    for other in sorted(use.calls_out - set(needs)):
        out.append(_error("sixm-undeclared-dependency", "resource.toml", None,
                          f"The code calls {other}, which is not under [dependencies].",
                          f'Add "{other}" = "^1.0".', "developers/exports.md"))
    client = manifest.get("client") if isinstance(manifest.get("client"), dict) else {}
    pages = [str(p).strip("/") for p in client.get("ui") or []]
    for folder in pages:
        out += _check_page(folder, text, resource)
    for folder in sorted({"/".join(n.split("/")[:2]) for n in text if n.startswith("ui/") and n.count("/") >= 2} - set(pages)):
        out.append(_finding("sixm-page-not-sent", "high", "resource.toml", None,
                            f"{folder} is not listed in [client] ui, so players never get it.",
                            f'Add ui = ["{folder}"] under [client].', "developers/client-content.md"))
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    return sorted(out, key=lambda f: (order[f["severity"]], f["file"], f["line"] or 0))
