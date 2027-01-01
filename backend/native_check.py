"""Calls to FiveM natives that do not exist, or not on the script's side
(2026-12-30).

A native is a plain Lua global: a name nobody defines is nil, and the call
errors when that line runs ("attempt to call a nil value"). Nothing checked
for it: generated/rpf_bankheist/client.lua called SetTextProminent, which is
no native, and its report said PASS; DropPlayer in a client script and
PlayerPedId in a server script passed as well.

Two findings, for security_scan (the paid pipeline) and script_checker (the
free one):

  * native-unknown: a direct call of a global CamelCase name that is no
    native, no older name of one, no function of FiveM's Lua runtime and is
    defined nowhere in the resource;
  * native-wrong-side: a client-only native in a server script, or a
    server-only one in a client script, by the manifest's roles. Never in a
    file both sides run.

The names and sides are data/natives_gta5.json (tools/sync_natives.py). A
native newer than that file is unknown to it: sync again when FiveM adds
some.

A false finding is worse than a missed one: it spends the one correction a
paid build has. So a name is left alone when anything could define it — a
local, a parameter, a test for it (`if Foo then`), another resource's file in
the manifest, globals made at runtime, a file that does not parse or was not
sent — and nothing is judged without fxmanifest.lua, in a script it does not
load, or in a RedM resource.

Pure: reads one committed file, runs nothing, linear in the code.
"""
from __future__ import annotations

import difflib
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Iterable, NamedTuple, Optional

from lua_ast import call_name, string_value, walk

DATA = Path(__file__).resolve().parent / "data" / "natives_gta5.json"

UNKNOWN = "native-unknown"
WRONG_SIDE = "native-wrong-side"

# The globals FiveM's Lua runtime defines beside the natives (citizenfx/fivem,
# data/shared/citizen/scripting/lua/scheduler.lua). Some are the names of
# natives too: Wait is a client native on paper and works on both sides.
RUNTIME = frozenset({
    "Wait", "CreateThread", "SetTimeout", "ClearTimeout", "AddEventHandler", "RemoveEventHandler",
    "RegisterNetEvent", "RegisterServerEvent", "TriggerEvent", "TriggerClientEvent", "TriggerLatentClientEvent",
    "TriggerServerEvent", "TriggerLatentServerEvent", "GetPlayers", "GetPlayerIdentifiers", "GetPlayerTokens",
    "GetPlayerEP", "PerformHttpRequest", "PerformHttpRequestAwait", "RconPrint", "RconLog",
    "RegisterNUICallback", "RegisterNuiCallback", "SendNUIMessage", "Entity", "Player",
})

# The functions other resources' files put into a script that loads them
# through the manifest. A file that is not listed here may define anything.
IMPORTS = {
    "@ox_lib/init.lua": frozenset({"SetInterval", "ClearInterval", "GetActivePlayers", "GetGamePool"}),
    "@oxmysql/lib/mysql.lua": frozenset(),
    "@mysql-async/lib/mysql.lua": frozenset(),
    "@es_extended/imports.lua": frozenset({"OnPlayerData"}),
    "@es_extended/locale.lua": frozenset({"Translate", "TranslateCap"}),
    "@esx_lib/imports.lua": frozenset({"Noop"}),
    "@qb-core/shared/locale.lua": frozenset(),
    "@qbx_core/shared/locale.lua": frozenset(),
    "@qbx_core/modules/lib.lua": frozenset(),
    "@qbx_core/modules/playerdata.lua": frozenset(),
}

# The same for a file taken with require or lib.load: these return their value
# and make no global. Any other '@other.module' may.
_MODULES = re.compile(r"@ox_lib\b|@qbx_core\.modules\.(?:hooks|logger|lib|playerdata)(?:\.lua)?\Z", re.IGNORECASE)

_WORD = re.compile(r"[A-Za-z_]\w*")
_NAME_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
_REDM = re.compile(r"^[ \t]*rdr3_warning\b", re.MULTILINE)
# What manifest-game-invalid asks to change to 'gta5' is still a FiveM resource.
_FIVEM_GAMES = frozenset({"gta5", "gtav", "gta", "fivem"})
_GLOBAL_TABLES = frozenset({"_G", "_ENV"})
_CODE_LOADERS = frozenset({"load", "loadstring"})
_SIDES = {"client": frozenset({"client"}), "server": frozenset({"server"}), "shared": frozenset({"client", "server"})}
_BOTH = _SIDES["shared"]

CLOSE = 0.8               # how alike a suggested name must be (difflib's ratio)
MAX_SUGGESTIONS = 25      # looked up in one check; each one reads the whole list
MAX_OTHER_LINES = 5       # named in one finding


class Finding(NamedTuple):
    rule: str
    file: str
    line: int
    name: str
    message: str


class Result(NamedTuple):
    findings: "list[Finding]"
    partial: int   # names left alone only because not every script was sent


