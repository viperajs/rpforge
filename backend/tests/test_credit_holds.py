"""Credit holds on record (2026-11-09).

Every hold _reserve_credits takes is a `credit_holds` row written with the
debit, and it is settled once: kept by the delivered generation, released by
the run's own refund, or given back by the sweeper when the process that took
it died. Spec: docs/superpowers/specs/2026-11-09-credit-holds-design.md.

Covers:
  - a hold from each bucket writes one `held` row with its parts; a 402 none
  - release: each part back in its column, once — a second release moves nothing
  - keep: the delivered generation closes the row
  - the sweeper: holds open two hours go back to their buckets, younger ones
    and settled ones are left alone, twice is once, a deleted user's hold
  - a run that finishes after the sweep is delivered uncharged, never debited twice
  - the sweeper racing the run's own release, real threads on a file SQLite
  - no path leaves a hold open: /generate/script, the legacy generators, the
    streams on both sides of the commit point, the chat's build and convert
  - every settle call in main.py passes the hold on
  - the run ceiling (main.RUN_MAX_SECONDS): a run over it is stopped on both
    sides of the commit point, never delivered — charged or free — and its
    hold goes back once, the sweep finding it settled; under the chat's dead
    mark and half the sweep's age; the one-piece endpoints; the chat thread
  - the stale chat text, the sweeper's loop, user deletion

Run directly:  python3 tests/test_credit_holds.py
"""
import ast
import asyncio
import concurrent.futures
import inspect
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
from admin_session import trust_admin_session  # noqa: E402  (tests/ is on sys.path when run directly)

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import ai_generator
import chat_store
import credit_holds
import main
import rate_limit
from auth import get_current_user
from models import Base, CreditHold, Generation, User, get_db
from stream_client import Pipeline, leave, settle, sse_events, text_of
from subscriptions import SubHold

RESULT = {"title": "Drug lab", "framework": "QBCore",
          "files": [{"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'\ngame 'gta5'"},
                    {"name": "client.lua", "language": "lua", "content": "print('hi')"}],
          "truncated": False, "validated": True, "validation_errors": [],
          "model": "claude-sonnet-5-5", "usage": {"output_tokens": 300}}


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def make_user(db, credits=5, **kw):
    user = User(email=kw.pop("email", "holds@test.io"), password_hash="x", credits=credits,
                generations_used=0, email_verified=True, **kw)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def give_trial(db, user, credits):
    db.query(User).filter(User.id == user.id).update({
        User.trial_credits: credits, User.trial_expires_at: datetime.utcnow() + timedelta(days=3),
    }, synchronize_session=False)
    db.commit()
    db.refresh(user)


def give_sub(db, user, fresh=0, carry=0):
    db.query(User).filter(User.id == user.id).update({
        User.sub_credits: fresh, User.sub_carry_credits: carry, User.sub_plan_credits: fresh,
        User.sub_expires_at: datetime.utcnow() + timedelta(days=20),
    }, synchronize_session=False)
    db.commit()
    db.refresh(user)


def wallet(db, user_id):
    """(trial, carried, this month's, pack) credits as the database has them."""
    db.expire_all()
    u = db.query(User).filter(User.id == user_id).one()
    return (u.trial_credits or 0, u.sub_carry_credits or 0, u.sub_credits or 0, u.credits or 0)


def hold_rows(db):
    db.expire_all()
    return db.query(CreditHold).order_by(CreditHold.id).all()


def statuses(db):
    return [(r.status, r.reason) for r in hold_rows(db)]


def age(db, hold, by):
    """Make `hold`'s row as old as a hold taken `by` ago."""
    db.query(CreditHold).filter(CreditHold.id == hold.id).update(
        {CreditHold.created_at: datetime.utcnow() - by}, synchronize_session=False)
    db.commit()


OLD = credit_holds.STALE_AFTER + timedelta(minutes=1)


