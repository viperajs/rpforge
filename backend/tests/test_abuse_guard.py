"""Tests for the abuse guard (2026-11-15): abuse_config, abuse_guard and
their wiring into main (docs/superpowers/specs/2026-11-15-abuse-guard-design.md).

Every model is a Mock that records its calls: a refused request must leave
every one of them uncalled and hold no credits. Nothing here spends money.

Run directly:  python3 tests/test_abuse_guard.py
"""
import ast
import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
from admin_session import trust_admin_session  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, inspect, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import abuse_config as cfg  # noqa: E402
import abuse_guard  # noqa: E402
import ai_generator  # noqa: E402
import fix_input  # noqa: E402
import image_upload  # noqa: E402
import main  # noqa: E402
import model_tiers  # noqa: E402
import rate_limit  # noqa: E402
import retention  # noqa: E402
from auth import get_current_user  # noqa: E402
from models import (  # noqa: E402
    AbuseAlert, AbuseStrike, AccountSuspension, AdminAction, Base, CreditHold, Generation, ModelCall, Purchase,
    SessionLocal, User, get_db, _migrate_abuse_guard,
)


# These suites test the planner. The questions the Plan step asks before a
# vague first plan (first_build.py) have their own suite, test_first_build.py.
_no_questions = mock.patch.object(main, "_plan_gate", return_value=None)


def setUpModule():
    _no_questions.start()


def tearDownModule():
    _no_questions.stop()


ROOT = Path(__file__).resolve().parents[2]
SONNET = "claude-sonnet-5-5"
PLAN_MODEL = "claude-sonnet-4-6"


