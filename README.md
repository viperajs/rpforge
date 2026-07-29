# RP Forge

AI-powered GTA 6 roleplay content generator. **No external AI API** — you train and own the model yourself.

---

## How It Works

```
generate_dataset.py   →   train.py   →   serve.py   →   backend/main.py
   (create data)          (fine-tune)     (local AI)      (web API)
```

1. **Dataset** — 200+ hand-crafted GTA RP training examples (lore, missions, NPCs, businesses)
2. **Fine-tune** — Llama 3.1 8B is trained on your data with QLoRA (you own the weights)
3. **Serve** — The trained model runs locally as an inference server on port 8001
4. **Backend** — FastAPI calls your local model, no external API calls

---

## Running Frontend & Backend

> Assumes the AI server is already running on port 8001 (see Step 3 below). Skip the AI steps if you just want to test the web interface.

**Backend** (FastAPI — port 8000)

```bash
cd /Users/ediz/rpforge/backend
pip3 install -r requirements.txt
python3 main.py
# API available at http://localhost:8000
```

**Frontend — React + Vite + Tailwind** (port 5500, recommended)

```bash
cd /Users/ediz/rpforge/frontend-react
npm install        # first time only
npm run dev
# Opens http://localhost:5500 automatically
```

The React app is a full rewrite of the old static HTML (more dynamic, animated with Framer Motion, typed with TypeScript). It points at the backend on `http://localhost:8000` by default — override with a `.env.local` in `frontend-react/`:

```
VITE_API_URL=http://localhost:8000
```

Available scripts (run inside `frontend-react/`):

| Command           | Purpose                                              |
|-------------------|------------------------------------------------------|
| `npm run dev`     | Start Vite dev server with HMR on port 5500         |
| `npm run build`   | Type-check + production build into `dist/`         |
| `npm run preview` | Serve the production `dist/` locally for smoke-test |

**Legacy frontend** (static HTML — still works, port 5500)

```bash
cd /Users/ediz/rpforge/frontend
python3 -m http.server 5500
# Open http://localhost:5500
```

Both backend and frontend must be running at the same time. Open two terminal tabs.

---

## Requirements

- Python 3.10+
- NVIDIA GPU with **8 GB+ VRAM** (for Llama 3.1 8B)
  - 6 GB VRAM: use `--model mistral`
  - 4 GB VRAM: use `--model phi3` (lower quality)
  - No GPU: use `--device cpu` (very slow, for testing only)
- ~15 GB disk space for model weights

---

## Step 1 — Generate Training Data

```bash
cd rpforge
pip install -r ai/requirements.txt

python ai/generate_dataset.py
# Creates: ai/data/gang_lore.jsonl, missions.jsonl, npcs.jsonl, businesses.jsonl
# ~200+ total training examples
```

---

## Step 2 — Fine-Tune the Model

```bash
# Default: Llama 3.1 8B (best quality, needs 8 GB VRAM)
python ai/train.py

# With less VRAM:
python ai/train.py --model mistral   # 6 GB VRAM
python ai/train.py --model phi3      # 4 GB VRAM

# More epochs = better quality (default: 3)
python ai/train.py --epochs 5

# Also export GGUF for Ollama
python ai/train.py --gguf

# Output: ./rpforge_model/
```

Training takes **15–60 minutes** depending on GPU. Progress is logged every 10 steps.

---

## Step 3 — Start the AI Server

```bash
# Uses your fine-tuned model
python ai/serve.py

# Test before training is done (loads base Llama, no fine-tuning)
python ai/serve.py --base-only

# Use Ollama instead (after --gguf export)
python ai/serve.py --ollama --model rpforge

# CPU only (slow)
python ai/serve.py --device cpu
```

AI server runs on **http://localhost:8001**

---

## Step 4 — Start the Backend

```bash
cd /Users/ediz/rpforge
cp .env.example .env    # edit Stripe keys if needed

cd backend
pip3 install -r requirements.txt
python3 main.py
```

Backend API runs on **http://localhost:8000**

---

## Step 5 — Open the Frontend

```bash
# React frontend (recommended)
cd /Users/ediz/rpforge/frontend-react
npm install        # first time only
npm run dev        # auto-opens http://localhost:5500
```

Or the legacy static HTML frontend:

```bash
cd /Users/ediz/rpforge/frontend
python3 -m http.server 5500
```

---

## Adding More Training Data

The more examples you add, the better your model gets. Edit `ai/generate_dataset.py`:

- Add more `make_example(...)` entries to the `GANG_LORE_EXAMPLES`, `MISSION_EXAMPLES`, etc. lists
- Write real GTA RP content you like — the model learns your style
- Re-run `generate_dataset.py` then re-run `train.py`

Each training run replaces the previous model weights. Your model improves with every iteration.

---

## Project Structure

```
rpforge/
├── ai/
│   ├── generate_dataset.py   # Creates training data (edit this to teach the model)
│   ├── train.py              # Fine-tunes Llama/Mistral/Phi-3 with Unsloth + QLoRA
│   ├── serve.py              # Local inference server (FastAPI, port 8001)
│   ├── requirements.txt      # AI-specific deps
│   └── data/                 # Generated JSONL training files (created by generate_dataset.py)
├── backend/
│   ├── main.py               # FastAPI web API
│   ├── models.py             # SQLAlchemy DB models
│   ├── ai_generator.py       # Calls local AI server (no API keys)
│   ├── stripe_handler.py     # Stripe payments
│   ├── auth.py               # JWT auth
│   └── requirements.txt
├── frontend/                # Legacy static HTML (still runs)
│   ├── index.html
│   ├── generator.html
│   ├── pricing.html
│   ├── scriptforge.html
│   ├── dashboard.html
│   ├── admin.html
│   └── assets/style.css
├── frontend-react/          # Current Vite + React + Tailwind app
│   ├── index.html
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── index.css        # Design system (buttons, cards, tabs, code blocks)
│       ├── components/      # Navbar, Footer, AuthModal, UpgradeModal, Spinner, UsageBadge, Layout
│       ├── lib/             # api.ts (fetch wrapper), auth.tsx, toast.tsx, format.ts
│       ├── pages/           # Home, Pricing, Generator, ScriptForge, Dashboard, Admin
│       └── types.ts
├── .env.example
└── README.md
```

---

## Teaching the Model Better Content

Edit the hand-crafted examples in `generate_dataset.py` — the `GANG_LORE_EXAMPLES`, `MISSION_EXAMPLES`, `NPC_EXAMPLES`, `BUSINESS_EXAMPLES` lists. These are the highest-quality training signals.

**Write like the output you want.** If you want darker lore, write darker examples. If you want more comedic NPCs, add comedic NPC examples. The model learns to replicate your style.

---

## Improving Over Time

```bash
# 1. Add new examples to generate_dataset.py
# 2. Regenerate the dataset
python ai/generate_dataset.py

# 3. Re-train (starts fresh from base model each time)
python ai/train.py --epochs 5

# 4. Restart the inference server
python ai/serve.py
```
