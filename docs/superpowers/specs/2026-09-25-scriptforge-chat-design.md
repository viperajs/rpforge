# ScriptForge Chat — design

Date: 2026-09-25
Status: approved 2026-09-26 (amended during planning — see "Amendments" at the end)

## Goal

Merge ScriptForge (script generation + Framework Converter + History) and the
Prompt Builder into one chat-style page, like Claude/ChatGPT. This is project 1
of 2; the whole-site redesign (Home, Pricing, Dashboard) is project 2 and reuses
the visual language established here.

## Decisions

| Topic | Decision |
|---|---|
| Scope | Chat page first; site redesign later as its own project |
| Flow | Plan, then build. A typed message produces/updates a plan; a "Build script" button generates files; follow-up messages after a build edit that script |
| Plan cost | Free, capped at 20 plan messages per user per day (env-configurable) |
| History | Conversations saved server-side, listed in a left sidebar; replaces the History tab |
| Converter | Inside the chat: attach a .zip or paste code, send as "Convert to X" |
| Style | Keep dark + orange brand, calmer and cleaner (fewer borders/glows, more space) |
| Architecture | Approach A: chat API where the user's explicit action (not the model) decides plan / build / convert, so charging is always predictable |

## 1. Backend

### Tables (new, created by `Base.metadata.create_all` — no `_migrate_*`)

- `conversations`: `id`, `user_id` (FK users, indexed), `title` (auto-set from
  the first user message, truncated to 60 chars, renameable), `framework`,
  `tier`, `created_at`, `updated_at`.
- `chat_messages`: `id`, `conversation_id` (FK, indexed), `role`
  (`user`|`assistant`), `kind` (`text`|`plan`|`build`|`convert`|`error`),
  `content` (text: the user message, the plan, or the error), `generation_id`
  (nullable FK generations — set when files were produced), `created_at`.

Files are not duplicated into `chat_messages`; a build/convert message points at
its `generations` row, which already stores the output.

### Endpoints (new router in `backend/chat.py`, mounted from `main.py`)

All require `get_current_user`; credit-spending actions additionally require
`require_verified`. Every lookup filters by `user_id`; another user's id → 404.

- `GET /chat/conversations` — sidebar list (id, title, updated_at), newest first.
- `POST /chat/conversations` — create (optional framework/tier).
- `GET /chat/conversations/{id}` — thread with messages; build/convert messages
  include their generation's files.
- `PATCH /chat/conversations/{id}` — rename, change framework/tier.
- `DELETE /chat/conversations/{id}` — delete conversation + its messages
  (generations rows are kept — they are billing records).
- `POST /chat/conversations/{id}/message` — SSE stream. Body:
  `{action: "plan"|"build"|"convert", text?, code?, to_framework?, model?}`
  (zip upload variant: `POST /chat/conversations/{id}/convert-zip`, multipart,
  extracted in memory via `zip_extract.extract_zip_files`).

### Actions

