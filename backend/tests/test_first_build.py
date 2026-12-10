"""Tests for the guided first build (2026-12-10, first_build.py): the Plan
step asks a vague first idea a few questions before its free plan, a
detailed one is planned at once, accounts that bought credits may skip them
and others may not, and none of it ever charges a credit.

The question model and the planner are always faked — nothing here spends
money. Run directly:  python3 tests/test_first_build.py
"""
import asyncio
import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import admin_metrics  # noqa: E402
import ai_generator  # noqa: E402
import chat_store  # noqa: E402
import first_build  # noqa: E402
import main  # noqa: E402
import model_tiers  # noqa: E402
from admin_session import trust_admin_session  # noqa: E402
from auth import get_current_user  # noqa: E402
from models import (  # noqa: E402
    Base, ChatMessage, CreditHold, FeatureMark, Generation, GenerationFeedback, GuidedGate, Purchase, User, get_db,
    mark_feature,
)

SHORT = "Nay-dobriyat /tur tournament menu pvp"
DETAILED = ("A drug lab where players cook meth at a hidden lab with three stations, sell the product to NPC "
            "buyers around the city for cash, and the police get an alert when someone sells near them.")
UNSURE = ("a hud with a speedometer, fuel and health bars that looks modern and clean, with neon colours "
          "and smooth animations, for my roleplay server")

MODEL_ANSWER = {
    "needs_clarification": True,
    "language": "Bulgarian (Latin letters)",
    "intro": "Nyakolko barzi vaprosa, za da e planat tochen.",
    "framework_question": "Kakav framework polzva sarvarat ti?",
    "does_question": "Kakvo tryabva da pravi, s edno izrechenie?",
    "does_options": ["/tur otvarya menyu za 1v1 turnir", "Igrachite se zapisvat za PvP turnir s nagradi"],
    "ui_question": "Kakav interfeys?",
    "ui_none": "Bez interfeys",
    "ui_nui": "NUI menyu",
    "topic_question": "1v1 ili otbori?",
    "topic_options": ["1v1", "Otbori 2v2", "Otbori 5v5"],
    "submit": "Napravi plana",
    "skip": "Planiray bez otgovori",
    "free_text": "Ili napishi svoy otgovor",
}


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def parse_sse(text):
    return [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]


class FakeQuestions:
    """main.write_questions, faked: what the question model answered."""

    def __init__(self, answer=None, error=None, usage=None):
        self.answer, self.error = answer, error
        self.usage = usage or {"input_tokens": 900, "output_tokens": 260}
        self.calls = []

    async def __call__(self, idea, framework):
        self.calls.append({"idea": idea, "framework": framework})
        if self.error is not None:
            raise self.error
        # What a real call leaves on the run's Spend (ai_generator._track_call).
        resp = type("Resp", (), {"stop_reason": "end_turn", "usage": type("U", (), self.usage)(), "content": []})()
        ai_generator._track_call(resp=resp)
        return self.answer, self.usage


class FakePlan:
    """main.stream_expand_script_prompt, faked."""

    def __init__(self):
        self.calls = []

    def __call__(self, idea, framework, previous_plan=None, revision=None, classify_from=None, **kw):
        self.calls.append({"idea": idea, "framework": framework, "revision": revision})

        async def events():
            yield "chunk", "PLAN "
            yield "done", {"prompt": f"PLAN for {revision or idea}", "model": "claude-sonnet-4-6",
                           "usage": {"output_tokens": 50}}
        return events()


# ── The heuristic, the questions and the answers (pure) ─────────────────────

class DecideTest(unittest.TestCase):
    def test_a_short_idea_is_asked(self):
        self.assertEqual(first_build.decide(SHORT), first_build.ASK)
        self.assertEqual(first_build.decide("police job"), first_build.ASK)
        self.assertEqual(first_build.decide("искам скрипт за турнир с менюта"), first_build.ASK)

    def test_a_detailed_idea_is_planned(self):
        self.assertGreaterEqual(first_build.word_count(DETAILED), first_build.SHORT_WORDS)
        self.assertEqual(first_build.decide(DETAILED), first_build.PLAN)

    def test_a_long_idea_is_planned_whatever_it_says(self):
        self.assertEqual(first_build.decide("neon " * first_build.DETAILED_WORDS), first_build.PLAN)

    def test_twenty_words_without_what_or_who_go_to_the_model(self):
        self.assertGreaterEqual(first_build.word_count(UNSURE), first_build.SHORT_WORDS)
        self.assertEqual(first_build.decide(UNSURE), first_build.UNSURE)

    def test_a_command_counts_as_who_uses_it(self):
        idea = ("ESX /givecar command that gives a vehicle by its model name to a player id and saves it in "
                "owned_vehicles so it shows up in the garage")
        self.assertEqual(first_build.decide(idea), first_build.PLAN)