class _DbCase(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user = make_user(self.db)
        self.uid = self.user.id


# ─── Opening ──────────────────────────────────────────────────────────────────

class OpenTest(_DbCase):
    def test_a_pack_hold_writes_one_held_row(self):
        hold = main._reserve_credits(self.db, self.user, 4, tier="advanced")
        (row,) = hold_rows(self.db)
        self.assertEqual((row.id, row.user_id, row.cost), (hold.id, self.uid, 4))
        self.assertEqual((row.trial, row.carry, row.fresh, row.paid), (0, 0, 0, 4))
        self.assertEqual((row.status, row.reason, row.generation_id, row.settled_at), ("held", None, None, None))
        self.assertIsNotNone(row.created_at)
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 1))

    def test_the_handle_says_what_was_taken(self):
        hold = main._reserve_credits(self.db, self.user, 4, tier="advanced")
        self.assertEqual((hold.cost, hold.trial, hold.carry, hold.fresh, hold.paid), (4, 0, 0, 0, 4))
        self.assertEqual(hold.bucket, "paid")
        self.assertIsNone(hold.sub)
        self.assertFalse(hold, "only a hold the trial paid reads as true")

    def test_a_trial_hold(self):
        give_trial(self.db, self.user, 2)
        hold = main._reserve_credits(self.db, self.user, 1, tier="standard")
        (row,) = hold_rows(self.db)
        self.assertEqual((row.cost, row.trial, row.carry, row.fresh, row.paid, row.status), (1, 1, 0, 0, 0, "held"))
        self.assertEqual(hold.bucket, "trial")
        self.assertTrue(hold)
        self.assertEqual(wallet(self.db, self.uid), (1, 0, 0, 5))

    def test_a_plan_hold_records_each_part(self):
        give_sub(self.db, self.user, fresh=4, carry=2)
        hold = main._reserve_credits(self.db, self.user, 8, tier="pro")
        (row,) = hold_rows(self.db)
        self.assertEqual((row.cost, row.trial, row.carry, row.fresh, row.paid, row.status), (8, 0, 2, 4, 2, "held"))
        self.assertEqual(hold.bucket, "plan")
        self.assertEqual(hold.sub, SubHold(2, 4, 2))
        self.assertFalse(hold)
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 3))

    def test_a_refused_hold_writes_no_row(self):
        with self.assertRaises(HTTPException) as e:
            main._reserve_credits(self.db, self.user, 8, tier="pro")
        self.assertEqual(e.exception.status_code, 402)
        self.assertEqual(hold_rows(self.db), [])
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 5))

    def test_each_hold_has_its_own_row(self):
        a = main._reserve_credits(self.db, self.user, 1)
        b = main._reserve_credits(self.db, self.user, 1)
        self.assertNotEqual(a.id, b.id)
        self.assertEqual([r.id for r in hold_rows(self.db)], [a.id, b.id])


# ─── Release ──────────────────────────────────────────────────────────────────

class ReleaseTest(_DbCase):
    def assert_released(self, hold):
        row = self.db.get(CreditHold, hold.id)
        self.db.refresh(row)
        self.assertEqual((row.status, row.reason), ("released", "refund"))
        self.assertIsNotNone(row.settled_at)

    def test_a_pack_hold_goes_back_to_the_pack_credits(self):
        hold = main._reserve_credits(self.db, self.user, 4, tier="advanced")
        main._refund_credits(self.db, self.user, 4, trial=hold)
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 5))
        self.assert_released(hold)

    def test_a_trial_hold_goes_back_to_the_trial(self):
        give_trial(self.db, self.user, 2)
        hold = main._reserve_credits(self.db, self.user, 1, tier="standard")
        main._refund_credits(self.db, self.user, 1, trial=hold)
        self.assertEqual(wallet(self.db, self.uid), (2, 0, 0, 5))
        self.assert_released(hold)

    def test_a_plan_hold_goes_back_part_by_part(self):
        give_sub(self.db, self.user, fresh=4, carry=2)
        hold = main._reserve_credits(self.db, self.user, 8, tier="pro")
        main._refund_credits(self.db, self.user, 8, trial=hold)
        self.assertEqual(wallet(self.db, self.uid), (0, 2, 4, 5))
        self.assert_released(hold)

    def test_a_second_release_moves_nothing(self):
        hold = main._reserve_credits(self.db, self.user, 4, tier="advanced")
        main._refund_credits(self.db, self.user, 4, trial=hold)
        with self.assertLogs("rpforge", level="ERROR") as logs:
            main._refund_credits(self.db, self.user, 4, trial=hold)
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 5), "the credits came back once")
        self.assertIn(f"hold={hold.id}", "\n".join(logs.output))

    def test_the_passed_in_user_shows_the_balance_after_a_release(self):
        hold = main._reserve_credits(self.db, self.user, 4, tier="advanced")
        self.assertEqual(self.user.credits, 1)
        main._refund_credits(self.db, self.user, 4, trial=hold)
        self.assertEqual(self.user.credits, 5)

    def test_a_failed_generation_releases_its_hold(self):
        hold = main._reserve_credits(self.db, self.user, 4, tier="advanced")
        gen = main._save_generation(self.db, self.user, "script", {}, None, credits_cost=4, trial=hold)
        self.assertEqual(gen.credits_charged, 0)
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 5))
        self.assert_released(hold)

    def test_the_old_values_still_refund_and_touch_no_row(self):
        give_sub(self.db, self.user, fresh=1)
        main._refund_credits(self.db, self.user, 1, trial=False)
        main._refund_credits(self.db, self.user, 1, trial=True)
        main._refund_credits(self.db, self.user, 3, trial=SubHold(1, 1, 1))
        self.assertEqual(wallet(self.db, self.uid), (1, 1, 2, 7))
        self.assertEqual(hold_rows(self.db), [])


# ─── Keep ─────────────────────────────────────────────────────────────────────

class KeepTest(_DbCase):
    def test_a_delivered_generation_keeps_its_hold(self):
        hold = main._reserve_credits(self.db, self.user, 4, tier="advanced")
        gen = main._save_generation(self.db, self.user, "script", {}, RESULT, credits_cost=4, trial=hold)
        (row,) = hold_rows(self.db)
        self.assertEqual((row.status, row.reason, row.generation_id), ("kept", None, gen.id))
        self.assertIsNotNone(row.settled_at)
        self.assertEqual(gen.credits_charged, 4)
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 1))

    def test_a_release_after_the_charge_gives_nothing_back(self):
        hold = main._reserve_credits(self.db, self.user, 4, tier="advanced")
        main._save_generation(self.db, self.user, "script", {}, RESULT, credits_cost=4, trial=hold)
        with self.assertLogs("rpforge", level="ERROR"):
            main._refund_credits(self.db, self.user, 4, trial=hold)
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 1))
        self.assertEqual(statuses(self.db), [("kept", None)])


