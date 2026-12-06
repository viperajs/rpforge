"""The credits v2 balance conversion — a dry run by default.

At the switch every balance is multiplied by the credits one Standard build
costs at the new rate (pricing.v2_standard_build_credits): 1 old credit bought
one Standard build, and after the conversion the same balance still buys at
least as many, so nobody loses value. The server makes the conversion by
itself at the first request after the window opens (credits_v2.ensure); this
tool shows what it will do beforehand, and can make it by hand.

Run from backend/ with the production DATABASE_URL for this one command only —
never put it in backend/.env:

    DATABASE_URL='<External Database URL>' .venv/bin/python tools/migrate_credits_v2.py \
        --out ../docs/pricing/credits-v2-migration-dry-run.md

  (no flag)   DRY RUN: reads, prints the report, writes nothing to the database
  --out FILE  also write the report there (counts and sums only — no emails)
  --accounts N  list the N largest balances by account id (default 10)
  --apply     make the conversion now. Refused unless CREDITS_V2_ENABLED is on,
              the start has passed and the cost basis is the measured one —
              the same rule the server follows. Safe to run twice: the
              conversion's first statement inserts the one credits_v2_state
              row, so a second run (or the server getting there first) changes
              nothing and says when it was made.
  --status    only say whether the conversion was made, and print its report

The report it prints after --apply is the one stored with the conversion
(credits_v2_state.report); every converted account also has a credit_ledger
row (reason credits_v2_migration) saying what each bucket was and became.
"""
import argparse
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

import credits_v2  # noqa: E402
import pricing  # noqa: E402
from models import CreditsV2State, SessionLocal, create_tables, engine  # noqa: E402

_BUCKET_NAMES = {"credits": "Pack credits (never expire)", "trial_credits": "Trial credits",
                 "sub_credits": "Plan credits, this month", "sub_carry_credits": "Plan credits, carried over"}


def render(report: dict, title: str, notes: "list[str]") -> str:
    by = report["factor"]
    out = [f"# {title}", ""] + notes + ["",
           f"- Conversion factor: **1 old credit → {by} credits** (the price of one Standard build at the new rate: "
           f"cost_p90 €{pricing.v2_cost_p90_eur('build:standard'):.4f} at CREDIT_VALUE_EUR "
           f"€{pricing.CREDIT_VALUE_EUR:g}, TARGET_MARGIN {pricing.TARGET_MARGIN:g}).",
           f"- Accounts holding any credits: **{report['accounts']}**.",
           f"- Credits in all: **{report['credits_before']} → {report['credits_after']}**.", "",
           "| Bucket | Before | After |", "|---|--:|--:|"]
    for key, name in _BUCKET_NAMES.items():
        b = report["buckets"][key]
        out.append(f"| {name} | {b['before']} | {b['after']} |")
    out += ["",
            f"- Monthly plans from before the switch: {report['legacy_plans']} rows rescaled "
            f"({report['legacy_plans_live']} live) — credits a month × {by}, price unchanged, their own carry-over "
            f"rule until {pricing.CREDITS_V2_LEGACY_PLANS_UNTIL.astimezone(pricing.SOFIA):%d %B %Y %H:%M} Sofia.",
            f"- Holds open at that moment: {report['open_holds']['count']} ({report['open_holds']['credits']} old "
            "credits). They are not touched: a run that fails gives its hold back × the factor, a run that "
            "delivers keeps it (credit_holds.unit).",
            f"- Checkouts opened in old credits and not yet paid: {report['open_checkouts']}. Paid after the switch, "
            "each grants its credits × the factor.", ""]
    if report.get("largest"):
        out += ["## Largest balances (by account id)", "",
                "| Account | Pack | Trial | Plan | Carried |", "|---|--:|--:|--:|--:|"]
        cell = lambda pair: f"{pair[0]} → {pair[1]}" if pair[0] else "–"
        for row in report["largest"]:
            out.append(f"| #{row['user_id']} | {cell(row['credits'])} | {cell(row['trial_credits'])} | "
                       f"{cell(row['sub_credits'])} | {cell(row['sub_carry_credits'])} |")
        out.append("")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", help="write the report here too")
    ap.add_argument("--accounts", type=int, default=10, help="how many of the largest balances to list")
    ap.add_argument("--apply", action="store_true", help="make the conversion (see the rules above)")
    ap.add_argument("--status", action="store_true", help="say whether it was made")
    args = ap.parse_args()

    create_tables()     # additive: the credits_v2_state table and the unit columns, only if absent
    db = SessionLocal()
    try:
        done = db.query(CreditsV2State).filter(CreditsV2State.id == 1).first()
        database = engine.dialect.name
        if args.status or done is not None:
            if done is None:
                print("Not converted: this database is still on the old credits.")
                return
            stored = json.loads(done.report) if done.report else {}
            print(f"Already converted on {done.migrated_at.isoformat()} UTC — 1 old credit became {done.factor}. "
                  "Nothing to do.", file=sys.stderr)
            if stored:
                text_out = render(stored, "Credits v2 migration — the conversion that was made",
                                  [f"Made {done.migrated_at.isoformat()} UTC, database: {database}."])
                print(text_out)
            return
        ok, why = credits_v2.ready()
        if args.apply:
            if not pricing.credits_v2_window_open():
                sys.exit("Refused: CREDITS_V2_ENABLED is off or the start "
                         f"({pricing.CREDITS_V2_STARTS_AT.isoformat()}) has not passed. Nothing was changed.")
            if not ok:
                sys.exit(f"Refused: {why}. Nothing was changed.")
            report = credits_v2.migrate(db)
            if report.get("already"):
                print(f"Already converted on {report['migrated_at']} UTC (factor {report['factor']}). Nothing to do.")
                return
            title, notes = "Credits v2 migration — APPLIED", [
                f"Made {report['migrated_at']} UTC, database: {database}. Servers pick it up at their next request."]
        else:
            report = credits_v2.plan(db, accounts=args.accounts)
            title = "Credits v2 migration — DRY RUN (nothing was written)"
            notes = [f"Read {datetime.utcnow().replace(microsecond=0).isoformat()} UTC, database: {database}."]
            if database == "sqlite":
                notes.append("**This is a development database, not production.**")
            if not ok:
                notes.append(f"**The server would not switch yet: {why}.** The factor below comes from the figures "
                             "on file and changes if they do.")
        text_out = render(report, title, notes)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(text_out + "\n")
            print(f"wrote {args.out}", file=sys.stderr)
        print(text_out)
    finally:
        db.close()


if __name__ == "__main__":
    main()
