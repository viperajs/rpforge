"""A chat run is a job of the server's own (2026-11-30, generation_jobs.py).

Until then a build lived and died with the HTTP response that started it:
builds #209 and #215 (and most likely #183, #195, #201) were cancelled because
the client left or the server restarted — paid for at the provider, delivered
to nobody.

- Nobody leaving ends a chat build, conversion or fix: it is written, checked,
  charged once when delivered, and lands in the thread.
- A client that comes back (GET /chat/conversations/{id}/stream) gets the
  run's events from the start — or from the one it had — and then the live
  ones.
- Only its owner's Stop cancels a run, and only before the commit point.
- A shutdown waits for running jobs; a build still running after the grace
  keeps its credit hold and its place in the thread, is marked interrupted,
  and the next process starts it again from its spec — as it does a build
  whose process stopped beating. At most once more; after that it fails like
  any run, uncharged.

No model is called: every stream is a fake's.
"""
import asyncio
import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("JWT_SECRET", "generation-jobs-tests-" + "x" * 40)

import test_chat as tc  # noqa: E402  (its ChatEndpointBase; importing it runs none of its tests here)

import ai_generator  # noqa: E402
import chat_store  # noqa: E402
import generation_jobs  # noqa: E402
import main  # noqa: E402
from models import ChatMessage, CreditHold, Generation, GenerationJob, User  # noqa: E402
from stream_client import FULL_TEXT, Pipeline, asgi_post, leave, settle, sse_events, text_of  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def run(coro):
    return asyncio.run(coro)


# ── The job itself ────────────────────────────────────────────────────────────

class JobTest(unittest.TestCase):
    def setUp(self):
        generation_jobs._JOBS.clear()
        generation_jobs._CLOSING[0] = False

    def tearDown(self):
        generation_jobs._CLOSING[0] = False

    def test_a_shutdown_lets_go_of_the_readers_not_of_the_job(self):
        """A server waits for its open responses before its own shutdown runs:
        someone reading a long build would hold it until the platform killed
        the process, and the job would die unmarked."""
        async def scenario():
            job = generation_jobs.start("conversation")
            job.task = asyncio.ensure_future(asyncio.sleep(30))
            job.publish("a")
            got = []

            async def read():
                async for item in job.follow():
                    got.append(item)
            reader = asyncio.ensure_future(read())
            await asyncio.sleep(0)
            generation_jobs.release_followers()
            await asyncio.wait_for(reader, 5)                            # the read ends
            alive = not job.task.done()                                  # the job does not
            late = [item async for item in job.follow()]                 # nor is a new reader kept
            job.task.cancel()
            return got, alive, late
        self.assertEqual(run(scenario()), (["a"], True, ["a"]))

    def test_a_follower_gets_every_event_then_the_end(self):
        async def scenario():
            job = generation_jobs.Job("k")
            got = []

            async def read():
                async for item in job.follow():
                    got.append(item)
            reader = asyncio.ensure_future(read())
            job.publish("a")
            await asyncio.sleep(0)
            job.publish("b", "c")
            job.finish()
            await asyncio.wait_for(reader, 5)
            return got
        self.assertEqual(run(scenario()), ["a", "b", "c"])

    def test_one_who_comes_back_gets_them_from_the_start_or_from_where_it_was(self):
        async def scenario():
            job = generation_jobs.Job("k")
            job.publish("a", "b", "c")
            job.finish()
            return ([i async for i in job.follow()], [i async for i in job.follow(after=2)],
                    [i async for i in job.follow(after=9)])
        self.assertEqual(run(scenario()), (["a", "b", "c"], ["c"], []))

    def test_two_followers_each_get_everything(self):
        async def scenario():
            job = generation_jobs.Job("k")
            job.publish("a")
            first, second = [], []

            async def read(into):
                async for item in job.follow():
                    into.append(item)
            readers = [asyncio.ensure_future(read(first)), asyncio.ensure_future(read(second))]
            await asyncio.sleep(0)
            job.publish("b")
            job.finish()
            await asyncio.wait_for(asyncio.gather(*readers), 5)
            return first, second
        self.assertEqual(run(scenario()), (["a", "b"], ["a", "b"]))

    def test_a_follower_leaving_ends_nothing(self):
        async def scenario():
            job = generation_jobs.Job("k")
            job.task = asyncio.ensure_future(asyncio.sleep(30))
            follower = job.follow()
            job.publish("a")
            self.assertEqual(await follower.__anext__(), "a")
            await follower.aclose()
            await asyncio.sleep(0)
            alive = not job.task.done()
            job.task.cancel()
            return alive
        self.assertTrue(run(scenario()))

    def test_a_silent_job_sends_a_keep_alive(self):
        async def scenario():
            job = generation_jobs.Job("k")
            with mock.patch.object(generation_jobs, "KEEP_ALIVE_SECONDS", 0.01):
                follower = job.follow()
                first = await follower.__anext__()
                job.publish("a")
                second = await follower.__anext__()
                await follower.aclose()
            return first, second
        self.assertEqual(run(scenario()), (generation_jobs.KEEP_ALIVE, "a"))
        self.assertTrue(generation_jobs.KEEP_ALIVE.startswith(":"))     # an SSE comment: no reader takes it for an event

    def test_stop_cancels_only_before_the_commit_point(self):
        async def scenario():
            job = generation_jobs.Job("k")
            self.assertFalse(job.stop())                                 # nothing runs yet
            job.task = asyncio.ensure_future(asyncio.sleep(30))
            self.assertTrue(job.stop())
            self.assertTrue(job.stopped)
            await asyncio.sleep(0)
            self.assertTrue(job.task.cancelled())
            written = generation_jobs.Job("k2")
            written.task = asyncio.ensure_future(asyncio.sleep(30))
            written.committed = True
            self.assertFalse(written.stop())
            self.assertFalse(written.stopped)
            await asyncio.sleep(0)
            self.assertFalse(written.task.done())
            written.task.cancel()
            ended = generation_jobs.Job("k3")
            ended.task = asyncio.ensure_future(asyncio.sleep(0))
            ended.finish()
            self.assertFalse(ended.stop())
        run(scenario())

    def test_the_registry_holds_one_job_a_key_and_forgets_a_finished_one(self):
        async def scenario():
            first = generation_jobs.start("conversation")
            self.assertIs(generation_jobs.get("conversation"), first)
            self.assertIn(first, generation_jobs.running())
            first.finish()
            self.assertNotIn(first, generation_jobs.running())
            second = generation_jobs.start("conversation")               # the next run in that chat
            generation_jobs.forget_later(first, 0)
            await asyncio.sleep(0.01)
            self.assertIs(generation_jobs.get("conversation"), second)   # the old one's timer drops only itself
            second.finish()
            generation_jobs.forget_later(second, 0)
            await asyncio.sleep(0.01)
            self.assertIsNone(generation_jobs.get("conversation"))
        run(scenario())

    def test_a_job_still_running_is_never_replaced(self):
        """Audit 2026-12-09 (L1): a second start under the same conversation
        overwrote the running job — its Stop and its readers then reached the
        wrong run. A job that has ended, or never got its task (a start that
        raised before its run began), gives its key up."""
        async def scenario():
            first = generation_jobs.start("conversation")
            first.task = asyncio.ensure_future(asyncio.sleep(30))
            with self.assertRaises(generation_jobs.Busy):
                generation_jobs.start("conversation")
            self.assertIs(generation_jobs.get("conversation"), first)
            first.task.cancel()
            await asyncio.sleep(0)
            second = generation_jobs.start("conversation")               # its task has ended
            self.assertIs(generation_jobs.get("conversation"), second)
            third = generation_jobs.start("conversation")                # second never got a task
            self.assertIs(generation_jobs.get("conversation"), third)
            third.task = asyncio.ensure_future(asyncio.sleep(0))
            third.finish()
            self.assertIs(generation_jobs.start("conversation"), generation_jobs.get("conversation"))
        run(scenario())

    def test_the_clocks(self):
        # A beat well inside the time another process waits before taking a job over.
        self.assertLess(generation_jobs.HEARTBEAT_SECONDS * 3, generation_jobs.STALE_AFTER.total_seconds())
        # The drain ends before Render's kill (render.yaml maxShutdownDelaySeconds).
        render = (ROOT / "render.yaml").read_text(encoding="utf-8")
        kill_after = int(render.split("maxShutdownDelaySeconds:")[1].split()[0])
        self.assertLess(generation_jobs.DRAIN_SECONDS + 15, kill_after)
        # uvicorn stops waiting for open responses before the drain's clock runs out.
        import re
        graceful = int(re.search(r"^\s*startCommand:.*--timeout-graceful-shutdown (\d+)", render, re.MULTILINE).group(1))
        self.assertLess(graceful, generation_jobs.DRAIN_SECONDS)
        self.assertEqual(generation_jobs.MAX_RESUMES, 1)


