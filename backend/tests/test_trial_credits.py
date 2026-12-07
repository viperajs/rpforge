"""Tests for tester-trial credits (2026-09-30).

An admin can grant a user one trial bucket (default 5 credits, 7 days, max 10
credits). Trial credits are separate from paid `credits`: they pay only for the
Standard tier, are spent before paid credits, are ignored once expired (balance,
charging and API alike), and a failed generation refunds the bucket it was
taken from. Anthropic is always faked — nothing here spends money.

Run directly:  python3 tests/test_trial_credits.py
"""
import asyncio
import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
from admin_session import trust_admin_session  # noqa: E402  (tests/ is on sys.path when run directly)

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User, AdminAction, _migrate_trial_credits, get_db
from auth import get_current_user
import ai_generator
import chat_store
import main
import model_tiers
from stream_client import FULL_TEXT, Pipeline, leave, settle, text_of


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)(), engine


def make_user(db, credits=0, trial=0, expires_in=timedelta(days=7), email="t@test.io", **kw):
    """A verified user with `credits` paid credits and `trial` trial credits
    expiring `expires_in` from now (negative = already expired)."""
    now = datetime.utcnow()
    user = User(email=email, password_hash="x", credits=credits, generations_used=0,
                email_verified=True, trial_credits=trial,
                trial_expires_at=(now + expires_in) if trial else None,
                trial_granted_at=now if trial else None, **kw)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def balances(db, user_id):
    u = db.get(User, user_id)
    db.refresh(u)
    return u.credits, u.trial_credits


def collect(agen):
    async def _run():
        return [item async for item in agen]
    return asyncio.run(_run())


def parse_sse(chunks):
    events = []
    for chunk in chunks:
        for line in chunk.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: "):]))
    return events


# ─── Fake model streams ───────────────────────────────────────────────────────

def _files_result(model):
    return {"title": "Drug lab", "framework": "QBCore",
            "files": [{"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'"},
                      {"name": "client.lua", "language": "lua", "content": "print(1)"}],
            "truncated": False, "validated": True, "validation_errors": [],
            "model": model, "usage": {"output_tokens": 300}}


async def fake_build_ok(description, framework, features="", model=None):
    yield "done", _files_result(model)


async def fake_build_fail(description, framework, features="", model=None):
    yield "chunk", "=== fxmanifest.lua ===\n"
    raise ai_generator.UnusableOutputError("the model reached its output token limit",
                                           usage={"output_tokens": 16384}, model=model)


async def fake_build_disconnect(description, framework, features="", model=None):
    yield "chunk", "=== fxmanifest.lua ===\n"
    raise asyncio.CancelledError()


async def fake_convert_ok(code, from_framework, to_framework, model=None, note="", credits=None, in_parts=False, cap_usd=None):
    yield "done", {**_files_result(model), "from_framework": from_framework, "to_framework": to_framework}


SINGLE_FILE = "local QBCore = exports['qb-core']:GetCoreObject()\nprint(1)"
MULTI_FILE = ("=== fxmanifest.lua ===\nfx_version 'cerulean'\n"
              "=== server.lua ===\nlocal QBCore = exports['qb-core']:GetCoreObject()\n")


# ─── Migration ────────────────────────────────────────────────────────────────

class TrialMigrationTest(unittest.TestCase):
    def _legacy_engine(self):
        engine = create_engine("sqlite://")
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR NOT NULL, "
                "password_hash VARCHAR, credits INTEGER NOT NULL DEFAULT 0)"))
            conn.execute(text("INSERT INTO users (id, email, password_hash, credits) VALUES (1, 'a@b.c', 'x', 7)"))
        return engine

    def test_adds_trial_columns_with_empty_trial_for_existing_users(self):
        engine = self._legacy_engine()
        _migrate_trial_credits(engine)
        cols = {c["name"] for c in inspect(engine).get_columns("users")}
        self.assertTrue({"trial_credits", "trial_expires_at", "trial_granted_at"} <= cols)
        with engine.begin() as conn:
            row = conn.execute(text(
                "SELECT credits, trial_credits, trial_expires_at, trial_granted_at FROM users")).one()
        self.assertEqual(tuple(row), (7, 0, None, None))   # paid balance untouched, no trial

    def test_rerun_is_noop(self):
        engine = self._legacy_engine()
        _migrate_trial_credits(engine)
        _migrate_trial_credits(engine)    # must not raise "duplicate column"

    def test_create_tables_runs_it(self):
        import inspect as pyinspect
        import models
        self.assertIn("_migrate_trial_credits(engine)", pyinspect.getsource(models.create_tables))


