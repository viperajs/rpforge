"""Refresh data/framework_contracts.json: what QBCore, Qbox and ESX send to a
client, and which tables their resources create.

    python3 tools/framework_corpus.py clone /path/to/corpus
    python3 tools/sync_framework_contracts.py /path/to/corpus

Reads the official resources at the commits docs/framework-research/
sources.tsv pins (a clone at another commit is refused) and writes

  * events: per framework, the events its core sends from the server
    (from_server) and those of them that some official resource also fires on
    the client itself (on_the_client): a script hears the second kind with
    AddEventHandler alone;
  * imports: the events that the files a manifest may load from another
    resource ('@es_extended/imports.lua') register in the script that loads
    them. Every file native_check.IMPORTS knows, also with no event;
  * tables: every table an official resource creates. A script's own CREATE
    TABLE IF NOT EXISTS changes nothing where one of them is already there.

Names only, no code of the resources. Nothing of them is run: the Lua is
parsed, the SQL is read. Prints what changed since the last sync. The app
reads the committed file and downloads nothing.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Iterator, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import framework_corpus  # noqa: E402
import lua_ast  # noqa: E402
import native_check  # noqa: E402
import sql_columns  # noqa: E402
from lua_ast import call_name, final_name, is_call, string_value, walk  # noqa: E402
from security_scan import Manifest  # noqa: E402

OUT = HERE.parent / "data" / "framework_contracts.json"

# framework -> (its repositories' owner, its core resource, its events' names)
FRAMEWORKS = {
    "QBCore": ("qbcore-framework", "qbcore-framework/qb-core", ("QBCore:",)),
    "Qbox": ("Qbox-project", "Qbox-project/qbx_core", ("QBCore:", "qbx_core:")),
    "ESX": ("esx-framework", "esx-framework/esx_core/[core]/es_extended", ("esx:",)),
}
# Used with every framework: what these fire on a client is heard everywhere.
SHARED_OWNERS = ("overextended", "communityox")

_SEND = frozenset({"TriggerClientEvent", "TriggerLatentClientEvent"})
REGISTER = frozenset({"RegisterNetEvent", "RegisterServerEvent", "SecureNetEvent"})


def _lua(folder: Path) -> "Iterator[tuple[str, lua_ast.Node]]":
    for path in sorted(folder.rglob("*.lua")):
        if ".git" in path.parts or path.name == "fxmanifest.lua":
            continue
        try:
            yield path.relative_to(folder).as_posix(), lua_ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except (lua_ast.LuaSyntaxError, RecursionError):
            continue


def _functions(tree) -> "Iterator[tuple[Optional[str], lua_ast.Node]]":
    """(last part of its name, function) of every named function."""
    for n in walk(tree):
        if n.kind == "LocalFunction":
            yield n.name, n.func
        elif n.kind in ("FunctionDecl", "Assign"):
            target = n.target if n.kind == "FunctionDecl" else n.targets[0]
            func = n.func if n.kind == "FunctionDecl" else (n.values[0] if n.values else None)
            if func is not None and func.kind == "Function":
                yield (target.name if target.kind == "Name" else string_value(target.key) if target.kind == "Index"
                       else None), func


def sent_by(core: Path) -> "set[str]":
    """The literal events a core sends to clients: with TriggerClientEvent, or
    with a function of its own that hands its first argument on as the event's
    name (ESX's xPlayer.triggerEvent)."""
    trees = [tree for _, tree in _lua(core)]
    senders = set(_SEND)
    for tree in trees:
        for name, func in _functions(tree):
            if name and func.params and any(
                    is_call(c) and call_name(c) in _SEND and c.args and c.args[0].kind == "Name"
                    and c.args[0].name == func.params[0] for c in walk(func.body)):
                senders.add(name)
    return {string_value(c.args[0]) for tree in trees for c in walk(tree)
            if is_call(c) and final_name(c) in senders and c.args and string_value(c.args[0])}


def fired_on_a_client(owner: Path) -> "set[str]":
    """The literal events a client or shared script of the owner's resources
    fires with TriggerEvent."""
    names: "set[str]" = set()
    for manifest_path in sorted(owner.rglob("fxmanifest.lua")):
        manifest = Manifest(manifest_path.read_text(encoding="utf-8", errors="replace"))
        for name, tree in _lua(manifest_path.parent):
            if manifest.role_of(name) == "server":
                continue
            names.update(string_value(c.args[0]) for c in walk(tree)
                         if is_call(c) and call_name(c) == "TriggerEvent" and c.args and string_value(c.args[0]))
    return names


def registered_in(tree) -> "set[str]":
    return {string_value(c.args[0]) for c in walk(tree)
            if is_call(c) and final_name(c) in REGISTER and c.args and string_value(c.args[0])}


def created_tables(root: Path) -> "set[str]":
    names: "set[str]" = set()
    for owner, _, _ in FRAMEWORKS.values():
        for path in sorted((root / owner).rglob("*")):
            if path.suffix in (".sql", ".lua") and ".git" not in path.parts and path.is_file():
                names |= sql_columns.created(path.read_text(encoding="utf-8", errors="replace"))
    return names


def build(root: Path) -> dict:
    shared = set().union(*(fired_on_a_client(root / owner) for owner in SHARED_OWNERS))
    events = {}
    every = {framework: {e for e in sent_by(root / core) if e.startswith(prefixes)}
             for framework, (_, core, prefixes) in FRAMEWORKS.items()}
    for framework, (owner, _, prefixes) in FRAMEWORKS.items():
        local = {e for e in fired_on_a_client(root / owner) | shared if e.startswith(prefixes)}
        events[framework] = {"from_server": sorted(every[framework]),
                             "on_the_client": sorted(local & set().union(*every.values()))}
    imports = {}
    for path in sorted(native_check.IMPORTS):
        resource, _, file = path[1:].partition("/")
        found = [p for owner in sorted(root.iterdir()) if owner.is_dir() for p in sorted(owner.rglob(resource))
                 if p.is_dir()]
        names: "set[str]" = set()
        for folder in found:
            target = next((p for p in folder.rglob("*.lua")
                           if p.relative_to(folder).as_posix().lower() == file.lower()), None)
            if target is not None:
                names |= registered_in(lua_ast.parse(target.read_text(encoding="utf-8", errors="replace")))
        imports[path] = sorted(names)
    return {"events": events, "imports": imports, "tables": sorted(created_tables(root))}


def checked_sources(root: Path) -> "list[dict]":
    """The pinned repositories the lists are read from, each verified to be at
    its commit."""
    owners = {owner for owner, _, _ in FRAMEWORKS.values()} | set(SHARED_OWNERS)
    rows = sorted({(r["repo"], r["commit"]) for r in framework_corpus.sources() if r["repo"].split("/")[0] in owners})
    for repo, commit in rows:
        head = subprocess.run(["git", "-C", str(root / repo), "rev-parse", "HEAD"], capture_output=True,
                              text=True).stdout.strip()
        if head != commit:
            raise SystemExit(f"{repo} is at {head[:9] or 'nothing'}, pinned is {commit[:9]}: run "
                             "`tools/framework_corpus.py clone` into an empty folder")
    return [{"repo": repo, "commit": commit} for repo, commit in rows]


def _flat(data: dict) -> "set[str]":
    return ({f"{fw} {kind}: {e}" for fw, kinds in data.get("events", {}).items() for kind, es in kinds.items() for e in es}
            | {f"{path} registers {e}" for path, es in data.get("imports", {}).items() for e in es}
            | {f"table {t}" for t in data.get("tables", [])})


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    root = Path(sys.argv[1]).resolve()
    data = {"sources": checked_sources(root), **build(root)}
    old = _flat(json.loads(OUT.read_text(encoding="utf-8"))) if OUT.exists() else set()
    new = _flat(data)
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{sum(len(e['from_server']) for e in data['events'].values())} events, {len(data['tables'])} tables")
    print("\n".join([f"+ {n}" for n in sorted(new - old)] + [f"- {n}" for n in sorted(old - new)])
          or "no change since the last sync")
    return 0


if __name__ == "__main__":
    sys.exit(main())