# ── Through the chat ──────────────────────────────────────────────────────────

class JobBase(tc.ChatEndpointBase):
    def setUp(self):
        super().setUp()
        generation_jobs._JOBS.clear()
        generation_jobs._CLOSING[0] = False
        from rate_limit import api_limiter
        api_limiter.reset()

    def tearDown(self):
        generation_jobs._CLOSING[0] = False       # a drain closes the process to new readers
        super().tearDown()

    def start(self, pipeline, until, action="build", stream="stream_generate_script", **body):
        """Send a turn through the endpoint, read until `until`, then leave.
        Returns what the client got; the run is still going (or done)."""
        async def go():
            user = self.db.get(User, self.user_id)
            req = main.ChatSendRequest(action=action, model="standard", **body)
            with mock.patch.object(main, stream, pipeline.events):
                response = await main.chat_send(self.cid, req, current_user=user, db=self.db,
                                                adm=main.abuse_guard.Admission(self.db, None, user))
            self.db.close()
            return await leave(response, until, "cancel")
        return go()

    def job_row(self):
        self.db.expire_all()
        return self.db.query(GenerationJob).order_by(GenerationJob.id.desc()).first()

    def thread(self):
        self.db.expire_all()
        return chat_store.messages_for(self.db, self.cid)


class TwoTurnsAtOnceTest(JobBase):
    """Audit 2026-12-09 (L1): chat_send asks whether a run is in flight before
    it awaits a turn's size quote; a second turn in the same chat arriving
    meanwhile could pass the same check, and both took a hold — the second's
    job replacing the first's. Only for a caller the abuse guard exempts (an
    admin) or with RL_PAID_CONCURRENT above 1: otherwise the guard's own
    one-run-at-a-time refuses the second."""

    def test_the_turn_that_waited_on_its_quote_is_busy_and_holds_nothing(self):
        user = self.reload_user()
        user.is_admin = True                           # exempt from the abuse guard
        self.db.commit()
        Session = sessionmaker(bind=self.db.get_bind())
        real, waited, pipelines = main._convert_ready, [], []

        def events(*args, **kwargs):
            pipeline = Pipeline(pause={"writing"})
            pipelines.append(pipeline)
            return pipeline.events(*args, **kwargs)

        async def turn():
            db = Session()
            me = db.get(User, self.user_id)
            req = main.ChatSendRequest(action="convert", model="standard", code="print('esx')",
                                       from_framework="ESX", framework="QBCore")
            try:
                return await main.chat_send(self.cid, req, current_user=me, db=db,
                                            adm=main.abuse_guard.Admission(db, None, me))
            except main.HTTPException as e:
                return e

        async def scenario():
            gate = asyncio.Event()

            async def quoted(*args, **kwargs):
                if not waited:
                    waited.append(True)
                    await gate.wait()                  # the first turn's quote takes its time
                return await real(*args, **kwargs)

            with mock.patch.object(main, "_convert_ready", quoted), \
                    mock.patch.object(main, "stream_convert_script", events):
                first = asyncio.ensure_future(turn())
                for _ in range(50):
                    await asyncio.sleep(0)
                self.assertTrue(waited and not first.done())
                second = await turn()                  # starts: its hold, its placeholder, its job
                gate.set()
                first = await asyncio.wait_for(first, 10)
                for pipeline in pipelines:
                    pipeline.release()
                await settle()
            return first, second
        first, second = run(scenario())
        self.assertIsInstance(first, main.HTTPException)
        self.assertEqual((first.status_code, first.detail["error"]), (409, "busy"))
        self.assertNotIsInstance(second, main.HTTPException)
        self.assertEqual(len(pipelines), 1)
        self.db.expire_all()
        self.assertEqual(self.db.query(CreditHold).count(), 1)
        self.assertEqual(self.reload_user().credits, 4)          # one conversion, charged once
        self.assertEqual([m.kind for m in self.thread()], ["text", "convert"])


