---
name: RP Forge Project Overview
description: Architecture, stack, features, and plans for the RP Forge GTA 6 AI content generator SaaS
type: project
---

RP Forge is an AI-powered GTA 6 roleplay content generator SaaS. It generates gang lore, missions, NPCs, and business profiles for RP server admins.

**Why:** Built as a standalone product with no external AI API — user trains and owns their own fine-tuned Llama 3.1 8B model via QLoRA.

**Stack:**
- Backend: FastAPI (port 8000), SQLAlchemy + SQLite (rpforge.db), JWT auth, Stripe payments
- Frontend: Static HTML/CSS/JS with Tailwind CSS (port 5500) — 4 pages: index, generator, pricing, dashboard
- AI layer: Fine-tuned Llama 3.1 8B served locally at port 8001 (ai/serve.py)
- AI pipeline: generate_dataset.py → train.py (QLoRA/Unsloth) → serve.py → backend/ai_generator.py

**Features / Generators:**
1. Gang Lore Generator (POST /generate/lore)
2. Mission Builder (POST /generate/mission)
3. NPC Creator (POST /generate/npc)
4. Business Lore (POST /generate/business)

**Pricing plans:**
- Free: 3 generations (signup bonus)
- Starter: $9/mo — 20 generations
- Pro: $29/mo — 200 generations, all 4 generators, export JSON/TXT
- Studio: $79/mo — unlimited, API access, white-label

**How to apply:** When suggesting features or changes, keep in mind this is a SaaS product targeted at GTA RP server admins. Server-side generation limit enforcement is already in place. Stripe webhook handles plan upgrades.
