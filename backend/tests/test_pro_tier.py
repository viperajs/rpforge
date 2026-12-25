#!/usr/bin/env python3
"""The Pro tier, the retired Advanced and RPForge 2.0's new model (2026-12-25).

  * Pro (key "plus"): 2 credits, its budget holds every build under €0.50 of
    real spend, whatever the first call is sent;
  * the environment variables that put the models before these back, and what a
    rolled-back tier keeps (its name, its price, its budget);
  * Advanced: nothing new starts on it, everything made with it still opens,
    downloads and shows in the admin panel;
  * the free first build on Pro for 1 credit, once per account;
  * a whole-resource conversion on Pro at its own price;
  * no model or vendor name in what the site is sent about the tiers.

Run: cd backend && python3 tests/test_pro_tier.py
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_chat as tc  # noqa: E402  (sets the test environment before main is imported)
import test_first_build as fb  # noqa: E402
import admin_metrics  # noqa: E402
import ai_generator  # noqa: E402
import credit_holds  # noqa: E402
import credits_v2  # noqa: E402
import main  # noqa: E402
import model_tiers  # noqa: E402
import models  # noqa: E402
import size_quote  # noqa: E402
import ui_kit  # noqa: E402
from admin_session import trust_admin_session  # noqa: E402
from auth import get_current_user  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from model_tiers import PRICING, TIERS, TierModel  # noqa: E402
from models import CreditHold, Generation, User  # noqa: E402
from sqlalchemy import create_engine, inspect, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

RATE = admin_metrics.USD_TO_EUR
OPUS_48 = "claude-opus-4-8"


# ── Pro's budget ─────────────────────────────────────────────────────────────

class ProTierBudgetTest(unittest.TestCase):
    """The owner's cap: €0.50 of real spend for one Pro generation."""

    def test_the_cap_is_the_owners(self):
        self.assertEqual(model_tiers.BUILD_COST_CAP_EUR["plus"], 0.50)
        self.assertAlmostEqual(model_tiers.build_cost_cap_usd("plus", RATE) * RATE, 0.50)

    def test_the_dearest_first_call_stays_under_it(self):
        """The first call is the one no guard can stop once it is sent: the
        whole output budget, with the largest update one generation takes, the
        longest plan, two screenshots, and nothing cached."""
        cfg = TIERS["plus"]
        with ai_generator._prompt_profile("QBCore", True, True):
            system = sum(len(b["text"].encode()) for b in ai_generator._load_system_prompt())
        every_base = tuple(ui_kit.BASES)
        system = max(system, len(ai_generator.generation_system_prompt("QBCore").encode())
                     + len(ui_kit.build_prompt(every_base, ui_kit.prompt_layouts(every_base, None)).encode()))
        update = cfg["max_tokens"] * ai_generator._EDIT_BUDGET_SHARE
        plan = main.MAX_PLAN_CHARS / 3
        screenshots = 2 * 1568 * 1568 / 750
        usage = {"input_tokens": int(update + plan + screenshots + 1000), "output_tokens": cfg["max_tokens"],
                 "cache_creation_input_tokens": int(system / 2.5), "cache_read_input_tokens": 0}
        worst = model_tiers.usage_cost_usd(cfg["model"], usage) * RATE
        self.assertLess(worst, 0.50)
        self.assertGreater(worst, 0.40)      # and the budget is not left on the table

    def test_a_retry_or_a_continuation_never_passes_it(self):
        model, cap = model_tiers.tier_model("plus"), model_tiers.build_cost_cap_usd("plus", RATE)
        price = PRICING[model]
        for output in range(1000, TIERS["plus"]["max_tokens"] + 1, 1000):
            usage = {"input_tokens": 30_000, "output_tokens": output, "cache_creation_input_tokens": 9_000}
            spent = model_tiers.usage_cost_usd(model, usage)
            retry = model_tiers.build_retry_max_tokens(model, cap, spent, usage)
            if retry:
                sent = (39_000 + output) * price["input"] / 1e6
                self.assertLessEqual(spent + sent + retry * price["output"] / 1e6, cap + 1e-9, output)
            more = model_tiers.continuation_max_tokens(model, cap, spent, 39_000 + output, 0, TIERS["plus"]["max_tokens"])
            if more:
                self.assertLessEqual(spent + (39_000 + output) * price["input"] / 1e6
                                     + more * price["output"] / 1e6, cap + 1e-9, output)

    def test_the_price_is_written_once(self):
        source = (BACKEND / "model_tiers.py").read_text()
        self.assertEqual(source.count('"label": "Pro"'), 1)
        self.assertNotIn("TIER_MIN_CREDITS", (BACKEND / "pricing.py").read_text())
        with mock.patch.dict(TIERS["plus"], {"credits": 3}):
            self.assertEqual(credits_v2.build_price("plus"), 3)
            self.assertEqual(credits_v2.tier_prices()["plus"]["credits"], 3)
            self.assertEqual(size_quote.min_credits("screenshot", "plus"), 3)


