"""Tests for the two-tier model system (2026-08-02).

Covers:
  - tier config + pricing math (model_tiers.py)
  - tier-aware credit gate + deduction (main._reserve_credits / _save_generation)
  - the /generate/script endpoint charging the tier price on success and nothing
    on failure, on both tiers
  - Opus omitting `temperature` (which Opus 4.8 rejects with a 400)
  - the /admin/costs aggregation

Run directly:  python3 tests/test_model_tiers.py
"""
import asyncio
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User, Generation, get_db
from auth import get_current_user
import model_tiers
import ai_generator
import main
from models import Purchase
from pricing import CREDIT_PACKS, COST_FLOOR_PER_CREDIT, current_price_cents


def make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def make_user(db, credits=0, **kw):
    user = User(email=kw.pop("email", "u@test.io"), password_hash="x",
                credits=credits, generations_used=0, email_verified=True, **kw)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# ─── Tier config ──────────────────────────────────────────────────────────────

class TierConfigTest(unittest.TestCase):
    def test_standard_is_one_credit_sonnet(self):
        # Business constraint: Standard tier must stay 1 credit.
        self.assertEqual(model_tiers.tier_credits("standard"), 1)
        self.assertEqual(model_tiers.tier_model("standard"), "claude-sonnet-4-6")

    def test_advanced_is_four_credit_opus(self):
        self.assertEqual(model_tiers.tier_credits("advanced"), 4)
        self.assertEqual(model_tiers.tier_model("advanced"), "claude-opus-4-8")

    def test_resolve_unknown_defaults_standard(self):
        for bad in (None, "", "  ", "premium", "opus"):
            self.assertEqual(model_tiers.resolve_tier(bad), "standard", bad)
        self.assertEqual(model_tiers.resolve_tier("ADVANCED"), "advanced")

    def test_reverse_map(self):
        self.assertEqual(model_tiers.tier_for_model("claude-opus-4-8"), "advanced")
        self.assertEqual(model_tiers.tier_for_model("claude-sonnet-4-6"), "standard")
        self.assertIsNone(model_tiers.tier_for_model("claude-haiku-4-5"))

    def test_opus_rejects_sampling_params(self):
        self.assertFalse(model_tiers.model_supports_temperature("claude-opus-4-8"))
        self.assertTrue(model_tiers.model_supports_temperature("claude-sonnet-4-6"))


