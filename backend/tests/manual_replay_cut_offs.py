"""Replay builds that were cut off, the way the site builds them now, against the
real Anthropic API. NOT part of the automated suite (the name doesn't match
tests/test_*.py): it spends real money, under a hard stop.

The builds come from the builds.jsonl that tools/failed_generations_export.py
writes — a folder outside the repo, because it holds users' own words. For each
build of --ids:

  1. what the size gate says of it today (build_size.check_turn on the words
     the gate measured);
  2. the build itself, as its user would get it now: in parts at the offer's
     price when the gate stops it. When the gate passes it, it would run once
     as one generation and — if cut off again — come back with the offer made
     after a cut-off; that first run is not paid for a second time here: the
     build goes straight to that offer, and the report says the gate missed it;
  3. the outcome: delivered or not, every verification stage, the findings,
     files and bytes, calls, seconds, what it cost and what that is for each
     credit charged, against COST_FLOOR_PER_CREDIT.

Budget: --max-eur covers everything in the ledger (replay-ledger.json beside
builds.jsonl, so runs add up) plus --spent-eur for what was spent elsewhere. A
build is not started unless its worst case — its cost cap — still fits.

    cd backend && .venv/bin/python tests/manual_replay_cut_offs.py \\
        ~/Desktop/rpforge-failed-generations/builds.jsonl --ids 245 240 202 194 173 --dry-run

--dry-run prints the verdicts, the prices and the worst cases and calls no
model. The delivered files and REPORT.md land in <that folder>/replay/. An
update cannot be replayed (the export never holds a resource's code), and a
build sent with screenshots is replayed without them.
"""
import argparse
import asyncio
import json
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

import build_parts  # noqa: E402
import build_size  # noqa: E402
from admin_metrics import USD_TO_EUR  # noqa: E402
from model_tiers import (  # noqa: E402
    COST_FLOOR_PER_CREDIT, TIERS, build_cost_cap_usd, resolve_tier, tier_credits, usage_cost_usd,
)

LEDGER = "replay-ledger.json"


def inside_a_repository(path: str) -> bool:
    current = os.path.realpath(path)
    while True:
        if os.path.exists(os.path.join(current, ".git")):
            return True
        parent = os.path.dirname(current)
        if parent == current:
            return False
        current = parent


def plan(row: dict, tier: str) -> dict:
    """How one build is replayed on `tier`, and the most it can cost. No model call."""
    tier = resolve_tier(tier)
    if row.get("edit"):
        return {"skip": "an update: the export does not hold the resource it changed"}
    spec = (row.get("spec") or "").strip()
    if not spec:
        return {"skip": "no spec on record"}
    words = row.get("words")
    size = build_size.check_turn(words, tier) if words else None
    stopped = size is not None and not size.fits
    # Passed, or not measured (a revised or edited plan): what it is offered
    # after the cut-off it would meet.
    cut = None if stopped else build_size.CutOff(0, datetime(2026, 11, 30), tier, spec,
                                                build_size.requirement_units(spec), bool(words))
    offer = build_size.split_offer(size, tier, USD_TO_EUR, cut_off=cut)
    credits = offer.parts_credits
    return {
        "measured": size is not None, "stopped": stopped,
        "units": size.units if size else None, "needed": size.needed if size else None,
        "room": build_size.code_budget(tier),
        "asked": "".join(letter for letter, on in zip("UDS", size.features) if on) if size else "",
        "credits": credits, "lines": build_parts.lines_for(offer.parts_tokens),
        "worst_eur": round(build_cost_cap_usd(tier, USD_TO_EUR, credits) * USD_TO_EUR, 4),
        "one_generation_credits": tier_credits(tier),
        "notes": ([f"sent with {row['images']} screenshot(s): replayed without them"] if row.get("images") else []),
    }


