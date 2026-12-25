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
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
from admin_session import trust_admin_session  # noqa: E402  (tests/ is on sys.path when run directly)

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User, Generation, Purchase, get_db
from auth import get_current_user
import admin_metrics
import model_tiers
import ai_generator
import main
from pricing import CREDIT_PACKS, COST_FLOOR_PER_CREDIT, current_price_cents
from stream_client import START_USAGE, FakeAnthropic, FakeMessageStream, cut_short, leave, settle, text_of
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)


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

class OutputBudgetTest(unittest.TestCase):
    """max_tokens is one generation's output budget, shared with the correction
    retry (2026-10-05): the first call may use all of it, the retry gets the rest."""

    def test_the_budgets(self):
        self.assertEqual({k: model_tiers.tier_max_tokens(k) for k in model_tiers.TIERS},
                         {"standard": 32768, "plus": 44000, "pro": 128000})
        # A run still going on the retired tier keeps the budget it was sold with.
        self.assertEqual(model_tiers.model_max_tokens("claude-opus-4-8"), 64000)

    def test_retry_gets_what_the_first_call_left(self):
        self.assertEqual(model_tiers.retry_max_tokens("claude-opus-5-6", 20000), 108000)
        self.assertEqual(model_tiers.retry_max_tokens("claude-opus-5-6", 64000), 64000)
        self.assertEqual(model_tiers.retry_max_tokens("claude-sonnet-5-6", 16000), 28000)
        self.assertEqual(model_tiers.retry_max_tokens("claude-sonnet-5-5", 16000), 16768)

    def test_no_retry_when_a_re_emit_would_not_fit(self):
        self.assertIsNone(model_tiers.retry_max_tokens("claude-opus-5-6", 64001))
        self.assertIsNone(model_tiers.retry_max_tokens("claude-sonnet-5-6", 22001))
        self.assertIsNone(model_tiers.retry_max_tokens("claude-sonnet-5-5", 30000))

    def test_unknown_first_usage_counts_as_half_the_budget(self):
        self.assertEqual(model_tiers.retry_max_tokens("claude-opus-5-6", None), 64000)
        self.assertEqual(model_tiers.retry_max_tokens("claude-opus-5-6", 0), 64000)

    def test_worst_case_never_exceeds_the_old_two_call_worst_case(self):
        # Old: two calls at half the budget each, the retry re-sending the first output.
        # New: first call X + retry (budget - X) output, retry input X, only when X <= budget/2.
        for key, cfg in model_tiers.TIERS.items():
            budget, price = cfg["max_tokens"], model_tiers.PRICING[cfg["model"]]
            half = budget // 2
            old = (2 * half * price["output"] + half * price["input"]) / 1e6
            for used in range(1000, budget + 1, 1000):
                retry = model_tiers.retry_max_tokens(cfg["model"], used)
                out = used + (retry or 0)
                new = (out * price["output"] + (used if retry else 0) * price["input"]) / 1e6
                self.assertLessEqual(out, budget, (key, used))
                self.assertLessEqual(new, old + 1e-9, (key, used))


