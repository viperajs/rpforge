"""Failed generations with their prompts, for finding out why each failed. READ-ONLY.

Three things, written to a folder OUTSIDE the repo (they hold users' own
words, which are never committed):

  INDEX.md        every generation that delivered nothing since --since: id,
                  when, account (user:id — no emails), type, tier, real API
                  cost, output tokens, how it reached the size gate, "Build
                  anyway", and its stored failure (NULL before 2026-10-28).
  threads/<id>.md for each id of --ids: the generation's row and its whole
                  conversation up to and just past the build — the idea, every
                  plan, the spec that was built — and how the size gate
                  (build_size.check_turn, main._chat_build) judged it.
  builds.jsonl    every chat build (type "script") since --since, delivered or
                  not: its spec, the words the gate measured, the tokens it
                  took and — for a delivered one — its files' names and sizes
                  (never their code). The data the size estimate is calibrated on.

Nothing is written to the database. Run from backend/ with the production
DATABASE_URL for this one command only — never put it in backend/.env:

    DATABASE_URL='<External Database URL>' .venv/bin/python tools/failed_generations_export.py \\
        --out ~/Desktop/rpforge-failed-generations

Delete the folder when the work is done.
"""
import argparse
import json
import os
import sys
from datetime import datetime
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from sqlalchemy import text  # noqa: E402

import build_size  # noqa: E402
import chat_store  # noqa: E402
from admin_metrics import USD_TO_EUR  # noqa: E402
from model_tiers import TIERS, resolve_tier, tier_for_model, usage_cost_usd  # noqa: E402

REPO = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
# The builds the owner named on 2026-11-30 (cut off, cancelled, refused, unexplained).
DEFAULT_IDS = (245, 243, 242, 240, 219, 215, 209, 202, 201, 200, 199, 195, 194, 193, 192, 183, 182, 180, 178, 176,
               174, 173, 170, 151, 136, 134, 133)
# Messages after the build that the thread file still shows (the failure the user was told).
AFTER_BUILD = 3


def inside_a_repository(path: str) -> bool:
    """Whether `path` (made or not yet) is in this repository or any other
    git checkout or worktree: an ancestor holds a .git."""
    if path == REPO or path.startswith(REPO + os.sep):
        return True
    current = path
    while True:
        if os.path.exists(os.path.join(current, ".git")):
            return True
        parent = os.path.dirname(current)
        if parent == current:
            return False
        current = parent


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


def stamp(at) -> str:
    return f"{at:%Y-%m-%d %H:%M:%S}" if at else ""


class Export:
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
                SimpleNamespace(id=r["id"], role=r["role"], kind=r["kind"], content=r["content"] or "",
                                generation_id=r["generation_id"], at=when(r["created_at"]))
                for r in self.rows("SELECT id, role, kind, content, generation_id, created_at FROM chat_messages "
                                   "WHERE conversation_id = :cid ORDER BY id", cid=conversation_id)]
        return self._threads[conversation_id]

    def before_build(self, params, at):
        """The build's conversation up to its spec (tools/cut_off_report.py's
        reading): the newest plan message before the build whose text is the
        build's spec. None when it is not there."""
        cid = params.get("conversation_id")
        spec = (params.get("description") or "").strip() if isinstance(params.get("description"), str) else ""
        if not isinstance(cid, int) or not spec:
            return None
        msgs = [m for m in self.thread(cid) if m.at is None or at is None or m.at <= at]
        at_spec = next((i for i in range(len(msgs) - 1, -1, -1)
                        if msgs[i].kind == "plan" and msgs[i].content.strip() == spec), None)
        return None if at_spec is None else msgs[:at_spec + 1]

    def gate(self, params, at):
        """(gate, inferred, the words the gate measured or None)."""
        thread = self.before_build(params, at)
        recorded = params.get("gate") if isinstance(params.get("gate"), str) else None
        gate = recorded or (chat_store.plan_gate(thread) if thread else None)
        spec = params.get("description") if isinstance(params.get("description"), str) else ""
        words = None
        if gate == chat_store.GATE_PLAN_OFF:
            # A Plan-off turn measures the text of that turn: the user's text
            # message right before the spec it was recorded with.
            if thread and len(thread) >= 2 and thread[-2].role == "user" and thread[-2].kind == "text":
                words = thread[-2].content
            else:
                words = spec
        elif gate == chat_store.GATE_PLANNER_PLAN and thread:
            words = chat_store.plan_words(thread)
        return gate, recorded is None, words

    def generations(self, where, **kw):
        return self.rows(
            "SELECT g.id, g.user_id, g.type, g.created_at, g.model, g.input_params, g.token_usage, g.credits_charged, "
            "g.failure, g.image_count, (g.output IS NULL) AS failed, u.is_admin "
            f"FROM generations g LEFT JOIN users u ON u.id = g.user_id WHERE {where} ORDER BY g.id", **kw)

    def output_summary(self, generation_id):
        """A delivered build's files as names and sizes, its retry flag and its
        verification counts — never the code."""
        rows = self.rows("SELECT output FROM generations WHERE id = :id", id=generation_id)
        out = as_dict(rows[0]["output"]) if rows else {}
        files = [f for f in out.get("files") or [] if isinstance(f, dict) and isinstance(f.get("name"), str)]
        verification = out.get("verification") if isinstance(out.get("verification"), dict) else {}
        return {
            "files": [{"name": f["name"], "bytes": len((f.get("content") or "").encode("utf-8"))} for f in files],
            "retried": bool(verification.get("retried") or out.get("retried")),
            "verification_counts": verification.get("counts"),
        }


