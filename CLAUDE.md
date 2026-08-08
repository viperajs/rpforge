# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

RP Forge is an AI-powered GTA/FiveM roleplay content generator with a prepaid credit business model. It has **two distinct AI backends** — do not confuse them:

- **Creative generators** (lore, mission, NPC, business) → a **self-hosted fine-tuned model** served on `http://localhost:8001`. This is the "you own the model" story in the README. The live server usually runs Ollama (`llama3.1`), not raw HuggingFace weights.
- **ScriptForge** (script generation, chat, framework conversion) → the **Anthropic Claude API** (with prompt caching). Requires `ANTHROPIC_API_KEY`. This is separate from the fine-tuned model and is *not* self-hosted. Script generation has **two model tiers** (`backend/model_tiers.py`, the single source of truth): **Standard** = `claude-sonnet-4-6`, 1 credit (must stay 1); **Advanced** = `claude-opus-4-8`, 4 credits. The request's `model` field selects the tier ("standard" default / "advanced"); `/models/tiers` exposes the catalog to the frontend.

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

Frontend build/preview (run in `frontend-react/`): `npm run build` (tsc + vite build), `npm run preview`.

## Tests

Backend tests are plain `unittest` scripts under `backend/tests/`, run directly (no pytest config):

```bash
cd backend && python3 tests/test_credits.py            # run one suite
cd backend && for t in tests/test_*.py; do python3 "$t"; done   # run all
```

Test suites map to subsystems: `test_credits.py` (credit gate/deduction/webhooks/migration), `test_model_tiers.py` (tier config/pricing, tier-aware charging, Opus-no-temperature, `/admin/costs`), `test_security.py` (JWT/email-verification/rate-limits/email sender), `test_preprocess_and_validation.py` + `test_scriptforge_quality.py` (ScriptForge pipeline), `test_deduction_usability.py`, `test_prompt_builder.py`, `test_readme_generator.py`, `test_parser_markdown_strip.py`.

## Architecture

### Backend (`backend/`, FastAPI)
- `main.py` — all HTTP endpoints (`/auth/*`, `/generate/*`, `/credits/*`, `/stripe/webhook`, `/admin/*`) and the credit-charging invariant (see below).
- `ai_generator.py` — the dispatch layer. Async `httpx` calls to the local model for creative generators; `AsyncAnthropic` for ScriptForge. Owns the ScriptForge pipeline: `preprocess_description` → Claude call → parse → `validate_script_files` → retry-once-on-validation-failure. **`_claude_complete` takes the tier's `model` and MUST omit `temperature` for models in `model_tiers.NO_SAMPLING_PARAM_MODELS` (Opus 4.8 rejects `temperature`/`top_p`/`top_k` with a 400 — do not reintroduce it).** `max_tokens` is per-model via `model_tiers.model_max_tokens` (Standard 16384, Advanced 32000 — not the model catalog's single source of truth for ceilings). When a request's `max_tokens` exceeds `_NONSTREAMING_MAX_TOKENS` (21333, the SDK's 10-min non-streaming timeout guard) `_claude_complete` **must stream** via `messages.stream().get_final_message()`; smaller ceilings stay on `messages.create()`. Every Claude call returns token `usage`, accumulated across the validation retry and surfaced (with the `model`) so the endpoint records real Anthropic spend. Before returning, each generator runs `_incomplete_reasons` (truncation at the ceiling + `find_incomplete_files` + `find_missing_manifest_files`) and raises `UnusableOutputError` if the resource can't run — so truncated/incomplete output is never charged (`has_usable_files` alone passes a truncated multi-file resource).
- `script_preprocess.py` / `script_validator.py` — pure, unit-testable string analysis (no I/O, no model calls). Preprocess detects framework/resource-shape and enriches vague prompts; validator catches known FiveM failure patterns (`game 'gta5'`, bare `SetTimeout`, duplicate framework locals, missing manifest files) post-generation. `find_incomplete_files` (file ends mid-construct) and `find_missing_manifest_files` (manifest declares a file that was never produced) additionally judge *completeness*, used by `ai_generator._incomplete_reasons` to gate the credit charge.
- `readme_generator.py` — auto-builds a README file bundled into generated script downloads.
- `models.py` — SQLAlchemy models on SQLite (`rpforge.db`). Includes `_migrate_credits`, a one-time subscription→credits migration keyed on the `credits` column's absence.
- `auth.py` — JWT (HS256) via `python-jose` + bcrypt. `get_current_user` is the auth dependency; admin routes additionally check `user.is_admin`.
- `stripe_handler.py` — `CREDIT_PACKS` (inline `price_data`, no dashboard price IDs needed) and webhook handling.

