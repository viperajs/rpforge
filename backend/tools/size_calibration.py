"""The size estimate beside what every build really wrote. READ-ONLY, no database.

Reads the builds.jsonl that tools/failed_generations_export.py writes (a folder
outside the repo: it holds users' own words) and prints, for every first
build, what build_size.check_turn says of the words the size gate measured —
the things counted, the interface / database / scope it found, the estimate
and the tier's room — beside what happened: delivered (and how much code) or
cut off. Then, per tier, the two numbers a change to the estimate is judged
by:

  cut off, and stopped     builds the estimate would have sent to "in parts"
                           or "core first version" instead of a model
  delivered, and stopped   builds it would have stopped although they fit

and what a delivered build's code came to as a share of its output tokens
(build_size.CODE_OF_OUTPUT) and for each thing it asked for
(build_size.TOKENS_PER_UNIT).

Run from backend/ before changing a constant in build_size.py, and again
after:

    .venv/bin/python tools/size_calibration.py ~/Desktop/rpforge-failed-generations/builds.jsonl

A build of a revised or edited plan has no measured words (main._plan_words):
it is listed as "not measured" and counted on its own line.
"""
import argparse
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

import build_size  # noqa: E402
from model_tiers import RETIRED_TIERS, TIERS, resolve_tier  # noqa: E402

BYTES_PER_TOKEN = 3.2      # build_size measures code in tokens of this size
# A failed build with no stored reason (before 2026-10-28) that used nearly
# all of its tier's output budget was cut off there.
AT_BUDGET = 0.98


def code_bytes(row: dict) -> int:
    return sum(f.get("bytes") or 0 for f in row.get("files") or []
               if not (f.get("name") or "").lower().endswith("readme.md"))


def cut_off(row: dict) -> bool:
    if row.get("delivered"):
        return False
    if (row.get("failure") or "").startswith("truncated"):
        return True
    out = (row.get("usage") or {}).get("output_tokens") or 0
    tier = resolve_tier(row.get("tier"))
    # Until 2026-10-05 a tier's budget was half of today's, per call.
    return not row.get("failure") and any(out >= TIERS[tier]["max_tokens"] * share * AT_BUDGET for share in (1, 0.5))


def judge(row: dict) -> dict:
    """One build as the size gate sees it today."""
    tier = resolve_tier(row.get("tier"))
    words = row.get("words")
    check = build_size.check_turn(words, tier) if words else None
    asked = check.features if check else build_size.Features()
    return {
        "id": row.get("id"), "tier": tier, "gate": row.get("gate") or "?",
        "outcome": "delivered" if row.get("delivered") else "cut off" if cut_off(row) else "failed",
        "units": check.units if check else None,
        "asked": "".join(letter for letter, on in zip("UDS", asked) if on) or "-",
        "needed": check.needed if check else None, "room": build_size.code_budget(tier),
        "stopped": None if check is None else not check.fits,
        "output": (row.get("usage") or {}).get("output_tokens") or 0, "code": code_bytes(row),
        "retried": bool(row.get("retried")), "admin": bool(row.get("admin")),
    }


def report(rows: "list[dict]") -> "list[str]":
    builds = [judge(r) for r in rows if not r.get("edit") and r.get("tier") not in RETIRED_TIERS]
    out = [f"{len(builds)} first builds (updates and builds on a retired tier left out). U = interface, D = database, S = scope word; "
           f"code in tokens of {BYTES_PER_TOKEN} bytes.", ""]
    for tier in TIERS:
        mine = [b for b in builds if b["tier"] == tier]
        if not mine:
            continue
        out.append(f"== {TIERS[tier]['label']}: room {build_size.code_budget(tier):,} tokens of code "
                   f"({build_size.capacity_units(tier)} things with nothing else asked for)")
        out.append("   id      outcome    gate          things asked  estimate  verdict       output    code")
        for b in sorted(mine, key=lambda b: (b["needed"] is None, b["needed"] or 0, b["output"])):
            verdict = "not measured" if b["stopped"] is None else "STOPPED" if b["stopped"] else "passed"
            out.append("   #%-6s %-10s %-13s %6s %-5s %9s  %-12s %7d %7d%s" % (
                b["id"], b["outcome"], b["gate"], "" if b["units"] is None else b["units"], b["asked"],
                "" if b["needed"] is None else f"{b['needed']:,}", verdict, b["output"],
                int(b["code"] / BYTES_PER_TOKEN), " (retried)" if b["retried"] else ""))
        measured = [b for b in mine if b["stopped"] is not None]
        for outcome, label in (("cut off", "cut off, and stopped"), ("delivered", "delivered, and stopped")):
            of = [b for b in measured if b["outcome"] == outcome]
            out.append(f"   {label}: {sum(b['stopped'] for b in of)} of {len(of)}")
        unmeasured = [b for b in mine if b["stopped"] is None]
        if unmeasured:
            out.append(f"   not measured (a revised or edited plan): {len(unmeasured)}, "
                       f"{sum(b['outcome'] == 'cut off' for b in unmeasured)} of them cut off")
        whole = [b for b in mine if b["outcome"] == "delivered" and not b["retried"] and b["code"] and b["output"]]
        if whole:
            share = statistics.median(b["code"] / BYTES_PER_TOKEN / b["output"] for b in whole)
            out.append(f"   code as a share of output tokens, delivered without a retry: median {share:.2f} "
                       f"over {len(whole)} (CODE_OF_OUTPUT {build_size.CODE_OF_OUTPUT[tier]})")
        counted = [b for b in whole if b["units"]]
        if counted:
            each = statistics.median(
                max(0, b["code"] / BYTES_PER_TOKEN - build_size.BASE_TOKENS) / b["units"] for b in counted)
            out.append(f"   code for each thing asked for, past the frame: median {each:,.0f} tokens over "
                       f"{len(counted)} (TOKENS_PER_UNIT {build_size.TOKENS_PER_UNIT})")
        out.append("")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("builds", help="builds.jsonl from tools/failed_generations_export.py")
    args = parser.parse_args()
    with open(os.path.expanduser(args.builds), encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    print("\n".join(report(rows)))


if __name__ == "__main__":
    main()
