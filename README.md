# RP Forge

AI that writes complete **FiveM** resources (Lua, NUI and SQL) for QBCore, ESX and Qbox,
fixes broken ones, converts them between frameworks and stages them on your server.

Live at **https://www.rpforge.co**

---

## What it does

Everything paid happens in one chat, **ScriptForge** (`/scriptforge`):

- **Generate**: describe a resource in English or Bulgarian and get the whole thing:
  `fxmanifest.lua`, config, client and server Lua, SQL, a working NUI page and a README.
  Later messages change the same resource. An optional free **Plan** step writes the plan
  first, so you can edit it before paying for the build.
- **Three model tiers**: Standard (1 credit), Pro (2, recommended), RPForge 2.0 (8). Defined only
  in `backend/model_tiers.py`.
- **Screenshot → script**: attach up to two screenshots of a UI and the build recreates the
  layout. No extra credits.
- **Fix my script**: upload a resource and paste the console error; you get a minimal fix as
  a diff and the full fixed resource. Priced by the size of the code (Standard 1–2 credits,
  Pro 2–3, RPForge 2.0 4–6). Asset Escrow resources are refused.
- **Framework Converter**: ESX ↔ QBCore ↔ Qbox. One file costs 1 credit, a whole resource
  4, regardless of how many files it has.
- **Design mode**: a generated resource with a NUI page opens in a sandboxed preview where
  you click an element and describe the change (1 credit), or ask for a new design (2).
- **Deploy to Server**: pair a FiveM server once, then push any generation to it from the
  browser. Free. The last step is manual: FiveM's sandbox does not let one resource write
  into another's folder, so you move the folder and run `ensure`.

And one thing that is free and needs no account:

- **Script Checker** (`/fivem-script-checker`): paste files or upload a zip and get the
  manifest, syntax and framework problems the deterministic checks find, and three shapes
  of a backdoor (downloaded code that is run, a loader hidden in encoded text, a hidden
  manifest entry). No AI call, and nothing you submit is stored.

**Billing.** Prepaid credit packs (10 credits for €4.99, 50 for €19.99) or a monthly plan of
20–500 credits at €0.35–€0.31 a credit. Pack credits never expire; a plan's credits expire
at the end of their month, and up to half the plan carries over once. A new account gets 1
free credit when its email is verified. Prices, sale windows and bonuses live only in
`backend/pricing.py`; the site reads them from there.

**You pay only for what is delivered.** Credits are held when a run starts and given back
if it fails, is cut off, or you leave before the code is written. Every hold is a database
row, so a run killed by a deploy or a crash is refunded too.

**Every generation is checked before delivery**: a static validator, the real Lua 5.4
compiler (the code is compiled, never run), security rules tuned on 170 official
resources, and a check that the NUI page and the Lua agree. Code that does not compile is
never delivered or charged; other findings ship with the resource as a report.

---

## Two AI backends

| What | Backend | Self-hosted? |
|---|---|---|
| **ScriptForge**: generate, plan, fix, convert, Design mode | **Anthropic Claude API** (with prompt caching) | No. Needs `ANTHROPIC_API_KEY`. |
| **Creative generators**: gang lore, missions, NPCs, businesses | A fine-tuned model on `localhost:8001`, usually through Ollama | Yes. |

The product runs on the Claude API. The creative generators are older endpoints with no
page on the site; a deployment without a model server (production has none) answers them
with a 503 before any credit is held.

---

## Running it

Backend and frontend are required. The local inference server is only for the creative
generators.

```bash
# 1. Backend API on port 8000 (Python 3.10+; production runs 3.12)
cd backend && pip3 install -r requirements.txt && python3 main.py

# 2. Frontend on port 5500
cd frontend-react && npm install && npm run dev

# 3. Optional: local inference server on port 8001
python ai/serve.py --ollama --model rpforge
```

`backend/.env` needs at least `JWT_SECRET` (no default: the app refuses to start without a
strong one) and `ANTHROPIC_API_KEY`. `backend/.env.example` documents the rest, and
`DEPLOY.md` covers production (Render for the API, Vercel for the site).

To click through the chat without an API key or spending money, run the real backend with
the model faked: `cd backend && python3 tests/manual_run_fake_chat_server.py`.

## Tests

```bash
# Backend: plain unittest scripts, run directly
cd backend
export JWT_SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")
for t in tests/test_*.py; do python3 "$t"; done

# Frontend: unit tests, then the type check and production build
cd frontend-react && npm test && npm run build

# Site copy against the code: prices, tier costs, the free credit
python3 tools/check_claims.py
```

`.github/workflows/ci.yml` runs all three on every pull request and on `main`.

---

## The fine-tuned model (creative generators only)

```
generate_dataset.py  →  train.py  →  serve.py
   (create data)        (QLoRA)      (port 8001)
```

```bash
pip install -r ai/requirements.txt
python ai/generate_dataset.py          # hand-crafted GTA RP examples → ai/data/*.jsonl
python ai/train.py --gguf              # QLoRA fine-tune, exports for Ollama
python ai/serve.py --ollama --model rpforge
```

Training needs an NVIDIA GPU with 8 GB+ VRAM for Llama 3.1 8B. The system prompts in
`serve.py` have deliberately drifted from `generate_dataset.py`; that only matters if you
re-run the fine-tune.

---

## Where things are

| Path | What |
|---|---|
| `backend/` | FastAPI: endpoints, the credit rules, the ScriptForge pipeline and its checks, deploy |
| `frontend-react/` | Vite + React + TypeScript + Tailwind. English UI; Bulgarian requests are understood |
| `ai/` | Prompts, the Prompt Builder spec, and the dataset → fine-tune → inference pipeline |
| `companion/` | The FiveM resource that receives deploys |
| `benchmarks/` | RP Forge against raw models on 35 tasks, scored by the verification pipeline |
| `docs/` | Design specs, framework research with sources, the security rule catalogue |
| `tools/` | The claim checker and the promo video pipeline |
| `generated/` | Real generated resources, kept as samples |
| `promo/` | Finished promo videos, covers and thumbnails |

**`CLAUDE.md` is the detailed architecture reference.** Read it before changing anything in
`backend/`: it documents the credit invariant, the model tiers, the deploy sandbox limits
and the verification pipeline.
