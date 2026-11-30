"""A build cut off at its tier's output budget is remembered (2026-11-21), and
never run as one generation again (2026-11-30).

A cut-off build is never charged, but the whole output budget is paid to
Anthropic: about €2.25 on RPForge 2.0, €0.30 on Standard. On 2026-11-21 one
account did it three times in 31 minutes for the same tournament system
(RPForge 2.0, Standard, RPForge 2.0 again with the spec reworded in a new
chat — €4.79), and between 10 September and 30 November another sent one
prompt seven times.

- `cut_off_before` (409, before any hold): a build whose spec asks for more
  than build_size.REPEAT_SHARE (60 %) of the requirement_units of a spec cut
  off in the last CUT_OFF_HOURS — or holds that whole spec. Spec against
  spec, in any conversation, on ANY tier: until 2026-11-30 a larger tier got
  one more try. Words are compared with words and plans with plans (a plan's
  lines count several times the things of the words it was written from), a
  cut-off spec of under REPEAT_MIN_UNITS things only by its text, a first
  build with first builds and an update with updates.
- What it gets instead (the 409's `offer`, and the error event of a build
  that was cut off): in parts, at a price by its size — after a cut-off at
  least CUT_OFF_GROWTH times what that tier writes in one generation — or a
  core first version at the tier's own price. Sent again with confirm_large
  and the offer's price it is built in parts; with `core`, as a core version.
  After a build in parts ran out of room, only the core version is left.
- ai_generator.too_big_to_write names those two ways and no larger tier.
- /admin/generations says how a failed build was run; tools/cut_off_report.py
  lists every cut-off and delivered build.

None of these checks calls a model; failed builds stay uncharged and are never
strikes; admins are exempt from the memory, as from the abuse guard.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
os.environ.setdefault("JWT_SECRET", "cut-off-repeat-tests-" + "x" * 40)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

import test_chat as tc  # noqa: E402  (its ChatEndpointBase; importing it runs none of its tests here)
from admin_session import trust_admin_session  # noqa: E402

import abuse_config as cfg  # noqa: E402
import admin_metrics  # noqa: E402
import ai_generator  # noqa: E402
import build_size  # noqa: E402
import chat_store  # noqa: E402
import main  # noqa: E402
import model_tiers  # noqa: E402
from auth import get_current_user  # noqa: E402
from model_tiers import TIERS  # noqa: E402
from models import (AbuseStrike, Base, ChatMessage, Conversation, CreditHold, Generation, ModelCall,  # noqa: E402
                    Purchase, User, get_db)

ROOT = Path(__file__).resolve().parents[2]
STANDARD, ADVANCED, PRO = (TIERS[k]["model"] for k in ("standard", "advanced", "pro"))


def spec(n: int, word: str = "bracket", head: str = "A tournament system with these parts") -> str:
    """A spec that asks for `n` separate things (build_size.requirement_units)."""
    return f"{head}: " + ", ".join(f"{word} {i}" for i in range(1, n + 1)) + "."


def pay(db, user_id):
    """A paying account: the guard holds its failed runs to the refunded-runs
    budget (€3.00), not to the free one."""
    db.add(Purchase(id=f"p_{user_id}_{time.time_ns()}", user_id=user_id,
                    stripe_session_id=f"cs_{user_id}_{time.time_ns()}", pack="starter", credits_purchased=10,
                    credits_granted=10, amount=499, currency="eur", payment_status="paid"))
    db.commit()


RATE = admin_metrics.USD_TO_EUR


def add_cut_off(db, user_id, description, tier="pro", ago=timedelta(minutes=12), update=False,
                conversation_id=None, params=None, gate=None, in_parts=False):
    """A build that reached its tier's output budget, as _sse_response records
    one. `gate`: how it reached the size gate (main._build_gate); None, as on
    a row from before 2026-11-21. `in_parts`: a build in parts that ran out
    of room."""
    input_params = {"conversation_id": conversation_id, "framework": "QBCore", "model": tier,
                    "description": description, "edit": update, "rebuilt_from_plan": False, "images": 0}
    if gate:
        input_params["gate"] = gate
    if in_parts:
        input_params["parts"] = True
    input_params.update(params or {})
    gen = Generation(user_id=user_id, type="script", input_params=json.dumps(input_params), output=None,
                     model=TIERS[tier]["model"], token_usage=json.dumps({"output_tokens": 30000}),
                     credits_charged=0, created_at=datetime.utcnow() - ago,
                     failure=f"truncated: {ai_generator.too_big_to_write(TIERS[tier]['model'])}")
    db.add(gen)
    db.commit()
    return gen


async def fake_cut_off(description, framework, features="", model=None, **kw):
    """A build that writes until its output budget runs out."""
    fake_cut_off.calls.append({"description": description, "model": model, **kw})
    yield "chunk", "=== fxmanifest.lua ===\n"
    yield "committed", None
    raise ai_generator.UnusableOutputError(ai_generator.too_big_to_write(model), usage={"output_tokens": 40000},
                                           model=model, category="truncated")
fake_cut_off.calls = []


def after_cut_off(tier, cut_tier=None, update=False, in_parts=False, units=0):
    """What a repeat of a build cut off on `cut_tier` is offered on `tier`."""
    cut = build_size.CutOff(1, datetime.utcnow(), cut_tier or tier, "", units, None, update=update,
                            in_parts=in_parts)
    return build_size.split_offer(None, tier, RATE, update=update, cut_off=cut)


async def fake_build_kw(description, framework, features="", model=None, **kw):
    """fake_build_ok that also records the keyword arguments main passes."""
    fake_build_kw.calls.append({"description": description, "model": model, **kw})
    yield "done", tc._script_result(model)
fake_build_kw.calls = []


async def fake_validation_fail(description, framework, features="", model=None, **kw):
    yield "chunk", "=== fxmanifest.lua ===\n"
    raise ai_generator.UnusableOutputError("the generated code failed validation — client.lua: use X",
                                           usage={"output_tokens": 900}, model=model)


async def no_planner(*args, **kwargs):  # pragma: no cover - a refusal must never plan
    raise AssertionError("the planner was called")
    yield


class CutOffBase(tc.ChatEndpointBase):
    def setUp(self):
        super().setUp()
        user = self.reload_user()
        user.credits = 40
        self.db.commit()
        pay(self.db, self.user_id)
        fake_cut_off.calls.clear()
        fake_build_kw.calls.clear()
        tc.fake_parts_ok.calls.clear()
        from rate_limit import api_limiter
        api_limiter.reset()

    def streams(self, generate=None, edit=None, parts=None):
        """Every way a build reaches a model, replaced: a check that refuses
        leaves each call list empty."""
        return [mock.patch.object(main, "stream_generate_script", generate or tc.fake_build_ok),
                mock.patch.object(main, "stream_edit_script", edit or tc.fake_edit_ok),
                mock.patch.object(main, "stream_build_in_parts", parts or tc.fake_parts_ok),
                mock.patch.object(main, "stream_expand_script_prompt", no_planner)]

    def run_with(self, patches, fn):
        for p in patches:
            p.start()
        try:
            return fn()
        finally:
            for p in reversed(patches):
                p.stop()

    def send_to(self, cid, **body):
        return self.client.post(f"/chat/conversations/{cid}/message", json=body)

    def counts(self):
        """What a refused build must leave as it was."""
        self.db.expire_all()
        return {"credits": self.reload_user().credits, "holds": self.db.query(CreditHold).count(),
                "generations": self.db.query(Generation).count(), "model_calls": self.db.query(ModelCall).count(),
                "strikes": self.db.query(AbuseStrike).count()}

    def open_gate(self):
        """These tests are about a build that got past the size gate and was
        cut off anyway — a Generate from a plan, or words the estimate
        passed — so the gate (build_size.check_turn, tested in
        test_build_size and below) lets their specs through whatever they
        count."""
        patch = mock.patch.object(build_size, "TOKENS_PER_UNIT", 1)
        patch.start()
        self.addCleanup(patch.stop)

    def assert_cut_off_before(self, r):
        self.assertEqual(r.status_code, 409, r.text)
        detail = r.json()["detail"]
        self.assertEqual(detail["error"], "cut_off_before")
        self.assertTrue(detail["message"].endswith("Nothing was charged."), detail["message"])
        self.assertIn("offer", detail)
        return detail


# ── The sequence of 2026-11-21 ───────────────────────────────────────────────

class ReplayTest(CutOffBase):
    """RPForge 2.0 cut off; then Standard on the same plan; then RPForge 2.0
    again on the spec reworded in a new chat. Only the first run may reach a
    model as one generation; a spec at half the size still builds."""

    def test_the_second_and_third_runs_are_refused_before_any_hold(self):
        self.open_gate()
        # 1. The planner's plan for one short idea: Generate is measured by the
        #    idea (main._plan_words), so the size gate lets it through, and
        #    RPForge 2.0 writes until its budget runs out.
        chat_store.add_message(self.db, self.cid, "user", "text", "A tournament system for my server")
        chat_store.add_message(self.db, self.cid, "assistant", "plan", spec(150))
        ev = self.run_with(self.streams(generate=fake_cut_off),
                           lambda: self.events(self.send(action="build", model="pro", expected_credits=8)))
        self.assertEqual((ev[-1]["type"], ev[-1]["category"]), ("error", "truncated"))
        self.assertIn("No credit was charged", ev[-1]["message"])
        self.assertEqual(len(fake_cut_off.calls), 1)
        first = self.counts()
        self.assertEqual(first["credits"], 40)                        # never charged
        cut = self.db.query(Generation).one()
        self.assertTrue(cut.failure.startswith("truncated: "), cut.failure)

        # 2. The same plan on Standard.
        r = self.run_with(self.streams(generate=fake_cut_off),
                          lambda: self.send(action="build", model="standard", expected_credits=1))
        detail = self.assert_cut_off_before(r)
        self.assertIn("A request this size was cut off", detail["message"])
        self.assertIn("on RPForge 2.0, so it is not run as one generation again.", detail["message"])
        offer = after_cut_off("standard", "pro")
        self.assertIn(f"It can be built in parts, file by file, for {offer.parts_credits} credits, or as a core "
                      f"first version for 1 credit, with the rest added as changes.", detail["message"])
        self.assertEqual((detail["cut_off_tier"], detail["cut_off_generation_id"]), ("pro", cut.id))
        self.assertEqual(self.counts(), first)                        # no hold, no row, no admission
        self.assertEqual(len(fake_cut_off.calls), 1)

        # 3. A new chat, the spec reworded, Plan off, RPForge 2.0 again.
        cid2 = self.create()["id"]
        reworded = spec(140, word="stage", head="Tournament manager. It needs")
        r = self.run_with(self.streams(generate=fake_cut_off),
                          lambda: self.send_to(cid2, action="build", text=reworded, model="pro", expected_credits=8))
        detail = self.assert_cut_off_before(r)
        self.assertEqual(self.counts(), first)
        self.assertEqual(len(fake_cut_off.calls), 1)                  # one model run in all
        self.assertEqual(chat_store.messages_for(self.db, cid2), [])  # the new chat's thread is untouched

        # A spec at half the size is another script: it builds, and is charged.
        cid3 = self.create()["id"]
        ev = self.run_with(self.streams(generate=fake_build_kw),
                           lambda: self.events(self.send_to(cid3, action="build", text=spec(75, word="part"),
                                                            model="pro", expected_credits=8)))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual([c["description"] for c in fake_build_kw.calls], [spec(75, word="part")])
        self.assertEqual(self.reload_user().credits, 32)
        self.assertEqual(self.db.query(AbuseStrike).count(), 0)       # a failed build is never a strike

    def test_the_same_prompt_sent_seven_times_runs_once(self):
        """user:27, #173–#183: one cut-off, then the same words again and
        again — each paid in full until 2026-11-30."""
        def seven(text):
            runs = []
            for _ in range(7):
                cid = self.create()["id"]
                r = self.run_with(self.streams(generate=fake_cut_off),
                                  lambda: self.send_to(cid, action="build", text=text, model="standard",
                                                       expected_credits=1))
                runs.append((r.status_code, None if r.status_code == 200 else r.json()["detail"]["error"]))
            return runs

        # A complete MDT of 40 modules is stopped by its size: it never reaches a model.
        self.assertEqual(seven(spec(40, word="module", head="A complete MDT with")),
                         [(409, "too_large_to_build")] * 7)
        self.assertEqual((len(fake_cut_off.calls), self.db.query(Generation).count()), (0, 0))
        # A request the size estimate passes (12 things, nothing else asked
        # for) and the model cuts off anyway: one run, then the offer.
        passed = spec(12, word="screen", head="A report tool with")
        self.assertTrue(build_size.check_turn(passed, "standard").fits)
        self.assertEqual(seven(passed), [(200, None)] + [(409, "cut_off_before")] * 6)
        self.assertEqual((len(fake_cut_off.calls), self.db.query(Generation).count()), (1, 1))
        self.assertEqual(self.reload_user().credits, 40)


# ── 1. A cut-off is remembered ───────────────────────────────────────────────

class RepeatRuleTest(CutOffBase):
    def setUp(self):
        super().setUp()
        self.open_gate()

    def build(self, text, tier="pro", cid=None, generate=None, **extra):
        price = extra.pop("price", TIERS[tier]["credits"])
        return self.run_with(self.streams(generate=generate or fake_build_kw),
                             lambda: self.send_to(cid or self.cid, action="build", text=text, model=tier,
                                                  expected_credits=price, **extra))

    def test_more_than_sixty_percent_of_the_units_is_a_repeat(self):
        add_cut_off(self.db, self.user_id, spec(100))
        before = self.counts()
        self.assert_cut_off_before(self.build(spec(61, word="round")))
        self.assertEqual(self.counts(), before)
        self.assertEqual(fake_build_kw.calls, [])
        # 60 of 100 is not more than 60 %: another script.
        self.assertEqual(self.events(self.build(spec(60, word="round")))[-1]["type"], "done")

    def test_a_small_unrelated_script_builds(self):
        add_cut_off(self.db, self.user_id, spec(150))
        ev = self.events(self.build("A /carry command for carrying a nearby player", tier="standard"))
        self.assertEqual(ev[-1]["type"], "done")

    def test_no_tier_runs_it_as_one_generation_again(self):
        """Until 2026-11-30 a tier that wrote more than the cut-off one got
        one more try: Standard, then Advanced, then RPForge 2.0 — each paid."""
        add_cut_off(self.db, self.user_id, spec(40), tier="standard")
        for tier in ("standard", "advanced", "pro"):
            with self.subTest(tier=tier):
                detail = self.assert_cut_off_before(self.build(spec(40), tier=tier))
                self.assertIn("cut off 12 minutes ago on Standard, so it is not run as one generation again",
                              detail["message"])
                offer = after_cut_off(tier, "standard")
                self.assertEqual(detail["offer"]["parts"]["credits"], offer.parts_credits)
                self.assertEqual(detail["offer"]["core"], {"credits": TIERS[tier]["credits"]})
                self.assertIsNone(detail["bigger_tier"])          # no larger tier to run it whole
                self.assertNotIn("writes it in one generation", detail["message"])
        self.assertEqual(fake_build_kw.calls, [])

    def test_in_parts_it_is_built_at_the_offers_price(self):
        add_cut_off(self.db, self.user_id, spec(40), tier="standard")
        price = after_cut_off("standard").parts_credits
        self.assertGreater(price, 1)
        r = self.build(spec(40), tier="standard", confirm_large=True)            # at one generation's price: no
        self.assertEqual((r.status_code, r.json()["detail"]["error"], r.json()["detail"]["credits"]),
                         (409, "price_changed", price))
        ev = self.events(self.build(spec(40), tier="standard", confirm_large=True, price=price))
        self.assertEqual((ev[-1]["type"], ev[-1]["credits_charged"]), ("done", price))
        self.assertEqual(fake_build_kw.calls, [])                                # never as one generation
        self.assertEqual(tc.fake_parts_ok.calls[-1]["credits"], price)
        self.assertEqual(self.reload_user().credits, 40 - price)

    def test_a_cut_off_request_in_parts_is_priced_for_more_than_one_generation_wrote(self):
        offer = after_cut_off("standard")
        self.assertEqual(offer.parts_tokens,
                         int(build_size.one_pass_code_tokens("standard") * build_size.CUT_OFF_GROWTH))
        self.assertEqual(offer.parts_credits, model_tiers.staged_credits("standard", offer.parts_tokens, RATE))
        # Cut off on RPForge 2.0: more than RPForge 2.0 wrote, whatever tier builds it in parts —
        # up to that tier's largest build in parts.
        grown = int(build_size.one_pass_code_tokens("pro") * build_size.CUT_OFF_GROWTH)
        self.assertEqual(after_cut_off("pro").parts_tokens, grown)
        self.assertEqual(after_cut_off("standard", "pro").parts_tokens,
                         min(grown, model_tiers.STAGED_MAX_CODE_TOKENS["standard"]))

    def test_as_a_core_first_version_it_is_one_generation(self):
        add_cut_off(self.db, self.user_id, spec(40), tier="standard")
        ev = self.events(self.build(spec(40), tier="standard", core=True))
        self.assertEqual((ev[-1]["type"], ev[-1]["credits_charged"]), ("done", 1))
        self.assertTrue(fake_build_kw.calls[-1]["core"])
        self.assertIn(main.CORE_NOTE, fake_build_kw.calls[-1]["description"])
        # A change to it afterwards is an update, not the cut-off request again.
        ev = self.run_with(self.streams(), lambda: self.events(self.send(
            action="build", text="Add bracket 41", model="standard", expected_credits=1)))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertIn("Requested change: Add bracket 41", tc.fake_edit_ok.calls[-1]["plan"])

    def test_the_planners_plan_and_an_edited_plan_are_measured_spec_against_spec(self):
        add_cut_off(self.db, self.user_id, spec(100))
        chat_store.add_message(self.db, self.cid, "user", "text", "A tournament system")
        chat_store.add_message(self.db, self.cid, "assistant", "plan", spec(90, word="match"))
        for body in ({}, {"plan": spec(95, word="game")}):
            with self.subTest(body=body):
                r = self.run_with(self.streams(), lambda: self.send(action="build", model="pro",
                                                                   expected_credits=8, **body))
                self.assert_cut_off_before(r)
        self.assertEqual(tc.fake_build_ok.calls, [])

    def test_a_cut_off_in_another_chat_counts(self):
        other = self.create()["id"]
        add_cut_off(self.db, self.user_id, spec(100), conversation_id=other)
        self.assert_cut_off_before(self.build(spec(100)))

    def test_an_old_cut_off_is_forgotten(self):
        add_cut_off(self.db, self.user_id, spec(100), ago=timedelta(hours=25))
        self.assertEqual(self.events(self.build(spec(100)))[-1]["type"], "done")
        with mock.patch.dict(os.environ, {"CUT_OFF_HOURS": "48"}):
            self.assert_cut_off_before(self.build(spec(100), cid=self.create()["id"]))

    def test_another_accounts_cut_off_does_not_count(self):
        other = tc.make_user(self.db, credits=5, email="other@test.io")
        add_cut_off(self.db, other.id, spec(100))
        self.assertEqual(self.events(self.build(spec(100)))[-1]["type"], "done")

    def test_a_delivered_build_or_another_failure_is_not_a_cut_off(self):
        gen = add_cut_off(self.db, self.user_id, spec(100))
        gen.failure = "validation: the generated code failed validation"
        self.db.commit()
        self.assertEqual(self.events(self.build(spec(100)))[-1]["type"], "done")

    def test_a_change_is_measured_with_the_spec_it_is_added_to(self):
        # Plan off, a later message is a change to the latest spec: the model
        # would get the whole cut-off spec again.
        add_cut_off(self.db, self.user_id, spec(100), tier="standard", gate="plan_off")
        chat_store.add_message(self.db, self.cid, "user", "text", "A tournament system")
        chat_store.add_message(self.db, self.cid, "user", "plan", spec(100))
        r = self.build("Add a leaderboard", tier="standard")
        detail = self.assert_cut_off_before(r)
        self.assertIn("A request this size was cut off 12 minutes ago on Standard, so", detail["message"])

    def test_an_update_is_compared_with_updates_only(self):
        """An update writes a delivered resource again plus a change: whether
        it fits is its own size's question, whatever its spec's first build
        did — and a cut-off update is repeated only by an update."""
        files = [{"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'"},
                 {"name": "client.lua", "language": "lua", "content": "print(1)"}]
        g = Generation(user_id=self.user_id, type="script", input_params="{}", credits_charged=1,
                       output=json.dumps({**tc._script_result(STANDARD), "files": files}))
        self.db.add(g)
        self.db.commit()
        chat_store.add_message(self.db, self.cid, "user", "plan", spec(100))
        chat_store.add_message(self.db, self.cid, "assistant", "build", "", generation_id=g.id)
        first_build = add_cut_off(self.db, self.user_id, spec(100), tier="standard")
        ev = self.run_with(self.streams(), lambda: self.events(self.send(
            action="build", text="Add a leaderboard", model="standard", expected_credits=1)))
        self.assertEqual(ev[-1]["type"], "done")                              # not a repeat of a first build
        self.db.delete(first_build)
        self.db.commit()
        add_cut_off(self.db, self.user_id, spec(100) + "\n\nRequested change: Add a leaderboard", tier="standard",
                    update=True)
        r = self.run_with(self.streams(), lambda: self.send(
            action="build", text="Add a second leaderboard", model="standard", expected_credits=1))
        detail = self.assert_cut_off_before(r)
        # An update has no core version: in parts, or a smaller change.
        self.assertIsNone(detail["offer"]["core"])
        self.assertIn("The update can be built in parts, file by file, for", detail["message"])
        self.assertIn("or ask for a smaller change.", detail["message"])

    def test_the_minutes_say_when(self):
        add_cut_off(self.db, self.user_id, spec(100), ago=timedelta(minutes=1, seconds=5))
        self.assertIn("cut off a minute ago", self.assert_cut_off_before(self.build(spec(100)))["message"])
        self.db.query(Generation).delete()
        self.db.commit()
        add_cut_off(self.db, self.user_id, spec(100), ago=timedelta(hours=3, minutes=10))
        self.assertIn("cut off about 3 hours ago", self.assert_cut_off_before(self.build(spec(100)))["message"])

    def test_admins_are_exempt(self):
        user = self.reload_user()
        user.is_admin = True
        self.db.commit()
        add_cut_off(self.db, self.user_id, spec(100))
        self.assertEqual(self.events(self.build(spec(100)))[-1]["type"], "done")
        # Theirs is offered nothing when it is cut off again: nothing closes for them.
        ev = self.events(self.build(spec(100), generate=fake_cut_off, cid=self.create()["id"]))
        self.assertEqual(ev[-1]["category"], "truncated")
        self.assertNotIn("offer", ev[-1])

    def test_the_setting(self):
        self.assertIn(cfg.CUT_OFF_HOURS, cfg.ALL)
        with mock.patch.dict(os.environ, {"CUT_OFF_HOURS": ""}):
            self.assertEqual(cfg.CUT_OFF_HOURS.value, 24)
        with mock.patch.dict(os.environ, {"CUT_OFF_HOURS": "0"}):
            self.assertEqual(cfg.CUT_OFF_HOURS.value, 24)            # under the minimum: the default
        self.assertIn("CUT_OFF_HOURS", [s["env"] for s in cfg.settings()])   # Admin → Abuse
        self.assertIn("CUT_OFF_HOURS", (ROOT / "backend" / ".env.example").read_text(encoding="utf-8"))

    def test_a_tiny_cut_off_spec_is_compared_by_its_text(self):
        # One sentence asks for one "thing" however big it is: by size alone
        # every script after it would be a repeat.
        add_cut_off(self.db, self.user_id, "A complete server economy with everything in it", tier="standard",
                    gate="plan_off")
        ev = self.events(self.build("A /carry command for carrying a nearby player", tier="standard"))
        self.assertEqual(ev[-1]["type"], "done")
        other = self.create()["id"]
        self.assert_cut_off_before(self.build("a complete  server economy with everything in it", tier="standard",
                                              cid=other))

    def test_the_planners_smaller_version_after_cut_off_words_builds(self):
        # The free way out. A plan's lines count several times the things of
        # the words it was written from (a two-item shop's plan counted 87),
        # so it is not measured against cut-off words.
        add_cut_off(self.db, self.user_id, spec(40), tier="standard", gate="plan_off",
                    conversation_id=self.cid)
        chat_store.add_message(self.db, self.cid, "user", "text", spec(40))
        chat_store.add_message(self.db, self.cid, "user", "plan", spec(40))
        chat_store.add_message(self.db, self.cid, "assistant", "error", "AI generation failed: …")
        chat_store.add_message(self.db, self.cid, "user", "text", "Plan a smaller first version of this: only the "
                               "core. List what is left for later changes.")
        chat_store.add_message(self.db, self.cid, "assistant", "plan", spec(80, word="core part"))
        r = self.run_with(self.streams(generate=fake_build_kw),
                          lambda: self.send(action="build", model="standard", expected_credits=1))
        self.assertEqual(self.events(r)[-1]["type"], "done")

    def test_the_same_words_through_the_planner_are_a_repeat(self):
        # A first plan is measured by the request it was written from.
        add_cut_off(self.db, self.user_id, spec(40), tier="standard", gate="plan_off")
        chat_store.add_message(self.db, self.cid, "user", "text", spec(40, word="round"))
        chat_store.add_message(self.db, self.cid, "assistant", "plan", spec(90, word="match"))
        r = self.run_with(self.streams(), lambda: self.send(action="build", model="standard", expected_credits=1))
        self.assert_cut_off_before(r)
        self.assertEqual(tc.fake_build_ok.calls, [])

    def test_a_cut_off_plan_is_compared_with_words(self):
        add_cut_off(self.db, self.user_id, spec(100), gate="planner_plan")
        self.assert_cut_off_before(self.build(spec(70, word="stage")))
        self.assertEqual(self.events(self.build(spec(50, word="stage")))[-1]["type"], "done")


class RepeatsTest(unittest.TestCase):
    """build_size's pure rule."""

    def cut(self, text, tier="pro", words=None, minutes=12, **kw):
        return build_size.CutOff(1, datetime.utcnow() - timedelta(minutes=minutes), tier, text,
                                 build_size.requirement_units(text), words, **kw)

    def test_share(self):
        self.assertEqual((build_size.REPEAT_SHARE, build_size.REPEAT_MIN_UNITS), (0.6, 10))
        cut = self.cut(spec(100))
        self.assertFalse(build_size.repeats(build_size.build_request(spec(60, word="x"), words=True), cut))
        self.assertTrue(build_size.repeats(build_size.build_request(spec(61, word="x"), words=True), cut))

    def test_a_spec_that_holds_the_cut_off_one_repeats_it_whatever_its_size(self):
        cut = self.cut("A complete server economy")
        new = build_size.build_request("A complete   SERVER economy\n\nRequested change: add a bank", words=True)
        self.assertTrue(build_size.repeats(new, cut))
        self.assertFalse(build_size.repeats(build_size.build_request("A bank", words=True), cut))
        self.assertFalse(build_size.repeats(build_size.build_request("A bank", words=True), self.cut("")))

    def test_words_with_words_and_plans_with_plans(self):
        words = self.cut(spec(40), words=True)
        plan = build_size.build_request(spec(90, word="m"), words=False, word_text=spec(30, word="r"))
        self.assertTrue(build_size.repeats(plan, words))              # 30 of 40 things asked again
        revised = build_size.build_request(spec(90, word="m"), words=False)
        self.assertFalse(build_size.repeats(revised, words))          # no words to compare: the user's choice
        self.assertTrue(build_size.repeats(revised, self.cut(spec(100, word="p"), words=False)))
        self.assertTrue(build_size.repeats(revised, self.cut(spec(100, word="p"))))   # a row from before: as it is

    def test_a_first_build_with_first_builds_an_update_with_updates(self):
        first = build_size.build_request(spec(60), words=True)
        update = build_size.build_request(spec(60), words=True, update=True)
        self.assertTrue(build_size.repeats(first, self.cut(spec(60))))
        self.assertFalse(build_size.repeats(update, self.cut(spec(60))))
        self.assertTrue(build_size.repeats(update, self.cut(spec(60), update=True)))
        self.assertFalse(build_size.repeats(first, self.cut(spec(60), update=True)))

    def test_whatever_tier_cut_it_off(self):
        new = build_size.build_request(spec(100), words=False)
        cuts = [self.cut(spec(500, word="z"), tier="pro", minutes=1),      # 100 is not 60 % of 500
                self.cut(spec(100), tier="standard", minutes=5), self.cut(spec(100), tier="advanced", minutes=9)]
        self.assertIs(build_size.repeated_cut_off(new, cuts), cuts[1])     # the newest it repeats
        self.assertIsNone(build_size.repeated_cut_off(new, cuts[:1]))
        self.assertIsNone(build_size.repeated_cut_off(new, []))

    def test_the_offer(self):
        size = build_size.check_turn(tc._many(40), "standard")
        offer = build_size.split_offer(size, "standard", RATE)
        self.assertEqual(offer.parts_tokens, size.code_tokens)
        self.assertEqual(offer.parts_credits, model_tiers.staged_credits("standard", size.code_tokens, RATE))
        self.assertEqual((offer.core_credits, offer.bigger_tier), (1, "advanced"))
        # An update has no core version.
        self.assertIsNone(build_size.split_offer(size, "standard", RATE, update=True).core_credits)
        # After a cut-off: more than that tier wrote in one generation, and no larger tier to run it whole.
        cut = self.cut(tc._many(40), tier="standard")
        again = build_size.split_offer(size, "standard", RATE, cut_off=cut)
        self.assertGreaterEqual(again.parts_tokens,
                                int(build_size.one_pass_code_tokens("standard") * build_size.CUT_OFF_GROWTH))
        self.assertIsNone(again.bigger_tier)
        # After a build in parts ran out of room: not in parts again.
        failed = build_size.split_offer(size, "standard", RATE, cut_off=cut._replace(in_parts=True))
        self.assertEqual((failed.parts_credits, failed.core_credits), (None, 1))
        # Never more than the tier's largest build in parts, never less than one generation's code.
        huge = build_size.split_offer(build_size.check_turn(tc._many(900), "pro"), "pro", RATE)
        self.assertEqual(huge.parts_tokens, model_tiers.STAGED_MAX_CODE_TOKENS["pro"])
        self.assertEqual(build_size.split_offer(None, "advanced", RATE).parts_tokens,
                         build_size.one_pass_code_tokens("advanced"))