class LeftMidRunTest(JobBase):
    """The owner's test: close the client mid-run, the build is still delivered."""

    def test_through_the_whole_app_a_client_gone_mid_run_still_gets_its_build(self):
        pipeline = Pipeline(pause={"writing"})

        async def scenario():
            with mock.patch.object(main, "stream_generate_script", pipeline.events):
                got, call, release = await asgi_post(
                    main.app, f"/chat/conversations/{self.cid}/message",
                    {"action": "build", "text": "a drug lab with three stations", "framework": "QBCore",
                     "model": "standard", "expected_credits": 1}, lambda r: text_of(r) != "")
                await asyncio.wait_for(call, 10)      # the request is over: the client is gone
                self.assertFalse(pipeline.finished)
                self.assertEqual(chat_store.running_message(self.thread()).kind, "pending")
                pipeline.release()
                await settle()
            return got
        got = run(scenario())
        self.assertNotEqual(text_of(got), FULL_TEXT)          # it left before the code was written
        self.assertFalse(pipeline.cancelled)
        self.assertTrue(pipeline.finished)
        gen = self.db.query(Generation).one()
        self.assertEqual(gen.credits_charged, 1)
        self.assertEqual(self.reload_user().credits, 4)        # charged once
        last = self.thread()[-1]
        self.assertEqual((last.kind, last.generation_id), ("build", gen.id))
        hold = self.db.query(CreditHold).one()
        self.assertEqual((hold.status, hold.generation_id), ("kept", gen.id))

    def test_a_conversion_and_a_fix_are_jobs_too(self):
        pipeline = Pipeline(pause={"writing"})
        run(self._left(pipeline, action="convert", stream="stream_convert_script", code="print('esx')",
                       from_framework="ESX", framework="QBCore"))
        self.assertTrue(pipeline.finished)
        self.assertEqual(self.thread()[-1].kind, "convert")
        self.assertEqual(self.reload_user().credits, 4)

    async def _left(self, pipeline, **turn):
        await self.start(pipeline, lambda r: text_of(r) != "", **turn)
        pipeline.release()
        await settle()

    def test_a_failed_run_nobody_reads_is_still_refunded_in_the_thread(self):
        self.seed_plan()
        pipeline = Pipeline(pause={"writing"}, fail=True)
        run(self._left(pipeline))
        self.assertEqual(self.reload_user().credits, 5)
        self.assertEqual(self.thread()[-1].kind, "error")
        self.assertEqual(self.job_row().status, generation_jobs.FAILED)

    def test_the_job_is_on_record_and_ends_as_its_build(self):
        self.seed_plan("Framework: QBCore. A drug lab.")
        pipeline = Pipeline(pause={"writing"})

        async def scenario():
            await self.start(pipeline, lambda r: text_of(r) != "")
            row = self.job_row()
            seen = (row.status, row.runner, row.kind, row.attempts, row.conversation_id)
            spec = json.loads(row.spec)
            pipeline.release()
            await settle()
            return seen, spec, row.id
        seen, spec, job_id = run(scenario())
        self.assertEqual(seen, (generation_jobs.RUNNING, generation_jobs.RUNNER, "build", 0, self.cid))
        self.assertEqual((spec["plan"], spec["tier"], spec["mode"], spec["update"], spec["cost"]),
                         ("Framework: QBCore. A drug lab.", "standard", "build", False, 1))
        hold = self.db.query(CreditHold).one()
        self.assertEqual(spec["hold"]["id"], hold.id)
        self.assertEqual(spec["pending_id"], self.job_row().pending_message_id)
        row = self.job_row()
        gen = self.db.query(Generation).one()
        self.assertEqual((row.id, row.status, row.generation_id), (job_id, generation_jobs.DONE, gen.id))
        self.assertIsNotNone(row.finished_at)
        self.assertIsNone(row.spec)        # it will not be started again: its plan is not kept a second time


