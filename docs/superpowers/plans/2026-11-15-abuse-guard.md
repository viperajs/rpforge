# Abuse Guard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Input caps, free/refunded budgets, rate and concurrency limits, strikes with auto-suspension, a multi-account signup flag and an admin Abuse tab in front of every endpoint that calls a model — without touching pricing or the credit logic.

**Architecture:** `abuse_config.py` (every threshold, env with default, read at call time) + `abuse_guard.py` (DB-backed state: `model_calls`, `abuse_strikes`, `account_suspensions`, `abuse_alerts`). A yield dependency hands each model route an `Admission`; the route calls `check_inputs` first and `admit` right before the hold; a paid stream keeps the call open until its run ends.

**Tech Stack:** FastAPI 0.142 / SQLAlchemy / unittest (backend), React + TS + node --test (frontend).

**Spec:** `docs/superpowers/specs/2026-11-15-abuse-guard-design.md`

## Global Constraints

- Never touch `pricing.py`, holds, charges or refunds; credits are never removed by the system.
- Every threshold lives in `backend/abuse_config.py`, env-overridable, read at call time.
- Priced / memory-measured caps (fix, Design mode, screenshot) can only be lowered by env.
- User-facing messages: plain, calm English; every refusal says "Nothing was charged." where true.
- Failed builds never produce a strike. Admins skip everything except the 413 (no strike).
- Tests: `cd backend && for t in tests/test_*.py; do ../../../../backend/.venv/bin/python "$t"; done` (venv of the main checkout); frontend `npm test`, `npm run build`.

---

### Task 1: Config

**Files:** Create `backend/abuse_config.py`; Test `backend/tests/test_abuse_guard.py` (`ConfigTest`).

**Produces:** `Setting(env, default, kind=int|float|str, minimum=None, ceiling=None)` with `.value`; module constants for every setting in the spec; `FIELD_CAPS: dict[str, Setting]` (`message, plan, convert_code, note, fix_code, fix_error, ui_instruction, ui_instructions, chat_history, screenshot`); `limits() -> dict` (the `/limits` payload); `settings() -> dict` (the admin view).

- [ ] Tests: defaults; env override; ceiling clamps (`CAP_FIX_CODE_BYTES=999999` → 250000); garbage env → default; `minimum` respected.
- [ ] Implement, run, commit.

### Task 2: Tables

**Files:** Modify `backend/models.py` (`ModelCall`, `AbuseStrike`, `AccountSuspension`, `AbuseAlert`; `User.signup_flagged_at`, `User.signup_flag_reason`; `_migrate_abuse_guard`, called from `create_tables`), `backend/retention.py` (+ `MODEL_CALL_RETENTION` 30 days), `backend/main.py` `_retention_once`; Test `MigrationTest`, `RetentionTest`.

- [ ] Tests: migration adds the two columns to an old users table and is re-runnable; retention deletes `model_calls` older than 30 days only.
- [ ] Implement, run, commit.

### Task 3: Guard core (no HTTP)

**Files:** Create `backend/abuse_guard.py`; Test `SpendTest`, `StrikeTest`, `BlockTest`, `CallsTest`, `SignupFlagUnitTest`.

**Produces:**
- `Spend = (free_eur, refunded_eur, cancels, free_retry_at, refunded_retry_at, cancels_retry_at)`; `spend_24h(db, user_id, now) -> Spend`
- `has_paid(db, user) -> bool`
- `active_block(db, user_id, now) -> AccountSuspension | None`; `block_detail(row, now) -> dict` (403 body)
- `record_strike(db, user, ip, endpoint, reason, field=None, size=None, limit=None, now=None) -> AccountSuspension | None` (commits; schedules the alert)
- `running(db, now, user_id=None, ip=None, kind=None) -> int`; `started(db, now, since, user_id=None, ip=None) -> int`
- `flag_signup(db, user, now) -> bool`
- `send_alert(db, kind, user, subject, text)` (async fire-and-forget via `email_sender.send_admin_alert`)

- [ ] Tests first (failing), then implement; commit.

### Task 4: Admission + chat

**Files:** `backend/abuse_guard.py` (`Admission`), `backend/main.py` (`model_admission`, `require_verified` 403, `chat_send` / `_chat_plan` / `_chat_build` / `_chat_convert` / `_chat_fix`, `_sse_response(admission=)`, schema bounds of `ChatSendRequest`/`FixFileIn`); Tests `ChatCapsTest`, `ChatLimitsTest`, `SuspendFlowTest`, `CallEndTest`, `FailedBuildsNoStrikeTest`, `BudgetTest`, `AdminExemptTest`.

**Produces:** `Admission(db, request, user)`: `.exempt`, `.check_inputs(endpoint, sizes: dict[str,int], own_413=())`, `.admit(endpoint, kind: 'free'|'paid')`, `.run_hold() -> Callable[[], None]`, `.finish(refused: bool)`.

- [ ] Tests (zero model calls asserted with Mocks on every `main.stream_*`): oversized → 413 + no hold; >2× → strike row; 3 strikes → 403 on the 4th; plan budget 429 vs paid build streams; never-paid build 429; refunded budget 429 + one email; cancels 429; 11th call 429; 2nd paid run 429; 4th running call 429; a 402 gives the call back; the call ends after a stream, a pre-commit leave, a never-read body; admin skips all.
- [ ] Implement, run the new suite + test_chat/test_streaming/test_fix_chat, commit.

### Task 5: Design mode, legacy and local endpoints

