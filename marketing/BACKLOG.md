---
tags: [backlog, growth]
summary: Ranked growth work, including product changes.
updated: 2026-09-14
---

# Marketing & growth backlog — ranked by leverage

Product changes that would move revenue, and the marketing work behind them.
Ordered by (impact ÷ effort). Items marked 🔨 are code changes, not content.

---

## P0 — do these first

### 1. 🔨 Fix the site headline: FiveM, not GTA 6
The live site says *"AI Tools for GTA 6 Roleplay Servers"*. The product is a
FiveM tool and every buyer searches FiveM + framework names. Competitors all
lead with FiveM. This is the cheapest high-impact change available.

Suggested: **"Describe a FiveM script. Get the whole resource — Lua, NUI, SQL."**
with the subline *"No subscription. Not charged if it comes out broken."*

Files: `frontend-react/src/pages/Home.tsx`, `index.html` meta, `sitemap.xml` desc.

### 2. Post the 20+ finished videos
`promo/` holds 6 promo cuts, 4 walkthroughs, 9 Shorts, covers and thumbnails —
all built, captioned, and earning nothing. This is the single largest pile of
completed work in the project not currently generating traffic.

⚠️ Every description in `promo/YOUTUBE.md` still says **"RP Forge is launching
soon"** and **`[YOUR LINK]`**. Both are now false — the site is live. Fixed
copies with the real link are in [[youtube-updated]].

### 3. 🔨 One free generation
The top conversion objection and the one thing every freemium competitor
(PixelPilot, SwisserAI) has that we don't. One Standard-tier generation, email
verified, no card. Our honest answer to "there's no free trial" is currently
our weakest answer in the playbook.

---

### 4. 🔨 Ship a blog route — this is now the primary channel, not a nice-to-have

**Reframed 2026-09-13 after channel research.** Originally "publish the
comparison article". It's bigger than that now.

Every other route is constrained:
- Cfx.re Releases — **closed** (Tebex mandatory, resources only)
- Reddit — **unverified**, rules unreadable from automation
- FiveM YouTube — **structurally hostile**: nearly every channel and blog with
  reach is a Tebex script store's marketing arm, and we substitute for the
  product they sell. They will not promote us.

What's left is owned media, and we can't publish any because the frontend has
no blog route.

Two things to publish once it exists:
1. [[comparison-article]] — written, drafted, needs a fact-check pass.
2. **Beginner educational content.** The store blogs rank for "FiveM Lua
   scripting tutorial" and similar with thin, near-duplicate posts. Those
   readers — people trying to build their own scripts — are exactly our ICP,
   and the incumbent content is weak enough to beat with one good guide.

Effort: a static page under `frontend-react/public/`, or a small Vite/React
route. Add published URLs to `sitemap.xml`.

---

## P1 — high value, more effort

### 4a. 🔨 Run generated resources before charging — the claim nobody could match

**New 2026-09-14, and possibly the strongest idea in this file.**

`backend/tools/fivem_harness.lua` already stubs the FiveM server runtime —
qb-core exports, ox_lib callbacks, oxmysql, `Citizen.SetTimeout`, `vector3`,
the implicit `source` — well enough to load a resource and actually fire its
handlers. It was used once, and it found a money-duplication exploit in our own
flagship demo that every static check passed (see [[OUTPUT-AUDIT]]).

Today we validate *statically*, which proves the code parses and the manifest is
honest. It cannot prove the economy is sound.

If the harness ran as part of generation, the claim becomes: **"we execute your
resource and exercise its handlers before you're charged."** No competitor
claims anything close — they all check text. It also strengthens the billing
guarantee we already have, from "complete" to "complete and it ran".

Unknown: how much of the generated surface the harness covers today, and what it
costs per generation. Worth scoping before promising anything.

### 4b. ~~Check our output against the community quality bar~~ ✅ DONE
See [[OUTPUT-AUDIT]]. Four resources, nine checks, 19/19 server entry
points guarded — plus one documented failure the static checks missed.
The repeated community advice on what good FiveM code looks like is "read
**Overextended's** resources" (ox_lib, oxmysql). Diff a generated resource
against that standard. If ours reads like theirs, that's a defensible public
quality claim. If it doesn't, better we find out than a reviewer does.

### 5. Surface the completeness guarantee in the product UI
"You are not charged for incomplete output" is our strongest differentiator and
it appears nowhere the buyer can see it — not on pricing, not at generation
time. It's implemented (`_incomplete_reasons`) but invisible.

### 6. Get 3 real users + one public testimonial
No public proof exists yet. One server owner saying "this saved me a weekend"
outperforms any amount of copy. Consider free credits for the first few in
exchange for honest public feedback — including the criticism.

---

## P2 — worth doing, not urgent

### 7. Verify the community rules before posting — ⚠️ HALF DONE
- ✅ **Cfx.re — verified 2026-09-13.** Releases category is closed to us: paid
  releases must sell through Tebex (we use Stripe) and the category is for FiveM
  resources, not SaaS. Post R5 cancelled. Development/Discussion is the only
  viable route and moderation there is strict.
- 🔴 **Reddit — still unverified and not automatable.** Reddit is unreachable
  from the research environment. **The owner must read both sidebars by hand.**
  Blocks R2 and R3.

### 8. Landing pages for the two high-intent queries
`/convert` → "ESX to QBCore converter" · `/deploy` → "deploy FiveM resource".
Both are lower-competition, higher-intent searches than "fivem script generator".

### 9. ~~Price-anchor verification~~ ✅ DONE 2026-09-13
Verified and corrected. Real 2026 figures: pre-made store scripts **$5-80**;
small custom work **$80-90** on Fiverr; large systems (heist, economy core,
dispatch) **several hundred to a few thousand USD**, milestone-billed. The old
"€15-40 / €50-150" numbers in tweet A8 were wrong and have been replaced.

Note the framing change: A8 now compares against **custom** work, not pre-made
store scripts — comparing a generated bespoke resource to a generic pre-built
one would be dishonest, and the custom comparison is more favourable anyway.

### 10. ~~Reach out to FiveM tooling YouTubers~~ 🔴 DROPPED 2026-09-13
Researched. Nearly every FiveM channel and blog with reach is the content arm of
a Tebex script store (Quasar, FiveM Store, YBN Limax, your-script). Their
business is selling finished scripts for $5-80; we let their audience generate
one for €0.50. We're a substitute for their product, not a complementary
advertiser — they have no reason to take our money.

No independent FiveM dev channel with meaningful reach surfaced. Revisit only if
one is identified. Don't spend time pitching stores.

---

## Constraints to respect

- **Higgsfield balance: 24.55 credits** (checked 2026-09-13). A video generation
  runs ~10 credits, so that's 2 clips at most. Don't spend it on speculative
  b-roll — existing `promo/` footage covers current needs.
- **No posting access.** Everything here is prepared for copy-paste. Nothing is
  published automatically.