# ── 2 and 3. Too big for one generation ──────────────────────────────────────

class OfferTest(CutOffBase):
    def build(self, text, tier="standard", **extra):
        price = extra.pop("price", TIERS[tier]["credits"])
        return self.run_with(self.streams(generate=fake_build_kw),
                             lambda: self.send(action="build", text=text, model=tier, expected_credits=price,
                                               **extra))

    def too_large(self, r):
        self.assertEqual(r.status_code, 409, r.text)
        detail = r.json()["detail"]
        self.assertEqual(detail["error"], "too_large_to_build")
        return detail

    def test_it_is_never_run_as_one_generation(self):
        detail = self.too_large(self.build(tc._many(40)))
        self.assertTrue(detail["can_confirm"])
        price = detail["offer"]["parts"]["credits"]
        ev = self.events(self.build(tc._many(40), confirm_large=True, price=price))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual(fake_build_kw.calls, [])
        gen = self.db.query(Generation).one()
        params = json.loads(gen.input_params)
        self.assertTrue(params["parts"])                                 # on record
        self.assertEqual((params["credits"], gen.credits_charged), (price, price))

    def test_a_build_that_fits_records_neither(self):
        self.events(self.build("A /carry command for carrying a nearby player"))
        params = json.loads(self.db.query(Generation).one().input_params)
        self.assertNotIn("confirm_large", params)
        self.assertNotIn("parts", params)
        self.assertNotIn("core", params)
        self.assertEqual(params["gate"], "plan_off")

    def test_a_cut_off_of_another_script_changes_nothing(self):
        """Until 2026-11-30 any cut-off took "Build anyway" away for a day.
        The offer is not one generation, so it stays."""
        plain = self.too_large(self.build(tc._many(40)))
        add_cut_off(self.db, self.user_id, spec(150), tier="pro")   # 60 things is not a repeat of 150
        detail = self.too_large(self.build(tc._many(40)))
        self.assertEqual(detail["offer"], plain["offer"])
        self.assertEqual(detail["bigger_tier"], "advanced")
        self.assertEqual(detail["message"], plain["message"])

    def test_on_the_largest_tier_it_is_still_offered(self):
        detail = self.too_large(self.build(tc._many(250), tier="pro"))
        self.assertEqual(detail["bigger_tier"], None)
        self.assertTrue(detail["can_confirm"])
        self.assertEqual(detail["offer"]["core"], {"credits": 8})

    def test_the_planners_plan_too(self):
        # A plan card's Generate measured by its idea (main._plan_words).
        chat_store.add_message(self.db, self.cid, "user", "text", tc._many(250))
        chat_store.add_message(self.db, self.cid, "assistant", "plan", "Framework: QBCore. A big HUD.")
        r = self.run_with(self.streams(generate=fake_build_kw),
                          lambda: self.send(action="build", model="pro", expected_credits=8))
        detail = self.too_large(r)
        self.assertIn("Your idea asks for about 250 separate things", detail["message"])
        self.assertEqual(fake_build_kw.calls, [])


