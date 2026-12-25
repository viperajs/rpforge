"""Every build cut off at its tier's output budget, and every delivered build. READ-ONLY.

A cut-off build (generations.failure "truncated: …") is never charged, but its
whole output budget is paid to Anthropic — about €2.25 on RPForge 2.0. This
lists each one with how it got past the size gate (build_size.check_turn), and
each delivered build with the output tokens it really took, so the gate's
estimate can be recalibrated (tools/size_calibration.py does that from an export).

Prints ids, sizes and euro sums — no emails, prompts or code.

Run from backend/ with the production DATABASE_URL for this one command only —
never put it in backend/.env:
    DATABASE_URL='<External Database URL>' .venv/bin/python tools/cut_off_report.py --out ../docs/cut-off-report.md

Columns: the build (#generation id), when (UTC), the account (user:id, admins
marked), the tier, its real API cost in euros, the spec's characters and
build_size.requirement_units, the gate — how it passed the size gate: plan off
(the user's words, measured), planner's plan (measured by the one request it
was written from), revised plan or edited plan (not measured); recorded with
the build since 2026-11-21, read off its conversation for older rows
("(inferred)") — and whether it was sent with "Build anyway" (confirm_large,
recorded from 2026-11-21 to 2026-11-30, when a build too big for one
generation became a build in parts or a core first version). A cut-off also
says which earlier cut-off of the account it repeats as main._chat_build now
judges it (build_size.repeated_cut_off within CUT_OFF_HOURS, on whatever tier:
those are the builds it now refuses as one generation before any hold); a
delivered build adds its output tokens and the spec's first-build estimate,
BASE_TOKENS + units × TOKENS_PER_UNIT.
"""
import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from sqlalchemy import text  # noqa: E402

import abuse_config  # noqa: E402
import build_size  # noqa: E402
import chat_store  # noqa: E402
from admin_metrics import USD_TO_EUR  # noqa: E402
from model_tiers import (  # noqa: E402
    RETIRED_TIERS, TIERS, resolve_tier, tier_for_model, tier_label, usage_cost_usd, with_tier)

GATE_LABELS = {
    chat_store.GATE_PLAN_OFF: "plan off",
    chat_store.GATE_PLANNER_PLAN: "planner's plan",
    chat_store.GATE_REVISED_PLAN: "revised plan",
    chat_store.GATE_EDITED_PLAN: "edited plan",
}