def describe(e: Export, g: dict) -> dict:
    """One generation as every output of this tool reads it."""
    params = as_dict(g["input_params"])
    usage = as_dict(g["token_usage"])
    at = when(g["created_at"])
    tier = tier_for_model(g["model"]) or resolve_tier(params.get("model") if isinstance(params.get("model"), str)
                                                      else None)
    spec = params.get("description") if isinstance(params.get("description"), str) else ""
    gate, inferred, words = (None, False, None)
    size = None
    if g["type"] == "script":
        gate, inferred, words = e.gate(params, at)
        if words:
            size = build_size.check_turn(words, tier)
    return {
        "id": g["id"], "at": at, "user_id": g["user_id"], "admin": bool(g["is_admin"]), "type": g["type"],
        "model": g["model"], "tier": tier, "failed": bool(g["failed"]), "failure": g["failure"],
        "credits_charged": g["credits_charged"], "image_count": g["image_count"],
        "eur": usage_cost_usd(g["model"], usage or None) * USD_TO_EUR, "usage": usage, "params": params,
        "spec": spec, "gate": gate, "gate_inferred": inferred, "words": words, "size": size,
    }


def index(rows: "list[dict]", since) -> str:
    out = [f"# Generations that delivered nothing since {since:%Y-%m-%d}", "",
           f"Generated {datetime.utcnow():%Y-%m-%d %H:%M} UTC by backend/tools/failed_generations_export.py "
           f"(read-only). Costs are real API spend at USD_TO_EUR {USD_TO_EUR}.", "",
           f"**{len(rows)} failed, €{sum(r['eur'] for r in rows):.2f}.**", "",
           "| # | When (UTC) | Account | Type | Tier | Cost | Output tokens | Gate | Build anyway | Edit | "
           "Spec chars | Units (spec) | Units (words) | Failure |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        p = r["params"]
        gate = (r["gate"] or "") + (" (inferred)" if r["gate"] and r["gate_inferred"] else "")
        failure = " ".join((r["failure"] or "").split())[:220].replace("|", "\\|")
        tier = TIERS[r["tier"]]["label"] if r["model"] and r["tier"] in TIERS else (r["model"] or "")
        out.append(
            f"| #{r['id']} | {stamp(r['at'])[:16]} | user:{r['user_id']}{' (admin)' if r['admin'] else ''} | "
            f"{r['type']} | {tier} | €{r['eur']:.3f} | {int(r['usage'].get('output_tokens') or 0)} | {gate} | "
            f"{'yes' if p.get('confirm_large') is True else ''} | {'yes' if p.get('edit') else ''} | "
            f"{len(r['spec'])} | {build_size.requirement_units(r['spec']) if r['spec'] else ''} | "
            f"{build_size.requirement_units(r['words']) if r['words'] else ''} | {failure} |")
    return "\n".join(out) + "\n"


def thread_file(e: Export, r: dict) -> str:
    p = r["params"]
    out = [f"# Generation #{r['id']}", "",
           f"- when: {stamp(r['at'])} UTC", f"- account: user:{r['user_id']}{' (admin)' if r['admin'] else ''}",
           f"- type: {r['type']}", f"- model: {r['model']} ({r['tier']})",
           f"- delivered: {'no' if r['failed'] else 'yes'}", f"- credits charged: {r['credits_charged']}",
           f"- cost: €{r['eur']:.3f}", f"- token usage: `{json.dumps(r['usage'], sort_keys=True)}`",
           f"- failure: {r['failure'] or '(none stored)'}",
           f"- input params (without the spec): "
           f"`{json.dumps({k: v for k, v in p.items() if k != 'description'}, sort_keys=True, default=str)}`",
           f"- gate: {r['gate'] or '(unknown)'}{' (inferred from the thread)' if r['gate_inferred'] else ''}"]
    if r["spec"]:
        out.append(f"- spec: {len(r['spec'])} characters, {build_size.requirement_units(r['spec'])} units")
    if r["size"] is not None:
        s = r["size"]
        out.append(f"- size gate on the words it measured: {s.units} units, {s.needed} tokens needed, "
                   f"{s.budget} budget, capacity {s.capacity} units, fits={s.fits}, bigger tier {s.bigger_tier}")
    elif r["type"] == "script":
        out.append("- size gate: nothing measured (a revised or edited plan, or the thread is gone)")
    out += ["", "## The words the size gate measured", "", "```text", r["words"] or "(none)", "```", "",
            "## The spec that was built", "", "```text", r["spec"] or "(none)", "```", ""]
    cid = p.get("conversation_id")
    if isinstance(cid, int):
        msgs = e.thread(cid)
        mine = next((i for i, m in enumerate(msgs) if m.generation_id == r["id"]), None)
        if mine is None:
            upto = [i for i, m in enumerate(msgs) if m.at is None or r["at"] is None or m.at <= r["at"]]
            mine = upto[-1] if upto else len(msgs) - 1
        shown = msgs[:mine + 1 + AFTER_BUILD]
        out += [f"## Conversation {cid} ({len(shown)} of {len(msgs)} messages)", ""]
        for m in shown:
            mark = " ← this generation" if m.generation_id == r["id"] else ""
            gen = f" generation #{m.generation_id}" if m.generation_id else ""
            out += [f"### {m.role} / {m.kind} — {stamp(m.at)}{gen}{mark}", "", "```text", m.content, "```", ""]
    else:
        out += ["## Conversation", "", "(not a chat generation, or its chat was deleted)", ""]
    return "\n".join(out)


def build_record(e: Export, r: dict) -> dict:
    rec = {
        "id": r["id"], "at": stamp(r["at"]), "user_id": r["user_id"], "admin": r["admin"], "tier": r["tier"],
        "model": r["model"], "delivered": not r["failed"], "failure": r["failure"],
        "credits_charged": r["credits_charged"], "eur": round(r["eur"], 4), "usage": r["usage"],
        "gate": r["gate"], "gate_inferred": r["gate_inferred"],
        "confirm_large": r["params"].get("confirm_large") is True, "edit": bool(r["params"].get("edit")),
        "rebuilt_from_plan": bool(r["params"].get("rebuilt_from_plan")),
        "framework": r["params"].get("framework"), "images": r["params"].get("images") or 0,
        "conversation_id": r["params"].get("conversation_id"), "spec": r["spec"], "words": r["words"],
    }
    if not r["failed"]:
        rec.update(e.output_summary(r["id"]))
    return rec


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=os.path.expanduser("~/Desktop/rpforge-failed-generations"),
                    help="a folder outside the repo (default ~/Desktop/rpforge-failed-generations)")
    ap.add_argument("--ids", default=",".join(str(i) for i in DEFAULT_IDS),
                    help="generation ids whose conversations are written out (comma-separated)")
    ap.add_argument("--since", default="2026-09-10", help="how far back INDEX.md and builds.jsonl go (YYYY-MM-DD)")
    args = ap.parse_args()

    out = os.path.realpath(os.path.expanduser(args.out))
    if inside_a_repository(out):
        sys.exit(f"Refusing: {out} is inside a git repository. Pick a folder outside it.")
    ids = sorted({int(x) for x in args.ids.replace(" ", "").split(",") if x})
    since = datetime.strptime(args.since, "%Y-%m-%d")

    from models import engine  # reads DATABASE_URL
    conn = engine.connect()
    if engine.dialect.name == "postgresql":
        conn = conn.execution_options(postgresql_readonly=True)
    try:
        e = Export(conn)
        failed = [describe(e, g) for g in e.generations("g.output IS NULL AND g.created_at >= :since", since=since)]
        builds = [describe(e, g) for g in e.generations("g.type = 'script' AND g.created_at >= :since", since=since)]
        named = [describe(e, g) for i in ids for g in e.generations("g.id = :id", id=i)]
        os.makedirs(os.path.join(out, "threads"), exist_ok=True)
        with open(os.path.join(out, "INDEX.md"), "w", encoding="utf-8") as f:
            f.write(index(failed, since))
        for r in named:
            with open(os.path.join(out, "threads", f"{r['id']}.md"), "w", encoding="utf-8") as f:
                f.write(thread_file(e, r))
        with open(os.path.join(out, "builds.jsonl"), "w", encoding="utf-8") as f:
            for r in builds:
                f.write(json.dumps(build_record(e, r), ensure_ascii=False, default=str) + "\n")
    finally:
        conn.close()
    missing = sorted(set(ids) - {r["id"] for r in named})
    print(f"wrote {out}: {len(failed)} failed generations in INDEX.md, {len(named)} threads, "
          f"{len(builds)} builds in builds.jsonl" + (f"; not found: {missing}" if missing else ""))


if __name__ == "__main__":
    main()