# ─── The sweeper ──────────────────────────────────────────────────────────────

class SweepTest(_DbCase):
    def test_a_hold_open_two_hours_goes_back_to_the_pack_credits(self):
        hold = main._reserve_credits(self.db, self.user, 4, tier="advanced")
        age(self.db, hold, OLD)
        with self.assertLogs("rpforge", level="INFO") as logs:
            self.assertEqual(credit_holds.sweep(self.db), 1)
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 5))
        (row,) = hold_rows(self.db)
        self.assertEqual((row.status, row.reason), ("released", "swept"))
        self.assertIsNotNone(row.settled_at)
        line = next(l for l in logs.output if "credits.hold_swept" in l)
        self.assertIn(f"hold={hold.id} user={self.uid} cost=4", line)

    def test_a_trial_hold_goes_back_to_the_trial(self):
        give_trial(self.db, self.user, 2)
        hold = main._reserve_credits(self.db, self.user, 1, tier="standard")
        age(self.db, hold, OLD)
        self.assertEqual(credit_holds.sweep(self.db), 1)
        self.assertEqual(wallet(self.db, self.uid), (2, 0, 0, 5))

    def test_a_plan_hold_goes_back_part_by_part(self):
        give_sub(self.db, self.user, fresh=4, carry=2)
        hold = main._reserve_credits(self.db, self.user, 8, tier="pro")
        age(self.db, hold, OLD)
        self.assertEqual(credit_holds.sweep(self.db), 1)
        self.assertEqual(wallet(self.db, self.uid), (0, 2, 4, 5))

    def test_a_younger_hold_is_left_alone(self):
        hold = main._reserve_credits(self.db, self.user, 4, tier="advanced")
        age(self.db, hold, credit_holds.STALE_AFTER - timedelta(minutes=1))
        self.assertEqual(credit_holds.sweep(self.db), 0)
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 1))
        self.assertEqual(statuses(self.db), [("held", None)])

    def test_the_age_is_measured_at_the_given_moment(self):
        hold = main._reserve_credits(self.db, self.user, 1)
        created = self.db.get(CreditHold, hold.id).created_at
        self.assertEqual(credit_holds.sweep(self.db, created + credit_holds.STALE_AFTER - timedelta(seconds=1)), 0)
        self.assertEqual(credit_holds.sweep(self.db, created + credit_holds.STALE_AFTER + timedelta(seconds=1)), 1)

    def test_settled_holds_are_never_touched(self):
        kept = main._reserve_credits(self.db, self.user, 1)
        main._save_generation(self.db, self.user, "script", {}, RESULT, credits_cost=1, trial=kept)
        released = main._reserve_credits(self.db, self.user, 1)
        main._refund_credits(self.db, self.user, 1, trial=released)
        for hold in (kept, released):
            age(self.db, hold, OLD)
        self.assertEqual(credit_holds.sweep(self.db), 0)
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 4))
        self.assertEqual(statuses(self.db), [("kept", None), ("released", "refund")])

    def test_sweeping_twice_refunds_once(self):
        hold = main._reserve_credits(self.db, self.user, 4, tier="advanced")
        age(self.db, hold, OLD)
        self.assertEqual(credit_holds.sweep(self.db), 1)
        self.assertEqual(credit_holds.sweep(self.db), 0)
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 5))

    def test_every_stale_hold_of_every_user_in_one_pass(self):
        other = make_user(self.db, credits=8, email="other@test.io")
        mine = [main._reserve_credits(self.db, self.user, 1) for _ in range(3)]
        theirs = main._reserve_credits(self.db, other, 8, tier="pro")
        for hold in mine[:2] + [theirs]:
            age(self.db, hold, OLD)
        self.assertEqual(credit_holds.sweep(self.db), 3)
        self.assertEqual(wallet(self.db, self.uid)[3], 4)       # two of three came back
        self.assertEqual(wallet(self.db, other.id)[3], 8)

    def test_a_deleted_users_hold_is_closed_without_error(self):
        hold = main._reserve_credits(self.db, self.user, 1)
        age(self.db, hold, OLD)
        self.db.query(User).filter(User.id == self.uid).delete()
        self.db.commit()
        self.assertEqual(credit_holds.sweep(self.db), 1)
        self.assertEqual(statuses(self.db), [("released", "swept")])

    def test_a_run_that_finishes_after_the_sweep_is_delivered_uncharged(self):
        hold = main._reserve_credits(self.db, self.user, 4, tier="advanced")
        age(self.db, hold, OLD)
        credit_holds.sweep(self.db)
        with self.assertLogs("rpforge", level="ERROR") as logs:
            gen = main._save_generation(self.db, self.user, "script", {}, RESULT, credits_cost=4, trial=hold)
        self.assertIsNotNone(gen.output)
        self.assertEqual(gen.credits_charged, 0, "the credits already went back")
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 5))
        self.assertEqual(statuses(self.db), [("released", "swept")])
        self.assertIn(f"hold={hold.id}", "\n".join(logs.output))

    def test_a_run_that_fails_after_the_sweep_is_not_refunded_twice(self):
        hold = main._reserve_credits(self.db, self.user, 4, tier="advanced")
        age(self.db, hold, OLD)
        credit_holds.sweep(self.db)
        with self.assertLogs("rpforge", level="ERROR"):
            main._save_generation(self.db, self.user, "script", {}, None, credits_cost=4, trial=hold)
        self.assertEqual(wallet(self.db, self.uid), (0, 0, 0, 5))