def when(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.replace(tzinfo=None)
    return datetime.fromisoformat(str(v).replace("Z", "")).replace(tzinfo=None)


def as_dict(raw):
    try:
        value = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


class Report:
    def __init__(self, conn):
        self.conn = conn
        self._threads = {}

    def rows(self, sql, **kw):
        try:
            return [dict(r._mapping) for r in self.conn.execute(text(sql), kw)]
        except Exception as e:  # a column an old database lacks
            self.conn.rollback()
            print("query failed:", str(e).splitlines()[0], file=sys.stderr)
            return []

    def thread(self, conversation_id):
        if conversation_id not in self._threads:
            self._threads[conversation_id] = [
                SimpleNamespace(role=r["role"], kind=r["kind"], content=r["content"] or "", at=when(r["created_at"]))
                for r in self.rows("SELECT role, kind, content, created_at FROM chat_messages "
                                   "WHERE conversation_id = :cid ORDER BY id", cid=conversation_id)]
        return self._threads[conversation_id]

    def before_build(self, params, at):
        """The build's conversation up to its spec: the newest plan message
        before the build whose text is the build's spec. None when it is not
        there (a legacy endpoint's build, a deleted chat)."""
        cid = params.get("conversation_id")
        spec = (params.get("description") or "").strip() if isinstance(params.get("description"), str) else ""
        if not isinstance(cid, int) or not spec:
            return None
        msgs = [m for m in self.thread(cid) if m.at is None or at is None or m.at <= at]
        at_spec = next((i for i in range(len(msgs) - 1, -1, -1)
                        if msgs[i].kind == "plan" and msgs[i].content.strip() == spec), None)
        return None if at_spec is None else msgs[:at_spec + 1]

    def gate(self, params, at):
        """(gate, inferred): the one recorded with the build, else read off its
        conversation as main._build_gate reads it."""
        if isinstance(params.get("gate"), str):
            return params["gate"], False
        thread = self.before_build(params, at)
        return (chat_store.plan_gate(thread) if thread else None), True

    def run(self, days):
        since = datetime.utcnow() - timedelta(days=days)
        builds = self.rows(
            "SELECT g.id, g.user_id, g.created_at, g.model, g.tier, g.input_params, g.token_usage, "
            "(g.output IS NULL) AS failed, g.failure, u.is_admin "
            "FROM generations g LEFT JOIN users u ON u.id = g.user_id "
            "WHERE g.type = 'script' AND g.created_at >= :since "
            "AND (g.output IS NOT NULL OR g.failure LIKE 'truncated:%') "
            "ORDER BY g.created_at, g.id", since=since)
        window = timedelta(hours=abuse_config.CUT_OFF_HOURS.value)
        cut_offs = defaultdict(list)  # user id -> their earlier cut-offs, newest first
        cut_rows, delivered_rows = [], []
        for b in builds:
            params = as_dict(b["input_params"])
            usage = as_dict(b["token_usage"])
            at = when(b["created_at"])
            spec = params.get("description") if isinstance(params.get("description"), str) else ""
            units = build_size.requirement_units(spec)
            tier = tier_for_model(with_tier(b["model"], b["tier"])) or resolve_tier(
                params.get("model") if isinstance(params.get("model"), str) else None)
            gate, inferred = self.gate(params, at)
            label = GATE_LABELS.get(gate, "unknown")
            if inferred and gate:
                label += " (inferred)"
            row = {
                "id": b["id"], "at": at, "user": f"user:{b['user_id']}" + (" (admin)" if b["is_admin"] else ""),
                "tier": tier, "eur": usage_cost_usd(b["model"], usage or None) * USD_TO_EUR,
                "chars": len(spec), "units": units, "gate": label,
                "anyway": "yes" if params.get("confirm_large") is True else "",
                "output_tokens": int(usage.get("output_tokens") or 0),
            }
            if not b["failed"]:
                delivered_rows.append(row)
                continue
            words = None
            if gate != chat_store.GATE_PLAN_OFF:
                thread = self.before_build(params, at)
                words = chat_store.plan_words(thread) if thread and gate == chat_store.GATE_PLANNER_PLAN else None
            update = params.get("edit") is True
            request = build_size.build_request(spec, words=gate == chat_store.GATE_PLAN_OFF, word_text=words,
                                               update=update)
            earlier = [c for c in cut_offs[b["user_id"]] if at is None or c.at is None or at - c.at < window]
            # Admins are exempt (main._chat_build), as from the abuse guard.
            repeat = None if b["is_admin"] else build_size.repeated_cut_off(request, earlier)
            row["repeat_of"] = f"#{repeat.generation_id}" if repeat else ""
            cut_rows.append(row)
            cut_offs[b["user_id"]].insert(0, build_size.CutOff(
                b["id"], at, tier, spec, units, None if gate is None or inferred else gate == chat_store.GATE_PLAN_OFF,
                update=update, in_parts=params.get("parts") is True))
        return cut_rows, delivered_rows


def render(cut_rows, delivered_rows, days):
    out = []
    line = out.append

    def cells(r):
        at = f"{r['at']:%Y-%m-%d %H:%M}" if r["at"] else ""
        return (f"| #{r['id']} | {at} | {r['user']} | {tier_label(r['tier'], str(r['tier']))} | €{r['eur']:.2f} | {r['chars']} | "
                f"{r['units']} | {r['gate']} | {r['anyway']} |")

    line(f"# Cut-off builds — the last {days} days")
    line("")
    line(f"Generated {datetime.utcnow():%Y-%m-%d %H:%M} UTC by backend/tools/cut_off_report.py (read-only). "
         f"Costs are real API spend at USD_TO_EUR {USD_TO_EUR}.")
    line("")
    total = sum(r["eur"] for r in cut_rows)
    refused = [r for r in cut_rows if r["repeat_of"]]
    line(f"**{len(cut_rows)} cut-off builds, €{total:.2f}.** {len(refused)} of them, €{sum(r['eur'] for r in refused):.2f}, "
         f"repeat an earlier cut-off of the account within {abuse_config.CUT_OFF_HOURS.value} hours, on whatever "
         f"tier: the cut_off_before check refuses those as one generation now, before any hold.")
    line("")
    line("| Tier | Cut off | Cost |")
    line("|---|---|---|")
    for tier in (*TIERS, *RETIRED_TIERS):
        rs = [r for r in cut_rows if r["tier"] == tier]
        if not rs and tier in RETIRED_TIERS:
            continue
        line(f"| {tier_label(tier)} | {len(rs)} | €{sum(r['eur'] for r in rs):.2f} |")
    line("")
    line("| How it passed the size gate | Cut off | Cost |")
    line("|---|---|---|")
    by_gate = defaultdict(list)
    for r in cut_rows:
        by_gate[r["gate"].replace(" (inferred)", "") + (" + Build anyway" if r["anyway"] else "")].append(r)
    for gate in sorted(by_gate):
        line(f"| {gate} | {len(by_gate[gate])} | €{sum(r['eur'] for r in by_gate[gate]):.2f} |")
    line("")
    line("## Every cut-off build")
    line("")
    line("| Build | When (UTC) | Account | Tier | Cost | Spec chars | Units | Gate | Build anyway | Repeat of |")
    line("|---|---|---|---|---|---|---|---|---|---|")
    for r in cut_rows:
        line(f"{cells(r)} {r['repeat_of']} |")
    line("")
    line("## Every delivered build")
    line("")
    line(f"The estimate is the spec's first-build estimate, BASE_TOKENS {build_size.BASE_TOKENS} + units × "
         f"TOKENS_PER_UNIT {build_size.TOKENS_PER_UNIT}; the size gate measures the user's words (plan off, a "
         f"planner's plan's request), so it is comparable on those rows. A plan's lines count several things each.")
    line("")
    line("| Build | When (UTC) | Account | Tier | Cost | Spec chars | Units | Gate | Build anyway | Output tokens | "
         "Estimate |")
    line("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in delivered_rows:
        estimate = build_size.BASE_TOKENS + r["units"] * build_size.TOKENS_PER_UNIT
        line(f"{cells(r)} {r['output_tokens']} | {estimate} |")
    line("")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", help="write the report here (default: print it)")
    ap.add_argument("--days", type=int, default=90, help="how far back (default 90)")
    args = ap.parse_args()

    from models import engine  # reads DATABASE_URL
    conn = engine.connect()
    if engine.dialect.name == "postgresql":
        conn = conn.execution_options(postgresql_readonly=True)
    try:
        cut_rows, delivered_rows = Report(conn).run(args.days)
    finally:
        conn.close()
    report = render(cut_rows, delivered_rows, args.days)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"wrote {args.out}: {len(cut_rows)} cut-off builds, {len(delivered_rows)} delivered")
    else:
        print(report)


if __name__ == "__main__":
    main()
