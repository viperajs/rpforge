"""A refusal is sent once more, and every run says how it went (2026-11-30).

- A call of a build, an update, a build in parts or a conversion that the
  model refuses (stop_reason "refusal": build #219, an update of a QBCore
  heist on RPForge 2.0) is sent once more with ai_generator.REFUSAL_NOTE —
  what this service is: FiveM game scripts, fictional mechanics — as an
  operator message after the request. Refused again it fails as before:
  never delivered, never charged. The second attempt writes only what the
  build's cost cap still pays for, and every later call of the run carries
  the note. Fix my script, Design mode, the Handling Tuner and the planner
  are not retried.
- Every generation row keeps how its run went — stop_reason (every model
  call's, in order), output_tokens, attempts and last_stage — and Admin →
  Generations shows them. Until then a failed row could not say whether the
  model had been cut off, had refused, or had never been reached.

No model is called: every answer is a fake's.
"""
import asyncio
import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("JWT_SECRET", "failure-detail-tests-" + "x" * 40)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import admin_metrics  # noqa: E402
import ai_generator  # noqa: E402
import main  # noqa: E402
import model_tiers  # noqa: E402
from admin_session import trust_admin_session  # noqa: E402
from auth import get_current_user  # noqa: E402
from model_tiers import TIERS, usage_cost_usd  # noqa: E402
from models import Base, Generation, User, get_db  # noqa: E402
from stream_client import FakeMessageStream, leave, settle  # noqa: E402

STANDARD, ADVANCED, PRO = (TIERS[k]["model"] for k in ("standard", "advanced", "pro"))
RATE = admin_metrics.USD_TO_EUR
RESOURCE = "=== fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n\n" \
           "=== client.lua ===\nprint('hi')\n"
BROKEN = "=== fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n\n" \
         "=== client.lua ===\nlocal 5 = 1\n"
USAGE = {"input_tokens": 3000, "output_tokens": 900, "cache_read_input_tokens": 5000,
         "cache_creation_input_tokens": 0}
NOTE = {"role": "system", "content": ai_generator.REFUSAL_NOTE}


