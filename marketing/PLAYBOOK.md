---
tags: [playbook, positioning, sales]
summary: How to sell it. Verified claims, ICP, objections, tone.
updated: 2026-09-14
---

# RP Forge — Sales & Positioning Playbook

Live: https://www.rpforge.co · Last updated: 2026-09-13

This is the "how to sell it" file. Everything here is checked against the
codebase, not invented. If a claim isn't in this file, don't make it in a post.

> ⚠️ **Before writing anything about validation, read [[CLAIMS-AUDIT]].**
> "Validated", "checked" and "tested" mean three different things here, and two
> false claims already reached drafts by blurring them. Nothing parses or
> executes code on the production path — so **"syntax-checked", "tested" and
> "runs" are not available for product copy.** [[OUTPUT-AUDIT]] has what the
> generated output actually demonstrates, including where it failed.

---

## 1. What we actually sell (verified against code)

| Thing | Where it lives | The honest claim |
|---|---|---|
| ScriptForge — full FiveM resources from plain English | `ai_generator.py` | Complete resources: fxmanifest, config, client, server, SQL, full html/css/js NUI, README. Not snippets. |
| 3 model tiers | `backend/model_tiers.py` | Standard (1 credit), Advanced (4), RPForge 2.0 (6). You pick cost vs. quality per job. |
| Framework Converter | `/generate/convert` | Paste a whole resource, get ESX/QBCore/Qbox back. **One charge for the whole resource**, not per file. |
| Deploy to Server | `backend/deploy.py` + `companion/` | Pair once, push any generation from the browser. **Deploying is free.** |
| Never charged for broken output | `_incomplete_reasons` → `UnusableOutputError` | Truncated or manifest-incomplete resource = no credit taken. |
| BG/EN interface | `src/lib/i18n.tsx` | Bulgarian UI. Model output stays English (by design). |

**Pricing (prepaid credits, EUR, no subscription):**

| Pack | Credits | Price | €/credit |
|---|---|---|---|
| Starter | 10 | €5 | €0.50 |
| Builder | 50 | €18 | €0.36 |
| Studio | 150 | €48 | €0.32 |

Credits don't expire. There is no monthly fee.

---

## 2. Who we're selling to (ICP, in priority order)

1. **Solo server owner, 20–80 players, QBCore or ESX.** Runs the server as a
   hobby that costs money. Can read Lua but can't write a 9-file resource with
   a working NUI. Currently pays €20–60 per custom script on Tebex or waits
   weeks for a dev friend. **This is the buyer.** €5 for 10 credits is an
   impulse purchase for them.
2. **Server developer doing client work.** Bills per script. Uses us to skip
   the boring 60% (boilerplate, manifest, SQL schema, NUI scaffolding) and
   charges the client the same. Highest credit consumption, best LTV.
3. **Server migrating frameworks** (ESX→QBCore, QBCore→Qbox). Comes for the
   Converter, stays for the generator. Highest-intent, lowest-competition
   search traffic.

**Not our buyer:** people who want free scripts. They will never convert and
will be the loudest in comments. Don't optimise copy for them.

---

## 3. The competitive picture (researched 2026-09-13)

Every direct competitor is a **monthly subscription**:

| Competitor | Price | Their angle |
|---|---|---|
| RPForger.com | $9.99/mo | 12,000-word FiveM system prompt |
| SwisserAI | $9.99 / $19.99 / $39.99 mo | Grounded on real ox_lib/oxmysql APIs + linter for invented exports |
| MATO (fivemscriptcreator.org) | freemium | Multi-file, community sharing |
| fivem-ai.com | paid | "most affordable" |
| PixelPilot AI | freemium | Free first prompt, Discord sign-in |
| ChatGPT / Claude / Cursor | ~$20/mo | General — "will confidently invent `ox_lib.notify_player()`" |

### Where we genuinely win — use these, in this order

1. **No subscription.** Everyone else bills monthly whether you build or not.
   A server owner who needs 3 scripts this month and none next month is being
   overcharged by every competitor. *"Pay for scripts, not for months."*
2. **We don't charge you for broken output.** This is the strongest line we
   have and no competitor claims it. Credit-based competitors burn your credits
   on a truncated file. We check completeness before charging — truncated or
   missing-file output raises an error and costs nothing.
3. **Deploy to your server from the browser.** No competitor found does this.
   Pair once, push any generation. Free.
4. **Whole-resource framework conversion, one charge.** Paste 8 files, get 8
   back, consistent event names and money APIs across all of them. One credit
   charge, not per file.