class QuestionSetTest(unittest.TestCase):
    def test_four_questions_in_the_users_language(self):
        q = first_build.question_set(SHORT, "ESX", MODEL_ANSWER)
        self.assertEqual([x["id"] for x in q["questions"]], ["framework", "does", "ui", "topic"])
        self.assertEqual(q["idea"], SHORT)
        self.assertEqual(q["submit"], "Napravi plana")
        self.assertEqual(q["skip"], "Planiray bez otgovori")
        self.assertFalse(q["fallback"])
        framework, does, ui, topic = q["questions"]
        self.assertEqual([o["value"] for o in framework["options"]], ["QBCore", "ESX", "Qbox", "Standalone"])
        self.assertEqual(framework["answer"], "ESX")       # the user's last pick
        self.assertFalse(framework["free_text"])
        self.assertEqual(len(does["options"]), 2)
        self.assertEqual([o["value"] for o in ui["options"]], ["none", "nui", "ox_lib", "qb-menu"])
        self.assertEqual(ui["options"][0]["label"], "Bez interfeys")
        self.assertEqual(topic["label"], "1v1 ili otbori?")
        self.assertEqual([o["label"] for o in topic["options"]], ["1v1", "Otbori 2v2", "Otbori 5v5"])

    def test_the_framework_the_idea_names_is_prefilled(self):
        q = first_build.question_set("qbox drug lab with ox_lib menus", "ESX", MODEL_ANSWER)
        self.assertEqual(q["questions"][0]["answer"], "Qbox")
        self.assertEqual(q["questions"][2]["answer"], "ox_lib")

    def test_what_the_model_writes_is_bounded(self):
        answer = {**MODEL_ANSWER, "intro": "x" * 5000, "topic_options": [f"o{i}" for i in range(9)],
                  "does_options": ["same", "SAME", "other"]}
        q = first_build.question_set(SHORT, "QBCore", answer)
        self.assertLessEqual(len(q["intro"]), first_build.MAX_LABEL_CHARS)
        self.assertEqual(len(q["questions"][3]["options"]), first_build.MAX_OPTIONS)
        self.assertEqual([o["label"] for o in q["questions"][1]["options"]], ["same", "other"])

    def test_no_answer_gives_the_fixed_questions(self):
        q = first_build.question_set(SHORT, "QBCore", None)
        self.assertTrue(q["fallback"])
        self.assertEqual(q["submit"], "Make the plan")
        self.assertEqual(q["skip"], "Plan anyway")
        self.assertEqual(q["questions"][3]["label"], "Who uses it, and how do they start it?")
        bg = first_build.question_set("искам турнир", "QBCore", None)
        self.assertEqual(bg["submit"], "Направи плана")
        self.assertEqual(bg["questions"][1]["label"], "Какво трябва да прави, с едно изречение?")

    def test_a_topic_without_options_falls_back(self):
        q = first_build.question_set(SHORT, "QBCore", {**MODEL_ANSWER, "topic_options": []})
        self.assertEqual(q["questions"][3]["label"], first_build.FALLBACK["en"]["topic_question"])

    def test_the_answer_is_read_out_of_surrounding_text(self):
        self.assertEqual(first_build.parse_answer('Sure:\n{"a": 1}\n'), {"a": 1})
        self.assertIsNone(first_build.parse_answer("no json here"))
        self.assertIsNone(first_build.parse_answer("{not json}"))