class AfterACutOffTest(CutOffBase):
    """A build cut off, and then sent again and again: one model run as one
    generation, then refusals before any hold — or the build in parts, or the
    core first version."""

    def setUp(self):
        super().setUp()
        self.open_gate()

    def send_new(self, text, tier, parts=None, **extra):
        cid = self.create()["id"]
        price = extra.pop("price", TIERS[tier]["credits"])
        return self.run_with(self.streams(generate=fake_cut_off, parts=parts),
                             lambda: self.send_to(cid, action="build", text=text, model=tier,
                                                  expected_credits=price, **extra))

    def test_the_cut_off_turn_carries_the_offer(self):
        ev = self.events(self.send_new(spec(40), "standard"))
        self.assertEqual((ev[-1]["type"], ev[-1]["category"]), ("error", "truncated"))
        offer = after_cut_off("standard")
        self.assertEqual(ev[-1]["offer"], {
            "parts": {"credits": offer.parts_credits, "lines": main.build_parts.lines_for(offer.parts_tokens)},
            "core": {"credits": 1}})
        self.assertTrue(ev[-1]["can_confirm"])
        self.assertIsNone(ev[-1]["bigger_tier"])
        self.assertIn("Build it in parts, or build a core first version and add the rest as changes",
                      ev[-1]["message"])

    def test_one_run_then_refused_before_any_hold_on_every_tier(self):
        ev = self.events(self.send_new(spec(40), "standard"))
        self.assertEqual(ev[-1]["category"], "truncated")
        after_first = self.counts()
        for text in (spec(40), spec(35, word="lamp", head="A light show with")):
            for tier in ("standard", "advanced", "pro"):
                with self.subTest(text=text[:20], tier=tier):
                    self.assert_cut_off_before(self.send_new(text, tier))
        self.assertEqual(self.counts(), after_first)
        self.assertEqual(len(fake_cut_off.calls), 1)           # one model run in all
        self.assertEqual(self.reload_user().credits, 40)       # none of it charged
        self.assertEqual(self.db.query(AbuseStrike).count(), 0)

    def test_a_build_in_parts_that_ran_out_of_room_is_not_built_in_parts_again(self):
        add_cut_off(self.db, self.user_id, spec(40), tier="standard", in_parts=True)
        detail = self.assert_cut_off_before(self.send_new(spec(40), "standard"))
        self.assertIn("was built in parts 12 minutes ago and was bigger than its price paid for, so it is not built "
                      "in parts again.", detail["message"])
        self.assertEqual(detail["offer"], {"parts": None, "core": {"credits": 1}})
        self.assertFalse(detail["can_confirm"])
        self.assertIn("It can be built as a core first version for 1 credit, with the rest added as changes, or ask "
                      "the planner for a smaller first version (free).", detail["message"])
        # confirm_large is not taken; the core version is.
        self.assert_cut_off_before(self.send_new(spec(40), "standard", confirm_large=True, price=3))
        self.assertEqual(tc.fake_parts_ok.calls, [])
        ev = self.run_with(self.streams(generate=fake_build_kw), lambda: self.events(self.send(
            action="build", text=spec(40), model="standard", expected_credits=1, core=True)))
        self.assertEqual(ev[-1]["type"], "done")

    def test_the_planners_smaller_version_still_builds(self):
        add_cut_off(self.db, self.user_id, tc._many(40), tier="standard", gate="plan_off", conversation_id=self.cid)
        chat_store.add_message(self.db, self.cid, "user", "text", tc._many(40))
        chat_store.add_message(self.db, self.cid, "user", "plan", tc._many(40))
        chat_store.add_message(self.db, self.cid, "user", "text", "Plan a smaller first version of this: only the "
                               "core. List what is left for later changes.")
        chat_store.add_message(self.db, self.cid, "assistant", "plan", spec(30, word="core part"))
        r = self.run_with(self.streams(generate=fake_build_kw),
                          lambda: self.send(action="build", model="advanced", expected_credits=4))
        self.assertEqual(self.events(r)[-1]["type"], "done")

    def test_after_24_hours_it_may_be_tried_again(self):
        add_cut_off(self.db, self.user_id, spec(40), tier="standard", ago=timedelta(hours=25))
        ev = self.events(self.send_new(spec(40), "standard"))
        self.assertEqual(ev[-1]["type"], "error")             # it ran (and the fake cut it off)
        self.assertEqual(len(fake_cut_off.calls), 1)


