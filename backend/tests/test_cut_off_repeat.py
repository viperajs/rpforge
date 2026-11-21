"""A build cut off at its tier's output budget is remembered (2026-11-21).

A cut-off build is never charged, but the whole output budget is paid to
Anthropic: about €2.25 on RPForge 2.0, €0.30 on Standard. On 2026-11-21 one
account did it three times in 31 minutes for the same tournament system
(RPForge 2.0, Standard, RPForge 2.0 again with the spec reworded in a new
chat — €4.79): nothing remembered the first cut-off, the size gate skips
plans, and the refunded-runs budget (€3.00) is more than one RPForge 2.0
cut-off.

- `cut_off_before` (409, before any hold): a build whose spec asks for more
  than build_size.REPEAT_SHARE (60 %) of the requirement_units of a spec cut
  off in the last CUT_OFF_HOURS — or holds that whole spec — on a tier that
  writes no more than the one that cut it off. Spec against spec, in any
  conversation; confirm_large never passes it. Words are compared with words
  and plans with plans (a plan's lines count several times the things of the
  words it was written from), and a cut-off spec of under REPEAT_MIN_UNITS
  things only by its text — so the planner's smaller first version, the way
  out the refusal offers, is not refused for being a plan. A cut-off build that
  was sent with "Build anyway" closes every tier: the size warning said it
  could not be written, so no model builds it (2026-11-21, the owner's rule).
- For CUT_OFF_HOURS after any cut-off the size gate offers no "Build anyway"
  (`can_confirm: false`, confirm_large ignored); on the largest tier, or when
  no tier fits, it never does.
- ai_generator.too_big_to_write names a larger tier only when the user has not
  already had a larger one cut this spec off; on RPForge 2.0 it says no model
  writes this in one generation.
- /admin/generations says when a failed build was sent with "Build anyway";
  tools/cut_off_report.py lists every cut-off and delivered build.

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
import ai_generator  # noqa: E402
import build_size  # noqa: E402
import chat_store  # noqa: E402
import main  # noqa: E402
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


def add_cut_off(db, user_id, description, tier="pro", ago=timedelta(minutes=12), update=False,
                conversation_id=None, params=None, gate=None, anyway=False):
    """A build that reached its tier's output budget, as _sse_response records
    one. `gate`: how it reached the size gate (main._build_gate); None, as on
    a row from before 2026-11-21."""
    input_params = {"conversation_id": conversation_id, "framework": "QBCore", "model": tier,
                    "description": description, "edit": update, "rebuilt_from_plan": False, "images": 0}
    if gate:
        input_params["gate"] = gate
    if anyway:
        input_params["confirm_large"] = True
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
    raise ai_generator.UnusableOutputError(
        ai_generator.too_big_to_write(model, tried_tier=kw.get("tried_tier"), anyway=kw.get("anyway", False)),
        usage={"output_tokens": 40000}, model=model, category="truncated")
fake_cut_off.calls = []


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
        from rate_limit import api_limiter
        api_limiter.reset()

    def streams(self, generate=None, edit=None):
        """Every way a build reaches a model, replaced: a check that refuses
        leaves each call list empty."""
        return [mock.patch.object(main, "stream_generate_script", generate or tc.fake_build_ok),
                mock.patch.object(main, "stream_edit_script", edit or tc.fake_edit_ok),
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

    def assert_cut_off_before(self, r):
        self.assertEqual(r.status_code, 409, r.text)
        detail = r.json()["detail"]
        self.assertEqual(detail["error"], "cut_off_before")
        self.assertFalse(detail["can_confirm"])
        self.assertTrue(detail["message"].endswith("Nothing was charged."), detail["message"])
        return detail


# ── The sequence of 2026-11-21 ───────────────────────────────────────────────

class ReplayTest(CutOffBase):
    """RPForge 2.0 cut off; then Standard on the same plan; then RPForge 2.0
    again on the spec reworded in a new chat. Only the first run may reach a
    model; a spec at half the size still builds."""

    def test_the_second_and_third_runs_are_refused_before_any_hold(self):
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

        # 2. The same plan on Standard, which writes less.
        r = self.run_with(self.streams(generate=fake_cut_off),
                          lambda: self.send(action="build", model="standard", expected_credits=1))
        detail = self.assert_cut_off_before(r)
        self.assertIn("A request this size was cut off", detail["message"])
        self.assertIn("on RPForge 2.0, and Standard writes less", detail["message"])
        self.assertIn("would be cut off again", detail["message"])
        self.assertIn("Ask the planner for a smaller first version (free), then add the rest as changes",
                      detail["message"])
        self.assertNotIn("or pick", detail["message"])               # RPForge 2.0 was tried: nothing writes more
        self.assertEqual((detail["cut_off_tier"], detail["cut_off_generation_id"]), ("pro", cut.id))
        self.assertEqual(self.counts(), first)                        # no hold, no row, no admission
        self.assertEqual(len(fake_cut_off.calls), 1)

        # 3. A new chat, the spec reworded, Plan off, RPForge 2.0 again — with
        #    "Build anyway", which never passes this check.
        cid2 = self.create()["id"]
        reworded = spec(140, word="stage", head="Tournament manager. It needs")
        r = self.run_with(self.streams(generate=fake_cut_off),
                          lambda: self.send_to(cid2, action="build", text=reworded, model="pro",
                                               expected_credits=8, confirm_large=True))
        detail = self.assert_cut_off_before(r)
        self.assertIn("on RPForge 2.0:", detail["message"])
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


# ── 1. A cut-off is remembered ───────────────────────────────────────────────

class RepeatRuleTest(CutOffBase):
    def build(self, text, tier="pro", cid=None, generate=None, **extra):
        price = TIERS[tier]["credits"]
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

    def test_a_tier_that_writes_more_than_the_cut_off_one_may_try(self):
        # Standard cut it off; Advanced writes twice as much.
        add_cut_off(self.db, self.user_id, spec(40), tier="standard")
        self.assert_cut_off_before(self.build(spec(40), tier="standard"))
        ev = self.events(self.build(spec(40), tier="advanced"))
        self.assertEqual(ev[-1]["type"], "done")
        # Nothing larger was cut off: the advice named the larger tier.
        add_cut_off(self.db, self.user_id, spec(40), tier="advanced", ago=timedelta(minutes=1))
        detail = self.assert_cut_off_before(self.build(spec(40), tier="advanced"))
        self.assertIn("or pick RPForge 2.0, which writes more", detail["message"])
        self.assertEqual(detail["bigger_tier"], "pro")

    def test_build_anyway_never_passes_it(self):
        add_cut_off(self.db, self.user_id, spec(100))
        self.assert_cut_off_before(self.build(spec(100), confirm_large=True))
        self.assertEqual(fake_build_kw.calls, [])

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
            self.assert_cut_off_before(self.build(spec(100)))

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
        self.assertIn("A request this size was cut off 12 minutes ago on Standard:", detail["message"])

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
        # Nor does a cut-off take their "Build anyway" away (Advanced fits this one),
        # nor does theirs close any tier.
        ev = self.events(self.build(tc._many(60), tier="standard", confirm_large=True))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertNotIn("anyway", tc.fake_edit_ok.calls[-1])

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
        # The way out the refusal offers. A plan's lines count several times
        # the things of the words it was written from (a two-item shop's plan
        # counted 87), so it is not measured against cut-off words.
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

    def cut(self, text, tier="pro", words=None, minutes=12):
        return build_size.CutOff(1, datetime.utcnow() - timedelta(minutes=minutes), tier, text,
                                 build_size.requirement_units(text), words)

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

    def test_a_build_anyway_cut_off_closes_every_tier(self):
        new = build_size.build_request(spec(60), words=True)
        anyway = self.cut(spec(60), tier="standard")._replace(anyway=True)
        plain = self.cut(spec(60), tier="standard")
        for tier in ("standard", "advanced", "pro"):
            self.assertIs(build_size.repeated_cut_off(new, tier, [anyway]), anyway)
        self.assertIsNone(build_size.repeated_cut_off(new, "advanced", [plain]))
        # What a refusal may offer: nothing while a Build-anyway cut-off of it is in the window.
        self.assertIsNone(build_size.larger_to_offer(new, [anyway], [anyway]))
        self.assertEqual(build_size.larger_to_offer(new, [plain], [plain]), "advanced")
        self.assertEqual(build_size.larger_to_offer(new, [anyway], []), "advanced")   # an old one offers again
        self.assertIsNone(build_size.larger_to_offer(new, [], []))

    def test_the_tier_and_the_largest_one_tried(self):
        new = build_size.build_request(spec(100), words=False)
        cuts = [self.cut(spec(100), tier="standard", minutes=1), self.cut(spec(100), tier="advanced", minutes=5),
                self.cut(spec(500, word="z"), tier="pro", minutes=9)]   # 100 is not 60 % of 500
        self.assertIs(build_size.repeated_cut_off(new, "standard", cuts), cuts[0])   # the newest it repeats
        self.assertIs(build_size.repeated_cut_off(new, "advanced", cuts), cuts[1])
        self.assertIsNone(build_size.repeated_cut_off(new, "pro", cuts))  # RPForge 2.0 writes more than both
        self.assertEqual(build_size.largest_tried(new, cuts), "advanced")
        self.assertIsNone(build_size.largest_tried(new, []))


# ── 2 and 3. "Build anyway" ──────────────────────────────────────────────────

class BuildAnywayTest(CutOffBase):
    def build(self, text, tier="standard", **extra):
        price = TIERS[tier]["credits"]
        return self.run_with(self.streams(generate=fake_build_kw),
                             lambda: self.send(action="build", text=text, model=tier, expected_credits=price,
                                               **extra))

    def too_large(self, r):
        self.assertEqual(r.status_code, 409, r.text)
        detail = r.json()["detail"]
        self.assertEqual(detail["error"], "too_large_to_build")
        return detail

    def test_it_stays_while_a_larger_tier_fits(self):
        detail = self.too_large(self.build(tc._many(60)))
        self.assertTrue(detail["can_confirm"])
        self.assertNotIn("Build anyway is off", detail["message"])
        ev = self.events(self.build(tc._many(60), confirm_large=True))
        self.assertEqual(ev[-1]["type"], "done")
        gen = self.db.query(Generation).one()
        self.assertTrue(json.loads(gen.input_params)["confirm_large"])   # on record

    def test_a_build_that_fits_records_no_confirm_large(self):
        self.events(self.build("A /carry command for carrying a nearby player"))
        params = json.loads(self.db.query(Generation).one().input_params)
        self.assertNotIn("confirm_large", params)
        self.assertEqual(params["gate"], "plan_off")

    def test_it_is_off_for_a_day_after_any_cut_off(self):
        add_cut_off(self.db, self.user_id, spec(150), tier="pro")   # 60 things is not a repeat of 150
        before = self.counts()
        detail = self.too_large(self.build(tc._many(60)))
        self.assertFalse(detail["can_confirm"])
        self.assertEqual(detail["bigger_tier"], "advanced")           # a larger tier is still named
        self.assertIn("A build of yours was cut off in the last 24 hours, so Build anyway is off for now. "
                      "Nothing was charged.", detail["message"])
        self.too_large(self.build(tc._many(60), confirm_large=True))  # ignored
        self.assertEqual(self.counts(), before)
        self.assertEqual(fake_build_kw.calls, [])
        with mock.patch.dict(os.environ, {"CUT_OFF_HOURS": "1"}):  # the cut-off is 12 minutes old
            self.assertFalse(self.too_large(self.build(tc._many(60)))["can_confirm"])
        self.db.query(Generation).delete()
        self.db.commit()
        add_cut_off(self.db, self.user_id, spec(150), ago=timedelta(hours=25))
        self.assertTrue(self.too_large(self.build(tc._many(60)))["can_confirm"])

    def test_never_on_the_largest_tier(self):
        detail = self.too_large(self.build(tc._many(250), tier="pro"))
        self.assertEqual((detail["bigger_tier"], detail["can_confirm"]), (None, False))
        self.too_large(self.build(tc._many(250), tier="pro", confirm_large=True))
        self.assertEqual(fake_build_kw.calls, [])

    def test_never_when_no_tier_fits(self):
        detail = self.too_large(self.build(tc._many(250)))
        self.assertEqual((detail["bigger_tier"], detail["can_confirm"]), (None, False))
        self.too_large(self.build(tc._many(250), confirm_large=True))
        self.assertEqual(fake_build_kw.calls, [])

    def test_the_planners_plan_too(self):
        # A plan card's Generate measured by its idea (main._plan_words).
        chat_store.add_message(self.db, self.cid, "user", "text", tc._many(250))
        chat_store.add_message(self.db, self.cid, "assistant", "plan", "Framework: QBCore. A big HUD.")
        r = self.run_with(self.streams(generate=fake_build_kw),
                          lambda: self.send(action="build", model="pro", expected_credits=8, confirm_large=True))
        self.assertFalse(self.too_large(r)["can_confirm"])
        self.assertEqual(fake_build_kw.calls, [])


class BuildAnywayAgainTest(CutOffBase):
    """"Build anyway" pressed, the build cut off, and then pressed again and
    again: one model run, then refusals before any hold for CUT_OFF_HOURS —
    on every tier, a larger one included: the size warning said it could not
    be written (the owner's rule, 2026-11-21: "if it says it can't, it can't
    be generated"). After a cut-off that was not sent with "Build anyway", a
    larger tier may still try once (RepeatRuleTest)."""

    def send_new(self, text, tier, **extra):
        cid = self.create()["id"]
        return self.run_with(self.streams(generate=fake_cut_off),
                             lambda: self.send_to(cid, action="build", text=text, model=tier,
                                                  expected_credits=TIERS[tier]["credits"], **extra))

    def test_one_run_per_tier_then_refused_before_any_hold(self):
        big = tc._many(60)                                   # too big for Standard, fits Advanced
        ev = self.events(self.send_new(big, "standard", confirm_large=True))
        self.assertEqual((ev[-1]["type"], ev[-1]["category"]), ("error", "truncated"))
        self.assertTrue(json.loads(self.db.query(Generation).one().input_params)["confirm_large"])
        self.assertTrue(fake_cut_off.calls[0]["anyway"])             # main told the stream
        # What the cut-off says: no tier to try, no model builds it now.
        self.assertIn("It was sent past the size warning with Build anyway, so no model builds it for 24 hours.",
                      ev[-1]["message"])
        self.assertNotIn("or pick", ev[-1]["message"])
        after_first = self.counts()
        # Pressed again — the same words, other words of the same size, or a
        # bare API call with confirm_large: refused, nothing held, no model call.
        for text in (big, spec(50, word="lamp", head="A light show with")):
            for confirm in (True, False):
                with self.subTest(text=text[:20], confirm=confirm):
                    r = self.send_new(text, "standard", confirm_large=confirm)
                    self.assert_cut_off_before(r)
        # Nor on a tier that writes more, though the size estimate fits it there.
        for tier in ("advanced", "pro"):
            for confirm in (True, False):
                with self.subTest(tier=tier, confirm=confirm):
                    detail = self.assert_cut_off_before(self.send_new(big, tier, confirm_large=confirm))
                    self.assertIn("was sent with Build anyway and cut off", detail["message"])
                    self.assertIn("so no model builds it until 24 hours have passed", detail["message"])
                    self.assertNotIn("or pick", detail["message"])
                    self.assertTrue(detail["build_anyway"])
                    self.assertIsNone(detail["bigger_tier"])
        self.assertEqual(self.counts(), after_first)
        self.assertEqual(len(fake_cut_off.calls), 1)           # one model run in all
        self.assertEqual(self.reload_user().credits, 40)       # none of it charged
        self.assertEqual(self.db.query(AbuseStrike).count(), 0)

    def test_the_planners_smaller_version_still_builds(self):
        # The way out the refusal names: a revised plan, the user's choice.
        add_cut_off(self.db, self.user_id, tc._many(60), tier="standard", gate="plan_off", anyway=True,
                    conversation_id=self.cid)
        chat_store.add_message(self.db, self.cid, "user", "text", tc._many(60))
        chat_store.add_message(self.db, self.cid, "user", "plan", tc._many(60))
        chat_store.add_message(self.db, self.cid, "user", "text", "Plan a smaller first version of this: only the "
                               "core. List what is left for later changes.")
        chat_store.add_message(self.db, self.cid, "assistant", "plan", spec(30, word="core part"))
        r = self.run_with(self.streams(generate=fake_build_kw),
                          lambda: self.send(action="build", model="advanced", expected_credits=4))
        self.assertEqual(self.events(r)[-1]["type"], "done")

    def test_after_24_hours_it_may_be_tried_again(self):
        add_cut_off(self.db, self.user_id, tc._many(60), tier="standard", anyway=True, ago=timedelta(hours=25))
        ev = self.events(self.send_new(tc._many(60), "advanced"))
        self.assertEqual(ev[-1]["type"], "error")             # it ran (and the fake cut it off)
        self.assertEqual(len(fake_cut_off.calls), 1)


# ── 4. What a cut-off build says ─────────────────────────────────────────────

class TooBigToWriteTest(unittest.TestCase):
    def test_a_larger_tier_is_named_when_nothing_larger_was_tried(self):
        for tried in (None, "standard"):
            self.assertIn("or pick Advanced, which writes more", ai_generator.too_big_to_write(STANDARD, tried_tier=tried))
        self.assertIn("or pick RPForge 2.0, which writes more",
                      ai_generator.too_big_to_write(ADVANCED, tried_tier="standard"))
        # The larger tier past every one tried: Advanced was cut off too.
        self.assertIn("or pick RPForge 2.0, which writes more",
                      ai_generator.too_big_to_write(STANDARD, tried_tier="advanced"))

    def test_no_larger_tier_once_the_largest_cut_it_off(self):
        text = ai_generator.too_big_to_write(STANDARD, tried_tier="pro")
        self.assertNotIn("or pick", text)
        self.assertIn("No model writes this in one generation: a request this size was cut off on RPForge 2.0 "
                      "too, and it writes the most.", text)
        self.assertIn("Describe a smaller first version, then add the rest as changes", text)

    def test_sent_with_build_anyway_it_offers_no_tier(self):
        for model in (STANDARD, ADVANCED):
            text = ai_generator.too_big_to_write(model, anyway=True)
            self.assertNotIn("or pick", text)
            self.assertIn("It was sent past the size warning with Build anyway, so no model builds it for 24 hours. "
                          "Describe a smaller first version, then add the rest as changes", text)
        with mock.patch.dict(os.environ, {"CUT_OFF_HOURS": "1"}):
            self.assertIn("no model builds it for 1 hour.", ai_generator.too_big_to_write(STANDARD, anyway=True))
        update = ai_generator.too_big_to_write(STANDARD, update=True, anyway=True)
        self.assertTrue(update.endswith("Ask for a smaller change"), update)
        message = main._failure(ai_generator.UnusableOutputError(update, category="truncated"))
        self.assertNotIn("..", message)

    def test_rpforge_2_says_no_model_writes_it(self):
        build = ai_generator.too_big_to_write(PRO)
        self.assertNotIn("or pick", build)
        self.assertIn("this script is too big to write in one go", build)
        self.assertIn("No model writes this in one generation: RPForge 2.0 writes the most.", build)
        self.assertTrue(build.endswith("Describe a smaller first version, then add the rest as changes"), build)
        update = ai_generator.too_big_to_write(PRO, update=True)
        self.assertIn("an update writes every file anew", update)
        self.assertIn("No model writes this in one generation", update)
        self.assertTrue(update.endswith("Ask for a smaller change"), update)
        # The user-facing sentence: one period between each.
        message = main._failure(ai_generator.UnusableOutputError(build, category="truncated"))
        self.assertNotIn("..", message)
        self.assertTrue(message.endswith("then add the rest as changes."), message)


class TriedTierTest(CutOffBase):
    """A spec RPForge 2.0 cut off more than CUT_OFF_HOURS ago may be built on
    Standard again; when Standard cuts it off too, the advice is not to try
    Advanced."""

    def setUp(self):
        super().setUp()
        add_cut_off(self.db, self.user_id, spec(150), tier="pro", ago=timedelta(hours=30))
        chat_store.add_message(self.db, self.cid, "user", "text", "A tournament system for my server")
        chat_store.add_message(self.db, self.cid, "assistant", "plan", spec(150))

    def test_main_passes_the_largest_tier_tried(self):
        ev = self.run_with(self.streams(generate=fake_build_kw),
                           lambda: self.events(self.send(action="build", model="standard", expected_credits=1)))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertEqual(fake_build_kw.calls[0]["tried_tier"], "pro")

    def test_nothing_is_passed_when_nothing_larger_was_tried(self):
        ev = self.run_with(self.streams(generate=fake_build_kw),
                           lambda: self.events(self.send(action="build", model="pro", expected_credits=8)))
        self.assertEqual(ev[-1]["type"], "done")
        self.assertNotIn("tried_tier", fake_build_kw.calls[0])

    def test_a_build_anyway_run_says_no_model_builds_it(self):
        async def cut_off_stream(messages, model=None, **kwargs):
            yield "final", {"raw": "", "truncated": True, "usage": {"output_tokens": 32768}}

        cid = self.create()["id"]
        with mock.patch.object(ai_generator, "_claude_stream", cut_off_stream):
            ev = self.events(self.send_to(cid, action="build", text=tc._many(60), model="standard",
                                          expected_credits=1, confirm_large=True))
        self.assertEqual((ev[-1]["type"], ev[-1]["category"]), ("error", "truncated"))
        self.assertIn("so no model builds it for 24 hours", ev[-1]["message"])
        self.assertNotIn("or pick", ev[-1]["message"])

    def test_the_cut_off_message_names_no_larger_tier(self):
        async def cut_off_stream(messages, model=None, **kwargs):
            yield "final", {"raw": "", "truncated": True, "usage": {"output_tokens": 32768}}

        with mock.patch.object(ai_generator, "_claude_stream", cut_off_stream), \
             mock.patch.object(ai_generator, "_claude_complete", mock.AsyncMock()) as retry:
            ev = self.events(self.send(action="build", model="standard", expected_credits=1))
        retry.assert_not_awaited()
        self.assertEqual((ev[-1]["type"], ev[-1]["category"]), ("error", "truncated"))
        self.assertIn("cut off on RPForge 2.0 too", ev[-1]["message"])
        self.assertNotIn("or pick Advanced", ev[-1]["message"])
        self.assertEqual(self.reload_user().credits, 40)


class ErrorEventTest(CutOffBase):
    def test_a_failed_turn_says_its_category(self):
        # The page shows the advice above the composer for a cut-off (lib/sizeWarning.ts).
        ev = self.run_with(self.streams(generate=fake_cut_off),
                           lambda: self.events(self.send(action="build", text="A small shop", model="standard",
                                                         expected_credits=1)))
        self.assertEqual(ev[-1]["category"], "truncated")
        ev = self.run_with(self.streams(generate=fake_validation_fail),
                           lambda: self.events(self.send_to(self.create()["id"], action="build",
                                                            text="A /carry command for carrying a nearby player",
                                                            model="advanced", expected_credits=4)))
        self.assertEqual((ev[-1]["type"], ev[-1]["category"]), ("error", "validation"))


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

    def test_a_failed_build_says_it_was_sent_with_build_anyway(self):
        anyway = add_cut_off(self.db, self.user.id, spec(100), params={"confirm_large": True})
        plain = add_cut_off(self.db, self.user.id, spec(50))
        r = self.client.get("/admin/generations")
        self.assertEqual(r.status_code, 200, r.text)
        rows = {row["id"]: row for row in r.json()["items"]}
        self.assertTrue(rows[anyway.id]["confirm_large"])
        self.assertFalse(rows[plain.id]["confirm_large"])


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
        self.assertEqual([rows[g][9] for g in (g1, g2, g3, g4)], ["", "", f"#{g1}", f"#{g3}"])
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
