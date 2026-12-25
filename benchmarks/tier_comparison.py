"""The same real prompts on Standard, Pro, RPForge 2.0 as it was and as it is now.

    cd backend && .venv/bin/python ../benchmarks/tier_comparison.py <builds.jsonl>
    cd backend && .venv/bin/python ../benchmarks/tier_comparison.py <builds.jsonl> --run --max-eur 25

Without --run it calls no model: it prints the ten prompts by number, how the
site would build each one, and what the run is expected to cost and can cost at
most. With --run it spends real money, under the hard stop --max-eur: a build
starts only while everything spent so far, plus the worst case of the builds
still running, plus its own, stays under it.

The prompts come from the builds.jsonl that backend/tools/failed_generations_export.py
writes from the production database — a folder outside the repo, because it
holds users' own words. Ten of them: the ones named with --ids (by default the
five the owner named) and, up to --count, delivered first builds spread evenly
from the smallest to the largest. `--benchmark-tasks` takes ten hard tasks of
tasks.jsonl instead, when there is no export.

Each prompt is built as the site builds it: one generation when the size check
passes, else in parts at the offer's price (main._chat_build), with the same
checks, the same one correction and the same cost cap. The four configurations
differ in the model and its tier only, and are pinned here: RPFORGE_PRO_MODEL
and RPFORGE_2_MODEL do not change them.

Written beside builds.jsonl, in tier-comparison/: every resource, ledger.json
(a second run skips what it holds and counts what it cost) and REPORT.md, which
holds numbers only — no prompt, no code.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "backend" / "tools")]

import ai_generator  # noqa: E402
import build_size  # noqa: E402
import ui_kit  # noqa: E402
from admin_metrics import USD_TO_EUR  # noqa: E402
from failed_generations_export import inside_a_repository  # noqa: E402
from model_tiers import (  # noqa: E402
    COST_FLOOR_PER_CREDIT, PRICING, TierModel, build_cost_cap_usd, model_max_tokens, tier_credits, usage_cost_usd)

NAMED = (245, 240, 202, 194, 173)
BYTES_PER_TOKEN = 3.2      # build_size's unit of code
ASSUMED_CODE_TOKENS = 9000  # a prompt with neither a measured size nor files on record
CORRECTED_SHARE = 0.35     # builds that take the one correction, which writes every file again
PARTS_SHARE = 0.8          # of its cap that a build in parts spent (2026-11-30: €0.47 of €0.60)


class Config(NamedTuple):
    key: str
    label: str
    model: TierModel

    @property
    def tier(self) -> str:
        return self.model.tier


CONFIGS = (
    Config("standard", "Standard", TierModel("claude-sonnet-5-5", "standard")),
    Config("pro", "Pro (new)", TierModel("claude-sonnet-5-6", "plus")),
    Config("2.0-old", "RPForge 2.0, before", TierModel("claude-opus-5-5", "pro")),
    Config("2.0-new", "RPForge 2.0, now", TierModel("claude-opus-5-6", "pro")),
)


# ── The prompts ──────────────────────────────────────────────────────────────

def code_tokens(row: dict) -> Optional[int]:
    """The code a delivered build came to, None without files on record."""
    size = sum(f.get("bytes") or 0 for f in row.get("files") or []
               if not (f.get("name") or "").lower().endswith("readme.md"))
    return int(size / BYTES_PER_TOKEN) or None


def usable(row: dict) -> bool:
    """A first build from words alone: an update needs the resource it changed
    and a screenshot build its images, neither of which an export holds."""
    return bool((row.get("spec") or "").strip()) and not row.get("edit") and not row.get("images")


def pick(rows: "dict[int, dict]", named: "tuple[int, ...]", count: int) -> "tuple[list[dict], list[str]]":
    """The named builds, then delivered ones spread evenly over their size, no
    prompt twice. (rows, what could not be used and why)."""
    chosen, notes = [], []
    for i in named:
        if i not in rows:
            notes.append(f"#{i} is not in the export")
        elif not usable(rows[i]):
            notes.append(f"#{i} is an update or was sent with a screenshot: it cannot be built from its words alone")
        else:
            chosen.append(rows[i])
    seen = {r["spec"].strip() for r in chosen}
    others = {}
    for r in rows.values():
        if usable(r) and r.get("delivered") and not r.get("admin") and r["spec"].strip() not in seen:
            others.setdefault(r["spec"].strip(), r)
    pool = sorted(others.values(), key=lambda r: (code_tokens(r) or 0, r["id"]))
    need = min(max(0, count - len(chosen)), len(pool))
    if need:
        step = (len(pool) - 1) / max(1, need - 1)
        chosen += [pool[round(i * step)] for i in range(need)]
    if len(chosen) < count:
        notes.append(f"only {len(chosen)} prompts of {count}")
    return chosen, notes


def benchmark_rows(count: int) -> "list[dict]":
    lines = (ROOT / "benchmarks" / "tasks.jsonl").read_text(encoding="utf-8").splitlines()
    tasks = [json.loads(line) for line in lines if line.strip()]
    order = {"hard": 0, "medium": 1}
    tasks.sort(key=lambda t: order.get(t["difficulty"], 2))
    return [{"id": t["id"], "spec": t["description"], "words": t["description"], "framework": t["framework"]}
            for t in tasks[:count]]


# ── How the site builds one, and what that costs ─────────────────────────────

class Plan(NamedTuple):
    parts: bool             # the size check stops it: built in parts
    credits: int
    expected_usd: float
    worst_usd: float


def input_tokens(row: dict) -> "tuple[int, int]":
    """(the system prompt, the user turn) of a first call, roughly."""
    user, framework = ai_generator._build_user_prompt(row["spec"], row.get("framework") or "QBCore", "")
    system = len(ai_generator.generation_system_prompt(framework))
    kit = ai_generator.kit_use(row["spec"]) if ai_generator.wants_nui_design(row["spec"]) else None
    if kit is not None:
        system += len(ui_kit.build_prompt(kit.bases))
    return int(system / 3), int(len(user) / 3)


def plan(row: dict, config: Config) -> Plan:
    tier, model = config.tier, config.model
    size = build_size.check_turn(row["words"], tier) if row.get("words") else None
    if size is not None and not size.fits:
        credits = build_size.split_offer(size, tier, USD_TO_EUR).parts_credits
        cap = build_cost_cap_usd(tier, USD_TO_EUR, credits)
        return Plan(True, credits, cap * PARTS_SHARE, cap)
    code = code_tokens(row) or (size.needed if size else ASSUMED_CODE_TOKENS)
    output = min(model_max_tokens(model), code / build_size.CODE_OF_OUTPUT[tier])
    system, user = input_tokens(row)
    price = PRICING[model]
    first = (system * price["cache_write"] + user * price["input"] + output * price["output"]) / 1e6
    correction = (system * price["cache_read"] + (user + output) * price["input"] + output * price["output"]) / 1e6
    cap = build_cost_cap_usd(tier, USD_TO_EUR)
    return Plan(False, tier_credits(tier), min(cap, first + CORRECTED_SHARE * correction), cap)


def estimate(rows: "list[dict]", configs=CONFIGS) -> "tuple[str, float, float]":
    """(the text to show, expected €, worst €)."""
    out = [f"{len(rows)} prompts on {len(configs)} configurations: {len(rows) * len(configs)} builds. No model was called.", "",
           "| Configuration | in one generation | in parts | expected | at most |", "|---|---|---|---|---|"]
    total = worst = 0.0
    for c in configs:
        plans = [plan(r, c) for r in rows]
        e, w = (sum(getattr(p, f) for p in plans) * USD_TO_EUR for f in ("expected_usd", "worst_usd"))
        total, worst = total + e, worst + w
        out.append(f"| {c.label} | {sum(not p.parts for p in plans)} | {sum(p.parts for p in plans)} | €{e:.2f} | €{w:.2f} |")
    out += [f"| **Together** | | | **€{total:.2f} (${total / USD_TO_EUR:.2f})** | **€{worst:.2f} (${worst / USD_TO_EUR:.2f})** |", "",
            f"Expected: the code each prompt came to (or its size estimate) at each tier's share of code in its output, "
            f"{CORRECTED_SHARE:.0%} of the builds corrected once. At most: every build at its cost cap.", "",
            "| Prompt | framework | " + " | ".join(c.label for c in configs) + " |", "|---|---|" + "---|" * len(configs)]
    for r in rows:
        cells = []
        for c in configs:
            p = plan(r, c)
            cells.append(f"{'in parts, ' if p.parts else ''}{p.credits} cr, ~€{p.expected_usd * USD_TO_EUR:.2f}")
        out.append(f"| {name(r)} | {r.get('framework') or 'QBCore'} | " + " | ".join(cells) + " |")
    return "\n".join(out), total, worst


def name(row: dict) -> str:
    return f"#{row['id']}" if isinstance(row["id"], int) else str(row["id"])


# ── The run ──────────────────────────────────────────────────────────────────

async def build(row: dict, config: Config, p: Plan, folder: Path) -> dict:
    """One build through the site's own pipeline, and what came of it."""
    spend = ai_generator.track_spend()
    framework = row.get("framework") or "QBCore"
    events = (ai_generator.stream_build_in_parts(row["spec"], framework, model=config.model, credits=p.credits)
              if p.parts else ai_generator.stream_generate_script(row["spec"], framework, "", model=config.model))
    started, result, error = time.monotonic(), None, None
    try:
        async for kind, payload in events:
            if kind == "done":
                result = payload
    except ai_generator.UnusableOutputError as e:
        error = f"{getattr(e, 'category', None) or 'unusable'}: {e}"
    except Exception as e:  # the API or the network: what was spent still counts, and a second run tries again
        error = f"error:{type(e).__name__}: {e}"
    usage = spend.usage()
    usd = usage_cost_usd(config.model, usage)
    record = {"id": row["id"], "config": config.key, "model": str(config.model), "parts": p.parts, "credits": p.credits,
              "delivered": result is not None, "error": error, "seconds": round(time.monotonic() - started),
              "calls": len(spend.calls), "stop_reasons": spend.stop_reason(), "usage": usage,
              "eur": round(usd * USD_TO_EUR, 4), "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if result:
        code = [f for f in result["files"] if f["name"].lower() != "readme.md"]
        report = result.get("verification") or {}
        record.update(files=len(code), bytes=sum(len(f["content"].encode()) for f in code),
                      stages={s["id"]: s["status"] for s in report.get("stages", [])},
                      findings=report.get("counts") or {}, corrected=bool(report.get("retried")))
        target = folder / str(row["id"]) / config.key
        for f in result["files"]:
            path = (target / f["name"]).resolve()
            if target.resolve() not in path.parents:     # a model picks these names
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f["content"], encoding="utf-8")
    return record


