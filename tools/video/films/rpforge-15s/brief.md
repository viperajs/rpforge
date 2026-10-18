# RP Forge — 15 s product film: brief

The brief came with every line blank, so every line below is a choice, with a one-line reason.

| Line | Choice | Why |
|---|---|---|
| mode | **product** | RP Forge is a tool people use, so the product is the hero: real UI rebuilt as live components, ending on the name and URL. |
| subject | **ScriptForge on rpforge.co**: one description in, the whole checked FiveM resource out. | That is the product's promise; every step of it has a real artifact to show. |
| viewer | FiveM server owners and Lua developers scrolling YouTube, X, TikTok or Discord. They care about scripts that run on their framework and are safe with in-game money. | That's who uses the product (see the landing pages). |
| end state | They **know** one description gets them a whole, checked resource for QBCore/ESX/Qbox, and they **go to rpforge.co** knowing they get 1 free credit when they verify their email. | The site's pitch in one breath, plus the only free offer that's actually true. |
| length | **15.0 s**: 16:9 1920×1080 (main) and 9:16 1080×1920 (recomposed, not cropped). | Short enough to watch twice; 16:9 for YouTube/X/site, 9:16 for Shorts/TikTok/Reels. |
| frame rate | **60 fps** | UI/product default; type and panels move cleanly. |
| brand | Taken from the product: `frontend-react/src/index.css` tokens (`#07070b` ground, `#f97316` accent, `#ef4444` accent-2, `#f0f0f5` text, `#34d399` ok), Outfit / Inter / JetBrains Mono, the mark `promo/logo/mark.png`. | It must look like the site people land on. The logo is the existing raster mark, never redrawn. |
| facts | `facts.json`, sourced only from the site's own copy (`frontend-react/src/lib/*.ts`, `pages/Home.tsx`, `components/chat/*`), `backend/model_tiers.py`, `backend/main.py`, and a real benchmark output plus its verification report. | The live site is blocked from this container (egress 403), so the repo that builds it is the source. |
| assets | Rebuilt from the product source: composer, chat bubble, file tree, verification panel. Code and the in-game UI page on screen are **real RPForge 2.0 output, used verbatim** (`benchmarks/results/2026-10-03-after-fixes/raw/qb-fishing-job/rpforge-2.0.final.txt`). Framework logos from `frontend-react/public/frameworks/`. | No invented code, and the "checked" scene shows a report that really came out of `verify_pipeline`. |
| style | Dark product shoot: the site's charcoal ground, the orange accent marking what matters (money, rules, the price line), big Outfit type that moves. | It's the brand as it stands, done well, not a new look. |
| sound | **music + sfx**, both synthesized in code (`audio.js`), no samples. | No licence risk, and the beats are exact, so the picture can be cut to them. |
| autonomy | **unattended** — never stop. | The request was "use it for one short video", with no review gates asked for. |
| toolchain | The repo's own HTML frame renderer (`tools/video`): every value is a function of the frame number, Chromium screenshots → ffmpeg. | It's already in the repo, deterministic, and has no runtime dependency beyond Playwright. |
| sign-off | The RP Forge mark + wordmark, "AI FiveM Script Generator", **rpforge.co**, "1 free credit · verify your email". | The URL is the call to action; the credit line is the only free offer that's actually true (`SIGNUP_FREE_CREDITS = 1`), worded as a credit so it doesn't read as a free copy of the 8-credit build shown. |

## The example

The film follows one real run end to end: the benchmark task **qb-fishing-job** (QBCore), sent to RPForge 2.0
through the production pipeline on 2026-10-03. The prompt typed on screen is that task's description, verbatim.
The file list, line count, code and checks are what that run delivered and what `verify_pipeline.static_report`
says about it today (`qa/verify_report.json`).

**Rounds 1–3 had a Plan step; round 4 removed it.** The benchmark run built straight from the task prompt (no
chat, no plan), so showing a plan card was a reconstruction. The final cut shows the composer with Plan off and
"Generate · 8 credits", the way the run was actually made. What remains staged is listed under `depictions` in
`facts.json`, and in `notes-for-humans.md`.

## Deliverables

| What | Where |
|---|---|
| Final film, 16:9 and 9:16 | `promo/rpforge-15s-wide.mp4`, `promo/rpforge-15s-tall.mp4` |
| Music-only version | `promo/rpforge-15s-music-only.m4a` |
| Contact sheets (18 frames) | `qa/contact-sheet.png`, `qa/contact-sheet-tall.png` |
| Brief, facts, style bible, storyboard | `brief.md`, `facts.json`, `style.md`, `storyboard.md` |
| Timing (grid, cues, measured onsets) | `timing.json` (from `timing.js` + `beats.py`) |
| Critic ledger | `ledger.md`, `qa/r*-issues.md` |
| Quality-bar results | `qa/quality-bar.md`, `qa/measure-r9.json` |
| What a person should still check | `notes-for-humans.md` |

Rebuild: `./mix.sh && python3 beats.py && node render.js wide out/v.mp4 && ./mux.sh out/v.mp4 out/final.mp4`
(`tall` for 9:16; Playwright's Chromium and a real ffmpeg from `tools/video/setup.sh`).
