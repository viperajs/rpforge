# Abuse guard — design

Date: 2026-11-15. Branch `feature/abuse-guard` (from `origin/main` d14caef).

Owner's brief: stop users who send huge prompts (or otherwise burn the API budget)
without ever charging a failure, touching pricing or the credit logic. The owner
approved this design on 2026-11-15 with four additions (cancel limits, legacy
endpoints, conversion costs, workers) — all below.

## The endpoints that call a model

| Endpoint | What | Cost to the user | Used by the site |
|---|---|---|---|
| `POST /chat/conversations/{id}/message` `action=plan` | the Plan step (Sonnet 4.6), with screenshots | **free** (10/h, 20/day) | yes |
| same, `action=build` | build / update, with screenshots | 1 / 4 / 8 credits | yes |
| same, `action=convert` | Framework Converter | 1 / 4 credits | yes |
| same, `action=fix` | Fix my script | 1–2 / 4–6 credits by size | yes |
| `POST /generations/{id}/ui/edit` | Design mode element edit | 1 credit (a free-edit mechanism exists, 0 per generation) | yes |
| `POST /generations/{id}/ui/redesign` | Design mode new design | 2 credits | yes |
| `POST /generate/script`, `/generate/script/stream` | legacy build | 1 / 4 / 8 | no (API only) |
| `POST /generate/script/chat` | legacy multi-turn | 1 / 4 / 8; an answer that is a question is refunded, so **free** | no |
| `POST /generate/convert`, `/convert/stream`, `/generate/convert/zip` | legacy converter | 1 / 4 | no |
| `POST /generate/expand-prompt` | legacy Prompt Builder (Sonnet 4.6) | 1 | no |
| `/generate/lore`, `mission`, `npc`, `business`, `from-prompt` | local model (503 in production) | 1 | no |
| `/generate/classify`, `/generate/build-prompt` | local model (503 in production) | **free** | no |

Every failed or cancelled paid run is refunded: free to the user, real API spend to us.
`/uploads/images` and the Script Checker call no model.

## Where the guard runs

`backend/abuse_config.py` holds every threshold (env with a default, read at call time).
`backend/abuse_guard.py` holds the logic. On every endpoint above:

1. **Suspension** — `main.require_verified` (already on every model endpoint) answers 403
   for a suspended account, before anything else.
2. **Input caps** — `Admission.check_inputs(...)` at the top of the route: over the cap →
   413 `input_too_large`, nothing held, no model call. Over twice the cap → also a strike.
3. **Limits** — `Admission.admit(endpoint, kind)` right before the credit hold / model
   call, after the endpoint's own refusals (busy, price changed, plan caps…): the cancel
   limit and the budgets, then concurrency and the 10-minute window → 429.
4. The endpoint runs as before. Pricing, holds, charges and refunds are untouched.

`main.model_admission` is a yield dependency that hands the route its `Admission` and,
once the response has ended (FastAPI 0.142 runs the exit after a streaming body), ends
the call — or gives it back when the route refused with a 4xx. A paid stream keeps the
call open until its run ends (`_sse_response(admission=…)`), since a run left after its
commit point goes on on the server.

Admins skip all of it except the 413 (no strike).

## State

All shared state is in the database, so it holds across restarts and every test's fresh
database starts clean. Each admission locks the account's row first (`_account_lock`,
`SELECT … FOR UPDATE` on Postgres) and releases it with its commit or refusal, so an
account's own limits hold across workers and instances too; the per-network ones (calls
running and per 10 minutes from one IP) are exact within one process and can be passed by
requests that land on two workers at the same moment. (Until 2026-11-16 the docs claimed
every limit held across workers; two paid runs of one account could start together.)

| table | rows |
|---|---|
| `model_calls` | one per admitted model call (user, IP, endpoint, kind free/paid, started, ended) and one per request the rate window refused (`status = 'refused'`), for the strike rule. Kept 30 days. |
| `abuse_strikes` | user, IP, endpoint, reason (`oversized_input` / `rate_limited`), field, size, cap, time; the suspension it led to; cleared by an admin. |
| `account_suspensions` | user, status (`suspended` / `banned_pending_review` / `banned`), reason, start, end (NULL = until an admin decides), who created it (NULL = automatic), lifted at/by. |
| `abuse_alerts` | the admin emails sent (kind, user, detail) — dedupes the refunded-budget email. |
| `users.signup_flagged_at`, `users.signup_flag_reason` | the multi-account flag (`_migrate_abuse_guard`). |