# ─── Which tiers trial credits may pay for ────────────────────────────────────

class TrialTierRuleTest(unittest.TestCase):
    def test_only_standard_accepts_trial(self):
        self.assertTrue(model_tiers.tier_accepts_trial("standard"))
        self.assertFalse(model_tiers.tier_accepts_trial("advanced"))
        self.assertFalse(model_tiers.tier_accepts_trial("pro"))
        self.assertFalse(model_tiers.tier_accepts_trial(None))   # untiered legacy generators
        self.assertFalse(model_tiers.tier_accepts_trial("nope"))

    def test_standard_still_costs_one_credit(self):
        # The trial bucket pays a whole hold or none of it; that is only the
        # same as "trial first, then paid" while Standard costs exactly 1.
        self.assertEqual(model_tiers.tier_credits("standard"), 1)


# ─── The gate: _reserve_credits ───────────────────────────────────────────────

class TrialReserveTest(unittest.TestCase):
    def setUp(self):
        self.db, _ = make_session()

    def test_standard_spends_a_trial_credit(self):
        user = make_user(self.db, credits=0, trial=5)
        self.assertTrue(main._reserve_credits(self.db, user, 1, tier="standard"))
        self.assertEqual(balances(self.db, user.id), (0, 4))

    def test_trial_is_used_before_paid(self):
        user = make_user(self.db, credits=5, trial=2)
        main._reserve_credits(self.db, user, 1, tier="standard")
        main._reserve_credits(self.db, user, 1, tier="standard")
        self.assertEqual(balances(self.db, user.id), (5, 0))
        self.assertFalse(main._reserve_credits(self.db, user, 1, tier="standard"))   # trial gone → paid
        self.assertEqual(balances(self.db, user.id), (4, 0))

    def test_advanced_is_refused_with_only_trial_credits(self):
        user = make_user(self.db, credits=0, trial=5)
        with self.assertRaises(HTTPException) as ctx:
            main._reserve_credits(self.db, user, 4, tier="advanced")
        self.assertEqual(ctx.exception.status_code, 402)
        self.assertEqual(ctx.exception.detail["error"], "trial_standard_only")
        self.assertIn("Trial credits work for Standard only.", ctx.exception.detail["message"])
        self.assertEqual(balances(self.db, user.id), (0, 5))   # nothing held

    def test_rpforge_2_is_refused_with_only_trial_credits(self):
        user = make_user(self.db, credits=0, trial=10)   # 10 trial credits would "cover" 8
        with self.assertRaises(HTTPException) as ctx:
            main._reserve_credits(self.db, user, 8, tier="pro")
        self.assertEqual(ctx.exception.detail["error"], "trial_standard_only")
        self.assertEqual(ctx.exception.detail["trial_credits"], 10)
        self.assertEqual(balances(self.db, user.id), (0, 10))

    def test_advanced_spends_paid_and_leaves_trial_alone(self):
        user = make_user(self.db, credits=4, trial=5)
        self.assertFalse(main._reserve_credits(self.db, user, 4, tier="advanced"))
        self.assertEqual(balances(self.db, user.id), (0, 5))

    def test_untiered_charge_never_uses_trial(self):
        """Legacy lore/mission/npc/business/expand-prompt charges pass no tier."""
        user = make_user(self.db, credits=0, trial=5)
        with self.assertRaises(HTTPException) as ctx:
            main._reserve_credits(self.db, user)
        self.assertEqual(ctx.exception.status_code, 402)
        self.assertEqual(balances(self.db, user.id), (0, 5))

    def test_expired_trial_is_not_spendable(self):
        user = make_user(self.db, credits=0, trial=5, expires_in=timedelta(seconds=-1))
        with self.assertRaises(HTTPException) as ctx:
            main._reserve_credits(self.db, user, 1, tier="standard")
        self.assertEqual(ctx.exception.detail["error"], "insufficient_credits")
        self.assertEqual(ctx.exception.detail["trial_credits"], 0)

    def test_expired_trial_falls_back_to_paid(self):
        user = make_user(self.db, credits=3, trial=5, expires_in=timedelta(seconds=-1))
        self.assertFalse(main._reserve_credits(self.db, user, 1, tier="standard"))
        self.assertEqual(balances(self.db, user.id), (2, 5))

    def test_expired_trial_does_not_trigger_the_standard_only_message(self):
        user = make_user(self.db, credits=0, trial=5, expires_in=timedelta(seconds=-1))
        with self.assertRaises(HTTPException) as ctx:
            main._reserve_credits(self.db, user, 8, tier="pro")
        self.assertEqual(ctx.exception.detail["error"], "insufficient_credits")

    def test_last_trial_credit_cannot_be_taken_twice(self):
        user = make_user(self.db, credits=0, trial=1)
        main._reserve_credits(self.db, user, 1, tier="standard")
        with self.assertRaises(HTTPException):
            main._reserve_credits(self.db, user, 1, tier="standard")
        self.assertEqual(balances(self.db, user.id), (0, 0))   # never negative


