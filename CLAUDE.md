# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

RP Forge is an AI-powered **FiveM** roleplay content generator with a prepaid credit business model, live at https://www.rpforge.co. It has **two distinct AI backends** — do not confuse them:

- **Creative generators** (lore, mission, NPC, business) → a **self-hosted fine-tuned model** served on `http://localhost:8001`. This is the "you own the model" story in the README. The live server usually runs Ollama (`llama3.1`), not raw HuggingFace weights.
- **ScriptForge** (script generation, chat, framework conversion) → the **Anthropic Claude API** (with prompt caching). Requires `ANTHROPIC_API_KEY`. This is separate from the fine-tuned model and is *not* self-hosted. Script generation has **three model tiers** (`backend/model_tiers.py`, the single source of truth): **Standard** = `claude-sonnet-4-6`, 1 credit (must stay 1); **Advanced** = `claude-opus-4-8`, 4 credits; **RPForge 2.0** (key `pro`) = `claude-opus-5`, 6 credits with `effort: "high"`. The request's `model` field selects the tier ("standard" default / "advanced" / "pro"); `/models/tiers` exposes the catalog to the frontend.

## Running the stack

Three processes, typically in separate terminals. Backend + frontend are required; the AI inference server is only needed for the creative generators (ScriptForge works with just `ANTHROPIC_API_KEY`).

```bash
# 1. Local inference server (creative generators) — port 8001
python ai/serve.py --ollama --model rpforge   # preferred: Ollama backend

# 2. Backend API — port 8000
cd backend && pip3 install -r requirements.txt && python3 main.py

# 3. React frontend — port 5500
cd frontend-react && npm install && npm run dev
```

The user runs the local model via **Ollama, not HuggingFace** — default to the `--ollama` flag when suggesting `serve.py` commands.

Frontend build/preview (run in `frontend-react/`): `npm run build` (tsc + vite build +
`scripts/prerender-meta.mjs`), `npm run preview`. The prerender step writes a
`dist/<route>/index.html` per public route with that route's real title, description,
canonical and OG tags: `vercel.json` rewrites every path to `/index.html` and the
per-route meta is applied by React at runtime, so crawlers that do not execute JS —
every social unfurler — saw the homepage card for every URL. Vercel checks the
filesystem before rewrites, so the generated files win. Route data is read from
`src/lib/seo.ts` and `src/lib/blog.ts` via esbuild, never duplicated.

## Tests

Backend tests are plain `unittest` scripts under `backend/tests/`, run directly (no pytest config):

```bash
cd backend && python3 tests/test_credits.py            # run one suite
cd backend && for t in tests/test_*.py; do python3 "$t"; done   # run all
```

Test suites map to subsystems: `test_credits.py` (credit gate/deduction/webhooks/migration), `test_pricing.py` (per-credit ladder, cost floor, server-decided launch/regular price + price lock), `test_model_tiers.py` (tier config/pricing, tier-aware charging, Opus-no-temperature, `/admin/costs`), `test_security.py` (JWT/email-verification/rate-limits/email sender), `test_preprocess_and_validation.py` + `test_scriptforge_quality.py` (ScriptForge pipeline), `test_deduction_usability.py`, `test_prompt_builder.py`, `test_readme_generator.py`, `test_parser_markdown_strip.py`, `test_convert_multi.py` (Framework Converter tiering + multi-file conversion), `test_deploy.py` (deploy pairing/tokens/queueing/status transitions), `test_streaming.py` (SSE generation endpoints), `test_bg_translate.py` (Bulgarian→English request preprocessing), `test_prompt_builder_spec.py` (Prompt Builder resource-type classification + templates).