### Deploy to Server (`backend/deploy.py` + `companion/rpforge_deploy/`)
Installs a generation's files straight onto a user's FiveM server. **Two separate credentials, never mixed** (see the `/deploy/*` endpoints in `main.py`): the web UI (pair/queue/list/revoke) uses the **user JWT** via `get_current_user`; the companion resource (`/deploy/pending`, `/deploy/files/{id}`, `/deploy/status/{id}`) uses an **opaque per-server deploy token** via `deploy.get_deploy_server` (SHA-256-hashed in `deploy_servers`, shown once, revoked by deleting the row). A deploy token can only ever touch deployments queued to **its own** `server_id` by **its own** user — it grants server scope, never user identity. Pairing: `/deploy/pair` mints a short single-use code (`deploy_pair_codes`, 10-min TTL, hashed); the companion exchanges it + a self-assigned `server_id` for the token at `/deploy/exchange` (per-IP rate-limited). Tables (`DeployServer`/`DeployPairCode`/`Deployment`) are created by `Base.metadata.create_all` — no `_migrate_*` needed for brand-new tables. **Deploying is free** — nothing here reads or writes credits; the generation was paid for at creation. The companion (`companion/rpforge_deploy/server.lua`, server-only Lua) is the filesystem-safety boundary: writes only under `resources/<validated-slug>/`, rejects `..`/absolute/backslash/colon paths, whitelists extensions (`.lua .html .css .js .json .md .sql .cfg`), caps 1 MB/file & 10 MB/deploy, **never overwrites a resource it didn't create** (`installed_manifest.json`), never executes SQL, then `refresh`+`ensure` and reports the outcome back. Token lives in a convar (`rpforge_deploy_token`) or a gitignored cache file — never committed.

### Credit system (the core business invariant)
`credits` is the **single source of truth** — the `plan`/`generations_limit` columns are legacy and no longer consulted. Every generator endpoint calls `_check_credits(user, cost)` (gate — the tier's full price required up front) before generating. Charging happens in `_save_generation(..., credits_cost=…)`: **`credits_cost` credits are deducted only when `output is not None`** (1 for Standard, the tier price for Advanced); failed generations are recorded for stats but **never charged, on either tier**. Callers must pass output that already passed a usability check (`has_usable_files` / `_lore_output_usable`) — the parser never hard-fails, so "not None" alone does not mean usable. Beyond usability, ScriptForge output must also be *complete*: a truncated or manifest-incomplete resource (see `_incomplete_reasons`) raises `UnusableOutputError` upstream and is therefore never charged. Each generation also records `model`/`token_usage`/`credits_charged` (columns added by `_migrate_generation_tiers`) so `/admin/costs` can price real Anthropic spend per tier. Pricing is €0.40/credit; webhook credit grants are made idempotent via the `stripe_events` table.

### Frontend (`frontend-react/`, Vite + React + TS + Tailwind + Framer Motion)
- Routes in `App.tsx`: Home, Pricing, Generator, ScriptForge, Dashboard, Admin.
- `src/lib/api.ts` — single fetch wrapper; base URL from `VITE_API_URL` (default `http://localhost:8000`), JWT read from `localStorage` key `rpforge_token`. Context providers in `src/lib/`: `auth.tsx`, `credits.tsx`, `generation.tsx`, `toast.tsx`.
- `src/index.css` is the design system (buttons/cards/tabs/code blocks) — reuse its classes rather than inventing new styles.
- Deploy-to-Server UI: `src/lib/deploy.ts` (API + helpers), `components/DeployButton.tsx` (per-generation deploy + status polling, needs the generation id — threaded through `generation.tsx`'s `ScriptJob.generationId`), `components/PairedServers.tsx` (pair/list/revoke, mounted on the Dashboard under `#servers`).

### AI training pipeline (`ai/`)
Flow: `generate_dataset.py` (hand-crafted GTA RP examples → JSONL in `ai/data/`) → `train.py` (QLoRA fine-tune via Unsloth) → `serve.py` (inference server). System prompts in `serve.py` have **intentionally drifted** from `generate_dataset.py` (2026-07-08 quality fixes) — that only matters if you re-run the fine-tune; the live Ollama backend uses the `serve.py` prompts as-is. `evaluate.py` scores model output.

### `fivem-ai-bot/`
A separate, standalone Ollama-based FiveM coding assistant (Modelfile + shell scripts). Not wired into the web app — independent deliverable.

## Config

`backend/.env` keys: `AI_SERVER_URL`, `ANTHROPIC_API_KEY`, `JWT_SECRET`, `DATABASE_URL`, and `STRIPE_*` (secret key, webhook secret, price IDs). CORS dev origins are hardcoded in `main.py`; add production origins via the `CORS_ORIGINS` env var (comma-separated).