# ─── Refunds go back to the bucket they came from ────────────────────────────

class TrialRefundTest(unittest.TestCase):
    def setUp(self):
        self.db, _ = make_session()

    def test_failed_generation_refunds_the_trial_bucket(self):
        user = make_user(self.db, credits=3, trial=5)
        trial = main._reserve_credits(self.db, user, 1, tier="standard")
        main._save_generation(self.db, user, "script", {}, None, credits_cost=1, trial=trial)
        self.assertEqual(balances(self.db, user.id), (3, 5))   # not (4, 4)

    def test_successful_trial_generation_keeps_the_hold(self):
        user = make_user(self.db, credits=3, trial=5)
        trial = main._reserve_credits(self.db, user, 1, tier="standard")
        main._save_generation(self.db, user, "script", {}, {"files": []}, credits_cost=1, trial=trial)
        self.assertEqual(balances(self.db, user.id), (3, 4))

    def test_failed_paid_generation_still_refunds_paid(self):
        user = make_user(self.db, credits=5, trial=5)
        trial = main._reserve_credits(self.db, user, 4, tier="advanced")
        main._save_generation(self.db, user, "script", {}, None, credits_cost=4, trial=trial)
        self.assertEqual(balances(self.db, user.id), (5, 5))

    def test_fail_no_charge_refunds_the_trial_bucket(self):
        user = make_user(self.db, credits=0, trial=5)
        trial = main._reserve_credits(self.db, user, 1, tier="standard")
        with self.assertRaises(HTTPException):
            main._fail_no_charge(self.db, user, "script", {}, "AI generation failed.", cost=1, trial=trial)
        self.assertEqual(balances(self.db, user.id), (0, 5))

    def test_refund_after_expiry_goes_to_the_expired_trial_bucket(self):
        """A trial credit refunded after the trial ran out is not turned into a
        paid (never-expiring) credit — it goes back to the expired bucket."""
        user = make_user(self.db, credits=0, trial=5)
        trial = main._reserve_credits(self.db, user, 1, tier="standard")
        self.db.query(User).filter(User.id == user.id).update(
            {User.trial_expires_at: datetime.utcnow() - timedelta(seconds=1)})
        self.db.commit()
        main._refund_credits(self.db, user, 1, trial=trial)
        self.assertEqual(balances(self.db, user.id), (0, 5))
        self.assertEqual(main._active_trial_credits(self.db.get(User, user.id)), 0)

    def _stream(self, events, user_id, trial):
        return parse_sse(collect(main._sse_response(
            events, self.db, user_id, "script", {}, 1, fallback_model="claude-sonnet-4-6", trial=trial)))

    def test_stream_failure_refunds_the_trial_bucket(self):
        user = make_user(self.db, credits=3, trial=5)
        uid = user.id
        trial = main._reserve_credits(self.db, user, 1, tier="standard")
        events = self._stream(fake_build_fail("d", "QBCore", model="claude-sonnet-4-6"), uid, trial)
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(balances(self.db, uid), (3, 5))

    def test_stream_disconnect_refunds_the_trial_bucket(self):
        user = make_user(self.db, credits=3, trial=5)
        uid = user.id
        trial = main._reserve_credits(self.db, user, 1, tier="standard")
        with self.assertRaises(asyncio.CancelledError):
            self._stream(fake_build_disconnect("d", "QBCore"), uid, trial)
        self.assertEqual(balances(self.db, uid), (3, 5))

    def test_stream_success_keeps_the_trial_hold(self):
        user = make_user(self.db, credits=3, trial=5)
        uid = user.id
        trial = main._reserve_credits(self.db, user, 1, tier="standard")
        events = self._stream(fake_build_ok("d", "QBCore", model="claude-sonnet-4-6"), uid, trial)
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(balances(self.db, uid), (3, 4))

    def _leave(self, pipeline, until, user_id, trial):
        """Stream `pipeline` and leave like a closed tab (stream_client.leave)."""
        async def scenario():
            body = main._sse_response(pipeline.events(), self.db, user_id, "script", {}, 1,
                                      fallback_model=pipeline.model, trial=trial)
            await leave(body, until, "cancel")
            pipeline.release()
            await settle()
        asyncio.run(scenario())

    def test_leaving_while_the_code_is_written_refunds_the_trial_bucket(self):
        user = make_user(self.db, credits=3, trial=5)
        uid = user.id
        trial = main._reserve_credits(self.db, user, 1, tier="standard")
        self._leave(Pipeline(pause={"writing"}), lambda r: text_of(r) != "", uid, trial)
        self.assertEqual(balances(self.db, uid), (3, 5))

    def test_leaving_after_the_code_is_written_keeps_the_trial_hold(self):
        user = make_user(self.db, credits=3, trial=5)
        uid = user.id
        trial = main._reserve_credits(self.db, user, 1, tier="standard")
        self._leave(Pipeline(pause={"checks"}), lambda r: text_of(r) == FULL_TEXT, uid, trial)
        self.assertEqual(balances(self.db, uid), (3, 4))

    def test_a_failure_after_the_client_left_refunds_the_trial_bucket(self):
        user = make_user(self.db, credits=3, trial=5)
        uid = user.id
        trial = main._reserve_credits(self.db, user, 1, tier="standard")
        self._leave(Pipeline(pause={"checks"}, fail=True), lambda r: text_of(r) == FULL_TEXT, uid, trial)
        self.assertEqual(balances(self.db, uid), (3, 5))

    def test_release_chat_hold_refunds_the_trial_bucket(self):
        user = make_user(self.db, credits=3, trial=5)
        trial = main._reserve_credits(self.db, user, 1, tier="standard")
        main._release_chat_hold(self.db, user, 1, None, trial=trial)
        self.assertEqual(balances(self.db, user.id), (3, 5))


