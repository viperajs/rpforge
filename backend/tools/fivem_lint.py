"""Static FiveM resource linter — runs over a generated resource on disk.

Bridges the pure string checks in ``script_validator`` (which operate on the
parsed ``[{name, content}]`` shape ScriptForge produces in-memory) to a folder
of files, and adds the two checks that need real compilers rather than regex:

  * ``luac5.4 -p`` on every .lua  — genuine Lua syntax errors.
  * ``node --check`` on every .js — genuine NUI script syntax errors.
  * ``json.loads`` on every .json.

Used to verify generated scripts before they ship. Exit code is 0 only when
nothing failed, so it drops straight into CI.

Usage:
    python3 tools/fivem_lint.py path/to/resource [more/resources ...]
    python3 tools/fivem_lint.py --json path/to/resource
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import script_validator as sv  # noqa: E402

# Extensions ScriptForge is allowed to emit (mirrors the deploy companion's
# whitelist) — anything else in a resource folder is flagged rather than read.
_KNOWN_EXTS = {".lua", ".html", ".css", ".js", ".json", ".md", ".sql", ".cfg"}

# Files that are documentation/packaging, not part of the running resource.
_NON_RESOURCE = {"readme.md", "install.md"}


def load_resource(path: str) -> "list[dict]":
    """Read a resource folder into the ``[{name, content}]`` shape the
    validator expects. Names are resource-relative with forward slashes, so
    they match how fxmanifest.lua references them."""
    files: "list[dict]" = []
    for root, _dirs, names in os.walk(path):
        for name in sorted(names):
            full = os.path.join(root, name)
            rel = os.path.relpath(full, path).replace(os.sep, "/")
            try:
                content = open(full, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError) as exc:
                files.append({"name": rel, "content": "", "_unreadable": str(exc)})
                continue
            files.append({"name": rel, "content": content})
    return files


def _run(cmd: "list[str]") -> "tuple[int, str]":
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, (p.stderr or p.stdout).strip()


def _js_reason(out: str) -> str:
    """Pull the useful part out of `node --check` stderr: the SyntaxError line
    and the file:line it points at, dropping the CJS loader stack trace."""
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    reason = next((l for l in lines if "Error:" in l), "")
    where = next((l for l in lines if re.search(r":\d+$", l)), "")
    loc = f" (at {where.rsplit('/', 1)[-1]})" if where else ""
    return (reason or out.splitlines()[0] if out else "unknown") + loc


def compile_checks(path: str, files: "list[dict]") -> "list[str]":
    """Real syntax compilation. Catches what regex checks structurally can't."""
    errors: "list[str]" = []
    for f in files:
        name = f["name"]
        ext = os.path.splitext(name)[1].lower()
        full = os.path.join(path, name.replace("/", os.sep))
        if f.get("_unreadable"):
            errors.append(f"{name}: unreadable ({f['_unreadable']})")
            continue
        if ext == ".lua":
            code, out = _run(["luac5.4", "-p", full])
            if code != 0:
                # luac prints "luac5.4: <path>:LINE: msg", truncating a long
                # path to "...tail" itself — so recover LINE+msg by pattern.
                m = re.search(r":(\d+):\s*(.*)$", out.strip())
                detail = f"line {m.group(1)}: {m.group(2)}" if m else out.strip()
                errors.append(f"{name}: Lua syntax error — {detail}")
        elif ext == ".js":
            code, out = _run(["node", "--check", full])
            if code != 0:
                errors.append(f"{name}: JS syntax error — {_js_reason(out)}")
        elif ext == ".json":
            try:
                json.loads(f["content"])
            except ValueError as exc:
                errors.append(f"{name}: invalid JSON — {exc}")
        elif ext not in _KNOWN_EXTS:
            errors.append(f"{name}: unexpected extension '{ext}' for a FiveM resource")
    return errors


def lint(path: str, framework: "str | None" = None) -> "dict":
    """Lint one resource folder. Returns a report dict; ``ok`` is the verdict."""
    files = load_resource(path)
    resource_files = [f for f in files if f["name"].lower() not in _NON_RESOURCE]

    report = {
        "resource": os.path.basename(os.path.normpath(path)),
        "path": path,
        "file_count": len(files),
        "usable": sv.has_usable_files(resource_files),
        "validator_errors": sv.validate_script_files(resource_files, framework=framework),
        "missing_manifest_files": sv.find_missing_manifest_files(resource_files),
        "incomplete_files": [f"{n}: {why}" for n, why in sv.find_incomplete_files(resource_files)],
        "compile_errors": compile_checks(path, resource_files),
    }
    report["ok"] = (
        report["usable"]
        and not report["validator_errors"]
        and not report["missing_manifest_files"]
        and not report["incomplete_files"]
        and not report["compile_errors"]
    )
    return report


def _print(report: "dict") -> None:
    mark = "PASS" if report["ok"] else "FAIL"
    print(f"\n=== [{mark}] {report['resource']} ({report['file_count']} files) ===")
    if not report["usable"]:
        print("  ! not a usable resource (needs a non-empty fxmanifest.lua + >=2 files)")
    for label, key in (
        ("compile", "compile_errors"),
        ("validator", "validator_errors"),
        ("missing from output", "missing_manifest_files"),
        ("incomplete", "incomplete_files"),
    ):
        for err in report[key]:
            print(f"  [{label}] {err}")
    if report["ok"]:
        print("  all checks passed")


def main(argv: "list[str]") -> int:
    as_json = "--json" in argv
    paths = [a for a in argv if not a.startswith("--")]
    if not paths:
        print(__doc__)
        return 2
    reports = [lint(p) for p in paths]
    if as_json:
        print(json.dumps(reports, indent=2))
    else:
        for r in reports:
            _print(r)
        failed = [r["resource"] for r in reports if not r["ok"]]
        print(f"\n{len(reports) - len(failed)}/{len(reports)} resources passed"
              + (f" — failed: {', '.join(failed)}" if failed else ""))
    return 0 if all(r["ok"] for r in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
