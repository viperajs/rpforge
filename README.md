# RP Forge

AI that writes complete **FiveM** resources — Lua, NUI and SQL — converts them
between frameworks, and pushes them to your server.

Live at **https://www.rpforge.co**

---

## Two AI backends — do not confuse them

This is the thing the old README got wrong, so it goes first.

| What | Backend | Self-hosted? |
|---|---|---|
| **ScriptForge** — script generation, chat, framework conversion | **Anthropic Claude API** (with prompt caching) | ❌ No. Needs `ANTHROPIC_API_KEY`. |
| **Creative generators** — gang lore, missions, NPCs, businesses | Your own fine-tuned model on `localhost:8001` | ✅ Yes. Usually Ollama. |

The flagship feature calls an external API. The fine-tuned model is real, but it
serves the creative generators only.

## What it does

- **ScriptForge** — describe a resource in plain English, get the whole thing:
  `fxmanifest.lua`, `config.lua`, `client.lua`, `server.lua`, `sql/install.sql`,
  a working `html/css/js` NUI, and a README. Usually nine files.
  Three model tiers: Standard (1 credit), Advanced (4), RPForge 2.0 (8).
- **Framework Converter** — paste a whole resource, get ESX / QBCore / Qbox
  back. One charge for the resource, regardless of file count.
- **Deploy to Server** — pair a FiveM server once, then push any generation
  from the browser. Free. The last step is manual: FiveM's sandbox won't let one
  resource write into another's folder at runtime, so you move the folder and
  run `ensure`.
- **Creative generators** — gang lore, missions, NPCs, business profiles.

**Billing:** prepaid credit packs — €4.99 / 10 and €19.99 / 50 (€3.49 / €15.99 while
the launch promo runs) — or a monthly plan of 20–500 credits at €0.35–€0.30 a credit,
priced only in `backend/pricing.py`. Pack credits never expire; monthly-plan credits
expire at the end of their month (half the plan carries over once). New accounts get
`SIGNUP_FREE_CREDITS = 1` free credit once their email is verified (never at signup),
then buy a pack or a plan.

Generations are statically validated before they reach you, and **a truncated or
manifest-incomplete resource is never charged**. Nothing parses or executes your
code on the production path — see `marketing/CLAIMS-AUDIT` in the
[rpforgemarketing](https://github.com/viperajs/rpforgemarketing) repo for exactly
what each word is licensed to mean.

---

## Running it

Backend and frontend are required. The local inference server is only needed for
the creative generators — ScriptForge works with just `ANTHROPIC_API_KEY`.

```bash
# 1. Backend API — port 8000
cd backend && pip3 install -r requirements.txt && python3 main.py

# 2. Frontend — port 5500
cd frontend-react && npm install && npm run dev

# 3. Optional: local inference server for the creative generators — port 8001
python ai/serve.py --ollama --model rpforge
```

`backend/.env` needs at minimum `JWT_SECRET` (no default — the app refuses to
start without one) and `ANTHROPIC_API_KEY`. See `.env.example`.

**Tests** — plain `unittest`, run directly:

```bash
cd backend && for t in tests/test_*.py; do python3 "$t"; done
```

**Check the site copy against the code** — catches marketing claims that drift
away from what the backend actually does:

```bash
python3 tools/check_claims.py
```

**Build promo videos** from screen recordings and title cards:

```bash
tools/video/setup.sh          # fetches a real ffmpeg, once per container
tools/video/build.sh out.mp4 tall "card:3:Title|Subtitle|KICKER" "clip:footage.mp4:0:6"
```

---

## The fine-tuned model (creative generators only)

```
generate_dataset.py  →  train.py  →  serve.py
   (create data)        (QLoRA)      (port 8001)
```

```bash
pip install -r ai/requirements.txt
python ai/generate_dataset.py          # 200+ hand-crafted GTA RP examples → ai/data/*.jsonl
python ai/train.py --gguf              # QLoRA fine-tune, exports for Ollama
python ai/serve.py --ollama --model rpforge
```

Needs an NVIDIA GPU with 8 GB+ VRAM for Llama 3.1 8B (`--model mistral` for 6 GB,
`--model phi3` for 4 GB). Training takes 15–60 minutes.

The system prompts in `serve.py` have deliberately drifted from
`generate_dataset.py` — that only matters if you re-run the fine-tune.

---

## Where things are

| Path | What |
|---|---|
| `backend/` | FastAPI — endpoints, credit invariant, ScriptForge pipeline, deploy |
| `frontend-react/` | Vite + React + TS + Tailwind. EN/BG. |
| `ai/` | Dataset → fine-tune → inference server, plus the Prompt Builder spec |
| `companion/` | The FiveM resource that receives deploys |
| `tools/` | Claim checker and the promo video pipeline |
| `promo/` | Finished promo videos, covers, thumbnails |
| `generated/` | Real generated resources, kept as samples |

**`CLAUDE.md` is the detailed architecture reference** — read it before changing
anything in `backend/`. It documents the credit invariant, the model tiers, the
deploy sandbox constraints and the validation pipeline.