# ─── API: balance, admin grant, chat charging ─────────────────────────────────

class TrialApiBase(unittest.TestCase):
    def setUp(self):
        self.db, _ = make_session()
        self.admin_id = make_user(self.db, email="admin@test.io", is_admin=True).id
        self.acting_id = self.admin_id

        def override_db():
            try:
                yield self.db
            finally:
                self.db.close()

        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, self.acting_id)
        trust_admin_session(main)
        self.client = TestClient(main.app)
        from rate_limit import generate_user_limiter, generate_ip_limiter
        generate_user_limiter.reset()
        generate_ip_limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def grant(self, **body):
        return self.client.post("/admin/grant-trial", json=body)


class TrialBalanceApiTest(TrialApiBase):
    def test_balance_shows_trial_separately_from_paid(self):
        self.acting_id = make_user(self.db, credits=3, trial=5).id
        body = self.client.get("/user/credits").json()
        self.assertEqual(body["credits"], 3)
        self.assertEqual(body["trial_credits"], 5)
        self.assertIsNotNone(body["trial_expires_at"])

    def test_expired_trial_is_not_in_the_balance(self):
        self.acting_id = make_user(self.db, credits=3, trial=5, expires_in=timedelta(seconds=-1)).id
        body = self.client.get("/user/credits").json()
        self.assertEqual((body["credits"], body["trial_credits"], body["trial_expires_at"]), (3, 0, None))
        me = self.client.get("/auth/me").json()
        self.assertEqual((me["trial_credits"], me["trial_expires_at"]), (0, None))

    def test_no_trial_reads_as_zero(self):
        self.acting_id = make_user(self.db, credits=2).id
        body = self.client.get("/user/credits").json()
        self.assertEqual((body["credits"], body["trial_credits"], body["trial_expires_at"]), (2, 0, None))

    def test_tier_catalog_says_which_tiers_take_trial_credits(self):
        tiers = self.client.get("/models/tiers").json()
        self.assertEqual({k: v["trial"] for k, v in tiers.items()},
                         {"standard": True, "advanced": False, "pro": False})

    def test_admin_user_list_shows_trial(self):
        make_user(self.db, credits=1, trial=5)
        rows = {u["email"]: u for u in self.client.get("/admin/users").json()}
        self.assertEqual(rows["t@test.io"]["trial_credits"], 5)
        self.assertIsNotNone(rows["t@test.io"]["trial_granted_at"])
        self.assertIsNone(rows["admin@test.io"]["trial_granted_at"])