Two more `manual_verify_*.py` scripts sit alongside the suite and are skipped by the `test_*.py` loop: `manual_verify_framework_api.py` (live Anthropic API — one money-handling script per framework, checks each uses its own API with the right guard) and `manual_verify_prompt_builder.py` (needs the local Ollama AI server — checks the Prompt Builder's classification survives into real model output; free).

`backend/tests/manual_verify_death_screen.py` is not part of the automated suite (its name doesn't match `test_*.py`, so the loop above skips it) — it calls the **live** Anthropic API and spends real credits, so only run it by hand when checking that a system-prompt guard actually changed ScriptForge's real output.

## Architecture

### Backend (`backend/`, FastAPI)
- `main.py` — all HTTP endpoints (`/auth/*`, `/generate/*`, `/credits/*`, `/stripe/webhook`, `/admin/*`) and the credit-charging invariant (see below).
- `ai_generator.py` — the dispatch layer. Async `httpx` calls to the local model for creative generators; `AsyncAnthropic` for ScriptForge. Owns the ScriptForge pipeline: `preprocess_description` → Claude call → parse → `validate_script_files` → retry-once-on-validation-failure. **`_claude_complete` takes the tier's `model` and MUST omit `temperature` for models in `model_tiers.NO_SAMPLING_PARAM_MODELS` (Opus 4.8 rejects `temperature`/`top_p`/`top_k` with a 400 — do not reintroduce it).** `max_tokens` is per-model via `model_tiers.model_max_tokens` (Standard 16384, Advanced 32000 — not the model catalog's single source of truth for ceilings). When a request's `max_tokens` exceeds `_NONSTREAMING_MAX_TOKENS` (21333, the SDK's 10-min non-streaming timeout guard) `_claude_complete` **must stream** via `messages.stream().get_final_message()`; smaller ceilings stay on `messages.create()`. Every Claude call returns token `usage`, accumulated across the validation retry and surfaced (with the `model`) so the endpoint records real Anthropic spend. Before returning, each generator runs `_incomplete_reasons` (truncation at the ceiling + `find_incomplete_files` + `find_missing_manifest_files`) and raises `UnusableOutputError` if the resource can't run — so truncated/incomplete output is never charged (`has_usable_files` alone passes a truncated multi-file resource).
- `bg_translate.py` — pure Bulgarian→English preprocessing for request text. **Design decision: Bulgarian goes in, English comes out** — the system prompt, the expanded Prompt Builder spec, and the generated Lua and its comments are always English; nothing here touches generated code. A FiveM-domain glossary (not general MT) with everything concrete masked out first, so amounts, `$`-values, percentages, quoted strings, `/commands` and Latin tokens (`weed_baggy`, `F7`) survive byte-identical; unknown Cyrillic words are transliterated rather than dropped. Used by `script_preprocess.preprocess_description` (which translates *before* running any detector — a Cyrillic description otherwise matches no framework/resource-type keyword) and by `ai_generator.expand_script_prompt`.
- `script_preprocess.py` / `script_validator.py` — pure, unit-testable string analysis (no I/O, no model calls). Preprocess detects framework/resource-shape and enriches vague prompts; validator catches known FiveM failure patterns (`game 'gta5'`, bare `SetTimeout`, duplicate framework locals, missing manifest files) post-generation. `find_incomplete_files` (file ends mid-construct) and `find_missing_manifest_files` (manifest declares a file that was never produced) additionally judge *completeness*, used by `ai_generator._incomplete_reasons` to gate the credit charge.
- **Framework Converter** (`/generate/convert`, `/convert/stream`, `/generate/convert/zip`) — converts FiveM scripts between ESX/QBCore/Qbox. `main.py`'s `_run_convert` is shared by the paste and zip-upload endpoints: it calls `ai_generator.is_multi_file_convert(code)` to detect a whole-resource paste (ScriptForge's `=== filename ===`-delimited format, ≥2 blocks) vs. a single-file paste, and picks the tier from that — **Standard for single-file, Advanced for whole-resource** — one charge regardless of file count. Multi-file conversion (`_finish_convert_multi`) keeps cross-file consistency itself (event names, job-grade **path** differences — the authorisation level is a NUMBER on all three frameworks, flat at `xPlayer.job.grade` on ESX and nested at `job.grade.level` on QBCore/Qbox; the string grade name is a display label, never the gate, money/item API calls, `fxmanifest.lua` dependencies) — see the prompt in `ai_generator._CONVERT_MULTI_INSTRUCTIONS`. The zip-upload endpoint extracts entirely in memory via `zip_extract.extract_zip_files` (same traversal/extension/size-cap posture as the deploy companion, since an uploaded zip is just as untrusted).
- `readme_generator.py` — auto-builds a README file bundled into generated script downloads.
- `models.py` — SQLAlchemy models on SQLite (`rpforge.db`). Includes `_migrate_credits`, a one-time subscription→credits migration keyed on the `credits` column's absence.
- `auth.py` — JWT (HS256) via `python-jose` + bcrypt. `get_current_user` is the auth dependency; admin routes additionally check `user.is_admin`. Every credit-consuming generation endpoint additionally depends on `main.require_verified`, which chains a per-user+per-IP rate limit (`rate_limit.make_generation_limiter`) with an email-verification check — **`TRIAL_CREDITS = 0` — new accounts are granted nothing and must buy a pack**; email verification remains the anti-farming control on top of that, so credits stay unusable until verified (pre-existing users were grandfathered verified by `_migrate_security`). `security.py` backs signup itself: email format + disposable-domain blocklist, proxy-aware-but-not-spoofable client-IP extraction. `email_sender.py` sends the verification link via Resend/SendGrid (`EMAIL_PROVIDER`); with no provider configured the link is only logged server-side, never returned to the client.
- `stripe_handler.py` — Stripe checkout (inline `price_data`, no dashboard price IDs needed; the caller passes the locked amount) and webhook handling. Pack prices are in `pricing.py`.

