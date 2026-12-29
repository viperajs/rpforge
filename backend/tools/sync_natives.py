"""Refresh data/natives_gta5.json, the list of natives native_check.py knows.

    python3 tools/sync_natives.py /path/to/folder

Fetches two repositories into that folder at the commits pinned below (a
clone already there at that commit is used as it is) and writes

  * data/natives_gta5.json: every GTA V and CFX native a Lua script can call
    -> the side it runs on (client, server or shared), and the older names
    FiveM still accepts -> the native each one stands for;
  * data/NATIVES_GTA5_LICENSE.txt: the addon's licence and the commits.

Prints what was added, removed or moved to another side since the last sync,
so a review sees it. Only text is read: nothing from the clones is run. The
app reads the committed files and downloads nothing.

To update: set the two commits, run this, then tests/test_native_check.py and
`tools/framework_corpus.py scan` (its --rule native-unknown must stay empty).

Sources
  * overextended/fivem-lls-addon (MIT): library/natives/GTAV and
    library/natives/CFX-NATIVE, never RDR3. The line above each function says
    its side; `Old = New` lines are aliases.
  * citizenfx/natives, the source of docs.fivem.net/natives: the `aliases` in
    each page's header, and the few names the addon does not have yet. Names
    only, no text of the pages.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
OUT = DATA / "natives_gta5.json"
LICENSE_OUT = DATA / "NATIVES_GTA5_LICENSE.txt"

ADDON_REPO = "https://github.com/overextended/fivem-lls-addon"
ADDON_COMMIT = "407f24a4621334f8a683245cce746cd128f86b23"   # 2026-11-15
DOCS_REPO = "https://github.com/citizenfx/natives"
DOCS_COMMIT = "5a6e26227fc5e2f981e523605a51cdc44b73d326"    # 2026-12-15

FOLDERS = ("library/natives/GTAV", "library/natives/CFX-NATIVE")
SIDES = frozenset({"client", "server", "shared"})

# Declared in FiveM's own source and in neither repository yet:
# github.com/citizenfx/fivem, ext/native-decls/<name>.md. Drop a name once the
# addon has it.
EXTRA = {"SetPlayerName": "server"}

_SIDE = re.compile(r"^---\*\*`[^`]+` `([a-z]+)`\*\*")
_FUNCTION = re.compile(r"^function ([A-Za-z_]\w*)\(")
_ALIAS = re.compile(r"^([A-Za-z_]\w*) = ([A-Za-z_]\w*)\s*$")
_FRONT_MATTER = re.compile(r"\A\ufeff?---\r?\n(.*?)\r?\n---", re.DOTALL)
_HEADING = re.compile(r"^##\s+(\S+)", re.MULTILINE)
_ALIASES = re.compile(r"^aliases:\s*(\[.*\])", re.MULTILINE)


def lua_name(native: str) -> str:
    """The global FiveM gives a native (ext/natives/codegen_out_lua.lua):
    _DRAW_TEXT -> DrawText, 0x25FB… -> N_0x25fb…, _DRAW_LINE_2D -> DrawLine_2d."""
    name = native.lower().replace("0x", "n_0x")
    name = re.sub(r"_([a-z])", lambda m: m.group(1).upper(), name)
    return re.sub(r"([A-Za-z])", lambda m: m.group(1).upper(), name, count=1)


def _both(a: "str | None", b: str) -> str:
    return b if a in (None, b) else "shared"


def read_addon(root: Path) -> "tuple[dict[str, str], dict[str, str]]":
    """(native -> side, alias -> native) of the addon's GTA V and CFX files."""
    natives: "dict[str, str]" = {}
    aliases: "dict[str, str]" = {}
    for folder in FOLDERS:
        for path in sorted((root / folder).glob("*.lua")):
            side = None
            for line in path.read_text(encoding="utf-8").splitlines():
                if m := _SIDE.match(line):
                    side = m.group(1)
                elif m := _FUNCTION.match(line):
                    if side not in SIDES:
                        raise SystemExit(f"{path.name}: {m.group(1)} has no side above it; the addon's layout changed")
                    natives[m.group(1)] = _both(natives.get(m.group(1)), side)
                    side = None
                elif m := _ALIAS.match(line):
                    aliases[m.group(1)] = m.group(2)
    return natives, aliases