def make_db():
    """A fresh in-memory database, its session made like models.SessionLocal
    makes the app's (autoflush off): a change the code leaves unflushed is as
    invisible to a later query here as it is in production."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    config = {k: v for k, v in SessionLocal.kw.items() if k != "bind"}
    return sessionmaker(bind=engine, **config)()


def add_user(db, credits=50, email="guard@test.io", admin=False, verified=True, ip=None):
    user = User(email=email, password_hash="x", credits=credits, generations_used=0, email_verified=verified,
                is_admin=admin, signup_ip=ip)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def pay(db, user_id):
    db.add(Purchase(id=f"p_{user_id}_{time.time_ns()}", user_id=user_id,
                    stripe_session_id=f"cs_{user_id}_{time.time_ns()}", pack="starter", credits_purchased=10,
                    credits_granted=10, amount=499, currency="eur", payment_status="paid"))
    db.commit()


def usage_for(eur, model=SONNET):
    """A token usage that model_tiers prices at about `eur` euros."""
    usd = eur / abuse_guard.USD_TO_EUR
    return {"output_tokens": int(round(usd * 1_000_000 / model_tiers.PRICING[model]["output"]))}


def add_gen(db, user_id, gen_type="script", eur=0.0, credits=0, failure=None, ago=timedelta(minutes=5),
            model=SONNET, output=None):
    gen = Generation(user_id=user_id, type=gen_type, input_params="{}", output=output, model=model,
                     token_usage=json.dumps(usage_for(eur, model)) if eur else None, credits_charged=credits,
                     failure=failure, created_at=datetime.utcnow() - ago)
    db.add(gen)
    db.commit()
    return gen


def running_call(db, user_id, kind="free", ip="testclient", ago=timedelta(seconds=30), seen_ago=None):
    """A call still running: started `ago`, its process last heard from
    `seen_ago` ago (None: never since it started)."""
    now = datetime.utcnow()
    db.add(ModelCall(user_id=user_id, ip=ip, endpoint="test", kind=kind, status="admitted",
                     started_at=now - ago, seen_at=None if seen_ago is None else now - seen_ago))
    db.commit()


def ended_calls(db, user_id, n, ip="testclient", ago=timedelta(minutes=1)):
    for _ in range(n):
        now = datetime.utcnow() - ago
        db.add(ModelCall(user_id=user_id, ip=ip, endpoint="test", kind="free", status="admitted",
                         started_at=now, ended_at=now))
    db.commit()


# ── fake models ──────────────────────────────────────────────────────────────

def _result(model):
    return {"title": "Shop", "framework": "QBCore",
            "files": [{"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'"},
                      {"name": "client.lua", "language": "lua", "content": "print(1)"}],
            "truncated": False, "validated": True, "validation_errors": [], "model": model,
            "usage": {"output_tokens": 300}}


async def plan_ok(idea, framework, **kw):
    yield "chunk", "PLAN "
    yield "done", {"prompt": f"PLAN for {idea}", "model": PLAN_MODEL, "usage": {"output_tokens": 50}}


async def build_ok(description, framework, features="", model=None, **kw):
    yield "chunk", "=== fxmanifest.lua ===\n"
    yield "committed", None
    yield "done", _result(model)


async def edit_ok(files, plan, framework, model=None, **kw):
    yield "committed", None
    yield "done", _result(model)


async def build_fail(description, framework, features="", model=None, **kw):
    yield "chunk", "=== fxmanifest.lua ===\n"
    raise ai_generator.UnusableOutputError("the model reached its output token limit",
                                           usage={"output_tokens": 2000}, model=model)


async def build_invalid(description, framework, features="", model=None, **kw):
    yield "chunk", "=== fxmanifest.lua ===\n"
    raise ai_generator.UnusableOutputError("the generated code failed validation — client.lua: use X",
                                           usage={"output_tokens": 2000}, model=model)


async def convert_ok(code, src, dst, model=None, note=""):
    yield "committed", None
    yield "done", {**_result(model), "from_framework": src, "to_framework": dst}


async def fix_ok(files, error, note, framework, model=None, **kw):
    yield "committed", None
    yield "done", {"type": "fix", "summary": "fixed", "files": files, "changes": [], "model": model,
                   "usage": {"output_tokens": 100}}


async def ui_ok(*a, **kw):
    yield "committed", None
    yield "done", {"files": [], "changes": [], "model": SONNET, "usage": {"output_tokens": 10}}


async def never(*a, **kw):  # pragma: no cover - must never run
    raise AssertionError("a model was called")
    yield


STREAMS = {
    "stream_expand_script_prompt": plan_ok, "stream_generate_script": build_ok, "stream_edit_script": edit_ok,
    "stream_convert_script": convert_ok, "stream_fix_script": fix_ok, "stream_ui_edit": ui_ok,
    "stream_ui_redesign": ui_ok, "stream_ui_restyle": ui_ok, "stream_tune_handling": ui_ok,
}
CALLS = ("generate_script", "convert_script", "chat_script", "expand_script_prompt")


def parse_sse(text_body):
    return [json.loads(line[6:]) for line in text_body.splitlines() if line.startswith("data: ")]


FIX_FILES = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n"},
             {"name": "client.lua", "content": "local x = 1\nprint(x)\n"}]


class GuardBase(unittest.TestCase):
    """A fresh database, the app with get_db and the user swapped in, every
    model a recording Mock, and the in-memory per-minute limiters reset."""

    def setUp(self):
        self.db = make_db()
        self.user = add_user(self.db)
        self.uid = self.user.id
        self.current = self.uid

        def override_db():
            try:
                yield self.db
            finally:
                self.db.close()

        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, self.current)
        trust_admin_session(main)
        self.client = TestClient(main.app)
        for limiter in (rate_limit.generate_user_limiter, rate_limit.generate_ip_limiter, rate_limit.api_limiter):
            limiter.reset()
        self.models = {}
        self._patches = []
        for name, fake in STREAMS.items():
            self.models[name] = mock.MagicMock(side_effect=fake)
        for name in CALLS:
            self.models[name] = mock.AsyncMock(side_effect=AssertionError(f"{name} was called"))
        for name, m in self.models.items():
            p = mock.patch.object(main, name, m)
            p.start()
            self._patches.append(p)
        self.alerts = mock.AsyncMock(return_value=True)
        p = mock.patch.object(abuse_guard.email_sender, "send_admin_alert", self.alerts)
        p.start()
        self._patches.append(p)
        env = mock.patch.dict(os.environ, {"PLAN_HOURLY_LIMIT": "1000", "PLAN_DAILY_LIMIT": "1000"})
        env.start()
        self._patches.append(env)

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)
        main.app.dependency_overrides.pop(main.admin_session, None)

    # helpers
    def conv(self):
        r = self.client.post("/chat/conversations", json={})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["id"]

    def send(self, cid=None, **body):
        cid = cid or self.conv()
        return self.client.post(f"/chat/conversations/{cid}/message", json=body)

    def plan(self, text="a shop with three stations", **body):
        return self.send(action="plan", text=text, **body)

    def build(self, text="a shop with three stations", cid=None, **body):
        return self.send(cid, action="build", text=text, expected_credits=1, **body)

    def model_calls(self):
        return sum(m.call_count for m in self.models.values())

    def assert_nothing_ran(self):
        self.assertEqual(self.model_calls(), 0, {k: m.call_count for k, m in self.models.items()})
        self.assertEqual(self.db.query(CreditHold).count(), 0)

    def credits(self, uid=None):
        self.db.expire_all()
        return self.db.get(User, uid or self.uid).credits

    def strikes(self, uid=None):
        self.db.expire_all()
        return self.db.query(AbuseStrike).filter(AbuseStrike.user_id == (uid or self.uid)).all()

    def blocks(self, uid=None):
        self.db.expire_all()
        return self.db.query(AccountSuspension).filter(AccountSuspension.user_id == (uid or self.uid)).all()

    def wait_for_alerts(self, n=1):
        for _ in range(100):
            if self.alerts.await_count >= n:
                return
            time.sleep(0.01)


# ── config ───────────────────────────────────────────────────────────────────

class ConfigTest(unittest.TestCase):
    def test_defaults_without_env(self):
        with mock.patch.dict(os.environ, {s.env: "" for s in cfg.ALL}):
            for s in cfg.ALL:
                self.assertEqual(s.value, s.default, s.env)

    def test_env_overrides_read_at_each_use(self):
        with mock.patch.dict(os.environ, {"CAP_MESSAGE_CHARS": "5000", "FREE_DAILY_BUDGET_EUR": "0.5",
                                          "RL_MODEL_MAX": "4"}):
            self.assertEqual(cfg.CAP_MESSAGE_CHARS.value, 5000)
            self.assertEqual(cfg.FREE_DAILY_BUDGET_EUR.value, 0.5)
            self.assertEqual(cfg.RL_MODEL_MAX.value, 4)

    def test_ceilings_and_bad_values(self):
        with mock.patch.dict(os.environ, {"CAP_MESSAGE_CHARS": "99999", "CAP_FIX_CODE_BYTES": "999999",
                                          "CAP_CONVERT_CHARS": "5", "RL_MODEL_MAX": "ten",
                                          "CAP_SCREENSHOT_BYTES": "99999999"}):
            self.assertEqual(cfg.CAP_MESSAGE_CHARS.value, 6000)
            self.assertEqual(cfg.CAP_FIX_CODE_BYTES.value, 250_000)
            self.assertEqual(cfg.CAP_CONVERT_CHARS.value, cfg.CAP_CONVERT_CHARS.default)  # under its minimum
            self.assertEqual(cfg.RL_MODEL_MAX.value, 10)
            self.assertEqual(cfg.CAP_SCREENSHOT_BYTES.value, image_upload.MAX_UPLOAD_BYTES)

    def test_priced_caps_can_only_go_down(self):
        # The cost-floor math and tests/test_pricing.py assume today's values.
        self.assertEqual(cfg.CAP_FIX_CODE_BYTES.ceiling, fix_input.MAX_CODE_BYTES)
        self.assertEqual(cfg.CAP_FIX_ERROR_CHARS.ceiling, model_tiers.FIX_ERROR_MAX_CHARS)
        self.assertEqual(cfg.CAP_NOTE_CHARS.ceiling, model_tiers.FIX_NOTE_MAX_CHARS)
        self.assertEqual(cfg.CAP_UI_INSTRUCTION_CHARS.ceiling, model_tiers.UI_INSTRUCTION_MAX_CHARS)
        self.assertEqual(cfg.CAP_UI_INSTRUCTIONS_CHARS.ceiling, model_tiers.UI_EDIT_INSTRUCTIONS_MAX_CHARS)
        self.assertEqual(cfg.CAP_SCREENSHOT_BYTES.ceiling, image_upload.MAX_UPLOAD_BYTES)
        for s in (cfg.CAP_FIX_CODE_BYTES, cfg.CAP_FIX_ERROR_CHARS, cfg.CAP_NOTE_CHARS, cfg.CAP_UI_INSTRUCTION_CHARS,
                  cfg.CAP_UI_INSTRUCTIONS_CHARS, cfg.CAP_SCREENSHOT_BYTES):
            self.assertLessEqual(s.default, s.ceiling, s.env)

    def test_convert_cap_stays_in_the_owners_range(self):
        # "p99 x2, but never below 150,000 and never above today's 250,000"
        self.assertGreaterEqual(cfg.CAP_CONVERT_CHARS.default, 150_000)
        self.assertLessEqual(cfg.CAP_CONVERT_CHARS.default, 250_000)
        self.assertEqual(cfg.CAP_CONVERT_CHARS.ceiling, 250_000)
        self.assertEqual(main.MAX_CONVERT_CHARS, 250_000)

    def test_every_setting_is_in_env_example(self):
        example = (ROOT / "backend" / ".env.example").read_text(encoding="utf-8")
        for s in cfg.ALL:
            self.assertIn(s.env, example, f"{s.env} is not documented in backend/.env.example")

    def test_run_ttl_outlives_the_run_ceiling(self):
        self.assertGreaterEqual(abuse_guard.RUN_TTL.total_seconds(), main.RUN_MAX_SECONDS + 300)

    def test_the_budgets_know_plans_and_cancels_by_their_real_names(self):
        # Renamed in chat_store or main, the budgets would quietly stop
        # recognising plans or cancelled runs.
        import chat_store
        self.assertEqual(abuse_guard.PLAN_TYPE, chat_store.PLAN_GENERATION_TYPE)
        self.assertTrue(main._CANCELLED_FAILURE.startswith(abuse_guard.CANCELLED + ":"))

    def test_contact_address(self):
        self.assertEqual(cfg.contact_address("mailto:a@b.co"), "a@b.co")
        self.assertEqual(cfg.contact_address("https://x.y/help"), "https://x.y/help")

    def test_legacy_switch(self):
        with mock.patch.dict(os.environ, {"LEGACY_API": "off"}):
            self.assertTrue(cfg.legacy_api_retired())
        with mock.patch.dict(os.environ, {"LEGACY_API": "on", "RPFORGE_ENV": "production"}):
            self.assertFalse(cfg.legacy_api_retired())
        with mock.patch.dict(os.environ, {"LEGACY_API": "", "RPFORGE_ENV": "development"}):
            self.assertFalse(cfg.legacy_api_retired())
        # Unset: retired in production (2026-11-18 — they were on, and one of
        # them answered for free), on everywhere else.
        with mock.patch.dict(os.environ, {"LEGACY_API": "", "RPFORGE_ENV": "production"}):
            self.assertTrue(cfg.legacy_api_retired())
        with mock.patch.dict(os.environ, {"LEGACY_API": "", "RPFORGE_ENV": "Production "}):
            self.assertTrue(cfg.legacy_api_retired())


class FrontendParityTest(unittest.TestCase):
    def test_page_defaults_equal_the_backend_defaults(self):
        # lib/limits.ts counts to these numbers until GET /limits has answered.
        source = (ROOT / "frontend-react" / "src" / "lib" / "limits.ts").read_text(encoding="utf-8")
        block = re.search(r"export const DEFAULT_LIMITS: InputLimits = \{(.*?)\};", source, re.S).group(1)
        page = {k: int(v.replace("_", "")) for k, v in re.findall(r"(\w+): ([\d_]+)", block)}
        with mock.patch.dict(os.environ, {s.env: "" for s in cfg.ALL}):
            self.assertEqual(page, cfg.limits())


# ── 1. input caps ────────────────────────────────────────────────────────────

class InputCapsTest(GuardBase):
    def test_message_over_the_cap_is_413_with_no_model_call_and_no_hold(self):
        cap = cfg.CAP_MESSAGE_CHARS.value
        r = self.build("x" * (cap + 1))
        self.assertEqual(r.status_code, 413)
        d = r.json()["detail"]
        self.assertEqual((d["error"], d["field"], d["size"], d["limit"]), ("input_too_large", "message", cap + 1, cap))
        self.assertIn("Nothing was charged", d["message"])
        self.assert_nothing_ran()
        self.assertEqual(self.credits(), 50)
        self.assertEqual(self.strikes(), [])  # under twice the cap: no strike

    def test_the_cap_itself_is_fine(self):
        r = self.plan("x" * cfg.CAP_MESSAGE_CHARS.value)
        self.assertEqual(r.status_code, 200, r.text)

    def test_twice_the_cap_is_a_strike_with_everything_logged(self):
        cap = cfg.CAP_MESSAGE_CHARS.value
        with mock.patch.dict(os.environ, {"CLIENT_IP_HEADER": "cf-connecting-ip"}):
            cid = self.conv()
            r = self.client.post(f"/chat/conversations/{cid}/message", headers={"cf-connecting-ip": "203.0.113.9"},
                                 json={"action": "build", "text": "y" * (2 * cap + 1), "expected_credits": 1})
        self.assertEqual(r.status_code, 413)
        [s] = self.strikes()
        self.assertEqual((s.ip, s.endpoint, s.reason, s.field, s.input_size, s.limit_value),
                         ("203.0.113.9", "chat:build", "oversized_input", "message", 2 * cap + 1, cap))
        self.assertIsNotNone(s.created_at)
        self.assert_nothing_ran()

    def test_every_capped_chat_input(self):
        big = lambda field: "z" * (cfg.FIELD_CAPS[field].value + 1)  # noqa: E731
        cases = [
            ({"action": "plan", "text": "a shop", "plan": big("plan")}, "plan"),
            ({"action": "build", "plan": big("plan"), "expected_credits": 1}, "plan"),
            ({"action": "convert", "code": big("convert_code"), "from_framework": "ESX", "framework": "QBCore"},
             "convert_code"),
            ({"action": "convert", "code": "print(1)", "text": big("note"), "from_framework": "ESX",
              "framework": "QBCore"}, "note"),
            ({"action": "fix", "files": FIX_FILES, "error_text": big("fix_error")}, "fix_error"),
            ({"action": "fix", "files": FIX_FILES, "error_text": "SCRIPT ERROR: x", "text": big("note")}, "note"),
        ]
        for body, field in cases:
            with self.subTest(field=field, action=body["action"]):
                r = self.send(**body)
                self.assertEqual(r.status_code, 413, r.text)
                self.assertEqual(r.json()["detail"]["field"], field)
        self.assert_nothing_ran()
        self.assertEqual(self.credits(), 50)

    def test_fix_code_over_the_cap_keeps_fix_inputs_own_413(self):
        files = FIX_FILES + [{"name": "big.lua", "content": "-- " + "x" * fix_input.MAX_CODE_BYTES}]
        r = self.send(action="fix", files=files, error_text="SCRIPT ERROR: x")
        self.assertEqual(r.status_code, 413)
        self.assertEqual(r.json()["detail"]["error"], "too_large")  # names the biggest files
        self.assertEqual(self.strikes(), [])
        huge = FIX_FILES + [{"name": "big.lua", "content": "-- " + "x" * (2 * fix_input.MAX_CODE_BYTES)}]
        self.assertEqual(self.send(action="fix", files=huge, error_text="SCRIPT ERROR: x").status_code, 413)
        self.assertEqual([s.field for s in self.strikes()], ["fix_code"])
        self.assert_nothing_ran()

    def test_design_mode_words(self):
        element = {"selector": "#buy", "tag": "button"}
        over = "w" * (cfg.CAP_UI_INSTRUCTION_CHARS.value + 1)
        r = self.client.post("/generations/999/ui/edit", json={"instruction": over, "element": element,
                                                               "base_version": 1})
        self.assertEqual((r.status_code, r.json()["detail"]["field"]), (413, "ui_instruction"))
        pins = [{"element": element, "instruction": "v" * 1500} for _ in range(3)]
        r = self.client.post("/generations/999/ui/edit", json={"pins": pins, "base_version": 1})
        self.assertEqual((r.status_code, r.json()["detail"]["field"]), (413, "ui_instructions"))
        r = self.client.post("/generations/999/ui/redesign", json={"note": over, "base_version": 1})
        self.assertEqual((r.status_code, r.json()["detail"]["field"]), (413, "ui_instruction"))
        self.assert_nothing_ran()

    def test_legacy_endpoints(self):
        cap = cfg.CAP_MESSAGE_CHARS.value
        cases = [
            ("/generate/script", {"description": "d" * (cap + 1), "framework": "QBCore"}, "message"),
            ("/generate/script/stream", {"description": "d" * (cap + 1), "framework": "QBCore"}, "message"),
            ("/generate/convert", {"code": "c" * (cfg.CAP_CONVERT_CHARS.value + 1), "from_framework": "ESX",
                                   "to_framework": "QBCore"}, "convert_code"),
            ("/convert/stream", {"code": "c" * (cfg.CAP_CONVERT_CHARS.value + 1), "from_framework": "ESX",
                                 "to_framework": "QBCore"}, "convert_code"),
            ("/generate/expand-prompt", {"idea": "i" * (cap + 1)}, "message"),
            ("/generate/script/chat", {"framework": "QBCore", "messages": [
                {"role": "user", "content": "m" * 8000}] * 4}, "chat_history"),
        ]
        for path, body, field in cases:
            with self.subTest(path=path):
                r = self.client.post(path, json=body)
                self.assertEqual(r.status_code, 413, r.text)
                self.assertEqual(r.json()["detail"]["field"], field)
        self.assert_nothing_ran()

    def test_a_cap_lowered_by_env_applies(self):
        with mock.patch.dict(os.environ, {"CAP_MESSAGE_CHARS": "200"}):
            r = self.plan("p" * 201)
            self.assertEqual(r.json()["detail"]["limit"], 200)
            self.assertEqual(self.client.get("/limits").json()["message_chars"], 200)

    def test_admin_gets_the_413_but_never_a_strike(self):
        self.db.get(User, self.uid).is_admin = True
        self.db.commit()
        for _ in range(4):
            r = self.build("a" * (3 * cfg.CAP_MESSAGE_CHARS.value))
            self.assertEqual(r.status_code, 413)
        self.assertEqual(self.strikes(), [])
        self.assertEqual(self.blocks(), [])

    def test_the_legacy_prompt_builder_keeps_its_4000_character_idea(self):
        # Its idea was 4,000 characters at most before the guard; the guard's
        # message cap (6,000) must not widen it.
        r = self.client.post("/generate/expand-prompt", json={"idea": "i" * 4001})
        self.assertEqual(r.status_code, 413, r.text)
        self.assertEqual((r.json()["detail"]["field"], r.json()["detail"]["limit"]), ("message", 4000))
        self.assertEqual(self.strikes(), [])
        self.client.post("/generate/expand-prompt", json={"idea": "i" * 8001})  # twice its own cap
        self.assertEqual([s.limit_value for s in self.strikes()], [4000])
        self.assert_nothing_ran()

    def test_a_lowered_screenshot_cap_never_reads_as_the_size(self):
        # 2 MB + 1 byte had read "That image is 2.0 MB — a screenshot can be up to 2.0 MB."
        with mock.patch.dict(os.environ, {"CAP_SCREENSHOT_BYTES": str(2 * 1024 * 1024)}):
            r = self.client.post("/uploads/images",
                                 files={"file": ("shot.png", b"\x89PNG" + b"0" * (2 * 1024 * 1024 - 3), "image/png")})
        self.assertEqual(r.status_code, 413)
        self.assertEqual(r.json()["detail"]["message"], "That image is 2.1 MB — a screenshot can be up to 2.0 MB.")


class AdmissionLockTest(GuardBase):
    """Admissions of one account are serialized across workers and instances:
    the account's row is locked first (Postgres; SQLite has no row locks and
    runs one process, whose event loop admits one call at a time), and the
    lock never outlives the admission."""

    def test_the_account_is_locked_on_postgres_before_anything_is_counted(self):
        from sqlalchemy import event
        from sqlalchemy.dialects import postgresql
        self.assertIn("FOR UPDATE", str(abuse_guard._account_lock(7).compile(dialect=postgresql.dialect())))
        statements = []
        engine = self.db.get_bind()
        record = lambda conn, cursor, statement, *a: statements.append(statement)  # noqa: E731
        event.listen(engine, "before_cursor_execute", record)
        try:
            abuse_guard.Admission(self.db, None, self.db.get(User, self.uid)).admit("chat:build", "paid")
        finally:
            event.remove(engine, "before_cursor_execute", record)
        first = statements[0].lower()
        self.assertTrue(first.startswith("select users.id") and "from users" in first, statements[:2])

    def test_a_refused_admission_ends_its_transaction(self):
        # A 429 is sent before the request's session closes; on Postgres the
        # account's row stayed locked meanwhile, and this process's event loop
        # (which runs every request's database calls) could wait on it.
        running_call(self.db, self.uid, kind="paid")
        adm = abuse_guard.Admission(self.db, None, self.db.get(User, self.uid))
        with self.assertRaises(main.HTTPException) as refused:
            adm.admit("chat:build", "paid")
        self.assertEqual(refused.exception.detail["error"], "one_at_a_time")
        self.assertFalse(self.db.in_transaction())


# ── 4. strikes and suspension ───────────────────────────────────────────────

class StrikeSuspendTest(GuardBase):
    def oversize(self):
        return self.build("s" * (2 * cfg.CAP_MESSAGE_CHARS.value + 1))

    def test_three_strikes_suspend_and_the_fourth_request_is_403(self):
        admin_email = add_user(self.db, email="owner@test.io", admin=True).email
        for _ in range(3):
            self.assertEqual(self.oversize().status_code, 413)
        [block] = self.blocks()
        self.assertEqual(block.status, "suspended")
        self.assertAlmostEqual((block.ends_at - block.created_at).total_seconds(), 24 * 3600, delta=5)
        self.assertEqual({s.suspension_id for s in self.strikes()}, {block.id})
        r = self.plan()
        self.assertEqual(r.status_code, 403)
        d = r.json()["detail"]
        self.assertEqual(d["error"], "account_suspended")
        self.assertEqual(d["contact"], cfg.ABUSE_CONTACT_URL.value)
        self.assertIn(cfg.contact_address(), d["message"])
        self.assertIn("your credits are kept", d["message"])
        self.assertIsNotNone(d["until"])
        self.assert_nothing_ran()
        # login still works, nothing else is touched
        self.assertEqual(self.client.get("/auth/me").status_code, 200)
        self.assertEqual(self.client.get("/credits/packs").status_code, 200)
        self.assertEqual(self.client.get("/chat/conversations").status_code, 200)
        self.assertEqual(self.credits(), 50)
        # the admin heard about it
        self.wait_for_alerts()
        to, subject, body = self.alerts.await_args.args
        self.assertEqual(to, admin_email)
        self.assertIn(f"#{self.uid}", subject)
        self.assertIn("strikes", body)
        self.assertEqual(self.db.query(AbuseAlert).filter(AbuseAlert.kind == "suspended").count(), 1)

    def test_alert_recipients_from_env(self):
        with mock.patch.dict(os.environ, {"ABUSE_ALERT_EMAILS": "a@x.io, b@x.io"}):
            for _ in range(3):
                self.oversize()
            self.wait_for_alerts(2)
        self.assertEqual(sorted(c.args[0] for c in self.alerts.await_args_list), ["a@x.io", "b@x.io"])

    def test_two_strikes_do_not_suspend(self):
        for _ in range(2):
            self.oversize()
        self.assertEqual(self.blocks(), [])
        self.assertEqual(self.plan().status_code, 200)

    def test_old_and_cleared_strikes_do_not_count(self):
        now = datetime.utcnow()
        self.db.add(AbuseStrike(user_id=self.uid, endpoint="x", reason="oversized_input",
                                created_at=now - timedelta(hours=25)))
        self.db.add(AbuseStrike(user_id=self.uid, endpoint="x", reason="oversized_input", created_at=now,
                                cleared_at=now, cleared_by=1))
        self.db.commit()
        for _ in range(2):
            self.oversize()
        self.assertEqual(self.blocks(), [])

    def test_the_suspension_ends_and_its_strikes_are_spent(self):
        for _ in range(3):
            self.oversize()
        [block] = self.blocks()
        block.ends_at = datetime.utcnow() - timedelta(seconds=1)
        self.db.commit()
        self.assertEqual(self.plan().status_code, 200)
        self.oversize()  # one fresh strike: no new suspension
        self.assertEqual(len(self.blocks()), 1)

    def test_a_second_suspension_within_30_days_waits_for_an_admin(self):
        add_user(self.db, email="owner@test.io", admin=True)
        past = datetime.utcnow() - timedelta(days=10)
        self.db.add(AccountSuspension(user_id=self.uid, status="suspended", created_at=past,
                                      ends_at=past + timedelta(hours=24)))
        self.db.commit()
        for _ in range(3):
            self.oversize()
        newest = sorted(self.blocks(), key=lambda b: b.id)[-1]
        self.assertEqual(newest.status, "banned_pending_review")
        self.assertIsNone(newest.ends_at)
        r = self.plan()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (403, "account_under_review"))
        self.assertIsNone(r.json()["detail"]["until"])
        self.wait_for_alerts()
        self.assertIn("review", self.alerts.await_args.args[1])

    def test_a_suspension_older_than_30_days_is_not_a_repeat(self):
        past = datetime.utcnow() - timedelta(days=31)
        self.db.add(AccountSuspension(user_id=self.uid, status="suspended", created_at=past,
                                      ends_at=past + timedelta(hours=24)))
        self.db.commit()
        for _ in range(3):
            self.oversize()
        self.assertEqual(sorted(self.blocks(), key=lambda b: b.id)[-1].status, "suspended")

    def test_credits_are_never_touched(self):
        before = self.credits()
        for _ in range(6):
            self.oversize()
        self.assertEqual(self.credits(), before)


# ── 3. rate limits ───────────────────────────────────────────────────────────

class RateLimitTest(GuardBase):
    def test_the_eleventh_call_in_ten_minutes_is_429(self):
        for i in range(10):
            self.assertEqual(self.plan(f"idea number {i}").status_code, 200)
        r = self.plan("one more idea")
        self.assertEqual(r.status_code, 429)
        d = r.json()["detail"]
        self.assertEqual(d["error"], "rate_limited")
        self.assertEqual(d["scope"], "all")  # the window counts plans and paid runs alike
        self.assertTrue(0 < d["retry_after"] <= 600)
        self.assertEqual(r.headers["Retry-After"], str(d["retry_after"]))
        self.assertIn("Nothing was charged", d["message"])
        self.assertEqual(self.models["stream_expand_script_prompt"].call_count, 10)

    def test_the_window_is_per_network_too(self):
        other = add_user(self.db, email="other@test.io")
        ended_calls(self.db, other.id, 10)
        r = self.plan()
        self.assertEqual(r.status_code, 429)
        self.assertIn("network", r.json()["detail"]["message"])

    def test_calls_older_than_the_window_do_not_count(self):
        ended_calls(self.db, self.uid, 10, ago=timedelta(minutes=11))
        self.assertEqual(self.plan().status_code, 200)

    def test_a_refused_build_gives_its_call_back(self):
        self.db.get(User, self.uid).credits = 0
        self.db.commit()
        self.assertEqual(self.build().status_code, 402)
        self.assertEqual(self.db.query(ModelCall).filter(ModelCall.status == "admitted").count(), 0)

    def test_three_running_calls(self):
        for _ in range(3):
            running_call(self.db, self.uid)
        r = self.plan()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (429, "too_many_running"))
        self.assertEqual(r.json()["detail"]["scope"], "all")
        self.assert_nothing_ran()

    def test_three_running_calls_from_the_network(self):
        other = add_user(self.db, email="other@test.io")
        for _ in range(3):
            running_call(self.db, other.id)
        r = self.plan()
        self.assertEqual(r.status_code, 429)
        self.assertIn("network", r.json()["detail"]["message"])

    def test_one_paid_run_at_a_time(self):
        running_call(self.db, self.uid, kind="paid")
        r = self.build()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (429, "one_at_a_time"))
        self.assertEqual(r.json()["detail"]["scope"], "paid")  # it stops paid runs, never plans
        self.assertEqual(self.plan().status_code, 200)  # a plan is not a paid run

    def test_a_call_a_dead_process_left_running_stops_counting(self):
        # A deploy killed the run 6 minutes ago: its process stopped saying it
        # is alive, although the run started only 10 minutes ago.
        running_call(self.db, self.uid, kind="paid", ago=timedelta(minutes=10), seen_ago=timedelta(minutes=6))
        self.assertEqual(self.build().status_code, 200)

    def test_a_call_never_heard_from_stops_counting_too(self):
        running_call(self.db, self.uid, kind="paid", ago=timedelta(minutes=6))
        self.assertEqual(self.build().status_code, 200)

    def test_a_long_run_that_is_still_alive_keeps_its_slot(self):
        running_call(self.db, self.uid, kind="paid", ago=timedelta(minutes=40), seen_ago=timedelta(seconds=30))
        self.assertEqual(self.build().json()["detail"]["error"], "one_at_a_time")

    def test_no_call_counts_past_the_longest_run(self):
        running_call(self.db, self.uid, kind="paid", ago=abuse_guard.RUN_TTL + timedelta(minutes=1),
                     seen_ago=timedelta(seconds=30))
        self.assertEqual(self.build().status_code, 200)

    def test_twenty_rate_limited_requests_are_one_strike(self):
        # The old per-minute flood limiter (30 a minute) stands in front of the
        # guard; this test sends more than that in a few seconds.
        for limiter in (rate_limit.generate_user_limiter, rate_limit.generate_ip_limiter):
            self.addCleanup(setattr, limiter, "limit", limiter.limit)
            limiter.limit = 1000
        with mock.patch.dict(os.environ, {"RL_MODEL_MAX": "1"}):
            self.assertEqual(self.plan().status_code, 200)
            for _ in range(19):
                self.assertEqual(self.plan().status_code, 429)
            self.assertEqual(self.strikes(), [])
            self.assertEqual(self.plan().status_code, 429)
            [s] = self.strikes()
            self.assertEqual((s.reason, s.input_size, s.limit_value), ("rate_limited", 20, 20))
            for _ in range(40):
                self.plan()
        self.assertEqual(len(self.strikes()), 3)
        self.assertEqual(self.blocks()[0].status, "suspended")
        self.assertEqual(self.plan().status_code, 403)

    def test_concurrency_refusals_are_never_strikes(self):
        for _ in range(3):
            running_call(self.db, self.uid)
        for _ in range(25):
            self.assertEqual(self.plan().status_code, 429)
        self.assertEqual(self.strikes(), [])


class CallEndTest(GuardBase):
    def calls(self):
        self.db.expire_all()
        return self.db.query(ModelCall).filter(ModelCall.status == "admitted").all()

    def test_a_plan_ends_its_call_with_the_stream(self):
        r = self.plan()
        self.assertEqual(parse_sse(r.text)[-1]["type"], "done")
        [call] = self.calls()
        self.assertEqual((call.endpoint, call.kind), ("chat:plan", "free"))
        self.assertIsNotNone(call.ended_at)

    def test_a_build_ends_its_call_with_its_run(self):
        r = self.build()
        self.assertEqual(parse_sse(r.text)[-1]["type"], "done")
        [call] = self.calls()
        self.assertEqual((call.endpoint, call.kind), ("chat:build", "paid"))
        self.assertIsNotNone(call.ended_at)
        # and the next build is not held up by it
        self.assertEqual(self.build(cid=None).status_code, 200)

    def test_a_failed_build_ends_its_call(self):
        self.models["stream_generate_script"].side_effect = build_fail
        r = self.build()
        self.assertEqual(parse_sse(r.text)[-1]["type"], "error")
        [call] = self.calls()
        self.assertIsNotNone(call.ended_at)

    def test_a_body_never_read_ends_its_call(self):
        adm = abuse_guard.Admission(self.db, SimpleNamespace(headers={}, client=SimpleNamespace(host="1.2.3.4")),
                                    self.db.get(User, self.uid))
        adm.admit("test", "paid")
        relay = main._sse_response(never(), main._stream_session(self.db), self.uid, "script", {}, 0,
                                   admission=adm)
        adm.finish("ok")  # the response ended: the run holds the call
        self.assertIsNone(self.calls()[0].ended_at)
        asyncio.run(relay.aclose())
        self.assertIsNotNone(self.calls()[0].ended_at)

    def test_a_run_left_before_its_commit_point_holds_its_call_until_it_ends(self):
        """A chat run is a job of the server's own (2026-11-30): a client
        that leaves while the code is being written ends nothing, so the
        call stays the run's until the run ends."""
        from stream_client import Pipeline, asgi_post, settle
        pipe = Pipeline(pause=("writing",))
        self.models["stream_generate_script"].side_effect = pipe.events
        cid = self.conv()
        seen = {}

        async def go():
            received, call, _ = await asgi_post(main.app, f"/chat/conversations/{cid}/message",
                                                {"action": "build", "text": "a shop", "expected_credits": 1},
                                                until=lambda got: len(got) >= 1)
            await call
            seen["during"] = self.calls()[0].ended_at
            pipe.release()
            await settle()
        asyncio.run(go())
        self.assertFalse(pipe.cancelled)
        self.assertIsNone(seen["during"])
        [row] = self.calls()
        self.assertIsNotNone(row.ended_at)
        self.assertEqual(self.credits(), 49)  # delivered, and charged once

    def test_a_run_its_owner_stopped_ends_its_call(self):
        from stream_client import Pipeline, asgi_post, settle
        pipe = Pipeline(pause=("writing",))
        self.models["stream_generate_script"].side_effect = pipe.events
        cid = self.conv()

        async def go():
            received, call, _ = await asgi_post(main.app, f"/chat/conversations/{cid}/message",
                                                {"action": "build", "text": "a shop", "expected_credits": 1},
                                                until=lambda got: len(got) >= 1)
            await call
            self.assertTrue(main.generation_jobs.get(cid).stop())
            await settle()
        asyncio.run(go())
        self.assertTrue(pipe.cancelled)
        [row] = self.calls()
        self.assertIsNotNone(row.ended_at)
        self.assertEqual(self.credits(), 50)  # refunded, as always

    def test_a_run_left_after_its_commit_point_keeps_its_slot_until_it_ends(self):
        from stream_client import Pipeline, asgi_post, settle
        pipe = Pipeline(pause=("checks",))
        self.models["stream_generate_script"].side_effect = pipe.events
        cid = self.conv()
        paid_running = {}

        async def go():
            received, call, release = await asgi_post(
                main.app, f"/chat/conversations/{cid}/message",
                {"action": "build", "text": "a shop", "expected_credits": 1},
                until=lambda got: any('"committed"' in e for e in got), how="send")
            release()
            await call  # the client is gone; the run goes on at its checks
            paid_running["during"] = abuse_guard.running(self.db, abuse_guard.utcnow(), user_id=self.uid,
                                                         kind="paid")
            pipe.release()
            await settle()
            paid_running["after"] = abuse_guard.running(self.db, abuse_guard.utcnow(), user_id=self.uid,
                                                        kind="paid")
        asyncio.run(go())
        self.assertEqual(paid_running, {"during": 1, "after": 0})

    def test_a_running_call_says_it_is_alive_until_its_run_ends(self):
        from stream_client import Pipeline, asgi_post, settle
        pipe = Pipeline(pause=("checks",))
        self.models["stream_generate_script"].side_effect = pipe.events
        cid = self.conv()
        seen = []

        async def go():
            with mock.patch.object(abuse_guard, "HEARTBEAT_SECONDS", 0.05):
                received, call, release = await asgi_post(
                    main.app, f"/chat/conversations/{cid}/message",
                    {"action": "build", "text": "a shop", "expected_credits": 1},
                    until=lambda got: any('"committed"' in e for e in got))
                release()
                await call
                for _ in range(3):
                    await asyncio.sleep(0.15)
                    [row] = self.calls()
                    seen.append(row.seen_at)
                pipe.release()
                await settle()
        asyncio.run(go())
        self.assertTrue(all(seen), seen)
        self.assertLess(seen[0], seen[-1])  # it kept saying so while the run went on
        [row] = self.calls()
        self.assertIsNotNone(row.ended_at)
        self.assertEqual(abuse_guard._BEATS, set())  # and stopped with the run

    def test_only_a_request_through_model_admission_beats(self):
        # model_admission is what always ends the call; an Admission made by
        # hand (the suites that call a route directly) must not leave a beat
        # running that nothing will stop.
        async def go():
            adm = abuse_guard.Admission(self.db, None, self.db.get(User, self.uid))
            adm.admit("test", "paid")
            return len(abuse_guard._BEATS)
        self.assertEqual(asyncio.run(go()), 0)

    def test_a_beat_never_outlives_the_longest_run(self):
        # A call whose end never comes (a body dropped without its close) must
        # not beat for ever: its beat stops at RUN_TTL, as the counting does.
        async def go():
            with mock.patch.object(abuse_guard, "HEARTBEAT_SECONDS", 0.01), \
                    mock.patch.object(abuse_guard, "RUN_TTL", timedelta(milliseconds=50)):
                adm = abuse_guard.Admission(self.db, None, self.db.get(User, self.uid))
                adm.beats = True
                adm.admit("test", "paid")
                await asyncio.wait_for(asyncio.gather(*abuse_guard._BEATS), timeout=2)
        asyncio.run(go())
        self.assertEqual(abuse_guard._BEATS, set())