class TierConfigTest(unittest.TestCase):
    def test_standard_is_one_credit_sonnet_5_5_with_explicit_low_effort(self):
        # Business constraint: Standard tier must stay 1 credit.
        self.assertEqual(model_tiers.tier_credits("standard"), 1)
        self.assertEqual(model_tiers.tier_model("standard"), "claude-sonnet-5-5")
        self.assertEqual(model_tiers.tier_max_tokens("standard"), 32768)
        # Sonnet 5.5 recalibrated its effort levels, so Standard sends its level
        # explicitly: low since 2026-10-03 — at high and then medium, thinking
        # used up the shared 16k budget before the files were finished.
        self.assertEqual(model_tiers.model_effort("claude-sonnet-5-5"), "low")
        self.assertFalse(model_tiers.model_supports_temperature("claude-sonnet-5-5"))

    def test_sonnet_5_5_pricing(self):
        self.assertEqual(model_tiers.PRICING["claude-sonnet-5-5"],
                         {"input": 2.0, "output": 10.0, "cache_read": 0.20, "cache_write": 2.50})
        usage = {"input_tokens": 1_000_000, "output_tokens": 1_000_000,
                 "cache_read_input_tokens": 1_000_000, "cache_creation_input_tokens": 1_000_000}
        self.assertAlmostEqual(model_tiers.usage_cost_usd("claude-sonnet-5-5", usage), 14.70)

    def test_legacy_sonnet_4_6_generations_stay_standard_and_priced(self):
        self.assertEqual(model_tiers.tier_for_model("claude-sonnet-4-6"), "standard")
        self.assertGreater(model_tiers.usage_cost_usd("claude-sonnet-4-6", {"output_tokens": 1000}), 0)
        # No longer a tier model, so it falls back to the default ceiling / no effort.
        self.assertEqual(model_tiers.model_max_tokens("claude-sonnet-4-6"), 16384)
        self.assertIsNone(model_tiers.model_effort("claude-sonnet-4-6"))

    def test_pro_is_two_credit_sonnet_5_6_with_explicit_medium_effort(self):
        cfg = model_tiers.TIERS["plus"]
        self.assertEqual((cfg["label"], cfg["credits"], cfg["model"], cfg["effort"]),
                         ("Pro", 2, "claude-sonnet-5-6", "medium"))
        self.assertEqual(model_tiers.RECOMMENDED_TIER, "plus")
        self.assertEqual(model_tiers.model_effort("claude-sonnet-5-6"), "medium")
        self.assertFalse(model_tiers.model_supports_temperature("claude-sonnet-5-6"))

    def test_advanced_is_retired_and_still_known(self):
        self.assertNotIn("advanced", model_tiers.TIERS)
        self.assertEqual(model_tiers.tier_credits("advanced"), 4)
        self.assertEqual(model_tiers.tier_model("advanced"), "claude-opus-4-8")
        self.assertEqual(model_tiers.tier_label("advanced"), "Advanced")
        with self.assertRaises(model_tiers.RetiredTierError):
            model_tiers.resolve_tier_strict("Advanced ")

    def test_rpforge_2_is_eight_credit_opus_5_6_with_explicit_medium_effort(self):
        self.assertEqual(model_tiers.tier_credits("pro"), 8)
        self.assertEqual(model_tiers.tier_model("pro"), "claude-opus-5-6")
        self.assertEqual(model_tiers.TIERS["pro"]["label"], "RPForge 2.0")
        # It sends its effort explicitly (medium since 2026-09-25).
        self.assertEqual(model_tiers.model_effort("claude-opus-5-6"), "medium")
        self.assertFalse(model_tiers.model_supports_temperature("claude-opus-5-6"))

    def test_the_new_models_pricing(self):
        usage = {"input_tokens": 1_000_000, "output_tokens": 1_000_000,
                 "cache_read_input_tokens": 1_000_000, "cache_creation_input_tokens": 1_000_000}
        for model in ("claude-opus-5-5", "claude-opus-5-6"):
            self.assertEqual(model_tiers.PRICING[model],
                             {"input": 4.0, "output": 20.0, "cache_read": 0.20, "cache_write": 5.00})
            self.assertAlmostEqual(model_tiers.usage_cost_usd(model, usage), 29.20)
        self.assertEqual(model_tiers.PRICING["claude-sonnet-5-6"],
                         {"input": 2.0, "output": 10.0, "cache_read": 0.10, "cache_write": 2.50})
        self.assertAlmostEqual(model_tiers.usage_cost_usd("claude-sonnet-5-6", usage), 14.60)

    def test_legacy_opus_5_generations_stay_pro_and_priced(self):
        self.assertEqual(model_tiers.tier_for_model("claude-opus-5"), "pro")
        self.assertEqual(model_tiers.tier_for_model("claude-opus-5-5"), "pro")
        self.assertGreater(model_tiers.usage_cost_usd("claude-opus-5", {"output_tokens": 1000}), 0)
        self.assertIsNone(model_tiers.tier_for_model("claude-unknown"))

    def test_resolve_unknown_defaults_standard(self):
        for bad in (None, "", "  ", "premium", "opus"):
            self.assertEqual(model_tiers.resolve_tier(bad), "standard", bad)
        self.assertEqual(model_tiers.resolve_tier("ADVANCED"), "advanced")

    def test_reverse_map(self):
        self.assertEqual(model_tiers.tier_for_model("claude-opus-4-8"), "advanced")
        self.assertEqual(model_tiers.tier_for_model("claude-sonnet-5-5"), "standard")
        self.assertEqual(model_tiers.tier_for_model("claude-sonnet-5-6"), "plus")
        self.assertEqual(model_tiers.tier_for_model("claude-opus-5-6"), "pro")
        self.assertIsNone(model_tiers.tier_for_model("claude-haiku-4-5"))

    def test_opus_rejects_sampling_params(self):
        self.assertFalse(model_tiers.model_supports_temperature("claude-opus-4-8"))
        self.assertFalse(model_tiers.model_supports_temperature("claude-sonnet-5-5"))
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

    def test_pro_cost_requires_eight(self):
        db = make_session()
        cost = model_tiers.tier_credits("pro")  # 8
        self.assertEqual(cost, 8)
        user = make_user(db, credits=7)
        with self.assertRaises(HTTPException):
            main._reserve_credits(db, user, cost)   # 7 < 8
        self.assertEqual(user.credits, 7)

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

    def test_pro_success_holds_eight(self):
        db = make_session()
        user = make_user(db, credits=8)
        main._reserve_credits(db, user, 8)                    # gate → 0
        main._save_generation(db, user, "script", {"d": 1}, {"files": [1]},
                              credits_cost=8, model="claude-opus-5-6")
        self.assertEqual(user.credits, 0)
        self.assertEqual(db.query(Generation).one().credits_charged, 8)

    def test_standard_still_one_credit(self):
        db = make_session()
        user = make_user(db, credits=5)
        main._reserve_credits(db, user, 1)                    # gate → 4
        main._save_generation(db, user, "script", {"d": 1}, {"files": [1]},
                              credits_cost=1, model="claude-sonnet-5-5")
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

    def test_sonnet_4_6_keeps_temperature(self):
        kw = self._capture_kwargs("claude-sonnet-4-6")
        self.assertIn("temperature", kw)

    def test_sonnet_5_5_omits_temperature(self):
        kw = self._capture_kwargs("claude-sonnet-5-5")
        self.assertNotIn("temperature", kw)  # Sonnet 5.5 400s on non-default temperature


