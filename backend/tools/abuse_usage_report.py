"""Real usage behind the abuse guard's defaults (abuse_config.py). READ-ONLY.

Prints only sizes, counts and euro sums — no emails, IPs, prompts or code.
Admin accounts are left out of the distributions (they are exempt from the
guard); the legacy-endpoint counts and the conversion costs show them marked.

Run from backend/ with the production DATABASE_URL for this one command only —
never put it in backend/.env:
    DATABASE_URL='<External Database URL>' .venv/bin/python tools/abuse_usage_report.py --out ../docs/abuse-usage.md

Sections: 1 input sizes (p50/p90/p99/max, and p99 × 2 — the caps' rule),
2 input tokens per generation type, 3 free spend per user in a rolling day,
4 model calls per user in any 10 minutes, 5 accounts per signup IP in a day,
6 cancelled paid runs, 7 refunded paid runs per user, 8 the legacy API-only
endpoints' calls in the last 30 days, 9 conversions' real cost against the
cost floor.
"""
import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from sqlalchemy import text  # noqa: E402
from models import engine  # noqa: E402
from model_tiers import (  # noqa: E402
    CONVERT_TIER_RESOURCE, CONVERT_TIER_SINGLE, PRICING, RETIRED_TIERS, TIERS, convert_min_credits, tier_for_model,
    usage_cost_usd)
from pricing import COST_FLOOR_PER_CREDIT  # noqa: E402
from admin_metrics import USD_TO_EUR  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
args = ap.parse_args()

conn = engine.connect()
if engine.dialect.name == "postgresql":
    conn = conn.execution_options(postgresql_readonly=True)


def rows(sql, **kw):
    try:
        return [dict(r._mapping) for r in conn.execute(text(sql), kw)]
    except Exception as e:  # a column an old database lacks
        conn.rollback()
        print("query failed:", str(e).splitlines()[0], file=sys.stderr)
        return []