# ── 2. budgets ───────────────────────────────────────────────────────────────

class BudgetTest(GuardBase):
    def test_free_spend_over_the_budget_stops_plans(self):
        pay(self.db, self.uid)
        add_gen(self.db, self.uid, "chat_plan", eur=0.31, ago=timedelta(hours=2))
        r = self.plan()
        self.assertEqual(r.status_code, 429)
        d = r.json()["detail"]
        self.assertEqual(d["error"], "free_budget")
        self.assertEqual(d["scope"], "free")  # its builds go on
        self.assertAlmostEqual(d["retry_after"], 22 * 3600, delta=60)
        self.assertIn("Plan off", d["message"])
        self.assert_nothing_ran()
        self.assertEqual(self.build().status_code, 200)

    def test_a_never_paid_account_is_told_its_builds_are_paused_too(self):
        add_gen(self.db, self.uid, "chat_plan", eur=0.31, ago=timedelta(hours=2))
        r = self.plan()
        d = r.json()["detail"]
        self.assertEqual((r.status_code, d["error"], d["scope"]), (429, "free_budget", "all"))
        self.assertNotIn("Plan off", d["message"])  # a build would be refused as well
        self.assertIn("buy credits", d["message"])
        self.assertEqual(self.build().json()["detail"]["error"], "free_budget")

    def test_a_paying_accounts_failed_runs_leave_its_plans_alone(self):
        # Refunded failures of a paying account have their own budget; one
        # expensive one must not pause its free Plan step for a day.
        pay(self.db, self.uid)
        add_gen(self.db, self.uid, "script", eur=1.20, failure="truncated: cut off at its budget",
                model="claude-opus-5-5")
        self.assertEqual(self.plan().status_code, 200)

    def test_a_paying_accounts_plans_still_count(self):
        pay(self.db, self.uid)
        add_gen(self.db, self.uid, "script", eur=1.20, failure="truncated: cut off")
        add_gen(self.db, self.uid, "chat_plan", eur=0.31)
        self.assertEqual(self.plan().json()["detail"]["error"], "free_budget")

    def test_spend_older_than_the_window_does_not_count(self):
        add_gen(self.db, self.uid, "chat_plan", eur=5.0, ago=timedelta(hours=25))
        self.assertEqual(self.plan().status_code, 200)

    def test_failed_builds_count_toward_free_spend(self):
        add_gen(self.db, self.uid, "script", eur=0.40, failure="truncated: cut off")
        self.assertEqual(self.plan().status_code, 429)

    def test_paid_builds_still_work_for_a_paying_account(self):
        pay(self.db, self.uid)
        add_gen(self.db, self.uid, "chat_plan", eur=0.50)
        self.assertEqual(self.plan().status_code, 429)
        r = self.build()
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(parse_sse(r.text)[-1]["type"], "done")

    def test_a_never_paid_account_over_the_free_budget_cannot_start_paid_runs(self):
        add_gen(self.db, self.uid, "script", eur=0.31, failure="truncated: cut off")
        r = self.build()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (429, "free_budget"))
        self.assertEqual(r.json()["detail"]["scope"], "all")  # its plans are over the same budget
        self.assertIn("buy credits", r.json()["detail"]["message"])
        self.assert_nothing_ran()
        pay(self.db, self.uid)  # buying lifts it: the refunded budget applies now
        self.assertEqual(self.build().status_code, 200)

    def test_a_trial_or_an_admin_grant_counts_as_paid(self):
        add_gen(self.db, self.uid, "script", eur=0.31, failure="truncated: cut off")
        user = self.db.get(User, self.uid)
        user.trial_granted_at = datetime.utcnow()
        self.db.commit()
        self.assertEqual(self.build().status_code, 200)
        other = add_user(self.db, email="granted@test.io")
        self.db.add(AdminAction(actor_id=1, target_user_id=other.id, action="add_credits", amount=5))
        self.db.commit()
        self.assertTrue(abuse_guard.has_paid(self.db, other))

    def test_a_paying_account_over_the_refunded_budget(self):
        pay(self.db, self.uid)
        add_user(self.db, email="owner@test.io", admin=True)
        for _ in range(4):
            add_gen(self.db, self.uid, "script", eur=0.80, failure="truncated: cut off")
        r = self.build()
        d = r.json()["detail"]
        self.assertEqual((r.status_code, d["error"]), (429, "refunded_budget"))
        self.assertEqual(d["scope"], "paid")
        self.assertIn("credits are untouched", d["message"])
        self.assertEqual(self.build().status_code, 429)
        self.wait_for_alerts()
        time.sleep(0.05)
        self.assertEqual(self.alerts.await_count, 1)  # one email a window
        self.assertEqual(self.strikes(), [])          # never a strike
        self.assertEqual(self.credits(), 50)
        self.assert_nothing_ran()
        self.assertEqual(self.plan().status_code, 200)  # its plans are not refunded runs

    def test_cancelled_runs_count(self):
        pay(self.db, self.uid)
        limit = cfg.FREE_CANCELS_PER_DAY.value
        for _ in range(limit - 1):
            add_gen(self.db, self.uid, "script", failure=main._CANCELLED_FAILURE)
        self.assertEqual(self.build().status_code, 200)
        add_gen(self.db, self.uid, "script", failure=main._CANCELLED_FAILURE)
        r = self.build()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (429, "cancel_limit"))
        self.assertEqual(r.json()["detail"]["scope"], "paid")
        self.assertEqual(self.strikes(), [])

    def test_cancelled_runs_count_toward_the_budgets(self):
        add_gen(self.db, self.uid, "script", eur=0.31, failure=main._CANCELLED_FAILURE)
        self.assertEqual(self.plan().status_code, 429)

    def test_frees_at(self):
        now = datetime.utcnow()
        rows = [(now - timedelta(hours=20), 0.2), (now - timedelta(hours=10), 0.2)]
        self.assertEqual(abuse_guard.frees_at(rows, 0.3), rows[0][0] + timedelta(hours=24))
        self.assertIsNone(abuse_guard.frees_at([], 0.0))