class ComeBackTest(JobBase):
    def follow(self, after=0):
        async def go():
            user = self.db.get(User, self.user_id)
            response = await main.chat_stream(self.cid, after=after, current_user=user, db=self.db)
            return [item async for item in response.body_iterator]
        return go()

    def test_a_client_that_comes_back_picks_the_run_up(self):
        self.seed_plan()
        pipeline = Pipeline(pause={"writing"})

        async def scenario():
            first = await self.start(pipeline, lambda r: text_of(r) != "")
            reader = asyncio.ensure_future(self.follow())
            for _ in range(50):
                await asyncio.sleep(0)
            pipeline.release()
            again = await asyncio.wait_for(reader, 10)
            await settle()
            return first, again
        first, again = run(scenario())
        events = sse_events([e for e in again if e.startswith("data: ")])
        # Everything from the start — what the first connection had read too — then the rest, to the end.
        self.assertTrue(text_of(again).startswith(text_of(first)))
        self.assertEqual(text_of(again), FULL_TEXT)
        self.assertEqual([e["type"] for e in events][-2:], ["committed", "done"])
        self.assertEqual(events[-1]["chat_message"]["kind"], "build")
        self.assertEqual(self.reload_user().credits, 4)

    def test_from_the_event_it_already_had(self):
        self.seed_plan()
        pipeline = Pipeline(pause={"checks"})

        async def scenario():
            first = await self.start(pipeline, lambda r: text_of(r) == FULL_TEXT)
            reader = asyncio.ensure_future(self.follow(after=len(first)))
            for _ in range(50):
                await asyncio.sleep(0)
            pipeline.release()
            rest = await asyncio.wait_for(reader, 10)
            await settle()
            return first, rest
        first, rest = run(scenario())
        self.assertEqual(text_of(first), FULL_TEXT)
        self.assertEqual(text_of(rest), "")                                  # no chunk twice
        self.assertEqual(sse_events([e for e in rest if e.startswith("data: ")])[-1]["type"], "done")

    def test_nothing_running_is_a_404_the_page_reads_as_such(self):
        r = self.client.get(f"/chat/conversations/{self.cid}/stream")
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (404, "not_running"))
        r = self.client.post(f"/chat/conversations/{self.cid}/stop")
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (404, "not_running"))

    def test_another_accounts_chat_is_not_found(self):
        other = tc.make_user(self.db, credits=5, email="other@test.io")
        conv = main.Conversation(user_id=other.id, framework="QBCore", tier="standard")
        self.db.add(conv)
        self.db.commit()
        generation_jobs.start(conv.id).publish("data: secret\n\n")
        for method, path in (("get", "stream"), ("post", "stop")):
            r = getattr(self.client, method)(f"/chat/conversations/{conv.id}/{path}")
            self.assertEqual(r.status_code, 404, path)
            self.assertNotIn("secret", r.text)
        self.assertFalse(generation_jobs.get(conv.id).stopped)

    def test_a_job_of_another_account_under_the_same_id_is_not_found(self):
        """Audit 2026-12-09 (L2): jobs are kept by conversation id and the
        stream and Stop routes checked only the conversation. SQLite reuses a
        deleted row's id: a chat deleted mid-run, its id given to someone
        else's new chat, and that account read the run's code or stopped it."""
        other = tc.make_user(self.db, credits=5, email="deleted-chat@test.io")
        job = generation_jobs.start(self.cid)
        job.user_id = other.id                          # the run of the chat this id had before
        job.publish("data: secret\n\n")
        job.task = mock.Mock(**{"done.return_value": False})    # still running
        r = self.client.post(f"/chat/conversations/{self.cid}/stop")
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (404, "not_running"))
        self.assertFalse(job.stopped)
        job.finish()                                    # (a running one's stream would never end here)
        r = self.client.get(f"/chat/conversations/{self.cid}/stream")
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (404, "not_running"))
        self.assertNotIn("secret", r.text)

    def test_a_chat_run_knows_whose_it_is(self):
        pipeline = Pipeline(pause={"writing"})

        async def scenario():
            await self.start(pipeline, lambda r: text_of(r) != "", action="convert", stream="stream_convert_script",
                             code="print('esx')", from_framework="ESX", framework="QBCore")
            owner = generation_jobs.get(self.cid).user_id
            pipeline.release()
            await settle()
            return owner
        self.assertEqual(run(scenario()), self.user_id)

    def test_a_finished_job_stays_readable_for_a_moment(self):
        self.seed_plan()

        async def scenario():
            await self.start(Pipeline(), lambda r: text_of(r) != "")
            await settle()
            return await self.follow()
        again = run(scenario())
        self.assertEqual(sse_events([e for e in again if e.startswith("data: ")])[-1]["type"], "done")
        self.assertGreater(generation_jobs.LINGER_SECONDS, 0)


class StopTest(JobBase):
    def stop_through_the_endpoint(self, pipeline, until):
        async def scenario():
            await self.start(pipeline, until)
            user = self.db.get(User, self.user_id)
            try:
                answer = await main.chat_stop(self.cid, current_user=user, db=self.db)
            except main.HTTPException as e:
                answer = (e.status_code, e.detail)
            follower = [item async for item in generation_jobs.get(self.cid).follow()] if not pipeline.pause & {"checks"} \
                else None
            pipeline.release()
            await settle()
            return answer, follower
        return run(scenario())

    def test_before_the_code_is_written_it_is_cancelled_and_refunded(self):
        self.seed_plan()
        pipeline = Pipeline(pause={"writing"})
        answer, follower = self.stop_through_the_endpoint(pipeline, lambda r: text_of(r) != "")
        self.assertEqual(answer, {"stopped": True})
        self.assertTrue(pipeline.cancelled)
        self.assertEqual(self.reload_user().credits, 5)
        gen = self.db.query(Generation).one()
        self.assertEqual((gen.credits_charged, gen.failure.split(":")[0]), (0, "cancelled"))
        self.assertEqual(self.thread()[-1].content, main._STOPPED_TEXT)
        self.assertEqual(self.db.query(CreditHold).one().status, "released")
        self.assertEqual(self.job_row().status, generation_jobs.CANCELLED)
        # Whoever is still reading gets an end to read.
        last = sse_events([e for e in follower if e.startswith("data: ")])[-1]
        self.assertEqual((last["type"], last["category"], last["message"]), ("error", "cancelled", main._STOPPED_TEXT))

    def test_after_it_the_run_finishes_and_says_why(self):
        self.seed_plan()
        pipeline = Pipeline(pause={"checks"})
        (status, detail), _ = self.stop_through_the_endpoint(pipeline, lambda r: text_of(r) == FULL_TEXT)
        self.assertEqual((status, detail["error"]), (409, "already_written"))
        self.assertIn("charged only if it is delivered", detail["message"])
        self.assertTrue(pipeline.finished)
        self.assertEqual(self.reload_user().credits, 4)
        self.assertEqual(self.thread()[-1].kind, "build")

    def test_a_stopped_run_counts_as_a_cancel(self):
        """The abuse guard's FREE_CANCELS_PER_DAY reads the cancelled rows: a
        Stop is one, as a closed tab used to be."""
        self.seed_plan()
        self.stop_through_the_endpoint(Pipeline(pause={"writing"}), lambda r: text_of(r) != "")
        self.assertTrue(self.db.query(Generation).one().failure.startswith("cancelled:"))


