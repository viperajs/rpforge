"""What one charged credit really cost, per tier — the cost basis for the 2027 prices. READ-ONLY.

The same rows GET /admin/costs prices (every generation with a model, its
recorded token usage at model_tiers.PRICING, converted at USD_TO_EUR), limited
to the last --days days and measured by cost_basis.measure: per tier the
average cost per charged credit with failed runs and free plans paid for, the
p50 / p90 / max over its delivered runs, the failure rate and the sample
size; RPForge 2.0 also per generation; and what the free signup credit costs.

Prints ids, counts and euro sums — no emails, prompts or code.

Run from backend/ with the production DATABASE_URL for this one command only —
never put it in backend/.env:
    DATABASE_URL='<External Database URL>' .venv/bin/python tools/cost_basis_report.py --out ../docs/pricing/2027-cost-basis.md

Two measurements are printed: every account (what /admin/costs shows, admins'
own test runs included) and customers only (admin accounts left out). The JSON
block at the end carries both; pricing.PRICES_2027's four figures are filled
from one of them (cost_basis.figures_from_report; tools/render_prices_2027.py
--basis previews the prices they give), after the owner has read the report.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from sqlalchemy import text  # noqa: E402

import cost_basis  # noqa: E402
import pricing  # noqa: E402
from admin_metrics import GenFact, USD_TO_EUR  # noqa: E402
from model_tiers import PRICING, TIERS  # noqa: E402

PLAN_TYPE = "chat_plan"   # chat_store.PLAN_GENERATION_TYPE

# input_params is read only where the plan attribution needs it (a chat build
# and the free plans before it share a conversation_id): a fix's holds the
# whole resource.
GENERATIONS_SQL = """
SELECT g.id, g.created_at, g.user_id, g.type, g.model, g.token_usage, g.credits_charged,
       (g.output IS NULL) AS failed, g.image_count,
       CASE WHEN g.type IN ('script', 'chat_plan') THEN g.input_params END AS input_params
FROM generations g
WHERE g.model IS NOT NULL AND g.created_at >= :since AND g.created_at < :until
ORDER BY g.created_at, g.id
""".strip()
USERS_SQL = "SELECT id, is_admin, trial_granted_at FROM users"
PURCHASES_SQL = """
SELECT user_id, pack, credits_purchased, credits_granted, amount, amount_paid,
       COALESCE(purchased_at, granted_at, created_at) AS paid_at
FROM purchases WHERE payment_status = 'paid'
""".strip()
BONUSES_SQL = "SELECT user_id, created_at FROM credit_ledger WHERE reason = 'signup_bonus'"
GRANTS_SQL = ("SELECT DISTINCT target_user_id FROM admin_actions "
              "WHERE action IN ('add_credits', 'grant_trial') AND target_user_id IS NOT NULL")


def when(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.replace(tzinfo=None)
    return datetime.fromisoformat(str(v).replace("Z", "")).replace(tzinfo=None)


def as_dict(raw):
    try:
        value = json.loads(raw) if raw else {}
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def rows(conn, sql, **kw):
    try:
        return [dict(r._mapping) for r in conn.execute(text(sql), kw)]
    except Exception as e:  # a table or column an old database lacks
        conn.rollback()
        print("query failed:", str(e).splitlines()[0], file=sys.stderr)
        return []


def facts(conn, since, until):
    out = []
    for r in rows(conn, GENERATIONS_SQL, since=since, until=until):
        conversation_id = as_dict(r["input_params"]).get("conversation_id")
        out.append(GenFact(
            id=r["id"], created_at=when(r["created_at"]), user_id=r["user_id"], type=r["type"], model=r["model"],
            usage=as_dict(r["token_usage"]) or None, credits_charged=r["credits_charged"] or 0,
            failed=bool(r["failed"]), retried=False, framework=None,
            conversation_id=conversation_id if isinstance(conversation_id, int) else None,
            image_count=r["image_count"] or 0))
    return out


def collect(conn, now, days):
    """Everything one window's report needs, as plain data."""
    since = now - timedelta(days=days)
    gens = facts(conn, since, now)
    users = rows(conn, USERS_SQL)
    admins = {u["id"] for u in users if u["is_admin"]}
    purchases = rows(conn, PURCHASES_SQL)
    paid_users = {p["user_id"] for p in purchases}
    granted = {r["target_user_id"] for r in rows(conn, GRANTS_SQL)}
    free_users = {u["id"] for u in users
                  if not u["is_admin"] and u["id"] not in paid_users and u["id"] not in granted
                  and u["trial_granted_at"] is None}
    bonuses = [b for b in rows(conn, BONUSES_SQL) if (when(b["created_at"]) or datetime.min) >= since]
    in_window = [p for p in purchases if (when(p["paid_at"]) or datetime.min) >= since]
    sold = sum(p["credits_purchased"] or 0 for p in in_window)
    revenue_cents = sum((p["amount_paid"] if p["amount_paid"] is not None else p["amount"]) or 0 for p in in_window)
    all_cents = sum((p["amount_paid"] if p["amount_paid"] is not None else p["amount"]) or 0 for p in purchases)
    all_granted = sum(p["credits_granted"] or 0 for p in purchases)
    return {
        "days": days, "since": since, "until": now,
        "all": cost_basis.measure(gens, USD_TO_EUR, PLAN_TYPE),
        "customers": cost_basis.measure([g for g in gens if g.user_id not in admins], USD_TO_EUR, PLAN_TYPE),
        "admin_runs": sum(1 for g in gens if g.user_id in admins),
        "free": cost_basis.free_credit_cost(gens, free_users, len(bonuses), sold, USD_TO_EUR, PLAN_TYPE),
        "purchases": {"paid": len(in_window), "credits_sold": sold, "revenue_eur": revenue_cents / 100,
                      "paying_accounts": len({p["user_id"] for p in in_window}),
                      "realised_per_credit_eur": all_cents / 100 / all_granted if all_granted else None},
    }