class PricingTest(unittest.TestCase):
    def test_sonnet_cost(self):
        usage = {"input_tokens": 1_000_000, "output_tokens": 1_000_000,
                 "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
        # 1M in @ $3 + 1M out @ $15 = $18
        self.assertAlmostEqual(model_tiers.usage_cost_usd("claude-sonnet-4-6", usage), 18.0, places=6)

    def test_opus_cost_with_cache(self):
        usage = {"input_tokens": 0, "output_tokens": 4600,
                 "cache_read_input_tokens": 40000, "cache_creation_input_tokens": 0}
        # 40k cache-read @ $0.50/M = $0.02 ; 4600 out @ $25/M = $0.115
        self.assertAlmostEqual(model_tiers.usage_cost_usd("claude-opus-4-8", usage), 0.135, places=6)

    def test_unknown_model_or_no_usage_is_zero(self):
        self.assertEqual(model_tiers.usage_cost_usd("claude-haiku-4-5", {"output_tokens": 100}), 0.0)
        self.assertEqual(model_tiers.usage_cost_usd("claude-opus-4-8", None), 0.0)


# ─── Tier-aware gate + deduction ──────────────────────────────────────────────

class TierCreditGateTest(unittest.TestCase):
    def test_advanced_cost_requires_full_price_upfront(self):
        db = make_session()
        cost = model_tiers.tier_credits("advanced")  # 4
        user = make_user(db, credits=2)
        # 2 credits can't cover a full-price Advanced hold; the gate rejects it
        # and debits nothing.
        with self.assertRaises(HTTPException) as ctx:
            main._reserve_credits(db, user, cost)
        self.assertEqual(ctx.exception.status_code, 402)
        self.assertEqual(ctx.exception.detail["required"], cost)
        self.assertEqual(user.credits, 2)

    def test_pro_cost_requires_six(self):
        db = make_session()
        cost = model_tiers.tier_credits("pro")  # 6
        self.assertEqual(cost, 6)
        user = make_user(db, credits=5)
        with self.assertRaises(HTTPException):
            main._reserve_credits(db, user, cost)   # 5 < 6
        self.assertEqual(user.credits, 5)

    def test_exact_balance_passes_and_debits(self):
        db = make_session()
        cost = model_tiers.tier_credits("advanced")  # 4
        user = make_user(db, credits=cost)
        main._reserve_credits(db, user, cost)   # exact balance must not raise
        self.assertEqual(user.credits, 0)       # hold debited at the gate


class TierDeductionTest(unittest.TestCase):
    # gate (_reserve_credits) debits the tier price; _save_generation keeps the
    # hold on success and refunds it on failure — never a second decrement.
    def test_advanced_success_holds_four_and_records(self):
        db = make_session()
        user = make_user(db, credits=5)
        usage = {"output_tokens": 4600}
        main._reserve_credits(db, user, 4)                    # gate → 1
        main._save_generation(db, user, "script", {"d": 1}, {"files": [1]},
                              credits_cost=4, model="claude-opus-4-8", usage=usage)
        self.assertEqual(user.credits, 1)  # 5 − 4, debited once (at the gate)
        g = db.query(Generation).one()
        self.assertEqual(g.credits_charged, 4)
        self.assertEqual(g.model, "claude-opus-4-8")
        self.assertIn("4600", g.token_usage)

    def test_advanced_failure_refunds_but_records_cost(self):
        db = make_session()
        user = make_user(db, credits=5)
        usage = {"output_tokens": 4600}
        main._reserve_credits(db, user, 4)                    # gate → 1
        main._save_generation(db, user, "script", {"d": 1}, None,
                              credits_cost=4, model="claude-opus-4-8", usage=usage)
        self.assertEqual(user.credits, 5)  # hold released → back to 5
        g = db.query(Generation).one()
        self.assertEqual(g.credits_charged, 0)
        # ...but the real Anthropic spend is still recorded for the admin view.
        self.assertEqual(g.model, "claude-opus-4-8")
        self.assertIsNotNone(g.token_usage)

    def test_pro_success_holds_six(self):
        db = make_session()
        user = make_user(db, credits=6)
        main._reserve_credits(db, user, 6)                    # gate → 0
        main._save_generation(db, user, "script", {"d": 1}, {"files": [1]},
                              credits_cost=6, model="claude-opus-5")
        self.assertEqual(user.credits, 0)
        self.assertEqual(db.query(Generation).one().credits_charged, 6)

    def test_standard_still_one_credit(self):
        db = make_session()
        user = make_user(db, credits=5)
        main._reserve_credits(db, user, 1)                    # gate → 4
        main._save_generation(db, user, "script", {"d": 1}, {"files": [1]},
                              credits_cost=1, model="claude-sonnet-4-6")
        self.assertEqual(user.credits, 4)


# ─── _claude_complete omits temperature for Opus ──────────────────────────────

class OpusNoTemperatureTest(unittest.TestCase):
    def _capture_kwargs(self, model):
        captured = {}

        def _resp():
            class _Resp:
                stop_reason = "end_turn"
                content = [type("B", (), {"text": "hi"})()]
                usage = type("U", (), {
                    "input_tokens": 1, "output_tokens": 1,
                    "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
                })()
            return _Resp()

        class _FakeMessages:
            async def create(self, **kwargs):          # Standard (16k) path
                captured.update(kwargs)
                return _resp()

            def stream(self, **kwargs):                # Advanced (32k) streams
                captured.update(kwargs)
                class _CM:
                    async def __aenter__(self_inner):
                        return self_inner
                    async def __aexit__(self_inner, *a):
                        return False
                    async def get_final_message(self_inner):
                        return _resp()
                return _CM()

        class _FakeClient:
            messages = _FakeMessages()

        with mock.patch.object(ai_generator, "_get_anthropic_client", lambda: _FakeClient()), \
             mock.patch.object(ai_generator, "_load_system_prompt", lambda: [{"type": "text", "text": "sys"}]):
            asyncio.get_event_loop().run_until_complete(
                ai_generator._claude_complete([{"role": "user", "content": "x"}], model=model)
            )
        return captured

    def test_opus_omits_temperature(self):
        kw = self._capture_kwargs("claude-opus-4-8")
        self.assertNotIn("temperature", kw)  # Opus 4.8 400s on temperature
        self.assertEqual(kw["model"], "claude-opus-4-8")

    def test_sonnet_keeps_temperature(self):
        kw = self._capture_kwargs("claude-sonnet-4-6")
        self.assertIn("temperature", kw)


# ─── Pro (Opus 5): effort + streaming + thinking-first response parsing ────────

class ProTierCallTest(unittest.TestCase):
    def _run(self, model, content):
        captured = {"used": None}

        class _Resp:
            stop_reason = "end_turn"
            usage = type("U", (), {"input_tokens": 1, "output_tokens": 1,
                                   "cache_read_input_tokens": 0,
                                   "cache_creation_input_tokens": 0})()
            def __init__(self, c): self.content = c

        class _FakeMessages:
            async def create(self, **kwargs):
                captured["used"] = "create"; captured.update(kwargs)
                return _Resp(content)

            def stream(self, **kwargs):
                captured["used"] = "stream"; captured.update(kwargs)
                class _CM:
                    async def __aenter__(s): return s
                    async def __aexit__(s, *a): return False
                    async def get_final_message(s): return _Resp(content)
                return _CM()

        class _FakeClient:
            messages = _FakeMessages()

        with mock.patch.object(ai_generator, "_get_anthropic_client", lambda: _FakeClient()), \
             mock.patch.object(ai_generator, "_load_system_prompt", lambda: [{"type": "text", "text": "sys"}]):
            text, truncated, usage = asyncio.get_event_loop().run_until_complete(
                ai_generator._claude_complete([{"role": "user", "content": "x"}], model=model)
            )
        return text, captured

    def test_pro_sets_effort_and_streams(self):
        block = type("B", (), {"type": "text", "text": "=== fxmanifest.lua ==="})()
        _, cap = self._run("claude-opus-5", [block])
        self.assertEqual(cap["used"], "stream")               # Pro remains streamed
        self.assertEqual(cap["output_config"], {"effort": "high"})
        self.assertEqual(cap["max_tokens"], 32000)
        self.assertNotIn("temperature", cap)                  # Opus 5 400s on temperature

    def test_pro_live_stream_uses_32k_high_and_logs_actual_settings(self):
        captured = {}
        response = type("Resp", (), {
            "stop_reason": "max_tokens",
            "usage": type("Usage", (), {"output_tokens": 32000})(),
        })()

        class FakeStream:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            @property
            def text_stream(self):
                async def chunks():
                    yield "=== fxmanifest.lua ===\n"
                return chunks()

            async def get_final_message(self):
                return response

        def stream(**kwargs):
            captured.update(kwargs)
            return FakeStream()

        client = type("Client", (), {})()
        client.messages = type("Messages", (), {})()
        client.messages.stream = stream

        async def collect():
            return [event async for event in ai_generator._claude_stream(
                [{"role": "user", "content": "delivery job"}], model="claude-opus-5"
            )]

        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client), \
             mock.patch.object(ai_generator, "_load_system_prompt", return_value=[]), \
             self.assertLogs(ai_generator.logger, level="INFO") as logs:
            events = asyncio.get_event_loop().run_until_complete(collect())
        self.assertEqual(captured["max_tokens"], 32000)
        self.assertEqual(captured["output_config"], {"effort": "high"})
        self.assertNotIn("temperature", captured)
        self.assertTrue(events[-1][1]["truncated"])
        self.assertEqual(events[-1][1]["usage"]["output_tokens"], 32000)
        self.assertTrue(any("max_tokens=32000 effort=high" in line for line in logs.output))

    def test_thinking_block_first_is_skipped(self):
        # Opus 5 has thinking on by default → a thinking block precedes the text.
        thinking = type("B", (), {"type": "thinking", "thinking": ""})()
        text_block = type("B", (), {"type": "text", "text": "=== fxmanifest.lua ==="})()
        text, _ = self._run("claude-opus-5", [thinking, text_block])
        self.assertEqual(text, "=== fxmanifest.lua ===")      # NOT the thinking block

    def test_all_thinking_response_yields_empty(self):
        thinking = type("B", (), {"type": "thinking", "thinking": "..."})()
        text, _ = self._run("claude-opus-5", [thinking])
        self.assertEqual(text, "")                            # usability gate then rejects it


