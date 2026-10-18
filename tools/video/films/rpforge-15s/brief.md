# RP Forge — 15 s product film: brief

The brief came with every line blank, so every line below is a choice, with a one-line reason.

| Line | Choice | Why |
|---|---|---|
| mode | **product** | RP Forge is a tool people use, so the product is the hero: real UI rebuilt as live components, ending on the name and URL. |
| subject | **ScriptForge on rpforge.co**: describe a FiveM script, get a free plan, get every file, see the checks. | That is the product's whole loop, and every step has something visible to show. |
| viewer | FiveM server owners and Lua developers scrolling YouTube, X, TikTok or Discord. They care about scripts that run on their framework and are safe with in-game money. | That's who uses the product (see the landing pages). |
| end state | They **know** a sentence gets them a whole, checked resource for QBCore/ESX/Qbox, and they **go to rpforge.co** with 1 free credit in mind. | The site's pitch in one breath, plus the only free offer that's actually true. |
| length | **15.0 s**: 16:9 1920×1080 (main) and 9:16 1080×1920 (recomposed, not cropped). | Short enough to watch twice; 16:9 for YouTube/X/site, 9:16 for Shorts/TikTok/Reels. |
| frame rate | **60 fps** | UI/product default; type and panels move cleanly. |
| brand | Taken from the product: `frontend-react/src/index.css` tokens (`#07070b` ground, `#f97316` accent, `#ef4444` accent-2, `#f0f0f5` text, `#34d399` ok), Outfit / Inter / JetBrains Mono, the mark `promo/logo/mark.png`. | It must look like the site people land on. The logo is the existing raster mark, never redrawn. |
| facts | `facts.json`, sourced only from the site's own copy (`frontend-react/src/lib/*.ts`, `pages/Home.tsx`, `components/chat/*`), `backend/model_tiers.py`, `backend/main.py`, and a real benchmark output plus its verification report. | The live site is blocked from this container (egress 403), so the repo that builds it is the source. |
| assets | Rebuilt from the product source: composer, plan card, files card, verification panel. Code on screen is **real RPForge 2.0 output, copied verbatim** (`benchmarks/results/2026-10-03-after-fixes/raw/qb-fishing-job/rpforge-2.0.final.txt`). Framework logos from `frontend-react/public/frameworks/`. | No invented code, and the "checked" scene shows a report that really came out of `verify_pipeline`. |
| style | Dark product shoot: the site's charcoal ground, one orange accent block that carries the film, big Outfit type that moves. | It's the brand as it stands, done well, not a new look. |
| sound | **music + sfx**, both synthesized in code (`audio.js`), no samples. | No licence risk, and the beats are exact, so the picture can be cut to them. |
| autonomy | **unattended** — never stop. | The request was "use it for one short video", with no review gates asked for. |
| toolchain | The repo's own HTML frame renderer (`tools/video`): every value is a function of the frame number, Chromium screenshots → ffmpeg. | It's already in the repo, deterministic, and has no runtime dependency beyond Playwright. |
| sign-off | The RP Forge mark + wordmark, **rpforge.co**, "1 free credit when you verify your email". | The URL is the call to action, and the credit line is the only free offer that's actually true (`SIGNUP_FREE_CREDITS = 1`). |

## The example

The film follows one real run end to end: the benchmark task **qb-fishing-job** (QBCore), sent to RPForge 2.0
through the production pipeline on 2026-10-03. The prompt typed on screen is that task's description, verbatim.
The file list, line count, code and checks are what that run delivered and what `verify_pipeline.static_report`
says about it today (`qa/verify_report.json`).

**One honest gap:** the benchmark called the build directly; it did not go through the Plan step. The plan card's
Files / Events / Config options / Dependencies lines are taken from the delivered resource itself (its manifest,
callbacks and config keys), not from a recorded planner answer. See `notes-for-humans.md`.