**Files:** `backend/main.py` (`ui_edit_element`, `ui_redesign`, `_ui_stream`, `_ui_stream_start`, `UiEditRequest`/`UiPinIn`/`UiRedesignRequest` bounds; `gen_script*`, `gen_script_chat`, `gen_convert*`, `gen_expand_prompt`, local endpoints; `_legacy_gone()` 410 gate decided by the data); Tests `DesignCapsTest`, `LegacyTest`.

- [ ] Tests, implement, commit.

### Task 6: Signup flag

**Files:** `backend/main.py` (`register`, `google_auth`, `_grant_signup_bonus`); Test `SignupFlagTest`.

- [ ] 3rd account from an IP in 24 h flagged and 0 credits at verification; Google path; signup never blocked; unknown IP never; commit.

### Task 7: Admin API + alerts

**Files:** `backend/main.py` (`/admin/abuse`, `/admin/abuse/users/{id}/unsuspend|ban|clear-strikes`), `backend/email_sender.py` (`send_admin_alert`); Test `AdminAbuseTest`, `AlertTest`.

- [ ] Tests (2FA session via `tests/admin_session.py`, re-auth, audit rows, shape), implement, commit.

### Task 8: `/limits`, screenshot cap, existing tests

**Files:** `backend/main.py` (`GET /limits`), `backend/image_upload.py` / `main.upload_image` (cap from config); existing suites (`test_chat` plan_too_long, `test_fix_chat` fix_note_too_long, any suite hitting the new limits).

- [ ] Full backend suite green; commit.

### Task 9: Frontend — limits, counters, refusals

**Files:** Create `src/lib/limits.ts`, `src/lib/useLimits.ts`, `tests/limits.test.mjs`; modify `Composer.tsx`, `ScriptForge.tsx`, `MessageList.tsx` (plan cap), `DesignMode.tsx`, `lib/chat.ts` (convert cap param).

- [ ] Pure helpers tested first (`charCount`, `overBy`, `counterText`, `counterVisible`, `guardRefusal`); then components; `npm test`, `npm run build`; commit.

### Task 10: Admin Abuse tab + `/admin/abuse`

**Files:** Create `src/components/admin/AbuseTab.tsx`; modify `pages/Admin.tsx`, `App.tsx`, `lib/routes.ts`, `vercel.json`, `lib/admin.ts` (types); tests `routes.test.mjs` stay green.

- [ ] Implement, test, build, commit.

### Task 11: Copy, docs, tools

**Files:** `pages/Legal.tsx` (Privacy: request records 30 days, abuse records), test tying it to the constants; `backend/.env.example`; `CLAUDE.md`; `DEPLOY.md` (one worker); `backend/tools/abuse_usage_report.py`; `backend/tests/test_abuse_guard.py` (`FrontendParityTest`: `lib/limits.ts` defaults == config).

- [ ] Commit.

### Task 12: Defaults from production, verify, PR

- [ ] Read the owner's report; set `CAP_MESSAGE_CHARS`, `CAP_CONVERT_CHARS`, `FREE_CANCELS_PER_DAY` and the legacy 410 decision; full backend + frontend suites, build, `tools/check_claims.py`.
- [ ] Walk the UI (fake-AI server) and open one tab per change for the owner; PR after approval.

### Audit follow-up (2026-11-16)

The full audit of PR #55 found these, each now with a test that failed first:

- [x] A change typed with Plan on carried the plan card's unsent edit unchecked; over twice `CAP_PLAN_CHARS` it was a strike, and three tries suspended a normal account → `lib/plan.ts` `planEditTooLong`, checked in `ScriptForge.send`.
- [x] One page lock for every refusal: a paying account's free-budget pause on plans locked its builds, conversions and fixes for up to 24 h → every guard 429 carries `scope` (`free` / `paid` / `all`), the page keeps a refusal per kind (`lib/limits.ts` `GuardState`).
- [x] A paying account's own failed (refunded) runs counted toward the €0.30 free budget, so one failed RPForge 2.0 build paused its Plan step for a day → `Spend.free_counted`: plans only for a paying account; Admin → Abuse counts the same.
- [x] A flagged Google signup still got the signup credit: `flag_signup` set the flag unflushed under the app's `autoflush=False` sessions → it flushes; the suite's sessions are made like `models.SessionLocal`.
- [x] A run killed by a deploy (Render waits 300 s) or an out-of-memory kill held the account's one paid slot for 50 minutes → `model_calls.seen_at` heartbeat every 60 s; silent for 5 minutes = not running.
- [x] `tools/abuse_usage_report.py`'s percentiles were one rank high when p/100·n is odd (p99 of 100 values was the maximum) → nearest rank; "paying" follows `has_paid`; the free-budget table counts as the guard counts.
- [x] `admin_delete_user` kept the guard's rows (SQLite reuses the id: a new account inherited a ban) → deleted with the account.
- [x] The concurrency checks were not atomic across workers while the docs said they were → each admission locks the account's row first (`FOR UPDATE` on Postgres) and never past its refusal; the docs say what holds across workers (an account's own limits) and what doesn't (the per-network ones).
- [x] The page's Fix and screenshot checks kept fixed caps → they take `/limits`' `fix_code_bytes` and `screenshot_bytes`.
- [x] Smaller: a lowered screenshot cap's 413 read "2.0 MB — up to 2.0 MB" (size rounded up now, cap down); the legacy Prompt Builder's idea had widened to 6,000 (back to 4,000); Admin → Abuse ran a few queries per row (now the same few for any number); the pasted code was counted on every keystroke in the note (memoised); unused imports, the unused screenshot field cap, the plan type and the KB rounding copied instead of shared.