def read_docs(root: Path) -> "tuple[set[str], dict[str, str]]":
    """(every GTA V native, alias -> native) of citizenfx/natives."""
    natives: "set[str]" = set()
    aliases: "dict[str, str]" = {}
    for path in sorted(root.glob("[A-Z]*/*.md")):
        text = path.read_text(encoding="utf-8")
        front, heading = _FRONT_MATTER.match(text), _HEADING.search(text)
        if not front or not heading:
            raise SystemExit(f"{path.name}: not a native's page; the repository's layout changed")
        name = lua_name(heading.group(1).replace("\\", ""))
        natives.add(name)
        if m := _ALIASES.search(front.group(1)):
            for alias in json.loads(m.group(1)):
                aliases.setdefault(lua_name(alias), name)
    return natives, aliases


def build(addon: Path, docs: Path) -> dict:
    natives, aliases = read_addon(addon)
    doc_natives, doc_aliases = read_docs(docs)
    for name in doc_natives - set(aliases):
        natives.setdefault(name, "client")   # the game's own natives; the server's are the addon's CFX file
    if set(EXTRA) & set(natives):
        raise SystemExit(f"the addon has {', '.join(sorted(set(EXTRA) & set(natives)))} now: drop it from EXTRA")
    natives.update(EXTRA)
    aliases = {**doc_aliases, **aliases}
    unknown = sorted(n for n in aliases.values() if n not in natives)
    if unknown:
        raise SystemExit(f"aliases of natives that are not listed: {', '.join(unknown[:5])}")
    # A name that is a native of its own and another one's old name: both, so on both sides.
    for name in set(aliases) & set(natives):
        natives[name] = _both(natives[name], natives[aliases[name]])
    return {
        "sources": [
            {"repo": ADDON_REPO, "commit": ADDON_COMMIT, "license": "MIT", "read": list(FOLDERS)},
            {"repo": DOCS_REPO, "commit": DOCS_COMMIT, "read": ["names and aliases"]},
        ],
        "natives": dict(sorted(natives.items())),
        "aliases": dict(sorted((a, n) for a, n in aliases.items() if a not in natives)),
    }


def license_text(addon: Path) -> str:
    return (
        "natives_gta5.json is generated by tools/sync_natives.py from:\n\n"
        f"* {ADDON_REPO}\n  at commit {ADDON_COMMIT}: the names in library/natives/GTAV and\n"
        "  library/natives/CFX-NATIVE and the side each one runs on. MIT, below.\n"
        f"* {DOCS_REPO}\n  at commit {DOCS_COMMIT}: older names of natives (the\n"
        "  `aliases` of its pages) and names the addon does not have yet. The\n"
        "  repository has no licence file; no text of its pages is copied.\n\n"
        "The addon's licence:\n\n" + (addon / "LICENSE").read_text(encoding="utf-8").strip() + "\n")


def fetch(repo: str, commit: str, dest: Path) -> Path:
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(dest), *args], check=True, capture_output=True, text=True).stdout.strip()

    if not (dest / ".git").exists():
        dest.mkdir(parents=True, exist_ok=True)
        git("init", "-q")
    head = subprocess.run(["git", "-C", str(dest), "rev-parse", "-q", "--verify", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    if head != commit:
        git("fetch", "-q", "--depth", "1", repo + ".git", commit)
        git("checkout", "-q", "--detach", commit)
    return dest


def changes(old: dict, new: dict) -> "list[str]":
    before = {**old.get("aliases", {}), **old.get("natives", {})}
    after = {**new["aliases"], **new["natives"]}
    return ([f"+ {n} ({after[n]})" for n in sorted(set(after) - set(before))]
            + [f"- {n} ({before[n]})" for n in sorted(set(before) - set(after))]
            + [f"~ {n}: {before[n]} -> {after[n]}" for n in sorted(set(before) & set(after)) if before[n] != after[n]])


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    root = Path(sys.argv[1]).resolve()
    addon = fetch(ADDON_REPO, ADDON_COMMIT, root / "fivem-lls-addon")
    docs = fetch(DOCS_REPO, DOCS_COMMIT, root / "natives")
    data = build(addon, docs)
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    diff = changes(old, data) if old else []
    OUT.write_text(json.dumps(data, indent=0, ensure_ascii=False) + "\n", encoding="utf-8")
    LICENSE_OUT.write_text(license_text(addon), encoding="utf-8")
    print(f"{len(data['natives'])} natives, {len(data['aliases'])} older names")
    print("\n".join(diff[:200]) if diff else "no change since the last sync" if old else "first sync")
    return 0


if __name__ == "__main__":
    sys.exit(main())