# ─── RPForge 2.0 (Opus 5.6) and Pro (Sonnet 5.6): effort + streaming + thinking-first response parsing ────────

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
        _, cap = self._run("claude-opus-5-6", [block])
        self.assertEqual(cap["used"], "stream")               # Pro remains streamed
        self.assertEqual(cap["output_config"], {"effort": "medium"})
        self.assertEqual(cap["max_tokens"], 128000)
        self.assertNotIn("temperature", cap)                  # Opus 5.6 400s on temperature
        # Opus 5.6 400s on thinking {type: "disabled"} / budget_tokens, and has
        # no forced tool_choice — so neither may ever be sent.
        self.assertNotIn("thinking", cap)
        self.assertNotIn("tool_choice", cap)

    def test_pro_live_stream_uses_128k_medium_and_logs_actual_settings(self):
        captured = {}
        response = type("Resp", (), {
            "stop_reason": "max_tokens",
            "usage": type("Usage", (), {"output_tokens": 64000})(),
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
                [{"role": "user", "content": "delivery job"}], model="claude-opus-5-6"
            )]

        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client), \
             mock.patch.object(ai_generator, "_load_system_prompt", return_value=[]), \
             self.assertLogs(ai_generator.logger, level="INFO") as logs:
            events = asyncio.get_event_loop().run_until_complete(collect())
        self.assertEqual(captured["max_tokens"], 128000)
        self.assertEqual(captured["output_config"], {"effort": "medium"})
        self.assertNotIn("temperature", captured)
        self.assertTrue(events[-1][1]["truncated"])
        self.assertEqual(events[-1][1]["usage"]["output_tokens"], 64000)
        self.assertTrue(any("max_tokens=128000 effort=medium" in line for line in logs.output))

    def test_the_pro_tier_sends_what_sonnet_5_6_takes(self):
        block = type("B", (), {"type": "text", "text": "=== fxmanifest.lua ==="})()
        _, cap = self._run(model_tiers.tier_model("plus"), [block])
        self.assertEqual((cap["model"], cap["used"], cap["max_tokens"]), ("claude-sonnet-5-6", "stream", 44000))
        self.assertEqual(cap["output_config"], {"effort": "medium"})
        # Each of these is a 400 on Sonnet 5.6: sampling, a thinking budget or
        # none at all, a forced tool, a last turn written for the model.
        for name in ("temperature", "top_p", "top_k", "thinking", "tool_choice"):
            self.assertNotIn(name, cap)
        self.assertEqual(cap["messages"][-1]["role"], "user")

    def test_standard_sets_low_effort_and_streams(self):
        block = type("B", (), {"type": "text", "text": "=== fxmanifest.lua ==="})()
        _, cap = self._run(model_tiers.tier_model("standard"), [block])
        self.assertEqual(cap["model"], "claude-sonnet-5-5")
        self.assertEqual(cap["used"], "stream")               # effort tiers stream
        self.assertEqual(cap["output_config"], {"effort": "low"})
        self.assertEqual(cap["max_tokens"], 32768)
        self.assertNotIn("temperature", cap)
        # Sonnet 5.5 400s on thinking {type: "disabled"} / budget_tokens and on
        # forced tool_choice — so neither may ever be sent.
        self.assertNotIn("thinking", cap)
        self.assertNotIn("tool_choice", cap)

    def test_thinking_block_first_is_skipped(self):
        # Opus 5.6 has thinking always on → a thinking block precedes the text.
        thinking = type("B", (), {"type": "thinking", "thinking": ""})()
        text_block = type("B", (), {"type": "text", "text": "=== fxmanifest.lua ==="})()
        text, _ = self._run("claude-opus-5-6", [thinking, text_block])
        self.assertEqual(text, "=== fxmanifest.lua ===")      # NOT the thinking block

    def test_all_thinking_response_yields_empty(self):
        thinking = type("B", (), {"type": "thinking", "thinking": "..."})()
        text, _ = self._run("claude-opus-5-6", [thinking])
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

    def test_pro_success_charges_two(self):
        with mock.patch.object(main, "generate_script",
                               mock.AsyncMock(return_value=self._output("claude-sonnet-5-6"))):
            res = self.client.post("/generate/script", json={
                "description": "a hud", "framework": "QBCore", "model": "plus"})
        self.assertEqual(res.status_code, 200, res.text)
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 3)  # 5 − 2
        g = self.db.query(Generation).one()
        self.assertEqual((g.credits_charged, g.model, g.tier), (2, "claude-sonnet-5-6", "plus"))

    def test_standard_success_charges_one(self):
        with mock.patch.object(main, "generate_script",
                               mock.AsyncMock(return_value=self._output("claude-sonnet-4-6"))):
            res = self.client.post("/generate/script", json={
                "description": "a hud", "framework": "QBCore"})  # default tier
        self.assertEqual(res.status_code, 200, res.text)
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 4)

    def test_pro_failure_charges_nothing(self):
        err = ai_generator.UnusableOutputError("no usable resource",
                                               usage={"output_tokens": 100}, model="claude-sonnet-5-6")
        with mock.patch.object(main, "generate_script", mock.AsyncMock(side_effect=err)):
            res = self.client.post("/generate/script", json={
                "description": "a hud", "framework": "QBCore", "model": "plus"})
        self.assertEqual(res.status_code, 500)
        self.assertIn("No credit was charged", res.json()["detail"])
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 5)  # untouched on failure
        g = self.db.query(Generation).one()
        self.assertEqual(g.credits_charged, 0)
        self.assertEqual(g.model, "claude-sonnet-5-6")  # spend still recorded

    def test_insufficient_for_pro_but_ok_for_standard(self):
        self.user.credits = 1
        self.db.commit()
        with mock.patch.object(main, "generate_script",
                               mock.AsyncMock(return_value=self._output("claude-sonnet-5-6"))):
            res = self.client.post("/generate/script", json={
                "description": "x", "framework": "QBCore", "model": "plus"})
        self.assertEqual(res.status_code, 402)
        self.assertEqual(res.json()["detail"]["required"], 2)
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 1)  # gate blocked before any call