class LegacyQuestionTest(GuardBase):
    """/generate/script/chat where it stays on (development, LEGACY_API=on):
    an answer that is no resource — a "question" — called the model like any
    other. Until 2026-11-18 its hold was refunded and nothing was written: no
    row, so nothing on the budgets and nothing in /admin/costs, and an account
    that kept its one credit got answers of up to a whole output budget free."""

    QUESTION = {"framework": "QBCore", "messages": [{"role": "user", "content": "What is the capital of France?"}]}

    def ask(self, eur=0.12):
        usage = usage_for(eur)
        self.models["chat_script"].side_effect = None
        self.models["chat_script"].return_value = {"type": "question", "text": "Paris.", "usage": usage,
                                                   "model": SONNET}
        return self.client.post("/generate/script/chat", json=self.QUESTION), usage

    def rows(self):
        self.db.expire_all()
        return self.db.query(Generation).filter(Generation.user_id == self.uid).all()

    def test_a_question_charges_nothing_and_is_on_record_with_what_it_cost(self):
        r, usage = self.ask()
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual((body["type"], body["text"], body["credits_charged"]), ("question", "Paris.", 0))
        self.assertEqual(self.credits(), 50)
        self.assertEqual(self.db.query(CreditHold).filter(CreditHold.status == "held").count(), 0)
        self.assertEqual([h.status for h in self.db.query(CreditHold).all()], ["released"])
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row.type, row.output, row.credits_charged, row.model), ("script", None, 0, SONNET))
        self.assertEqual(json.loads(row.token_usage), usage)
        self.assertTrue(row.failure.startswith("question:"), row.failure)
        self.assertNotIn("Paris", row.failure)  # the answer itself is never stored

    def test_questions_move_the_budget_of_an_account_that_never_paid(self):
        now = abuse_guard.utcnow()
        self.assertEqual(abuse_guard.spend(self.db, self.uid, now).free_eur, 0)
        self.ask(eur=0.20)
        sp = abuse_guard.spend(self.db, self.uid, abuse_guard.utcnow())
        self.assertAlmostEqual(sp.free_eur, 0.20, places=2)
        r, _ = self.ask(eur=0.20)           # 0.20 < the 0.30 budget: this one still runs
        self.assertEqual(r.status_code, 200, r.text)
        calls = self.models["chat_script"].await_count
        r, _ = self.ask()                   # 0.40 spent: the budget stops the third
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (429, "free_budget"))
        self.assertEqual(self.models["chat_script"].await_count, calls)
        self.assertEqual(len(self.rows()), 2)
        self.assertEqual(self.credits(), 50)

    def test_questions_move_a_paying_accounts_refunded_budget(self):
        pay(self.db, self.uid)
        self.ask(eur=1.60)
        self.ask(eur=1.60)
        sp = abuse_guard.spend(self.db, self.uid, abuse_guard.utcnow())
        self.assertAlmostEqual(sp.refunded_eur, 3.20, places=1)
        self.assertEqual(sp.cancel_count, 0)   # a question is not a run someone left
        r, _ = self.ask()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (429, "refunded_budget"))

    def test_a_question_is_a_failed_run_in_the_admins_numbers_with_its_cost(self):
        # Chosen, not accidental: it is a run of a paid type that delivered no
        # resource, so the overview counts it as failed and prices it there —
        # the reason on its row says it was a question.
        self.ask(eur=0.12)
        facts = main._generation_facts(self.db, datetime.utcnow() - timedelta(days=1))
        out = main.admin_metrics.overview([], facts, [], datetime.utcnow(), days=1)
        self.assertEqual((out["reliability"]["attempts"], out["reliability"]["failed"]), (1, 1))
        self.assertEqual([s["key"] for s in out["cost_split"]], ["failed"])
        self.assertGreater(out["cost_split"][0]["cost_eur"], 0.1)