# ─── Endpoint: tier price charged on success, nothing on failure ──────────────

class ScriptTierEndpointTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user = User(email="tier@test.io", password_hash="x",
                         credits=5, generations_used=0, email_verified=True)
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(main.app)
        from rate_limit import generate_user_limiter, generate_ip_limiter
        generate_user_limiter.reset()
        generate_ip_limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def _output(self, model):
        return {"title": "hud", "framework": "QBCore", "files": [
                    {"name": "fxmanifest.lua", "language": "lua", "content": "game 'gta5'"},
                    {"name": "client.lua", "language": "lua", "content": "print('x')"},
                ], "truncated": False, "model": model, "usage": {"output_tokens": 100}}

    def test_advanced_success_charges_four(self):
        with mock.patch.object(main, "generate_script",
                               mock.AsyncMock(return_value=self._output("claude-opus-4-8"))):
            res = self.client.post("/generate/script", json={
                "description": "a hud", "framework": "QBCore", "model": "advanced"})
        self.assertEqual(res.status_code, 200, res.text)
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 1)  # 5 − 4
        g = self.db.query(Generation).one()
        self.assertEqual(g.credits_charged, 4)
        self.assertEqual(g.model, "claude-opus-4-8")

    def test_standard_success_charges_one(self):
        with mock.patch.object(main, "generate_script",
                               mock.AsyncMock(return_value=self._output("claude-sonnet-4-6"))):
            res = self.client.post("/generate/script", json={
                "description": "a hud", "framework": "QBCore"})  # default tier
        self.assertEqual(res.status_code, 200, res.text)
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 4)

    def test_advanced_failure_charges_nothing(self):
        err = ai_generator.UnusableOutputError("no usable resource",
                                               usage={"output_tokens": 100}, model="claude-opus-4-8")
        with mock.patch.object(main, "generate_script", mock.AsyncMock(side_effect=err)):
            res = self.client.post("/generate/script", json={
                "description": "a hud", "framework": "QBCore", "model": "advanced"})
        self.assertEqual(res.status_code, 500)
        self.assertIn("No credit was charged", res.json()["detail"])
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 5)  # untouched on failure
        g = self.db.query(Generation).one()
        self.assertEqual(g.credits_charged, 0)
        self.assertEqual(g.model, "claude-opus-4-8")  # spend still recorded

    def test_insufficient_for_advanced_but_ok_for_standard(self):
        self.user.credits = 2
        self.db.commit()
        with mock.patch.object(main, "generate_script",
                               mock.AsyncMock(return_value=self._output("claude-opus-4-8"))):
            res = self.client.post("/generate/script", json={
                "description": "x", "framework": "QBCore", "model": "advanced"})
        self.assertEqual(res.status_code, 402)
        self.assertEqual(res.json()["detail"]["required"], 4)
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 2)  # gate blocked before any call