class NonStreamingSpendTest(unittest.TestCase):
    """The non-streaming /generate/* endpoints record what their Claude calls
    cost when something unexpected fails after them (2026-10-09). Their
    `except Exception` path recorded no usage, so a build whose first call and
    correction retry were billed and whose checks then raised was priced at
    €0 in /admin/costs and /admin/profit, with stop_reason n/a in its billing
    line. Never charged either way."""

    RESOURCE = ["=== fxmanifest.lua ===\n", "fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n",
                "=== client.lua ===\n", "print('hi')\n"]
    NO_MANIFEST = ["=== client.lua ===\n", "print('hi')\n"]
    USAGE = {"input_tokens": 1200, "output_tokens": 6000, "cache_read_input_tokens": 30000,
             "cache_creation_input_tokens": 5000}

    def setUp(self):
        self.db = make_session()
        self.user = User(email="spend-ns@test.io", password_hash="x", credits=5, generations_used=0,
                         email_verified=True)
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)
        main.app.dependency_overrides[get_db] = lambda: self.db
        main.app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(main.app)
        from rate_limit import api_limiter, generate_user_limiter, generate_ip_limiter
        for limiter in (api_limiter, generate_user_limiter, generate_ip_limiter):
            limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def stream(self, chunks):
        return FakeMessageStream(chunks, usage=self.USAGE)

    def post(self, path, payload, client, verify_fails_on=1):
        real_verify = ai_generator.verify_pipeline.verify
        runs = []

        async def verify(*args, **kwargs):
            runs.append(1)
            if len(runs) == verify_fails_on:
                raise RuntimeError("verifier bug")
            return await real_verify(*args, **kwargs)

        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client), \
                mock.patch.object(ai_generator.verify_pipeline, "verify", verify), \
                self.assertLogs("rpforge", "INFO") as logs:
            res = self.client.post(path, json=payload)
        self.assertEqual(res.status_code, 500, res.text)
        self.assertIn("No credit was charged", res.json()["detail"])
        self.assertEqual(client.streams, [])                     # every call was made
        return [line for line in logs.output if "generation.billed" in line]

    def recorded(self, billed, usage, stop_reason):
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 5)
        gen = self.db.query(Generation).one()
        self.assertEqual(gen.credits_charged, 0)
        self.assertEqual(json.loads(gen.token_usage) if gen.token_usage else None, usage)
        self.assertEqual(len(billed), 1)
        self.assertIn(f"stop_reason={stop_reason} ", billed[0])
        return gen

    def test_script_records_the_first_call_and_the_retry(self):
        billed = self.post("/generate/script", {"description": "a drug lab", "framework": "QBCore"},
                           FakeAnthropic(self.stream(self.NO_MANIFEST), self.stream(self.RESOURCE)),
                           verify_fails_on=2)
        self.recorded(billed, {k: 2 * v for k, v in self.USAGE.items()}, "end_turn,end_turn")

    def test_script_chat_records_its_call(self):
        billed = self.post("/generate/script/chat",
                           {"messages": [{"role": "user", "content": "a drug lab"}], "framework": "QBCore"},
                           FakeAnthropic(self.stream(self.RESOURCE)))
        self.recorded(billed, self.USAGE, "end_turn")

    def test_convert_records_its_call(self):
        code = "local QBCore = exports['qb-core']:GetCoreObject()\nprint('hi')\n"
        billed = self.post("/generate/convert", {"code": code, "from_framework": "QBCore", "to_framework": "ESX"},
                           FakeAnthropic(self.stream(self.RESOURCE)))
        self.recorded(billed, self.USAGE, "end_turn")

    def test_expand_prompt_records_its_call(self):
        from types import SimpleNamespace
        response = SimpleNamespace(content=[SimpleNamespace(type="text", text="Framework: QBCore. A drug lab.")],
                                   stop_reason="end_turn", usage=SimpleNamespace(**self.USAGE))
        client = SimpleNamespace(messages=SimpleNamespace(create=mock.AsyncMock(return_value=response)))
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client), \
                mock.patch.object(ai_generator, "_plan_result", side_effect=RuntimeError("planner bug")), \
                self.assertLogs("rpforge", "INFO") as logs:
            res = self.client.post("/generate/expand-prompt", json={"idea": "a drug lab", "framework": "QBCore"})
        self.assertEqual(res.status_code, 500, res.text)
        billed = [line for line in logs.output if "generation.billed" in line]
        gen = self.recorded(billed, self.USAGE, "end_turn")
        self.assertEqual(gen.model, ai_generator.PLAN_MODEL)     # priced by /admin/costs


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
        trust_admin_session(main)
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def test_costs_grouped_by_tier(self):
        # One Advanced generation from before it was retired, with known usage.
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
        # $0.135 real cost (0.02 cache-read + 0.115 output).
        self.assertAlmostEqual(adv["usd_cost"], 0.135, places=3)
        # Revenue is credits × the rate the endpoint reports. This pinned
        # 4 × €0.36 while the rate was a hardcoded constant; the rate is now
        # derived (and moves when the launch promo ends), so pin the relation.
        rate = body["price_per_credit_eur"]
        self.assertAlmostEqual(adv["revenue_eur"], round(4 * rate, 4), places=4)
        self.assertIn("blended from current list prices", body["price_per_credit_basis"])
        # The margin is EUR: the USD cost is converted before it is subtracted.
        self.assertAlmostEqual(adv["gross_margin_eur"],
                               round(adv["revenue_eur"] - 0.135 * body["usd_to_eur"], 4), places=4)

    def test_fixes_and_screenshot_builds_have_their_own_rows(self):
        save = main._save_generation
        db, u = self.db, self.admin
        save(db, u, "script", {}, {"files": [1]}, credits_cost=1, model="claude-sonnet-5-5",
             usage={"input_tokens": 10_000, "output_tokens": 8_000})                                   # $0.10
        save(db, u, "fix", {}, {"files": [1]}, credits_cost=1, model="claude-sonnet-5-5",
             usage={"input_tokens": 30_000, "output_tokens": 6_000})                                   # $0.12
        save(db, u, "fix", {}, {"files": [1]}, credits_cost=2, model="claude-sonnet-5-5",
             usage={"input_tokens": 120_000, "output_tokens": 16_000})                                 # $0.40
        save(db, u, "fix", {}, None, credits_cost=1, model="claude-sonnet-5-5",
             usage={"input_tokens": 5_000, "output_tokens": 1_000})                                    # failed $0.02
        save(db, u, "script", {}, {"files": [1]}, credits_cost=1, model="claude-sonnet-5-5",
             usage={"input_tokens": 12_000, "output_tokens": 40_000}, image_count=2)                   # $0.424
        rows = {t["tier"]: t for t in self.client.get("/admin/costs").json()["tiers"]}
        self.assertEqual(set(rows), {"standard", "fix:standard", "screenshot:standard"})

        build = rows["standard"]
        self.assertEqual((build["generations"], build["kind"]), (1, "build"))
        self.assertAlmostEqual(build["usd_cost"], 0.10, places=4)

        fix = rows["fix:standard"]
        self.assertEqual((fix["label"], fix["generations"], fix["successes"], fix["failures"]),
                         ("Fix · Standard", 3, 2, 1))
        self.assertEqual(fix["credits_charged"], 3)
        self.assertAlmostEqual(fix["usd_cost"], 0.54, places=4)
        self.assertAlmostEqual(fix["avg_usd_per_credit"], 0.18, places=4)           # failed run's cost included
        self.assertAlmostEqual(fix["worst_usd_per_credit"], 0.20, places=4)         # the 2-credit fix
        self.assertAlmostEqual(fix["worst_eur_per_credit"], 0.20 * admin_metrics.USD_TO_EUR, places=4)
        self.assertEqual(fix["cost_floor_eur"], 0.30)
        self.assertFalse(fix["over_floor"])

        shot = rows["screenshot:standard"]
        self.assertEqual((shot["label"], shot["images"], shot["avg_input_tokens"]),
                         ("Screenshot builds · Standard", 2, 12_000))
        self.assertAlmostEqual(shot["worst_usd_per_credit"], 0.424, places=4)
        self.assertTrue(shot["over_floor"])                                         # €0.36 at $1 = €0.86

    def test_a_fix_over_the_floor_is_flagged(self):
        main._save_generation(self.db, self.admin, "fix", {}, {"files": [1]}, credits_cost=1,
                              model="claude-sonnet-5-5", usage={"input_tokens": 120_000, "output_tokens": 16_000})
        fix = {t["tier"]: t for t in self.client.get("/admin/costs").json()["tiers"]}["fix:standard"]
        self.assertAlmostEqual(fix["worst_usd_per_credit"], 0.40, places=4)
        self.assertTrue(fix["over_floor"])
        self.assertEqual(fix["worst_generation_id"], self.db.query(Generation).one().id)

    def test_builds_that_failed_or_lost_their_client_count_their_spend(self):
        # One build broke off mid-call, one was left before its code was
        # written: neither was charged, both cost what the API reported plus
        # the output they had streamed by then — estimated, since the API
        # counts a call's output with its last event only (until 2026-11-18
        # that output was priced at nothing here and in /admin/profit).
        model = model_tiers.tier_model("standard")
        self.admin.credits = 2
        self.db.commit()
        pause = asyncio.Event()

        async def run(until=None):
            trial = main._reserve_credits(self.db, self.admin, 1, tier="standard")
            body = main._sse_response(ai_generator.stream_generate_script("drug lab", "QBCore", model=model),
                                      self.db, self.admin.id, "script", {}, 1, fallback_model=model, trial=trial)
            if until is None:
                [item async for item in body]
            else:
                await leave(body, until, "cancel")
                pause.set()
            await settle()

        async def scenario():
            await run()
            await run(until=lambda r: text_of(r) != "")

        chunks = ["=== fxmanifest.lua ===\n", "fx_version 'cerulean'\n" + "-- a line of the draft\n" * 4000,
                  "=== client.lua ===\n", "print(1)\n"]
        spent = cut_short(chunks)
        client = FakeAnthropic(FakeMessageStream(chunks, error=RuntimeError("overloaded mid-stream")),
                               FakeMessageStream(chunks, pause=pause))
        # Its own loop: asyncio.run would leave none behind for the get_event_loop() tests.
        loop = asyncio.new_event_loop()
        try:
            with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
                loop.run_until_complete(scenario())
        finally:
            loop.close()
        std = {t["tier"]: t for t in self.client.get("/admin/costs").json()["tiers"]}["standard"]
        self.assertEqual((std["generations"], std["failures"], std["credits_charged"]), (2, 2, 0))
        self.assertEqual(std["input_tokens"], 2 * START_USAGE["input_tokens"])
        self.assertEqual(std["output_tokens"], 2 * spent["output_tokens"])
        self.assertGreater(spent["estimated_output_tokens"], 30_000)
        self.assertAlmostEqual(std["usd_cost"], 2 * model_tiers.usage_cost_usd(model, spent), places=4)
        self.assertGreater(std["usd_cost"], 10 * 2 * model_tiers.usage_cost_usd(model, START_USAGE))
        profit = {t["tier"]: t for t in self.client.get("/admin/profit").json()["tiers"]}["standard"]
        self.assertAlmostEqual(profit["ai_cost_eur"],
                               2 * model_tiers.usage_cost_usd(model, spent) * admin_metrics.USD_TO_EUR, places=2)
        self.assertGreater(profit["ai_cost_eur"], 0.5)

    def test_prompt_builder_calls_have_a_row_of_their_own(self):
        # The old Prompt Builder (type script_prompt) runs on the planner's
        # Sonnet 4.6, which LEGACY_MODEL_TIERS maps to Standard for old builds:
        # it was counted, and averaged, as a Standard build.
        rows = {r["tier"]: r for r in admin_metrics.cost_table([
            (1, "script", "claude-sonnet-5-5", {"output_tokens": 10_000}, 1, False, 0),          # $0.10
            (2, "script_prompt", "claude-sonnet-4-6", {"output_tokens": 2_500}, 1, False, 0),    # $0.0375
            (3, "script_prompt", "claude-sonnet-4-6", {"output_tokens": 1_000}, 0, True, 0),     # $0.015
            (4, "chat_plan", "claude-sonnet-4-6", {"output_tokens": 2_000}, 0, False, 0),        # $0.03
        ], 0.36)}
        self.assertEqual(set(rows), {"standard", "script_prompt", "chat_plan"})
        std = rows["standard"]
        self.assertEqual((std["generations"], std["credits_charged"], std["base_tier"]), (1, 1, "standard"))
        self.assertAlmostEqual(std["usd_cost"], 0.10, places=4)
        prompt = rows["script_prompt"]
        self.assertEqual((prompt["label"], prompt["kind"], prompt["base_tier"]),
                         ("Prompt Builder (legacy)", "prompt", None))
        self.assertEqual((prompt["successes"], prompt["failures"], prompt["credits_charged"]), (1, 1, 1))
        self.assertAlmostEqual(prompt["usd_cost"], 0.0525, places=4)
        self.assertIsNone(rows["chat_plan"]["base_tier"])                # free plans are no tier either

    def test_gross_margin_converts_the_usd_cost(self):
        # Revenue is EUR, Anthropic bills USD: €4 − $2 at $1 = €0.50 is €3,
        # where subtracting the USD figure as if it were EUR said €2.
        rows = [(1, "script", "claude-opus-4-8", {"output_tokens": 80_000}, 4, False, 0)]  # $2.00
        [row] = admin_metrics.cost_table(rows, 1.0, usd_to_eur=0.5)
        self.assertAlmostEqual(row["usd_cost"], 2.0, places=4)
        self.assertEqual(row["revenue_eur"], 4.0)
        self.assertAlmostEqual(row["gross_margin_eur"], 3.0, places=4)


