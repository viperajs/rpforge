"""Full verification of a ScriptForge generation.

Runs after the existing static validation (script_validator), in this order:

  1. lint      — Lua 5.4 compile check (blocking), selene, node --check
  2. security  — security_scan rules (docs/security_rules.md)
  3. nui       — NUI wiring: client Lua against the NUI page (security_scan,
                 stage 'nui': nui_contract + js_scope); skipped without a
                 ui_page, or without tree-sitter unless the Lua-only focus
                 check found something
  4. manifest  — manifest / framework checks (security_scan, stage 'manifest')
  5. boot      — headless FXServer in Docker (fxserver_boot; opt-in, skipped
                 with the reason when it cannot run)

The report is stored with the generation (output['verification']), drives the
UI badge and the README section, and decides what goes back into the single
correction retry:
  * blocking   — Lua that does not compile: treated like a validation error
                 (retried, and a resource that still cannot compile is not
                 charged — it cannot run). A file fxmanifest.lua never runs
                 (e.g. an items snippet to paste into another resource) cannot
                 stop the resource from starting, so its compile error is a
                 low, non-blocking 'lua-syntax-unloaded' finding instead.
  * retry      — critical/high findings: sent back in the same correction
                 retry as validation errors. One retry total, never more, so a
                 generation's worst-case cost (and the tier prices built on it)
                 is unchanged. Findings never block delivery on their own.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Optional

import fxserver_boot
import lua_lint
import security_scan
import sixm_check
from resource_name import resource_name

logger = logging.getLogger(__name__)

REPORT_VERSION = 1
MAX_FINDINGS_STORED = 40
MAX_RETRY_FINDINGS = 12
RETRY_SEVERITIES = ("critical", "high")

_STAGE_LABELS = {
    "validation": "Static validation",
    "lint": "Lint",
    "security": "Security rules",
    "nui": "NUI wiring",
    "manifest": "Manifest & framework",
    "boot": "FXServer boot",
    "sixm": "SixM API & manifest",
}


# Code a script can load by path at runtime: such a file may run although no
# manifest entry lists it, so the unloaded-file downgrade is off when any
# script does this. Matches comments too: when unsure, stay blocking.
_LOADS_CODE_BY_PATH = re.compile(r"\brequire\s*[(\"'\[]|\bLoadResourceFile\b|\bload(?:string)?\s*\(")


def unloaded_lua_files(files: "list[dict]") -> "set[str]":
    """Lua files FXServer never runs: no fxmanifest.lua script entry matches
    them and no Lua file loads code by path (require, lib.require,
    LoadResourceFile, load). Empty when there is no fxmanifest.lua."""
    manifest = next((f for f in files if (f.get("name") or "").lower() == "fxmanifest.lua"), None)
    if manifest is None:
        return set()
    lua = [f for f in files if (f.get("name") or "").lower().endswith(".lua")
           and (f.get("name") or "").lower() not in ("fxmanifest.lua", "__resource.lua")]
    if any(_LOADS_CODE_BY_PATH.search(f.get("content") or "") for f in lua):
        return set()
    m = security_scan.Manifest(manifest.get("content") or "")
    return {f["name"] for f in lua if m.role_of(f["name"]) is None}


def _unloaded_compile_finding(f: dict) -> dict:
    return dict(f, rule="lua-syntax-unloaded", severity="low", blocking=False,
                message=(f"{f['message']} — but fxmanifest.lua never loads {f['file']}, so it cannot stop "
                         "the resource from starting (fine for a paste-in snippet, e.g. items for another "
                         "resource)."),
                fix=("Check it before pasting it where it belongs. If FXServer should run this file, list "
                     "it in fxmanifest.lua and fix the syntax."))


def _stage_status(findings: "list[dict]") -> str:
    sevs = {f["severity"] for f in findings}
    if sevs & {"critical", "high"}:
        return "failed"
    if sevs:
        return "warn"
    return "passed"


def _well_formed(text: str) -> str:
    """Text every tool can encode: a lone surrogate (an unpaired UTF-16 half)
    becomes '?' (str.encode's "replace" handler) instead of raising in lupa,
    node's temp file or tree-sitter."""
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        return text.encode("utf-8", "replace").decode("utf-8")


def _analysis_failed() -> dict:
    return {"findings": [], "parse_failures": [], "handlers": 0, "failed": True,
            "nui": {"status": "skipped", "note": "not analysed (internal analyser error)"}}


def static_report(files: "list[dict]", framework: Optional[str] = None,
                  validation_errors: Optional["list[str]"] = None, title: str = "") -> dict:
    """Stages 1-4 (pure, fast — milliseconds) plus the validation summary.
    The boot stage is added by verify() when it can run. An exception inside
    the rule analysers never escapes: their stages are reported as skipped."""
    files = [dict(f, content=_well_formed(f.get("content") or "")) for f in files or []
             if (f.get("name") or "").lower() != "readme.md"]
    slug = resource_name(title or "resource", files) if files else None
    lint = lua_lint.run_lint(files)
    try:
        analysis = security_scan.analyse(files, framework, slug)
    except Exception:
        logger.exception("security/NUI/manifest analysis failed")
        analysis = _analysis_failed()
    sec = [f for f in analysis["findings"] if f["stage"] == "security"]
    nui = [f for f in analysis["findings"] if f["stage"] == "nui"]
    man = [f for f in analysis["findings"] if f["stage"] == "manifest"]
    nui_info = analysis.get("nui") or {"status": "skipped", "note": ""}
    unloaded = unloaded_lua_files(files)
    lint_findings = [_unloaded_compile_finding(f) if f["rule"] == "lua-syntax-error" and f["file"] in unloaded
                     else f for f in lint["findings"]]

    failed = analysis.get("failed", False)
    stages = [
        {"id": "validation", "label": _STAGE_LABELS["validation"],
         "status": "failed" if validation_errors else "passed",
         "note": f"{len(validation_errors)} error(s)" if validation_errors else ""},
        {"id": "lint", "label": _STAGE_LABELS["lint"], "status": _stage_status(lint_findings),
         "tools": lint["tools"], "note": lint["note"]},
        {"id": "security", "label": _STAGE_LABELS["security"],
         "status": "skipped" if failed else _stage_status(sec),
         "note": "not analysed (internal analyser error)" if failed else
                 (f"{analysis['handlers']} client-reachable handler(s) analysed"
                  + (f"; not analysed: {', '.join(p['file'] for p in analysis['parse_failures'])}"
                     if analysis["parse_failures"] else ""))},
        {"id": "nui", "label": _STAGE_LABELS["nui"],
         "status": "skipped" if nui_info["status"] == "skipped" and not nui else _stage_status(nui),
         "note": nui_info.get("note", "")},
        {"id": "manifest", "label": _STAGE_LABELS["manifest"], "status": "skipped" if failed else _stage_status(man),
         "note": "not analysed (internal analyser error)" if failed else ""},
    ]
    findings = security_scan.sort_findings(lint_findings + sec + nui + man)
    return {
        "version": REPORT_VERSION,
        "framework": framework,
        "stages": stages,
        "findings": findings,
        "validation_errors": list(validation_errors or []),
    }


def sixm_report(files: "list[dict]") -> dict:
    """The report of a GTA VI (SixM) resource: lint and SixM's own API check
    (sixm_check). The other stages are FiveM's — security_scan, the NUI wiring,
    the manifest rules, the FXServer boot — and never see one. Same shape as
    static_report's, so the correction, the score and the stored form are the
    same code."""
    files = [dict(f, content=_well_formed(f.get("content") or "")) for f in files or []
             if (f.get("name") or "").lower() != "readme.md"]
    lint = lua_lint.run_lint(files, sixm=True)
    api = sixm_check.check(files)
    return {
        "version": REPORT_VERSION,
        "framework": "SixM",
        "stages": [
            {"id": "lint", "label": _STAGE_LABELS["lint"], "status": _stage_status(lint["findings"]),
             "tools": lint["tools"], "note": lint["note"]},
            {"id": "sixm", "label": _STAGE_LABELS["sixm"], "status": _stage_status(api), "note": ""},
        ],
        "findings": security_scan.sort_findings(lint["findings"] + api),
        "validation_errors": [],
    }


def add_boot(report: dict, boot: dict) -> dict:
    stage = {"id": "boot", "label": _STAGE_LABELS["boot"], "status": boot["status"],
             "note": boot.get("note", "")}
    if boot.get("seconds") is not None:
        stage["seconds"] = boot["seconds"]
    report["stages"] = [s for s in report["stages"] if s["id"] != "boot"] + [stage]
    report["findings"] = security_scan.sort_findings(report["findings"] + boot.get("findings", []))
    return report


async def verify(files: "list[dict]", framework: Optional[str] = None,
                 validation_errors: Optional["list[str]"] = None, title: str = "",
                 boot: bool = True) -> dict:
    """All five stages, in a worker thread: selene/node are subprocesses and
    the FXServer boot takes seconds, so the event loop keeps serving other
    requests meanwhile."""
    report = await asyncio.to_thread(static_report, files, framework, validation_errors, title)
    if boot:
        result = await asyncio.to_thread(fxserver_boot.boot_stage, files, title)
    else:
        result = {"status": "skipped", "note": "not run for this check", "findings": []}
    return add_boot(report, result)


def blocking_errors(report: dict) -> "list[str]":
    """Lint results that mean the resource cannot run (Lua that does not
    compile, per the real Lua 5.4 compiler). Same weight as a validation error."""
    return [f"{f['file']} line {f['line']}: {f['message']}" if f.get("line") else f"{f['file']}: {f['message']}"
            for f in report.get("findings", []) if f.get("blocking")]


def retry_findings(report: dict) -> "list[dict]":
    """Critical/high findings worth one correction attempt (blocking ones are
    reported through blocking_errors instead): every critical first, then the
    highs taken one rule at a time, so a rule with many findings cannot push
    another rule's finding out of the MAX_RETRY_FINDINGS slots."""
    picked = [f for f in report.get("findings", []) if f["severity"] in RETRY_SEVERITIES and not f.get("blocking")]
    out = [f for f in picked if f["severity"] == "critical"]
    by_rule: "dict[str, list[dict]]" = {}
    for f in picked:
        if f["severity"] != "critical":
            by_rule.setdefault(f["rule"], []).append(f)
    queues = list(by_rule.values())
    while queues and len(out) < MAX_RETRY_FINDINGS:
        for q in queues:
            if q:
                out.append(q.pop(0))
        queues = [q for q in queues if q]
    return out[:MAX_RETRY_FINDINGS]


def correction_lines(report: dict) -> "list[str]":
    out = []
    for f in retry_findings(report):
        where = f.get("file") or "resource"
        if f.get("line"):
            where += f" line {f['line']}"
        out.append(f"[{f['severity']}] {where} ({f['rule']}): {f['message']} Fix: {f['fix']}")
    return out


def score(validation_errors: "list[str]", report: dict) -> "tuple[int, int, int, int]":
    """Lower is better. Validation and compile errors first (they decide
    whether the output can be delivered at all), then critical, then high."""
    c = counts(report)
    return (len(validation_errors) + len(blocking_errors(report)), c["critical"], c["high"], c["medium"])


def counts(report: dict) -> "dict[str, int]":
    return security_scan.counts(report.get("findings", []))


def _stored(f: dict) -> dict:
    out = {k: v for k, v in f.items() if k != "blocking"}
    if f.get("blocking"):
        out["blocking"] = True
    return out


def finalize(report: dict, retried: bool = False, first: Optional[dict] = None) -> dict:
    """The stored form: counts, capped findings, retry bookkeeping."""
    findings = report.get("findings", [])
    out = {
        "version": report.get("version", REPORT_VERSION),
        "stages": report.get("stages", []),
        "counts": security_scan.counts(findings),
        "findings": [_stored(f) for f in findings[:MAX_FINDINGS_STORED]],
        "findings_total": len(findings),
        "retried": retried,
    }
    if first is not None:
        out["first_attempt"] = {"counts": security_scan.counts(first.get("findings", [])),
                                "blocking": len(blocking_errors(first))}
    return out