class LegacyRetiredTest(GuardBase):
    """Production has no legacy API unless LEGACY_API=on asks for it: the site
    calls none of these, and each was a way to reach a model outside the chat."""

    ROUTES = {
        "gen_script": ("/generate/script", {"json": {"description": "a shop", "framework": "QBCore"}}),
        "gen_script_stream": ("/generate/script/stream", {"json": {"description": "a shop", "framework": "QBCore"}}),
        "gen_script_chat": ("/generate/script/chat", {"json": {
            "framework": "QBCore", "messages": [{"role": "user", "content": "hi"}]}}),
        "gen_expand_prompt": ("/generate/expand-prompt", {"json": {"idea": "a shop"}}),
        "gen_convert": ("/generate/convert", {"json": {"code": "print(1)", "from_framework": "ESX",
                                                        "to_framework": "QBCore"}}),
        "gen_convert_stream": ("/convert/stream", {"json": {"code": "print(1)", "from_framework": "ESX",
                                                             "to_framework": "QBCore"}}),
        "gen_convert_zip": ("/generate/convert/zip", {
            "files": {"file": ("r.zip", b"PK\x05\x06" + b"\0" * 18, "application/zip")},
            "data": {"from_framework": "ESX", "to_framework": "QBCore"}}),
    }

    def production(self):
        env = mock.patch.dict(os.environ, {"RPFORGE_ENV": "production"})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("LEGACY_API", None)

    def test_the_list_is_every_route_behind_the_switch(self):
        tree = ast.parse((ROOT / "backend" / "main.py").read_text())
        gated = {node.name for node in ast.walk(tree)
                 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name != "_legacy_gone"
                 and any(isinstance(c, ast.Call) and getattr(c.func, "id", "") == "_legacy_gone"
                         for c in ast.walk(node))}
        self.assertEqual(gated, set(self.ROUTES))
        paths = {r.path: r.endpoint.__name__ for r in main.app.routes if hasattr(r, "endpoint")}
        for name, (path, _) in self.ROUTES.items():
            self.assertEqual(paths[path], name)

    def test_every_legacy_route_answers_410_in_production(self):
        self.assertTrue(cfg.RETIRE_LEGACY_IN_PRODUCTION)
        self.production()
        for name, (path, kwargs) in self.ROUTES.items():
            with self.subTest(route=name):
                r = self.client.post(path, **kwargs)
                self.assertEqual(r.status_code, 410, r.text)
                self.assertEqual(r.json()["detail"]["error"], "gone")
                self.assertIn("Nothing was charged", r.json()["detail"]["message"])
        self.assert_nothing_ran()
        self.assertEqual(self.credits(), 50)
        self.assertEqual(self.db.query(Generation).count(), 0)
        self.assertEqual(self.db.query(ModelCall).count(), 0)

    def test_the_chat_is_untouched_in_production(self):
        self.production()
        self.assertEqual(self.plan().status_code, 200)
        self.assertEqual(self.build().status_code, 200)

    def test_legacy_api_on_keeps_them_in_production(self):
        self.production()
        with mock.patch.dict(os.environ, {"LEGACY_API": "on"}):
            r = self.client.post("/generate/script/stream", json={"description": "a shop", "framework": "QBCore"})
        self.assertEqual(r.status_code, 200, r.text)