class TrialGrantApiTest(TrialApiBase):
    def setUp(self):
        super().setUp()
        self.user_id = make_user(self.db, credits=2, email="tester@test.io").id

    def test_grant_defaults_to_5_credits_for_7_days(self):
        before = datetime.utcnow()
        r = self.grant(email="tester@test.io")
        self.assertEqual(r.status_code, 200, r.text)
        u = self.db.get(User, self.user_id)
        self.db.refresh(u)
        self.assertEqual((u.credits, u.trial_credits), (2, 5))     # paid untouched
        self.assertAlmostEqual((u.trial_expires_at - before).total_seconds(), 7 * 86400, delta=60)
        self.assertEqual(r.json()["trial_credits"], 5)

    def test_grant_is_logged_with_who_and_when(self):
        self.grant(email="tester@test.io", credits=3, days=2, reason="discord tester")
        a = self.db.query(AdminAction).one()
        self.assertEqual((a.actor_id, a.target_user_id, a.action, a.amount),
                         (self.admin_id, self.user_id, "grant_trial", 3))
        self.assertIsNotNone(a.created_at)
        self.assertIn("2 days", a.reason)
        self.assertIn("discord tester", a.reason)

    def test_email_lookup_is_normalized(self):
        self.assertEqual(self.grant(email="  Tester@Test.IO ").status_code, 200)

    def test_second_grant_is_rejected(self):
        self.assertEqual(self.grant(email="tester@test.io").status_code, 200)
        r = self.grant(email="tester@test.io", credits=10)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"]["error"], "trial_already_granted")
        u = self.db.get(User, self.user_id)
        self.db.refresh(u)
        self.assertEqual(u.trial_credits, 5)                       # first grant stands
        self.assertEqual(self.db.query(AdminAction).count(), 1)

    def test_second_grant_is_rejected_after_the_first_expired_and_was_spent(self):
        self.grant(email="tester@test.io")
        self.db.query(User).filter(User.id == self.user_id).update(
            {User.trial_credits: 0, User.trial_expires_at: datetime.utcnow() - timedelta(days=1)})
        self.db.commit()
        self.assertEqual(self.grant(email="tester@test.io").status_code, 409)

    def test_amount_is_capped_at_10(self):
        self.assertEqual(self.grant(email="tester@test.io", credits=11).status_code, 422)
        self.assertEqual(self.grant(email="tester@test.io", credits=10).status_code, 200)

    def test_amount_must_be_positive(self):
        self.assertEqual(self.grant(email="tester@test.io", credits=0).status_code, 422)
        self.assertEqual(self.grant(email="tester@test.io", credits=-3).status_code, 422)

    def test_days_must_be_positive(self):
        self.assertEqual(self.grant(email="tester@test.io", days=0).status_code, 422)

    def test_unknown_email_is_404(self):
        self.assertEqual(self.grant(email="nobody@test.io").status_code, 404)

    def test_non_admin_is_forbidden(self):
        self.acting_id = self.user_id
        self.assertEqual(self.grant(email="tester@test.io").status_code, 403)
        u = self.db.get(User, self.user_id)
        self.db.refresh(u)
        self.assertEqual(u.trial_credits, 0)