@lru_cache(maxsize=1)
def _data() -> "tuple[dict[str, str], dict[str, str]]":
    data = json.loads(DATA.read_text(encoding="utf-8"))
    return data["natives"], data["aliases"]


def side_of(name: str) -> Optional[str]:
    """client, server or shared for a native or an older name of one; None
    for anything else."""
    natives, aliases = _data()
    return natives.get(name) or natives.get(aliases.get(name, ""))


@lru_cache(maxsize=1)
def _by_lower_case() -> "dict[str, str]":
    natives, aliases = _data()
    return {n.lower(): n for n in (*aliases, *natives)}


def _is_camel_case(name: str) -> bool:
    """SetTextProminent; not DO_THING, dothing, N_0x25fb or Some_Thing."""
    return "A" <= name[:1] <= "Z" and name.isalnum() and name != name.upper()


def _alike(a: str, b: str) -> bool:
    """Net and Network, Coordinates and Coords, Armor and Armour; not Position
    and Rotation, not Set and Get."""
    a, b = a.lower(), b.lower()
    shorter = min(len(a), len(b))
    prefix = next((i for i in range(shorter) if a[i] != b[i]), shorter)
    return (prefix >= 4 or (prefix == shorter and shorter >= 3)
            or a == b or difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= CLOSE)


def _says_the_same(name: str, native: str) -> bool:
    """Whether the two names differ in spelling only: one of them may have a
    word more, but no word of one stands where the other has a different one."""
    words, others = _NAME_WORD.findall(name), _NAME_WORD.findall(native)
    return (all(any(_alike(w, o) for o in others) for w in words)
            or all(any(_alike(o, w) for w in words) for o in others))


def closest(name: str, side: str) -> Optional[str]:
    """The native a misspelled name most likely means, among those that run
    on `side`; None when nothing is close."""
    def runs(candidate: str) -> bool:
        return side == "shared" or side_of(candidate) in (side, "shared")

    same = _by_lower_case().get(name.lower())
    if same and runs(same):
        return same
    matcher = difflib.SequenceMatcher(None, "", name, autojunk=False)
    best, best_ratio = None, CLOSE
    for candidate in _data()[0]:
        if candidate[0] != name[0] or not runs(candidate):
            continue
        matcher.set_seq1(candidate)
        if (matcher.real_quick_ratio() >= best_ratio and matcher.quick_ratio() >= best_ratio
                and (ratio := matcher.ratio()) >= best_ratio and (best is None or ratio > best_ratio)
                and _says_the_same(name, candidate)):
            best, best_ratio = candidate, ratio
    return best


class _File:
    """What one Lua file calls, and which names something in it may define."""

    def __init__(self, f, role: Optional[str]):
        self.name: str = f.name
        self.role = role
        self.calls: "dict[str, list[int]]" = {}   # a name called directly -> its lines
        self.locals: "set[str]" = set()
        self.mentions: "set[str]" = set()         # globals it defines, tests or hands on
        self.makes_globals = False                # under names that cannot be read here
        self.asks_side = False
        if f.ast is None:
            self.mentions = set(_WORD.findall(f.content))
        else:
            self._read(f.ast)

    @property
    def sides(self) -> "frozenset[str]":
        return _SIDES.get(self.role or "", _BOTH)

    def _read(self, ast) -> None:
        names: "list" = []
        settled: "set[int]" = set()   # Name nodes whose part is known: the callee, the `_G` of `_G.Foo`
        for n in walk(ast):
            kind = n.kind
            if kind == "Name":
                names.append(n)
            elif kind == "Local":
                self.locals.update(n.names)
            elif kind == "LocalFunction":
                self.locals.add(n.name)
            elif kind == "Function":
                self.locals.update(n.params)
            elif kind == "Fornum":
                self.locals.add(n.var)
            elif kind == "Forin":
                self.locals.update(n.names)
            elif kind == "Index" and n.obj.kind == "Name" and n.obj.name in _GLOBAL_TABLES:
                settled.add(id(n.obj))
                if n.key.kind == "String":
                    self.mentions.add(n.key.value)
            elif kind == "Assign":
                self.makes_globals = self.makes_globals or any(
                    t.kind == "Index" and t.obj.kind == "Name" and t.obj.name in _GLOBAL_TABLES
                    and t.key.kind != "String" for t in n.targets)
            elif kind == "Call":
                self._call(n, settled)
        for n in names:
            if id(n) in settled:
                continue
            if n.name in _GLOBAL_TABLES:
                self.makes_globals = True   # handed on, or replaced: it can be filled anywhere
            else:
                self.mentions.add(n.name)
        self.makes_globals = self.makes_globals or "_ENV" in self.locals
        self.asks_side = "IsDuplicityVersion" in self.calls or "IsDuplicityVersion" in self.mentions
        self.mentions -= self.locals

    def _call(self, n, settled: "set[int]") -> None:
        if n.func.kind == "Name":
            settled.add(id(n.func))
            self.calls.setdefault(n.func.name, []).append(n.line)
            if n.func.name in _CODE_LOADERS:
                self.makes_globals = True
            elif n.func.name in ("rawget", "rawset") and len(n.args) > 1 and n.args[0].kind == "Name" \
                    and n.args[0].name in _GLOBAL_TABLES:
                key = string_value(n.args[1])
                if key is not None:
                    settled.add(id(n.args[0]))
                    self.mentions.add(key)
                elif n.func.name == "rawget":
                    settled.add(id(n.args[0]))
        if n.args and call_name(n) in ("require", "lib.require", "lib.load"):
            module = (string_value(n.args[0]) or "").replace("/", ".")
            if module.startswith("@") and not _MODULES.match(module):
                self.makes_globals = True   # another resource's file, run in this one