# ── Rollback ─────────────────────────────────────────────────────────────────

class RollbackTest(unittest.TestCase):
    def test_the_variables(self):
        for tier, name, now, before in (("plus", "RPFORGE_PRO_MODEL", "claude-sonnet-5-6", "claude-sonnet-5-5"),
                                        ("pro", "RPFORGE_2_MODEL", "claude-opus-5-6", "claude-opus-5-5")):
            self.assertEqual(model_tiers.model_override(tier, {}), now)
            self.assertEqual(model_tiers.model_override(tier, {name: "  "}), now)
            self.assertEqual(model_tiers.model_override(tier, {name: f" {before} "}), before)
            for wrong in ("claude-opus-4-8", "sonnet-5.5", "claude-sonnet-4-6"):
                with self.assertRaisesRegex(ValueError, name):
                    model_tiers.model_override(tier, {name: wrong})
            # Same prices, or the budgets and caps would no longer hold.
            for field in ("input", "output", "cache_write"):
                self.assertEqual(PRICING[now][field], PRICING[before][field])

    def python(self, code, **env):
        return subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True,
                              env={**os.environ, **env})

    def test_the_server_reads_them_at_startup(self):
        show = ("import model_tiers as m; print(m.tier_model('plus'), m.tier_model('pro'), "
                "m.model_max_tokens(m.tier_model('plus')), m.model_effort(m.tier_model('plus')), "
                "m.tier_for_model(m.tier_model('plus')), m.tier_for_model('claude-sonnet-5-5'))")
        r = self.python(show, RPFORGE_PRO_MODEL="claude-sonnet-5-5", RPFORGE_2_MODEL="claude-opus-5-5")
        self.assertEqual(r.stdout.split(), ["claude-sonnet-5-5", "claude-opus-5-5", "44000", "medium", "plus",
                                            "standard"], r.stderr)
        wrong = self.python("import model_tiers", RPFORGE_PRO_MODEL="claude-sonnet-5.5")
        self.assertNotEqual(wrong.returncode, 0)
        self.assertIn("RPFORGE_PRO_MODEL='claude-sonnet-5.5'", wrong.stderr)

    def test_the_old_model_is_sent_nothing_it_rejects(self):
        for model in ("claude-sonnet-5-5", "claude-opus-5-5", "claude-sonnet-5-6", "claude-opus-5-6"):
            self.assertFalse(model_tiers.model_supports_temperature(model))