class TrialChatChargingTest(TrialApiBase):
    """End to end through /chat: the trial bucket is what actually pays."""

    def setUp(self):
        super().setUp()
        self.acting_id = self.user_id = make_user(self.db, credits=0, trial=5, email="tester@test.io").id
        r = self.client.post("/chat/conversations", json={})
        self.assertEqual(r.status_code, 200, r.text)
        self.cid = r.json()["id"]
        chat_store.add_message(self.db, self.cid, "user", "text", "drug lab")
        chat_store.add_message(self.db, self.cid, "assistant", "plan", "PLAN v1")

    def send(self, **body):
        return self.client.post(f"/chat/conversations/{self.cid}/message", json=body)

    def test_standard_build_spends_a_trial_credit(self):
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            r = self.send(action="build", model="standard", framework="QBCore", expected_credits=1)
        self.assertEqual(parse_sse([r.text])[-1]["type"], "done", r.text)
        self.assertEqual(balances(self.db, self.user_id), (0, 4))

    def test_failed_standard_build_refunds_the_trial_credit(self):
        with mock.patch.object(main, "stream_generate_script", fake_build_fail):
            r = self.send(action="build", model="standard", framework="QBCore", expected_credits=1)
        self.assertEqual(parse_sse([r.text])[-1]["type"], "error")
        self.assertEqual(balances(self.db, self.user_id), (0, 5))

    def test_rpforge_2_build_with_only_trial_credits_is_refused(self):
        with mock.patch.object(main, "stream_generate_script", fake_build_ok):
            r = self.send(action="build", model="pro", framework="QBCore", expected_credits=8)
        self.assertEqual(r.status_code, 402)
        self.assertEqual(r.json()["detail"]["error"], "trial_standard_only")
        self.assertEqual(balances(self.db, self.user_id), (0, 5))

    def test_single_file_convert_spends_a_trial_credit(self):
        with mock.patch.object(main, "stream_convert_script", fake_convert_ok):
            r = self.send(action="convert", code=SINGLE_FILE, from_framework="ESX", framework="QBCore",
                          expected_credits=1)
        self.assertEqual(parse_sse([r.text])[-1]["type"], "done", r.text)
        self.assertEqual(balances(self.db, self.user_id), (0, 4))

    def test_whole_resource_convert_refuses_trial_credits(self):
        with mock.patch.object(main, "stream_convert_script", fake_convert_ok):
            r = self.send(action="convert", code=MULTI_FILE, from_framework="ESX", framework="QBCore",
                          expected_credits=4)
        self.assertEqual(r.status_code, 402)
        self.assertEqual(r.json()["detail"]["error"], "trial_standard_only")
        self.assertEqual(balances(self.db, self.user_id), (0, 5))


class TrialLegacyEndpointTest(TrialApiBase):
    """The non-chat ScriptForge endpoints pass their tier to the gate too."""

    def setUp(self):
        super().setUp()
        self.acting_id = self.user_id = make_user(self.db, credits=0, trial=5, email="tester@test.io").id

    def test_script_endpoint_standard_spends_trial(self):
        with mock.patch.object(main, "generate_script",
                               mock.AsyncMock(return_value=_files_result("claude-sonnet-4-6"))):
            r = self.client.post("/generate/script", json={"description": "drug lab with stations",
                                                           "framework": "QBCore", "model": "standard"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(balances(self.db, self.user_id), (0, 4))

    def test_script_endpoint_failure_refunds_trial(self):
        with mock.patch.object(main, "generate_script", mock.AsyncMock(side_effect=RuntimeError("boom"))):
            r = self.client.post("/generate/script", json={"description": "drug lab with stations",
                                                           "framework": "QBCore", "model": "standard"})
        self.assertEqual(r.status_code, 500)
        self.assertEqual(balances(self.db, self.user_id), (0, 5))

    def test_script_stream_failure_refunds_trial(self):
        with mock.patch.object(main, "stream_generate_script", fake_build_fail):
            r = self.client.post("/generate/script/stream", json={"description": "drug lab with stations",
                                                                  "framework": "QBCore", "model": "standard"})
        self.assertEqual(parse_sse([r.text])[-1]["type"], "error")
        self.assertEqual(balances(self.db, self.user_id), (0, 5))

    def test_script_chat_question_refunds_trial(self):
        """A clarifying question isn't a generation — its hold goes back to the trial."""
        with mock.patch.object(main, "chat_script",
                               mock.AsyncMock(return_value={"type": "question", "text": "Which job?"})):
            r = self.client.post("/generate/script/chat", json={
                "framework": "QBCore", "model": "standard",
                "messages": [{"role": "user", "content": "drug lab"}]})
        self.assertEqual(r.json()["type"], "question", r.text)
        self.assertEqual(balances(self.db, self.user_id), (0, 5))

    def test_convert_endpoint_single_file_spends_trial(self):
        with mock.patch.object(main, "convert_script",
                               mock.AsyncMock(return_value=_files_result("claude-sonnet-4-6"))):
            r = self.client.post("/generate/convert", json={"code": SINGLE_FILE, "from_framework": "ESX",
                                                            "to_framework": "QBCore"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(balances(self.db, self.user_id), (0, 4))

    def test_convert_endpoint_whole_resource_refuses_trial(self):
        with mock.patch.object(main, "convert_script",
                               mock.AsyncMock(return_value=_files_result("claude-opus-4-8"))):
            r = self.client.post("/generate/convert", json={"code": MULTI_FILE, "from_framework": "ESX",
                                                            "to_framework": "QBCore"})
        self.assertEqual(r.status_code, 402)
        self.assertEqual(balances(self.db, self.user_id), (0, 5))


if __name__ == "__main__":
    unittest.main(verbosity=2)
