"""The official-resource corpus the verification pipeline is checked against.

docs/framework-research/sources.tsv lists 170 open-source resources from the
QBCore, Qbox, ESX and overextended/communityox organisations, each pinned to
the commit that was reviewed. They are working code, so every Lua compile
error the pipeline reports on them is a pipeline bug, and every critical/high
security finding is either a real exploit in that resource (the fact sheets
in docs/framework-research/ list them) or a false positive to fix.

    python3 tools/framework_corpus.py clone /path/to/corpus
    python3 tools/framework_corpus.py scan /path/to/corpus [--json out.json] [--rule RULE]

`clone` fetches each repository at its pinned commit (shallow). `scan` runs
the static verification stages (lint, security, NUI wiring, manifest) over
every resource and prints the critical/high counts per rule; with --rule it
lists that rule's findings instead. Network access to github.com is needed
for `clone` only. Nothing here is part of the automated test suite.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

SOURCES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "docs",
                       "framework-research", "sources.tsv")
_EXTS = {".lua", ".html", ".css", ".js", ".json", ".sql", ".cfg"}
_SKIP_DIRS = {"node_modules", ".git", ".github", ".vscode"}
_MAX_FILE = 400_000
_FRAMEWORKS = {"qbcore-framework": "QBCore", "Qbox-project": "Qbox", "esx-framework": "ESX"}


def sources() -> "list[dict]":
    rows = []
    with open(SOURCES, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            repo, commit, path, license_ = line.rstrip("\n").split("\t")
            rows.append({"repo": repo, "commit": commit, "path": path, "license": license_})
    return rows


def clone(root: str) -> int:
    failed = 0
    for repo, commit in sorted({(r["repo"], r["commit"]) for r in sources()}):
        dest = os.path.join(root, repo)
        if os.path.isdir(os.path.join(dest, ".git")):
            continue
        os.makedirs(dest, exist_ok=True)
        steps = [["git", "init", "-q", dest],
                 ["git", "-C", dest, "fetch", "-q", "--depth", "1", f"https://github.com/{repo}.git", commit],
                 ["git", "-C", dest, "checkout", "-q", "FETCH_HEAD"]]
        for step in steps:
            if subprocess.run(step).returncode != 0:
                print(f"FAILED {repo}@{commit[:7]}", file=sys.stderr)
                failed += 1
                break
        else:
            print(f"ok {repo}@{commit[:7]}")
    return 1 if failed else 0


def load(path: str) -> "list[dict]":
    files = []
    for dirpath, dirs, names in os.walk(path):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for name in sorted(names):
            full = os.path.join(dirpath, name)
            if os.path.splitext(name)[1].lower() not in _EXTS or name.endswith(".min.js"):
                continue
            if os.path.getsize(full) > _MAX_FILE:
                continue
            try:
                with open(full, encoding="utf-8") as fh:
                    content = fh.read()
            except (UnicodeDecodeError, OSError):
                continue
            files.append({"name": os.path.relpath(full, path).replace(os.sep, "/"), "content": content})
    return files


def scan(root: str, out: "str | None", rule: "str | None") -> int:
    import verify_pipeline  # noqa: E402 — heavy imports only for this command

    records = []
    for row in sources():
        path = os.path.normpath(os.path.join(root, row["repo"], row["path"]))
        if not os.path.isdir(path):
            print(f"missing {path} (run `clone` first)", file=sys.stderr)
            return 1
        framework = _FRAMEWORKS.get(row["repo"].split("/")[0])
        report = verify_pipeline.static_report(load(path), framework, None, os.path.basename(path))
        name = row["repo"] + ("" if row["path"] == "." else "/" + row["path"])
        records.append({"resource": name, "framework": framework, "findings": report["findings"]})
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(records, fh, indent=1)
    if rule:
        for rec in records:
            for f in rec["findings"]:
                if f["rule"] == rule:
                    print(f"[{f['severity']}] {rec['resource']} {f['file']}:{f.get('line')} {f['message']}")
        return 0
    counts = collections.Counter()
    where = collections.defaultdict(set)
    blocking = 0
    for rec in records:
        for f in rec["findings"]:
            blocking += bool(f.get("blocking"))
            if f["severity"] in ("critical", "high"):
                counts[(f["severity"], f["rule"])] += 1
                where[(f["severity"], f["rule"])].add(rec["resource"])
    print(f"{len(records)} resources, {blocking} blocking lint findings")
    for (severity, name), n in sorted(counts.items(), key=lambda kv: (kv[0][0] != "critical", -kv[1])):
        print(f"{severity:8} {name:40} {n:4} in {len(where[(severity, name)]):3} resources")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("clone")
    c.add_argument("root")
    s = sub.add_parser("scan")
    s.add_argument("root")
    s.add_argument("--json")
    s.add_argument("--rule")
    args = parser.parse_args()
    if args.cmd == "clone":
        return clone(args.root)
    return scan(args.root, args.json, args.rule)


if __name__ == "__main__":
    sys.exit(main())