def api_error(record: dict) -> bool:
    """The API or the network failed, not the build."""
    return (record.get("error") or "").startswith("error:")


async def run(rows: "list[dict]", folder: Path, max_eur: float, parallel: int = 4, configs=CONFIGS, builder=build,
              say=print) -> "tuple[list[dict], Optional[str]]":
    """Every build not in the ledger yet, `parallel` at a time, under the hard
    stop. (the whole ledger, why it stopped early or None)."""
    folder.mkdir(parents=True, exist_ok=True)
    ledger_path = folder / "ledger.json"
    ledger = json.loads(ledger_path.read_text()) if ledger_path.exists() else []
    done = {(r["id"], r["config"]) for r in ledger if not api_error(r)}
    # Prompt by prompt, so a stopped run still compares the four on the same ones.
    todo = [(r, c, plan(r, c)) for r in rows for c in configs if (r["id"], c.key) not in done]
    running: "dict[asyncio.Task, float]" = {}
    stopped, failures = None, 0
    while todo or running:
        while todo and not stopped and len(running) < parallel:
            row, config, p = todo[0]
            worst = p.worst_usd * USD_TO_EUR
            spent = sum(r["eur"] for r in ledger)
            if spent + sum(running.values()) + worst > max_eur + 1e-9:
                if not running:
                    stopped = (f"€{spent:.2f} spent; the worst case of {name(row)} on {config.label} (€{worst:.2f}) would "
                               f"pass the limit of €{max_eur:.2f}")
                break
            todo.pop(0)
            running[asyncio.ensure_future(builder(row, config, p, folder))] = worst
        if not running:
            break
        finished, _ = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
        for task in finished:
            running.pop(task)
            record = task.result()
            ledger.append(record)
            ledger_path.write_text(json.dumps(ledger, indent=1), encoding="utf-8")
            failures = failures + 1 if api_error(record) else 0
            if failures >= 3 and not stopped:
                stopped = f"three API errors in a row, the last: {record['error'][:200]}"
            label = next(c.label for c in configs if c.key == record["config"])
            say(f"  #{record['id']} on {label}: " + ("delivered" if record["delivered"] else (record["error"] or "")[:120])
                + f" — €{record['eur']:.3f}, {record['seconds']} s")
    return ledger, stopped