def affordable(spent_eur: float, worst_eur: float, max_eur: float) -> bool:
    """Whether a build whose worst case is `worst_eur` may start."""
    return spent_eur + worst_eur <= max_eur + 1e-9


def spent(ledger: "list[dict]") -> float:
    return sum(r.get("eur") or 0 for r in ledger)


async def build(row: dict, tier: str, credits: int, out_dir: str) -> dict:
    import ai_generator
    model = TIERS[tier]["model"]
    spend = ai_generator.track_spend()
    started, result, error, files_seen = time.time(), None, None, 0
    try:
        async for kind, payload in ai_generator.stream_build_in_parts(
                row["spec"], row.get("framework") or "QBCore", model=model, credits=credits):
            if kind == "file_start":
                files_seen += 1
                print(f"    [{time.time() - started:4.0f}s] {payload['name']}", flush=True)
            elif kind == "done":
                result = payload
    except ai_generator.UnusableOutputError as e:
        error = f"{getattr(e, 'category', None) or 'unusable'}: {e}"
    except Exception as e:  # a network or API error: recorded, and what was spent still counts
        error = f"error:{type(e).__name__}: {e}"
    usage = spend.usage()
    usd = usage_cost_usd(model, usage)
    record = {"id": row["id"], "tier": tier, "credits": credits, "delivered": result is not None, "error": error,
              "seconds": round(time.time() - started), "calls": len(spend.calls), "stop_reasons": spend.stop_reason(),
              "usage": usage, "usd": round(usd, 4), "eur": round(usd * USD_TO_EUR, 4),
              "eur_per_credit": round(usd * USD_TO_EUR / credits, 4), "at": datetime.utcnow().isoformat()}
    if result:
        code = [f for f in result["files"] if f["name"].lower() != "readme.md"]
        report = result.get("verification") or {}
        record.update(files=len(code), bytes=sum(len(f["content"].encode()) for f in code),
                      stages={s["id"]: s["status"] for s in report.get("stages", [])},
                      findings=report.get("counts"), corrected=bool(report.get("retried")),
                      left_out=result.get("left_out") or "")
        folder = os.path.join(out_dir, str(row["id"]))
        for f in result["files"]:
            path = os.path.join(folder, f["name"])
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(f["content"])
    return record


def passed(record: dict) -> bool:
    """Delivered, and no stage failed (a stage that could not run is 'skipped')."""
    return bool(record.get("delivered")) and all(v != "failed" for v in (record.get("stages") or {}).values())