### Deploy to Server (`backend/deploy.py` + `companion/rpforge_deploy/`)
Stages a generation's files onto a user's FiveM server; the final `ensure` is manual (see below — confirmed, not a hedge). **Two separate credentials, never mixed** (see the `/deploy/*` endpoints in `main.py`): the web UI (pair/queue/list/revoke) uses the **user JWT** via `get_current_user`; the companion resource (`/deploy/pending`, `/deploy/files/{id}`, `/deploy/status/{id}`) uses an **opaque per-server deploy token** via `deploy.get_deploy_server` (SHA-256-hashed in `deploy_servers`, shown once, revoked by deleting the row). A deploy token can only ever touch deployments queued to **its own** `server_id` by **its own** user — it grants server scope, never user identity. Pairing: `/deploy/pair` mints a short single-use code (`deploy_pair_codes`, 10-min TTL, hashed); the companion exchanges it + a self-assigned `server_id` for the token at `/deploy/exchange` (per-IP rate-limited). Tables (`DeployServer`/`DeployPairCode`/`Deployment`) are created by `Base.metadata.create_all` — no `_migrate_*` needed for brand-new tables. **Deploying is free** — nothing here reads or writes credits; the generation was paid for at creation.

**Why it can't be one-click on vanilla FXServer (confirmed 2026-08-13):** FiveM's server-side Lua sandbox removes `package` entirely, strips `os` to time functions only (no `os.execute`/`os.rename`), and blocks a resource from writing into another resource's folder unless the server grants `add_filesystem_permission rpforge_deploy write <slug>` — no wildcard, one resource name at a time. That command **only works in `server.cfg` at boot** — running it at runtime via `ExecuteCommand` fails with "add_filesystem_permission is only executable before the server finished execution," so the companion cannot self-grant write access to a brand-new slug per deployment. The fallback of writing the new resource *nested inside* `rpforge_deploy`'s own folder and hoping FXServer discovers it there also fails: the resource scanner stops recursing once it finds the first `fxmanifest.lua` in a directory, so a resource can never contain another resource.