# ── The report ───────────────────────────────────────────────────────────────

def clean(record: dict) -> bool:
    """Delivered, no check failed and nothing critical or high left in it."""
    counts = record.get("findings") or {}
    return bool(record.get("delivered")) and not (counts.get("critical") or counts.get("high")) \
        and all(status != "failed" for status in (record.get("stages") or {}).values())


def summarize(ledger: "list[dict]", config: Config) -> dict:
    mine = [r for r in ledger if r["config"] == config.key]
    runs = [r for r in mine if not api_error(r)]
    delivered = [r for r in runs if r["delivered"]]
    cost = sum(r["eur"] for r in mine)
    one_pass = [r for r in delivered if not r["parts"] and not r.get("corrected") and r["usage"].get("output_tokens")]
    output = sum(r["usage"]["output_tokens"] for r in one_pass)
    return {
        "runs": len(runs), "delivered": len(delivered), "clean": sum(map(clean, runs)),
        "corrected": sum(bool(r.get("corrected")) for r in delivered),
        "failures": Counter((r["error"] or "unknown").split(":")[0] for r in runs if not r["delivered"]),
        "findings": sum((r.get("findings") or {}).get(s, 0) for r in delivered for s in ("critical", "high")),
        "api_errors": len(mine) - len(runs), "eur": cost, "avg": cost / len(runs) if runs else None,
        "worst": max((r["eur"] for r in runs), default=None),
        "per_delivered": cost / len(delivered) if delivered else None,
        "per_credit": cost / sum(r["credits"] for r in delivered) if delivered else None,
        "seconds": sum(r["seconds"] for r in runs) / len(runs) if runs else None,
        "code_share": sum(r["bytes"] for r in one_pass) / BYTES_PER_TOKEN / output if output else None,
    }