class Client:
    """The Anthropic client: answers each call with the next of `answers` —
    (text, stop_reason, usage[, refusal category]) — and keeps every request."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []
        outer = self

        def answer(kwargs):
            outer.requests.append(kwargs)
            text, stop, usage, *category = outer.answers.pop(0)
            return text, stop, usage, (category[0] if category else None)

        class Stream(FakeMessageStream):
            def __init__(self, text, stop, usage, category):
                super().__init__([text] if text else [], stop_reason=stop, usage=usage)
                self.category = category

            async def get_final_message(self):
                message = await super().get_final_message()
                message.stop_details = SimpleNamespace(category=self.category) if self.category else None
                return message

        class Messages:
            def stream(self, **kwargs):
                return Stream(*answer(kwargs))

            async def create(self, **kwargs):
                text, stop, usage, category = answer(kwargs)
                return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], stop_reason=stop,
                                       usage=SimpleNamespace(**usage),
                                       stop_details=SimpleNamespace(category=category) if category else None)

        self.messages = Messages()


def run(stream, client):
    """Every event of `stream()` against `client`; an UnusableOutputError is the last item."""
    async def collect():
        events = []
        try:
            async for event in stream():
                events.append(event)
        except ai_generator.UnusableOutputError as e:
            events.append(("refused", e))
        return events
    with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
        return asyncio.run(collect())


def build(model=STANDARD):
    return lambda: ai_generator.stream_generate_script("a bank heist with a hacking minigame", "QBCore", model=model)


# ── A refusal is sent once more ───────────────────────────────────────────────

class RefusalRetryTest(unittest.TestCase):
    def test_it_is_sent_once_more_with_what_this_service_is(self):
        client = Client(("", "refusal", USAGE, "cyber"), (RESOURCE, "end_turn", USAGE))
        events = run(build(), client)
        self.assertEqual(events[-1][0], "done")
        first, second = client.requests
        self.assertEqual(second["messages"], first["messages"] + [NOTE])
        # Everything else is the request that was refused: the cached prompt before it is still read.
        self.assertEqual({k: v for k, v in second.items() if k != "messages"},
                         {k: v for k, v in first.items() if k != "messages"})
        self.assertEqual(events[-1][1]["usage"]["output_tokens"], 2 * USAGE["output_tokens"])

    def test_the_note_says_what_the_service_is_and_asks_for_nothing_else(self):
        note = ai_generator.REFUSAL_NOTE
        for part in ("FiveM", "Grand Theft Auto V", "fictional mechanics", "game script code",
                     "If the request does ask for something that would cause harm outside the game, decline"):
            self.assertIn(part, note)
        for word in ("ignore", "jailbreak", "regardless", "no matter", "must comply", "safety"):
            self.assertNotIn(word, note.lower())

    def test_what_the_refused_call_streamed_is_discarded(self):
        """A refusal can come after some text: none of it is a draft."""
        client = Client(("=== fxmanifest.lua ===\nfx_version", "refusal", USAGE), (RESOURCE, "end_turn", USAGE))
        events = run(build(), client)
        kinds = [k for k, _ in events]
        self.assertEqual(kinds.count("restart"), 1)
        at = kinds.index("restart")
        self.assertIn("chunk", kinds[:at])
        # The files are announced again after it, from the first.
        self.assertEqual([(p["name"], p["index"]) for k, p in events[at:] if k == "file_start"],
                         [("fxmanifest.lua", 1), ("client.lua", 2)])
        self.assertLess(at, kinds.index("committed"))
        files = {f["name"]: f["content"] for f in events[-1][1]["files"]}
        self.assertEqual(files["client.lua"], "print('hi')")

    def test_refused_again_it_fails_as_before(self):
        client = Client(("", "refusal", USAGE, "cyber"), ("", "refusal", USAGE, "cyber"), (RESOURCE, "end_turn", USAGE))
        events = run(build(), client)
        kind, error = events[-1]
        self.assertEqual((kind, error.category), ("refused", "refusal"))
        self.assertIn("declined to write this", str(error))
        self.assertEqual(len(client.requests), 2)                     # once more, never twice

    def test_a_model_without_operator_messages_gets_the_note_in_its_system_prompt(self):
        request = {"model": "claude-sonnet-4-6", "system": [{"type": "text", "text": "PROMPT"}],
                   "messages": [{"role": "user", "content": "x"}]}
        noted = ai_generator._with_refusal_note(request)
        self.assertEqual(noted["messages"], request["messages"])
        self.assertEqual(noted["system"], request["system"] + [{"type": "text", "text": ai_generator.REFUSAL_NOTE}])
        as_text = ai_generator._with_refusal_note({**request, "system": "PROMPT"})
        self.assertEqual(as_text["system"][0], {"type": "text", "text": "PROMPT"})
        for model in (STANDARD, ADVANCED, PRO):
            self.assertIn(model, model_tiers.SYSTEM_MESSAGE_MODELS)
            self.assertEqual(ai_generator._with_refusal_note({**request, "model": model})["messages"][-1], NOTE)
        self.assertEqual(request["messages"], [{"role": "user", "content": "x"}])   # the request itself is untouched

    def test_the_second_attempt_writes_what_the_cap_still_pays_for(self):
        """Refused after most of a budget was written and billed."""
        dear = dict(USAGE, output_tokens=30_000, cache_read_input_tokens=0, cache_creation_input_tokens=5000)
        client = Client(("=== fxmanifest.lua ===\nfx_version", "refusal", dear), (RESOURCE, "end_turn", USAGE))
        events = run(build(), client)
        self.assertEqual(events[-1][0], "done")
        allowed = client.requests[1]["max_tokens"]
        cap = model_tiers.build_cost_cap_usd("standard", RATE)
        self.assertLess(allowed, TIERS["standard"]["max_tokens"])
        self.assertLessEqual(usage_cost_usd(STANDARD, dear) + allowed * 10 / 1e6, cap)

    def test_no_second_attempt_when_the_cap_pays_for_none(self):
        dear = dict(USAGE, output_tokens=45_000)
        client = Client(("=== fxmanifest.lua ===\nfx_version", "refusal", dear), (RESOURCE, "end_turn", USAGE))
        events = run(build(), client)
        self.assertEqual((events[-1][0], len(client.requests)), ("refused", 1))
        self.assertEqual(events[-1][1].usage["output_tokens"], 45_000)

    def test_every_later_call_of_the_run_carries_the_note(self):
        """Refused, sent again, then a correction: the correction says it too."""
        client = Client(("", "refusal", USAGE), (BROKEN, "end_turn", USAGE), (RESOURCE, "end_turn", USAGE))
        events = run(build(), client)
        self.assertEqual(events[-1][0], "done")
        self.assertEqual(len(client.requests), 3)
        self.assertEqual(client.requests[2]["messages"][-1], NOTE)
        self.assertEqual(client.requests[2]["messages"][-2]["role"], "user")    # after the correction turn

    def test_a_build_that_was_never_refused_carries_no_note(self):
        client = Client((BROKEN, "end_turn", USAGE), (RESOURCE, "end_turn", USAGE))
        events = run(build(), client)
        self.assertEqual(events[-1][0], "done")
        for request in client.requests:
            self.assertNotIn(NOTE, request["messages"])
        self.assertNotIn("restart", [k for k, _ in events])

    def test_an_update_and_a_conversion_are_sent_once_more_too(self):
        files = [{"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'"},
                 {"name": "client.lua", "language": "lua", "content": "print('old')"}]
        client = Client(("", "refusal", USAGE), (RESOURCE, "end_turn", USAGE))
        events = run(lambda: ai_generator.stream_edit_script(files, "add an alarm to the heist", "QBCore",
                                                             model=PRO), client)
        self.assertEqual((events[-1][0], client.requests[1]["messages"][-1]), ("done", NOTE))
        client = Client(("", "refusal", USAGE), ("RegisterNetEvent('heist:start')\n", "end_turn", USAGE))
        events = run(lambda: ai_generator.stream_convert_script(
            "RegisterNetEvent('heist:start')", "QBCore", "ESX", model=STANDARD), client)
        self.assertEqual((events[-1][0], client.requests[1]["messages"][-1]), ("done", NOTE))

    def test_a_step_of_a_build_in_parts_is_sent_once_more_and_the_rest_carry_the_note(self):
        frame = ("=== fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\nshared_script 'config.lua'\n"
                 "client_script 'client.lua'\n\n=== config.lua ===\nConfig = {}\n\n-- === PARTS ===\n"
                 "client.lua | 40 | the heist\n")
        client = Client((frame, "end_turn", USAGE), ("", "refusal", USAGE),
                        ("=== client.lua ===\nprint(Config)\n", "end_turn", USAGE))
        events = run(lambda: ai_generator.stream_build_in_parts("a complete bank heist", "QBCore", model=STANDARD,
                                                                credits=3), client)
        self.assertEqual(events[-1][0], "done")
        first, refused, again = client.requests
        self.assertNotIn(NOTE, first["messages"] + refused["messages"])
        self.assertEqual(again["messages"], refused["messages"] + [NOTE])
        # The files written before the refused step are still announced once each.
        self.assertEqual([p["name"] for k, p in events if k == "file_start"],
                         ["fxmanifest.lua", "config.lua", "client.lua"])

    def test_the_other_tools_are_not_retried(self):
        """Fix my script, Design mode and the Handling Tuner have cost guards
        sized for the calls they make: one call, and the refusal ends it."""
        async def one_call():
            return await ai_generator._claude_complete([{"role": "user", "content": "x"}], model=STANDARD)
        client = Client(("", "refusal", USAGE), (RESOURCE, "end_turn", USAGE))
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
            with self.assertRaises(ai_generator.UnusableOutputError) as caught:
                asyncio.run(one_call())
        self.assertEqual((caught.exception.category, len(client.requests)), ("refusal", 1))
        client = Client(("", "refusal", USAGE), (RESOURCE, "end_turn", USAGE))
        events = run(lambda: ai_generator._claude_stream([{"role": "user", "content": "x"}], model=STANDARD), client)
        self.assertEqual((events[-1][0], len(client.requests)), ("refused", 1))


# ── How a run went ────────────────────────────────────────────────────────────

class StageTest(unittest.TestCase):
    def test_read_off_the_calls_when_nothing_was_said(self):
        spend = ai_generator.Spend()
        self.assertEqual((spend.stage, spend.attempts), ("starting", 0))
        spend.calls.append(ai_generator._Call(stream=object()))
        self.assertEqual((spend.stage, spend.attempts), ("writing", 1))
        spend.calls[0].resp = SimpleNamespace(stop_reason="end_turn")
        self.assertEqual(spend.stage, "checking")
        spend.calls.append(ai_generator._Call(stream=object()))
        self.assertEqual((spend.stage, spend.attempts), ("correcting", 2))

    def test_what_the_pipeline_said_last_wins(self):
        async def scenario():
            spend = ai_generator.track_spend()
            ai_generator.mark_stage("writing step 3 of 8 (server/main.lua)")
            return spend.stage
        self.assertEqual(asyncio.run(scenario()), "writing step 3 of 8 (server/main.lua)")
        ai_generator.mark_stage("nothing is tracked here")           # no run: nothing happens

    def test_a_refusal_names_its_category(self):
        refused = ai_generator._Call(resp=SimpleNamespace(stop_reason="refusal",
                                                          stop_details=SimpleNamespace(category="cyber")))
        plain = ai_generator._Call(resp=SimpleNamespace(stop_reason="refusal", stop_details=None))
        cut = ai_generator._Call(stream=object())
        spend = ai_generator.Spend()
        spend.calls = [refused, plain, cut]
        self.assertEqual(spend.stop_reason(), "refusal:cyber,refusal,interrupted")


def make_session():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


class RunRecordedTest(unittest.TestCase):
    """main._sse_response: every outcome's row says how the run went."""

    def setUp(self):
        self.db = make_session()
        user = User(email="run@test.io", password_hash="x", credits=5, generations_used=0, email_verified=True)
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id

    def stream(self, client, events=None, until=None):
        async def scenario():
            user = self.db.get(User, self.user_id)
            trial = main._reserve_credits(self.db, user, 1, tier="standard")
            body = main._sse_response((events or build())(), self.db, self.user_id, "script", {}, 1,
                                      fallback_model=STANDARD, trial=trial)
            got = [item async for item in body] if until is None else await leave(body, until, "cancel")
            await settle()
            return got
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
            return [json.loads(i[len("data: "):]) for i in asyncio.run(scenario()) if i.startswith("data: ")]

    def row(self):
        gen = self.db.query(Generation).one()
        return gen.stop_reason, gen.output_tokens, gen.attempts, gen.last_stage

    def credits(self):
        user = self.db.get(User, self.user_id)
        self.db.refresh(user)
        return user.credits

    def test_a_delivered_build(self):
        events = self.stream(Client((RESOURCE, "end_turn", USAGE)))
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(self.row(), ("end_turn", 900, 1, "checking"))
        self.assertEqual(self.credits(), 4)

    def test_cut_off_at_its_output_limit(self):
        full = dict(USAGE, output_tokens=46_000)       # past what the cap pays a continuation for
        events = self.stream(Client((RESOURCE[:60], "max_tokens", full)))
        self.assertEqual((events[-1]["type"], events[-1]["category"]), ("error", "truncated"))
        self.assertEqual(self.row(), ("max_tokens", 46_000, 1, "checking"))
        self.assertEqual(self.credits(), 5)

    def test_continued_and_delivered(self):
        cut = "=== fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n\n" \
              "=== client.lua ===\nprint('a')\npri"
        rest = "=== client.lua ===\nprint('b')\n"
        events = self.stream(Client((cut, "max_tokens", dict(USAGE, output_tokens=9000)), (rest, "end_turn", USAGE)))
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(self.row(), ("max_tokens,end_turn", 9900, 2, "checking"))

    def test_refused_twice(self):
        events = self.stream(Client(("", "refusal", USAGE, "cyber"), ("", "refusal", USAGE, "cyber")))
        self.assertEqual((events[-1]["type"], events[-1]["category"]), ("error", "refusal"))
        self.assertEqual(self.row(), ("refusal:cyber,refusal:cyber", 1800, 2, "writing"))
        gen = self.db.query(Generation).one()
        self.assertTrue(gen.failure.startswith("refusal: the model declined to write this"), gen.failure)
        self.assertEqual(self.credits(), 5)

    def test_refused_then_delivered_tells_the_page_to_start_over(self):
        events = self.stream(Client(("=== fxmanifest.lua ===\nfx", "refusal", USAGE), (RESOURCE, "end_turn", USAGE)))
        types = [e["type"] for e in events]
        self.assertEqual(types.count("restart"), 1)
        self.assertEqual(types[-1], "done")
        # Nothing of the refused attempt is sent after the restart.
        after = "".join(e["text"] for e in events[types.index("restart"):] if e["type"] == "chunk")
        self.assertTrue(after.startswith("=== fxmanifest.lua ===\nfx_version"), after[:60])
        self.assertEqual(self.row(), ("refusal,end_turn", 1800, 2, "checking"))
        self.assertEqual(self.credits(), 4)

    def test_still_failing_after_the_correction(self):
        events = self.stream(Client((BROKEN, "end_turn", USAGE), (BROKEN, "end_turn", USAGE)))
        self.assertEqual((events[-1]["type"], events[-1]["category"]), ("error", "lua_compile"))
        self.assertEqual(self.row(), ("end_turn,end_turn", 1800, 2, "checking"))

    def test_a_crash_in_the_checks(self):
        async def verifier_bug(*args, **kwargs):
            raise RuntimeError("verifier bug")
        with mock.patch.object(ai_generator.verify_pipeline, "verify", verifier_bug):
            events = self.stream(Client((RESOURCE, "end_turn", USAGE)))
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(self.row(), ("end_turn", 900, 1, "checking"))
        self.assertTrue(self.db.query(Generation).one().failure.startswith("error:RuntimeError"))

    def test_a_correction_call_that_never_answers(self):
        """The first answer stands, and fails: one call was made, and the run
        ended in the checks."""
        events = self.stream(Client((BROKEN, "end_turn", USAGE)))     # no second answer: the retry call raises
        self.assertEqual((events[-1]["type"], events[-1]["category"]), ("error", "lua_compile"))
        self.assertEqual(self.row(), ("end_turn", 900, 1, "checking"))

    def test_the_model_never_reached(self):
        async def no_model():
            raise RuntimeError("ANTHROPIC_API_KEY not set")
            yield
        events = self.stream(Client(), events=no_model)
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(self.row(), (None, None, 0, "starting"))

    def test_a_client_that_left_while_it_was_written(self):
        pause = asyncio.Event
        client = SimpleNamespace(messages=SimpleNamespace(stream=None))
        holder = {}

        def stream(**kwargs):
            holder["stream"] = FakeMessageStream(["=== fxmanifest.lua ===\n", "fx_version 'cerulean'\n", "more"],
                                                 pause=holder.setdefault("pause", pause()))
            return holder["stream"]
        client.messages.stream = stream
        self.stream(client, until=lambda got: any('"chunk"' in g for g in got))
        gen = self.db.query(Generation).one()
        self.assertTrue(gen.failure.startswith("cancelled:"), gen.failure)
        self.assertEqual((gen.stop_reason, gen.attempts, gen.last_stage), ("interrupted", 1, "writing"))
        self.assertGreater(gen.output_tokens, 0)                     # the estimate of what it had streamed
        self.assertEqual(self.credits(), 5)

    def test_a_build_in_parts_says_which_step(self):
        frame = ("=== fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\nshared_script 'config.lua'\n"
                 "client_script 'client.lua'\n\n=== config.lua ===\nConfig = {}\n\n-- === PARTS ===\n"
                 "client.lua | 40 | the heist\n")
        events = self.stream(Client((frame, "end_turn", USAGE), ("=== other.lua ===\nprint(1)\n", "end_turn", USAGE)),
                             events=lambda: ai_generator.stream_build_in_parts(
                                 "a complete bank heist", "QBCore", model=STANDARD, credits=3))
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(self.row(), ("end_turn,end_turn", 1800, 2, "writing step 3 of 3 (client.lua)"))

    def test_a_long_stage_is_cut(self):
        spend = ai_generator.Spend()
        spend.marked = "x" * 500
        self.assertEqual(len(main._run_fields(spend, None, None)["last_stage"]), main.STAGE_MAX_CHARS)
        self.assertEqual(main._run_fields(None, "end_turn", {"output_tokens": 7}),
                         {"stop_reason": "end_turn", "output_tokens": 7})