So `server.lua` (server-only Lua, the filesystem-safety boundary) writes every deployment into **its own folder**, at `resources/rpforge_deploy/deployed/<slug>/`, via `SaveResourceFile` (never raw `io`/paths) — a location the sandbox always permits, so there is no *foreign-resource* conflict/overwrite check to make (nothing outside this companion's own folder can ever be touched). It rejects `..`/absolute/backslash/colon paths, whitelists extensions (`.lua .html .css .js .json .md .sql .cfg`), caps 1 MB/file & 10 MB/deploy, never executes SQL, and reports `action_required` (not `installed`) with the exact manual step: move `deployed/<slug>/` to `resources/<slug>/` and run `ensure <slug>`. `fxmanifest.lua` must keep listing `server_scripts` explicitly rather than a glob, or a wildcard could sweep up `deployed/**/*.lua` and execute arbitrary generated scripts inside the companion's own security context. Token lives in a convar (`rpforge_deploy_token`) or a gitignored cache file — never committed. `Deployment.status` is `queued|installing|installed|action_required|failed`; `action_required` is the normal successful outcome today, `installed` is reserved for if/when a fully-automatic path becomes possible, and `failed` means the companion didn't even get as far as writing files. **The companion can only be verified by running it on an actual FiveM server** — `backend/tests/test_deploy.py` covers the Python side of the deploy pipeline (pairing, tokens, queueing, status transitions) exclusively; nothing in the test suite executes `server.lua` in a real Lua/FXServer runtime, so sandbox-global mistakes (like a bare `package.config` reference) will not be caught by `python3 tests/test_deploy.py`.

**Resource naming (`deploy.slugify_resource`/`deploy.unique_slug`):** the slug is derived from the generation's title, capped at `_SLUG_MAX_LEN` (24 chars, truncated at a `-` word boundary where possible) — deliberately short, and **no `rpforge_` prefix**, both fixed after a real deployment failed with `SaveResourceFile refused` because the old `rpforge_<48-char-title>` scheme produced a 55+ char slug that, combined with `resources/rpforge_deploy/deployed/<slug>/fxmanifest.lua`, exceeded Windows' `MAX_PATH`. Two different generations can legitimately truncate to the same base slug; `main._taken_slugs` + `unique_slug` disambiguate with a `-2`/`-3` suffix, computed fresh on every `/deploy/pending` and `/deploy/files/{id}` call rather than persisted — the tie-break is deterministic (`Deployment.id` ascending: whichever deployment was queued first keeps the bare slug) specifically so two colliding deployments don't race for the unsuffixed name depending on poll order. `is_safe_resource_name` mirrors the companion's own (separate, more permissive — 64 char) `Config.maxResourceNameLen` ceiling, not `slugify_resource`'s short target length.

### Credit system (the core business invariant)
`credits` is the **single source of truth** — the `plan`/`generations_limit` columns are legacy and no longer consulted. Every generator endpoint calls `_check_credits(user, cost)` (gate — the tier's full price required up front) before generating. Charging happens in `_save_generation(..., credits_cost=…)`: **`credits_cost` credits are deducted only when `output is not None`** (1 for Standard, the tier price for Advanced); failed generations are recorded for stats but **never charged, on either tier**. Callers must pass output that already passed a usability check (`has_usable_files` / `_lore_output_usable`) — the parser never hard-fails, so "not None" alone does not mean usable. Beyond usability, ScriptForge output must also be *complete*: a truncated or manifest-incomplete resource (see `_incomplete_reasons`) raises `UnusableOutputError` upstream and is therefore never charged. Each generation also records `model`/`token_usage`/`credits_charged` (columns added by `_migrate_generation_tiers`) so `/admin/costs` can price real Anthropic spend per tier. Pricing is EUR base/settlement and lives in `backend/pricing.py` (the single source of truth): each pack has `regular_cents` and `launch_cents` (Starter €4.99/€3.49, Builder €19.99/€15.99, Studio €54.99/€45.99). **The server decides which applies** — launch while `now < LAUNCH_PROMO_ENDS_AT` (env, one fixed ISO datetime for everyone; the default is a literal date, never computed at startup), regular after. `/credits/purchase` records that price on `Purchase.amount`, which locks it for the checkout session and is what the webhook verifies against, so a launch-price session paid after the deadline is still honoured. The Pricing page countdown is display-only and re-reads `/credits/packs` at zero. `tests/test_pricing.py` enforces a strictly decreasing per-credit ladder in both price sets and that every launch price nets ≥ `COST_FLOOR_PER_CREDIT` (€0.30) after Stripe's 1.4% + €0.25. Stripe Adaptive Pricing presents local currency at checkout; webhook credit grants are made idempotent via the `stripe_events` table.

### Frontend (`frontend-react/`, Vite + React + TS + Tailwind + Framer Motion)
- Routes in `App.tsx`: Home, Pricing, Generator, ScriptForge, Dashboard, Admin.
- `src/lib/api.ts` — single fetch wrapper; base URL from `VITE_API_URL` (default `http://localhost:8000`), JWT read from `localStorage` key `rpforge_token`. Context providers in `src/lib/`: `auth.tsx`, `credits.tsx`, `generation.tsx`, `toast.tsx`.
- `src/index.css` is the design system (buttons/cards/tabs/code blocks) — reuse its classes rather than inventing new styles. It is responsive down to 375px: `#root { overflow-x: clip }` (not `hidden`, which would break the sticky navbar), a `.segmented` 2-up radio control (four framework labels in one row truncated even at desktop width), `.table-scroll` for wide tables, and a `@media (pointer: coarse)` block giving every control a 44px minimum — whose `display` rules carry `:not(.hidden)` because they sit outside `@layer` and would otherwise out-rank Tailwind's `hidden`.
- `src/lib/i18n.tsx` — EN/BG UI copy, `useT()`, localStorage key `rpforge_lang`, English default and always the fallback. Chrome only: labels, buttons, errors, empty states. Model output stays English in both languages. `LangToggle` lives in the navbar and the mobile drawer.
- The navbar collapses to a hamburger drawer below `md` (768px); the credit balance stays visible at every width.
- Deploy-to-Server UI: `src/lib/deploy.ts` (API + helpers), `components/DeployButton.tsx` (per-generation deploy + status polling, needs the generation id — threaded through `generation.tsx`'s `ScriptJob.generationId`), `components/PairedServers.tsx` (pair/list/revoke, mounted on the Dashboard under `#servers`).

### Prompt Builder classification (`ai/prompt_builder_spec.py`)
The Prompt Builder's system prompt is **assembled per request, not flat**. `classify_resource_type(idea)` decides DISPLAY_ONLY / ECONOMIC / JOB_GATED / UTILITY deterministically in Python *before* the model runs, and only that type's template is injected — the small Ollama model fills a template, it never picks one. Precedence: a display word with no money/item stake wins outright (so "police HUD" stays DISPLAY-ONLY), otherwise economic language wins (so "drug script" is ECONOMIC and the police are only an *alert*, never a gate), then job words, then UTILITY as the fallback. `framework_api_reference(fw)` slices that framework's subsection (plus the cross-framework money-gate rule) live out of `ai/prompts/scriptforge_system.md`, and `ensure_output_format` appends the delimiter / `game 'gta5'` / no-fences rules in Python because the model drops them. `serve.py`'s `SYS_PROMPT_BUILDER` is now just the role block the assembly starts from, and `/generate/expand-prompt` returns `resource_type` alongside the prompt.

### Tooling (`tools/`)
- `check_claims.py` — reads `TRIAL_CREDITS`, `TIERS` and `CREDIT_PACKS` from the
  backend and checks the frontend copy against them (free-start promises when
  trial credits are 0, pack prices, per-tier credit costs, stale GTA 6 copy).
  Pure file reads. **Run it after any change to pricing, tiers or signup
  credits** — the homepage has already drifted from the backend twice.
- `video/` — promo video pipeline. `setup.sh` fetches a real ffmpeg (the one
  bundled with Playwright is built `--disable-everything`: no H.264, no mp4, no
  audio, no `drawtext`). `card.js` renders title cards through Chromium rather
  than ffmpeg, since that build has no libfreetype. `build.sh` normalises every
  segment before `concat` — without that, concat silently squashes later streams
  to the first one's format. `og-image.mjs` regenerates
  `frontend-react/public/og-image.png` (the card every share shows) — it lives
  here because Playwright/Chromium do, and it **fails the run** if any text
  overflows the 1200x630 canvas. The previous image was a committed PNG with no
  source whose tagline was clipped mid-word (`written by A`), live for weeks.
  Run it by hand; the PNG is a committed asset, not a build artifact.

### AI training pipeline (`ai/`)
Flow: `generate_dataset.py` (hand-crafted GTA RP examples → JSONL in `ai/data/`) → `train.py` (QLoRA fine-tune via Unsloth) → `serve.py` (inference server). System prompts in `serve.py` have **intentionally drifted** from `generate_dataset.py` (2026-07-08 quality fixes) — that only matters if you re-run the fine-tune; the live Ollama backend uses the `serve.py` prompts as-is. `evaluate.py` scores model output.

### `fivem-ai-bot/`
A separate, standalone Ollama-based FiveM coding assistant (Modelfile + shell scripts). Not wired into the web app — independent deliverable.

## Config

`backend/.env` keys (see `.env.example`): `AI_SERVER_URL`, `ANTHROPIC_API_KEY`, `JWT_SECRET` (required, no default — the app refuses to start without a strong value), `DATABASE_URL`, and `STRIPE_*` (secret key, webhook secret, price IDs). `RPFORGE_ENV=development` enables localhost CORS origins; any other value serves CORS only to `CORS_ORIGINS` (comma-separated production frontend domains). Email verification: `EMAIL_PROVIDER` (`resend` / `sendgrid` / `none`), `RESEND_API_KEY` / `SENDGRID_API_KEY`, `EMAIL_FROM`, and `APP_BASE_URL` (the backend's own public origin — used for verification links, falling back to `http://localhost:8000` if unset). `/deploy/companion.zip` uses the same `APP_BASE_URL` to bake the backend's URL into the downloaded companion's `config.lua`, but falls back to the *request's own origin* (`request.base_url`) rather than a hardcoded localhost — see `main.py:deploy_companion_zip`.