# ── 4. What a cut-off build says ─────────────────────────────────────────────

class TooBigToWriteTest(unittest.TestCase):
    def test_a_first_build_names_the_two_ways(self):
        for model, label in ((STANDARD, "Standard"), (ADVANCED, "Advanced"), (PRO, "RPForge 2.0")):
            text = ai_generator.too_big_to_write(model)
            self.assertIn(f"this script is too big to write in one go — {label} reached its output limit before it "
                          f"finished", text)
            self.assertTrue(text.endswith("Build it in parts, or build a core first version and add the rest as "
                                          "changes"), text)
            self.assertNotIn("or pick", text)                  # no larger tier: it is never run whole again

    def test_an_update_names_its_own(self):
        update = ai_generator.too_big_to_write(STANDARD, update=True)
        self.assertIn("an update writes every file anew", update)
        self.assertTrue(update.endswith("Build the update in parts, or ask for a smaller change"), update)

    def test_a_build_in_parts_that_ran_out_of_room(self):
        text = ai_generator.too_big_to_write(STANDARD, in_parts=True)
        self.assertIn("bigger than its price pays for", text)
        self.assertNotIn("in parts, or", text)
        self.assertTrue(text.endswith("ask the planner for a smaller first version"), text)

    def test_the_user_facing_sentence_has_one_period_between_each(self):
        for text in (ai_generator.too_big_to_write(PRO), ai_generator.too_big_to_write(PRO, update=True),
                     ai_generator.too_big_to_write(PRO, in_parts=True)):
            message = main._failure(ai_generator.UnusableOutputError(text, category="truncated"))
            self.assertNotIn("..", message)
            self.assertEqual(main._failure_record(ai_generator.UnusableOutputError(text, category="truncated"))
                             .split(":")[0], "truncated")