class MergeTest(unittest.TestCase):
    def setUp(self):
        self.q = first_build.question_set(SHORT, "QBCore", MODEL_ANSWER)

    def test_answers_are_lines_under_the_idea(self):
        text, framework = first_build.merge(self.q, {"framework": "esx", "does": "Players join a 1v1 bracket",
                                                    "ui": "ox_lib", "topic": "1v1"})
        self.assertEqual(framework, "ESX")
        self.assertEqual(text, SHORT + "\n\nFramework: ESX\nWhat it does: Players join a 1v1 bracket\n"
                               "UI: " + first_build.UI_LINES["ox_lib"] + "\n1v1 ili otbori? 1v1")

    def test_own_words_for_the_ui_are_kept(self):
        text, _ = first_build.merge(self.q, {"does": "x", "ui": "a phone app"})
        self.assertIn("UI: a phone app", text)

    def test_what_it_does_is_required(self):
        with self.assertRaises(first_build.AnswerError):
            first_build.merge(self.q, {"framework": "QBCore", "ui": "none"})

    def test_an_unknown_framework_is_refused(self):
        with self.assertRaises(first_build.AnswerError):
            first_build.merge(self.q, {"framework": "vRP", "does": "x"})

    def test_the_planner_reads_the_ui_answers(self):
        from script_preprocess import latest_nui_need
        for value, nui in (("none", False), ("nui", True), ("ox_lib", False), ("qb-menu", False)):
            text, _ = first_build.merge(self.q, {"does": "players join a tournament", "ui": value})
            self.assertEqual(latest_nui_need([text]), nui, value)


class CostTest(unittest.TestCase):
    def test_one_question_step_stays_under_a_cent(self):
        # The longest idea the composer sends, one token a character (an upper
        # bound for any language), and the whole output budget, at list prices.
        longest = "й" * main.abuse_config.CAP_MESSAGE_CHARS.ceiling
        prompt = first_build.SYSTEM_PROMPT + first_build.user_message(longest, "Standalone")
        usage = {"input_tokens": len(prompt), "output_tokens": model_tiers.QUESTIONS_MAX_TOKENS}
        usd = model_tiers.usage_cost_usd(model_tiers.QUESTIONS_MODEL, usage)
        self.assertGreater(usd, 0)
        self.assertLessEqual(usd * admin_metrics.USD_TO_EUR, model_tiers.QUESTIONS_COST_CAP_EUR)

    def test_the_question_model_is_the_cheapest_priced(self):
        cheapest = min(model_tiers.PRICING, key=lambda m: model_tiers.PRICING[m]["output"])
        self.assertEqual(model_tiers.QUESTIONS_MODEL, cheapest)
        self.assertFalse(model_tiers.model_supports_temperature(model_tiers.QUESTIONS_MODEL))


class _FakeStream:
    def __init__(self, text, stop_reason="end_turn", error=None):
        self.text, self.stop, self.error = text, stop_reason, error

    async def __aenter__(self):
        if self.error is not None:
            raise self.error
        return self

    async def __aexit__(self, *a):
        return False

    async def get_final_message(self):
        block = type("B", (), {"type": "text", "text": self.text})()
        usage = type("U", (), {"input_tokens": 800, "output_tokens": 250, "cache_read_input_tokens": 0,
                               "cache_creation_input_tokens": 0})()
        return type("M", (), {"content": [block], "stop_reason": self.stop, "usage": usage,
                              "stop_details": None})()


class _FakeClient:
    def __init__(self, *streams):
        self.streams, self.calls = list(streams), []
        self.messages = self

    def stream(self, **kwargs):
        self.calls.append(kwargs)
        return self.streams.pop(0)


class _Refused(Exception):
    status_code = 400


class WriteQuestionsTest(unittest.TestCase):
    def setUp(self):
        ai_generator._questions_schema_refused = False
        self.addCleanup(setattr, ai_generator, "_questions_schema_refused", False)

    def run_with(self, client):
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
            return asyncio.run(ai_generator.write_questions(SHORT, "QBCore"))

    def test_the_cheapest_model_short_and_without_thinking(self):
        client = _FakeClient(_FakeStream(json.dumps(MODEL_ANSWER)))
        answer, usage = self.run_with(client)
        self.assertEqual(answer["topic_question"], "1v1 ili otbori?")
        self.assertEqual(usage["output_tokens"], 250)
        sent = client.calls[0]
        self.assertEqual(sent["model"], "claude-haiku-5-5")
        self.assertEqual(sent["max_tokens"], model_tiers.QUESTIONS_MAX_TOKENS)
        self.assertEqual(sent["thinking"], {"type": "disabled"})
        self.assertEqual(sent["output_config"]["effort"], "low")
        self.assertEqual(sent["output_config"]["format"]["type"], "json_schema")
        self.assertNotIn("temperature", sent)
        self.assertIn(SHORT, sent["messages"][0]["content"])

    def test_a_refused_schema_is_sent_again_without_it(self):
        client = _FakeClient(_FakeStream("", error=_Refused("schema")), _FakeStream(json.dumps(MODEL_ANSWER)))
        answer, _ = self.run_with(client)
        self.assertEqual(answer["submit"], "Napravi plana")
        self.assertNotIn("format", client.calls[1]["output_config"])

    def test_a_refusal_raises(self):
        with self.assertRaises(ai_generator.UnusableOutputError):
            self.run_with(_FakeClient(_FakeStream("", stop_reason="refusal")))