class FailedBuildsNoStrikeTest(GuardBase):
    def test_a_paying_user_whose_builds_fail_gets_no_strike(self):
        pay(self.db, self.uid)
        self.models["stream_generate_script"].side_effect = build_invalid
        for _ in range(8):
            r = self.build()
            self.assertEqual(parse_sse(r.text)[-1]["type"], "error")
        # A cut-off is remembered (2026-11-21): the same build again is refused
        # before any hold (409 cut_off_before) — never a strike either.
        self.models["stream_generate_script"].side_effect = build_fail
        self.assertEqual(parse_sse(self.build("a bank with three vaults").text)[-1]["type"], "error")
        for _ in range(7):
            r = self.build("a bank with three vaults")
            self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "cut_off_before"))
        self.assertEqual(self.models["stream_generate_script"].call_count, 9)
        self.assertEqual(self.strikes(), [])
        self.assertEqual(self.blocks(), [])
        self.assertEqual(self.credits(), 50)


class AdminExemptTest(GuardBase):
    def setUp(self):
        super().setUp()
        self.db.get(User, self.uid).is_admin = True
        self.db.commit()

    def test_no_limits_no_budget_no_calls_recorded(self):
        add_gen(self.db, self.uid, "chat_plan", eur=5.0)
        for _ in range(3):
            running_call(self.db, self.uid, kind="paid")
        for i in range(12):
            self.assertEqual(self.plan(f"idea {i}").status_code, 200)
        self.assertEqual(self.build().status_code, 200)
        self.assertEqual(self.db.query(ModelCall).filter(ModelCall.endpoint != "test").count(), 0)
        self.assertEqual(self.strikes(), [])

    def test_a_block_row_does_not_stop_an_admin(self):
        self.db.add(AccountSuspension(user_id=self.uid, status="banned", created_at=datetime.utcnow()))
        self.db.commit()
        self.assertEqual(self.plan().status_code, 200)


