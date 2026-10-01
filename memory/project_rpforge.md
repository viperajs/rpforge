---
name: RP Forge Project Overview
description: Architecture, stack, pricing, and go-to-market for the RP Forge FiveM AI content generator
type: project
---

RP Forge is an AI-powered **FiveM** roleplay content generator SaaS, live at
https://www.rpforge.co. It generates complete FiveM resources (not snippets),
converts resources between frameworks, and deploys them to a user's server.

**Business model: prepaid credits, EUR, no subscription.** This is the single
biggest differentiator — every competitor found bills $10–40/month.

**Credit packs:** Starter 10cr/€5 · Builder 50cr/€18 · Studio 150cr/€48.
Credits do not expire. `credits` is the single source of truth in the DB; the
legacy `plan`/`generations_limit` columns are no longer consulted.

**Two AI backends — do not confuse them:**
- Creative generators (lore, mission, NPC, business) → self-hosted fine-tuned
  model on localhost:8001, usually Ollama/llama3.1.
- ScriptForge (script generation, chat, framework conversion) → Anthropic
  Claude API. Three tiers in `backend/model_tiers.py`: Standard
  (claude-sonnet-5-5, 1 credit, high effort) · Advanced (claude-opus-4-8,
  4 credits) · RPForge 2.0 (claude-opus-5-5, 8 credits, medium effort).

**Stack:** FastAPI + SQLAlchemy (Postgres in prod, SQLite locally), JWT auth,
Stripe. Frontend is Vite + React + TS + Tailwind + Framer Motion on Vercel;
backend on Render. EN/BG i18n — model output stays English by design.

**Key features:**
1. ScriptForge — full resources: fxmanifest, config, client, server, SQL, full
   html/css/js NUI, README. Typically 9 files.
2. Framework Converter — ESX/QBCore/Qbox, whole resource in one pass, one
   charge regardless of file count.
3. Deploy to Server — pair once, push from browser. Free. Last step is manual
   because FiveM's sandbox blocks cross-resource writes at runtime.
4. Creative generators — gang lore, missions, NPCs, businesses.

**The trust invariant (and our best sales line):** credits are deducted only
when output exists AND is usable AND complete. Truncated or manifest-incomplete
output raises `UnusableOutputError` and is never charged. No competitor claims
this.

**How to apply:** This is a product for FiveM server owners and developers —
solo owners running 20–80 player QBCore/ESX servers, and devs doing client
work. When suggesting features or copy, that's the audience. See
`marketing/PLAYBOOK.md` for positioning and `marketing/BACKLOG.md` for ranked
growth work.