class PerCreditRateTest(unittest.TestCase):
    """/admin/costs priced every charged credit at a hardcoded €0.36 (the old
    Builder rate). Real gross per credit is €0.307–0.349 at launch prices and
    €0.367–0.499 at regular ones, and a launch bonus dilutes it further, so the
    revenue and margin it showed were off in whichever direction the price mix
    went. The rate is now what paid purchases really brought in per credit."""

    def setUp(self):
        self.db = make_session()

    def _paid(self, pid, pack, credits, amount, granted, status="paid"):
        self.db.add(Purchase(id=pid, user_id=1, pack=pack, credits_purchased=credits,
                             amount=amount, currency="eur", payment_status=status,
                             credits_granted=granted, bonus_credits=max(granted - credits, 0)))
        self.db.commit()

    def test_falls_back_to_current_list_prices_when_nothing_is_paid(self):
        rate, basis = main._price_per_credit_eur(self.db)
        expected = sum(current_price_cents(k) / 100 / p["credits"]
                       for k, p in CREDIT_PACKS.items()) / len(CREDIT_PACKS)
        self.assertAlmostEqual(rate, round(expected, 4), places=4)
        self.assertIn("no paid purchases yet", basis)

    def test_uses_what_was_actually_charged(self):
        self._paid("p1", "studio", 150, 4599, 150)          # launch Studio
        self._paid("p2", "starter", 10, 499, 10)            # regular Starter
        rate, basis = main._price_per_credit_eur(self.db)
        self.assertAlmostEqual(rate, round((45.99 + 4.99) / 160, 4), places=4)
        self.assertIn("realised", basis)

    def test_launch_bonus_credits_dilute_the_rate(self):
        # 10 paid credits + 3 bonus = 13 granted for €3.49: the bonus brings in
        # nothing, so the realised rate drops below the list price per credit.
        self._paid("p3", "starter", 10, 349, 13)
        rate, _ = main._price_per_credit_eur(self.db)
        self.assertAlmostEqual(rate, round(3.49 / 13, 4), places=4)
        self.assertLess(rate, COST_FLOOR_PER_CREDIT)

    def test_unpaid_purchases_are_ignored(self):
        self._paid("p4", "studio", 150, 4599, 150)
        self._paid("p5", "builder", 50, 1599, 0, status="pending")
        rate, _ = main._price_per_credit_eur(self.db)
        self.assertAlmostEqual(rate, round(45.99 / 150, 4), places=4)

    def test_paid_invoices_that_granted_nothing_are_left_out(self):
        # A subscription invoice for a period already over is paid but grants
        # nothing: counting its euros against no credits would inflate the rate.
        self._paid("p6", "starter", 10, 499, 10)
        self._paid("p7", "subscription", 100, 3200, 0)
        rate, _ = main._price_per_credit_eur(self.db)
        self.assertAlmostEqual(rate, round(4.99 / 10, 4), places=4)

    def test_the_old_hardcoded_rate_is_gone(self):
        self.assertFalse(hasattr(main, "_PRICE_PER_CREDIT_EUR"))


