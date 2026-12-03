#!/usr/bin/env python3
"""RP Forge benchmark: ScriptForge vs. raw models on the same FiveM tasks.

    python3 benchmarks/run_benchmark.py                 # 3-task smoke run (tasks flagged "smoke")
    python3 benchmarks/run_benchmark.py --estimate-only # print the full-run cost estimate, call nothing
    python3 benchmarks/run_benchmark.py --full          # all 35 tasks (spends real money)

Every system gets the identical `prompt` string from benchmarks/tasks.jsonl.
RPForge systems run the production pipeline (its system prompt, request
preprocessing, validation + verification and the single correction retry);
raw systems get the prompt as the only message — no system prompt, no retry.
Each output is scored with the verification pipeline from
backend/verify_pipeline.py (Lua 5.4 compile check, selene when installed,
node --check, security rules, manifest/framework checks, FXServer boot when
configured).

Budget: before every model call the runner reserves that call's WORST case
(the full output budget, plus the retry's input for RPForge, whose retry shares that budget) and stops for good when the
reservation would cross BENCH_MAX_USD (default 15). Spend is then settled from
the real token usage. Systems without an API key — or, for non-Anthropic
providers, without an explicit model and price — are skipped and the report
says why.

Outputs go to benchmarks/results/<date>/: raw/ (every model response),
scores.json and report.md.

Never runs anything against a live server or anyone else's resources: the only
network calls are to model APIs, and the optional FXServer boot is a local
throw-away container (see backend/fxserver_boot.py).
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "tools"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BACKEND / ".env")
load_dotenv(ROOT / ".env")

import httpx  # noqa: E402

import ai_generator  # noqa: E402
import fxserver_boot  # noqa: E402
import lua_lint  # noqa: E402
import model_tiers  # noqa: E402
import security_scan  # noqa: E402
import verify_pipeline  # noqa: E402
from admin_metrics import USD_TO_EUR  # noqa: E402
import ui_kit  # noqa: E402
from script_prompt import generation_system_prompt, nui_design_prompt  # noqa: E402
from script_validator import (  # noqa: E402
    find_incomplete_files, find_missing_manifest_files, has_usable_files, validate_script_files,
)

TASKS_FILE = Path(__file__).resolve().parent / "tasks.jsonl"
RESULTS_DIR = Path(__file__).resolve().parent / "results"
DEFAULT_MAX_USD = 15.0
CHARS_PER_TOKEN = 4.0
# Expected output (incl. thinking, billed as output) per difficulty — an
# assumption for the estimate only, capped by each system's ceiling. Replace
# with the smoke run's measured averages once a run has real usage.
EXPECTED_OUTPUT_TOKENS = {"easy": 5000, "medium": 10000, "hard": 18000}
RAW_CLAUDE_MAX_TOKENS = model_tiers.tier_max_tokens("pro")   # the same budget RPForge 2.0 runs with
OTHER_PROVIDER_MAX_TOKENS = 32000
SEVERITIES = security_scan.SEVERITIES


# ─── systems ─────────────────────────────────────────────────────────────────

class System:
    def __init__(self, name: str, label: str, kind: str, model: Optional[str], *,
                 price_in: Optional[float] = None, price_out: Optional[float] = None,
                 max_tokens: int = 0, calls_worst: int = 1, tier: Optional[str] = None,
                 base_url: str = "", key: Optional[str] = None, token_param: str = "max_tokens",
                 skip_reason: Optional[str] = None, settings: str = ""):
        self.name = name
        self.label = label
        self.kind = kind            # rpforge | anthropic | openai_compat
        self.model = model
        self.price_in = price_in    # USD per 1M input tokens
        self.price_out = price_out  # USD per 1M output tokens
        self.max_tokens = max_tokens
        self.calls_worst = calls_worst
        self.tier = tier
        self.base_url = base_url
        self.key = key
        self.token_param = token_param
        self.skip_reason = skip_reason
        self.settings = settings    # what the request sends, for the report

    @property
    def available(self) -> bool:
        return self.skip_reason is None

    def describe(self) -> dict:
        return {"name": self.name, "label": self.label, "kind": self.kind, "model": self.model,
                "available": self.available, "skip_reason": self.skip_reason,
                "max_tokens": self.max_tokens, "settings": self.settings,
                "price_usd_per_mtok": [self.price_in, self.price_out]}


def _anthropic_price(model: str) -> "tuple[float, float]":
    p = model_tiers.PRICING[model]
    return p["input"], p["output"]


def _model_display(model: str) -> str:
    """claude-opus-5-5 → Claude Opus 5.5 (date suffixes dropped)."""
    parts = model.split("-")
    version = ".".join(p for p in parts[2:] if p.isdigit() and len(p) <= 2)
    return " ".join(p.title() for p in parts[:2]) + (f" {version}" if version else "")


_OTHER_PROVIDERS = [
    # name, label, key env vars, base url, model env, price env prefix, token param
    ("openai-raw", "Raw OpenAI", ("OPENAI_API_KEY",), "https://api.openai.com/v1",
     "BENCH_OPENAI_MODEL", "BENCH_OPENAI", "max_completion_tokens"),
    ("gemini-raw", "Raw Gemini", ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
     "https://generativelanguage.googleapis.com/v1beta/openai", "BENCH_GEMINI_MODEL", "BENCH_GEMINI", "max_tokens"),
    ("mistral-raw", "Raw Mistral", ("MISTRAL_API_KEY",), "https://api.mistral.ai/v1",
     "BENCH_MISTRAL_MODEL", "BENCH_MISTRAL", "max_tokens"),
    ("deepseek-raw", "Raw DeepSeek", ("DEEPSEEK_API_KEY",), "https://api.deepseek.com/v1",
     "BENCH_DEEPSEEK_MODEL", "BENCH_DEEPSEEK", "max_tokens"),
    ("xai-raw", "Raw xAI", ("XAI_API_KEY",), "https://api.x.ai/v1",
     "BENCH_XAI_MODEL", "BENCH_XAI", "max_tokens"),
]


def build_systems(env: Optional[dict] = None) -> "list[System]":
    env = dict(os.environ if env is None else env)
    systems: "list[System]" = []
    anthropic_missing = None if env.get("ANTHROPIC_API_KEY") else "ANTHROPIC_API_KEY not set"
    # "RPForge Basic" is the site's Standard tier (the Systems table says so).
    for name, label, tier in (("rpforge-standard", "RPForge Basic", "standard"),
                              ("rpforge-2.0", "RPForge 2.0", "pro")):
        model = model_tiers.tier_model(tier)
        pin, pout = _anthropic_price(model)
        max_tokens = model_tiers.model_max_tokens(model)
        effort = model_tiers.model_effort(model)
        systems.append(System(name, label, "rpforge", model, price_in=pin, price_out=pout,
                              max_tokens=max_tokens, calls_worst=2, tier=tier,
                              skip_reason=anthropic_missing,
                              settings=(f"site tier \"{model_tiers.TIERS[tier]['label']}\"; RPForge system prompt + "
                                        f"request preprocessing; max_tokens {max_tokens}; "
                                        f"effort {effort or 'not sent'}; verification + one correction retry")))
    pro_model = model_tiers.tier_model("pro")
    pin, pout = _anthropic_price(pro_model)
    systems.append(System("claude-raw", f"{_model_display(pro_model)} (raw)", "anthropic", pro_model,
                          price_in=pin, price_out=pout, max_tokens=RAW_CLAUDE_MAX_TOKENS,
                          skip_reason=anthropic_missing,
                          settings=(f"the prompt as the only message; max_tokens {RAW_CLAUDE_MAX_TOKENS}; "
                                    "no effort parameter (API default); no retry")))
    for name, label, key_envs, base, model_env, price_prefix, token_param in _OTHER_PROVIDERS:
        key = next((env[k] for k in key_envs if env.get(k)), None)
        model = env.get(model_env) or None
        reason = None
        try:
            pin = float(env[f"{price_prefix}_USD_PER_MTOK_IN"])
            pout = float(env[f"{price_prefix}_USD_PER_MTOK_OUT"])
        except (KeyError, ValueError):
            pin = pout = None
        if not key:
            reason = f"{' / '.join(key_envs)} not set"
        elif not model:
            reason = f"key present but {model_env} not set (no default model is guessed)"
        elif pin is None:
            reason = (f"key present but {price_prefix}_USD_PER_MTOK_IN/OUT not set "
                      "(needed for the budget guard)")
        max_tokens = int(env.get(f"{price_prefix}_MAX_TOKENS") or OTHER_PROVIDER_MAX_TOKENS)
        systems.append(System(name, f"{label} ({model})" if model else label, "openai_compat", model,
                              price_in=pin, price_out=pout, max_tokens=max_tokens, base_url=base, key=key,
                              token_param=token_param, skip_reason=reason,
                              settings=f"the prompt as the only message; {token_param} {max_tokens}; no retry"))
    return systems


# ─── tasks ───────────────────────────────────────────────────────────────────

def load_tasks(path: Path = TASKS_FILE) -> "list[dict]":
    tasks = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    ids = [t["id"] for t in tasks]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate task ids")
    return tasks


def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]


# ─── cost ────────────────────────────────────────────────────────────────────

def usage_cost_usd(system: System, usage: dict) -> float:
    if system.kind in ("rpforge", "anthropic"):
        return model_tiers.usage_cost_usd(system.model, usage)
    if system.price_in is None:
        return 0.0
    return (usage.get("input_tokens", 0) * system.price_in
            + usage.get("output_tokens", 0) * system.price_out) / 1_000_000


def _has_ui(task: dict) -> bool:
    """Whether production would add the NUI design module for this task. Decided
    from the task's description: the prompt's output-format suffix names
    html/index.html for every task, which the NUI detector reads as a UI."""
    return ai_generator.wants_nui_design(task.get("description") or task["prompt"])


def _kit(task: dict):
    """The UI kit production builds this task's UI on (ai_generator.kit_use),
    None for a task without a UI."""
    return ai_generator.kit_use(task.get("description") or task["prompt"]) if _has_ui(task) else None


def _input_tokens(system: System, task: dict) -> int:
    chars = len(task["prompt"])
    if system.kind == "rpforge":
        user, resolved = ai_generator._build_user_prompt(task["prompt"], task["framework"], "")
        chars = len(user) + len(generation_system_prompt(resolved))
        kit = _kit(task)
        if kit is not None:
            chars += len(ui_kit.build_prompt(kit.bases))
        elif _has_ui(task):
            chars += len(nui_design_prompt())
    return int(chars / CHARS_PER_TOKEN) + 50


def estimate_call(system: System, task: dict) -> "tuple[float, float]":
    """(expected USD, worst-case USD) for one task on one system."""
    tin = _input_tokens(system, task)
    expected_out = min(EXPECTED_OUTPUT_TOKENS[task["difficulty"]], system.max_tokens)
    pin, pout = (system.price_in or 0.0), (system.price_out or 0.0)
    expected = (tin * pin + expected_out * pout) / 1_000_000
    worst = (tin * pin + system.max_tokens * pout) / 1_000_000
    if system.calls_worst > 1:
        # RPForge's output budget is shared with the correction retry, which runs only
        # when the first call used at most half of it, so it re-sends at most that half
        # and adds no output beyond the budget (model_tiers.retry_max_tokens).
        worst += ((tin + system.max_tokens // 2 + 400) * pin) / 1_000_000
    return expected, worst


def estimate_run(systems: "list[System]", tasks: "list[dict]") -> dict:
    rows = []
    for s in systems:
        if s.price_in is None:
            rows.append({"system": s.name, "label": s.label, "available": s.available,
                         "expected_usd": None, "worst_usd": None,
                         "note": "no price configured — cannot estimate"})
            continue
        exp = worst = 0.0
        for t in tasks:
            e, w = estimate_call(s, t)
            exp += e
            worst += w
        rows.append({"system": s.name, "label": s.label, "available": s.available,
                     "expected_usd": round(exp, 2), "worst_usd": round(worst, 2), "note": ""})
    priced = [r for r in rows if r["expected_usd"] is not None]
    call_worst = [estimate_call(s, t)[1] for s in systems if s.price_in is not None for t in tasks]
    return {
        "tasks": len(tasks),
        "rows": rows,
        "largest_call_worst_usd": round(max(call_worst), 2) if call_worst else 0.0,
        "total_expected_usd": round(sum(r["expected_usd"] for r in priced), 2),
        "total_worst_usd": round(sum(r["worst_usd"] for r in priced), 2),
        "total_expected_available_usd": round(sum(r["expected_usd"] for r in priced if r["available"]), 2),
        "assumptions": {
            "expected_output_tokens": EXPECTED_OUTPUT_TOKENS,
            "chars_per_token": CHARS_PER_TOKEN,
            "input_pricing": "list price, no prompt-cache discount (conservative)",
            "expected_assumes": "no correction retry",
            "worst_assumes": "every call hits its output ceiling; RPForge also retries once",
        },
    }


def measured_estimate(systems: "list[System]", results: "list[dict]", all_tasks: "list[dict]") -> Optional[dict]:
    """Full-run cost from a run's real spend: each system's average measured
    cost per difficulty (completed runs only, retries included), applied to
    every task of that difficulty; a difficulty that was not measured falls
    back to the assumed estimate. None when nothing completed."""
    difficulty = {t["id"]: t["difficulty"] for t in all_tasks}
    rows = []
    for s in systems:
        costs: "dict[str, list[float]]" = {}
        for r in results:
            if r["system"] == s.name and r["status"] == "ok" and r["task"] in difficulty:
                costs.setdefault(difficulty[r["task"]], []).append(r["cost_usd"])
        if not costs:
            continue
        per = {d: sum(v) / len(v) for d, v in costs.items()}
        total, assumed = 0.0, 0
        for t in all_tasks:
            if t["difficulty"] in per:
                total += per[t["difficulty"]]
            else:
                total += estimate_call(s, t)[0]
                assumed += 1
        rows.append({"system": s.name, "label": s.label,
                     "per_difficulty_usd": {d: round(c, 4) for d, c in per.items()},
                     "full_run_usd": round(total, 2), "tasks_on_assumption": assumed})
    if not rows:
        return None
    return {"rows": rows, "total_usd": round(sum(r["full_run_usd"] for r in rows), 2)}


# ─── scoring ─────────────────────────────────────────────────────────────────

def _scorable(files: "list[dict]") -> "list[dict]":
    # RPForge appends its own README; raw models may write one. Neither is code.
    return [f for f in files or [] if (f.get("name") or "").lower() != "readme.md"]


async def score_output(raw_or_files, framework: str, prompt: str, truncated: bool,
                       title: str = "", kit: bool = False) -> dict:
    """Objective score of one output. `works` = a usable, complete resource
    whose Lua compiles, whose NUI JS parses, whose manifest is valid and which
    (when the FXServer stage is configured) boots without console errors.
    `pass` = works AND no critical/high security/manifest finding. RPForge's
    own style validator is recorded but never decides pass/fail."""
    if isinstance(raw_or_files, str):
        files = ai_generator.parse_script_output(raw_or_files)[0]
        if kit:
            # RPForge's raw answer never holds the UI kit its page links: the
            # server adds that file (ui_kit.attach), so the score reads the
            # resource as it is delivered. A no-op for a page that links none.
            files = ui_kit.attach(files)
    else:
        files = raw_or_files
    files = _scorable(files)
    style_errors = validate_script_files(files, framework=framework, description=prompt) if files else []
    report = await verify_pipeline.verify(files, framework, [], title)
    counts = verify_pipeline.counts(report)
    findings = report["findings"]
    compile_errors = [f for f in findings if f["rule"] in ("lua-syntax-error", "js-syntax-error")]
    incomplete = [f"{n}: {why}" for n, why in find_incomplete_files(files)]
    missing = find_missing_manifest_files(files)
    usable = has_usable_files(files)
    stages = {s["id"]: s for s in report["stages"]}
    boot = stages.get("boot", {}).get("status", "skipped")
    game_invalid = any(f["rule"] == "manifest-game-invalid" for f in findings)
    works = bool(usable and not truncated and not incomplete and not missing and not compile_errors
                 and not game_invalid and boot != "failed")
    crit_high = counts["critical"] + counts["high"]
    return {
        "files": len(files),
        "usable": usable,
        "truncated": truncated,
        "incomplete": incomplete,
        "missing_manifest_files": missing,
        "compile_errors": len(compile_errors),
        "lint_pass": not compile_errors and not any(
            f["stage"] == "lint" and f["severity"] in ("critical", "high") for f in findings),
        "counts": counts,
        "critical_high": crit_high,
        "boot": boot,
        "boot_note": stages.get("boot", {}).get("note", ""),
        "works": works,
        "pass": works and crit_high == 0,
        "style_validator_errors": len(style_errors),
        "rules": sorted({f["rule"] for f in findings if f["severity"] in ("critical", "high")}),
    }


# ─── running ─────────────────────────────────────────────────────────────────

async def _call_anthropic_raw(system: System, prompt: str) -> "tuple[str, bool, dict]":
    client = ai_generator._get_anthropic_client()
    async with client.messages.stream(model=system.model, max_tokens=system.max_tokens,
                                      messages=[{"role": "user", "content": prompt}]) as stream:
        resp = await stream.get_final_message()
    return ai_generator._first_text(resp), resp.stop_reason == "max_tokens", ai_generator._usage_dict(resp.usage)


async def _call_openai_compatible(system: System, prompt: str,
                                  transport: Optional[httpx.AsyncBaseTransport] = None) -> "tuple[str, bool, dict]":
    async with httpx.AsyncClient(timeout=1200, transport=transport) as client:
        r = await client.post(f"{system.base_url}/chat/completions",
                              headers={"Authorization": f"Bearer {system.key}"},
                              json={"model": system.model,
                                    "messages": [{"role": "user", "content": prompt}],
                                    system.token_param: system.max_tokens})
        r.raise_for_status()
        data = r.json()
    choice = (data.get("choices") or [{}])[0]
    text = (choice.get("message") or {}).get("content") or ""
    u = data.get("usage") or {}
    return text, choice.get("finish_reason") == "length", {
        "input_tokens": u.get("prompt_tokens", 0), "output_tokens": u.get("completion_tokens", 0)}


class PartialRunError(Exception):
    """An API error after the first model response arrived (the correction
    retry's call failed). Carries that response and its usage, so the record
    keeps what was already produced and billed."""

    def __init__(self, cause: BaseException, first: dict):
        super().__init__(f"{type(cause).__name__}: {cause}")
        self.first = first
        self.usage = first["usage"]


async def _run_rpforge(system: System, task: dict) -> dict:
    """The production path of generate_script, with the first model output
    kept aside so first-try quality can be scored too."""
    user, resolved = ai_generator._build_user_prompt(task["prompt"], task["framework"], "")
    with ai_generator._prompt_profile(resolved, _has_ui(task), kit=_kit(task)):
        messages = [{"role": "user", "content": user}]
        try:
            raw, truncated, usage = await ai_generator._claude_complete(messages, model=system.model)
        except ai_generator.UnusableOutputError as e:
            # A refusal (_claude_complete raises on one): a task RPForge failed,
            # scored like raw Claude's refusal, never an API error left out of
            # pass@1. What was written before it is not kept.
            usage = dict(e.usage or {})
            return {"first": {"raw": "", "truncated": False, "usage": usage}, "final_raw": None,
                    "final_files": None, "final_truncated": False, "usage": usage, "retried": False,
                    "error": str(e), "framework": resolved}
        first = {"raw": raw, "truncated": truncated, "usage": dict(usage)}
        try:
            result = await ai_generator._finish_script(messages, raw, truncated, usage, resolved,
                                                       task["prompt"], system.model)
            return {"first": first, "final_raw": result["raw"], "final_files": result["files"],
                    "final_truncated": result["truncated"], "usage": result["usage"],
                    "retried": bool((result.get("verification") or {}).get("retried")),
                    "error": None, "framework": resolved}
        except ai_generator.UnusableOutputError as e:
            total = e.usage or usage
            return {"first": first, "final_raw": None, "final_files": None, "final_truncated": truncated,
                    "usage": total, "retried": total.get("output_tokens", 0) > usage.get("output_tokens", 0),
                    "error": str(e), "framework": resolved}
        except Exception as e:  # the retry's API call failed
            raise PartialRunError(e, first) from e


async def run_one(system: System, task: dict, out_dir: Path, caller=None) -> dict:
    """Run one task on one system and score it. `caller` lets tests stand in
    for the model APIs."""
    t0 = time.monotonic()
    record = {"system": system.name, "task": task["id"], "status": "ok", "error": None}
    raw_dir = out_dir / "raw" / task["id"]
    raw_dir.mkdir(parents=True, exist_ok=True)
    try:
        if caller is not None:
            run = await caller(system, task)
        elif system.kind == "rpforge":
            run = await _run_rpforge(system, task)
        else:
            text, truncated, usage = await (_call_anthropic_raw(system, task["prompt"]) if system.kind == "anthropic"
                                            else _call_openai_compatible(system, task["prompt"]))
            run = {"first": {"raw": text, "truncated": truncated, "usage": usage}, "final_raw": text,
                   "final_files": None, "final_truncated": truncated, "usage": usage, "retried": False,
                   "error": None, "framework": task["framework"]}
    except Exception as e:  # an API error is a result, not a crash
        # Keep a response that did arrive (and was billed) before the failure.
        # A call that failed mid-stream reports no usage, so its cost is unknown.
        first = getattr(e, "first", None)
        usage = dict(getattr(e, "usage", None) or {})
        if first and first.get("raw"):
            (raw_dir / f"{system.name}.first.txt").write_text(first["raw"], encoding="utf-8")
        cost = usage_cost_usd(system, usage) if usage else 0.0
        error = str(e) if isinstance(e, PartialRunError) else f"{type(e).__name__}: {e}"
        record.update(status="error", error=error[:300], seconds=round(time.monotonic() - t0, 1),
                      usage=usage, cost_usd=round(cost, 4), cost_eur=round(cost * USD_TO_EUR, 4),
                      first=None, final=None, retried=False)
        return record
    seconds = round(time.monotonic() - t0, 1)
    (raw_dir / f"{system.name}.first.txt").write_text(run["first"]["raw"] or "", encoding="utf-8")
    if run.get("final_raw") is not None and run["final_raw"] != run["first"]["raw"]:
        (raw_dir / f"{system.name}.final.txt").write_text(run["final_raw"], encoding="utf-8")
    framework = run.get("framework") or task["framework"]
    ours = system.kind == "rpforge"
    first = await score_output(run["first"]["raw"], framework, task["prompt"], run["first"]["truncated"],
                               task["id"], kit=ours)
    if run.get("final_files") is not None:
        final = await score_output(run["final_files"], framework, task["prompt"], run["final_truncated"], task["id"])
    elif run.get("final_raw") is not None:
        final = await score_output(run["final_raw"], framework, task["prompt"], run["final_truncated"], task["id"],
                                   kit=ours)
    else:
        final = dict(first, works=False, **{"pass": False})
        record["error"] = run.get("error")
    cost = usage_cost_usd(system, run["usage"] or {})
    record.update(seconds=seconds, usage=run["usage"], cost_usd=round(cost, 4),
                  cost_eur=round(cost * USD_TO_EUR, 4), first=first, final=final,
                  retried=run.get("retried", False), delivered=run.get("final_raw") is not None)
    return record


async def run_tasks(systems: "list[System]", tasks: "list[dict]", out_dir: Path, max_usd: float,
                    caller=None) -> "tuple[list[dict], float, Optional[str]]":
    """Run every available system on every task, in order, under the budget:
    before each call reserve its worst case; stop for good when that would
    cross `max_usd`. Returns (results, spent_usd, hard_stop_reason)."""
    results: "list[dict]" = []
    spent = 0.0
    for task in tasks:
        for system in systems:
            if not system.available:
                continue
            _, worst = estimate_call(system, task)
            if spent + worst > max_usd:
                reason = (f"stopped before {system.name} / {task['id']}: its worst case ${worst:.2f} "
                          f"would exceed the ${max_usd:.2f} budget (spent ${spent:.2f})")
                print(reason)
                return results, spent, reason
            print(f"running {system.name} on {task['id']} (reserving ${worst:.2f}) ...", flush=True)
            record = await run_one(system, task, out_dir, caller=caller)
            spent += record["cost_usd"]
            results.append(record)
    return results, spent, None


# ─── metrics + report ────────────────────────────────────────────────────────

def summarize(systems: "list[System]", results: "list[dict]") -> dict:
    out = {}
    for s in systems:
        rows = [r for r in results if r["system"] == s.name and r["status"] == "ok"]
        errors = [r for r in results if r["system"] == s.name and r["status"] == "error"]
        if not rows:
            out[s.name] = {"label": s.label, "ran": 0, "api_errors": len(errors)}
            continue
        n = len(rows)
        works_final = sum(1 for r in rows if r["final"]["works"])
        cost_eur = sum(r["cost_eur"] for r in rows)
        scripts = [r for r in rows if r["final"]["files"] > 0]
        out[s.name] = {
            "label": s.label,
            "ran": n,
            "api_errors": len(errors),
            "first_try_pass_rate": round(sum(1 for r in rows if r["first"]["pass"]) / n, 3),
            "pass_rate_after_retry": round(sum(1 for r in rows if r["final"]["pass"]) / n, 3),
            "first_try_works_rate": round(sum(1 for r in rows if r["first"]["works"]) / n, 3),
            "works_rate_after_retry": round(works_final / n, 3),
            "critical_high_per_script": round(sum(r["final"]["critical_high"] for r in scripts) / len(scripts), 2)
            if scripts else None,
            "cost_eur_total": round(cost_eur, 4),
            "cost_eur_per_working_script": round(cost_eur / works_final, 4) if works_final else None,
            "retries": sum(1 for r in rows if r["retried"]),
            "avg_seconds": round(sum(r["seconds"] for r in rows) / n, 1),
            "tokens_in": sum((r["usage"] or {}).get("input_tokens", 0)
                             + (r["usage"] or {}).get("cache_read_input_tokens", 0)
                             + (r["usage"] or {}).get("cache_creation_input_tokens", 0) for r in rows),
            "tokens_out": sum((r["usage"] or {}).get("output_tokens", 0) for r in rows),
            "boot_measured": sum(1 for r in rows if r["final"]["boot"] in ("passed", "failed")),
        }
    return out


def _pct(x) -> str:
    return "—" if x is None else f"{x * 100:.0f}%"


def _eur(x) -> str:
    return "—" if x is None else f"€{x:.2f}"


def _cell(r: Optional[dict]) -> str:
    if r is None:
        return "not run"
    if r["status"] == "error":
        return "API error"
    f = r["final"]
    c = f["counts"]
    verdict = "pass" if f["pass"] else ("works" if f["works"] else "fails")
    first = "" if r["first"]["pass"] == f["pass"] else f" (first try: {'pass' if r['first']['pass'] else 'no'})"
    return (f"{verdict}{first}; C{c['critical']}/H{c['high']}/M{c['medium']}/L{c['low']}; "
            f"{_eur(r['cost_eur'])}; {r['seconds']}s")


def headline_rows(systems: "list[System]", results: "list[dict]", estimate: dict) -> "list[dict]":
    """The usual model-comparison table: per system that completed a task —
    tasks solved (delivered output passes), pass@1, cost for the whole task
    set. Sorted by pass@1, then cost; API errors are left out."""
    measured = {r["system"]: r for r in ((estimate.get("measured") or {}).get("rows") or [])}
    rows = []
    for s in systems:
        done = [r for r in results if r["system"] == s.name and r["status"] == "ok"]
        if not done:
            continue
        solved = sum(1 for r in done if r["final"]["pass"])
        rows.append({"system": s.name, "label": s.label, "ours": s.kind == "rpforge", "solved": solved,
                     "n": len(done), "pass_at_1": solved / len(done),
                     "api_errors": sum(1 for r in results if r["system"] == s.name and r["status"] == "error"),
                     "full_run_usd": (measured.get(s.name) or {}).get("full_run_usd")})
    rows.sort(key=lambda r: (-r["pass_at_1"], r["full_run_usd"] if r["full_run_usd"] is not None else float("inf")))
    return rows


def _credits(tier: str) -> str:
    n = model_tiers.TIERS[tier]["credits"]
    return f"{n} credit{'' if n == 1 else 's'}"


def render_report(meta: dict, systems: "list[System]", tasks: "list[dict]", results: "list[dict]",
                  summary: dict, estimate: dict, self_check: "list[dict]") -> str:
    ran = [s for s in systems if summary.get(s.name, {}).get("ran")]
    L = [f"# RP Forge benchmark — {meta['mode']} run, {meta['date']}", ""]
    rendered = f" · report re-rendered by `{meta['rendered_by']}`" if meta.get("rendered_by") else ""
    L += [f"Commit `{meta['git_commit']}`{rendered} · tasks file `{meta['tasks_file']}` · "
          f"{len(tasks)} task(s): {', '.join(t['id'] for t in tasks)}", ""]
    head = headline_rows(systems, results, estimate)
    if head:
        L += ["## Headline", "",
              f"| Model | Tasks solved | Pass@1 | Estimated cost for {estimate['tasks']} tasks |", "|---|---|---|---|"]
        for h in head:
            cells = [h["label"], f"{h['solved']}/{h['n']}", f"{h['pass_at_1'] * 100:.1f}%",
                     "—" if h["full_run_usd"] is None else f"${h['full_run_usd']:.2f} (API list price)"]
            if h["ours"]:
                cells = [f"**{c}**" for c in cells]
            L.append("| " + " | ".join(cells) + " |")
        api_errors = sum(h["api_errors"] for h in head)
        L += ["", "Solved = the one resource the system delivered works (complete, Lua compiles, NUI JS parses, "
              "valid manifest; boots when the FXServer check runs) and has no critical or high security finding. "
              "Pass@1 = solved ÷ tasks, one delivered answer per task; RPForge's internal correction retry is "
              "part of producing that answer. Cost = the API list price of this run's real token usage, "
              f"extrapolated per difficulty to all {estimate['tasks']} tasks. On rpforge.co a build costs "
              f"{_credits('standard')} (RPForge Basic, the site's Standard tier) or {_credits('pro')} "
              "(RPForge 2.0), and failed builds are never charged."
              + (f" {api_errors} task run(s) that ended in an API error are left out." if api_errors else ""), ""]
        if len(tasks) < estimate["tasks"]:
            L += [f"**{len(tasks)}-task smoke run: too few tasks to rank the systems.** Read the method, every "
                  "task and the limitations below before quoting any number.", ""]
        else:
            L += ["One run per task; read the limitations below before quoting any number.", ""]
    rescored = meta.get("rescored")
    if rescored:
        labels = {s.name: s.label for s in systems}
        L += ["## Re-scored after the run", "",
              f"The saved outputs were re-scored with the scorer at commit `{rescored['by']}` — no model was "
              "called again; tokens, cost and time are the run's. What a system delivered is kept as it "
              f"happened. Why: {rescored['note']}", ""]
        if rescored["changed"]:
            L += ["| Task | System | First try | Delivered | Critical+high |", "|---|---|---|---|---|"]
            L += [f"| `{c['task']}` | {labels.get(c['system'], c['system'])} | {c['first'][0]} → {c['first'][1]} | "
                  f"{c['delivered'][0]} → {c['delivered'][1]} | {c['critical_high'][0]} → {c['critical_high'][1]} |"
                  for c in rescored["changed"]] + [""]
        else:
            L += ["No verdict changed.", ""]
    L += ["## Method", "",
          "- Every system received the **identical prompt string** stored in `benchmarks/tasks.jsonl` "
          "(sha256 prefixes in the task table). RPForge systems run the production ScriptForge pipeline "
          "(system prompt, request preprocessing, static validation + verification, one correction retry). "
          "Raw systems receive the prompt as the only message: no system prompt, no retry.",
          "- Every output is scored by the same verification pipeline (`backend/verify_pipeline.py`): "
          "Lua 5.4 compile check (FiveM's CfxLua extensions rewritten first), selene when installed, "
          "`node --check` for NUI JavaScript, the security rules in `docs/security_rules.md`, "
          "manifest/framework checks, and a headless FXServer boot when configured.",
          "- **works** = a usable, complete resource (fxmanifest + ≥2 files, not truncated, no file cut "
          "off mid-construct, every manifest-referenced file present), Lua that compiles, NUI JS that "
          "parses, a valid `game`, and no FXServer console error when the boot ran. **pass** = works and "
          "zero critical/high findings. RPForge's own style validator is recorded but never decides "
          "pass/fail in scoring, so raw models are not graded on RPForge's house style. Inside the "
          "RPForge pipeline the same validator drives the correction retry and can refuse delivery — "
          "that is product behaviour and is measured as such.",
          "- First try = the first model response. After retry = what the system finally delivers "
          "(identical to first try for systems without a retry loop).",
          f"- Cost uses each provider's list price per token from the recorded usage, converted at "
          f"USD→EUR {meta['usd_to_eur']}. Budget hard stop: ${meta['max_usd']:.2f} "
          "(each call reserves its worst case before it starts).",
          "- No live game server or third-party resource is touched. The FXServer boot (when enabled) "
          "is a local container with stub dependencies.", ""]
    L += ["## Systems", "", "| System | Model | Request settings | Status |", "|---|---|---|---|"]
    for s in systems:
        m = summary.get(s.name, {})
        if m.get("ran"):
            status = f"ran {m['ran']} task(s)" + (f", {m['api_errors']} API error(s)" if m.get("api_errors") else "")
        elif m.get("api_errors"):
            status = f"API error on all {m['api_errors']} attempted task(s)"
        else:
            status = f"skipped — {s.skip_reason}" if s.skip_reason else "not run"
        L.append(f"| {s.label} | `{s.model or '—'}` | {s.settings or '—'} | {status} |")
    L.append("")
    L += [f"Pipeline on this machine: lint = {', '.join(meta['lint_tools'])}; "
          f"FXServer boot = {meta['boot']}.", ""]

    L += ["## Results", ""]
    errors = [r for r in results if r["status"] == "error"]
    if meta.get("spent_usd") is not None and results:
        L += [f"Spent: ${meta['spent_usd']:.2f} (≈ €{meta['spent_eur']:.2f}) of the ${meta['max_usd']:.2f} budget.", ""]
    if meta.get("hard_stop"):
        L += [f"**Budget hard stop:** {meta['hard_stop']}.", ""]
    if not results:
        L += ["**No system was run**, so this report contains no model results and supports no "
              "comparison between systems. The harness, the identical prompts, the budget guard and the "
              "scoring pipeline were exercised; supply the keys listed above to collect data.", ""]
    elif not ran:
        L += ["**No run completed**: every call ended in an API error (listed below), so there are no "
              "results to compare.", ""]
    else:
        L += ["| System | Tasks | First-try pass | Pass after retry | Works after retry | "
              "Critical+high / script | Cost / working script | Total cost | Retries | Avg time |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for s in ran:
            m = summary[s.name]
            L.append(f"| {s.label} | {m['ran']} | {_pct(m['first_try_pass_rate'])} | "
                     f"{_pct(m['pass_rate_after_retry'])} | {_pct(m['works_rate_after_retry'])} | "
                     f"{m['critical_high_per_script']} | {_eur(m['cost_eur_per_working_script'])} | "
                     f"{_eur(m['cost_eur_total'])} | {m['retries']} | {m['avg_seconds']}s |")
        L.append("")
        L += [f"Sample size: {len(tasks)} task(s), one run each. Differences of a task or two are noise "
              "at this size; no statistical significance is claimed.", ""]
    if errors:
        labels = {s.name: s.label for s in systems}
        L += ["API errors (excluded from the rates above; the cost counts only responses that arrived "
              "before the error — a call that failed mid-stream may still have been billed):", ""]
        L += [f"- `{r['task']}` / {labels.get(r['system'], r['system'])}: {r['error']} — {_eur(r['cost_eur'])}"
              for r in errors] + [""]

    L += ["## Every task", "", "| Task | Framework | Difficulty | Prompt | " + " | ".join(s.label for s in systems) + " |",
          "|---|---|---|---|" + "---|" * len(systems)]
    index = {(r["system"], r["task"]): r for r in results}
    for t in tasks:
        cells = [_cell(index.get((s.name, t["id"]))) for s in systems]
        L.append(f"| `{t['id']}` | {t['framework']} | {t['difficulty']} | `{prompt_hash(t['prompt'])}` | "
                 + " | ".join(cells) + " |")
    L.append("")
    L.append("Cell: verdict; findings Critical/High/Medium/Low on the delivered output; cost; wall time.")
    L.append("")

    L += ["## Where RPForge loses", ""]
    losses = _losses(systems, tasks, results)
    if not ran:
        L += ["Not measurable: no system ran.", ""]
    elif not losses:
        L += ["No task in this run where a non-RPForge system beat an RPForge system on pass/works or on "
              "critical+high findings. With this sample size that is not evidence of general superiority.", ""]
    else:
        L += [f"- `{l['task']}`: {l['winner']} beat {l['loser']} — {l['why']}" for l in losses] + [""]

    L += ["## Limitations (read before quoting any number)", "",
          "- Static analysis: the security rules flag known patterns; they can miss vulnerabilities and "
          "can misfire. A clean scan is not proof of a secure script.",
          "- Home-field bias: the rules and RPForge's system prompt were written by the same team and "
          "target the same failure patterns. Expect RPForge to score better on these rules than on an "
          "independent audit. The per-rule IDs are in scores.json so others can re-weigh them.",
          "- One sample per task and system; LLM output varies between runs.",
          "- Without an FXServer license key the boot stage is skipped, so \"works\" means compiles and is "
          "structurally complete — not \"starts on a server\".",
          "- Client scripts and event handlers are never executed; behaviour is not tested.", ""]

    measured = estimate.get("measured")
    L += ["## Full-run cost estimate", ""]
    if measured:
        L += [f"**From this run's real spend:** each system's measured cost for a task of each difficulty, "
              f"applied to all {estimate['tasks']} tasks. One measured task per difficulty, so treat it as "
              "rough.", "",
              "| System | Measured cost per task (easy / medium / hard) | Full run |", "|---|---|---|"]
        for row in measured["rows"]:
            per = row["per_difficulty_usd"]
            cells = " / ".join(f"${per[d]:.2f}" if d in per else "—" for d in ("easy", "medium", "hard"))
            note = (f" ({row['tasks_on_assumption']} task(s) on the assumed estimate)"
                    if row["tasks_on_assumption"] else "")
            L.append(f"| {row['label']} | {cells} | ${row['full_run_usd']:.2f}{note} |")
        L += ["", f"Total: **${measured['total_usd']:.2f}** (≈ €{measured['total_usd'] * meta['usd_to_eur']:.2f}).",
              "", "The pre-run estimate from assumed token counts, for comparison:", ""]
    else:
        L += [f"For all {estimate['tasks']} tasks — **an estimate from assumed token counts, not a "
              "measurement** (no run with real usage exists yet):", ""]
    L += ["| System | Expected (no retries) | Worst case | Available now |", "|---|---|---|---|"]
    for row in estimate["rows"]:
        exp = "—" if row["expected_usd"] is None else f"${row['expected_usd']:.2f}"
        worst = "—" if row["worst_usd"] is None else f"${row['worst_usd']:.2f}"
        L.append(f"| {row['label']} | {exp} | {worst} | {'yes' if row['available'] else 'no'} |")
    L += ["", f"Total for the priced systems: expected **${estimate['total_expected_usd']:.2f}**, worst case "
              f"${estimate['total_worst_usd']:.2f} (≈ €{estimate['total_expected_usd'] * meta['usd_to_eur']:.2f} "
              f"expected). Budget: ${meta['max_usd']:.2f}.",
          "",
          f"Assumptions: output tokens per task {estimate['assumptions']['expected_output_tokens']} "
          "(capped by each system's ceiling, thinking included), "
          f"{estimate['assumptions']['input_pricing']}; expected = {estimate['assumptions']['expected_assumes']}; "
          f"worst = {estimate['assumptions']['worst_assumes']}. Raw OpenAI/Gemini/Mistral/DeepSeek/xAI "
          "are not estimated until their model and price are configured.", ""]
    expected_total = measured["total_usd"] if measured else estimate["total_expected_usd"]
    reserve = estimate.get("largest_call_worst_usd") or 0.0
    if expected_total + reserve > meta["max_usd"]:
        L += [f"A full run needs BENCH_MAX_USD of about ${expected_total + reserve:.2f} or more: the expected "
              f"${expected_total:.2f} plus ${reserve:.2f}, the largest single-call reservation (the guard "
              f"reserves each call's worst case before it starts). With ${meta['max_usd']:.2f} it would "
              "hard-stop part-way. Raise BENCH_MAX_USD or run fewer systems/tasks.", ""]

    L += ["## Scorer self-check (not benchmark data)", "",
          "The scoring pipeline run on resources already committed under `generated/` (earlier RPForge "
          "outputs whose prompts are not in this benchmark). It shows the scorer works end to end; it is "
          "not evidence about any model.", "",
          "| Resource | Works | Compile errors | Critical | High | Medium | Low | Boot |",
          "|---|---|---|---|---|---|---|---|"]
    for s in self_check:
        c = s["counts"]
        L.append(f"| `{s['resource']}` | {'yes' if s['works'] else 'no'} | {s['compile_errors']} | "
                 f"{c['critical']} | {c['high']} | {c['medium']} | {c['low']} | {s['boot']} |")
    L.append("")
    return "\n".join(L)


def _losses(systems, tasks, results) -> "list[dict]":
    index = {(r["system"], r["task"]): r for r in results if r["status"] == "ok"}
    rp = [s for s in systems if s.kind == "rpforge"]
    others = [s for s in systems if s.kind != "rpforge"]
    out = []
    for t in tasks:
        for a in rp:
            ra = index.get((a.name, t["id"]))
            if not ra:
                continue
            for b in others:
                rb = index.get((b.name, t["id"]))
                if not rb:
                    continue
                fa, fb = ra["final"], rb["final"]
                why = None
                if fb["pass"] and not fa["pass"]:
                    why = "passed while RPForge did not"
                elif fb["works"] and not fa["works"]:
                    why = "produced a working resource while RPForge did not"
                elif fb["works"] == fa["works"] and fb["critical_high"] < fa["critical_high"]:
                    why = f"fewer critical+high findings ({fb['critical_high']} vs {fa['critical_high']})"
                if why:
                    if ra.get("error"):   # RPForge delivered nothing: say why
                        why += f" ({a.label} delivered nothing: {ra['error'][:200]})"
                    out.append({"task": t["id"], "winner": b.label, "loser": a.label, "why": why})
    return out


async def scorer_self_check() -> "list[dict]":
    from fivem_lint import load_resource
    rows = []
    for path in sorted((ROOT / "generated").iterdir()):
        if not path.is_dir():
            continue
        files = load_resource(str(path))
        fw = "ESX" if path.name.endswith("_esx") else None
        score = await score_output(files, fw, "", False, path.name)
        rows.append({"resource": f"generated/{path.name}", **{k: score[k] for k in (
            "works", "compile_errors", "counts", "boot")}})
    return rows


def git_commit() -> str:
    """Short HEAD, suffixed '+dirty' when tracked code has uncommitted changes
    (benchmark results themselves are outputs, not code, and do not count)."""
    try:
        head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=10).stdout.strip() or "unknown"
        dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no",
                                "--", ".", ":(exclude)benchmarks/results"],
                               capture_output=True, text=True, timeout=10).stdout.strip()
        return head + ("+dirty" if dirty else "")
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"


def systems_from_scores(stored: "list[dict]") -> "list[System]":
    """The systems of a finished run (for --render): the stored availability,
    model and prices, with today's label and settings text for the
    Anthropic-backed systems this runner defines."""
    current = {s.name: s for s in build_systems({})}
    systems = []
    for d in stored:
        pin, pout = d.get("price_usd_per_mtok") or [None, None]
        s = System(d["name"], d["label"], d["kind"], d.get("model"), price_in=pin, price_out=pout,
                   max_tokens=d.get("max_tokens") or 0, skip_reason=d.get("skip_reason"),
                   settings=d.get("settings") or "")
        cur = current.get(d["name"])
        if cur is not None and cur.kind in ("rpforge", "anthropic"):
            s.label, s.settings, s.calls_worst, s.tier = cur.label, cur.settings, cur.calls_worst, cur.tier
        systems.append(s)
    return systems


def render_existing(out_dir: Path, tasks_file: Path = TASKS_FILE) -> int:
    """Re-render report.md of a finished run from its scores.json (refreshing
    the derived parts of scores.json too) without calling any model."""
    scores = json.loads((out_dir / "scores.json").read_text(encoding="utf-8"))
    all_tasks = load_tasks(tasks_file)
    by_id = {t["id"]: t for t in all_tasks}
    meta = dict(scores["meta"], rendered_by=git_commit())
    tasks = [by_id[i] for i in meta["task_ids"] if i in by_id]
    systems = systems_from_scores(scores["systems"])
    results = scores["results"]
    summary = summarize(systems, results)
    estimate = estimate_run(systems, all_tasks)
    estimate["measured"] = measured_estimate(systems, results, all_tasks)
    scores.update(meta=meta, systems=[s.describe() for s in systems], summary=summary, estimate_full_run=estimate)
    (out_dir / "scores.json").write_text(json.dumps(scores, indent=2) + "\n", encoding="utf-8")
    (out_dir / "report.md").write_text(render_report(meta, systems, tasks, results, summary, estimate,
                                                     scores.get("scorer_self_check") or []), encoding="utf-8")
    print(f"re-rendered {out_dir / 'report.md'}")
    return 0


async def rescore_existing(out_dir: Path, note: str, tasks_file: Path = TASKS_FILE) -> int:
    """Re-score a finished run's saved raw outputs with the current scorer —
    after a scorer fix — keeping its usage, cost and time, record what changed
    and why in the report, and re-render. No model is called. A system's
    delivery is kept as it happened: an output RPForge did not deliver stays
    undelivered."""
    scores = json.loads((out_dir / "scores.json").read_text(encoding="utf-8"))
    by_id = {t["id"]: t for t in load_tasks(tasks_file)}

    def verdict(x: dict) -> str:
        return "pass" if x["pass"] else ("works" if x["works"] else "fails")

    changed = []
    for r in scores["results"]:
        first_path = out_dir / "raw" / r["task"] / f"{r['system']}.first.txt"
        if r["status"] != "ok" or r["task"] not in by_id or not first_path.exists():
            continue
        task = by_id[r["task"]]
        first_raw = first_path.read_text(encoding="utf-8")
        ours = r["system"].startswith("rpforge")
        first = await score_output(first_raw, task["framework"], task["prompt"], r["first"]["truncated"], task["id"],
                                   kit=ours)
        if r.get("delivered"):
            final_path = first_path.with_name(f"{r['system']}.final.txt")
            final_raw = final_path.read_text(encoding="utf-8") if final_path.exists() else first_raw
            final = await score_output(final_raw, task["framework"], task["prompt"], r["final"]["truncated"],
                                       task["id"], kit=ours)
        else:
            final = dict(first, works=False, **{"pass": False})
        before = (verdict(r["first"]), verdict(r["final"]), r["final"]["critical_high"])
        after = (verdict(first), verdict(final), final["critical_high"])
        if before != after:
            changed.append({"task": r["task"], "system": r["system"],
                            "first": [before[0], after[0]], "delivered": [before[1], after[1]],
                            "critical_high": [before[2], after[2]]})
        r["first"], r["final"] = first, final
    scores["meta"]["rescored"] = {"by": git_commit(), "note": note, "changed": changed}
    (out_dir / "scores.json").write_text(json.dumps(scores, indent=2) + "\n", encoding="utf-8")
    print(f"re-scored {sum(1 for r in scores['results'] if r['status'] == 'ok')} run(s); "
          f"{len(changed)} verdict(s) changed")
    return render_existing(out_dir, tasks_file)


async def main_async(args) -> int:
    if args.rescore:
        if not args.note:
            raise SystemExit("--rescore needs --note: say what changed in the scorer and why")
        return await rescore_existing(Path(args.rescore), args.note, Path(args.tasks))
    if args.render:
        return render_existing(Path(args.render), Path(args.tasks))
    all_tasks = load_tasks(Path(args.tasks))
    if args.full:
        tasks, mode = all_tasks, "full"
    else:
        tasks = [t for t in all_tasks if t.get("smoke")][:args.smoke] or all_tasks[:args.smoke]
        mode = f"smoke ({len(tasks)} tasks)"
    systems = build_systems()
    if args.systems:
        wanted = set(args.systems.split(","))
        systems = [s for s in systems if s.name in wanted]
    max_usd = float(args.max_usd)
    estimate = estimate_run(systems, all_tasks)

    print(f"Full-run estimate ({len(all_tasks)} tasks):")
    for row in estimate["rows"]:
        exp = "n/a" if row["expected_usd"] is None else f"${row['expected_usd']:.2f}"
        worst = "n/a" if row["worst_usd"] is None else f"${row['worst_usd']:.2f}"
        print(f"  {row['label']:<55} expected {exp:>8}  worst {worst:>8}  "
              f"{'available' if row['available'] else 'skipped'}")
    print(f"  total (priced systems): expected ${estimate['total_expected_usd']:.2f}, "
          f"worst ${estimate['total_worst_usd']:.2f}; budget ${max_usd:.2f}")
    if args.estimate_only:
        return 0

    date = dt.date.today().isoformat()
    out_dir = Path(args.out) if args.out else RESULTS_DIR / date
    out_dir.mkdir(parents=True, exist_ok=True)

    results, spent, hard_stop = await run_tasks(systems, tasks, out_dir, max_usd)
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(exist_ok=True)
    if not any(raw_dir.iterdir()):
        (raw_dir / "README.md").write_text(
            "No model responses in this run: no system was available (see report.md, Systems).\n",
            encoding="utf-8")
    summary = summarize(systems, results)
    estimate["measured"] = measured_estimate(systems, results, all_tasks)
    lint_tools = lua_lint.run_lint([{"name": "x.lua", "content": "local x = 1"}])["tools"]
    boot_ok, boot_note = fxserver_boot.availability()
    meta = {
        "date": date, "mode": mode, "git_commit": git_commit(),
        "tasks_file": str(Path(args.tasks).relative_to(ROOT)) if Path(args.tasks).is_absolute() else args.tasks,
        "task_ids": [t["id"] for t in tasks], "max_usd": max_usd, "spent_usd": round(spent, 4),
        "spent_eur": round(spent * USD_TO_EUR, 4), "usd_to_eur": USD_TO_EUR, "hard_stop": hard_stop,
        "lint_tools": lint_tools, "boot": "enabled" if boot_ok else f"skipped ({boot_note})",
        "prompt_hashes": {t["id"]: prompt_hash(t["prompt"]) for t in tasks},
    }
    self_check = await scorer_self_check()
    scores = {"meta": meta, "systems": [s.describe() for s in systems], "results": results,
              "summary": summary, "estimate_full_run": estimate, "scorer_self_check": self_check}
    (out_dir / "scores.json").write_text(json.dumps(scores, indent=2) + "\n", encoding="utf-8")
    (out_dir / "report.md").write_text(render_report(meta, systems, tasks, results, summary, estimate, self_check),
                                       encoding="utf-8")
    ran = sum(1 for r in results if r["status"] == "ok")
    print(f"{mode}: {ran} system/task run(s), spent ${spent:.2f}. Wrote {out_dir}/report.md and scores.json")
    skipped = [f"{s.name} ({s.skip_reason})" for s in systems if not s.available]
    if skipped:
        print("skipped: " + "; ".join(skipped))
    return 0


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--full", action="store_true", help="run all tasks (default: smoke run)")
    p.add_argument("--smoke", type=int, default=3, help="smoke run size (default 3)")
    p.add_argument("--tasks", default=str(TASKS_FILE))
    p.add_argument("--systems", default="", help="comma-separated system names to include")
    p.add_argument("--max-usd", default=os.getenv("BENCH_MAX_USD", str(DEFAULT_MAX_USD)))
    p.add_argument("--out", default="", help="output directory (default benchmarks/results/<date>)")
    p.add_argument("--estimate-only", action="store_true", help="print the full-run estimate and exit")
    p.add_argument("--render", default="", metavar="DIR",
                   help="re-render report.md of a finished run directory from its scores.json (no model calls)")
    p.add_argument("--rescore", default="", metavar="DIR",
                   help="re-score a finished run's saved raw outputs with the current scorer (no model calls); "
                        "needs --note")
    p.add_argument("--note", default="", help="with --rescore: what changed in the scorer and why")
    return p.parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main_async(parse_args())))