def render(plans: dict, records: "list[dict]", max_eur: float, total: float) -> str:
    lines = ["# Replay of cut-off builds", "",
             f"Generated {datetime.utcnow():%Y-%m-%d %H:%M} UTC by backend/tests/manual_replay_cut_offs.py. "
             f"Spent so far €{total:.2f} of €{max_eur:.2f}.", "",
             "| build | gate today | built as | delivered | checks | files | calls | time | cost | a credit |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in records:
        p = plans[r["id"]]
        gate = ("stopped" if p["stopped"] else "PASSED (missed)" if p["measured"] else "not measured")
        gate += f" — {p['units']} things {p['asked'] or '-'}, {p['needed']:,} of {p['room']:,}" if p["measured"] else ""
        checks = ", ".join(f"{k} {v}" for k, v in (r.get("stages") or {}).items()) or (r.get("error") or "")[:80]
        lines.append(f"| #{r['id']} | {gate} | in parts, {r['credits']} credits | {'yes' if r['delivered'] else 'NO'} | "
                     f"{checks} | {r.get('files', '')} ({r.get('bytes', 0):,} B) | {r['calls']} | {r['seconds']} s | "
                     f"€{r['eur']:.3f} | €{r['eur_per_credit']:.3f} |")
    over = [r for r in records if r["eur_per_credit"] > COST_FLOOR_PER_CREDIT]
    lines += ["", f"Delivered with every check passed: {sum(passed(r) for r in records)} of {len(records)}. "
                  f"Over €{COST_FLOOR_PER_CREDIT:.2f} a credit: {len(over)}."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("builds", help="builds.jsonl from tools/failed_generations_export.py")
    parser.add_argument("--ids", type=int, nargs="+", required=True)
    parser.add_argument("--tier", default="standard", choices=sorted(TIERS))
    parser.add_argument("--max-eur", type=float, default=5.0)
    parser.add_argument("--spent-eur", type=float, default=0.0, help="already spent outside the ledger")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    path = os.path.realpath(os.path.expanduser(args.builds))
    folder = os.path.dirname(path)
    if inside_a_repository(folder):
        sys.exit("refusing: the export (users' own words) and what is built from it stay outside any repository")
    with open(path, encoding="utf-8") as fh:
        rows = {r["id"]: r for r in map(json.loads, filter(str.strip, fh))}
    missing = [i for i in args.ids if i not in rows]
    if missing:
        sys.exit(f"not in {path}: {missing} (the export covers chat builds since its --since)")
    ledger_path = os.path.join(folder, LEDGER)
    ledger = json.load(open(ledger_path)) if os.path.exists(ledger_path) else []
    plans = {i: plan(rows[i], args.tier) for i in args.ids}
    total = args.spent_eur + spent(ledger)
    print(f"{TIERS[args.tier]['label']}; spent so far €{total:.2f} of €{args.max_eur:.2f}")
    for i, p in plans.items():
        if "skip" in p:
            print(f"  #{i}: skipped — {p['skip']}")
            continue
        gate = (f"{p['units']} thing{'s' if p['units'] != 1 else ''} {p['asked'] or '-'}: "
                f"{p['needed']:,} of {p['room']:,} — "
                + ("STOPPED" if p["stopped"] else "PASSED: it would be cut off once more before the offer")
                ) if p["measured"] else "not measured (a revised or edited plan)"
        print(f"  #{i}: {gate}; in parts for {p['credits']} credits (about {p['lines']:,} lines), "
              f"worst case €{p['worst_eur']:.2f}" + "".join(f"; {n}" for n in p["notes"]))
    worst = sum(p["worst_eur"] for p in plans.values() if "skip" not in p)
    print(f"worst case for all of them: €{worst:.2f}")
    if args.dry_run:
        return
    if not os.getenv("ANTHROPIC_API_KEY"):
        try:
            from dotenv import load_dotenv
            load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, ".env"))
        except ImportError:
            pass
    if not os.getenv("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set")
    records = []
    for i in args.ids:
        p = plans[i]
        if "skip" in p:
            continue
        total = args.spent_eur + spent(ledger)
        if not affordable(total, p["worst_eur"], args.max_eur):
            print(f"STOP before #{i}: €{total:.2f} spent, its worst case €{p['worst_eur']:.2f} would pass "
                  f"€{args.max_eur:.2f}")
            break
        print(f"#{i}: in parts for {p['credits']} credits …", flush=True)
        record = asyncio.run(build(rows[i], args.tier, p["credits"], os.path.join(folder, "replay")))
        ledger.append(record)
        with open(ledger_path, "w", encoding="utf-8") as fh:
            json.dump(ledger, fh, indent=1)
        records.append(record)
        print(f"    {'DELIVERED' if record['delivered'] else 'NOT DELIVERED: ' + (record['error'] or '')[:200]} — "
              f"€{record['eur']:.3f}, €{record['eur_per_credit']:.3f} a credit, {record['seconds']} s")
    total = args.spent_eur + spent(ledger)
    os.makedirs(os.path.join(folder, "replay"), exist_ok=True)
    report = render(plans, records, args.max_eur, total)
    with open(os.path.join(folder, "replay", "REPORT.md"), "w", encoding="utf-8") as fh:
        fh.write(report)
    print("\n" + report)
    sys.exit(0 if records and all(passed(r) for r in records) else 1)


if __name__ == "__main__":
    main()