# ─── Fix my script: prices, budgets and the retry's cost guard ────────────────

class FixPricingTest(unittest.TestCase):
    """Fix prices live in model_tiers (2026-10-08): Standard 1 credit up to
    60 KB of code and 2 up to 250 KB, Pro 2 / 3, RPForge 2.0 4 / 6."""

    def test_brackets(self):
        cases = {("standard", 0): 1, ("standard", 60_000): 1, ("standard", 60_001): 2,
                 ("standard", 250_000): 2, ("pro", 1): 4, ("pro", 60_000): 4,
                 ("pro", 60_001): 6, ("pro", 250_000): 6,
                 ("plus", 60_000): 2, ("plus", 60_001): 3, ("plus", 250_000): 3}
        for (tier, size), credits in cases.items():
            self.assertEqual(model_tiers.fix_credits(tier, size), credits, (tier, size))

    def test_over_the_cap_or_no_fix_tier_raises(self):
        self.assertEqual(model_tiers.FIX_MAX_CODE_BYTES, 250_000)
        for tier, size in (("standard", 250_001), ("pro", 10**7), ("advanced", 10),
                           ("", 10), ("premium", 10), ("standard", -1)):
            with self.assertRaises(ValueError, msg=(tier, size)):
                model_tiers.fix_credits(tier, size)

    def test_fix_tiers_and_their_models(self):
        self.assertEqual(model_tiers.fix_tier_keys(), ("standard", "plus", "pro"))
        # The smallest fix costs what a build costs, on the two tiers where it does.
        for tier in ("standard", "plus"):
            self.assertEqual(model_tiers.fix_brackets(tier)[0]["credits"], model_tiers.tier_credits(tier))
        self.assertEqual(model_tiers.fix_brackets("standard"),
                         [{"max_bytes": 60_000, "credits": 1}, {"max_bytes": 250_000, "credits": 2}])
        self.assertEqual(model_tiers.fix_brackets("pro"),
                         [{"max_bytes": 60_000, "credits": 4}, {"max_bytes": 250_000, "credits": 6}])
        self.assertEqual(model_tiers.fix_brackets("advanced"), [])
        self.assertEqual(model_tiers.fix_max_tokens("standard"), 16384)
        self.assertEqual(model_tiers.fix_max_tokens("pro"), 49152)

    def test_catalog_exposes_fix_prices(self):
        catalog = TestClient(main.app).get("/models/tiers").json()
        self.assertEqual(catalog["standard"]["fix"], model_tiers.fix_brackets("standard"))
        self.assertEqual(catalog["pro"]["fix"], model_tiers.fix_brackets("pro"))
        self.assertEqual(catalog["plus"]["fix"], model_tiers.fix_brackets("plus"))
        self.assertNotIn("advanced", catalog)
        self.assertEqual(catalog["standard"]["credits"], 1)        # the build price is untouched