# ── Across a restart ──────────────────────────────────────────────────────────

class RestartTest(JobBase):
    def interrupted_build(self, **turn):
        """A build a shutdown ended while its code was being written. Returns its job row."""
        self.seed_plan("Framework: QBCore. A drug lab.")
        first = Pipeline(pause={"writing"})

        async def scenario():
            await self.start(first, lambda r: text_of(r) != "", **turn)
            await main._drain_jobs(grace=0)
            await settle()
        run(scenario())
        self.assertTrue(first.cancelled)
        return self.job_row()

    def resume(self, pipeline=None, stream="stream_generate_script"):
        pipeline = pipeline or Pipeline()

        async def scenario():
            with mock.patch.object(main, stream, pipeline.events):
                started = main._resume_orphans(self.db)
                self.db.close()
                await settle()
            return started
        return run(scenario()), pipeline

    def test_a_shutdown_keeps_the_hold_and_the_place_in_the_thread(self):
        row = self.interrupted_build()
        self.assertEqual((row.status, row.attempts), (generation_jobs.INTERRUPTED, 0))
        self.assertEqual(self.reload_user().credits, 4)                      # still held: nothing refunded
        self.assertEqual(self.db.query(CreditHold).one().status, "held")
        self.assertEqual(self.db.query(Generation).filter(Generation.type == "script").count(), 0)
        self.assertEqual(chat_store.running_message(self.thread()).kind, "pending")
        self.assertIsNone(generation_jobs.get(self.cid) if generation_jobs.get(self.cid) is None
                          else None if generation_jobs.get(self.cid).done else generation_jobs.get(self.cid))

    def test_the_next_process_starts_it_again_and_delivers_it(self):
        self.interrupted_build()
        started, pipeline = self.resume()
        self.assertEqual(started, 1)
        self.assertTrue(pipeline.finished)
        gen = self.db.query(Generation).filter(Generation.type == "script").one()
        self.assertEqual(gen.credits_charged, 1)
        self.assertEqual(self.reload_user().credits, 4)                      # charged once, by the first hold
        hold = self.db.query(CreditHold).one()
        self.assertEqual((hold.status, hold.generation_id), ("kept", gen.id))
        last = self.thread()[-1]
        self.assertEqual((last.kind, last.generation_id), ("build", gen.id))
        self.assertEqual(sum(m.kind in ("build", "error", "pending") for m in self.thread()), 1)
        row = self.job_row()
        self.assertEqual((row.status, row.attempts, row.generation_id), (generation_jobs.DONE, 1, gen.id))
        self.assertEqual(json.loads(gen.input_params)["description"], "Framework: QBCore. A drug lab.")

    def test_it_is_started_as_it_was_first_started(self):
        """In parts, at its price; a core first version; an update of the thread's build."""
        async def parts(description, framework, *, model=None, credits=None, files=None, **kw):
            seen.update(description=description, credits=credits, files=files)
            async for event in tc.fake_parts_ok(description, framework, model=model, credits=credits, files=files):
                yield event
        seen = {}
        price = tc.build_size.split_offer(tc.build_size.check_turn(tc._many(60), "standard"), "standard",
                                          main.admin_metrics.USD_TO_EUR).parts_credits
        user = self.reload_user()
        user.credits = 20
        self.db.commit()
        first = Pipeline(pause={"writing"})

        async def scenario():
            await self.start(first, lambda r: text_of(r) != "", stream="stream_build_in_parts", text=tc._many(60),
                             confirm_large=True, expected_credits=price)
            await main._drain_jobs(grace=0)
            await settle()
            with mock.patch.object(main, "stream_build_in_parts", parts):
                main._resume_orphans(self.db)
                self.db.close()
                await settle()
        run(scenario())
        self.assertEqual((seen["description"], seen["credits"], seen["files"]), (tc._many(60), price, None))
        gen = self.db.query(Generation).filter(Generation.type == "script").one()
        self.assertEqual(gen.credits_charged, price)
        self.assertEqual(self.reload_user().credits, 20 - price)

    def test_what_the_first_start_spent_is_on_the_row_it_ends_as(self):
        async def first_start(*args, **kwargs):
            yield "chunk", "=== fxmanifest.lua ===\n"
            yield "chunk", "fx_version 'cerulean'\n"
            await asyncio.Event().wait()                                     # still writing when the shutdown comes

        async def second_start(*args, **kwargs):
            yield "committed", None
            yield "done", {**tc._script_result("claude-sonnet-5-5"), "usage": {"input_tokens": 100, "output_tokens": 900}}
        self.seed_plan()

        async def scenario():
            user = self.db.get(User, self.user_id)
            with mock.patch.object(main, "stream_generate_script", first_start):
                response = await main.chat_send(self.cid, main.ChatSendRequest(action="build", model="standard"),
                                                current_user=user, db=self.db,
                                                adm=main.abuse_guard.Admission(self.db, None, user))
            self.db.close()
            await leave(response, lambda r: text_of(r) != "", "cancel")
            # What the interrupted start had spent, as its tracked calls report it.
            with mock.patch.object(ai_generator.Spend, "usage", lambda self: {"input_tokens": 40,
                                                                              "output_tokens": 300}):
                await main._drain_jobs(grace=0)
                await settle()
            with mock.patch.object(main, "stream_generate_script", second_start):
                main._resume_orphans(self.db)
                self.db.close()
                await settle()
        run(scenario())
        self.assertEqual(json.loads(self.job_row().usage), {"input_tokens": 40, "output_tokens": 300})
        gen = self.db.query(Generation).filter(Generation.type == "script").one()
        self.assertEqual(json.loads(gen.token_usage), {"input_tokens": 140, "output_tokens": 1200})

    def test_a_job_that_finishes_inside_the_grace_is_not_interrupted(self):
        self.seed_plan()
        pipeline = Pipeline(pause={"writing"})

        async def scenario():
            await self.start(pipeline, lambda r: text_of(r) != "")
            asyncio.get_running_loop().call_later(0.05, pipeline.release)
            await main._drain_jobs(grace=5)
            await settle()
        run(scenario())
        self.assertTrue(pipeline.finished)
        self.assertEqual(self.job_row().status, generation_jobs.DONE)
        self.assertEqual(self.reload_user().credits, 4)

    def interrupted_convert(self):
        """A conversion a shutdown ended while its code was being written (#264's shape)."""
        first = Pipeline(pause={"writing"})

        async def scenario():
            await self.start(first, lambda r: text_of(r) != "", action="convert", stream="stream_convert_script",
                             code="ESX = exports['es_extended']:getSharedObject()", from_framework="ESX",
                             framework="QBCore", text="keep the event names")
            await main._drain_jobs(grace=0)
            await settle()
        run(scenario())
        self.assertTrue(first.cancelled)
        return self.job_row()

    def test_a_conversion_a_shutdown_ended_is_started_again_and_delivered(self):
        """Until 2026-12-06 a conversion's code was not kept, so a deploy
        cancelled it (#264): now it is a job on record like a build."""
        row = self.interrupted_convert()
        self.assertEqual((row.kind, row.status), ("convert", generation_jobs.INTERRUPTED))
        self.assertEqual(self.reload_user().credits, 4)                      # still held
        self.assertEqual(chat_store.running_message(self.thread()).kind, "pending")
        seen = {}

        async def again(code, from_framework, to_framework, model=None, note="", credits=None, in_parts=False, cap_usd=None):
            seen.update(code=code, frameworks=(from_framework, to_framework), note=note, credits=credits,
                        in_parts=in_parts)
            async for event in Pipeline().events():
                yield event
        started, _ = self.resume(stream="stream_convert_script", pipeline=mock.Mock(events=again))
        self.assertEqual(started, 1)
        self.assertEqual(seen, {"code": "ESX = exports['es_extended']:getSharedObject()",
                                "frameworks": ("ESX", "QBCore"), "note": "keep the event names", "credits": 1,
                                "in_parts": False})
        gen = self.db.query(Generation).filter(Generation.type == "convert").one()
        self.assertEqual(gen.credits_charged, 1)
        self.assertEqual(self.reload_user().credits, 4)                      # charged once, by the first hold
        self.assertEqual(self.thread()[-1].kind, "convert")
        row = self.job_row()
        self.assertEqual((row.status, row.attempts), (generation_jobs.DONE, 1))
        self.assertIsNone(row.spec)                                          # the code is not kept after the run

    def test_a_fix_a_shutdown_ended_is_cancelled_refunded_and_says_why(self):
        """A fix's files are not kept, so it cannot start again: the thread
        says the server restarted — never that the connection closed."""
        import test_fix_chat as tf
        pipeline = Pipeline(pause={"writing"})
        files = [{"name": f["name"], "content": f["content"]} for f in tf.fixture_files()]

        async def scenario():
            await self.start(pipeline, lambda r: text_of(r) != "", action="fix", stream="stream_fix_script",
                             framework="QBCore", expected_credits=1, files=files, other_files=[],
                             error_text=tf.CONSOLE, source_name="qb-broken-shop.zip", text="")
            await main._drain_jobs(grace=0)
            await settle()
        run(scenario())
        self.assertTrue(pipeline.cancelled)
        self.assertEqual(self.reload_user().credits, 5)
        last = self.thread()[-1]
        self.assertEqual((last.kind, last.content), ("error", main._RESTARTED_TEXT))
        self.assertIsNone(self.job_row())                                    # nothing on record to start again

    def test_a_job_whose_process_stopped_beating_is_taken_over(self):
        """The process was killed: nothing marked the job, but its beat stopped."""
        row = self.interrupted_build()
        stale = datetime.utcnow() - generation_jobs.STALE_AFTER - timedelta(seconds=5)
        self.db.query(GenerationJob).filter(GenerationJob.id == row.id).update(
            {"status": generation_jobs.RUNNING, "runner": "a-process-that-is-gone", "heartbeat_at": stale})
        self.db.commit()
        started, pipeline = self.resume()
        self.assertEqual(started, 1)
        self.assertTrue(pipeline.finished)
        row = self.job_row()
        self.assertEqual((row.status, row.runner, row.attempts), (generation_jobs.DONE, generation_jobs.RUNNER, 1))

    def test_a_job_another_process_is_still_running_is_left_alone(self):
        row = self.interrupted_build()
        self.db.query(GenerationJob).filter(GenerationJob.id == row.id).update(
            {"status": generation_jobs.RUNNING, "runner": "the-old-instance-still-draining",
             "heartbeat_at": datetime.utcnow() - timedelta(seconds=20)})
        self.db.commit()
        started, pipeline = self.resume()
        self.assertEqual(started, 0)
        self.assertFalse(pipeline.finished)
        self.assertEqual(self.job_row().runner, "the-old-instance-still-draining")

    def test_a_job_alive_in_this_process_is_never_started_twice(self):
        self.seed_plan()
        pipeline = Pipeline(pause={"writing"})

        async def scenario():
            await self.start(pipeline, lambda r: text_of(r) != "")
            # Its beat is late (the loop was busy): its row looks orphaned.
            self.db.query(GenerationJob).update(
                {"heartbeat_at": datetime.utcnow() - generation_jobs.STALE_AFTER - timedelta(seconds=5)})
            self.db.commit()
            with mock.patch.object(main, "stream_generate_script", Pipeline().events) as _:
                started = main._resume_orphans(self.db)
            self.db.close()
            pipeline.release()
            await settle()
            return started
        self.assertEqual(run(scenario()), 0)
        self.assertEqual(self.db.query(Generation).filter(Generation.type == "script").count(), 1)

    def test_two_processes_cannot_both_take_it(self):
        row = self.interrupted_build()
        seen_by_both = self.db.query(GenerationJob).filter(GenerationJob.id == row.id).one()
        self.db.expunge(seen_by_both)
        self.assertTrue(generation_jobs.claim(self.db, seen_by_both))
        self.assertFalse(generation_jobs.claim(self.db, seen_by_both))       # the same look at it, a moment later
        self.assertEqual(self.job_row().attempts, 1)

    def test_interrupted_twice_it_is_given_back(self):
        self.interrupted_build()
        again = Pipeline(pause={"writing"})

        async def second_shutdown():
            with mock.patch.object(main, "stream_generate_script", again.events):
                main._resume_orphans(self.db)
                self.db.close()
                for _ in range(50):
                    await asyncio.sleep(0)
                await main._drain_jobs(grace=0)
                await settle()
        run(second_shutdown())
        self.assertTrue(again.cancelled)
        self.assertEqual(self.job_row().status, generation_jobs.INTERRUPTED)
        started, third = self.resume()
        self.assertEqual(started, 0)                                         # MAX_RESUMES: not a third start
        self.assertFalse(third.finished)
        self.assertEqual(self.reload_user().credits, 5)                      # the hold went back
        self.assertEqual(self.db.query(CreditHold).one().status, "released")
        last = self.thread()[-1]
        self.assertEqual((last.kind, last.content), ("error", main._JOB_GAVE_UP_TEXT))
        self.assertEqual(self.job_row().status, generation_jobs.FAILED)

    def test_a_hold_given_back_goes_back_in_its_own_unit(self):
        """A credits-v2 hold given back after the switch: as many credits as it
        took, never that many old credits times the switch's factor."""
        self.interrupted_build()
        self.db.query(CreditHold).update({"unit": 2})
        self.db.commit()
        self.db.query(GenerationJob).update({"attempts": generation_jobs.MAX_RESUMES})
        self.db.commit()
        live = main.pricing.credits_v2_live()
        main.pricing.set_credits_v2_live(True)
        try:
            with mock.patch.object(main.credits_v2, "_factor", 10):   # one old credit became ten
                started, _ = self.resume()
        finally:
            main.pricing.set_credits_v2_live(live)
        self.assertEqual(started, 0)
        self.assertEqual(self.reload_user().credits, 5)
        self.assertEqual(self.db.query(CreditHold).one().status, "released")

    def test_a_job_whose_outcome_is_already_in_the_thread_is_not_started(self):
        """It ended between saving its build and settling its row."""
        row = self.interrupted_build()
        chat_store.resolve_pending(self.db, row.pending_message_id, "error", "it failed")
        self.db.commit()
        started, pipeline = self.resume()
        self.assertEqual(started, 0)
        self.assertFalse(pipeline.finished)
        self.assertEqual(self.job_row().status, generation_jobs.DONE)

    def test_a_deleted_chat_or_account_starts_nothing_and_gets_its_hold_back(self):
        row = self.interrupted_build()
        self.db.query(ChatMessage).filter(ChatMessage.conversation_id == self.cid).delete()
        self.db.commit()
        started, pipeline = self.resume()
        self.assertEqual(started, 0)
        self.assertFalse(pipeline.finished)
        self.assertEqual(self.reload_user().credits, 5)                      # nobody settled the hold: it goes back
        self.assertEqual(self.db.query(CreditHold).one().status, "released")
        row = self.job_row()
        self.assertEqual((row.status, row.spec), (generation_jobs.DONE, None))

    def test_deleting_an_account_deletes_its_jobs(self):
        import inspect
        self.assertIn("db.query(GenerationJob).filter(GenerationJob.user_id == user_id).delete",
                      inspect.getsource(main))

    def test_only_live_jobs_are_said_alive(self):
        row = self.interrupted_build()
        old = datetime.utcnow() - timedelta(hours=1)
        self.db.query(GenerationJob).filter(GenerationJob.id == row.id).update(
            {"status": generation_jobs.RUNNING, "runner": generation_jobs.RUNNER, "heartbeat_at": old})
        self.db.commit()
        self.assertEqual(generation_jobs.beat(self.db, []), 0)
        self.assertEqual(self.job_row().heartbeat_at, old)
        self.assertEqual(generation_jobs.beat(self.db, [row.id]), 1)
        self.db.commit()
        self.assertGreater(self.job_row().heartbeat_at, old)

    def test_a_drain_lets_go_of_the_readers_first(self):
        self.seed_plan()
        pipeline = Pipeline(pause={"writing"})

        async def scenario():
            await self.start(pipeline, lambda r: text_of(r) != "")
            got = []

            async def read():
                async for item in generation_jobs.get(self.cid).follow():
                    got.append(item)
            reader = asyncio.ensure_future(read())
            await asyncio.sleep(0)
            asyncio.get_running_loop().call_later(0.05, pipeline.release)
            await main._drain_jobs(grace=5)
            await asyncio.wait_for(reader, 5)
            await settle()
            return got
        got = run(scenario())
        self.assertNotIn('"done"', "".join(got))                  # it was let go before the build ended…
        self.assertTrue(pipeline.finished)                         # …which finished in the grace all the same
        self.assertEqual(self.thread()[-1].kind, "build")

    def test_the_app_drains_its_jobs_on_shutdown_and_runs_the_loop(self):
        import inspect
        source = inspect.getsource(main.lifespan)
        self.assertIn("_job_loop()", source)
        self.assertIn("await _drain_jobs()", source)
        self.assertLess(source.index("await _drain_jobs()"), source.index("sweeper.cancel()"))


