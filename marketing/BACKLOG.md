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
copies with the real link are in `marketing/content/youtube-updated.md`.

### 3. 🔨 One free generation
The top conversion objection and the one thing every freemium competitor
(PixelPilot, SwisserAI) has that we don't. One Standard-tier generation, email
verified, no card. Our honest answer to "there's no free trial" is currently
our weakest answer in the playbook.

---

## P1 — high value, more effort

### 4. Publish our own comparison article
"Best AI FiveM script generators in 2026, including where mine loses."
The competitor-authored round-ups rank for the buying query and we're absent
from them. An honest comparison that concedes real competitor advantages is
both more credible and more linkable than the usual version.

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

### 10. Reach out to FiveM tooling YouTubers
Identify who covers FiveM dev tooling and whether any take sponsorships or do
honest tool reviews.

---

## Constraints to respect

- **Higgsfield balance: 24.55 credits** (checked 2026-09-13). A video generation
  runs ~10 credits, so that's 2 clips at most. Don't spend it on speculative
  b-roll — existing `promo/` footage covers current needs.
- **No posting access.** Everything here is prepared for copy-paste. Nothing is
  published automatically.