class RolledBackProTest(tc.ChatEndpointBase):
    """Pro on Standard's own model is still Pro: in the call, on the row, in
    the history and in the admin panel."""

    def test_a_build_is_recorded_as_pro(self):
        with mock.patch.dict(TIERS["plus"], {"model": TIERS["standard"]["model"]}):
            seen = []

            async def build(description, framework, features="", model=None, **kwargs):
                seen.append((str(model), model_tiers.model_max_tokens(model), model_tiers.model_effort(model),
                             kwargs.get("cap_usd")))
                yield "done", tc._script_result(model)

            self.db.add(models.Purchase(id="p1", user_id=self.user_id, pack="starter", credits_purchased=10, amount=499,
                                        currency="eur", payment_status="paid"))     # no free first build
            self.seed_plan()
            with mock.patch.object(main, "stream_generate_script", build):
                ev = self.events(self.send(action="build", model="plus"))
            self.assertEqual(ev[-1]["type"], "done", ev)
            self.assertEqual(seen[0][:3], ("claude-sonnet-5-5", 44000, "medium"))
            gen = self.db.query(Generation).filter(Generation.type == "script").one()
            self.assertEqual((gen.model, gen.tier, gen.credits_charged), ("claude-sonnet-5-5", "plus", 2))
            self.assertEqual(self.client.get("/user/generations").json()[0]["tier"], "plus")
        # Read back once the variable is gone, too: the row says which tier it was.
        self.assertEqual(self.client.get("/user/generations").json()[0]["tier"], "plus")


# ── Advanced, retired ────────────────────────────────────────────────────────

class RetiredAdvancedTest(tc.ChatEndpointBase):
    def refused(self, r):
        self.assertEqual(r.status_code, 400, r.text)
        detail = r.json()["detail"]
        self.assertEqual((detail["error"], detail["valid_tiers"]), ("tier_retired", ["standard", "plus", "pro"]))
        self.assertIn("Advanced is no longer available", detail["message"])
        self.assertIn("Standard, Pro or RPForge 2.0. Nothing was charged.", detail["message"])

    def test_nothing_new_starts_on_it(self):
        self.seed_plan()
        old = self.db.query(tc.ChatMessage).count()
        code = "=== fxmanifest.lua ===\ngame 'gta5'\n\n=== server.lua ===\nprint(1)"
        files = [{"name": "server.lua", "content": "print(1)"}]
        never = mock.Mock(side_effect=AssertionError("a model was called"))
        with mock.patch.object(main, "stream_generate_script", never), mock.patch.object(main, "generate_script", never):
            for body in ({"action": "build"}, {"action": "build", "text": "a carry command", "expected_credits": 4},
                         {"action": "convert", "code": code, "from_framework": "ESX", "framework": "QBCore"},
                         {"action": "fix", "files": files, "console_error": "SCRIPT ERROR: @x/server.lua:1"}):
                self.refused(self.send(model="advanced", **body))
            self.refused(self.client.post("/chat/quote", json={"action": "fix", "framework": "QBCore",
                                                               "model": "advanced", "files": files,
                                                               "console_error": "SCRIPT ERROR: @x/server.lua:1"}))
            for path in ("/generate/script", "/generate/script/stream"):
                self.refused(self.client.post(path, json={"description": "a hud", "framework": "QBCore",
                                                          "model": "advanced"}))
            self.refused(self.client.post("/generate/script/chat", json={
                "framework": "QBCore", "model": "advanced", "messages": [{"role": "user", "content": "a hud"}]}))
        self.assertEqual(self.reload_user().credits, 5)
        self.assertEqual(self.db.query(CreditHold).count(), 0)
        self.assertEqual(self.db.query(Generation).count(), 0)
        self.assertEqual(self.db.query(tc.ChatMessage).count(), old)

    def test_it_is_not_in_what_the_site_lists(self):
        self.assertEqual(list(self.client.get("/models/tiers").json()), ["standard", "plus", "pro"])
        self.assertEqual(list(self.client.get("/credits/packs").json()["tiers"]), ["standard", "plus", "pro"])

    def test_what_was_made_with_it_still_opens_and_downloads(self):
        # As a row from before 2026-12-07 (no tier) and one from after.
        for tier in (None, "advanced"):
            self.db.add(Generation(user_id=self.user_id, type="script", input_params='{"model": "advanced"}',
                                   output=json.dumps(tc._script_result(OPUS_48)), model=OPUS_48, tier=tier,
                                   credits_charged=4, token_usage='{"output_tokens": 300}'))
        conv = self.db.get(tc.Conversation, self.cid)
        conv.tier = "advanced"
        self.db.commit()
        gens = self.db.query(Generation).all()
        tc.chat_store.add_message(self.db, self.cid, "assistant", "build", "", generation_id=gens[0].id)
        history = self.client.get("/user/generations").json()
        self.assertEqual([(h["tier"], len(h["output"]["files"])) for h in history], [("advanced", 2)] * 2)
        self.assertTrue(all(h["resource_name"] for h in history))
        thread = self.client.get(f"/chat/conversations/{self.cid}")
        self.assertEqual(thread.status_code, 200)
        message = thread.json()["messages"][-1]
        self.assertEqual([f["name"] for f in message["output"]["files"]] if message.get("output")
                         else [f["name"] for f in message["files"]], ["fxmanifest.lua", "client.lua"])

    def test_the_next_change_of_such_a_chat_runs_on_a_tier_on_sale(self):
        self.seed_plan()
        self.db.add(Generation(user_id=self.user_id, type="script", input_params="{}", model=OPUS_48, credits_charged=4,
                               output=json.dumps(tc._script_result(OPUS_48))))
        self.db.commit()
        tc.chat_store.add_message(self.db, self.cid, "assistant", "build", "",
                                  generation_id=self.db.query(Generation).one().id)
        with mock.patch.object(main, "stream_edit_script", tc.fake_edit_ok):
            ev = self.events(self.send(action="build", model="plus", text="add a cooldown", expected_credits=2))
        self.assertEqual(ev[-1]["type"], "done", ev)
        self.assertEqual(self.db.get(tc.Conversation, self.cid).tier, "plus")

    def test_it_still_shows_in_the_admin_panel(self):
        self.db.add(Generation(user_id=self.user_id, type="script", input_params="{}", model=OPUS_48, credits_charged=4,
                               output=json.dumps(tc._script_result(OPUS_48)), token_usage='{"output_tokens": 40000}',
                               created_at=datetime.utcnow() - timedelta(hours=2)))
        admin = self.reload_user()
        admin.is_admin = True
        self.db.commit()
        trust_admin_session(main)
        costs = {t["tier"]: t for t in self.client.get("/admin/costs").json()["tiers"]}
        self.assertEqual((costs["advanced"]["generations"], costs["advanced"]["usd_cost"]), (1, 1.0))
        overview = self.client.get("/admin/overview", params={"days": 7}).json()
        self.assertEqual(overview["daily"][-1]["by_tier"].get("advanced", 0)
                         + overview["daily"][-2]["by_tier"].get("advanced", 0), 1)
        rows = self.client.get("/admin/generations").json()["items"]
        self.assertEqual([r["tier"] for r in rows], ["advanced"])