# ── 5. multi-account ─────────────────────────────────────────────────────────

class SignupFlagTest(unittest.TestCase):
    def setUp(self):
        self.db = make_db()

        def override_db():
            try:
                yield self.db
            finally:
                self.db.close()
        main.app.dependency_overrides[get_db] = override_db
        self.client = TestClient(main.app)
        rate_limit.register_limiter.reset()
        rate_limit.api_limiter.reset()
        self.env = mock.patch.dict(os.environ, {"CLIENT_IP_HEADER": "cf-connecting-ip"})
        self.env.start()
        self.mail = mock.patch.object(main, "send_verification_email", mock.AsyncMock(return_value=True))
        self.mail.start()

    def tearDown(self):
        self.mail.stop()
        self.env.stop()
        main.app.dependency_overrides.pop(get_db, None)

    def register(self, email, ip="198.51.100.4"):
        r = self.client.post("/auth/register", json={"email": email, "password": "Str0ng-Passw0rd!x"},
                             headers={"cf-connecting-ip": ip})
        self.assertEqual(r.status_code, 200, r.text)
        self.db.expire_all()
        u = self.db.query(User).filter(User.email == email).one()
        return SimpleNamespace(id=u.id, signup_flagged_at=u.signup_flagged_at, signup_flag_reason=u.signup_flag_reason)

    def test_the_third_account_from_one_ip_is_flagged_and_gets_no_credit(self):
        first = self.register("one@test.io")
        second = self.register("two@test.io")
        third = self.register("three@test.io")
        self.assertIsNone(first.signup_flagged_at)
        self.assertIsNone(second.signup_flagged_at)
        self.assertIsNotNone(third.signup_flagged_at)
        self.assertIn("3 accounts", third.signup_flag_reason)
        self.assertEqual(main._verify_and_grant(self.db, self.db.get(User, third.id)), 0)
        self.db.commit()
        self.assertEqual(self.db.get(User, third.id).credits, 0)
        self.assertEqual(main._verify_and_grant(self.db, self.db.get(User, first.id)), main.SIGNUP_FREE_CREDITS)

    def test_other_ips_and_old_accounts_are_not_counted(self):
        self.register("a@test.io", ip="198.51.100.10")
        old = self.register("b@test.io", ip="198.51.100.11")
        self.db.get(User, old.id).created_at = datetime.utcnow() - timedelta(hours=25)
        self.db.commit()
        self.register("c@test.io", ip="198.51.100.11")
        self.assertIsNone(self.register("d@test.io", ip="198.51.100.11").signup_flagged_at)

    def test_unknown_ip_never_matches(self):
        user = User(email="u@test.io", password_hash="x", signup_ip="unknown")
        self.db.add(user)
        self.db.flush()
        with mock.patch.dict(os.environ, {"SIGNUP_IP_FLAG_ACCOUNTS": "2"}):
            self.assertFalse(abuse_guard.flag_signup(self.db, user))

    def test_google_signup_is_flagged_before_its_credit(self):
        for i in range(2):
            self.register(f"g{i}@test.io")
        claims = {"sub": "google-sub-1", "email": "google@test.io", "email_verified": True}
        with mock.patch.object(main, "verify_google_id_token", return_value=claims):
            r = self.client.post("/auth/google", json={"credential": "x" * 20},
                                 headers={"cf-connecting-ip": "198.51.100.4"})
        self.assertEqual(r.status_code, 200, r.text)
        self.db.expire_all()
        user = self.db.query(User).filter(User.email == "google@test.io").one()
        self.assertIsNotNone(user.signup_flagged_at)
        self.assertEqual(user.credits, 0)


# ── 6. admin ─────────────────────────────────────────────────────────────────

class AdminAbuseTest(GuardBase):
    def setUp(self):
        super().setUp()
        self.target_id = add_user(self.db, email="target@test.io", ip="192.0.2.1").id
        self.admin_id = add_user(self.db, email="admin@test.io", admin=True).id
        self.current = self.admin_id

    def test_the_page_lists_everything(self):
        now = datetime.utcnow()
        self.db.add(AbuseStrike(user_id=self.target_id, ip="192.0.2.1", endpoint="chat:build",
                                reason="oversized_input", field="message", input_size=9000, limit_value=4000,
                                created_at=now))
        self.db.add(AccountSuspension(user_id=self.target_id, status="suspended", created_at=now,
                                      ends_at=now + timedelta(hours=24)))
        self.db.get(User, self.target_id).signup_flagged_at = now
        self.db.commit()
        add_gen(self.db, self.target_id, "chat_plan", eur=0.2)
        add_gen(self.db, self.target_id, "script", eur=0.5, failure=main._CANCELLED_FAILURE)
        r = self.client.get("/admin/abuse")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        [strike] = body["strikes"]
        self.assertEqual((strike["email"], strike["ip"], strike["endpoint"], strike["size"], strike["limit"]),
                         ("target@test.io", "192.0.2.1", "chat:build", 9000, 4000))
        self.assertEqual(body["blocks"][0]["status"], "suspended")
        self.assertTrue(body["blocks"][0]["active"])
        self.assertEqual(body["flagged"][0]["user_id"], self.target_id)
        [spend] = body["spend"]
        self.assertEqual((spend["plans"], spend["cancels"], spend["free_over"]), (1, 1, True))
        self.assertAlmostEqual(spend["free_eur"], 0.7, places=2)
        self.assertEqual(body["summary"]["blocked"], 1)
        self.assertIn("FREE_DAILY_BUDGET_EUR", {s["env"] for s in body["settings"]})

    def test_a_paying_accounts_failed_runs_are_on_its_refunded_budget_only(self):
        pay(self.db, self.target_id)
        add_gen(self.db, self.target_id, "script", eur=0.5, failure="truncated: cut off")
        [row] = self.client.get("/admin/abuse").json()["spend"]
        self.assertEqual((row["has_paid"], row["free_eur"], row["free_over"]), (True, 0.0, False))
        self.assertAlmostEqual(row["refunded_eur"], 0.5, places=2)

    def test_non_admins_are_refused(self):
        self.current = self.target_id
        self.assertEqual(self.client.get("/admin/abuse").status_code, 403)

    def test_deleting_an_account_deletes_its_guard_records(self):
        now = datetime.utcnow()
        self.assertEqual(self.client.post(f"/admin/abuse/users/{self.target_id}/ban",
                                          json={"reason": "abuse"}).status_code, 200)
        self.db.add(ModelCall(user_id=self.target_id, ip="192.0.2.1", endpoint="chat:build", kind="paid",
                              status="admitted", started_at=now, ended_at=now))
        self.db.add(AbuseStrike(user_id=self.target_id, ip="192.0.2.1", endpoint="chat:build",
                                reason="oversized_input", created_at=now))
        self.db.add(AbuseAlert(user_id=self.target_id, kind="suspended", detail="account suspended"))
        self.db.commit()
        self.assertEqual(self.client.delete(f"/admin/users/{self.target_id}").status_code, 200)
        self.db.expire_all()
        for model in (ModelCall, AbuseStrike, AccountSuspension, AbuseAlert):
            self.assertEqual(self.db.query(model).filter(model.user_id == self.target_id).count(), 0, model.__name__)

    def test_a_new_account_never_inherits_a_deleted_accounts_ban(self):
        last = add_user(self.db, email="last@test.io").id           # the newest account: the highest id
        self.client.post(f"/admin/abuse/users/{last}/ban", json={"reason": "abuse"})
        self.assertEqual(self.client.delete(f"/admin/users/{last}").status_code, 200)
        newcomer = add_user(self.db, email="newcomer@test.io")
        self.assertEqual(newcomer.id, last)                          # SQLite gives the next one the same id
        self.current = newcomer.id
        self.assertEqual(self.plan().status_code, 200)

    def test_the_page_costs_the_same_few_queries_however_many_accounts_it_lists(self):
        from sqlalchemy import event

        def queries_for(n):
            for i in range(n):
                uid = add_user(self.db, email=f"many{n}-{i}@test.io", ip=f"198.51.100.{i}").id
                pay(self.db, uid)
                add_gen(self.db, uid, "script", eur=0.1, failure="truncated: cut off")
                self.db.get(User, uid).signup_flagged_at = datetime.utcnow()
                self.db.add(AccountSuspension(user_id=uid, status="suspended", created_at=datetime.utcnow(),
                                              ends_at=datetime.utcnow() + timedelta(hours=1)))
            self.db.commit()
            count = [0]
            engine = self.db.get_bind()

            def bump(*a):
                count[0] += 1
            event.listen(engine, "before_cursor_execute", bump)
            try:
                abuse_guard.admin_view(self.db, datetime.utcnow())
            finally:
                event.remove(engine, "before_cursor_execute", bump)
            return count[0]
        few, many = queries_for(3), queries_for(15)
        self.assertEqual(few, many)

    def test_unsuspend_ban_and_clear_strikes(self):
        now = datetime.utcnow()
        self.db.add(AccountSuspension(user_id=self.target_id, status="banned_pending_review", created_at=now))
        self.db.add(AbuseStrike(user_id=self.target_id, endpoint="x", reason="oversized_input", created_at=now))
        self.db.commit()
        r = self.client.post(f"/admin/abuse/users/{self.target_id}/unsuspend", json={"reason": "talked to them"})
        self.assertEqual((r.status_code, r.json()["lifted"]), (200, 1))
        self.assertIsNone(abuse_guard.active_block(self.db, self.target_id, datetime.utcnow()))
        r = self.client.post(f"/admin/abuse/users/{self.target_id}/clear-strikes", json={})
        self.assertEqual(r.json()["cleared"], 1)
        r = self.client.post(f"/admin/abuse/users/{self.target_id}/ban", json={"reason": "resold access"})
        self.assertEqual(r.status_code, 200)
        block = abuse_guard.active_block(self.db, self.target_id, datetime.utcnow())
        self.assertEqual((block.status, block.created_by, block.reason), ("banned", self.admin_id, "resold access"))
        actions = [a.action for a in self.db.query(AdminAction).filter(AdminAction.target_user_id == self.target_id)]
        self.assertEqual(actions, ["abuse_unsuspend", "abuse_clear_strikes", "abuse_ban"])
        self.current = self.target_id
        r = self.plan()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (403, "account_banned"))
        self.assertEqual(self.db.get(User, self.target_id).credits, 50)

    def test_admins_cannot_be_banned(self):
        other = add_user(self.db, email="admin2@test.io", admin=True)
        self.assertEqual(self.client.post(f"/admin/abuse/users/{other.id}/ban", json={}).status_code, 400)

    def test_actions_need_a_fresh_code(self):
        def stale(user=main.Depends(main.get_current_user)):
            now = main.admin_security.utcnow()
            return SimpleNamespace(id=None, user_id=user.id, created_at=now, last_seen_at=now,
                                   reauth_at=now - timedelta(hours=1))
        main.app.dependency_overrides[main.admin_session] = stale
        for action in ("unsuspend", "ban", "clear-strikes"):
            r = self.client.post(f"/admin/abuse/users/{self.target_id}/{action}", json={})
            self.assertEqual((r.status_code, r.json()["detail"]["error"]), (401, "reauth_required"))
        self.assertEqual(self.client.get("/admin/abuse").status_code, 200)  # reading needs no fresh code


