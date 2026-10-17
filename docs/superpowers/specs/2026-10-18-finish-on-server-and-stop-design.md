# A turn finishes on the server, and a Stop button — design

Date: 2026-10-18 · Branch: `feature/finish-on-server-stop` · Status: approved by the owner in chat

Part 1 of 2. Part 2 (a size check before a Standard build, and copy that says
what each tier is for) gets its own spec.

## Why

The owner's report: "people send heavy builds to Standard and it stops in the
middle". Production data (every `script` generation since 2026-09-30, the chat's
error messages and the visit journeys around them) says most of those are not
the model running out of tokens:

- 16 error messages in chats since 2026-09-30. **9 are "The connection closed
  before this finished, so it was cancelled."** — on Standard and RPForge 2.0,
  for short requests too (two of ~75 characters, 2026-10-16 and 2026-10-17).
  Only one Standard build hit the output budget since it became 32768 tokens
  (2026-10-05): a ~20-file resource from an 11 000-character plan.
- In every case the journeys can show (4 of 4), the tab's last heartbeat — sent
  on `visibilitychange` to hidden, `lib/presence.ts` — reached the server within
  0.1 s of the moment the server saw the stream's client go. In one the same tab
  came back two minutes later (a phone switching apps); in the others it never
  came back (closed), once 5 s after "Build from plan".
- Nothing in the page leaves or reloads it during a turn, and `streamSSE` has no
  timeout or abort. The server did what `_sse_response` was built to do: a client
  that leaves before the commit point cancels the run and is refunded.

So the rule itself hurts: on a phone nobody waits two to five minutes without
switching apps, and the streaming row's "closing the tab cancels it" goes unread.

## The new rule

**A turn the server accepted runs to its end on the server, whether or not its
page is still there.** Its outcome lands in the chat thread; a paid turn is
charged only when delivered (unchanged); a failure is refunded to the bucket it
came from (unchanged). **Stop** is the only way to cancel a running turn, and
only while its code is still being written.

Applies to every chat turn: build (Generate, Update, rebuild from plan), convert,
fix, and the free plan.

## Backend

### Paid streams (`main._sse_response`, `_relay_events`, `_Relay`)

- `_relay_events`' `finally` no longer cancels the pipeline task when the body is
  closed (client gone). It logs `"%s stream: client left, finishing on the
  server"` and marks the relay gone, after which the pipeline's `send()` drops
  events instead of queueing them (nobody reads the queue; a whole draft would
  otherwise sit in memory until the run ends).
- The commit point stays: `('committed', None)` is still yielded, the client
  still gets `{"type": "committed"}`, and the newest chunk is still held back
  until the next one or the commit point. It now decides only whether **Stop**
  is still allowed (see below) and what the streaming row says.
- A run's pipeline task is registered in a process-local registry
  `_RUNS: dict[int, _Run]` keyed by the chat placeholder's message id (new
  `_sse_response(..., run_id=pending_id)` argument; `None` for the legacy non-chat
  streams, which are not registered and cannot be stopped). `_Run` holds the task,
  the `committed` getter and a `stop_requested` flag; the task's done callback
  removes the entry.
- `pipeline`'s `CancelledError` branch distinguishes:
  - **Stop** (`stop_requested`): `abandon()` — refund to the hold's bucket, 0-credit
    row with the spend so far — then `on_abort(STOPPED_TEXT)`, and the client (if
    still there) gets a final `{"type": "error", "message": STOPPED_TEXT,
    "chat_message": …}` and the stream ends normally.
  - **Anything else** — only a forced server shutdown can cancel the task now —
    `abandon()` + `on_abort(SHUTDOWN_TEXT)`, and the cancellation propagates as
    today.
- `_Relay.aclose()` on a body never read (Starlette cancelled the response before
  it asked for a first event): nothing ran, so it still refunds (`never_started`),
  now with `NEVER_STARTED_TEXT`. Starting the run there instead is not worth it:
  it is a window of milliseconds.
- `_chat_on_abort(db, pending_id, user_id)` returns a hook `abort(text)` that
  resolves the placeholder as an error with `text` and returns
  `{"chat_message": …}` like `_chat_on_finish`.