class CutOffRunTest(CutOffBase):
    def test_a_cut_off_with_nothing_written_is_not_continued_or_retried(self):
        async def cut_off_stream(messages, model=None, **kwargs):
            yield "final", {"raw": "", "truncated": True, "usage": {"output_tokens": 32768}}

        chat_store.add_message(self.db, self.cid, "user", "text", "A tournament system for my server")
        chat_store.add_message(self.db, self.cid, "assistant", "plan", spec(150))
        with mock.patch.object(ai_generator, "_claude_stream", cut_off_stream), \
             mock.patch.object(ai_generator, "_claude_complete", mock.AsyncMock()) as retry:
            ev = self.events(self.send(action="build", model="standard", expected_credits=1))
        retry.assert_not_awaited()
        self.assertEqual((ev[-1]["type"], ev[-1]["category"]), ("error", "truncated"))
        self.assertIn("Standard reached its output limit", ev[-1]["message"])
        self.assertEqual(self.reload_user().credits, 40)
        self.assertEqual(self.db.query(Generation).one().failure.split(":")[0], "truncated")


class ErrorEventTest(CutOffBase):
    def test_a_failed_turn_says_its_category(self):
        # The page shows the ways out above the composer for a cut-off (lib/sizeWarning.ts).
        ev = self.run_with(self.streams(generate=fake_cut_off),
                           lambda: self.events(self.send(action="build", text="A small shop", model="standard",
                                                         expected_credits=1)))
        self.assertEqual(ev[-1]["category"], "truncated")
        self.assertIn("offer", ev[-1])
        ev = self.run_with(self.streams(generate=fake_validation_fail),
                           lambda: self.events(self.send_to(self.create()["id"], action="build",
                                                            text="A /carry command for carrying a nearby player",
                                                            model="advanced", expected_credits=4)))
        self.assertEqual((ev[-1]["type"], ev[-1]["category"]), ("error", "validation"))
        self.assertNotIn("offer", ev[-1])                      # only a cut-off carries one


