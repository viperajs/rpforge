"""Writes the data the explainer's Fix and Script Checker chapters show, by
running RP Forge's own code — nothing on screen in those chapters is typed by
hand except the fixer's answer below.

  * Fix: the fixture backend/tests/fixtures/fix/qb-broken-shop (a QBCore shop
    with a real syntax error and a wrong qb-core export) and the console error
    FXServer prints for it (qb-broken-shop.console.txt). FIX_ANSWER is an answer
    in the exact format ai/prompts/scriptforge_fix.md asks the fixer for; it is
    parsed and applied by backend/fix_edits.py and diffed by its
    unified_diffs(), as Fix my script does. The fixed resource is then run
    through the real Script Checker to show it compiles, and through
    verify_pipeline.static_report() for the checks panel a fix shows.
  * Script Checker: data/checker-sample/car_dealer, an inert sample with three
    classic problems (a remote-code download pointing at example.invalid,
    io.open in a client script, a NUI page not in files {}), checked by
    backend/script_checker.check() in zip mode.

Run with the backend's dependencies installed:
    python marketing/video/scripts/sample_data.py
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))

import fix_edits  # noqa: E402
import fix_input  # noqa: E402
import script_checker  # noqa: E402
import verify_pipeline  # noqa: E402

OUT = ROOT / "marketing" / "video" / "src" / "data"

FIX_ANSWER = """WHAT WAS WRONG
- server.lua line 1: qb-core has no export called GetCoreObjects.
- client.lua line 11: this if is never closed, so client.lua does not load.

WHAT I CHANGED
- server.lua: GetCoreObjects → GetCoreObject.
- client.lua: closed the if with end.

=== server.lua ===
<<<<<<< SEARCH
local QBCore = exports['qb-core']:GetCoreObjects()
=======
local QBCore = exports['qb-core']:GetCoreObject()
>>>>>>> REPLACE

=== client.lua ===
<<<<<<< SEARCH
            if IsControlJustPressed(0, 38) then
                TriggerServerEvent('qb-broken-shop:server:buy', 1)
        end
=======
            if IsControlJustPressed(0, 38) then
                TriggerServerEvent('qb-broken-shop:server:buy', 1)
            end
        end
>>>>>>> REPLACE
"""


def load(root: pathlib.Path) -> "list[dict]":
    return [{"name": p.relative_to(root).as_posix(), "content": p.read_text(encoding="utf-8")}
            for p in sorted(root.rglob("*")) if p.is_file()]


def check(files: "list[dict]", name: str) -> dict:
    return script_checker.check(files, all_names=[f["name"] for f in files], resource_name=name)


def fix_data() -> dict:
    fixture = ROOT / "backend" / "tests" / "fixtures" / "fix" / "qb-broken-shop"
    files = load(fixture)
    console = (fixture.parent / "qb-broken-shop.console.txt").read_text(encoding="utf-8").strip()
    parsed = fix_edits.parse_fix_response(FIX_ANSWER)
    assert not parsed.errors, parsed.errors
    applied = fix_edits.apply_fix(files, parsed)
    assert not applied.errors, applied.errors
    changes = fix_edits.unified_diffs(files, applied)
    before = check(files, "qb-broken-shop")
    after = check(applied.files, "qb-broken-shop")
    assert after["errors"] == 0, after
    detected, reason = fix_input.detect_framework(files)
    report = verify_pipeline.static_report(applied.files, framework=detected, title="qb-broken-shop")
    return {
        "source": "qb-broken-shop.zip",
        "framework": before["framework"],
        "detected": {"framework": detected, "reason": reason},
        "code_bytes": sum(len(f["content"].encode("utf-8")) for f in files),
        "console": console,
        # The lines the console error points at, as the opening shot shows them.
        "excerpt": {"file": "client.lua", "from": 8,
                    "lines": next(f for f in files if f["name"] == "client.lua")["content"].split("\n")[7:16]},
        "files": len(files),
        "summary": {"wrong": parsed.wrong, "changed": parsed.changed},
        "changes": changes,
        "unchanged": len(files) - len(changes),
        "checks_before": {"errors": before["errors"], "findings": before["findings"]},
        "checks_after": {"errors": after["errors"], "warnings": after["warnings"]},
        "verification": {
            "stages": [{"id": st["id"], "status": st["status"]} for st in report["stages"]],
            "counts": {k: verify_pipeline.counts(report).get(k, 0) for k in ("critical", "high", "medium", "low")},
        },
    }


def checker_data() -> dict:
    root = ROOT / "marketing" / "video" / "data" / "checker-sample" / "car_dealer"
    r = check(load(root), "car_dealer")
    return {"resource": "car_dealer", **{k: r[k] for k in ("framework", "framework_reason", "errors", "warnings", "minor", "checked", "findings")}}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fix = fix_data()
    (OUT / "fix-sample.json").write_text(json.dumps(fix, indent=2) + "\n", encoding="utf-8")
    chk = checker_data()
    (OUT / "checker-sample.json").write_text(json.dumps(chk, indent=2) + "\n", encoding="utf-8")
    print("fix:", [(c["name"], c["added"], c["removed"]) for c in fix["changes"]], "after:", fix["checks_after"],
          "verification:", fix["verification"])
    print("checker:", chk["errors"], "errors,", chk["warnings"], "warnings,", chk["minor"], "notes")


if __name__ == "__main__":
    main()