def when(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.replace(tzinfo=None)
    return datetime.fromisoformat(str(v).replace("Z", "")).replace(tzinfo=None)


def pct(values, p):
    """The nearest-rank percentile: the value at rank ⌈p/100 · n⌉. (It had
    been round(p/100 · n + 0.5), which Python rounds half to even: one rank
    too high whenever p/100 · n is odd — p99 of 100 values was the maximum.)"""
    if not values:
        return None
    s = sorted(values)
    rank = -(-p * len(s) // 100)  # ⌈p · n / 100⌉ without a float to round
    return s[max(0, min(len(s) - 1, rank - 1))]


out = []


def line(s=""):
    out.append(s)


def dist(label, values, unit=""):
    v = [x for x in values if x is not None]
    if not v:
        line(f"| {label} | 0 | | | | | |")
        return
    p99 = pct(v, 99)
    line(f"| {label} | {len(v)} | {pct(v, 50):,}{unit} | {pct(v, 90):,}{unit} | {p99:,}{unit} | "
         f"{max(v):,}{unit} | {2 * p99:,}{unit} |")


def money_dist(label, values):
    v = [x for x in values if x is not None]
    if not v:
        line(f"| {label} | 0 | | | | |")
        return
    line(f"| {label} | {len(v)} | €{pct(v, 50):.3f} | €{pct(v, 90):.3f} | €{pct(v, 99):.3f} | €{max(v):.3f} |")


admins = {r["id"] for r in rows("SELECT id FROM users WHERE is_admin")}
# The accounts the guard treats as paying (abuse_guard.has_paid): a paid pack
# or plan invoice, a tester trial, or credits an admin added.
paying = ({r["user_id"] for r in rows("SELECT DISTINCT user_id FROM purchases WHERE payment_status = 'paid'")}
          | {r["id"] for r in rows("SELECT id FROM users WHERE trial_granted_at IS NOT NULL")}
          | {r["target_user_id"] for r in rows("SELECT DISTINCT target_user_id FROM admin_actions "
                                               "WHERE action = 'add_credits' AND amount > 0")})
users = rows("SELECT id, signup_ip, created_at FROM users")
gens = rows("SELECT id, user_id, type, input_params, model, token_usage, credits_charged, created_at, "
            "CASE WHEN output IS NULL THEN 0 ELSE 1 END AS delivered FROM generations ORDER BY created_at")
fails = {r["id"]: r["failure"] for r in rows("SELECT id, failure FROM generations WHERE failure IS NOT NULL")}
msgs = rows("SELECT m.role, m.kind, m.content, m.created_at, c.user_id FROM chat_messages m "
            "JOIN conversations c ON c.id = m.conversation_id WHERE m.role = 'user'")

all_gens = list(gens)
gens = [g for g in gens if g["user_id"] not in admins]
msgs = [m for m in msgs if m["user_id"] not in admins]
first = min((when(g["created_at"]) for g in gens), default=None)
last = max((when(g["created_at"]) for g in gens), default=None)

line("# Abuse guard — real usage (read-only report)")
line()
line(f"Database: {engine.dialect.name}. Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. "
     f"Admin accounts left out ({len(admins)}). Generations {len(gens)} from {first} to {last}. "
     f"Users {len(users)}, paying {len(paying - admins)}.")
line()


def params(g):
    try:
        return json.loads(g["input_params"] or "{}")
    except ValueError:
        return {}


def usage(g):
    try:
        return json.loads(g["token_usage"]) if g["token_usage"] else None
    except ValueError:
        return None


def cost_eur(g):
    return usage_cost_usd(g["model"], usage(g)) * USD_TO_EUR


# ── 1. Input sizes ────────────────────────────────────────────────────────────
line("## 1. Input sizes (characters unless marked)")
line()
line("| Input | n | p50 | p90 | p99 | max | p99 × 2 |")
line("|---|---|---|---|---|---|---|")
texts, convert_notes = [], []
for m in msgs:
    if m["kind"] != "text":
        continue
    c = m["content"] or ""
    if c.startswith("Convert ") and "→" in c.split("\n", 1)[0]:
        head, _, note = c.partition(": ")
        if note:
            convert_notes.append(len(note))
        continue
    texts.append(len(c))
dist("Chat message the user typed (idea / description / change)", texts)
dist("Convert note", convert_notes)
dist("Plan as sent by the user (edit, or Plan-off spec)", [len(m["content"] or "") for m in msgs if m["kind"] == "plan"])

fix_err, fix_note, fix_bytes = [], [], []
for m in msgs:
    if m["kind"] == "fix_request":
        try:
            req = json.loads(m["content"])
        except ValueError:
            continue
        fix_err.append(len(req.get("error") or ""))
        fix_note.append(len(req.get("note") or ""))
        fix_bytes.append(int(req.get("code_bytes") or 0))
dist("Fix: console error", fix_err)
dist("Fix: note", fix_note)
dist("Fix: code (bytes)", fix_bytes, "")

by_type = defaultdict(list)
for g in gens:
    by_type[g["type"]].append(g)
dist("Plan step: idea / change text", [len(params(g).get("text") or "") for g in by_type["chat_plan"]])
chat_builds = [g for g in by_type["script"] if "conversation_id" in params(g)]
legacy_builds = [g for g in by_type["script"] if "conversation_id" not in params(g)]
dist("Chat build: spec sent to the model", [len(params(g).get("description") or "") for g in chat_builds])
dist("Legacy /generate/script: description", [len(params(g).get("description") or "") for g in legacy_builds])
dist("Convert: code", [int(params(g).get("chars") or 0) for g in by_type["convert"] if "chars" in params(g)])
dist("Design edit: instruction", [len(params(g).get("instruction") or "") for g in by_type["ui_edit"]])
dist("Design redesign: note", [len(params(g).get("instruction") or "") for g in by_type["ui_redesign"]])
dist("Legacy Prompt Builder: idea", [len(params(g).get("idea") or "") for g in by_type["script_prompt"]])
line()
line("Screenshots are deleted within 24 h, so their sizes are not on record (the upload cap is 5 MB).")
line()

# ── 2. Input tokens per call type ────────────────────────────────────────────
line("## 2. Input tokens per generation (input + cache read + cache write)")
line()
line("| Type | n | p50 | p90 | p99 | max | p99 × 2 |")
line("|---|---|---|---|---|---|---|")
for t in sorted(by_type):
    vals = []
    for g in by_type[t]:
        u = usage(g)
        if u:
            vals.append(int(u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0)
                            + u.get("cache_creation_input_tokens", 0)))
    dist(t, vals)
line()

# ── 3. Free spend (calls the user did not pay for) ───────────────────────────
line("## 3. Free spend per user — calls charged 0 credits (plans, failed and cancelled runs)")
line()
line("Cost per free call, in euros:")
line()
line("| Call | n | p50 | p90 | p99 | max |")
line("|---|---|---|---|---|---|")
free = [g for g in gens if not g["credits_charged"] and usage(g)]
money_dist("Plan step", [cost_eur(g) for g in free if g["type"] == "chat_plan"])
money_dist("Failed / cancelled paid run", [cost_eur(g) for g in free if g["type"] != "chat_plan"])
line()
per_user = defaultdict(list)
for g in free:
    per_user[g["user_id"]].append((when(g["created_at"]), cost_eur(g), g["type"] == "chat_plan"))


def worst_24h(items, only=None):
    items = [i for i in items if only is None or i[2] == only]
    best, total, j = 0.0, 0.0, 0
    for i, (t, c, _) in enumerate(items):
        total += c
        while items[j][0] < t - timedelta(hours=24):
            total -= items[j][1]
            j += 1
        best = max(best, total)
    return best


worst_all = {u: worst_24h(v) for u, v in per_user.items()}
worst_plans = {u: worst_24h(v, True) for u, v in per_user.items()}
worst_fails = {u: worst_24h(v, False) for u, v in per_user.items()}
line("Each user's worst rolling 24 hours of free spend, in euros (users with any free call):")
line()
line("| Spend counted | users | p50 | p90 | p99 | max |")
line("|---|---|---|---|---|---|")
money_dist("Plans + failed runs", list(worst_all.values()))
money_dist("Plans only", list(worst_plans.values()))
money_dist("Failed runs only", list(worst_fails.values()))
line()
line("Users whose worst 24 hours went over a budget, counted as the guard counts them: an account that never "
     "paid by its plans and failed runs, a paying one by its plans only (its failed runs are on the refunded "
     "budget, section 7):")
line()
line("| Budget | never-paid accounts | paying accounts |")
line("|---|---|---|")
for b in (0.10, 0.20, 0.30, 0.50, 1.00, 2.00):
    line(f"| €{b:.2f} | {len([u for u, v in worst_all.items() if u not in paying and v > b])} | "
         f"{len([u for u, v in worst_plans.items() if u in paying and v > b])} |")
line()
rows_per_day = defaultdict(int)
for g in gens:
    if g["type"] == "chat_plan":
        rows_per_day[(g["user_id"], when(g["created_at"]).date())] += 1
line("| Measure | n | p50 | p90 | p99 | max | p99 × 2 |")
line("|---|---|---|---|---|---|---|")
dist("Plans per user per calendar day", list(rows_per_day.values()))
line()

# ── 4. Model calls per user in 10 minutes ────────────────────────────────────
line("## 4. Model calls per user in any 10 minutes (every generation row, plans included)")
line()
line("A paid run's row is written when it ends, a plan's when it starts — close enough for a 10-minute window.")
line()
calls = defaultdict(list)
for g in gens:
    if g["type"] in ("lore", "mission", "npc", "business", "from_prompt"):
        continue  # the local model, not the API
    calls[g["user_id"]].append(when(g["created_at"]))


def worst_window(times, minutes):
    best, j = 0, 0
    for i, t in enumerate(times):
        while times[j] < t - timedelta(minutes=minutes):
            j += 1
        best = max(best, i - j + 1)
    return best


w10 = {u: worst_window(sorted(v), 10) for u, v in calls.items()}
line("| Measure | users | p50 | p90 | p99 | max | p99 × 2 |")
line("|---|---|---|---|---|---|---|")
dist("Most calls in any 10 minutes", list(w10.values()))
line()
line("| Limit (calls / 10 min) | users who went over it |")
line("|---|---|")
for lim in (5, 8, 10, 15, 20):
    line(f"| {lim} | {len([u for u, v in w10.items() if v > lim])} |")
line()

# ── 5. Signups per IP in 24 hours ────────────────────────────────────────────
line("## 5. Accounts created from one signup IP within 24 hours")
line()
by_ip = defaultdict(list)
for u in users:
    ip = u["signup_ip"]
    if ip and ip != "unknown" and u["created_at"] is not None:
        by_ip[ip].append(when(u["created_at"]))
worst_ip = {ip: worst_window(sorted(v), 24 * 60) for ip, v in by_ip.items()}
line(f"IPs on record: {len(by_ip)}. Accounts with no signup IP: "
     f"{len([u for u in users if not u['signup_ip'] or u['signup_ip'] == 'unknown'])}.")
line()
line("| Accounts in 24 h from one IP | IPs | accounts that would be flagged (the 3rd and later) |")
line("|---|---|---|")
for n in (2, 3, 4, 5):
    ips = [ip for ip, v in worst_ip.items() if v >= n]
    flagged = 0
    if n == 3:
        for ip in ips:
            times = sorted(by_ip[ip])
            for i, t in enumerate(times):
                if len([x for x in times[:i + 1] if x >= t - timedelta(hours=24)]) >= 3:
                    flagged += 1
    line(f"| {n} or more | {len(ips)} | {flagged if n == 3 else ''} |")
line()

# ── 6. Cancelled paid runs ────────────────────────────────────────────────────
PAID_TYPES_EXCLUDED = ("chat_plan",)


def is_cancelled(g):
    return (fails.get(g["id"]) or "").startswith("cancelled")


line("## 6. Cancelled paid runs (left before the code was written; refunded)")
line()
cancelled = [g for g in gens if g["type"] not in PAID_TYPES_EXCLUDED and is_cancelled(g)]
line(f"Cancelled paid runs on record: {len(cancelled)}, costing €{sum(cost_eur(g) for g in cancelled if usage(g)):.2f} "
     f"in all. Cancelled plans: {len([g for g in gens if g['type'] == 'chat_plan' and is_cancelled(g)])}.")
line()
cancel_times = defaultdict(list)
for g in cancelled:
    cancel_times[g["user_id"]].append(when(g["created_at"]))
cw = {u: worst_window(sorted(v), 24 * 60) for u, v in cancel_times.items()}
line("| Measure | users | p50 | p90 | p99 | max | p99 × 2 |")
line("|---|---|---|---|---|---|---|")
dist("Most cancelled paid runs in any 24 hours, per user", list(cw.values()))
line()
line("| Cancels allowed per 24 h | users who went over it |")
line("|---|---|")
for lim in (1, 2, 3, 5, 10):
    line(f"| {lim} | {len([u for u, v in cw.items() if v > lim])} |")
line()

# ── 7. Refunded paid runs (failed + cancelled) per user ──────────────────────
line("## 7. Refunded paid runs — failed and cancelled — per user, worst rolling 24 hours")
line()
refunded = defaultdict(list)
for g in gens:
    if g["type"] not in PAID_TYPES_EXCLUDED and not g["credits_charged"] and usage(g):
        refunded[g["user_id"]].append((when(g["created_at"]), cost_eur(g), False))
rw = {u: worst_24h(v) for u, v in refunded.items()}
line("| Users | n | p50 | p90 | p99 | max |")
line("|---|---|---|---|---|---|")
money_dist("Every user with a refunded run", list(rw.values()))
money_dist("Paying users", [v for u, v in rw.items() if u in paying])
money_dist("Never-paid users", [v for u, v in rw.items() if u not in paying])
line()
line("| Budget | paying users over it | never-paid users over it |")
line("|---|---|---|")
for b in (0.30, 1.00, 2.00, 3.00, 5.00):
    line(f"| €{b:.2f} | {len([u for u, v in rw.items() if u in paying and v > b])} | "
         f"{len([u for u, v in rw.items() if u not in paying and v > b])} |")
line()

# ── 8. Legacy API-only endpoints ──────────────────────────────────────────────
line("## 8. Legacy API-only endpoints (the site never calls them)")
line()
line("Told apart by what each one stores. A `/generate/script/chat` answer that was a question stored nothing until "
     "2026-11-18, so earlier ones are not on record; since then it is a 0-credit row like a failed run.")
line()
now = datetime.now(timezone.utc).replace(tzinfo=None)


def legacy_group(g):
    p = params(g)
    if g["type"] == "script" and "conversation_id" not in p:
        return "/generate/script/chat" if "messages" in p else "/generate/script, /generate/script/stream"
    if g["type"] == "convert" and "conversation_id" not in p:
        return "/generate/convert/zip" if "zip_filename" in p else "/generate/convert, /convert/stream"
    if g["type"] == "script_prompt":
        return "/generate/expand-prompt"
    if g["type"] in ("lore", "mission", "npc", "business", "from_prompt"):
        return "/generate/lore|mission|npc|business|from-prompt (local model)"
    return None


groups = defaultdict(list)
for g in all_gens:
    k = legacy_group(g)
    if k:
        groups[k].append(g)
line("| Endpoint | last 30 days, all | last 30 days, not admin | users, not admin (30 d) | all time | last call |")
line("|---|---|---|---|---|---|")
for k in ("/generate/script, /generate/script/stream", "/generate/script/chat",
          "/generate/convert, /convert/stream", "/generate/convert/zip", "/generate/expand-prompt",
          "/generate/lore|mission|npc|business|from-prompt (local model)"):
    v = groups.get(k, [])
    recent = [g for g in v if when(g["created_at"]) >= now - timedelta(days=30)]
    real = [g for g in recent if g["user_id"] not in admins]
    last_call = max((when(g["created_at"]) for g in v), default=None)
    line(f"| `{k}` | {len(recent)} | {len(real)} | {len({g['user_id'] for g in real})} | {len(v)} | "
         f"{last_call:%Y-%m-%d} |" if last_call else f"| `{k}` | 0 | 0 | 0 | 0 | — |")
line()

# ── 9. Conversions: real cost against the cost floor ──────────────────────────
line(f"## 9. Conversions — real cost against the cost floor (€{COST_FLOOR_PER_CREDIT:.2f} a credit)")
line()
line("Every conversion on record, admins' included (marked). €/credit = what the run cost us over the price it was "
     "sold at (a refunded run earned nothing, so its cost is all loss).")
line()


def conv_chars(g):
    p = params(g)
    if "chars" in p:
        return int(p.get("chars") or 0)
    if "code" in p:
        return len(p.get("code") or "")
    return None


convs = [g for g in all_gens if g["type"] == "convert"]


def conv_row(g):
    tier = tier_for_model(g["model"]) or "?"
    price = convert_min_credits(tier) if tier in TIERS else RETIRED_TIERS.get(tier, {}).get("credits") or 0
    c = cost_eur(g) if usage(g) else None
    u = usage(g) or {}
    tokens_in = u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
    per = (c / price) if (c is not None and price) else None
    flag = " (admin)" if g["user_id"] in admins else ""
    chars = conv_chars(g)
    return (f"| {g['id']}{flag} | {chars if chars is not None else 'zip'} | {tier} | "
            f"{'delivered' if g['delivered'] else 'refunded'} | {tokens_in:,} | {u.get('output_tokens', 0):,} | "
            f"{'€%.3f' % c if c is not None else '—'} | {'€%.3f' % per if per is not None else '—'} | "
            f"{'**over**' if per is not None and per > COST_FLOOR_PER_CREDIT else ''} |")


head = "| Generation | chars | tier | outcome | input tokens | output tokens | cost | €/credit | floor |"
sep = "|---|---|---|---|---|---|---|---|---|"
line("Largest by input:")
line()
line(head)
line(sep)
for g in sorted(convs, key=lambda g: conv_chars(g) or 0, reverse=True)[:10]:
    line(conv_row(g))
line()
line("Most expensive:")
line()
line(head)
line(sep)
for g in sorted([g for g in convs if usage(g)], key=cost_eur, reverse=True)[:10]:
    line(conv_row(g))
line()
ratios = []
for g in convs:
    u, ch = usage(g), conv_chars(g)
    if u and ch and ch > 2000:
        ratios.append((u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0)
                       + u.get("cache_creation_input_tokens", 0)) / ch)