- Texts (`main.py`):
  - `STOPPED_TEXT` = "Stopped. Nothing was charged."
  - `SHUTDOWN_TEXT` = "The server restarted before this finished, so it was cancelled. No credits were charged."
  - `NEVER_STARTED_TEXT` = "The connection closed before this started, so it was cancelled. No credits were charged."
  - `_CANCELLED_TEXT` goes.
- A SIGTERM stays graceful (uvicorn waits for open streams); a run whose client
  left has no open stream any more, so a deploy's shutdown can cancel it — that is
  the `SHUTDOWN_TEXT` path, refunded. A SIGKILL mid-run keeps today's known limit
  (the hold stays, the placeholder goes stale after `PENDING_STALE_AFTER`).

### The free plan (`_chat_plan`, `_chat_plan_sse`)

- `_chat_plan` writes a pending placeholder (`chat_store.add_pending(db, conv.id,
  "plan")`) after the user's message and before streaming, like a build.
- `_chat_plan_sse` becomes a pipeline task of its own on `_stream_session(db)`
  (the request's session closes when the response ends), relayed the same way, and
  registered in `_RUNS` under the placeholder's id. It resolves the placeholder in
  place: kind `plan` with the plan on success; kind `error` with the failure text
  otherwise (an unstarted outage still deletes its `chat_plan` row and says it
  doesn't count; `_drop_edit` still runs for a revision that brought no plan).
- A client that leaves no longer ends the plan: it finishes and lands in the
  thread. `_PLAN_LEFT_TEXT` goes. Stop on a plan: "Stopped. Plans are free —
  nothing was charged, but it counts toward today's free plans." (the call was
  made; same cap rule as a plan left today). A plan has no commit point: Stop is
  allowed until it ends. Server shutdown: "The server restarted before this plan
  finished. Plans are free — nothing was charged."
- Spend is recorded on every outcome, as today.

### Stop endpoint

`POST /chat/conversations/{conversation_id}/stop` (POST: CORS has no PUT; the CSRF
origin guard applies). `get_current_user` + ownership (404 otherwise, like every
`/chat` route). No body.

- No running placeholder in the thread (`chat_store.running_message`) → 409
  `not_running`: "Nothing is running in this chat."
- Placeholder running but not in `_RUNS` (another process, or it ended a moment
  ago) → 409 `not_running`, same text plus "Reload to see its result."
- Paid run past its commit point → 409 `already_written`: "The code is already
  written — it's being checked now and will be saved in this chat. It's charged
  only if it's delivered."
- Otherwise: set `stop_requested`, `task.cancel()`, return `{"stopped": true}`.
  The outcome (refund, thread message) is written by the run itself.

Assumption, written next to `_RUNS`: Render runs one uvicorn process. With more
workers a Stop could reach a process that does not hold the run (`not_running`);
the fix then is a stop flag in the DB that the run polls.

### Busy guard and the pending message

- `running_message` now also finds a plan's placeholder. The busy guard (409
  `busy`, before any hold) applies to **every** action, plans included, while
  anything is running in the thread. Its message names what is running ("A plan /
  build / conversion / fix is still running in this chat — it will appear here
  when it finishes.").
- `GET /chat/conversations/{id}` adds to a pending message `action` (its content:
  `plan|build|convert|fix`) and `stoppable` (registered in `_RUNS` here and, for
  a paid run, not past its commit point). `chat_store.serialize_message` stays
  unaware of the registry; `main.py` adds the two fields.
- `chat_store.STALE_PENDING_TEXT` gets a plan variant ("This plan never
  finished — the server restarted while it was running. Plans are free.").

## Frontend

- **Stop button** on the live streaming row (`MessageList`) while the turn is a
  plan, or a paid turn before its `committed` event; on a pending message from the
  server while `stoppable`. It posts the stop (`lib/chat.ts` `stopTurn(id)`),
  disables itself, and on 409 shows the server's message as a toast. The live
  turn then ends with its error event carrying the "Stopped" message, so
  `run()`'s normal path shows it; for a pending message the page re-reads the
  thread.
- **Copy** (`lib/turn.ts` `streamStatus`):
  - before the commit point: "…You can keep using the site, switch apps or close
    this tab: it finishes on the server and the result is saved in this chat.
    It's charged only if it's delivered. Stop cancels it while the code is still
    being written — nothing is charged then."
  - after it: as today, minus the cancel sentence; no Stop.
  - plan: "You can close this tab — the plan is saved in this chat."
- **Lost stream** (`lib/turn.ts`): `lostNotice(paid)` → "Connection lost. It
  keeps running on the server and shows up in this chat." for every turn (a plan
  too); `turnNotice` keeps "never reached the server" for a turn the server has
  nothing for — a plan included, since a plan now has a placeholder too.
- **Returning to the tab**: on `visibilitychange` to visible, when no turn is in
  flight, the page re-reads the open thread (a re-read that failed while the tab
  was in the background had left it on the lost notice until a reload). The
  existing poll (`RUNNING_POLL_MS`) then follows a pending message to its outcome.
- The pending row says what is running ("Writing a plan…", "Generating your
  script…", …) and that it shows up here when it finishes.
- `i18n.tsx` `chat.stayOnPage` (EN and BG) says the same as the new note.
- Comments that say "leaving no longer cancels it" (`MessageList.tsx`,
  `liveStream.ts`, `turn.ts`, `ScriptForge.tsx`) are rewritten.

## Not changing

- Charging: held up front, kept only when delivered, refunded to its bucket on
  any failure — trial included.
- The commit point marker, the held-back newest chunk, the single correction
  retry, verification, `on_finish`.
- Exposure: Stop just before the commit point hands the user all but the newest
  chunk of the draft, refunded — exactly what closing the tab at that moment does
  today. Not widened.
- The legacy non-chat streams (`/generate/script/stream`, `/convert/stream`; the
  frontend does not call them) follow the new rule (finish, saved to the account
  history, charged when delivered) and have no Stop.
- Deploy, pricing, the size of anything.

## Tests

Changed (they encode "leaving before the commit point cancels and refunds"):

- `test_streaming.py`: `CommitPointTest.test_leaving_while_the_code_is_written_cancels_and_refunds`
  → the run finishes and is charged once; `LeftMidSendTest` → same through the
  real response; `test_a_client_gone_before_the_first_event_is_refunded` stays
  (never started) with the new text.
- `test_chat.py`: `ChatCommitPointTest.test_leaving_while_the_code_is_written_cancels_the_build`,
  `test_the_refund_is_in_before_the_thread_says_cancelled`,
  `test_disconnect_mid_build_refunds_and_clears_the_placeholder` → the build lands
  in the thread, charged once; `PlanOutcomeTest.test_a_plan_left_mid_stream_says_so_in_the_thread`
  and `PlanSpendTest.test_a_plan_left_mid_stream_records_what_was_spent` → the plan
  lands, its spend recorded; `test_plan_disconnect_still_counts_against_daily_cap`
  keeps its point.
- `test_trial_credits.py`: `test_stream_disconnect_refunds_the_trial_bucket` → a
  left run that is delivered keeps the trial charge; a Stop refunds the trial bucket.

New:

- Stop before the commit point: model call cancelled, hold refunded (paid and
  trial buckets), 0-credit row with the spend, thread says "Stopped", the live
  client gets the error event with `chat_message`.
- Stop after the commit point: 409 `already_written`, the run finishes and is
  charged once.
- Stop a plan: refunded nothing (free), counts toward the caps, thread says so.
- Stop on another user's chat → 404; with nothing running → 409 `not_running`;
  a placeholder not in `_RUNS` → 409 `not_running`.
- A left run's events are dropped, not queued.
- The busy guard refuses a plan while a build runs and a build while a plan runs.
- `GET /chat/conversations/{id}`: `action` and `stoppable` on a pending message,
  `stoppable` false once committed.
- Server shutdown (task cancelled without Stop): refunded, `SHUTDOWN_TEXT`.
- Frontend (`tests/turn.test.mjs`): the new `streamStatus` notes, `lostNotice`,
  `turnNotice` for a plan with a placeholder.
- `manual_run_fake_chat_server.py`: its plan stream follows the new plan
  pipeline; a walkthrough checks Stop and "close the tab, come back" by hand.

## Docs

CLAUDE.md: "Paid streams and the commit point" (the new rule, Stop, `_RUNS`, the
texts), "ScriptForge chat" (the plan placeholder, `_PLAN_LEFT_TEXT` gone, busy for
every action), the frontend paragraph on the streaming row, and the tests
paragraph for the changed suites.
