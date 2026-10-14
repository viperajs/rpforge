# Handoff — Stage 3 (conversational planner + Haiku 5.5 trial)

Written 2026-10-11 on `feature/fix-and-image` at `acef6f9`. Nothing is pushed.

## 1. What Stage 3 has done so far

**Nothing yet.** Stages 1 and 2 are done. Stage 2's report ended with "Спирам и чакам OK за Stage 3", and no OK arrived before this pause. So:

- no Stage 3 commits;
- no files changed for Stage 3;
- no flags added: `PLAN_CHAT` and a configurable `PLAN_MODEL` do **not** exist yet. `ai_generator.PLAN_MODEL` is still the constant `"claude-sonnet-4-6"`.

The working tree was clean at `acef6f9`, and this file is the only new change.

## 2. Half-done work and the exact next step

Nothing is half-done. The next step is to **get the owner's OK for Stage 3**, then start with item 2 below (PLAN_MODEL), because it is smaller and the eval in item 3 needs it.

The Stage 3 brief, unchanged from the owner's original request:

1. **`PLAN_CHAT=1`**, default off. The planner becomes a conversation:
   - Behaviour:
     - It asks up to 3 short clarifying questions in one message, with suggested answers that the UI shows as clickable chips. The user can answer freely or say "just write it".
     - It answers the user's own questions.
     - It talks about an attached screenshot.
     - Then it writes the plan.
   - The final plan keeps the exact current contract: the templates, `classify_resource_type`, the hidden `Resource type:` line, `LOOK_RULES`, and the `Files:` / `Events:` / `Config options:` / `Dependencies:` lines. `_build_spec`, `plan_framework`, `plan_requests`, `framework_mismatch` and the Composer must work on it unchanged.
   - Code placement:
     - The conversation logic lives in `backend/ai_generator.py`, which is Claude-only.
     - `ai/prompt_builder_spec.py` is shared with `ai/serve.py`. Change it only for plan-content rules good for both models.
     - Claude-only text goes behind a parameter `serve.py` doesn't pass, like `nui=True`.
     - Prove that serve.py's output for the same idea is unchanged.
   - Billing:
     - Every question turn is a free plan message. It counts toward `PLAN_HOURLY_LIMIT`/`PLAN_DAILY_LIMIT` and records usage as `chat_plan` spend.
     - It never touches credits.
     - History is append-only (caching, preserved thinking).
   - Frontend: a question bubble with answer chips and a "Skip questions — write the plan" button, working at 375px.
2. **`PLAN_MODEL` env**, which allows `claude-haiku-5-5`:
   - Send `effort: "low"` explicitly.
   - Raise the plan `max_tokens`, since thinking shares it.
   - Send no `temperature`/`top_p`/`top_k`.
   - Read content blocks by type.
   - Add Haiku 5.5 to `model_tiers` pricing: $0.10 / $0.50 per MTok at ≤100K prompt, cache read 0.1×. `/admin/costs` and `/admin/profit` must stay right.
   - Haiku has no server-side refusal fallback. On a refusal or an empty or truncated plan, retry once on Sonnet 4.6 and record both calls.
3. **Eval.** Ask the owner before spending, and show the estimate first.
   - Take the 30 ideas in `benchmarks/tasks.jsonl`. Plan each with Sonnet 4.6 and with Haiku 5.5 (low effort), build every plan on Standard, and score the builds with `verify_pipeline` the way `run_benchmark.py` does.
   - Score the plans too: right resource type, framework respected, summary lines present, no invented exports. For PLAN_CHAT, also check whether the questions were useful: did the answers change the plan?
   - Report per model: build score, plan defects, refusals, cost per plan, latency, and every task where Haiku did worse.
   - Recommend one of: Haiku, Sonnet 4.6, or Haiku for questions + Sonnet 4.6 for the final plan.

Rules for the stage:
- Don't touch `ai/data`, `train.py` or `generate_dataset.py`.
- Write the tests first (`test_chat.py`, `test_prompt_builder_spec.py`, the frontend tests).
- Never weaken the never-charge-a-failure invariant.
- Update CLAUDE.md.
- Make separate commits, and don't push or open a PR without asking.
- Write the final report in Bulgarian.

Facts from Stage 1 the implementation needs (details and citations are in `docs/ai-overview.md`):
- The planner today:
  - It runs `ai_generator._plan_request` → `stream_expand_script_prompt`.
  - The model is `PLAN_MODEL` = Sonnet 4.6, sent with no effort, no thinking and no temperature.
  - `max_tokens` comes from `plan_max_tokens`: 4096 for a first plan, a formula capped at 8192 for a revision.