# ── The free first build on Pro ──────────────────────────────────────────────

class FirstProBuildTest(fb.GuidedChatBase):
    """One account's first build may run on Pro for 1 credit, once."""

    def setUp(self):
        super().setUp()
        tc.fake_build_kw.calls.clear()

    def seed(self):
        tc.chat_store.add_message(self.db, self.cid, "user", "text", "a carry command")
        tc.chat_store.add_message(self.db, self.cid, "assistant", "plan", "PLAN: a /carry command")

    def build(self, generate=tc.fake_build_kw, **body):
        body = {"action": "build", "model": "plus", "expected_credits": 1, **body}
        with mock.patch.object(main, "stream_generate_script", generate):
            r = self.send(**body)
            if r.status_code == 200:
                self.last = self.events(r)[-1]
            return r

    def credits(self):
        self.db.expire_all()
        return self.db.get(User, self.user_id).credits

    def test_it_costs_the_signup_credit_and_runs_on_pro(self):
        self.assertEqual(self.status()["first_pro_credits"], 1)
        self.seed()
        self.assertEqual(self.build().status_code, 200)
        self.assertEqual(self.last["type"], "done", self.last)
        self.assertEqual(self.credits(), 0)
        gen = self.db.query(Generation).filter(Generation.type == "script").one()
        self.assertEqual((gen.tier, gen.model, gen.credits_charged), ("plus", TIERS["plus"]["model"], 1))
        self.assertEqual(json.loads(gen.input_params)["offer"], credit_holds.FIRST_PRO)
        hold = self.db.query(CreditHold).one()
        self.assertEqual((hold.offer, hold.status, hold.cost), (credit_holds.FIRST_PRO, "kept", 1))
        # No cap of its own is sent: the build runs under Pro's (_build_budget), not under what 1 credit pays.
        self.assertNotIn("cap_usd", tc.fake_build_kw.calls[0])

    def test_once(self):
        self.seed()
        self.build()
        self.db.get(User, self.user_id).credits = 5
        self.db.commit()
        self.assertIsNone(self.status()["first_pro_credits"])
        r = self.build(text="a second script", expected_credits=1, fresh=True)
        self.assertEqual((r.status_code, r.json()["detail"]["error"], r.json()["detail"]["credits"]),
                         (409, "price_changed", 2))
        self.assertEqual(self.credits(), 5)

    def test_deleting_the_build_does_not_bring_it_back(self):
        """The offer is on the hold, not read off the builds."""
        self.seed()
        self.build()
        self.db.query(Generation).delete()
        self.db.get(User, self.user_id).credits = 5
        self.db.commit()
        s = self.status()
        self.assertEqual((s["first_build"], s["first_pro_credits"]), (True, None))

    def test_a_build_that_fails_gives_the_credit_and_the_offer_back(self):
        async def fail(description, framework, features="", model=None, **kwargs):
            raise ai_generator.UnusableOutputError("incomplete", usage={"output_tokens": 9}, model=model)
            yield
        self.seed()
        self.assertEqual(self.build(fail).status_code, 200)
        self.assertEqual(self.last["type"], "error")
        self.assertEqual(self.credits(), 1)
        self.assertEqual(self.status()["first_pro_credits"], 1)
        self.build()
        self.assertEqual((self.last["type"], self.credits()), ("done", 0))

    def test_only_on_pro(self):
        self.seed()
        r = self.build(model="pro", expected_credits=1)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "price_changed"))
        self.assertEqual(self.build(model="standard").status_code, 200)
        self.assertEqual(self.credits(), 0)
        self.assertIsNone(self.db.query(CreditHold).one().offer)       # Standard's own price: no offer used

    def test_the_server_decides_whatever_the_page_sent(self):
        """A page that still shows Pro's own price is told the lower one."""
        self.seed()
        r = self.build(expected_credits=2)
        self.assertEqual((r.status_code, r.json()["detail"]["credits"]), (409, 1))
        self.assertEqual(self.credits(), 1)

    def test_who_has_bought_or_has_no_credit_does_not_get_it(self):
        self.pay()
        self.assertIsNone(self.status()["first_pro_credits"])
        self.seed()
        r = self.build(expected_credits=1)
        self.assertEqual((r.status_code, r.json()["detail"]["credits"]), (409, 2))

    def test_trial_credits_never_pay_for_it(self):
        user = self.db.get(User, self.user_id)
        user.credits, user.trial_credits = 0, 5
        user.trial_expires_at = datetime.utcnow() + timedelta(days=3)
        self.db.commit()
        self.assertIsNone(self.status()["first_pro_credits"])
        self.seed()
        self.assertIn(self.build(expected_credits=2).status_code, (402, 409))
        self.db.expire_all()
        self.assertEqual(self.db.get(User, self.user_id).trial_credits, 5)

    def test_two_at_the_same_moment_take_it_once(self):
        """The unique index is the gate, not the read before it."""
        with tempfile.TemporaryDirectory() as tmp:
            engine = create_engine(f"sqlite:///{tmp}/race.db", connect_args={"check_same_thread": False, "timeout": 30})
            models.Base.metadata.create_all(engine)
            Session = sessionmaker(bind=engine)
            with Session() as db:
                db.add(User(email="race@test.io", password_hash="x", credits=10, email_verified=True))
                db.commit()
            start, results = threading.Barrier(6), []

            def take():
                with Session() as db:
                    user = db.query(User).one()
                    start.wait()
                    try:
                        main._reserve_credits(db, user, 1, tier="plus", offer=credit_holds.FIRST_PRO)
                        results.append("held")
                    except HTTPException as e:
                        results.append((e.status_code, e.detail["error"]))

            threads = [threading.Thread(target=take) for _ in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(sorted(results, key=str), [(409, "price_changed")] * 5 + ["held"])
            with Session() as db:
                self.assertEqual(db.query(User).one().credits, 9)
                self.assertEqual(db.query(CreditHold).filter(CreditHold.offer.isnot(None)).count(), 1)
            engine.dispose()

    def test_the_column_and_its_index_on_an_older_database(self):
        engine = create_engine("sqlite://")
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE credit_holds (id INTEGER PRIMARY KEY, user_id INTEGER, status VARCHAR)"))
            conn.execute(text("INSERT INTO credit_holds (user_id, status) VALUES (1, 'kept'), (1, 'kept')"))
        for _ in range(2):
            models._migrate_hold_offer(engine)
        self.assertIn("offer", {c["name"] for c in inspect(engine).get_columns("credit_holds")})
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO credit_holds (user_id, status, offer) VALUES (1, 'released', 'first_pro'), "
                              "(1, 'released', 'first_pro'), (1, 'kept', 'first_pro'), (2, 'held', 'first_pro')"))
        with self.assertRaises(Exception), engine.begin() as conn:
            conn.execute(text("INSERT INTO credit_holds (user_id, status, offer) VALUES (1, 'held', 'first_pro')"))
        models._migrate_hold_offer(create_engine("sqlite://"))       # no table yet: nothing to do