# ─── Admin cost aggregation ───────────────────────────────────────────────────

class AdminCostsTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.admin = User(email="a@test.io", password_hash="x", credits=0,
                          is_admin=True, email_verified=True)
        self.db.add(self.admin)
        self.db.commit()
        self.db.refresh(self.admin)

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.admin
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def test_costs_grouped_by_tier(self):
        # One successful Advanced generation with known usage.
        main._save_generation(
            self.db, self.admin, "script", {"d": 1}, {"files": [1]},
            credits_cost=4, model="claude-opus-4-8",
            usage={"input_tokens": 0, "output_tokens": 4600,
                   "cache_read_input_tokens": 40000, "cache_creation_input_tokens": 0},
        )
        r = self.client.get("/admin/costs")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        adv = next(t for t in body["tiers"] if t["tier"] == "advanced")
        self.assertEqual(adv["generations"], 1)
        self.assertEqual(adv["successes"], 1)
        self.assertEqual(adv["credits_charged"], 4)
        # $0.135 real cost (0.02 cache-read + 0.115 output); €1.44 revenue.
        self.assertAlmostEqual(adv["usd_cost"], 0.135, places=3)
        # Revenue is credits × the rate the endpoint reports. Asserting a literal
        # here used to pin 4 × €0.36; that number is now derived and moves when
        # the launch promo ends, so pin the relationship, not the value.
        rate = body["price_per_credit_eur"]
        self.assertAlmostEqual(adv["revenue_eur"], round(4 * rate, 4), places=4)
        self.assertIn("blended from current list prices", body["price_per_credit_basis"])


