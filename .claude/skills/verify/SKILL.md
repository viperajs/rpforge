---
name: verify
description: Build, launch, and drive RP Forge end-to-end to verify a change at the real UI.
---

# Verifying RP Forge changes

Three services; run an isolated copy on spare ports so the dev servers
(backend :8000, AI server :8001) stay untouched:

```bash
# 1. AI server (Ollama backend — llama3.1 must be pulled; ollama serve running on :11434)
python3 ai/serve.py --ollama --model llama3.1:latest --port 8011

# 2. Backend (FastAPI, shares backend/rpforge.db sqlite dev DB)
cd backend && AI_SERVER_URL=http://localhost:8011 python3 -m uvicorn main:app --port 8010

# 3. Frontend (Vite; CORS only allows 5173/5500/5501/3000 — use one of those)
cd frontend-react && VITE_API_URL=http://localhost:8010 npx vite --port 5173 --strictPort
```

- ScriptForge generation needs `ANTHROPIC_API_KEY` in `backend/.env` (real Claude
  call, ~60–90 s for a full resource; 1 credit each).
- Prompt Builder / lore endpoints go through the local Ollama server (free, ~20 s).

## Auth in the browser

Register a throwaway user via the API (grants 3 trial credits), then inject
localStorage before navigating — keys `rpforge_token` and `rpforge_user`
(JSON of the register response's `user`):

```bash
curl -s -X POST http://localhost:8010/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"claude-verify-<date>@test.io","password":"verify123"}'
```

The admin panel (`/admin`) also needs two-factor: an `is_admin` account with a
real password (`auth.hash_password`), then set it up in the page — the secret is
the `<code>` under the QR, and `admin_security.totp_at(secret, int(time.time() // 30))`
gives the code (wait for the next 30 s step before reusing one). Clear
`admin_mfa`/`admin_sessions`/`auth_failures` in a throwaway DB to start over. Use
a throwaway SQLite DB (`DATABASE_URL=sqlite:////abs/path/demo.db`) rather than
the shared dev DB, and Python 3.10+ for the backend.

## Driving

Python Playwright works (chromium cached in ~/Library/Caches/ms-playwright).
Useful selectors: `textarea[name=description]`, `input[name=framework]`,
`.file-tab` (result file tabs), `pre.hljs-pre` (code body), navbar pill
`get_by_role("link", name="Generating…")`.

Credit assertions: `GET /user/credits` with the bearer token; or query
`backend/rpforge.db` → `generations` table (`output IS NULL` = failed = not
charged). Balance can't distinguish 1 vs 2 charges at 0 — count generation
rows instead.

## Cleanup

Kill the three processes; delete or ignore the throwaway user in the shared
dev DB. Backend tests run directly: `cd backend && python3 tests/<file>.py`.