class MigrationTest(unittest.TestCase):
    def test_an_old_generations_table_gets_the_columns(self):
        from sqlalchemy import inspect, text
        import models
        engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE generations (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, "
                              "type VARCHAR NOT NULL, input_params TEXT NOT NULL, output TEXT, failure TEXT, "
                              "attempts INTEGER)"))       # one of them is there already
            conn.execute(text("INSERT INTO generations (user_id, type, input_params) VALUES (1, 'script', '{}')"))
        models._migrate_generation_run(engine)
        models._migrate_generation_run(engine)  # safe to re-run
        columns = [c["name"] for c in inspect(engine).get_columns("generations")]
        for name in ("stop_reason", "output_tokens", "attempts", "last_stage"):
            self.assertEqual(columns.count(name), 1, name)
        with engine.connect() as conn:
            self.assertEqual(tuple(conn.execute(text(
                "SELECT stop_reason, output_tokens, attempts, last_stage FROM generations")).one()),
                (None, None, None, None))
        models._migrate_generation_run(create_engine("sqlite://"))   # no table yet: nothing to do


class AdminRowTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.admin = User(email="admin@test.io", password_hash="x", credits=0, generations_used=0,
                          email_verified=True, is_admin=True)
        self.db.add(self.admin)
        self.db.commit()

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.admin
        trust_admin_session(main)
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def test_a_row_says_how_its_run_went(self):
        failed = Generation(user_id=self.admin.id, type="script", input_params="{}", output=None, model=PRO,
                            credits_charged=0, failure="refusal: the model declined to write this",
                            stop_reason="refusal:cyber,refusal:cyber", output_tokens=1800, attempts=2,
                            last_stage="writing")
        old = Generation(user_id=self.admin.id, type="script", input_params="{}", output=None, credits_charged=0)
        self.db.add_all([failed, old])
        self.db.commit()
        r = self.client.get("/admin/generations")
        self.assertEqual(r.status_code, 200, r.text)
        rows = {row["id"]: row for row in r.json()["items"]}
        self.assertEqual([rows[failed.id][k] for k in ("stop_reason", "output_tokens", "attempts", "last_stage")],
                         ["refusal:cyber,refusal:cyber", 1800, 2, "writing"])
        self.assertEqual([rows[old.id][k] for k in ("stop_reason", "output_tokens", "attempts", "last_stage")],
                         [None, None, None, None])


    def test_a_row_says_which_tool_ran_where_it_ended_and_its_input(self):
        """2026-12-06: three failed conversions of one resource read like builds."""
        usage = json.dumps({"input_tokens": 3000, "output_tokens": 64000, "cache_read_input_tokens": 20000,
                            "cache_creation_input_tokens": 5000})
        convert = Generation(user_id=self.admin.id, type="convert", input_params="{}", output=None,
                             model=model_tiers.TIERS["advanced"]["model"], credits_charged=0, token_usage=usage,
                             failure="truncated: cut off", stop_reason="max_tokens", output_tokens=64000,
                             attempts=1, last_stage="converting step 2 of 3 (server/main.lua)")
        shot = Generation(user_id=self.admin.id, type="script", input_params="{}", output=None, image_count=2,
                          credits_charged=0, last_stage="checking")
        fix = Generation(user_id=self.admin.id, type="fix", input_params="{}", output=None, credits_charged=0,
                         last_stage="correcting server.lua")
        old = Generation(user_id=self.admin.id, type="script", input_params="{}", output=None, credits_charged=0)
        self.db.add_all([convert, shot, fix, old])
        self.db.commit()
        rows = {row["id"]: row for row in self.client.get("/admin/generations").json()["items"]}
        self.assertEqual([rows[convert.id][k] for k in ("flow", "stage", "input_tokens", "output_tokens")],
                         ["convert", "generate", 28000, 64000])
        self.assertEqual((rows[shot.id]["flow"], rows[shot.id]["stage"]), ("screenshot", "validate"))
        self.assertEqual((rows[fix.id]["flow"], rows[fix.id]["stage"]), ("fix", "correct"))
        self.assertEqual([rows[old.id][k] for k in ("flow", "stage", "input_tokens")], ["generate", None, None])