# ── The Plan step (the endpoint) ─────────────────────────────────────────────

class GuidedChatBase(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        user = User(email="first@test.io", password_hash="x", credits=1, generations_used=0, email_verified=True)
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id

        def override_db():
            try:
                yield self.db
            finally:
                self.db.close()

        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, self.user_id)
        self.addCleanup(main.app.dependency_overrides.pop, get_db, None)
        self.addCleanup(main.app.dependency_overrides.pop, get_current_user, None)
        self.client = TestClient(main.app)
        from rate_limit import api_limiter, generate_ip_limiter, generate_user_limiter
        for limiter in (api_limiter, generate_user_limiter, generate_ip_limiter):
            limiter.reset()
        self.plan = FakePlan()
        self.questions = FakeQuestions(MODEL_ANSWER)
        for name, fake in (("stream_expand_script_prompt", self.plan), ("write_questions", self.questions)):
            patcher = mock.patch.object(main, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        r = self.client.post("/chat/conversations", json={"framework": "ESX"})
        self.assertEqual(r.status_code, 200, r.text)
        self.cid = r.json()["id"]

    def send(self, **body):
        body.setdefault("action", "plan")
        body.setdefault("framework", "ESX")
        return self.client.post(f"/chat/conversations/{self.cid}/message", json=body)

    def events(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        return parse_sse(r.text)

    def thread(self):
        return chat_store.messages_for(self.db, self.cid)

    def pay(self):
        self.db.add(Purchase(id="p1", user_id=self.user_id, pack="starter", credits_purchased=10, amount=499,
                             currency="eur", payment_status="paid"))
        self.db.commit()

    def status(self):
        r = self.client.get("/chat/plan-status")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def ask(self, text=SHORT):
        ev = self.events(self.send(text=text))
        self.assertEqual(ev[-1]["type"], "done", ev)
        return ev[-1]["chat_message"]


class QuestionsTest(GuidedChatBase):
    def test_a_short_prompt_gets_questions_not_a_plan(self):
        before = self.status()
        msg = self.ask()
        self.assertEqual(msg["kind"], "questions")
        self.assertEqual(msg["content"], SHORT)
        q = msg["questions"]
        self.assertEqual([x["id"] for x in q["questions"]], ["framework", "does", "ui", "topic"])
        self.assertEqual(q["questions"][0]["answer"], "ESX")
        self.assertEqual(self.plan.calls, [])
        self.assertEqual(self.questions.calls, [{"idea": SHORT, "framework": "ESX"}])
        # The question step is a 0-credit chat_plan row on the question model…
        step = self.db.query(Generation).one()
        self.assertEqual((step.type, step.model, step.credits_charged), ("chat_plan", "claude-haiku-5-5", 0))
        self.assertEqual(json.loads(step.token_usage)["output_tokens"], 260)
        self.assertEqual(json.loads(step.input_params)["step"], "questions")
        # …that never uses up a free plan, and charges nothing.
        self.assertEqual(self.status()["left"], before["left"])
        self.assertEqual(self.db.get(User, self.user_id).credits, 1)
        self.assertEqual(self.db.query(CreditHold).count(), 0)
        gate = self.db.query(GuidedGate).one()
        self.assertEqual((gate.trigger, gate.words, gate.outcome, gate.first_build), ("short", 5, None, True))
        self.assertEqual(gate.language, "Bulgarian (Latin letters)")
        # The thread keeps them for a reload.
        r = self.client.get(f"/chat/conversations/{self.cid}")
        kinds = [m["kind"] for m in r.json()["messages"]]
        self.assertEqual(kinds, ["text", "questions"])

    def test_a_detailed_prompt_is_planned_directly(self):
        ev = self.events(self.send(text=DETAILED))
        self.assertEqual(ev[-1]["chat_message"]["kind"], "plan")
        self.assertEqual(self.questions.calls, [])
        self.assertEqual(self.plan.calls[0]["idea"], DETAILED)
        self.assertEqual(self.db.query(GuidedGate).count(), 0)

    def test_an_unsure_prompt_is_judged_by_the_model(self):
        self.questions.answer = {**MODEL_ANSWER, "needs_clarification": False}
        ev = self.events(self.send(text=UNSURE))
        self.assertEqual(ev[-1]["chat_message"]["kind"], "plan")
        self.assertEqual(len(self.questions.calls), 1)
        self.assertEqual(self.plan.calls[0]["idea"], UNSURE)
        self.assertEqual(self.db.query(GuidedGate).count(), 0)
        rows = self.db.query(Generation).order_by(Generation.id).all()
        self.assertEqual([r.model for r in rows], ["claude-haiku-5-5", "claude-sonnet-4-6"])

    def test_an_unsure_prompt_the_model_finds_vague_gets_questions(self):
        msg = self.ask(UNSURE)
        self.assertEqual(msg["kind"], "questions")
        self.assertEqual(self.db.query(GuidedGate).one().trigger, "model")

    def test_a_failed_question_model_still_asks_a_short_prompt(self):
        self.questions.error = RuntimeError("overloaded")
        msg = self.ask()
        self.assertTrue(msg["questions"]["fallback"])
        self.assertEqual(msg["questions"]["submit"], "Make the plan")
        self.assertTrue(self.db.query(GuidedGate).one().fallback)

    def test_a_failed_question_model_plans_an_unsure_prompt(self):
        self.questions.error = RuntimeError("overloaded")
        ev = self.events(self.send(text=UNSURE))
        self.assertEqual(ev[-1]["chat_message"]["kind"], "plan")

    def test_a_cyrillic_prompt_falls_back_to_bulgarian(self):
        self.questions.error = RuntimeError("overloaded")
        msg = self.ask("искам турнир pvp")
        self.assertEqual(msg["questions"]["submit"], "Направи плана")

    def test_a_revision_is_never_asked(self):
        self.events(self.send(text=DETAILED))
        ev = self.events(self.send(text="add teams"))
        self.assertEqual(ev[-1]["chat_message"]["kind"], "plan")
        self.assertEqual(self.questions.calls, [])

    def test_a_thread_is_asked_once(self):
        self.ask()
        self.events(self.send(answers={"does": "players fight 1v1"}))
        # The plan failed, say, and the user starts over in the same thread.
        self.db.query(ChatMessage).filter(ChatMessage.kind == "plan").delete()
        self.db.commit()
        ev = self.events(self.send(text="tournament again"))
        self.assertEqual(ev[-1]["chat_message"]["kind"], "plan")
        self.assertEqual(len(self.questions.calls), 1)


class AnswersTest(GuidedChatBase):
    def test_answers_are_merged_into_the_plan(self):
        self.ask()
        ev = self.events(self.send(framework="QBCore", answers={
            "framework": "Qbox", "does": "Players sign up with /tur for a 1v1 PvP bracket",
            "ui": "nui", "topic": "1v1"}))
        self.assertEqual(ev[-1]["chat_message"]["kind"], "plan")
        call = self.plan.calls[0]
        self.assertEqual(call["framework"], "Qbox")
        self.assertTrue(call["idea"].startswith(SHORT + "\n\nFramework: Qbox\n"))
        self.assertIn("What it does: Players sign up with /tur for a 1v1 PvP bracket", call["idea"])
        self.assertIn("UI: an NUI menu", call["idea"])
        self.assertEqual(self.db.get(main.Conversation, self.cid).framework, "Qbox")
        gate = self.db.query(GuidedGate).one()
        self.assertEqual(gate.outcome, "answered")
        self.assertIsNotNone(gate.answered_at)
        # The thread: the idea, the questions, the answers, the plan — and the
        # plan is revised from the answered idea later.
        thread = self.thread()
        self.assertEqual([(m.role, m.kind) for m in thread],
                         [("user", "text"), ("assistant", "questions"), ("user", "text"), ("assistant", "plan")])
        self.assertEqual(chat_store.plan_idea(thread), call["idea"])
        self.assertEqual(self.db.get(User, self.user_id).credits, 1)

    def test_what_it_does_is_required(self):
        self.ask()
        r = self.send(answers={"framework": "ESX"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"]["error"], "bad_answers")
        self.assertEqual(self.plan.calls, [])

    def test_answers_with_nothing_asked_are_refused(self):
        r = self.send(answers={"does": "x"})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"]["error"], "no_questions")

    def test_words_typed_in_the_composer_answer_them(self):
        self.ask()
        self.events(self.send(text="1v1 fights in the arena, winner gets $5000"))
        self.assertEqual(self.plan.calls[0]["idea"],
                         SHORT + "\n\nMore detail: 1v1 fights in the arena, winner gets $5000")
        self.assertEqual(self.db.query(GuidedGate).one().outcome, "composer")
        self.assertEqual(len(self.questions.calls), 1)


class SkipTest(GuidedChatBase):
    def test_an_account_that_bought_credits_can_plan_anyway(self):
        self.pay()
        self.assertTrue(self.status()["can_skip_questions"])
        self.ask()
        ev = self.events(self.send(skip_questions=True))
        self.assertEqual(ev[-1]["chat_message"]["kind"], "plan")
        self.assertEqual(self.plan.calls[0]["idea"], SHORT)
        self.assertEqual(self.db.query(GuidedGate).one().outcome, "skipped")

    def test_an_account_that_never_bought_credits_cannot(self):
        self.assertFalse(self.status()["can_skip_questions"])
        self.ask()
        r = self.send(skip_questions=True)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["detail"]["error"], "questions_required")
        self.assertEqual(self.plan.calls, [])
        self.assertIsNone(self.db.query(GuidedGate).one().outcome)
        self.assertEqual([m.kind for m in self.thread()], ["text", "questions"])

    def test_a_trial_or_a_grant_is_not_a_purchase(self):
        user = self.db.get(User, self.user_id)
        user.trial_granted_at = datetime.utcnow()
        user.trial_credits = 5
        self.db.commit()
        self.assertFalse(self.status()["can_skip_questions"])


class PlanStatusTest(GuidedChatBase):
    def test_a_new_account_is_on_its_first_build_with_its_free_credit(self):
        s = self.status()
        self.assertEqual((s["first_build"], s["can_skip_questions"], s["free_credit"]), (True, False, True))

    def test_a_delivered_build_ends_the_first_build(self):
        self.db.add(Generation(user_id=self.user_id, type="script", input_params="{}",
                               output=json.dumps({"files": []}), credits_charged=1))
        self.db.commit()
        self.assertFalse(self.status()["first_build"])
        self.assertFalse(self.status()["free_credit"])

    def test_a_failed_build_or_a_conversion_does_not(self):
        self.db.add(Generation(user_id=self.user_id, type="script", input_params="{}", output=None,
                               credits_charged=0))
        self.db.add(Generation(user_id=self.user_id, type="convert", input_params="{}", output="{}",
                               credits_charged=1))
        self.db.commit()
        self.assertTrue(self.status()["first_build"])

    def test_no_credit_left_is_no_free_credit(self):
        self.db.get(User, self.user_id).credits = 0
        self.db.commit()
        self.assertFalse(self.status()["free_credit"])

    def test_a_buyer_has_no_free_credit_line(self):
        self.pay()
        s = self.status()
        self.assertEqual((s["first_build"], s["can_skip_questions"], s["free_credit"]), (True, True, False))


# ── Measuring it ─────────────────────────────────────────────────────────────

class StatsTest(unittest.TestCase):
    def test_down_rate_of_first_builds_against_the_others(self):
        now = datetime(2026, 12, 30)
        since = datetime(2026, 12, 10)
        builds = [
            (1, datetime(2026, 11, 20), "down"),   # first, before
            (2, datetime(2026, 11, 21), "up"),     # other, before
            (3, datetime(2026, 12, 12), "up"),     # first, since
            (4, datetime(2026, 12, 13), "down"),   # other, since
            (5, datetime(2026, 12, 14), None),     # first, since, not rated
            (6, datetime(2026, 12, 15), "up"),     # other, since
        ]
        out = first_build.first_build_stats(builds, {1, 3, 5}, now, since)
        by = {w["key"]: w for w in out["windows"]}
        self.assertEqual(by["before"]["first"], {"builds": 1, "rated": 1, "down": 1, "down_rate": 1.0})
        self.assertEqual(by["before"]["other"], {"builds": 1, "rated": 1, "down": 0, "down_rate": 0.0})
        self.assertEqual(by["since"]["first"], {"builds": 2, "rated": 1, "down": 0, "down_rate": 0.0})
        self.assertEqual(by["since"]["other"], {"builds": 2, "rated": 2, "down": 1, "down_rate": 0.5})
        self.assertEqual(by["last_30_days"]["first"]["builds"], 2)      # 3 and 5: 1 is older

    def test_no_mark_no_before_and_after(self):
        out = first_build.first_build_stats([], set(), datetime(2026, 12, 30), None)
        self.assertEqual([w["key"] for w in out["windows"]], ["last_30_days"])
        self.assertIsNone(out["windows"][0]["first"]["down_rate"])

    def test_the_funnel(self):
        out = first_build.gate_funnel([(1, "answered"), (2, "skipped"), (3, None), (4, "composer")],
                                      {1: "down", 4: ""})
        self.assertEqual(out, {"asked": 4, "answered": 1, "composer": 1, "skipped": 1, "open": 1,
                               "built": 2, "rated": 1, "down": 1})


class AdminSummaryTest(GuidedChatBase):
    def setUp(self):
        super().setUp()
        trust_admin_session(main)

    def test_the_overview_carries_the_first_build_stat(self):
        since = datetime.utcnow() - timedelta(days=5)
        self.db.merge(FeatureMark(name=first_build.FEATURE, started_at=since))
        other = User(email="b@test.io", password_hash="x", credits=0, generations_used=0, email_verified=True)
        admin = User(email="a@test.io", password_hash="x", credits=0, generations_used=0, email_verified=True,
                     is_admin=True)
        self.db.add_all([other, admin])
        self.db.commit()
        other_id, admin_id = other.id, admin.id

        def build(user_id, days_ago, rating=None):
            g = Generation(user_id=user_id, type="script", input_params="{}", output="{}", credits_charged=1,
                           created_at=datetime.utcnow() - timedelta(days=days_ago))
            self.db.add(g)
            self.db.commit()
            if rating:
                self.db.add(GenerationFeedback(user_id=user_id, generation_id=g.id, rating=rating))
                self.db.commit()
            return g

        build(other_id, 20, "down")          # other's first build, before the change
        build(other_id, 3, "up")             # other's second, since
        build(admin_id, 2, "down")           # an admin's: left out
        # This user: asked, answered, built, rated down.
        self.ask()
        self.events(self.send(answers={"does": "players fight 1v1"}))
        g = build(self.user_id, 0, "down")
        chat_store.add_message(self.db, self.cid, "assistant", "build", "", generation_id=g.id)

        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, admin_id)
        r = self.client.get("/admin/overview?days=30")
        self.assertEqual(r.status_code, 200, r.text)
        fb = r.json()["first_builds"]
        by = {w["key"]: w for w in fb["windows"]}
        self.assertEqual(by["before"]["first"]["down_rate"], 1.0)
        self.assertEqual(by["since"]["first"], {"builds": 1, "rated": 1, "down": 1, "down_rate": 1.0})
        self.assertEqual(by["since"]["other"], {"builds": 1, "rated": 1, "down": 0, "down_rate": 0.0})
        self.assertEqual(fb["questions"], {"asked": 1, "answered": 1, "composer": 0, "skipped": 0, "open": 0,
                                           "built": 1, "rated": 1, "down": 1})


class FeatureMarkTest(unittest.TestCase):
    def test_written_once(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        mark_feature(engine, "x")
        first = sessionmaker(bind=engine)().get(FeatureMark, "x").started_at
        mark_feature(engine, "x")
        self.assertEqual(sessionmaker(bind=engine)().get(FeatureMark, "x").started_at, first)


if __name__ == "__main__":
    unittest.main()