While a call runs, its process sets `model_calls.seen_at` every
`abuse_guard.HEARTBEAT_SECONDS` (60). A call row whose run died with the process (no
`ended_at`: a deploy's SIGKILL — Render waits 300 s — or an out-of-memory kill) stops
counting `abuse_guard.SILENT_AFTER` (5 minutes) after its last beat, and no call counts
after `main.RUN_MAX_SECONDS` + 5 minutes (`RUN_TTL`). (Until 2026-11-16 only the
second rule existed: a build killed by a deploy held the account's one paid slot for up
to 50 minutes, every paid run refused with "Another run is still going".)

## 1. Input caps

Characters are code points of the trimmed text (the page counts the same way); fix code is
UTF-8 bytes. The env may set any cap below its ceiling, never above it.

| Field (`abuse_config`) | Inputs | Default | Ceiling (today's limit) |
|---|---|---|---|
| `CAP_MESSAGE_CHARS` | chat message (idea, description, change); legacy description and Prompt Builder idea | 6,000: p99 × 2, never below the longest real message — a client's spec was ~6,000 (the usage report may say more) | 6,000 |
| `CAP_PLAN_CHARS` | edited plan | 16,000 | 16,000 |
| `CAP_CONVERT_CHARS` | code to convert (paste or zip, chat and legacy) | 250,000: p99 × 2 within 150,000–250,000 — the largest real resource on file is ~140k (the usage report may lower it) | 250,000 |
| `CAP_NOTE_CHARS` | convert / fix note, legacy `features` | 2,000 | 2,000 (fix pricing) |
| `CAP_FIX_CODE_BYTES` | fix code | 250,000 | 250,000 (fix pricing) |
| `CAP_FIX_ERROR_CHARS` | fix console error | 8,000 | 8,000 (fix pricing) |
| `CAP_UI_INSTRUCTION_CHARS` | one Design mode instruction / note | 2,000 | 2,000 (UI pricing) |
| `CAP_UI_INSTRUCTIONS_CHARS` | all of a Design mode edit's instructions | 4,000 | 4,000 (UI pricing) |
| `CAP_CHAT_HISTORY_CHARS` | legacy `/generate/script/chat` history | 30,000 | 30,000 |
| `CAP_SCREENSHOT_BYTES` | one screenshot upload | 5 MB | 5 MB (peak memory measured at it) |

The fix, Design mode and screenshot caps are part of a price or a memory measurement, so
the env can only lower them. The schema bound of every capped text field is raised to the
2 MB body cap, so the route always sees an oversized field (a 422 would record no strike);
a body over 2 MB is still refused by `BodySizeLimit` before the route.

The edited plan's 400 `plan_too_long` and the fix note's 400 `fix_note_too_long` become the
same 413 `input_too_large` (the page never read those codes). Fix code over its cap keeps
`fix_input`'s own 413, which names the biggest files; the guard only records the strike.
A screenshot over a lowered `CAP_SCREENSHOT_BYTES` gets `upload_image`'s own 413, its size
rounded up and the cap down, so a size over the cap never reads as the cap. The legacy
Prompt Builder's idea keeps the 4,000 characters it had (`EXPAND_IDEA_MAX_CHARS`, passed to
`check_inputs` as `caps`): the guard holds an input lower, never higher, than before.

## 2. Budgets (24 hours, rolling)

Computed from `generations` (every outcome already records its spend in `token_usage`,
priced with `model_tiers.usage_cost_usd` × `USD_TO_EUR`):

- **free spend** = what the free budget counts: for a **never-paid account** (no paid
  purchase or plan invoice, no trial, no admin credit grant) every row charged 0 credits —
  plans, failed and cancelled runs, free Design mode edits; for a **paying account** its
  plans only (`Spend.free_counted`). A paying account's failed and cancelled runs are
  refunded paid runs with a budget of their own: until 2026-11-16 one failed RPForge 2.0
  build (~€1.20, usually our fault) paused its Plan step for a day.
- **refunded spend** = failed and cancelled paid-type runs.
- **cancels** = paid-type rows whose failure is `cancelled: …`.

| Rule | Who | Over it |
|---|---|---|
| `FREE_DAILY_BUDGET_EUR` (0.30) on free spend | everyone | free features (plan, classify, build-prompt, free Design edits) → 429 `free_budget` |
| same | **never-paid accounts** | paid-type runs too → 429 `free_budget` |
| `REFUNDED_DAILY_BUDGET_EUR` (3.00) on refunded spend | paying accounts | paid-type runs → 429 `refunded_budget`; the admins get one email per user per 24 h; no strike |
| `FREE_CANCELS_PER_DAY` (10, provisional until the usage report) on cancels | everyone | paid-type runs → 429 `cancel_limit`; no strike |

Every 429 says when it frees up (`retry_after`, the moment enough of the window has aged out)
and what it stops (`scope`): `free` (plans: a paying account's free budget), `paid` (the
runs that hold credits: `one_at_a_time`, `cancel_limit`, `refunded_budget`) or `all` (the
10-minute window, the running-call limits, and a never-paid account's free budget, which
holds both). A never-paid account's plan refusal says builds are paused too instead of
"Turn Plan off". Credits are never touched.

## 3. Rate limits

Per user and per IP (`security.client_ip`, i.e. `cf-connecting-ip` in production), from
`model_calls`:

- `RL_MODEL_MAX` (10) calls started per `RL_MODEL_WINDOW` (600 s) → 429 `rate_limited`;
- `RL_MODEL_CONCURRENT` (3) calls running at once → 429 `too_many_running`;
- `RL_PAID_CONCURRENT` (1) paid-type run at once per user (owner's addition) → 429 `one_at_a_time`.

A call the endpoint refuses after admission (402, 409…) is given back. The old per-minute
generation limiter (30 / 60) stays as the request-flood ceiling.

## 4. Strikes and suspension

- A strike: a capped field over `STRIKE_OVERSIZE_FACTOR` (2) × its cap (one strike per
  request), or every `STRIKE_RATE_LIMITED` (20)th request refused by the 10-minute window in
  `STRIKE_RATE_WINDOW` (600 s). Concurrency, budget and cancel 429s and failed builds never
  count. The page keeps its buttons disabled until `Retry-After`, so a person clicking
  cannot collect them.
- `STRIKES_TO_SUSPEND` (3) open strikes in `STRIKE_WINDOW_HOURS` (24) → suspended for
  `SUSPEND_HOURS` (24). The strikes are consumed by the suspension (a fresh start after it).
- A suspension while another one started in the last `REPEAT_SUSPENSION_DAYS` (30) →
  `banned_pending_review`, no end, until an admin decides.
- While blocked, the model endpoints answer 403 `account_suspended` / `account_under_review`
  / `account_banned` with a plain message and `ABUSE_CONTACT_URL`
  (`mailto:rpforgeai@proton.me`). Login, history, downloads, Deploy and purchases work.
- Every automatic suspension emails the admins (`ABUSE_ALERT_EMAILS`, else every admin
  account's address). Every strike is a row and a `abuse.strike` log line with user, IP,
  endpoint, field, size and time.

## 5. Multi-account

At signup (password or a new Google account), when the account is at least the
`SIGNUP_IP_FLAG_ACCOUNTS` (3)rd created from its signup IP in `SIGNUP_IP_FLAG_HOURS` (24) —
the new one counted — it is flagged for review and `_grant_signup_bonus` gives it 0. Signup
is never blocked. `unknown` / NULL IPs never match. The existing once-per-IP signup credit
rule is unchanged. `flag_signup` flushes the flag at once: the app's sessions don't
autoflush and a new Google account gets its credit in the same transaction, whose check
reads the database — until 2026-11-16 a flagged Google signup still got the credit (the
tests' sessions autoflushed; they are made like `models.SessionLocal` now).

## 6. Admin

`GET /admin/abuse` (strikes, suspensions, flagged accounts, per-user free / refunded spend,
the alerts, the settings) and `POST /admin/abuse/users/{id}/unsuspend | ban | clear-strikes`
(re-auth, `admin_actions`). The Admin panel's Abuse tab, also at `/admin/abuse`; it costs
the same few queries however many accounts it lists. Deleting an account
(`DELETE /admin/users/{id}`) deletes its calls, strikes, suspensions and alerts: SQLite
gives the next signup the same id, which had inherited the deleted account's ban.

## 7. Frontend

`GET /limits` (public) carries the caps; `lib/limits.ts` holds the same defaults (a test
keeps them equal to `abuse_config`). Every capped field shows a counter near and over its
cap and the send button is disabled over it. A guard 429 disables what its `scope` stops
until its `Retry-After` — plans, paid runs (Generate with Plan off, Convert, Fix, a plan
card's Generate) or both — and leaves the rest open (`GuardState`, `withRefusal`,
`guardFor`); a 403 disables both and shows the message with the contact link. A change
typed with Plan on never carries the plan card's unsent edit when that edit is over
`CAP_PLAN_CHARS` (`planEditTooLong`): twice over is a strike, and the composer had sent it
unchecked — three tries suspended a normal account. Fix's code and screenshots are held to
the caps in force as well (`/limits` `fix_code_bytes` and `screenshot_bytes` reach
`lib/fix.ts` `readFixZip`/`parsePastedFiles` and `lib/images.ts` `shrinkPlan`/`shrunkProblem`):
they had kept fixed 250 KB and 5 MB, so a cap lowered on the server made a normal fix a strike.

## 8. Legacy endpoints

`backend/tools/abuse_usage_report.py` counts their calls in the last 30 days. If nobody but
admins used them, they answer 410 in production (`RPFORGE_ENV` not `development`) instead
of being guarded; otherwise they are guarded like the chat. Until the report has been run they stay
guarded (`RETIRE_LEGACY_IN_PRODUCTION = False`); `LEGACY_API=off` retires them at once.

**2026-11-18:** retired in production (`RETIRE_LEGACY_IN_PRODUCTION = True`) after the security review found
that a `/generate/script/chat` answer without a resource (a "question") refunded its hold and stored nothing —
a model call outside every budget. `LEGACY_API=on` brings the endpoints back; a question is then a 0-credit
`script` row with its token usage, counted by the budgets like any run that delivered nothing.

## 9. Production

`render.yaml`: one Starter instance, `uvicorn main:app` without `--workers` (one worker
unless `WEB_CONCURRENCY` is set). The guard's state is in the database and an account's
admissions are serialized by its row lock, so its own limits would hold with more workers or
instances; the per-network limits would be approximate there, and the old per-minute
limiters stay in memory, per process.

## Tests

`tests/test_abuse_guard.py` covers every rule above with fake models (zero calls asserted)
and `tests/limits.test.mjs` the page's counters and refusals.