class PerCreditRateTest(unittest.TestCase):
    """`_PRICE_PER_CREDIT_EUR` was hardcoded at 0.36 — "the Builder rate".

    PR #17 moved every price and added a launch set. During the promo every pack
    is below 0.36 (Starter €0.349, Builder €0.320, Studio €0.307), so a fixed
    0.36 overstated admin revenue and margin by up to 15%, entirely in the
    optimistic direction, in the window where launch prices sit at the €0.30
    cost floor. The rate is now taken from what was really charged.
    """

    def setUp(self):
        self.db = make_session()

    def _paid(self, pid, pack, credits, amount, granted):
        self.db.add(Purchase(id=pid, user_id=1, pack=pack, credits_purchased=credits,
                             amount=amount, currency="eur", payment_status="paid",
                             credits_granted=granted, bonus_credits=granted - credits))
        self.db.commit()

    def test_falls_back_to_current_list_prices_when_nothing_is_paid(self):
        rate, basis = main._price_per_credit_eur(self.db)
        expected = sum(current_price_cents(k) / 100 / p["credits"]
                       for k, p in CREDIT_PACKS.items()) / len(CREDIT_PACKS)
        self.assertAlmostEqual(rate, round(expected, 4), places=4)
        self.assertIn("no paid purchases yet", basis)

    def test_uses_what_was_actually_charged(self):
        self._paid("p1", "studio", 150, 4599, 150)          # launch Studio
        rate, basis = main._price_per_credit_eur(self.db)
        self.assertAlmostEqual(rate, round(45.99 / 150, 4), places=4)
        self.assertIn("realised", basis)

    def test_launch_bonus_credits_dilute_the_rate(self):
        # 10 paid credits + 3 bonus = 13 granted for €3.49. The bonus is free
        # revenue-wise, so the realised rate must drop, not stay at the list price.
        self._paid("p2", "starter", 10, 349, 13)
        rate, _ = self.db and main._price_per_credit_eur(self.db)
        self.assertAlmostEqual(rate, round(3.49 / 13, 4), places=4)
        self.assertLess(rate, 3.49 / 10)
        # And below the project's own per-credit cost floor.
        self.assertLess(rate, COST_FLOOR_PER_CREDIT)

    def test_unpaid_purchases_are_ignored(self):
        self._paid("p3", "studio", 150, 4599, 150)
        self.db.add(Purchase(id="p4", user_id=2, pack="builder", credits_purchased=50,
                             amount=1599, currency="eur", payment_status="pending",
                             credits_granted=0, bonus_credits=0))
        self.db.commit()
        rate, _ = main._price_per_credit_eur(self.db)
        self.assertAlmostEqual(rate, round(45.99 / 150, 4), places=4)

    def test_the_old_hardcoded_rate_is_gone(self):
        self.assertFalse(hasattr(main, "_PRICE_PER_CREDIT_EUR"),
                         "the hardcoded 0.36 blended rate must not come back")


if __name__ == "__main__":
    unittest.main(verbosity=2)