class FixRetryGuardTest(unittest.TestCase):
    """The one correction retry of a fix runs only with an output budget that
    keeps the whole generation under credits × COST_FLOOR_PER_CREDIT."""

    def _first(self, tier, code_bytes, output):
        system = model_tiers.FIX_SYSTEM_PROMPT_MAX_BYTES / model_tiers.FIX_BYTES_PER_TOKEN
        request = model_tiers.fix_request_tokens(code_bytes)
        return {"input_tokens": int(request), "output_tokens": output,
                "cache_read_input_tokens": 0, "cache_creation_input_tokens": int(system)}

    def test_retry_never_pushes_a_fix_over_its_limit(self):
        for tier in model_tiers.fix_tier_keys():
            model = model_tiers.tier_model(tier)
            price = model_tiers.PRICING[model]
            for row in model_tiers.fix_brackets(tier):
                limit = row["credits"] * 0.30 / 0.86
                for output in range(500, model_tiers.fix_max_tokens(tier) + 1, 500):
                    usage = self._first(tier, row["max_bytes"], output)
                    spent = model_tiers.usage_cost_usd(model, usage)
                    retry = model_tiers.fix_retry_max_tokens(tier, limit, spent, usage)
                    if retry is None:
                        continue
                    retry_input = (usage["input_tokens"] + usage["cache_creation_input_tokens"]
                                   + output + model_tiers.FIX_RETRY_PROMPT_TOKENS)
                    total = spent + (retry_input * price["input"] + retry * price["output"]) / 1e6
                    self.assertLessEqual(total, limit + 1e-9, (tier, row, output))
                    self.assertGreaterEqual(retry, output, (tier, row, output))
                    self.assertLessEqual(output + retry, model_tiers.fix_max_tokens(tier))

    def test_small_first_answer_gets_a_retry(self):
        usage = self._first("standard", 20_000, 3000)
        spent = model_tiers.usage_cost_usd("claude-sonnet-5-5", usage)
        self.assertIsNotNone(model_tiers.fix_retry_max_tokens("standard", 0.30 / 0.86, spent, usage))

    def test_no_retry_once_the_money_is_spent(self):
        usage = self._first("standard", 60_000, 9000)
        self.assertIsNone(model_tiers.fix_retry_max_tokens("standard", 0.30 / 0.86, 0.34, usage))

    def test_no_retry_when_the_rest_of_the_budget_is_smaller_than_the_first_answer(self):
        usage = self._first("pro", 1000, 30_000)
        self.assertIsNone(model_tiers.fix_retry_max_tokens("pro", 100.0, 0.0, usage))


if __name__ == "__main__":
    unittest.main(verbosity=2)