class SweepRaceTest(unittest.TestCase):
    """The sweeper and a run's own release reach the same holds at the same
    moment, on separate connections of a file database: each hold is refunded
    exactly once."""

    def test_each_hold_is_refunded_exactly_once(self):
        with tempfile.TemporaryDirectory() as folder:
            engine = create_engine(f"sqlite:///{folder}/holds.db",
                                   connect_args={"check_same_thread": False, "timeout": 30})
            Base.metadata.create_all(engine)
            Session = sessionmaker(bind=engine)
            with Session() as db:
                user = make_user(db, credits=20)
                uid = user.id
                holds = [main._reserve_credits(db, user, 2, tier=None) for _ in range(8)]
                for hold in holds:
                    age(db, hold, OLD)
                self.assertEqual(wallet(db, uid)[3], 4)
            barrier = threading.Barrier(len(holds) + 2)

            def sweep(_):
                barrier.wait()
                with Session() as db:
                    return credit_holds.sweep(db)

            def release(hold):
                barrier.wait()
                with Session() as db:
                    main._refund_credits(db, db.get(User, uid), 2, trial=hold)

            with self.assertLogs("rpforge", level="INFO"):   # the losers of each race log an error
                with concurrent.futures.ThreadPoolExecutor(max_workers=len(holds) + 2) as pool:
                    jobs = [pool.submit(sweep, 0), pool.submit(sweep, 1)] + [pool.submit(release, h) for h in holds]
                    for job in jobs:
                        job.result(timeout=60)
            with Session() as db:
                self.assertEqual(wallet(db, uid)[3], 20, "every hold came back once, none twice")
                self.assertEqual({r.status for r in hold_rows(db)}, {"released"})
            engine.dispose()


# ─── No path leaves a hold open ───────────────────────────────────────────────

async def _script_ok(description, framework, features="", model=None):
    return dict(RESULT, model=model)


async def _script_unusable(description, framework, features="", model=None):
    raise ai_generator.UnusableOutputError("the generated resource is incomplete", usage={"output_tokens": 9},
                                           model=model)


async def _question(messages, framework, features="", model=None):
    return {"type": "question", "text": "Which framework?"}


async def _lore_ok(*args):
    return {"raw": "The Vagos run the east side.", "sections": []}


async def _lore_down(*args):
    raise RuntimeError("the local model is not running")


async def _stream_ok(*args, model=None, **kwargs):
    yield "chunk", "=== fxmanifest.lua ===\n"
    yield "file_start", {"name": "fxmanifest.lua", "index": 1, "total": None}
    yield "committed", None
    yield "done", dict(RESULT, model=model)


async def _stream_unusable(*args, model=None, **kwargs):
    yield "chunk", "=== fxmanifest.lua ===\n"
    raise ai_generator.UnusableOutputError("the model reached its output token limit",
                                           usage={"output_tokens": 32000}, model=model)


async def _convert_ok(code, from_framework, to_framework, model=None, note="", credits=None, in_parts=False, cap_usd=None):
    yield "chunk", "=== server.lua ===\n"
    yield "done", {"title": "conv", "from_framework": from_framework, "to_framework": to_framework,
                   "files": [{"name": "server.lua", "language": "lua", "content": "print(2)"}],
                   "truncated": False, "validated": True, "validation_errors": [],
                   "model": model, "usage": {"output_tokens": 100}}


