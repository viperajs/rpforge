"""Live check of GTA VI (SixM) builds against the real Anthropic API
(2026-12-25, docs/handoff/gta6-sixm.md). NOT part of the automated suite: the
name doesn't match tests/test_*.py, and it spends real money — about $0.10 to
$0.40 a build on Standard, never more than --max-usd in all.

Three builds, as the chat makes them for an admin with RPFORGE_GTA6=1 (the same
prompt, checks, one correction and cost cap): a coffee stand, a taxi job, a
garage. For each it prints every finding of every draft, whether the draft was
sent back, the tokens and the cost, and saves the files so they can be read or
run through SixM's offline test kit. No database and no credits are involved.

--max-usd is a hard stop: a build starts only when what is left pays for the
longest first answer it could get, and its continuations and its correction
only get what is still left after that.

Run:  cd backend && python3 tests/manual_verify_sixm.py [--tier standard] [--only taxi] [--max-usd 1]
"""
import argparse
import asyncio
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import admin_metrics  # noqa: E402
import ai_generator  # noqa: E402
import model_tiers  # noqa: E402
import platforms  # noqa: E402
import sixm_build  # noqa: E402

TASKS = {
    "coffee": "A coffee stand. Players walk up to it, press the interaction key and get a small page with coffee, tea "
              "and a donut. They pay with cash, and each item heals a little. A 30 second cooldown per character.",
    "taxi": "A taxi job. A player goes on duty at the taxi office, gets fares one after another, drives each passenger "
            "from one place to another and is paid by distance. The server checks both stops. Going off duty ends the "
            "shift.",
    "garage": "A public garage. Players store the vehicle they own at one of three garages and take it out again at "
              "the same or another one for a fee from the bank. A page lists their vehicles and where each one is.",
}
# Tokens are at least this many bytes of prompt: the input's upper estimate.
_BYTES_PER_TOKEN = 2.5


def first_call_usd(model: str, idea: str) -> float:
    """The most a build's first call can cost: its whole input written to the
    cache and every output token the tier allows."""
    prompt = "".join(platforms.system_blocks(platforms.GTA6, idea)) + sixm_build.build_prompt(idea)
    tokens = int(len(prompt.encode("utf-8")) / _BYTES_PER_TOKEN)
    return (model_tiers.call_input_usd(model, tokens)
            + model_tiers.model_max_tokens(model) * model_tiers.PRICING[model]["output"] / 1_000_000)


def print_draft(number: int, report: dict) -> None:
    findings = report["findings"]
    print(f"  draft {number}: {len(findings)} finding(s)")
    for f in findings:
        where = f["file"] + (f":{f['line']}" if f.get("line") else "")
        print(f"    {f['severity']}{' BLOCKING' if f.get('blocking') else ''}  {f['rule']}  {where}  {f['message']}")


async def build(name: str, idea: str, tier: str, left_usd: float) -> "tuple[bool, float]":
    """One build: (delivered, what it cost in USD)."""
    model = model_tiers.tier_model(tier)
    cap = min(left_usd, model_tiers.build_cost_cap_usd(tier, admin_metrics.USD_TO_EUR))
    drafts, check = [], sixm_build.report

    def recorded(files):
        drafts.append(check(files))
        return drafts[-1]
    print(f"\n{name} ({tier}, {model}, at most ${cap:.2f})")
    spend, result, failed = ai_generator.track_spend(), None, None
    sixm_build.report = recorded
    try:
        async for kind, payload in ai_generator.stream_generate_script(
                idea, sixm_build.FRAMEWORK, model=model, cap_usd=cap, platform=platforms.GTA6):
            if kind == "done":
                result = payload
    except Exception as e:  # noqa: BLE001 - a failed build is a result here, and it was paid for
        failed = f"{type(e).__name__}: {e}"
    finally:
        sixm_build.report = check
    for number, report in enumerate(drafts, start=1):
        print_draft(number, report)
    usage = spend.usage()
    cost = model_tiers.usage_cost_usd(model, usage)
    print(f"  correction: {'yes, sent back once' if len(drafts) > 1 else 'no second draft'}; "
          f"calls: {spend.attempts} ({spend.stop_reason()})")
    print("  tokens: " + ", ".join(f"{k.replace('_tokens', '')} {v}" for k, v in sorted(usage.items())))
    print(f"  cost: ${cost:.4f}")
    if result is None:
        print(f"  NOT DELIVERED (would not be charged): {failed}")
        return False, cost
    out = Path(tempfile.mkdtemp(prefix=f"rpforge-sixm-{name}-"))
    for f in result["files"]:
        path = (out / f["name"]).resolve()
        if out.resolve() not in path.parents:
            print(f"  not saved, outside the folder: {f['name']}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f["content"], encoding="utf-8")
    print(f"  DELIVERED: {', '.join(f['name'] for f in result['files'])}")
    print(f"  saved to {out}")
    return True, cost


async def run(names: "list[str]", tier: str, max_usd: float) -> bool:
    spent, delivered, stopped = 0.0, 0, False
    for name in names:
        needs = first_call_usd(model_tiers.tier_model(tier), TASKS[name])
        if spent + needs > max_usd:
            print(f"\n{name}: not started — its first answer could cost ${needs:.2f} and ${max_usd - spent:.2f} "
                  f"of ${max_usd:.2f} is left")
            stopped = True
            continue
        ok, cost = await build(name, TASKS[name], tier, max_usd - spent)
        spent += cost
        delivered += ok
    print(f"\n{delivered} of {len(names)} delivered, ${spent:.4f} spent"
          + (" (stopped by --max-usd)" if stopped else ""))
    return delivered == len(names)


def main() -> int:
    parser = argparse.ArgumentParser(description="Live GTA VI (SixM) builds. Spends real money.")
    parser.add_argument("--tier", default="standard", choices=list(model_tiers.TIERS))
    parser.add_argument("--only", choices=list(TASKS))
    parser.add_argument("--max-usd", type=float, default=1.0)
    args = parser.parse_args()
    return 0 if asyncio.run(run([args.only] if args.only else list(TASKS), args.tier, args.max_usd)) else 1


if __name__ == "__main__":
    sys.exit(main())
