"""What each paid action really cost in the last 30 days — the cost basis of credits v2. READ-ONLY.

Reads the generations of the window (the same recorded token usage GET
/admin/costs prices, model_tiers.usage_cost_usd, at USD_TO_EUR) and prints,
per action: runs, delivered, failure rate, the average, p50, p90 and largest
cost of a delivered run, what the failed runs cost, and the credits the action
would cost at the configured CREDIT_VALUE_EUR / TARGET_MARGIN
(cost_basis_v2.py has the definitions). It prints ids' counts and euro sums —
no emails, prompts or code.

Run from backend/ with the production DATABASE_URL for this one command only —
never put it in backend/.env:

    DATABASE_URL='<External Database URL>' .venv/bin/python tools/credits_v2_basis.py \
        --out ../docs/pricing/credits-v2-cost-basis.md --write

  --out FILE   write the report there (default: print it)
  --write      also write backend/data/credits_v2_basis.json — the figures
               pricing.py prices from — marked `measured` (the production
               report was applied). Refused on SQLite: a development database
               is not the cost basis. Commit the file; prices change with it.
  --days N     the window (default 30)
  --model-only no database: the modelled figures alone, marked provisional
               (what this branch ships until the production report is in;
               with --write it rewrites the basis file as provisional)
  --sample     with a development database: print the report as a smoke
               sample, clearly labelled, and never write the basis
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from sqlalchemy import text  # noqa: E402

import cost_basis_v2 as cb  # noqa: E402
import pricing  # noqa: E402
from admin_metrics import USD_TO_EUR  # noqa: E402

BASIS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "data", "credits_v2_basis.json")
_KEEP = ("conversation_id", "parts", "chars", "code_bytes")


def as_dict(raw):
    try:
        value = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def load_runs(conn, since, until):
    """The window's generations that recorded a model, as cost_basis_v2.Run —
    input_params reduced to the four keys the basis reads."""
    rows = conn.execute(text(
        "SELECT g.id, g.user_id, g.type, g.model, g.token_usage, g.credits_charged, "
        "       (g.output IS NULL) AS failed, g.image_count, g.input_params, g.created_at "
        "FROM generations g WHERE g.model IS NOT NULL AND g.created_at >= :since AND g.created_at < :until "
        "ORDER BY g.id"), {"since": since, "until": until})
    runs = []
    for r in rows:
        params = as_dict(r.input_params)
        kept = {k: params[k] for k in _KEEP if k in params}
        if r.type == "convert" and "chars" not in kept and isinstance(params.get("code"), str):
            kept["chars"] = len(params["code"])     # the paste endpoint stores the request itself
        runs.append(cb.Run(id=r.id, type=r.type, model=r.model, usage=as_dict(r.token_usage) or None,
                           credits_charged=r.credits_charged or 0, failed=bool(r.failed),
                           image_count=r.image_count or 0, params=kept, created_at=str(r.created_at),
                           user_id=r.user_id))
    return runs


def eur(v, places=3):
    return "–" if v is None else f"€{v:.{places}f}"


def pct(v):
    return "–" if v is None else f"{v * 100:.0f}%"


action_label = cb.action_label


def basis_payload(actions, measured, source, window=None, runs=None):
    return {
        "measured": measured,
        "source": source,
        "generated_at": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        "window": window,
        "usd_to_eur": USD_TO_EUR,
        "min_sample": cb.MIN_SAMPLE,
        # Added to a metered run's real cost before it becomes credits.
        "metered_load": cb.metered_load(runs),
        "actions": actions,
    }


def render(measured, actions, title, notes, days=None, counts=None, load=None):
    out = [f"# {title}", ""]
    out += notes + [""]
    out += [f"- Credit value `CREDIT_VALUE_EUR` = €{pricing.CREDIT_VALUE_EUR:g}, target margin `TARGET_MARGIN` = "
            f"{pricing.TARGET_MARGIN:g}: one credit pays for €{pricing.credit_cost_eur():.4f} of API cost.",
            "- Credits per action = ceil(cost_p90 / CREDIT_VALUE_EUR / (1 − TARGET_MARGIN)).",
            f"- USD → EUR at {USD_TO_EUR} (`USD_TO_EUR`). Costs are every Claude call's recorded tokens at the "
            "model's list prices — the figure Admin → Costs shows.",
            f"- An action needs {cb.MIN_SAMPLE} delivered runs in the window for its measured p90 to be used; "
            "below that the modelled figure is (see `backend/cost_basis_v2.py` `ASSUMPTIONS`).", ""]
    if measured is not None:
        out += ["## By action group", "",
                "| Action | Runs | Delivered | Failure rate | Avg cost (delivered) | Failed runs' cost | Total API cost |",
                "|---|--:|--:|--:|--:|--:|--:|"]
        for g in cb.groups(measured):
            out.append(f"| {g['label']} | {g['runs']} | {g['delivered']} | {pct(g['failure_rate'])} | "
                       f"{eur(g['avg_eur'])} | {eur(g['failed_cost_eur'], 2)} | {eur(g['total_cost_eur'], 2)} |")
        if counts:
            out += ["", f"{counts['rows']} generations with a recorded model in the window"
                        f"{' (' + str(counts['admin']) + ' by admin accounts, included)' if counts.get('admin') else ''}; "
                        f"{counts['unpriced']} of another kind (the old Prompt Builder) are not an action."]
        out += ["", "## Per priced action — measured", "",
                "A delivered run's cost includes the free plan calls that led to it. `p90 + failed` adds the "
                "action's failed runs, spread over its delivered ones.", "",
                "| Action | Delivered | Failed | Failure rate | Avg | p50 | p90 | Max | Failed load | p90 + failed |",
                "|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]
        keys = [k for k in cb.action_keys() if k in measured] + sorted(k for k in measured if k not in cb.action_keys())
        for key in keys:
            m = measured[key]
            out.append(f"| {action_label(key)} | {m['delivered']} | {m['failed']} | {pct(m['failure_rate'])} | "
                       f"{eur(m['avg_eur'])} | {eur(m['p50_eur'])} | {eur(m['p90_eur'])} | {eur(m['max_eur'])} | "
                       f"{eur(m['failed_load_eur'])} | {eur(m['cost_p90_eur'])} |")
        if not keys:
            out.append("| (no generation in the window) | | | | | | | | | |")
        out.append("")
    out += ["## The basis: cost_p90 and credits per action", "",
            "| Action | Delivered runs | Measured p90 + failed | Modelled | Basis cost_p90 | From | Credits |",
            "|---|--:|--:|--:|--:|---|--:|"]
    for key, row in actions.items():
        out.append(f"| {action_label(key)} | {row['n']} | {eur(row['measured_p90_eur'])} | {eur(row['modelled_eur'])} | "
                   f"**{eur(row['cost_p90_eur'])}** | {row['source']} | **{pricing.credits_for_cost(row['cost_p90_eur'])}** |")
    measured_rows = sum(1 for r in actions.values() if r["source"] == "measured")
    out += ["", f"{measured_rows} of {len(actions)} actions are priced from measured runs; the rest from the model.",
            "A fix, a conversion and a build in parts are QUOTES: the run is charged what it really cost"
            + (f" plus {load * 100:.0f}% for the runs that fail and are charged nothing" if load is not None else "")
            + ", never more than the quote.",
            "A size bracket is never priced below a smaller one, nor a screenshot build below its tier's build.", ""]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", help="write the report here (default: print it)")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--write", action="store_true", help="write data/credits_v2_basis.json (production only)")
    ap.add_argument("--model-only", action="store_true", help="no database: the modelled, provisional basis")
    ap.add_argument("--sample", action="store_true", help="a development database, as a labelled sample")
    ap.add_argument("--json", action="store_true", help="print the basis JSON instead of the report")
    args = ap.parse_args()

    if args.model_only:
        actions = cb.build_basis(None, USD_TO_EUR)
        payload = basis_payload(actions, False, "modelled (provisional) — no production data")
        report = render(None, actions, "Credits v2 cost basis — PROVISIONAL (modelled)", [
            "**No production data is in this file.** Every figure is the modelled cost of a p90 run "
            "(`backend/cost_basis_v2.py`). Run `backend/tools/credits_v2_basis.py` on production to replace it; "
            "the server will not switch to credits v2 on a provisional basis."], load=payload["metered_load"])
    else:
        from models import engine  # reads DATABASE_URL
        dialect = engine.dialect.name
        if dialect == "sqlite" and not args.sample:
            sys.exit("This is a SQLite (development) database, not the cost basis. Run it with the production "
                     "DATABASE_URL, or pass --sample for a labelled smoke sample.")
        if args.write and (dialect == "sqlite" or args.sample):
            sys.exit("--write is for the production database only.")
        until = datetime.utcnow()
        since = until - timedelta(days=args.days)
        conn = engine.connect()
        if dialect == "postgresql":
            conn = conn.execution_options(postgresql_readonly=True)
        try:
            runs = load_runs(conn, since, until)
            admins = {r[0] for r in conn.execute(text("SELECT id FROM users WHERE is_admin"))}
        finally:
            conn.close()
        measured = cb.measure(runs, USD_TO_EUR)
        actions = cb.build_basis(measured, USD_TO_EUR)
        window = {"days": args.days, "since": since.replace(microsecond=0).isoformat() + "Z",
                  "until": until.replace(microsecond=0).isoformat() + "Z"}
        counts = {"rows": len(runs), "admin": sum(1 for r in runs if r.user_id in admins),
                  "unpriced": sum(1 for r in runs if cb.action_of(r) is None)}
        production = not args.sample
        payload = basis_payload(actions, production,
                                f"production, last {args.days} days to {window['until'][:10]}" if production
                                else "development sample — not a cost basis", window, measured)
        title = (f"Credits v2 cost basis — production, last {args.days} days" if production
                 else "Credits v2 cost basis — DEVELOPMENT SAMPLE (not production)")
        notes = [f"Window: {window['since']} to {window['until']} (UTC), database: {dialect}."]
        if not production:
            notes.append("**This is a development database: test runs, not customers. It shows the report's shape "
                         "only and is never written to the basis.**")
        report = render(measured, actions, title, notes, args.days, counts, payload["metered_load"])

    if args.write:
        with open(BASIS_PATH, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
            f.write("\n")
        print(f"wrote {os.path.relpath(BASIS_PATH)} (measured: {payload['measured']})", file=sys.stderr)
    text_out = json.dumps(payload, indent=2) if args.json else report
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text_out + ("\n" if not text_out.endswith("\n") else ""))
        print(f"wrote {args.out}", file=sys.stderr)
    else:
        print(text_out)


if __name__ == "__main__":
    main()