# ── Conversions and what the site is sent ────────────────────────────────────

class ConvertAndCatalogTest(tc.ChatEndpointBase):
    def test_a_whole_resource_runs_on_pro_at_its_own_price(self):
        self.assertEqual(model_tiers.CONVERT_RESOURCE_CREDITS, 4)
        code = "=== fxmanifest.lua ===\ngame 'gta5'\n\n=== server.lua ===\nprint(ESX)"
        seen = []

        async def convert(code, from_framework, to_framework, model=None, **kwargs):
            seen.append(model)
            async for event in tc.fake_convert_ok(code, from_framework, to_framework, model=model):
                yield event

        with mock.patch.object(main, "stream_convert_script", convert):
            ev = self.events(self.send(action="convert", code=code, from_framework="ESX", framework="QBCore",
                                       expected_credits=4))
        self.assertEqual(ev[-1]["type"], "done", ev)
        self.assertEqual((seen, seen[0].tier), ([TIERS["plus"]["model"]], "plus"))
        self.assertEqual(self.reload_user().credits, 1)

    def test_the_catalogs_name_no_model_and_no_vendor(self):
        for path in ("/models/tiers", "/credits/packs", "/chat/plan-status"):
            body = self.client.get(path).text.lower()
            for name in ("claude", "anthropic", "opus", "sonnet", "haiku"):
                self.assertNotIn(name, body, path)

    def test_what_the_catalog_says(self):
        tiers = self.client.get("/models/tiers").json()
        self.assertEqual([k for k, t in tiers.items() if t["recommended"]], ["plus"])
        self.assertEqual({k: t["credits"] for k, t in tiers.items()}, {"standard": 1, "plus": 2, "pro": 8})
        self.assertEqual({k: t.get("convert_credits") for k, t in tiers.items()}, {"standard": 1, "plus": 4, "pro": None})
        packs = self.client.get("/credits/packs").json()["tiers"]
        for key, tier in packs.items():
            self.assertEqual({k: tiers[key].get(k) for k in tier}, tier, key)


class TierModelTest(unittest.TestCase):
    def test_it_is_the_plain_id_everywhere_else(self):
        model = TierModel("claude-sonnet-5-5", "plus")
        self.assertEqual((model, json.dumps({"m": model}), PRICING[model]),
                         ("claude-sonnet-5-5", '{"m": "claude-sonnet-5-5"}', PRICING["claude-sonnet-5-5"]))
        self.assertEqual(model_tiers.with_tier("claude-sonnet-5-5", "plus").tier, "plus")
        self.assertEqual(model_tiers.tier_for_model(model_tiers.with_tier("claude-sonnet-5-5", None)), "standard")
        self.assertIsNone(model_tiers.with_tier(None, "plus"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
