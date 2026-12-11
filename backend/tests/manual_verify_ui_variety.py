"""Live check of design variety (2026-12-11) — calls the real Anthropic API
through the real chat routes (plan → build on Standard, then Design mode's
"Try another look"), on a throwaway SQLite database with one test account.
Not part of the test_*.py loop: run it by hand.

    cd backend && ANTHROPIC_API_KEY=... python3 tests/manual_verify_ui_variety.py --out <dir>

Three ideas (a QBCore HUD, a 24/7 shop, an ESX garage — the ideas of the
2026-12-03 UI kit check), each planned and built twice on the same account,
then one "Try another look" on the first shop. For every call it prints the
plan's word count, the look (theme / accent / layout), each verification
stage, whether the correction retry ran, the tokens and the cost. A build
passes when every stage passes, no retry ran and it cost at most its 03.12
figure; one over its figure is built once more and both are reported. The
second round passes when each idea gets a theme + layout other than its
first run's. Each delivered resource is written under <out>/<round>-<idea>/,
and with Playwright installed its page is screenshotted in browser-preview
mode at 1920x1080.

`--max-usd` (default 3) is a hard stop over everything recorded in the
ledger (`--ledger`, default <out>/ledger.jsonl), so separate runs (the
"before" builds, run with this script from a main checkout) share one
budget: no call starts unless its worst case still fits.
`--only hud,shop` runs some ideas; `--rounds 1` skips the second round;
`--skip-look` skips "Try another look".
"""
import argparse
import json
import os
import secrets
import sys
from pathlib import Path

os.environ.setdefault("JWT_SECRET", secrets.token_urlsafe(48))
# Plans, builds, rebuilds and Try another look of one account come faster than
# the abuse guard's 10 model calls in 10 minutes (abuse_config.RL_MODEL_MAX).
os.environ.setdefault("RL_MODEL_MAX", "100")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import main  # noqa: E402
import model_tiers  # noqa: E402
import rate_limit  # noqa: E402
from auth import get_current_user  # noqa: E402
from models import Base, Generation, Purchase, User, get_db  # noqa: E402

try:
    import ui_kit  # noqa: E402
except ImportError:          # a checkout from before the kit
    ui_kit = None

IDEAS = {
    "hud": ("QBCore", "A QBCore HUD: health, armor, hunger, thirst and stress, cash and bank, and a speedometer "
                      "with fuel when in a vehicle.", 0.063),
    "shop": ("QBCore", "A 24/7 shop: walk up to the counter, open a menu with food and drinks, add items to a cart "
                       "and pay with cash or bank.", 0.106),
    "garage": ("ESX", "An ESX garage: park your owned vehicles at a garage, see them in a menu with their plate, "
                      "fuel and engine state, and take one out.", 0.173),
}
# The most one call can cost, reserved before it starts: a plan's whole budget
# (8192 output tokens on the planner), a Standard build's (its cost cap,
# model_tiers.build_cost_cap_usd: the first call and the retry share it) and a
# UI job's (model_tiers.ui_first_call_worst_usd + its cost-guarded retry).
WORST = {"plan": 0.15, "build": 0.47, "look": 0.6}


class Stop(Exception):
    """The hard stop: the next call's worst case would pass --max-usd."""


class Ledger:
    def __init__(self, path: Path, max_usd: float):
        self.path, self.max_usd = path, max_usd
        self.spent = sum(json.loads(line)["usd"] for line in path.read_text().splitlines() if line.strip()) \
            if path.exists() else 0.0

    def check(self, kind: str) -> None:
        if self.spent + WORST[kind] > self.max_usd:
            raise Stop(f"STOP: ${self.spent:.3f} spent; a {kind} could cost ${WORST[kind]:.2f} more, over "
                       f"--max-usd {self.max_usd}.")

    def add(self, label: str, usd: float, extra: dict) -> None:
        self.spent += usd
        with self.path.open("a") as f:
            f.write(json.dumps({"label": label, "usd": round(usd, 5), **extra}) + "\n")


def parse_sse(text: str) -> list:
    return [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]