def render(rows: "list[dict]", ledger: "list[dict]", stopped: Optional[str], configs=CONFIGS) -> str:
    ids = {r["id"] for r in rows}
    ledger = [r for r in ledger if r["id"] in ids]
    eur = lambda v: "—" if v is None else f"€{v:.3f}"  # noqa: E731
    out = ["# The same prompts on four configurations", "",
           f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC, benchmarks/tier_comparison.py. {len(rows)} real prompts, "
           f"each built as the site builds it. €{sum(r['eur'] for r in ledger):.2f} spent.", ""]
    if stopped:
        out += [f"**Not finished:** {stopped}.", ""]
    out += ["| | " + " | ".join(c.label for c in configs) + " |", "|---|" + "---|" * len(configs)]
    s = [summarize(ledger, c) for c in configs]
    for label, cell in (
            ("Model", None),
            ("Builds", lambda x: x["runs"]),
            ("Delivered", lambda x: x["delivered"]),
            ("Failed (not charged)", lambda x: ", ".join(f"{n} {k}" for k, n in x["failures"].most_common()) or "0"),
            ("Every check passed", lambda x: x["clean"]),
            ("Took the correction", lambda x: x["corrected"]),
            ("Critical or high findings left", lambda x: x["findings"]),
            ("API errors (not counted as builds)", lambda x: x["api_errors"]),
            ("Cost, all of them", lambda x: eur(x["eur"])),
            ("Average a build", lambda x: eur(x["avg"])),
            ("Dearest build", lambda x: eur(x["worst"])),
            ("Cost for each delivered", lambda x: eur(x["per_delivered"])),
            (f"Cost for each credit charged (floor €{COST_FLOOR_PER_CREDIT:.2f})", lambda x: eur(x["per_credit"])),
            ("Average time", lambda x: "—" if x["seconds"] is None else f"{x['seconds'] / 60:.1f} min"),
            ("Code in its output (build_size.CODE_OF_OUTPUT)",
             lambda x: "—" if x["code_share"] is None else f"{x['code_share']:.2f}")):
        cells = [str(c.model) for c in configs] if cell is None else [str(cell(x)) for x in s]
        out.append(f"| {label} | " + " | ".join(cells) + " |")
    out += ["", "| Prompt | " + " | ".join(c.label for c in configs) + " |", "|---|" + "---|" * len(configs)]
    for row in rows:
        cells = []
        for c in configs:
            r = next((r for r in reversed(ledger) if (r["id"], r["config"]) == (row["id"], c.key)), None)
            if r is None:
                cells.append("not run")
                continue
            counts = r.get("findings") or {}
            left = (counts.get("critical") or 0) + (counts.get("high") or 0)
            what = ("passed" if clean(r) else f"delivered, {left} findings" if r["delivered"]
                    else f"FAILED: {(r['error'] or '').split(':')[0]}" if not api_error(r) else "API error")
            cells.append(f"{what}, €{r['eur']:.2f}" + (" (in parts)" if r["parts"] else ""))
        out.append(f"| {name(row)} | " + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"


async def preflight(configs=CONFIGS) -> "list[str]":
    """What the key cannot use, by a free token count on each model."""
    client, problems = ai_generator._get_anthropic_client(), []
    for c in configs:
        try:
            await client.messages.count_tokens(model=str(c.model), messages=[{"role": "user", "content": "hello"}])
        except Exception as e:
            problems.append(f"{c.model}: {type(e).__name__}: {str(e)[:200]}")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("builds", nargs="?", help="builds.jsonl from backend/tools/failed_generations_export.py")
    ap.add_argument("--benchmark-tasks", action="store_true", help="hard tasks of tasks.jsonl instead of real prompts")
    ap.add_argument("--ids", type=int, nargs="*", default=list(NAMED), help="generation ids that must be among them")
    ap.add_argument("--count", type=int, default=10)
    ap.add_argument("--out", help="the results' folder (default: tier-comparison beside builds.jsonl)")
    ap.add_argument("--run", action="store_true", help="call the models: spends real money, up to --max-eur")
    ap.add_argument("--max-eur", type=float, help="the hard stop, in euros; needed with --run")
    ap.add_argument("--parallel", type=int, default=4)
    args = ap.parse_args(argv)
    if bool(args.builds) == args.benchmark_tasks:
        ap.error("give builds.jsonl, or --benchmark-tasks")
    if args.run and not args.max_eur:
        ap.error("--run needs --max-eur")
    if args.benchmark_tasks:
        rows, notes = benchmark_rows(args.count), []
        folder = Path(args.out or Path.home() / "Desktop" / "rpforge-tier-comparison").expanduser().resolve()
    else:
        path = Path(args.builds).expanduser().resolve()
        with open(path, encoding="utf-8") as fh:
            every = {r["id"]: r for r in map(json.loads, filter(str.strip, fh))}
        rows, notes = pick(every, tuple(args.ids), args.count)
        folder = Path(args.out).expanduser().resolve() if args.out else path.parent / "tier-comparison"
    text, _, _ = estimate(rows)
    print("\n".join([text, "", *(f"Note: {n}." for n in notes)]))
    if not args.run:
        return 0
    if inside_a_repository(str(folder)):
        sys.exit(f"Refusing: {folder} is inside a git repository, and what is built from users' words stays out of one.")
    from dotenv import load_dotenv
    load_dotenv(ROOT / "backend" / ".env")
    if not os.getenv("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set.")

    async def go():
        problems = await preflight()
        if problems:
            sys.exit("Nothing was run. This key cannot use:\n  " + "\n  ".join(problems))
        return await run(rows, folder, args.max_eur, args.parallel)

    ledger, stopped = asyncio.run(go())
    report = render(rows, ledger, stopped)
    (folder / "REPORT.md").write_text(report, encoding="utf-8")
    print("\n" + report + f"\n{folder / 'REPORT.md'}")
    return 1 if stopped else 0


if __name__ == "__main__":
    raise SystemExit(main())