- **plan** — free. Calls the Prompt Builder logic (`expand_script_prompt`,
  extended to accept the prior plan + the user's adjustment) so "add a police
  alert" revises the existing plan instead of starting over. Rate-limited per
  user by a new `rate_limit.make_plan_limiter()` (default 20/day via
  `PLAN_DAILY_LIMIT`). Recorded as a generation with `credits_cost=0` so Sonnet
  spend appears in `/admin/costs`.
- **build** — the conversation's latest plan is the description. Runs
  `stream_generate_script` at the selected tier. If the conversation already has
  a successful build, its files are passed as context with the user's latest
  message as the change request, so edits modify rather than regenerate from
  scratch (new helper `stream_edit_script`, same validation/completeness gates).
- **convert** — pasted code or zip → existing `_run_convert` tiering (Standard
  single-file, Advanced whole-resource), one charge.

### Charging (unchanged invariant)

Build/convert use `_reserve_credits` → `_sse_response` → `_save_generation`
exactly like today: charged only on usable, complete output; failures and client
disconnects release the hold. No new charging code path.

### Kept

Old endpoints (`/generate/script*`, `/generate/expand-prompt`,
`/generate/convert*`) stay working; the new page stops calling them.

## 2. Frontend

- Route `/scriptforge` becomes the chat; `/generator` redirects to it. Navbar
  shows a single "ScriptForge" entry.
- Layout: left sidebar (drawer below `md`) with "+ New chat" and chats grouped
  Today / Yesterday / Earlier (rename, delete); centre thread (~760px column);
  bottom composer.
- Messages: user = soft right-aligned bubble; assistant = plain left text.
  Plan replies end with a "Build script · N credits" button (N = selected tier).
  Build/convert replies stream live, then become a files card: per-file tabs,
  highlighted code, copy, Download .zip, Deploy (existing `DeployButton`).
  Failures show the existing "no credits charged" message inline.
- Composer: auto-growing textarea, attach (zip or paste code), framework
  dropdown, model dropdown (Standard "issues" warning kept). Enter sends a plan
  message, Shift+Enter newline. With code attached the send button reads
  "Convert to <framework> · N credits".
- Empty state: greeting + 4 example idea chips.
- Style: reuse `index.css`; add a small set of chat classes there (reused by the
  project-2 redesign). Orange reserved for actions. EN/BG via `i18n.tsx`.
  Responsive to 375px.
- Components: `pages/ScriptForge.tsx` (thin page), `components/chat/ChatSidebar`,
  `MessageList`, `PlanMessage`, `FilesCard`, `Composer`; API client
  `lib/chat.ts` (SSE parsing shared with today's streaming code).
- Old ScriptForge form and `pages/Generator.tsx` are removed once the chat
  covers them.

## 3. Errors

- Stream drops: message shows "Connection lost — no credits charged" (hold is
  released by `_sse_response`'s existing `finally`).
- Insufficient credits for build/convert: open existing Upgrade modal, don't send.
- Plan cap hit: inline message with reset time; build/convert unaffected.
- Foreign conversation id: 404.

## 4. Testing

- New `backend/tests/test_chat.py` (unittest, Anthropic mocked): ownership/404,
  plan free + capped, build charges tier price, failure/disconnect charge 0,
  convert tiering, edit build includes prior files, build creates a
  `generations` row, delete keeps generations.
- Full existing suite, `tools/check_claims.py`, `npm run build` stay green.
- Browser walkthrough against the local stack with the Anthropic calls mocked:
  plan → adjust → build → edit → convert → rename/delete chat, EN and BG, at
  desktop and 375px.

## Out of scope

Home/Pricing/Dashboard redesign (project 2), sharing chats, chat search.

## Amendments (2026-09-26, from planning research)

- **Endpoints live in `main.py`**, like every other endpoint; DB helpers live in
  `backend/chat_store.py` (a router module would need `main`'s credit helpers,
  which is a circular import).
- **Daily plan cap counts `generations` rows** of type `chat_plan` in the last 24h
  instead of an in-memory `RateLimiter` — the in-memory limiter resets on every
  Render restart/deploy, which would silently reset the cap.
- **No `convert-zip` endpoint.** The browser unpacks the zip (JSZip, same
  extension whitelist as `zip_extract.ALLOWED_EXTENSIONS`) into the
  `=== filename ===` paste format and sends it through the normal streaming
  convert. The server only ever receives text (capped at 250k chars, like
  `/convert/stream`), so nothing new touches the filesystem.
- **Plans stream** (`stream_expand_script_prompt`) so the chat types live.
- **Plan generations are recorded as type `chat_plan`** (0 credits), separate
  from the old paid `script_prompt`, so the cap counts only chat plans.
- **Every typed message is a (free) plan revision; the plan is the source of
  truth.** "Build" after an earlier build sends the previous files + the latest
  plan ("update it to match this spec"), so edits are plan → Update script.
- `PlanMessage` is rendered inside `MessageList` rather than its own file.
- The navbar "Generating…" pill and `lib/generation.tsx` are removed with the old
  pages (the chat shows its own progress; leaving the page cancels uncharged).