class Account:
    def __init__(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()
        user = User(email="variety@test.io", password_hash="x", credits=500, generations_used=0,
                    email_verified=True)
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id
        # An account that bought credits may plan without the first build's
        # questions ("Plan anyway", first_build.py): the check is of the plan.
        self.db.add(Purchase(id="manual-ui-variety", user_id=user.id, pack="starter", credits_purchased=10,
                             amount=499, currency="eur", payment_status="paid"))
        self.db.commit()

        def override_db():
            yield self.db

        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, self.user_id)
        self.client = TestClient(main.app)

    def reset_limits(self):
        for name in ("generate_user_limiter", "generate_ip_limiter", "api_limiter"):
            limiter = getattr(rate_limit, name, None)
            if limiter is not None:
                limiter.reset()

    def post(self, path: str, body: dict):
        self.reset_limits()
        r = self.client.post(path, json=body)
        if r.status_code != 200:
            sys.exit(f"{path}: HTTP {r.status_code} {r.text[:400]}")
        return parse_sse(r.text)

    def newest(self, gen_type: str) -> Generation:
        self.db.expire_all()
        return (self.db.query(Generation).filter(Generation.user_id == self.user_id, Generation.type == gen_type)
                .order_by(Generation.id.desc()).first())

    def last_id(self) -> int:
        self.db.expire_all()
        row = self.db.query(Generation.id).order_by(Generation.id.desc()).first()
        return row[0] if row else 0

    def spent_since(self, last_id: int) -> "tuple[float, dict]":
        """What every call recorded after `last_id` cost: the questions step,
        the plan, a build and its retry, a UI job and its billing row."""
        self.db.expire_all()
        usd, total = 0.0, {}
        for gen in self.db.query(Generation).filter(Generation.id > last_id).all():
            usage = json.loads(gen.token_usage or "{}")
            usd += model_tiers.usage_cost_usd(gen.model, usage)
            for k, v in usage.items():
                if isinstance(v, (int, float)):
                    total[k] = total.get(k, 0) + v
        return usd, total


def look_of(files) -> "tuple[str, object]":
    if ui_kit is None or not hasattr(ui_kit, "look_of"):
        return "(kit 1: no layouts)", None
    look = ui_kit.look_of(files)
    if look is None:
        return "(no UI kit page)", None
    return look.label(), look


def stages(output: dict) -> "tuple[list[str], bool, bool]":
    report = output.get("verification") or {}
    rows = [f"{s.get('id') or s.get('stage')}: {s.get('status')}" for s in report.get("stages") or []]
    ok = bool(report.get("stages")) and all(s.get("status") != "failed" for s in report["stages"])
    return rows, ok, bool(report.get("retried"))


def save(out: Path, name: str, files: list) -> Path:
    folder = out / name
    for f in files:
        target = folder / f["name"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f["content"], encoding="utf-8")
    return folder


def screenshot(folder: Path) -> str:
    page = next(iter(sorted(folder.rglob("index.html"))), None)
    if page is None:
        return "no index.html"
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return f"open {page} (no Playwright in this Python)"
    png = folder.parent / f"{folder.name}.png"
    with sync_playwright() as p:
        browser = p.chromium.launch()
        tab = browser.new_page(viewport={"width": 1920, "height": 1080})
        tab.goto(page.as_uri())
        tab.wait_for_timeout(1500)
        tab.screenshot(path=str(png))
        browser.close()
    return str(png)


def run_idea(acct: Account, ledger: Ledger, out: Path, key: str, round_no: int) -> dict:
    framework, idea, limit = IDEAS[key]
    conv = acct.client.post("/chat/conversations", json={}).json()["id"]
    ledger.check("plan")
    before = acct.last_id()
    body = {"action": "plan", "text": idea, "framework": framework, "model": "standard"}
    events = acct.post(f"/chat/conversations/{conv}/message", body)
    message = events[-1].get("chat_message") or {}
    if events[-1].get("type") == "done" and message.get("kind") == "questions":
        # The first build's questions: "Plan anyway", as a paying account may.
        events = acct.post(f"/chat/conversations/{conv}/message", {**body, "text": "", "skip_questions": True})
        message = events[-1].get("chat_message") or {}
    plan_usd, plan_usage = acct.spent_since(before)
    ledger.add(f"r{round_no} {key} plan", plan_usd, {"usage": plan_usage})
    if events[-1].get("type") != "done" or message.get("kind") != "plan":
        sys.exit(f"{key}: the plan failed: {events[-1]}")
    plan = message.get("content") or ""
    print(f"\n=== round {round_no} · {key} ({framework}) ===")
    print(f"plan: {len(plan.split())} words, ${plan_usd:.4f}")
    for line in plan.splitlines():
        if line.lstrip("-* ").lower().startswith(("base:", "style:", "variant:", "layout:", "custom:")):
            print(f"  {line.strip()}")
    runs = []
    for attempt in (1, 2):
        ledger.check("build")
        price = model_tiers.TIERS["standard"]["credits"]
        before = acct.last_id()
        events = acct.post(f"/chat/conversations/{conv}/message",
                           {"action": "build", "framework": framework, "model": "standard",
                            "expected_credits": price, **({"fresh": True} if attempt == 2 else {})})
        gen = acct.newest("script")
        usd, usage = acct.spent_since(before)
        ledger.add(f"r{round_no} {key} build{attempt}", usd, {"usage": usage, "generation": gen.id})
        if gen.output is None:
            print(f"build {attempt}: FAILED ({gen.failure}), ${usd:.4f} (not charged)")
            runs.append({"usd": usd, "ok": False, "gen": gen.id})
            if attempt == 1:
                print("  failed: built once more")
            continue
        output = json.loads(gen.output)
        label, look = look_of(output.get("files"))
        rows, ok, retried = stages(output)
        folder = save(out, f"r{round_no}-{key}" + ("" if attempt == 1 else f"-{attempt}"), output["files"])
        print(f"build {attempt}: {label}; retry {'ran' if retried else 'none'}; ${usd:.4f} (limit ${limit:.3f}); "
              f"tokens in {usage.get('input_tokens')} out {usage.get('output_tokens')} "
              f"cache r/w {usage.get('cache_read_input_tokens')}/{usage.get('cache_creation_input_tokens')}")
        print("  stages: " + ", ".join(rows))
        print(f"  files: {folder}; page: {screenshot(folder)}")
        passed = ok and not retried and usd <= limit
        runs.append({"usd": usd, "ok": passed, "look": look, "label": label, "gen": gen.id})
        if passed or attempt == 2:
            break
        why = f"over ${limit:.3f}" if usd > limit else "correction retry ran" if retried else "a stage failed"
        print(f"  {why}: built once more")
    delivered = [r for r in runs if r.get("look") is not None or "label" in r]
    return {"key": key, "plan_words": len(plan.split()), "runs": runs,
            "gen": (delivered or runs)[0]["gen"], "delivered": delivered}


