"""Collects every piece of product output the video shows into src/data.json.

Nothing on screen is typed by hand: the code excerpt is read from the
security fixture, the findings come from running the real verification
pipeline (backend/verify_pipeline.py) on it and on generated/rpf_bankheist,
and the auto-fix before/after counts come from a recorded benchmark run.
Re-run after any of those sources change:  python3 scripts/extract_data.py
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
BACKEND = os.path.join(ROOT, "backend")
sys.path.insert(0, BACKEND)

import verify_pipeline  # noqa: E402  (needs the backend on sys.path)

FIXTURE = "backend/tests/fixtures/security/client-trusted-value/vulnerable"
RESOURCE = "generated/rpf_bankheist"
BENCH = "benchmarks/results/2026-10-03-after-fixes/scores.json"


def read_tree(rel):
    base = os.path.join(ROOT, rel)
    files = []
    for root, _, names in os.walk(base):
        for name in sorted(names):
            path = os.path.join(root, name)
            with open(path, encoding="utf-8") as fh:
                files.append({"name": os.path.relpath(path, base).replace(os.sep, "/"), "content": fh.read()})
    return files


def report(rel, framework, title):
    return verify_pipeline.finalize(verify_pipeline.static_report(read_tree(rel), framework=framework, title=title))


# 1. The vulnerable fixture: lines 3-9 of server.lua and the finding on them.
scan = report(FIXTURE, "ESX", "fish market")
finding = next(f for f in scan["findings"] if f["rule"] == "client-trusted-value")
with open(os.path.join(ROOT, FIXTURE, "server.lua"), encoding="utf-8") as fh:
    server_lines = fh.read().split("\n")
FIRST, LAST = 3, 9
code = {"source": f"{FIXTURE}/server.lua", "file": "server.lua", "from": FIRST,
        "lines": server_lines[FIRST - 1:LAST]}
assert finding["file"] == "server.lua" and FIRST <= finding["line"] <= LAST, finding

# 2. The report on a real ScriptForge resource, as the Automated checks panel shows it.
bank = report(RESOURCE, "QBCore", "bank heist")

# 3. A real correction retry: RPForge 2.0 on the benchmark's Qbox hunting task.
with open(os.path.join(ROOT, BENCH), encoding="utf-8") as fh:
    scores = json.load(fh)
run = next(r for r in scores["results"] if r["system"] == "rpforge-2.0" and r["task"] == "qbx-hunting")
assert run["retried"] and run["delivered"], run
assert run["first"]["critical_high"] > 0 and run["final"]["critical_high"] == 0, run

import ai_generator  # noqa: E402  (its parser splits the raw model output into files)

RAW = os.path.join(os.path.dirname(BENCH), "raw", "qbx-hunting")


def rescan(name, retried=False):
    with open(os.path.join(ROOT, RAW, name), encoding="utf-8") as fh:
        files = [f for f in ai_generator.parse_script_output(fh.read())[0] if f["name"].lower() != "readme.md"]
    return verify_pipeline.finalize(verify_pipeline.static_report(files, framework="Qbox", title="hunting"), retried=retried)


first_scan, final_scan = rescan("rpforge-2.0.first.txt"), rescan("rpforge-2.0.final.txt", retried=True)
assert first_scan["counts"] == run["first"]["counts"] and final_scan["counts"] == run["final"]["counts"]

out = {
    "scan": {
        "code": code,
        "finding": {k: finding[k] for k in ("severity", "rule", "file", "line", "message")},
        "counts": scan["counts"],
    },
    "report": {
        "resource": RESOURCE,
        "counts": bank["counts"],
        "stages": [{"id": s["id"], "label": s["label"], "status": s["status"]} for s in bank["stages"]],
        "findings": [{k: f[k] for k in ("severity", "rule", "file", "line", "message")} for f in bank["findings"]],
    },
    "retry": {
        "source": BENCH,
        "task": run["task"],
        "system": run["system"],
        "first": {"counts": run["first"]["counts"], "rules": run["first"]["rules"],
                  "findings": [{k: f[k] for k in ("severity", "rule", "file", "line", "message")}
                               for f in first_scan["findings"]]},
        "final": {"counts": run["final"]["counts"], "rules": run["final"]["rules"],
                  "stages": [{"id": s["id"], "label": s["label"], "status": s["status"]} for s in final_scan["stages"]]},
    },
}

dest = os.path.join(HERE, "..", "src", "data.json")
with open(dest, "w", encoding="utf-8") as fh:
    json.dump(out, fh, indent=2)
    fh.write("\n")
print(json.dumps({"scan": out["scan"]["finding"], "report_counts": out["report"]["counts"],
                  "retry": [out["retry"]["first"], out["retry"]["final"]]}, indent=1))