# ── 6. Admin ─────────────────────────────────────────────────────────────────

class AdminRowTest(unittest.TestCase):
    def setUp(self):
        self.db = tc.make_session()
        self.admin = tc.make_user(self.db, email="admin@test.io")
        self.admin.is_admin = True
        self.db.commit()
        self.user = tc.make_user(self.db, email="user@test.io")

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.admin
        trust_admin_session(main)
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def test_a_failed_build_says_how_it_was_run(self):
        anyway = add_cut_off(self.db, self.user.id, spec(100), params={"confirm_large": True})   # a row from before
        in_parts = add_cut_off(self.db, self.user.id, spec(80), in_parts=True)
        core = add_cut_off(self.db, self.user.id, spec(60), params={"core": True})
        plain = add_cut_off(self.db, self.user.id, spec(50))
        r = self.client.get("/admin/generations")
        self.assertEqual(r.status_code, 200, r.text)
        rows = {row["id"]: row for row in r.json()["items"]}
        self.assertEqual([(rows[g.id]["confirm_large"], rows[g.id]["parts"], rows[g.id]["core"])
                          for g in (anyway, in_parts, core, plain)],
                         [(True, False, False), (False, True, False), (False, False, True), (False, False, False)])


# ── 6. tools/cut_off_report.py ──────────────────────────────────────────────