def another_look(acct: Account, ledger: Ledger, out: Path, gen_id: int) -> None:
    info = acct.client.get(f"/generations/{gen_id}/ui").json()
    print(f"\n=== Try another look on generation {gen_id} (now {info.get('look', {}).get('label')}) ===")
    ledger.check("look")
    before = acct.last_id()
    events = acct.post(f"/generations/{gen_id}/ui/redesign",
                       {"note": "", "base_version": info["version"], "expected_credits": info["redesign_credits"],
                        "another_look": True})
    billing = acct.newest("ui_redesign")
    usd, usage = acct.spent_since(before)
    ledger.add("another look", usd, {"usage": usage, "generation": gen_id})
    done = events[-1]
    if done.get("type") != "done":
        print(f"FAILED: {done.get('message')} (${usd:.4f}, not charged)")
        return
    label, _ = look_of(done["files"])
    params = json.loads(billing.input_params or "{}")
    print(f"delivered: {label} (mode {params.get('mode')}); {done.get('credits_charged')} credits; ${usd:.4f}; "
          f"tokens in {usage.get('input_tokens')} out {usage.get('output_tokens')}")
    folder = save(out, "another-look", done["files"])
    print(f"  files: {folder}; page: {screenshot(folder)}")


def main_() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-usd", type=float, default=3.0)
    ap.add_argument("--ledger", help="the spend ledger shared by every run (default <out>/ledger.jsonl)")
    ap.add_argument("--only", default="hud,shop,garage")
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--skip-look", action="store_true")
    args = ap.parse_args()
    if not os.getenv("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set.")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    ledger = Ledger(Path(args.ledger) if args.ledger else out / "ledger.jsonl", args.max_usd)
    print(f"spent so far ${ledger.spent:.3f} of ${args.max_usd}")
    acct = Account()
    keys = [k for k in args.only.split(",") if k in IDEAS]
    results = {}
    # Each idea's second round right after its first: the account's last
    # three UI builds then hold the first round's look, as the check needs.
    stopped = False
    try:
        for key in keys:
            for round_no in range(1, args.rounds + 1):
                results[(round_no, key)] = run_idea(acct, ledger, out, key, round_no)
            if key == "shop" and not args.skip_look and any(r.get("look") is not None
                                                            for r in results[(1, "shop")]["runs"]):
                another_look(acct, ledger, out, results[(1, "shop")]["gen"])
    except Stop as e:
        print(f"\n{e}")
        stopped = True
    print("\n=== summary ===")
    failed = False
    for key in keys:
        if (1, key) not in results:
            print(f"{key}: not run")
            continue
        first = results[(1, key)]["runs"]
        line = f"{key}: round 1 " + " / ".join(f"${r['usd']:.4f}{'' if r['ok'] else ' FAIL'}" for r in first)
        failed |= not any(r["ok"] for r in first)
        if (2, key) in results:
            second = results[(2, key)]["runs"]
            # The looks compared are the delivered ones: a failed build left none.
            d1, d2 = (results[(1, key)]["delivered"] or [{}])[0], (results[(2, key)]["delivered"] or [{}])[0]
            a, b = d1.get("look"), d2.get("look")
            same = a is not None and b is not None and (a.theme, a.variants) == (b.theme, b.variants)
            failed |= same or not any(r["ok"] for r in second)
            line += (f"; round 2 " + " / ".join(f"${r['usd']:.4f}{'' if r['ok'] else ' FAIL'}" for r in second)
                     + f"; looks {d1.get('label')} → {d2.get('label')}{' SAME' if same else ''}")
        print(line)
    print(f"\nspent ${ledger.spent:.4f} of ${args.max_usd} (ledger {ledger.path})")
    return 1 if failed or stopped else 0


if __name__ == "__main__":
    sys.exit(main_())