- The system prompt is a **plain string with 0 cache breakpoints**, so nothing is cached today. Append-only history only pays off if a `cache_control` breakpoint is added.
- `_plan_result` adds `ensure_output_format` and `with_type_line`, and refuses truncated, refused or empty plans.
- In chat, `main._chat_plan` → `_chat_plan_sse` handles the plan:
  - The 0-credit `chat_plan` row is inserted before streaming.
  - The caps are counted from the DB.
  - Since Stage 2: a plan turn may carry the card's unsent edit as `plan`. It is recorded as a `("user","plan")` message, and deleted again when no plan comes back (`_drop_edit`). A client that leaves writes `_PLAN_LEFT_TEXT`.
- `serve.py` imports `prompt_builder_spec` at module load. Renaming `ROLE` or changing the signatures of `build_system_prompt` / `build_user_message` breaks the Ollama side. `tests/test_prompt_builder_spec.py`'s `EndpointTest` pins serve.py's route.

## 3. Open decisions waiting for the owner

1. **Start Stage 3?** No OK has been given yet.
2. **Eval spend approval.** Nothing has been estimated or spent. Before running, show the estimate: 30 tasks × 2 planner models + 60 Standard builds, plus PLAN_CHAT turns. Use `run_benchmark.py --estimate-only` style; `BENCH_MAX_USD` defaults to 15.
3. **Haiku vs Sonnet 4.6 vs a split** (Haiku for questions, Sonnet for the final plan). This is decided after the eval.
4. **From Stage 2, not fixed — needs a decision.** A failed or cancelled Plan-off change stays in the spec: the next build includes it, and a re-send duplicates it. The same happens for an edited plan whose build failed. Recommended: skip an undelivered change only when a delivered build exists before it. A failed *first* description stays the base, so it isn't lost. Root cause: `chat_store.latest_plan` reads every plan message, whatever happened to its build (`backend/chat_store.py`, `main._build_spec`).
5. **"Fix from a screenshot of an F8 error"** is not supported; Fix mode takes no images, by design. It would be a new feature.
6. **Small follow-ups left on purpose:**
   - `shared/config.lua` gets no Configuration table in the README;
   - `DeployButton` caches the server list per mount;
   - a stream lost before its `done` event still needs a reload;
   - a 64 000-char plan paste's 422 names 64000, not 16 000;
   - the legacy routes with no UI (`/generate/script/chat` "question" spend is unrecorded; `/generate/convert/zip` has no 250k cap);
   - the update retry rule (first call ≤50%) vs `edit_budget`'s 70%;
   - a build from a screenshot plan made more than 24 h earlier silently runs without the screenshots.

## 4. How to verify the current state

Backend: Python 3.12 venv at `backend/.venv`. Run with a sentinel key so nothing can reach the live API:

```bash
cd backend
export JWT_SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))") \
       ANTHROPIC_API_KEY=sk-ant-sentinel-test ANTHROPIC_BASE_URL=http://127.0.0.1:8099
for t in tests/test_*.py; do .venv/bin/python "$t" 2>&1 | tail -1; done   # expect 43× OK, 1590 tests
```

Frontend, in `frontend-react/`:

```bash
npm test             # expect 128 pass
npm run build        # tsc + vite
```

Then from the repo root: `python3 tools/check_claims.py`, which should be green.

Browser walkthrough without spending: `backend/tests/manual_run_fake_chat_server.py`.
- Use a throwaway `DATABASE_URL=sqlite:///…`, `CORS_ORIGINS=http://localhost:<fe port>` and `RPFORGE_ENV=development`.
- The frontend is `VITE_API_URL=http://localhost:<port> npx vite build --outDir <dir>`, served with `npx vite preview --outDir <dir> --port <fe port>`.
- Log in as `chat-demo@rpforge.local` / `ChatDemo!2026`.
- Fix my script now runs the real fixer on a stand-in model; `FAKE_FIX=none` gives the refusal path.
- The user's own servers run on 8000, 8047 and 5500, and 8021 is taken. Use other ports.

There are no Stage 3 flags to set yet.

## 5. What must not be lost from Stages 1 and 2

