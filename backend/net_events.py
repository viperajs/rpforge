"""Framework events a client script listens for but never hears (2027-01-01).

FiveM drops an event that comes from the server unless a script of the same
resource named it with RegisterNetEvent ("event … was not safe for net").
AddEventHandler alone hears only what is fired on the client itself.
generated/rpf_hud listened for QBCore:Client:OnPlayerLoaded that way, so a
player's saved HUD settings were never asked for; the FiveM-Forge trial
(2026-12-30) saw the event being dropped.

One finding, net-event-not-registered: a client script adds a handler for an
event its framework's core sends from the server, and nothing the client runs
registers it.

Which events those are is data/framework_contracts.json, read out of the
official resources (tools/sync_framework_contracts.py), never a guess: an
event any official client script also fires locally is left alone for that
framework (Qbox's qbx_core fires QBCore:Client:OnPlayerLoaded itself).

It stays quiet when anything might register or fire the event: its name
stands anywhere else in the client's code, a RegisterNetEvent whose name
cannot be read, another resource's file in the manifest that is not known, a
script that does not parse or was not sent. Nothing is judged without
fxmanifest.lua, in a file both sides run, or in a RedM resource.

Pure: reads one committed file, runs nothing, linear in the code.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Iterable, NamedTuple, Optional

import native_check
from lua_ast import call_name, final_name, is_call, string_value, walk

DATA = Path(__file__).resolve().parent / "data" / "framework_contracts.json"

RULE = "net-event-not-registered"
CORES = {"QBCore": "qb-core", "Qbox": "qbx_core", "ESX": "es_extended"}
_REGISTER = frozenset({"RegisterNetEvent", "RegisterServerEvent", "SecureNetEvent"})
_REQUIRE = frozenset({"require", "lib.require", "lib.load"})
_OX_LIB = re.compile(r"@ox_lib\b", re.IGNORECASE)


class Finding(NamedTuple):
    rule: str
    file: str
    line: int
    message: str


@lru_cache(maxsize=1)
def contracts() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def frameworks(framework: Optional[str], signals: "Iterable[str]", manifest) -> "set[str]":
    """The frameworks a resource runs on: the one it was asked for and those
    its manifest depends on; what its code calls (signals, lower-case names)
    only when neither says."""
    by_name = {name.lower(): name for name in CORES}
    found = {by_name[framework.strip().lower()]} if framework and framework.strip().lower() in by_name else set()
    if manifest is not None:
        declared = {d.lower() for d in manifest.dependencies}
        found |= {name for name, core in CORES.items() if core in declared or manifest.imports_resource(core)}
    return found or ({by_name[s] for s in signals if s in by_name} if not framework else set())


def _import_path(module: str) -> str:
    """'@qbx_core.modules.playerdata' -> '@qbx_core/modules/playerdata.lua'."""
    path = module.lower().removesuffix(".lua").replace(".", "/")
    return path + ".lua"


def _registered(tree, seen: "set[str]") -> bool:
    """Adds to `seen` every string of a client script that is not the name in
    an AddEventHandler call, and the events its imports register. True when
    something here may register any event."""
    handlers: "set[int]" = set()
    for n in walk(tree):
        if is_call(n) and n.args:
            first = string_value(n.args[0])
            if call_name(n) == "AddEventHandler" and first is not None:
                handlers.add(id(n.args[0]))
            elif final_name(n) in _REGISTER and first is None:
                return True
            elif call_name(n) in _REQUIRE and (first or "").startswith("@") and not _OX_LIB.match(first):
                events = contracts()["imports"].get(_import_path(first))
                if events is None:
                    return True
                seen.update(events)
        elif n.kind == "String" and id(n) not in handlers:
            seen.add(n.value)
    return False


def judge(lua_files: "Iterable", manifest, used: "set[str]") -> "list[Finding]":
    """The rule over a resource's Lua files (objects with .name and .ast, None
    when it does not parse). `used`: see frameworks()."""
    if manifest is None or not used or not native_check.is_fivem(manifest):
        return []
    data = contracts()
    sent = {e: fw for fw in sorted(used) for e in data["events"][fw]["from_server"]}
    for fw in used:
        for event in data["events"][fw]["on_the_client"]:
            sent.pop(event, None)
    files = [(f, manifest.role_of(f.name)) for f in lua_files if f.name.lower() not in ("fxmanifest.lua", "__resource.lua")]
    handled: "list[tuple]" = []
    for f, role in files:
        if role != "client" or f.ast is None:
            continue
        lines: "dict[str, list[int]]" = {}
        for n in walk(f.ast):
            if n.kind == "Call" and call_name(n) == "AddEventHandler" and n.args:
                event = string_value(n.args[0])
                if event in sent:
                    lines.setdefault(event, []).append(n.line)
        handled.extend((f.name, event, at) for event, at in lines.items())
    if not handled:
        return []

    seen: "set[str]" = set()
    for path, role in manifest.imports:
        if role != "server":
            events = data["imports"].get(path.lower())
            if events is None:
                return []
            seen.update(events)
    if "client" in native_check.missing_sides(manifest, (f.name for f, _ in files), whole=True):
        return []
    for f, role in files:
        if role != "server" and (f.ast is None or _registered(f.ast, seen)):
            return []
    return [Finding(RULE, name, at[0], (
                f"`{event}` is sent from {CORES[sent[event]]}'s server, and this resource only adds a handler for it: "
                "without RegisterNetEvent FiveM drops the event (\"was not safe for net\"), so the handler never "
                f"runs.{native_check.other_lines(at)}"))
            for name, event, at in handled if event not in seen]