async def _idle():
    await asyncio.Event().wait()


class ShutdownBeatTest(JobBase):
    """Audit 2026-12-09 (H1): the shutdown stopped the job loop — the only
    thing that beats — before it drained, so a build still running 90 s into
    the drain looked orphaned, and the new instance started it a second time
    while the old one finished it. A draining process keeps beating its own
    jobs, and a closing one never takes over anyone's."""

    def setUp(self):
        super().setUp()
        self.clock = [datetime.utcnow()]
        bind = self.db.get_bind()
        self.sessions = sessionmaker(bind=bind)
        for patcher in (
            mock.patch.object(generation_jobs, "utcnow", lambda: self.clock[0]),
            mock.patch.object(generation_jobs, "HEARTBEAT_SECONDS", 0.01),
            mock.patch.object(main, "SessionLocal", self.sessions),
            # The app's other loops and its start-up writes are not what this is about.
            mock.patch.multiple(main, create_tables=lambda: None, _credits_v2_once=lambda: False,
                                _credits_v2_loop=_idle, _image_sweeper=_idle, _hold_sweeper=_idle,
                                _retention_loop=_idle, _lead_email_loop=_idle, _lifecycle_email_loop=_idle,
                                _note_shutdown_signal=lambda: None),
            mock.patch.object(main.resend_contacts, "enabled", lambda: False),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def orphan_of_another_process(self):
        """A job another process left (its outcome is in no thread): taken over, it would end DONE."""
        db = self.sessions()
        row = GenerationJob(user_id=self.user_id, conversation_id=self.cid, kind="build",
                            status=generation_jobs.INTERRUPTED, runner="a-process-that-is-gone",
                            heartbeat_at=self.clock[0] - timedelta(hours=1), attempts=0, spec=None)
        db.add(row)
        db.commit()
        job_id = row.id
        db.close()
        return job_id

    def row(self, job_id):
        db = self.sessions()
        try:
            return db.get(GenerationJob, job_id)
        finally:
            db.close()

    def shut_down(self, pipeline, drain_seconds, during=None):
        """Start the app, start a build, then shut the app down while the
        build is paused in its writing; `during(job_id, signal_at)` runs
        alongside the drain. Returns the job's id."""
        self.seed_plan()

        async def scenario():
            with mock.patch.object(generation_jobs, "DRAIN_SECONDS", drain_seconds):
                life = main.lifespan(main.app)
                await life.__aenter__()
                await self.start(pipeline, lambda r: text_of(r) != "")
                job_id = self.job_row().id
                beside = asyncio.ensure_future(during(job_id, self.clock[0])) if during else None
                await life.__aexit__(None, None, None)            # the shutdown: drain, then stop
                if beside is not None:
                    await beside
                await settle()
                return job_id
        return run(scenario())

    def test_a_draining_process_keeps_beating_its_running_job(self):
        pipeline = Pipeline(pause={"writing"})
        seen = []

        async def watch(job_id, signal_at):
            # Four virtual minutes of drain in eight steps, then the build finishes.
            for _ in range(8):
                await asyncio.sleep(0.06)
                self.clock[0] += timedelta(seconds=30)
                await asyncio.sleep(0.04)              # the loop beats on the new clock
                db = self.sessions()
                try:
                    listed = job_id in [r.id for r in generation_jobs.orphans(db, now=self.clock[0])]
                    beat = db.get(GenerationJob, job_id).heartbeat_at
                finally:
                    db.close()
                seen.append((self.clock[0] - signal_at, listed, beat))
            pipeline.release()
        job_id = self.shut_down(pipeline, 60.0, during=watch)
        late = [listed for left, listed, _ in seen if timedelta(minutes=2) <= left <= timedelta(minutes=4)]
        self.assertEqual(late, [False] * 5)                         # never anyone's orphan
        self.assertGreater(seen[-1][2], seen[0][2])                 # it kept beating
        self.assertTrue(pipeline.finished)                          # …and finished in the drain
        self.assertEqual(self.row(job_id).status, generation_jobs.DONE)
        self.assertEqual(self.db.query(Generation).filter(Generation.type == "script").count(), 1)

    def test_a_job_the_drain_gives_up_on_is_interrupted_and_started_once_more(self):
        first = Pipeline(pause={"writing"})
        job_id = self.shut_down(first, 0.05)
        self.assertTrue(first.cancelled)
        self.assertEqual(self.row(job_id).status, generation_jobs.INTERRUPTED)
        generation_jobs._CLOSING[0] = False                         # the next process
        again = Pipeline()

        async def next_process():
            with mock.patch.object(main, "stream_generate_script", again.events):
                db = self.sessions()
                started = main._resume_orphans(db)
                db.close()
                await settle()
            return started
        self.assertEqual(run(next_process()), 1)
        self.assertTrue(again.finished)
        row = self.row(job_id)
        self.assertEqual((row.status, row.attempts), (generation_jobs.DONE, 1))

    def test_a_closing_process_takes_over_no_orphan(self):
        async def scenario():
            generation_jobs.release_followers()        # what the SIGTERM handler does
            loop = asyncio.ensure_future(main._job_loop())
            job_id = self.orphan_of_another_process()
            await asyncio.sleep(0.1)                   # several passes of the loop
            loop.cancel()
            await asyncio.gather(loop, return_exceptions=True)
            return job_id
        row = self.row(run(scenario()))
        self.assertEqual((row.status, row.runner, row.attempts),
                         (generation_jobs.INTERRUPTED, "a-process-that-is-gone", 0))

    def test_an_open_process_still_takes_one_over(self):
        async def scenario():
            loop = asyncio.ensure_future(main._job_loop())
            job_id = self.orphan_of_another_process()
            await asyncio.sleep(0.1)
            loop.cancel()
            await asyncio.gather(loop, return_exceptions=True)
            return job_id
        row = self.row(run(scenario()))
        self.assertEqual((row.status, row.runner, row.attempts), (generation_jobs.DONE, generation_jobs.RUNNER, 1))


if __name__ == "__main__":
    unittest.main()