class ReportToolTest(unittest.TestCase):
    """Read-only: every cut-off build with how it passed the gate, and every
    delivered build with its output tokens, to recalibrate build_size later."""
    TOOL = ROOT / "backend" / "tools" / "cut_off_report.py"

    def test_it_lists_every_cut_off_and_delivered_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            url = f"sqlite:///{tmp}/report.db"
            engine = create_engine(url)
            Base.metadata.create_all(engine)
            db = sessionmaker(bind=engine)()
            user = tc.make_user(db, email="a@test.io")
            user_id = user.id
            base = datetime.utcnow() - timedelta(hours=2)

            def thread(*messages, at):
                conv = Conversation(user_id=user.id)
                db.add(conv)
                db.commit()
                for i, (role, kind, content) in enumerate(messages):
                    db.add(ChatMessage(conversation_id=conv.id, role=role, kind=kind, content=content,
                                       created_at=at + timedelta(seconds=i)))
                db.commit()
                return conv.id

            def gen(cid, description, tier, at, output=None, out_tokens=30000, params=None):
                p = {"conversation_id": cid, "framework": "QBCore", "model": tier, "description": description,
                     "edit": False}
                p.update(params or {})
                g = Generation(user_id=user.id, type="script", input_params=json.dumps(p),
                               output=json.dumps(output) if output else None, model=TIERS[tier]["model"],
                               token_usage=json.dumps({"output_tokens": out_tokens}),
                               credits_charged=TIERS[tier]["credits"] if output else 0, created_at=at,
                               failure=None if output else "truncated: this script is too big to write in one go")
                db.add(g)
                db.commit()
                return g.id

            big = spec(150)
            # Plan off: the description is the spec.
            c1 = thread(("user", "text", big), ("user", "plan", big), at=base)
            g1 = gen(c1, big, "pro", base + timedelta(minutes=5))
            # The planner's plan for one idea.
            c2 = thread(("user", "text", "A tournament system"), ("assistant", "plan", spec(90)),
                        at=base + timedelta(minutes=10))
            g2 = gen(c2, spec(90), "standard", base + timedelta(minutes=15))
            # A revised plan.
            c3 = thread(("user", "text", "A tournament system"), ("assistant", "plan", spec(90)),
                        ("user", "text", "Add a leaderboard"), ("assistant", "plan", spec(95)),
                        at=base + timedelta(minutes=20))
            g3 = gen(c3, spec(95), "pro", base + timedelta(minutes=25))
            # An edited plan, recorded at build time (input_params["gate"]).
            g4 = gen(c3, spec(99), "pro", base + timedelta(minutes=30), params={"gate": "edited_plan",
                                                                                 "confirm_large": True})
            # A delivered build: its output tokens are the estimate's check.
            g5 = gen(c2, spec(20), "standard", base + timedelta(minutes=35),
                     output={"files": [{"name": "fxmanifest.lua", "content": "x"}]}, out_tokens=12345)
            # Not a build: a plan, and another failure.
            db.add(Generation(user_id=user.id, type="chat_plan", input_params="{}", output="{}", credits_charged=0))
            db.add(Generation(user_id=user.id, type="script", input_params="{}", output=None, credits_charged=0,
                              failure="validation: x"))
            db.commit()
            db.close()
            engine.dispose()
            out = Path(tmp) / "report.md"
            env = {**os.environ, "DATABASE_URL": url, "ANTHROPIC_API_KEY": "", "STRIPE_SECRET_KEY": ""}
            run = subprocess.run([sys.executable, str(self.TOOL), "--out", str(out)], cwd=self.TOOL.parents[1],
                                 env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            report = out.read_text(encoding="utf-8")
        rows = {int(line.split("|")[1].strip().lstrip("#")): [c.strip() for c in line.split("|")[1:-1]]
                for line in report.splitlines() if line.startswith("| #")}
        self.assertEqual(set(rows), {g1, g2, g3, g4, g5})
        # | #id | when | user | tier | € | spec chars | units | gate | anyway | (output tokens | estimate)
        self.assertEqual(rows[g1][3:9], ["RPForge 2.0", rows[g1][4], str(len(big)), "150", "plan off (inferred)", ""])
        self.assertEqual(rows[g2][7], "planner's plan (inferred)")
        self.assertEqual(rows[g3][7], "revised plan (inferred)")
        self.assertEqual(rows[g4][7:9], ["edited plan", "yes"])
        # Which earlier cut-off each repeats, as main._chat_build judges it now.
        self.assertEqual([rows[g][9] for g in (g1, g2, g3, g4)], ["", "", f"#{g2}", f"#{g3}"])
        self.assertIn("**4 cut-off builds", report)
        self.assertIn("2 of them", report)
        self.assertEqual(rows[g5][3], "Standard")
        self.assertEqual(rows[g5][9:11], ["12345", str(build_size.BASE_TOKENS + 20 * build_size.TOKENS_PER_UNIT)])
        self.assertTrue(rows[g1][4].startswith("€"), rows[g1][4])
        self.assertIn(f"user:{user_id}", rows[g1][2])
        self.assertNotIn("a@test.io", report)                         # ids only, never an email
        self.assertNotIn("bracket 1", report)                         # nor a spec's words


if __name__ == "__main__":
    unittest.main()