# ── state and retention ──────────────────────────────────────────────────────

class MigrationTest(unittest.TestCase):
    def test_adds_the_flag_columns_once(self):
        engine = create_engine("sqlite://", poolclass=StaticPool)
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR)"))
        _migrate_abuse_guard(engine)
        _migrate_abuse_guard(engine)
        cols = {c["name"] for c in inspect(engine).get_columns("users")}
        self.assertTrue({"signup_flagged_at", "signup_flag_reason"} <= cols)

    def test_adds_the_heartbeat_to_a_model_calls_table_made_before_it(self):
        engine = create_engine("sqlite://", poolclass=StaticPool)
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR)"))
            conn.execute(text("CREATE TABLE model_calls (id INTEGER PRIMARY KEY, user_id INTEGER, ip VARCHAR, "
                              "endpoint VARCHAR, kind VARCHAR, status VARCHAR, started_at DATETIME, "
                              "ended_at DATETIME)"))
            conn.execute(text("INSERT INTO model_calls (user_id, endpoint, kind, status, started_at) "
                              "VALUES (1, 'chat:build', 'paid', 'admitted', '2026-11-15 10:00:00')"))
        _migrate_abuse_guard(engine)
        _migrate_abuse_guard(engine)
        with engine.connect() as conn:
            self.assertEqual(conn.execute(text("SELECT seen_at FROM model_calls")).all(), [(None,)])


class RetentionTest(unittest.TestCase):
    def test_purges_old_records_and_keeps_blocks_in_force(self):
        db = make_db()
        now = datetime.utcnow()
        old = now - timedelta(days=400)
        db.add_all([
            ModelCall(user_id=1, endpoint="x", kind="free", started_at=now - timedelta(days=31)),
            ModelCall(user_id=1, endpoint="x", kind="free", started_at=now - timedelta(days=29)),
            AbuseStrike(user_id=1, endpoint="x", reason="oversized_input", created_at=old),
            AbuseStrike(user_id=1, endpoint="x", reason="oversized_input", created_at=now),
            AbuseAlert(user_id=1, kind="suspended", created_at=old),
            AccountSuspension(user_id=1, status="suspended", created_at=old, ends_at=old + timedelta(hours=24)),
            AccountSuspension(user_id=2, status="banned", created_at=old),  # in force: kept
        ])
        db.commit()
        out = retention.purge_abuse_records(db, now)
        self.assertEqual(out, {"model_calls": 1, "strikes": 1, "alerts": 1, "suspensions": 1})
        self.assertEqual(db.query(AccountSuspension).one().user_id, 2)
        self.assertEqual(retention.MODEL_CALL_RETENTION, timedelta(days=30))


class PrivacyPolicyTest(unittest.TestCase):
    def test_states_the_retention_of_the_request_log(self):
        source = (ROOT / "frontend-react" / "src" / "pages" / "Legal.tsx").read_text(encoding="utf-8")
        days = retention.MODEL_CALL_RETENTION.days
        self.assertIn(f"kept for {days} days", source)
        self.assertIn(f"{retention.ABUSE_RECORD_RETENTION.days // 365} year", source)


# ── the usage report behind the defaults ─────────────────────────────────────

class UsageReportTest(unittest.TestCase):
    """tools/abuse_usage_report.py, read-only: the guard's defaults are set
    from what it prints, so its numbers must be the ones the guard counts."""
    TOOL = ROOT / "backend" / "tools" / "abuse_usage_report.py"

    def pct(self):
        # The tool is a script (it reads its arguments on import): its pct is
        # run as written, on its own.
        tree = ast.parse(self.TOOL.read_text(encoding="utf-8"))
        [fn] = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "pct"]
        namespace: dict = {}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(self.TOOL), "exec"), namespace)
        return namespace["pct"]

    def test_pct_is_the_nearest_rank(self):
        pct = self.pct()
        for n, p, want in ((100, 99, 99), (300, 99, 297), (200, 99, 198), (6, 50, 3), (10, 90, 9), (1, 99, 1)):
            self.assertEqual(pct(list(range(1, n + 1)), p), want, f"p{p} of 1..{n}")
        self.assertIsNone(pct([], 50))

    def test_who_is_over_the_free_budget_is_counted_as_the_guard_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            url = f"sqlite:///{tmp}/report.db"
            engine = create_engine(url)
            Base.metadata.create_all(engine)
            db = sessionmaker(bind=engine)()
            never = add_user(db, email="never@test.io").id
            payer_fails = add_user(db, email="fails@test.io").id
            payer_plans = add_user(db, email="plans@test.io").id
            tester = add_user(db, email="tester@test.io").id
            pay(db, payer_fails)
            pay(db, payer_plans)
            db.get(User, tester).trial_granted_at = datetime.utcnow()  # a trial counts as paid, as in has_paid
            db.commit()
            add_gen(db, never, "chat_plan", eur=0.10)
            add_gen(db, never, "script", eur=0.25, failure="truncated: cut off")  # never paid: 0.35 counts
            add_gen(db, payer_fails, "chat_plan", eur=0.10)
            add_gen(db, payer_fails, "script", eur=2.00, failure="truncated: cut off")  # paying: 0.10 counts
            add_gen(db, payer_plans, "chat_plan", eur=0.35)
            add_gen(db, tester, "chat_plan", eur=0.35)
            db.close()
            engine.dispose()
            out = Path(tmp) / "report.md"
            run = subprocess.run([sys.executable, str(self.TOOL), "--out", str(out)], cwd=self.TOOL.parents[1],
                                 env={**os.environ, "DATABASE_URL": url}, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            report = out.read_text(encoding="utf-8").splitlines()
        start = next(i for i, l in enumerate(report) if l.startswith("Users whose worst 24 hours went over"))
        row = next(l for l in report[start:] if l.startswith("| €0.30 |"))
        # never-paid accounts over €0.30 by plans + failed runs | paying accounts by their plans only
        self.assertEqual(row, "| €0.30 | 1 | 2 |")


if __name__ == "__main__":
    unittest.main()