- **`docs/ai-overview.md`** (commit `372cab0`) maps both AI backends.
  - It covers the self-hosted dataset, `train.py`, `serve.py` and `evaluate.py`, and a retrain step by step.
  - It covers the Claude side, with one traced request of each kind (model, effort, max_tokens, cache breakpoints, verification, credits).
  - It covers the `prompt_builder_spec` ↔ `serve.py` contract.
  - Part C lists 48 broken, dead or drifted items.
  - Key facts:
    - Every web-app AI request goes to Claude.
    - The local Ollama `rpforge` is stock qwen2.5-coder:14b plus the root `Modelfile` prompt, not a fine-tune.
    - The dataset has 27 examples, not 200+.
    - `render.yaml` runs no AI server.
- **Decisions already made by the owner:**
  - Reply in Bulgarian; code stays English.
  - Never push until told.
  - Use separate commits.
  - Write tests first.
  - Tests never call the live API.

### Stage 2 bug table (all on `feature/fix-and-image`)

| Flow | Bug fixed | Commit |
|---|---|---|
| Plan | old card stayed editable after build | `20e5740` |
| Plan | change typed while editing dropped the edit; a failed or left revision now drops it again | `47e621c`, `ac9375e` |
| Plan | edit over 16 000 chars → raw 422 echoing the plan; textarea blocked at 15 000 | `4249ab4` |
| Plan | open page never saw a freed plan (`next_free_in`) | `a01130d` |
| Plan | refused turn's 409/429 notice half hidden | `4fb9169` |
| Plan | plan left mid-stream left the idea unanswered | `9350951` |
| Build | delivered, charged build vanished when the re-read failed | `607908e` |
| Build | streaming row never showed the commit point (`committed` SSE event) | `5e42593` |
| Build | refused first turn left an empty "New chat" | `ad51de9` |
| Build | README "Review config.lua" with no config.lua | `d65bfc7` |
| Verify | "a ESX resource" in a finding | `4656d15` |
| Convert | `-- === Config ===` comments priced Advanced and lines lost; README cut at "## Installation" | `0e08193` |
| Screenshot | pasted non-image ignored silently | `e1a7da1` |
| Screenshot | two screenshots reached the model in reverse order (`position` column + migration) | `7cd54be` |
| Screenshot | "shrunk from" invisible on touch | `e94a38c` |
| Screenshot | copied-name refusal showed the model's instruction to the user | `064593a` |
| Screenshot | message box stuck at one row after Convert/Fix | `d475e44` |
| Fix | Fix composer took 2/3 of a 375 px screen | `4679189` |
| Fix | re-added zip with the same names mixed another resource into the download | `113ecb1` |
| Fix | missing `>>>>>>> REPLACE` left markers in HTML/CSS | `001bc9c` |
| Fix | 250 001 B shown as "250 KB … up to 250 KB" | `168e53e` |
| Fix | "a ESX resource" in RPFORGE_FIX.md; Generate ideas in the Fix empty state | `8267fdb`, `059264c` |
| Credits | navbar kept the held balance after a refund | `040ff46` |
| Credits | plan card locked with no reason on a short balance | `f4bfbac` |
| Credits | short-balance note under the fold; 0 credits on a phone in Convert | `6492fbc`, `df243fd` |
| Credits | dialog said "you have 1" with 1 paid + 1 trial; toast touched the left edge | `c437667`, `589ed74` |
| Deploy | **security**: a deploy token reached another user's deployments on the same server_id | `cfb72a9` |
| Deploy | revoke left deployments "Queued" forever | `dba6ac1` |
| Deploy | new server invisible until reload; "Pair one →" left the modal open | `68a336a`, `e1f00f7` |
| Account | export only held the loaded page | `8323620` |
| Navbar | menus didn't close on the same page; drawer lacked My scripts; drawer My scripts overscrolled | `b5360e3`, `444cf5e`, `3d2e629` |
| Admin | legacy Prompt Builder rows counted as Standard builds | `e97871a` |
| Admin | API cost card rounded to cents; no fixes filter; own balance didn't refresh the navbar; tier table scrolled at 1280 | `3b6882d`, `57745a0`, `879a997`, `7a7c86b` |
| Tooling/docs | fake server runs the real fixer on a stand-in model; CLAUDE.md updates | `221fb65`, `d5c1769`, `f19be65`, `acef6f9` |

Other Stage 2 facts:
- **No test reaches the API.** The whole suite was run against a stand-in Anthropic URL and made 0 requests.
- **A SIGTERM is graceful.** A running build finishes and is charged only if delivered; this was checked on the fake server.
- **Where the scratch files are.** QA scripts, repro scripts and screenshots are in the session scratchpad (`/private/tmp/claude-501/…/scratchpad/s2/`). They are not in the repo and may be gone after a reboot.
