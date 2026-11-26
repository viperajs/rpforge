"""Live check of the Handling Tuner against the real Anthropic API (2026-11-26).
NOT part of the automated suite: the name doesn't match tests/test_*.py, and
it spends real money (about $0.02 a tune on Standard; each run makes one).

It runs the real tuner (ai_generator.stream_tune_handling) on a fixture's
vehicle and passes when:

  - the API takes the request as it is sent (Standard's model, effort low and
    the JSON schema in output_config.format) and the answer is used as it came
    (no retry),
  - every change is a field of handling_meta.FIELDS inside its range, with a
    reason, and nothing the tuner never edits moved,
  - the tuned file is the fixture byte for byte but for those values,
  - the request's wishes show in the values (a drift tune on a rear-wheel-drive
    target sets fDriveBiasFront to 0; a top speed target moves the setting),
  - no reason or note names a speed without "approx." or claims a test,
  - the call cost less than model_tiers.HANDLING_COST_CAP_EUR.

It prints the diff table, which is what the page shows.

Run:  cd backend && python3 tests/manual_verify_handling_tuner.py [--preset drift] [--file pack.meta --name PACKCOUPE]
          [--top-speed 200] [--drivetrain rwd] [--note "..."] [--out tuned.meta]
"""
import argparse
import asyncio
import base64
import os
import re
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))
sys.path.insert(0, HERE)

import admin_metrics  # noqa: E402
import ai_generator  # noqa: E402
import handling_meta as hm  # noqa: E402
import handling_tune as ht  # noqa: E402
import model_tiers  # noqa: E402
from handling_files import changed_values, expected_changes, fixture  # noqa: E402

_SPEED_RE = re.compile(r"(.{0,14})\b\d{2,3}(?:\.\d+)?\s*(?:km/h|kmh|kph|mph)\b", re.I)


async def run(args) -> bool:
    before = fixture(args.file)
    doc = hm.read(before)
    [item] = hm.duplicates(doc, args.name)
    sliders = {key: value for key, value in (("acceleration", args.acceleration), ("grip", args.grip)) if value}
    request = ht.make_request(args.preset, sliders, args.drivetrain, args.note, args.top_speed, "kmh")
    print(ht.build_message(item, request), "\n")
    result = None
    async for kind, payload in ai_generator.stream_tune_handling(doc, item, request, file_name=args.file):
        if kind == "done":
            result = payload
    after = base64.b64decode(result["file_b64"])
    if args.out:
        Path(args.out).write_bytes(after)

    print(f"{result['title']}: {len(result['changes'])} values changed\n")
    print(f"| {'Value':28} | {'Before':>12} | {'After':>12} | Why")
    print(f"|{'-' * 30}|{'-' * 14}|{'-' * 14}|{'-' * 40}")
    for c in result["changes"]:
        print(f"| {c['field']:28} | {c['old']:>12} | {c['new']:>12} | {c['reason']}")
    for a in result["adjusted"]:
        print(f"  held: {a}")
    for d in result["dropped"]:
        print(f"  not used: {d}")
    for n in result["notes"]:
        print(f"  note: {n}")
    usage = result["usage"]
    usd = model_tiers.usage_cost_usd(result["model"], usage)
    eur = usd * admin_metrics.USD_TO_EUR
    print(f"\nusage {usage} → ${usd:.4f} (€{eur:.4f}); cap €{model_tiers.HANDLING_COST_CAP_EUR}")

    new = {c["field"]: float(c["new"]) for c in result["changes"]}
    words = [c["reason"] for c in result["changes"]] + result["notes"]
    checks = {
        "the answer was used as it came (no retry)": not result["retried"],
        "something changed, and not everything": 2 <= len(result["changes"]) <= 30,
        "every change is a field of the table, inside its range": all(
            c["field"] in hm.RANGES and hm.RANGES[c["field"]][0] <= float(c["new"]) <= hm.RANGES[c["field"]][1]
            for c in result["changes"]),
        "every change has a reason": all(c["reason"].strip() for c in result["changes"]),
        "the file is the fixture but for those values": changed_values(before, after) == expected_changes(
            before, item.name, {c["field"]: (c["old"], c["new"]) for c in result["changes"]}),
        "sliding grip is not above peak grip": new.get("fTractionCurveMin", item.values["fTractionCurveMin"].number)
        <= new.get("fTractionCurveMax", item.values["fTractionCurveMax"].number),
        "no speed without approx., no claim of a test": all(
            not ht.claims(w) and all(re.search(r"(approx\.?|about|around|roughly|~)\s*$", m.group(1), re.I)
                                     for m in _SPEED_RE.finditer(w)) for w in words),
        "it cost less than the per-request cap": eur < model_tiers.HANDLING_COST_CAP_EUR,
    }
    if args.drivetrain == "rwd":
        checks["rear-wheel drive, as the form said"] = new.get("fDriveBiasFront",
                                                               item.values["fDriveBiasFront"].number) == 0.0
    if args.drivetrain == "keep":
        checks["the drivetrain was kept"] = "fDriveBiasFront" not in new
    if args.top_speed:
        want = args.top_speed / hm.APPROX_KMH_PER_FLAT_VEL
        got = new.get("fInitialDriveMaxFlatVel", item.values["fInitialDriveMaxFlatVel"].number)
        checks[f"the top speed setting is near {want:.0f} (it is {got:g})"] = abs(got - want) <= 0.1 * want
    if args.preset == "drift":
        checks["a drift tune raises the steering lock or the handbrake"] = (
            new.get("fSteeringLock", 0) > item.values["fSteeringLock"].number
            or new.get("fHandBrakeForce", 0) > item.values["fHandBrakeForce"].number)
    for what, ok in checks.items():
        print(f"  {'PASS' if ok else 'FAIL'}  {what}")
    return all(checks.values())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--file", default="single.meta")
    parser.add_argument("--name", default="RPFSEDAN")
    parser.add_argument("--preset", default="sport", choices=list(ht.PRESETS))
    parser.add_argument("--drivetrain", default="keep", choices=list(ht.DRIVETRAINS))
    parser.add_argument("--top-speed", type=float, default=None, help="km/h")
    parser.add_argument("--acceleration", choices=ht.SLIDER_VALUES)
    parser.add_argument("--grip", choices=ht.SLIDER_VALUES)
    parser.add_argument("--note", default="")
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    if not os.getenv("ANTHROPIC_API_KEY"):
        from dotenv import load_dotenv
        load_dotenv()
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set: this check calls the live API.")
        return 2
    return 0 if asyncio.run(run(args)) else 1


if __name__ == "__main__":
    sys.exit(main())
