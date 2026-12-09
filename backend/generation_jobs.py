"""A paid chat run as a job of the server's own (2026-11-30).

Until now a build lived and died with the HTTP response that started it: a
client that left while the code was still being written cancelled it (refunded,
"cancelled" in the thread), and a deploy ended every run nobody was reading.
Between 10 September and 30 November 2026 that was builds #209 and #215, and
most likely #183, #195 and #201: started, paid for at the provider, delivered
to nobody.

A chat build, conversion or fix now runs as a job:

- `Job` — in this process's memory, one per conversation with a run in
  flight: the task that runs it and every event it has sent so far. The
  response that started it only reads those events (`follow`), and so does a
  client that comes back (GET /chat/conversations/{id}/stream): it gets the
  events from the start — or from the one it had (`after`) — and then the
  live ones. Nobody leaving ends the run. Only `stop` does (POST
  /chat/conversations/{id}/stop, the page's Stop button), and only before the
  commit point: until the code is written a stopped run is cancelled and
  refunded like a closed tab used to be; after it, the checks finish and it is
  charged only if delivered.

- `GenerationJob` (models.py) — the same job on record, so it outlives the
  process: what it needs to start again (`spec`), who is running it (`runner`,
  this process's id) and when that process last said so (`heartbeat_at`). A
  deploy waits for running jobs (main.lifespan, DRAIN_SECONDS); one still
  running then is marked `interrupted`, its credit hold and its place in the
  thread kept, and the next process starts it again from its spec — as it
  does a job whose runner stopped beating (`STALE_AFTER`: the process was
  killed). A job is started again at most MAX_RESUMES times; after that it
  fails like any run: the hold goes back and the thread says so.

Pure of FastAPI: main.py owns the endpoints and what a run does.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from models import GenerationJob

logger = logging.getLogger("rpforge")

# This process, as a job's `runner`.
RUNNER = f"{os.getpid()}-{secrets.token_hex(6)}"

# An SSE comment while a job has nothing to send (a proxy ends a silent
# response; main._SSE_KEEP_ALIVE_SECONDS is the same clock).
KEEP_ALIVE = ": keep-alive\n\n"
KEEP_ALIVE_SECONDS = 20.0
# A finished job stays readable this long, for a client that reconnects just
# as it ends: after that the thread itself has the outcome.
LINGER_SECONDS = 60.0

# How often a process says its jobs are alive, and how long without a beat
# before another process may take a job over. A deploy's old instance keeps
# beating while it drains (main.lifespan stops the loop only after the drain),
# so the new one leaves its jobs alone; closing, it takes over no one's.
HEARTBEAT_SECONDS = 15.0
STALE_AFTER = timedelta(seconds=90)
# How long a shutdown waits for running jobs before it marks them
# interrupted. Render sends SIGTERM and kills after maxShutdownDelaySeconds
# (render.yaml, 300): this leaves room for uvicorn's own shutdown around it.
DRAIN_SECONDS = float(os.getenv("JOB_DRAIN_SECONDS", "240"))
# A job is started again at most this many times (each start is paid for).
MAX_RESUMES = 1

RUNNING, INTERRUPTED, DONE, FAILED, CANCELLED = "running", "interrupted", "done", "failed", "cancelled"


class Busy(RuntimeError):
    """start() under a key whose job is still running."""


class Job:
    """One run in this process: its events so far, and the task writing them."""

    def __init__(self, key, job_id: Optional[int] = None, user_id: Optional[int] = None):
        self.key = key
        self.id = job_id
        # Whose run it is: the key is a conversation id, and SQLite gives a
        # deleted chat's id to the next one created — someone else's, maybe.
        self.user_id = user_id
        self.events: "list[str]" = []
        self.done = False
        self.committed = False
        self.interrupted = False   # a shutdown is ending it
        self.resumable = False     # it has a spec on record: interrupted, it starts again elsewhere
        self.stopped = False       # its owner stopped it (Job.stop)
        self.task: "Optional[asyncio.Task]" = None
        self._tick = asyncio.Event()

    @property
    def ended(self) -> bool:
        """Nothing of it runs any more: it finished, its task is over, or it
        never got one (main._sse_response gives a job its task in the same
        synchronous step that starts it, so a job without one is a start that
        raised before its run began)."""
        return self.done or self.task is None or self.task.done()

    def publish(self, *items: str) -> None:
        if not items:
            return
        self.events.extend(items)
        self._wake()

    def finish(self) -> None:
        self.done = True
        self._wake()

    def _wake(self) -> None:
        tick, self._tick = self._tick, asyncio.Event()
        tick.set()

    async def follow(self, after: int = 0):
        """Every event from number `after` on, then the live ones until the
        job ends, with a keep-alive comment while it is silent. Leaving it
        ends nothing. It ends early when the process is told to stop
        (release_followers): the job goes on, and the reader comes back to it
        — here if it finishes in the shutdown's grace, else on the next
        process."""
        at = max(0, after)
        while True:
            while at < len(self.events):
                yield self.events[at]
                at += 1
            if self.done or _CLOSING[0]:
                return
            tick = self._tick
            try:
                await asyncio.wait_for(tick.wait(), KEEP_ALIVE_SECONDS)
            except asyncio.TimeoutError:
                yield KEEP_ALIVE

    def stop(self) -> bool:
        """Its owner stops it. True when it was still before the commit point
        and is being cancelled (refunded by its own cleanup); False when the
        code is written — it finishes — or it has ended."""
        if self.done or self.committed or self.task is None or self.task.done():
            return False
        self.stopped = True
        self.task.cancel()
        return True


_JOBS: "dict[object, Job]" = {}
# The process was told to stop: nobody new is kept reading, so the server can
# close its connections and get to the jobs themselves (main._drain_jobs).
_CLOSING = [False]


def closing() -> bool:
    """The process was told to stop (release_followers has run)."""
    return _CLOSING[0]


def release_followers() -> None:
    """End every open follow (not the jobs). A server waits for its open
    responses before it runs its own shutdown: a reader of a twenty-minute
    build would hold it until the platform killed the process, and the job
    would die unmarked."""
    _CLOSING[0] = True
    for job in list(_JOBS.values()):
        job._wake()


def start(key, job_id: Optional[int] = None, user_id: Optional[int] = None) -> Job:
    """A new job under `key` (a conversation). One still running there is
    never replaced: Busy (the endpoint answers `busy` before its hold; until
    2026-12-09 two turns sent at once both started and the second's job took
    the first's place, its Stop and its readers)."""
    old = _JOBS.get(key)
    if old is not None and not old.ended:
        raise Busy(f"a job is still running under {key!r}")
    job = Job(key, job_id, user_id)
    _JOBS[key] = job
    return job


def get(key) -> Optional[Job]:
    return _JOBS.get(key)


def running() -> "list[Job]":
    return [j for j in _JOBS.values() if not j.done]


def forget_later(job: Job, delay: float = LINGER_SECONDS) -> None:
    """Drop a finished job from the registry after `delay`, unless a newer one
    took its key."""
    def drop():
        if _JOBS.get(job.key) is job:
            del _JOBS[job.key]
    try:
        asyncio.get_running_loop().call_later(delay, drop)
    except RuntimeError:  # no loop (a test calling it synchronously)
        drop()


# ── On record ─────────────────────────────────────────────────────────────────

def utcnow() -> datetime:
    return datetime.utcnow()


def record(db: Session, user_id: int, conversation_id: int, kind: str, spec: Optional[dict],
           pending_message_id: Optional[int] = None, hold_id: Optional[int] = None) -> GenerationJob:
    """A running job's row. `spec` None: a job that cannot be started again (a
    fix carries the user's own files, which are not kept)."""
    row = GenerationJob(user_id=user_id, conversation_id=conversation_id, kind=kind, status=RUNNING, runner=RUNNER,
                        heartbeat_at=utcnow(), attempts=0, spec=json.dumps(spec) if spec is not None else None,
                        pending_message_id=pending_message_id, hold_id=hold_id)
    db.add(row)
    db.flush()
    return row


def settle(db: Session, job_id: Optional[int], status: str, generation_id: Optional[int] = None) -> None:
    """A job that ended — delivered, failed or cancelled — or was interrupted
    by a shutdown. Only its runner settles it."""
    if job_id is None:
        return
    values = {"status": status, "heartbeat_at": utcnow()}
    if status != INTERRUPTED:
        # It will not be started again: what it would have needed for that —
        # the plan it was built from — is not kept a second time.
        values.update(finished_at=utcnow(), spec=None)
    if generation_id is not None:
        values["generation_id"] = generation_id
    db.query(GenerationJob).filter(GenerationJob.id == job_id, GenerationJob.runner == RUNNER,
                                   GenerationJob.status == RUNNING).update(values, synchronize_session=False)


def beat(db: Session, job_ids: "list[int]", now: Optional[datetime] = None) -> int:
    """These jobs — the ones alive in this process — are alive. Only those: a
    row whose job died without settling it goes stale like any orphan."""
    if not job_ids:
        return 0
    return (db.query(GenerationJob)
            .filter(GenerationJob.id.in_(job_ids), GenerationJob.runner == RUNNER, GenerationJob.status == RUNNING)
            .update({"heartbeat_at": now or utcnow()}, synchronize_session=False))


def orphans(db: Session, now: Optional[datetime] = None) -> "list[GenerationJob]":
    """Jobs nobody is running: interrupted by a shutdown, or running under a
    process that stopped beating (the caller leaves out the ones alive in its
    own memory)."""
    now = now or utcnow()
    return (db.query(GenerationJob)
            .filter((GenerationJob.status == INTERRUPTED)
                    | ((GenerationJob.status == RUNNING) & (GenerationJob.heartbeat_at < now - STALE_AFTER)))
            .order_by(GenerationJob.id).all())


def claim(db: Session, row: GenerationJob, now: Optional[datetime] = None) -> bool:
    """Take an orphaned job over, once: one conditional UPDATE on the runner
    and beat it was seen with, so two processes starting together cannot both
    start it again. Counts the start in `attempts`."""
    now = now or utcnow()
    taken = (db.query(GenerationJob)
             .filter(GenerationJob.id == row.id, GenerationJob.runner == row.runner,
                     GenerationJob.status == row.status, GenerationJob.heartbeat_at == row.heartbeat_at)
             .update({"runner": RUNNER, "status": RUNNING, "heartbeat_at": now,
                      "attempts": GenerationJob.attempts + 1}, synchronize_session=False))
    db.commit()
    return taken == 1


def spec_of(row: GenerationJob) -> Optional[dict]:
    try:
        spec = json.loads(row.spec) if row.spec else None
    except ValueError:
        return None
    return spec if isinstance(spec, dict) else None