line(f"Input tokens per character of code (conversions over 2,000 chars, system prompt included): "
     f"{'median %.3f' % pct(ratios, 50) if ratios else 'no data'}.")
line()
line("Worst case at the 250,000-character cap (estimate: 3.3 characters a token, a 12,000-token system prompt "
     "written to the cache cold, the whole output budget, and the correction retry's input):")
line()
line("| Tier | price | input tokens | output budget | worst cost | €/credit | floor |")
line("|---|---|---|---|---|---|---|")
for tier in (CONVERT_TIER_SINGLE, CONVERT_TIER_RESOURCE):
    cfg = {**TIERS[tier], "credits": convert_min_credits(tier)}
    pr = PRICING[cfg["model"]]
    user_in = int(250_000 / 3.3)
    system = 12_000
    budget = cfg["max_tokens"]
    usd = (system * pr["cache_write"] + user_in * pr["input"] + budget * pr["output"]
           + (system * pr["cache_read"] + (user_in + budget // 2) * pr["input"])) / 1_000_000
    eur = usd * USD_TO_EUR
    per = eur / cfg["credits"]
    line(f"| {cfg['label']} | {cfg['credits']} | {system + user_in:,} | {budget:,} | €{eur:.2f} | €{per:.3f} | "
         f"{'**over**' if per > COST_FLOOR_PER_CREDIT else 'under'} |")
line()
line(f"A whole resource re-emitted in full needs about as many output tokens as its input: 250,000 characters is "
     f"~{int(250_000 / 3.3):,} tokens, more than {TIERS[CONVERT_TIER_RESOURCE]['label']}'s "
     f"{TIERS[CONVERT_TIER_RESOURCE]['max_tokens']:,}-token budget — such a "
     f"conversion is cut off and refunded.")
line()

with open(args.out, "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
print("written:", args.out)