# ─── Rendering ────────────────────────────────────────────────────────────────

def eur(v, places=4):
    return "—" if v is None else f"€{v:.{places}f}"


def pct(v):
    return "—" if v is None else f"{v * 100:.1f}%"


def tier_table(m, line):
    line("| Tier | Delivered runs (n) | Failed | Failure rate | Credits charged | Avg €/credit (as /admin/costs) | "
         "Avg €/credit, loaded | p50 | p90 | Max | **p90, loaded** | Max, loaded |")
    line("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for key, t in m["tiers"].items():
        pc, lc = t["per_credit"], t["loaded_per_credit"]
        small = " ⚠ small sample" if t["small_sample"] and t["delivered"] else ""
        line(f"| {t['label']} | {t['delivered']}{small} | {t['failed']} | {pct(t['failure_rate'])} | "
             f"{t['credits_charged']} | {eur(t['avg_per_credit_eur'])} | {eur(t['loaded_avg_per_credit_eur'])} | "
             f"{eur(pc['p50'])} | {eur(pc['p90'])} | {eur(pc['max'])} | **{eur(lc['p90'])}** | {eur(lc['max'])} |")


def generation_table(m, line):
    line("| Tier | Credits a build | n | Avg €/generation | p50 | p90 | Max | Avg, loaded | **p90, loaded** | Max, loaded |")
    line("|---|---|---|---|---|---|---|---|---|---|")
    for key, t in m["tiers"].items():
        g, lg = t["per_generation"], t["loaded_per_generation"]
        line(f"| {t['label']} | {t['credits_per_build'] or '—'} | {g['n']} | {eur(g['avg'])} | {eur(g['p50'])} | "
             f"{eur(g['p90'])} | {eur(g['max'])} | {eur(lg['avg'])} | **{eur(lg['p90'])}** | {eur(lg['max'])} |")


def kind_table(m, line):
    line("| Row | Delivered | Failed | Credits charged | API cost | Avg €/credit |")
    line("|---|---|---|---|---|---|")
    for key, t in m["tiers"].items():
        for kind, b in sorted(t["kinds"].items()):
            line(f"| {t['label']} · {kind} | {b['delivered']} | {b['failed']} | {b['credits_charged']} | "
                 f"{eur(b['cost_eur'], 2)} | {eur(b['avg_per_credit_eur'])} |")
    o = m["overhead"]
    line(f"| Free chat plans (all) | {o['plan_calls']} | | 0 | {eur(o['plan_cost_eur'], 2)} | |")
    line(f"| Prompt Builder (legacy) | {o['prompt_builder_calls']} | | {o['prompt_builder_credits']} | "
         f"{eur(o['prompt_builder_cost_eur'], 2)} | |")


def measurement(title, m, line):
    line(f"### {title}")
    line("")
    line(f"{m['runs']} calls, {eur(m['total_cost_eur'], 2)} of API spend, {m['credits_charged']} credits charged: "
         f"**{eur(m['blended_per_credit_eur'])} per charged credit, everything included.**")
    line("")
    line("Cost per charged credit:")
    line("")
    tier_table(m, line)
    line("")
    line("Cost per delivered generation:")
    line("")
    generation_table(m, line)
    line("")
    o = m["overhead"]
    line(f"Overhead: {o['plan_calls']} free plan calls ({eur(o['plan_cost_eur'], 2)}), {o['plans_attributed']} of them "
         f"counted with the build they led to; the other {o['plans_unattributed']} "
         f"({eur(o['unattributed_plan_cost_eur'], 2)}) and {o['prompt_builder_calls']} old Prompt Builder calls "
         f"({eur(o['prompt_builder_cost_eur'], 2)}) are spread over every charged credit: "
         f"{eur(o['per_charged_credit_eur'])} a credit.")
    line("")
    line("Per row, as /admin/costs groups them:")
    line("")
    kind_table(m, line)
    line("")


def compact(m):
    """The figures pricing.PRICES_2027 is filled from (cost_basis.figures_from_report)."""
    out = {"credits_charged": m["credits_charged"],
           "blended_per_credit_eur": _r(m["blended_per_credit_eur"]), "tiers": {}}
    for key, t in m["tiers"].items():
        out["tiers"][key] = {
            "delivered": t["delivered"], "failed": t["failed"],
            "failure_rate": _r(t["failure_rate"]), "credits_charged": t["credits_charged"],
            "cost_avg_per_credit_eur": _r(t["cost_avg_per_credit_eur"]),
            "cost_p50_per_credit_eur": _r(t["loaded_per_credit"]["p50"]),
            "cost_p90_per_credit_eur": _r(t["cost_p90_per_credit_eur"]),
            "cost_max_per_credit_eur": _r(t["loaded_per_credit"]["max"]),
            "cost_avg_per_generation_eur": _r(t["loaded_per_generation"]["avg"]),
            "cost_p90_per_generation_eur": _r(t["loaded_per_generation"]["p90"]),
            "cost_max_per_generation_eur": _r(t["loaded_per_generation"]["max"]),
        }
    return out


def _r(v):
    return None if v is None else round(v, 4)


def render(data, compare, now):
    out = []
    line = out.append
    days = data["days"]
    line(f"# Cost basis for the 2027 prices — the last {days} days")
    line("")
    line(f"Generated {now:%Y-%m-%d %H:%M} UTC by `backend/tools/cost_basis_report.py` (read-only) from "
         f"{data['since']:%Y-%m-%d %H:%M} to {data['until']:%Y-%m-%d %H:%M} UTC. Costs are real API spend from each "
         f"generation's recorded token usage at `model_tiers.PRICING`, converted at USD_TO_EUR {USD_TO_EUR}.")
    line("")
    line("## What the columns mean")
    line("")
    line("- **Avg €/credit (as /admin/costs)** — the tier's delivered and failed runs' cost over the credits it "
         "charged, the admin panel's own average (`admin_metrics.cost_table`), for this window.")
    line("- **Loaded** — plus the free plan calls that led to each build, plus the tier's failed runs and the "
         "overhead no build paid for (plans nobody built from, old Prompt Builder calls), per charged credit. "
         "This is the figure prices are computed from.")
    line("- **p50 / p90 / max** — over the delivered, charged runs: each run's own cost (with its plans) per credit "
         "it was charged. Nearest-rank, no interpolation. *Loaded* adds the same per-credit failed + overhead share.")
    line(f"- **⚠ small sample** — fewer than {cost_basis.SMALL_SAMPLE} delivered runs: the p90 is one or two runs' "
         "cost. Read the 90-day table before trusting it.")
    line("")
    line("## The measurement")
    line("")
    measurement("Every account (what /admin/costs shows)", data["all"], line)
    line(f"{data['admin_runs']} of these calls were made by admin accounts.")
    line("")
    measurement("Customers only (admin accounts left out)", data["customers"], line)

    line("## The free signup credit")
    line("")
    f = data["free"]
    line("Accounts that have never paid, hold no tester trial and got no admin grant: every credit they were "
         "charged is the signup bonus (`SIGNUP_FREE_CREDITS`). Their free plans and failed runs are counted too.")
    line("")
    line("| Signup bonuses granted in the window | Free accounts with a call | Calls | of them plans | failed runs | "
         "Credits spent | API cost | **Cost per bonus granted** | Cost per credit spent | Cost per credit sold |")
    line("|---|---|---|---|---|---|---|---|---|---|")
    line(f"| {f['bonuses_granted']} | {f['accounts_with_runs']} | {f['runs']} | {f['plan_calls']} | {f['failed_runs']} | "
         f"{f['credits_spent']} | {eur(f['cost_eur'], 2)} | **{eur(f['per_bonus_granted_eur'])}** | "
         f"{eur(f['per_credit_spent_eur'])} | {eur(f['per_credit_sold_eur'])} |")
    line("")
    p = data["purchases"]
    line(f"In the same window: {p['paid']} paid purchases by {p['paying_accounts']} accounts, {p['credits_sold']} "
         f"credits sold, {eur(p['revenue_eur'], 2)}. Realised price per granted credit, all time: "
         f"{eur(p['realised_per_credit_eur'])}.")
    line("")

    if compare:
        line(f"## For comparison: the last {compare['days']} days")
        line("")
        line("Every account:")
        line("")
        tier_table(compare["all"], line)
        line("")
        line("Customers only:")
        line("")
        tier_table(compare["customers"], line)
        line("")

    line("## Today's prices against it")
    line("")
    line("What one credit nets after Stripe's 1.4% + €0.25 at today's list prices (`pricing.net_per_credit_eur`):")
    line("")
    line("| Product | Price | Credits | Net per credit |")
    line("|---|---|---|---|")
    for key, pack in pricing.CREDIT_PACKS.items():
        line(f"| {pack['label']} | €{pack['regular_cents'] / 100:.2f} | {pack['credits']} | "
             f"{eur(pricing.net_per_credit_eur(pack['regular_cents'], pack['credits']))} |")
    for credits in (20, 50, 150, 300, 500):
        cents = credits * pricing._rate_at(pricing.SUBSCRIPTION_PLAN["rates"], credits)   # the 2026 list
        line(f"| Monthly — {credits} credits | €{cents / 100:.2f} | {credits} | "
             f"{eur(pricing.net_per_credit_eur(cents, credits))} |")
    line("")

    line("## How it was measured")
    line("")
    line("Model prices (USD per million tokens, `model_tiers.PRICING`):")
    line("")
    line("| Model | Input | Output | Cache read | Cache write |")
    line("|---|---|---|---|---|")
    for model, price in PRICING.items():
        line(f"| {model} | {price['input']} | {price['output']} | {price['cache_read']} | {price['cache_write']} |")
    line("")
    line("Tiers: " + ", ".join(f"{t['label']} = {t['model']}, {t['credits']} credit{'s' if t['credits'] != 1 else ''}"
                             for t in TIERS.values()) + ".")
    line("")
    line("The queries (read-only; on Postgres the connection is opened `postgresql_readonly`):")
    line("")
    for sql in (GENERATIONS_SQL, USERS_SQL, PURCHASES_SQL, BONUSES_SQL, GRANTS_SQL):
        line("```sql")
        line(sql)
        line("```")
        line("")
    line("The math is `backend/cost_basis.py` (`measure`, `free_credit_cost`, `percentile`), tested by "
         "`backend/tests/test_prices_2027.py`; the grouping into rows and the plan attribution are "
         "`admin_metrics.generation_kind` and `admin_metrics._attribute_plans`, the ones the admin panel uses.")
    line("")
    line("## Figures for pricing.PRICES_2027")
    line("")
    line("```json")
    line(json.dumps({
        "generated_at": f"{now:%Y-%m-%dT%H:%M:%SZ}", "window_days": days, "usd_to_eur": USD_TO_EUR,
        "all_accounts": compact(data["all"]), "customers_only": compact(data["customers"]),
        "free_signup_credit": {k: (_r(v) if isinstance(v, float) else v) for k, v in data["free"].items()},
    }, indent=2))
    line("```")
    line("")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", help="write the report here (default: print it)")
    ap.add_argument("--days", type=int, default=30, help="the window (default 30)")
    ap.add_argument("--compare-days", type=int, default=90, help="a second, wider window for comparison (0 = none)")
    args = ap.parse_args()

    from models import engine  # reads DATABASE_URL
    conn = engine.connect()
    if engine.dialect.name == "postgresql":
        conn = conn.execution_options(postgresql_readonly=True)
    now = datetime.utcnow()
    try:
        data = collect(conn, now, args.days)
        compare = collect(conn, now, args.compare_days) if args.compare_days and args.compare_days != args.days else None
    finally:
        conn.close()
    report = render(data, compare, now)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"wrote {args.out}: {data['all']['runs']} calls, {data['all']['credits_charged']} credits charged "
              f"in the last {args.days} days")
    else:
        print(report)


if __name__ == "__main__":
    main()