def is_fivem(manifest) -> bool:
    return (all(value.strip().lower() in _FIVEM_GAMES for value, _ in manifest.games)
            and not _REDM.search(manifest.content))


def _imports(manifest) -> "tuple[dict[str, set[str]], set[str]]":
    """(side -> the functions the manifest's '@other/…' files define there,
    the sides on which one of them may define anything)."""
    known: "dict[str, set[str]]" = {"client": set(), "server": set()}
    unsure: "set[str]" = set()
    for path, role in manifest.imports:
        defines = IMPORTS.get(path.lower())
        for side in _SIDES[role]:
            if defines is None:
                unsure.add(side)
            else:
                known[side] |= defines
    return known, unsure


def missing_sides(manifest, names: "Iterable[str]", whole: bool) -> "set[str]":
    """The sides that load a script which was not sent, as far as the manifest
    tells: a path that is not among the files or, unless the files are the
    whole resource, any pattern."""
    sent = {n.lower() for n in names}
    sides: "set[str]" = set()
    for pattern, role in manifest.patterns:
        path = pattern.lower().replace("\\", "/")
        if any(c in path for c in "*?["):
            missing = not whole and not path.endswith((".js", ".ts", ".dll"))
        else:
            missing = path.endswith(".lua") and path not in sent
        if missing:
            sides |= _SIDES[role]
    return sides


def other_lines(lines: "list[int]") -> str:
    rest = sorted(set(lines) - {lines[0]})
    if not rest:
        return ""
    more = f" and {len(rest) - MAX_OTHER_LINES} more" if len(rest) > MAX_OTHER_LINES else ""
    return f" Also on line{'s' if len(rest) > 1 else ''} {', '.join(map(str, rest[:MAX_OTHER_LINES]))}{more}."


def judge(lua_files: "Iterable", manifest, whole: bool = True) -> Result:
    """The two rules over a resource's Lua files (objects with .name, .content
    and .ast, None when it does not parse). `manifest` is security_scan's
    Manifest or None. `whole` says the files are everything the resource has;
    False when it is only what a visitor pasted."""
    if manifest is None or not is_fivem(manifest):
        return Result([], 0)
    lua_files = [f for f in lua_files if f.name.lower() not in ("fxmanifest.lua", "__resource.lua")]
    files = [_File(f, manifest.role_of(f.name)) for f in lua_files]
    defined = set().union(*(f.mentions for f in files)) if files else set()
    imported, unsure = _imports(manifest)
    for f in files:
        if f.makes_globals:
            unsure |= f.sides
    missing = missing_sides(manifest, (f.name for f in files), whole)

    findings: "list[Finding]" = []
    partial = suggestions = 0
    for f in files:
        if f.role is None or f.sides & unsure:
            continue
        given = RUNTIME.union(*(imported[side] for side in f.sides))
        for name, lines in f.calls.items():
            if name in f.locals or name in defined or name in given:
                continue
            side = side_of(name)
            if side is None:
                if not _is_camel_case(name):
                    continue
                if f.sides & missing:
                    partial += 1
                    continue
                near = None
                if suggestions < MAX_SUGGESTIONS:
                    suggestions += 1
                    near = closest(name, f.role)
                findings.append(Finding(UNKNOWN, f.name, lines[0], name, (
                    f"`{name[:80]}` is not a FiveM native and nothing in this resource defines it, so the call errors "
                    f"when this line runs.{f' The closest native is `{near}`.' if near else ''}{other_lines(lines)}")))
            elif f.role != "shared" and side not in (f.role, "shared") and not f.asks_side:
                findings.append(Finding(WRONG_SIDE, f.name, lines[0], name, (
                    f"`{name}` exists only on the {side}, and fxmanifest.lua loads this file on the {f.role}, so the "
                    f"call errors when this line runs.{other_lines(lines)}")))
    findings.sort(key=lambda x: (x.file, x.line, x.name))
    return Result(findings, partial)