5. **The NUI actually runs.** Our promo footage is the *generated* interface
   running — not a mockup. Competitors show code, we show the thing working.

### Where we're weaker — know it before someone says it

- **No free tier.** PixelPilot and SwisserAI both give a free first generation.
  We ask for signup + email verification before the first credit is spendable.
  This is the #1 conversion friction. (See "Objections" #1.)
- **Not listed in comparison articles.** SwisserAI's own 2026 comparison piece
  lists six tools and we are not one of them. Being absent from those round-ups
  is lost free traffic.
- **No public proof yet.** No reviews, no testimonials, no public server using
  it. First 5 real users matter more than the next 500 impressions.

---

## 4. Positioning — the one-liner

**Current site headline is wrong.** It reads *"AI Tools for GTA 6 Roleplay
Servers"*. Nobody searches that. Our buyers search "FiveM script generator",
"QBCore script AI", "ESX to QBCore converter". GTA 6 is aspirational; FiveM is
where the money and the search volume are today.

Recommended primary line:

> **Describe a FiveM script. Get the whole resource — Lua, NUI, SQL.**
> No subscription. You're not charged if it comes out broken.

Short variants:
- *"The FiveM script generator that doesn't bill you monthly."*
- *"Paste a QBCore resource. Get ESX back. One charge."*
- *"From prompt to your server, without the FTP."*

---

## 5. Objection handling

**"AI-generated FiveM scripts are garbage / will break my server."**
> Fair — most are, and I'll go further: mine shipped a money dupe once. The
> generated heist had a 300ms debounce on its loot grab that passed every static
> check I had; running it 200 times paid $978,400 against a $40,000 legitimate
> maximum. I found it by executing the resource, not reading it.
>
> What we do about it: every generation is statically validated — the manifest
> cross-checked against the files actually produced, known FiveM failure
> patterns caught, and two economy checks specifically (a SQL balance decrement
> with no `>=` guard, and a reward granted without checking the removal
> succeeded). If output comes back truncated or incomplete, you're not charged.
>
> What we don't do: parse or execute your code. Nothing static finds the bug I
> just described. Test on a dev server first — we say that in every video.
>
> *(This answer is stronger than a reassurance. A technical buyer who hears a
> vendor admit a real exploit trusts everything else more.)*

**"Why not just use ChatGPT for $20?"**
> Because general models invent FiveM APIs that don't exist — `ox_lib.notify_player()`
> is the classic. And ChatGPT gives you a snippet; you still write the manifest,
> the SQL schema and the NUI yourself. We give you the whole resource, and we
> push it to your server. Also: $20 every month vs. €5 once.

**"There's no free trial."**
> Starter is €5 for 10 credits. A Standard generation is 1 credit — that's 10
> complete resources for the price of a coffee, and credits never expire.
> *(Internally: this is our weakest answer. A 1-free-generation tier is the
> highest-leverage growth change we could ship. Flagged in BACKLOG.)*

**"Can it do my framework?"**
> ESX, QBCore and Qbox, on both generation and conversion. Standalone too.

**"What if I need to move to a different framework later?"**
> That's the Converter. Paste the whole resource, pick the target, one charge
> for the entire thing regardless of file count.

**"Is deploying really one click?"**
> No, and we say so in the video. The last step is manual — move the folder and
> run `ensure`. FiveM's server sandbox won't let one resource write into
> another's folder at runtime. Everything before that is automatic. We'd rather
> show the real thing than overpromise.

---

## 6. Tone rules (learned from the existing promo set)

The existing videos already got this right — keep it:

- **Show, don't claim.** Real screen capture. The NUI running is the proof.
- **Be first to say the limitation.** The pinned comment on every video admits
  the scripts haven't been run on a live server in that video. The deploy video
  admits the last step is manual. This is why people will trust the paid tool.
- **No hype adjectives.** No "revolutionary", "game-changing", "10x". FiveM
  devs have seen a thousand Tebex pages and are immune.
- **Builder-to-builder voice.** "I built this because X was annoying" beats
  "Introducing RP Forge". First person, not corporate.

---

## 7. What to do next (ranked by leverage)

1. **Fix the headline** — FiveM, not GTA 6. Biggest free win available.
2. **Ship one free generation** — removes the top objection and the top
   competitor advantage.
3. **Get listed in the comparison round-ups** — SwisserAI's article ranks for
   the exact buying query and we're absent.
4. **Post the existing 20+ videos.** They're built, cut, captioned and sitting
   unused in `promo/`. This is done work earning nothing.
5. **Get 3 real users and one public testimonial.**
