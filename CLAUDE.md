# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

RP Forge is an AI-powered GTA/FiveM roleplay content generator with a prepaid credit business model. It has **two distinct AI backends** — do not confuse them:

- **Creative generators** (lore, mission, NPC, business) → a **self-hosted fine-tuned model** served on `http://localhost:8001`. This is the "you own the model" story in the README. The live server usually runs Ollama (`llama3.1`), not raw HuggingFace weights.
- **ScriptForge** (script generation, chat, framework conversion) → the **Anthropic Claude API** (`claude-sonnet-4-6`, with prompt caching). Requires `ANTHROPIC_API_KEY`. This is separate from the fine-tuned model and is *not* self-hosted.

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

Test suites map to subsystems: `test_credits.py` (credit gate/deduction/webhooks/migration), `test_preprocess_and_validation.py` + `test_scriptforge_quality.py` (ScriptForge pipeline), `test_prompt_builder.py`, `test_readme_generator.py`, `test_parser_markdown_strip.py`.

## Architecture

### Backend (`backend/`, FastAPI)
- `main.py` — all HTTP endpoints (`/auth/*`, `/generate/*`, `/credits/*`, `/stripe/webhook`, `/admin/*`) and the credit-charging invariant (see below).
- `ai_generator.py` — the dispatch layer. Async `httpx` calls to the local model for creative generators; `AsyncAnthropic` for ScriptForge. Owns the ScriptForge pipeline: `preprocess_description` → Claude call → parse → `validate_script_files` → retry-once-on-validation-failure.
- `script_preprocess.py` / `script_validator.py` — pure, unit-testable string analysis (no I/O, no model calls). Preprocess detects framework/resource-shape and enriches vague prompts; validator catches known FiveM failure patterns (`game 'gta5'`, bare `SetTimeout`, duplicate framework locals, missing manifest files) post-generation.
- `readme_generator.py` — auto-builds a README file bundled into generated script downloads.
- `models.py` — SQLAlchemy models on SQLite (`rpforge.db`). Includes `_migrate_credits`, a one-time subscription→credits migration keyed on the `credits` column's absence.
- `auth.py` — JWT (HS256) via `python-jose` + bcrypt. `get_current_user` is the auth dependency; admin routes additionally check `user.is_admin`.
- `stripe_handler.py` — `CREDIT_PACKS` (inline `price_data`, no dashboard price IDs needed) and webhook handling.

### Credit system (the core business invariant)
`credits` is the **single source of truth** — the `plan`/`generations_limit` columns are legacy and no longer consulted. Every generator endpoint calls `_check_credits` (gate, ≥1 required) up front. Charging happens in `_save_generation`: **1 credit is deducted only when `output is not None`**; failed generations are recorded for stats but never charged. Callers must pass output that already passed a usability check (`has_usable_files` / `_lore_output_usable`) — the parser never hard-fails, so "not None" alone does not mean usable. Pricing is €0.40/credit; webhook credit grants are made idempotent via the `stripe_events` table.

### Frontend (`frontend-react/`, Vite + React + TS + Tailwind + Framer Motion)
- Routes in `App.tsx`: Home, Pricing, Generator, ScriptForge, Dashboard, Admin.
- `src/lib/api.ts` — single fetch wrapper; base URL from `VITE_API_URL` (default `http://localhost:8000`), JWT read from `localStorage` key `rpforge_token`. Context providers in `src/lib/`: `auth.tsx`, `credits.tsx`, `generation.tsx`, `toast.tsx`.
- `src/index.css` is the design system (buttons/cards/tabs/code blocks) — reuse its classes rather than inventing new styles.

### AI training pipeline (`ai/`)
Flow: `generate_dataset.py` (hand-crafted GTA RP examples → JSONL in `ai/data/`) → `train.py` (QLoRA fine-tune via Unsloth) → `serve.py` (inference server). System prompts in `serve.py` have **intentionally drifted** from `generate_dataset.py` (2026-07-08 quality fixes) — that only matters if you re-run the fine-tune; the live Ollama backend uses the `serve.py` prompts as-is. `evaluate.py` scores model output.

### `fivem-ai-bot/`
A separate, standalone Ollama-based FiveM coding assistant (Modelfile + shell scripts). Not wired into the web app — independent deliverable.

## Config

`backend/.env` keys: `AI_SERVER_URL`, `ANTHROPIC_API_KEY`, `JWT_SECRET`, `DATABASE_URL`, and `STRIPE_*` (secret key, webhook secret, price IDs). CORS dev origins are hardcoded in `main.py`; add production origins via the `CORS_ORIGINS` env var (comma-separated).