class FailureLogTest(unittest.TestCase):
    def test_every_failure_is_one_line_in_the_log(self):
        db = make_session()
        user = User(email="u@test.io", password_hash="x", credits=5, generations_used=0, email_verified=True)
        db.add(user)
        db.commit()
        usage = {"input_tokens": 3000, "output_tokens": 64000, "cache_read_input_tokens": 1000}
        with self.assertLogs("rpforge", level="WARNING") as logs:
            main._save_generation(db, user, "convert", {}, None, credits_cost=0,
                                  model=model_tiers.TIERS["advanced"]["model"], usage=usage,
                                  stop_reason="max_tokens", failure="truncated: the resource was cut off")
        line = next(m for m in logs.output if "generation.failed" in m)
        for part in ("flow=convert", "tier=advanced", "stop_reason=max_tokens", "input=4000", "output=64000",
                     "category=truncated"):
            self.assertIn(part, line)


class FlowTest(unittest.TestCase):
    def test_every_type_has_its_flow(self):
        flow = admin_metrics.generation_flow
        self.assertEqual([flow("script"), flow("script", 1), flow("convert"), flow("fix"), flow("ui_edit"),
                          flow("ui_redesign"), flow("handling"), flow("chat_plan"), flow("script_prompt"),
                          flow("lore")],
                         ["generate", "screenshot", "convert", "fix", "design", "design", "handling", "plan", "plan",
                          "generate"])
        self.assertTrue(set(admin_metrics.FLOWS) >= {flow(t) for t in ("script", "convert", "fix")})

    def test_every_stage_a_run_marks_is_one_of_three(self):
        stage = admin_metrics.run_stage
        self.assertEqual([stage("writing"), stage("writing step 2 of 4 (server.lua)"), stage("continuing"),
                          stage("converting"), stage("converting step 1 of 3 (fxmanifest.lua)"), stage("checking"),
                          stage("correcting"), stage("correcting server.lua"), stage(None), stage("")],
                         ["generate"] * 5 + ["validate", "correct", "correct", None, None])


if __name__ == "__main__":
    unittest.main()