class NoHoldLeftOpenTest(unittest.TestCase):
    """Whatever a paid request ends in, its hold's row is settled: a row left
    `held` would be given back by the sweeper two hours later — a second
    refund, or a delivered build for free."""

    def setUp(self):
        self.db = make_session()
        self.uid = make_user(self.db, credits=20).id

        def override_db():
            try:
                yield self.db
            finally:
                self.db.close()
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, self.uid)
        self.client = TestClient(main.app)
        for limiter in (rate_limit.generate_user_limiter, rate_limit.generate_ip_limiter, rate_limit.api_limiter):
            limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def assert_settled(self, *expected):
        self.assertEqual(statuses(self.db), list(expected))

    def credits(self):
        return wallet(self.db, self.uid)[3]

    # ── non-streaming ───────────────────────────────────────────────────────

    def test_a_delivered_script(self):
        with mock.patch.object(main, "generate_script", _script_ok):
            r = self.client.post("/generate/script", json={"description": "a hud", "framework": "QBCore"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assert_settled(("kept", None))
        self.assertEqual(self.credits(), 19)

    def test_a_failed_script(self):
        with mock.patch.object(main, "generate_script", _script_unusable):
            r = self.client.post("/generate/script", json={"description": "a hud", "framework": "QBCore"})
        self.assertEqual(r.status_code, 500, r.text)
        self.assert_settled(("released", "refund"))
        self.assertEqual(self.credits(), 20)

    def test_a_question_instead_of_a_script(self):
        with mock.patch.object(main, "chat_script", _question):
            r = self.client.post("/generate/script/chat", json={
                "framework": "QBCore", "messages": [{"role": "user", "content": "a shop"}]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assert_settled(("released", "refund"))
        self.assertEqual(self.credits(), 20)

    def test_the_legacy_generators(self):
        body = {"name": "Vagos", "zone": "East LS", "style": "street", "tone": "gritty"}
        with mock.patch.object(main, "generate_gang_lore", _lore_ok):
            self.assertEqual(self.client.post("/generate/lore", json=body).status_code, 200)
        with mock.patch.object(main, "generate_gang_lore", _lore_down), self.assertLogs("rpforge", level="ERROR"):
            self.assertEqual(self.client.post("/generate/lore", json=body).status_code, 500)
        self.assert_settled(("kept", None), ("released", "refund"))
        self.assertEqual(self.credits(), 19)

    # ── streams ─────────────────────────────────────────────────────────────

    def test_a_delivered_and_a_failed_stream(self):
        body = {"description": "a hud", "framework": "QBCore"}
        with mock.patch.object(main, "stream_generate_script", _stream_ok):
            self.assertEqual(self.client.post("/generate/script/stream", json=body).status_code, 200)
        with mock.patch.object(main, "stream_generate_script", _stream_unusable):
            self.assertEqual(self.client.post("/generate/script/stream", json=body).status_code, 200)
        self.assert_settled(("kept", None), ("released", "refund"))
        self.assertEqual(self.credits(), 19)

    def run_stream(self, pipeline, until, how="cancel"):
        async def scenario():
            hold = main._reserve_credits(self.db, self.db.get(User, self.uid), 1, tier="standard")
            body = main._sse_response(pipeline.events(), self.db, self.uid, "script", {}, 1,
                                      fallback_model=pipeline.model, trial=hold)
            received = await leave(body, until, how)
            pipeline.release()
            await settle()
            return received
        return asyncio.run(scenario())

    def test_a_client_that_leaves_while_the_code_is_written(self):
        for how in ("send", "cancel"):
            with self.subTest(how=how):
                self.setUp()
                self.run_stream(Pipeline(pause={"writing"}), lambda r: text_of(r) != "", how)
                self.assert_settled(("released", "refund"))
                self.assertEqual(self.credits(), 20)

    def test_a_client_that_leaves_after_the_commit_point(self):
        committed = lambda r: any(e.get("type") == "committed" for e in sse_events(r))  # noqa: E731
        self.run_stream(Pipeline(pause={"checks"}), committed)
        self.assert_settled(("kept", None))
        self.assertEqual(self.credits(), 19)

    def test_a_stream_that_was_never_read(self):
        async def scenario():
            hold = main._reserve_credits(self.db, self.db.get(User, self.uid), 1, tier="standard")
            body = main._sse_response(Pipeline().events(), self.db, self.uid, "script", {}, 1, trial=hold)
            await body.aclose()
        asyncio.run(scenario())
        self.assert_settled(("released", "refund"))
        self.assertEqual(self.credits(), 20)

    # ── the chat ────────────────────────────────────────────────────────────

    def chat(self, **body):
        cid = self.client.post("/chat/conversations", json={}).json()["id"]
        return self.client.post(f"/chat/conversations/{cid}/message", json=body)

    def test_a_chat_build_delivered_and_failed(self):
        build = {"action": "build", "text": "a drug lab with a small menu", "framework": "QBCore"}
        with mock.patch.object(main, "stream_generate_script", _stream_ok):
            self.assertEqual(self.chat(**build).status_code, 200)
        with mock.patch.object(main, "stream_generate_script", _stream_unusable):
            self.assertEqual(self.chat(**build).status_code, 200)
        self.assert_settled(("kept", None), ("released", "refund"))
        self.assertEqual(self.credits(), 19)

    def test_a_chat_build_that_cannot_start(self):
        with mock.patch.object(chat_store, "add_pending", side_effect=RuntimeError("no placeholder")):
            with self.assertRaises(RuntimeError):
                self.chat(action="build", text="a drug lab with a small menu", framework="QBCore")
        self.assert_settled(("released", "refund"))
        self.assertEqual(self.credits(), 20)

    def test_a_chat_conversion(self):
        with mock.patch.object(main, "stream_convert_script", _convert_ok):
            r = self.chat(action="convert", code="ESX = exports['es_extended']:getSharedObject()",
                          from_framework="ESX", framework="QBCore")
        self.assertEqual(r.status_code, 200, r.text)
        self.assert_settled(("kept", None))
        self.assertEqual(self.credits(), 19)


# ─── The run ceiling ──────────────────────────────────────────────────────────

SLOW = 1.0      # how long the slow runs below take: delivered, when nothing stops them
CEILING = 0.05  # the ceiling these tests run under


def _slow(answer):
    """A model call that takes SLOW seconds and then answers."""
    async def run(*args, **kwargs):
        await asyncio.sleep(SLOW)
        return answer
    return run


async def _stream_slow(*args, model=None, **kwargs):
    yield "chunk", "=== fxmanifest.lua ===\n"
    yield "committed", None
    await asyncio.sleep(SLOW)
    yield "done", dict(RESULT, model=model)


class RunCeilingTest(unittest.TestCase):
    """One run may take main.RUN_MAX_SECONDS. The sweeper gives a hold back by
    its age alone, two hours after it was taken, and until 2026-11-10 nothing
    ended a run before that: one still going then had its hold swept and was
    delivered with nothing charged. Now it is stopped long before — never
    delivered, its hold returned once, and the user told why."""

    def setUp(self):
        self.db = make_session()
        self.uid = make_user(self.db, credits=20).id

        def override_db():
            try:
                yield self.db
            finally:
                self.db.close()
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, self.uid)
        self.client = TestClient(main.app)
        for limiter in (rate_limit.generate_user_limiter, rate_limit.generate_ip_limiter, rate_limit.api_limiter):
            limiter.reset()
        self.finished = []

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def credits(self):
        return wallet(self.db, self.uid)[3]

    def ceiling(self):
        return mock.patch.object(main, "RUN_MAX_SECONDS", CEILING)

    def on_finish(self, gen, error):
        self.finished.append((gen.id if gen is not None else None, error))
        return {}

    def run_to_its_end(self, pipeline):
        """Hold a Standard credit and read the stream until it ends by itself;
        then open the pipeline's gates, as a run nobody stopped would find
        them. Returns the hold and the SSE events."""
        async def scenario():
            hold = main._reserve_credits(self.db, self.db.get(User, self.uid), 1, tier="standard")
            body = main._sse_response(pipeline.events(), self.db, self.uid, "script", {}, 1,
                                      fallback_model=pipeline.model, on_finish=self.on_finish, trial=hold)

            async def read():
                return [item async for item in body if item != main._SSE_KEEP_ALIVE]
            try:
                received = await asyncio.wait_for(read(), SLOW)
            except asyncio.TimeoutError:
                self.fail("the run was never stopped")
            pipeline.release()
            await settle()
            return hold, sse_events(received)
        with self.ceiling(), self.assertLogs("rpforge", level="WARNING") as logs:
            outcome = asyncio.run(scenario())
        self.assertIn("run ceiling", "\n".join(logs.output))
        return outcome

    def test_the_ceiling_is_under_the_chats_dead_mark_and_far_under_the_sweep(self):
        # The chat calls a placeholder dead after PENDING_STALE_AFTER and the
        # sweeper returns a hold after STALE_AFTER: a living run must be over
        # before the first, and long before the second.
        self.assertLess(main.RUN_MAX_SECONDS, chat_store.PENDING_STALE_AFTER.total_seconds())
        self.assertLessEqual(main.RUN_MAX_SECONDS, credit_holds.STALE_AFTER.total_seconds() / 2)

    def test_a_run_over_the_ceiling_is_stopped_and_its_hold_returned(self):
        for gate in ("writing", "checks"):   # before and after the commit point
            with self.subTest(gate=gate):
                self.setUp()
                pipeline = Pipeline(pause={gate})
                _hold, events = self.run_to_its_end(pipeline)
                self.assertTrue(pipeline.cancelled, "the model call was stopped")
                self.assertEqual(events[-1]["type"], "error")
                self.assertEqual(statuses(self.db), [("released", "refund")])
                self.assertEqual(self.credits(), 20)
                gen = self.db.query(Generation).one()
                self.assertEqual(gen.credits_charged, 0)
                self.assertTrue(gen.failure.startswith("timeout: "), gen.failure)

    def test_a_run_over_the_ceiling_is_not_delivered_for_free(self):
        # What a run that outlived its hold used to get: swept at two hours,
        # then delivered with 0 credits charged. Stopped at the ceiling, there
        # is no run left to deliver — not when its gates open, not after the
        # sweep's two hours.
        pipeline = Pipeline(pause={"checks"})   # the code is written; the checks never end
        hold, events = self.run_to_its_end(pipeline)
        age(self.db, hold, OLD)
        credit_holds.sweep(self.db)
        self.assertFalse(pipeline.finished)
        self.assertEqual([e["type"] for e in events if e["type"] in ("done", "error")], ["error"])
        self.assertEqual(self.db.query(Generation).filter(Generation.output.isnot(None)).count(), 0)
        self.assertEqual(len(self.finished), 1)
        self.assertIsNone(self.finished[0][0], "the thread was told of a failure, never handed a build")

    def test_the_ceiling_and_the_sweep_give_the_hold_back_once(self):
        hold, _events = self.run_to_its_end(Pipeline(pause={"checks"}))
        self.assertEqual(self.credits(), 20)                 # back, from the ceiling
        age(self.db, hold, OLD)                              # … and its two hours pass
        self.assertEqual(credit_holds.sweep(self.db), 0)
        self.assertEqual(self.credits(), 20, "the sweep found the hold settled and returned nothing more")
        self.assertEqual(statuses(self.db), [("released", "refund")])

    def test_the_user_is_told_how_long_it_ran_and_that_nothing_was_charged(self):
        _hold, events = self.run_to_its_end(Pipeline(pause={"writing"}))
        self.assertEqual(self.finished, [(None, events[-1]["message"])])
        self.assertIn("was stopped after", events[-1]["message"])
        self.assertTrue(events[-1]["message"].endswith("No credit was charged."), events[-1]["message"])
        # … in the real ceiling's minutes
        self.assertIn(f"after {main.RUN_MAX_SECONDS // 60} minutes", str(main._run_timed_out()))

    def test_a_run_inside_the_ceiling_is_delivered_and_the_ceiling_goes_with_it(self):
        async def scenario():
            hold = main._reserve_credits(self.db, self.db.get(User, self.uid), 1, tier="standard")
            body = main._sse_response(Pipeline().events(), self.db, self.uid, "script", {}, 1, trial=hold)
            received = [item async for item in body]
            await asyncio.sleep(CEILING * 3)   # the ceiling's moment comes and goes
            await settle()
            return sse_events(received)
        with self.ceiling(), self.assertNoLogs("rpforge", level="WARNING"):   # nothing left to stop
            events = asyncio.run(scenario())
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(statuses(self.db), [("kept", None)])
        self.assertEqual(self.credits(), 19)
        self.assertEqual(self.db.query(Generation).count(), 1)

    def test_a_client_gone_after_the_commit_point_still_finds_the_outcome_in_the_thread(self):
        async def scenario():
            pipeline = Pipeline(pause={"checks"})
            hold = main._reserve_credits(self.db, self.db.get(User, self.uid), 1, tier="standard")
            body = main._sse_response(pipeline.events(), self.db, self.uid, "script", {}, 1,
                                      fallback_model=pipeline.model, on_finish=self.on_finish, trial=hold)
            await leave(body, lambda r: any(e.get("type") == "committed" for e in sse_events(r)), "cancel")
            await asyncio.sleep(CEILING * 4)   # nobody is reading; the run goes on to its ceiling
        with self.ceiling(), self.assertLogs("rpforge", level="WARNING"):
            asyncio.run(scenario())
        self.assertEqual(len(self.finished), 1, "on_finish wrote the outcome with no client there")
        self.assertIn("was stopped after", self.finished[0][1])
        self.assertEqual(statuses(self.db), [("released", "refund")])
        self.assertEqual(self.credits(), 20)

    def test_the_endpoints_that_answer_in_one_piece_have_the_same_ceiling(self):
        script = dict(RESULT)
        convert = {"title": "conv", "files": [{"name": "server.lua", "language": "lua", "content": "print(2)"}],
                   "truncated": False, "validated": True, "validation_errors": [],
                   "model": "claude-sonnet-5-5", "usage": {"output_tokens": 100}}
        calls = {
            "/generate/script": ("generate_script", script, {"description": "a hud", "framework": "QBCore"}),
            "/generate/script/chat": ("chat_script", {"type": "script", "result": script},
                                      {"framework": "QBCore", "messages": [{"role": "user", "content": "a shop"}]}),
            "/generate/convert": ("convert_script", convert,
                                  {"code": "ESX = exports['es_extended']:getSharedObject()",
                                   "from_framework": "ESX", "to_framework": "QBCore"}),
        }
        for path, (function, answer, body) in calls.items():
            with self.subTest(path):
                self.setUp()
                with self.ceiling(), mock.patch.object(main, function, _slow(answer)), \
                        self.assertLogs("rpforge", level="WARNING"):
                    r = self.client.post(path, json=body)
                self.assertEqual(r.status_code, 500, r.text)
                self.assertIn("was stopped after", r.json()["detail"])
                self.assertTrue(r.json()["detail"].endswith("No credit was charged."), r.json()["detail"])
                self.assertEqual(statuses(self.db), [("released", "refund")])
                self.assertEqual(self.credits(), 20)
                self.assertTrue(self.db.query(Generation).one().failure.startswith("timeout: "))

    def test_a_timeout_of_the_runs_own_is_not_the_ceiling(self):
        # A model call that times out by itself long before the ceiling is the
        # endpoint's ordinary failure, not a run that took too long.
        async def gives_up():
            raise asyncio.TimeoutError()
        with self.assertRaises(asyncio.TimeoutError):   # not _run_timed_out's UnusableOutputError
            asyncio.run(main._within_run_limit(gives_up()))

    def test_a_chat_build_over_the_ceiling_says_so_in_the_thread_and_frees_it(self):
        cid = self.client.post("/chat/conversations", json={}).json()["id"]
        build = {"action": "build", "text": "a drug lab with a small menu", "framework": "QBCore"}
        with self.ceiling(), mock.patch.object(main, "stream_generate_script", _stream_slow), \
                self.assertLogs("rpforge", level="WARNING"):
            r = self.client.post(f"/chat/conversations/{cid}/message", json=build)
        self.assertEqual(r.status_code, 200, r.text)
        last = self.client.get(f"/chat/conversations/{cid}").json()["messages"][-1]
        self.assertEqual(last["kind"], "error")
        self.assertIn("was stopped after", last["content"])
        self.assertTrue(last["content"].endswith("No credit was charged."), last["content"])
        self.assertEqual(statuses(self.db), [("released", "refund")])
        self.assertEqual(self.credits(), 20)
        # The placeholder is gone, so the thread takes the next build (409 "busy" otherwise).
        with mock.patch.object(main, "stream_generate_script", _stream_ok):
            r = self.client.post(f"/chat/conversations/{cid}/message", json=build)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(statuses(self.db), [("released", "refund"), ("kept", None)])
        self.assertEqual(self.credits(), 19)


# ─── Every settle call passes the hold on ─────────────────────────────────────

class HoldIsPassedOnTest(unittest.TestCase):
    """The row is settled by whoever gets the hold back, so a call that settles
    the money without it leaves the row open for the sweeper: a second refund,
    or a delivered build for free. Every such call in main.py passes `trial=`;
    the one exception records a run whose hold was already released
    (credits_cost=0)."""

    SETTLERS = {"_save_generation", "_fail_no_charge", "_refund_credits", "_sse_response", "_release_chat_hold"}

    def test_every_settle_call_passes_trial(self):
        path = os.path.join(os.path.dirname(__file__), os.pardir, "main.py")
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        missing, seen = [], 0
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in self.SETTLERS):
                continue
            seen += 1
            keywords = {k.arg: k.value for k in node.keywords}
            if "trial" in keywords:
                continue
            cost = keywords.get("credits_cost")
            if node.func.id == "_save_generation" and isinstance(cost, ast.Constant) and cost.value == 0:
                continue
            missing.append(f"main.py:{node.lineno} {node.func.id}")
        self.assertGreater(seen, 30, "the settle calls were not found — did they move?")
        self.assertEqual(missing, [])

    def test_the_gates_result_is_never_thrown_away(self):
        path = os.path.join(os.path.dirname(__file__), os.pardir, "main.py")
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        bare = [f"main.py:{node.lineno}" for node in ast.walk(tree)
                if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Name) and node.value.func.id == "_reserve_credits"]
        self.assertEqual(bare, [])


# ─── What the chat says, the loop, user deletion ──────────────────────────────

class StaleTextTest(unittest.TestCase):
    def test_the_stale_build_text_names_the_automatic_return(self):
        text = chat_store.STALE_PENDING_TEXT
        self.assertIn("returned automatically, about two hours after the build started", text)
        # A build that was running when this shipped has no row to give back.
        self.assertIn("If they are not, contact support.", text)

    def test_a_hold_is_swept_only_after_the_chat_calls_its_build_dead(self):
        self.assertGreater(credit_holds.STALE_AFTER, chat_store.PENDING_STALE_AFTER)
        self.assertEqual(credit_holds.STALE_AFTER, timedelta(hours=2))


class SweeperLoopTest(unittest.TestCase):
    def test_one_pass_sweeps_through_a_session_of_its_own(self):
        db = make_session()
        user = make_user(db)
        hold = main._reserve_credits(db, user, 4, tier="advanced")
        age(db, hold, OLD)
        factory = sessionmaker(bind=db.get_bind())
        with mock.patch.object(main, "SessionLocal", factory), self.assertLogs("rpforge", level="INFO"):
            self.assertEqual(main._sweep_holds_once(), 1)
        self.assertEqual(wallet(db, user.id), (0, 0, 0, 5))

    def test_the_loop_keeps_sweeping_and_survives_a_failed_pass(self):
        calls = []

        def once():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("database away")
            return 0

        async def scenario():
            with mock.patch.object(main, "_sweep_holds_once", once), \
                    mock.patch.object(credit_holds, "SWEEP_INTERVAL_SECONDS", 0.01):
                task = asyncio.ensure_future(main._hold_sweeper())
                for _ in range(200):
                    if len(calls) >= 3:
                        break
                    await asyncio.sleep(0.01)
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        with self.assertLogs("rpforge", level="ERROR"):
            asyncio.run(scenario())
        self.assertGreaterEqual(len(calls), 3)

    def test_the_app_starts_the_loop(self):
        self.assertIn("_hold_sweeper()", inspect.getsource(main.lifespan))


class UserDeletionTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.admin = make_user(self.db, email="admin@test.io", is_admin=True)
        self.target = make_user(self.db, email="doomed@test.io")

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.admin
        trust_admin_session(main)
        self.client = TestClient(main.app)
        rate_limit.api_limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)
        main.app.dependency_overrides.pop(main.admin_session, None)

    def test_deleting_a_user_deletes_their_holds(self):
        target_id = self.target.id
        main._reserve_credits(self.db, self.target, 1)
        mine = main._reserve_credits(self.db, self.admin, 1)
        r = self.client.delete(f"/admin/users/{target_id}")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([row.id for row in hold_rows(self.db)], [mine.id])


if __name__ == "__main__":
    unittest.main()
