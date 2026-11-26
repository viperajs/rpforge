"""The base game's handling.meta, for calibrating the Handling Tuner's checks.

The game's own file is not in this repository. It is fetched at a pinned
commit from a public restream of it (every base game vehicle up to build
3570), read by handling_meta, and only what the checks need is kept in
backend/data/handling_vanilla.json: the handling names (a vehicle may reuse a
stock handling) and the lowest and highest stock value of every field the
tuner edits, over cars and bikes.

    python tools/handling_corpus.py fetch <dir>            # clone the pinned commit into <dir>
    python tools/handling_corpus.py scan <handling.meta>   # run the free checks over it
    python tools/handling_corpus.py envelope <handling.meta> [--write]

`scan` exits 1 when a stock item gets an error or an out-of-range warning: the
rule (handling_meta.RANGES) is wrong then, not the game. Widen a range only
for a stock value that fails, name the vehicle beside it, then run `envelope
--write`. tests/test_handling_meta.py holds RANGES to the committed envelope,
and runs the whole scan when HANDLING_VANILLA points at the fetched file (CI
does).
"""
from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import handling_meta  # noqa: E402

SOURCE = "https://github.com/jgscripts/fivem-base-vehicle-handling"
COMMIT = "e2cf4e977ad16e62f3e6f3267a0085550241fe9f"
GAME_BUILD = 3570
FILE_NAME = "handling.meta"
DATA_PATH = Path(handling_meta.__file__).resolve().parent / "data" / "handling_vanilla.json"


def fetch(target: Path) -> Path:
    """The pinned commit's handling.meta in `target` (a new or empty folder)."""
    target.mkdir(parents=True, exist_ok=True)
    if any(target.iterdir()):
        sys.exit(f"{target} is not empty")

    def git(*args):
        subprocess.run(["git", "-C", str(target), *args], check=True)

    git("init", "--quiet")
    git("fetch", "--quiet", "--depth", "1", SOURCE, COMMIT)
    git("checkout", "--quiet", "FETCH_HEAD")
    return target / FILE_NAME


def envelope(doc: "handling_meta.Document") -> dict:
    """What data/handling_vanilla.json holds for this file."""
    land = [i for i in doc.items if i.tunable]
    ranges = {}
    for f in handling_meta.FIELDS:
        numbers = [i.values[f.key].number for i in land if f.key in i.values]
        ranges[f.key] = [min(numbers), max(numbers)]
    return {
        "source": SOURCE,
        "commit": COMMIT,
        "game_build": GAME_BUILD,
        "items": len(doc.items),
        "classes": dict(sorted(Counter(i.klass for i in doc.items).items())),
        "land_items": len(land),
        "ranges": ranges,
        "names": sorted((i.name for i in doc.items), key=str.lower),
    }


def render(data: dict) -> str:
    """The data file's text: one range a line, the names wrapped — a diff of
    it reads as what changed in the game's file."""
    lines = ["{"]
    for key in ("source", "commit", "game_build", "items", "classes", "land_items"):
        lines.append(f" {json.dumps(key)}: {json.dumps(data[key])},")
    lines.append(' "ranges": {')
    ranges = list(data["ranges"].items())
    for n, (key, pair) in enumerate(ranges):
        lines.append(f"  {json.dumps(key)}: {json.dumps(pair)}{',' if n < len(ranges) - 1 else ''}")
    lines.append(" },")
    lines.append(' "names": [')
    names, row = data["names"], []
    for n, name in enumerate(names):
        row.append(json.dumps(name) + ("," if n < len(names) - 1 else ""))
        if len(" ".join(row)) > 100 or n == len(names) - 1:
            lines.append("  " + " ".join(row))
            row = []
    lines += [" ]", "}"]
    return "\n".join(lines) + "\n"


def scan(path: Path) -> int:
    result = handling_meta.check(path.read_bytes(), max_bytes=None)
    print(f"{result['file']['items']} items, {result['errors']} errors, {result['warnings']} warnings, "
          f"{result['minor']} notes")
    for rule, n in sorted(Counter(f["rule"] for f in result["findings"]).items()):
        print(f"  {rule}: {n}")
    for f in result["findings"]:
        print(f"  line {f['line']}: [{f['severity']}] {f['message']}")
    bad = [f for f in result["findings"] if f["severity"] == "error" or f["rule"] == "value-out-of-range"]
    return 1 if bad else 0


def main(argv: "list[str]") -> int:
    if len(argv) >= 2 and argv[0] == "fetch":
        print(fetch(Path(argv[1])))
        return 0
    if len(argv) >= 2 and argv[0] == "scan":
        return scan(Path(argv[1]))
    if len(argv) >= 2 and argv[0] == "envelope":
        doc = handling_meta.read(Path(argv[1]).read_bytes(), max_bytes=None)
        if doc.problem is not None:
            sys.exit(doc.problem["message"])
        text = render(envelope(doc))
        if "--write" in argv:
            DATA_PATH.write_text(text, encoding="utf-8")
            print(f"wrote {DATA_PATH}")
        else:
            print(text, end="")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
