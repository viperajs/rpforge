---
tags: [research, competitors, channels]
summary: Dated market and channel findings. Append, never rewrite.
updated: 2026-09-14
---

# Market research — RP Forge

Everything here is dated and sourced. Add to it, don't rewrite it.

---

## 2026-09-13 — Competitive landscape (first pass)

**Method:** web search for FiveM AI script generators + the buying queries our
ICP would use.

### Direct competitors found

| Tool | Pricing | Positioning | Source |
|---|---|---|---|
| RPForger.com | $9.99/mo | 12,000-word FiveM system prompt covering Cfx.re natives, ox_lib, QBCore/ESX internals, oxmysql | rpforger.com |
| SwisserAI | Free (250 credits + daily refill) · $9.99 · $19.99 · $39.99 | Grounded on real ox_lib/oxmysql/QBCore/Qbox/ESX APIs; linter catches invented exports | ai.swisser.dev |
| MATO — FiveM Script Creator | freemium | Multi-file generation, error detection, community sharing | fivemscriptcreator.org |
| fivem-ai.com | paid | "most affordable, safe and powerful" | fivem-ai.com |
| PixelPilot AI | freemium, free first prompt, Discord sign-in | ESX/QBCore/ox_lib/standalone | pixelpilotai.com |
| bldr.chat | paid, no free tier | FiveM-specific chat interface. Weakness per SwisserAI: "heavier credit gating" | via swisser comparison |
| Intelliscripts | per-script quota | Script generation only, no debugging/iteration | via swisser comparison |
| ChatGPT / Claude / Cursor | ~$20/mo | General purpose. Documented weakness: "will confidently invent ox_lib.notify_player()" | via swisser comparison |

### The single biggest structural finding

**Every direct competitor is a monthly subscription. We are the only prepaid
credit model found.**

This matters because FiveM server owners build in *bursts* — a flurry of
scripts when setting up or relaunching, then months of nothing. A subscription
charges them through the quiet months. "Pay for scripts, not for months" is a
positioning lane nobody else can take without abandoning their revenue model.

### Second finding — nobody claims completeness-gating

No competitor found claims "you aren't charged for broken output". SwisserAI
comes closest with a linter that catches invented exports, but that's a quality
check, not a billing guarantee. Our `_incomplete_reasons` → `UnusableOutputError`
path is a real, shippable trust differentiator that is currently invisible in
our own marketing.

### Third finding — we are absent from the round-ups

SwisserAI publishes "Best AI Tools for FiveM Devs (2026): 6 Compared & Ranked"
which ranks for the exact high-intent buying query. It lists six tools. RP Forge
is not one of them. Neither are we in the other comparison content found.

These articles are competitor-authored, so we won't get a fair listing there —
but the *format* ranks. Publishing our own honest comparison (including where
competitors beat us) is a viable SEO play.

### Fourth finding — site headline is off-target

The live site headline reads **"RP Forge — AI Tools for GTA 6 Roleplay Servers"**.

The product is a FiveM tool. Our buyers search "FiveM script generator",
"QBCore script AI", "ESX to QBCore converter" — not "GTA 6 roleplay". Every
competitor leads with FiveM and the framework names. This is a free, high-impact
fix and it's the top item in BACKLOG.md.

---

## Where the buyers actually are

| Channel | Why it matters |
|---|---|
| **Cfx.re community forum** | The official FiveM forum. Hundreds of free scripts, highest-trust venue, strictest about promo. Development category is the way in. |
| **r/FiveM, r/FiveMServers** | Reddit. Self-promo rules must be checked before posting. |
| **Discord: Mods & Bases FiveM** | Clean/optimised bases, mods, scripts, mapping, dev help. Server-owner and dev heavy. |
| **Discord: DevNEXUS** | "FiveM Development Hub" — scripters and server owners, resource sharing, tutorials. |
| **disboard.org / discord.me** tags `fivem-scripts`, `fivem-script`, `fivem-community` | Directory of further Discord targets — mine these for the long tail. |
| **YouTube** | Where our 20+ existing promo videos should already be. Search intent for "fivem qbcore hud script" etc. is real and evergreen. |
| **Tebex ecosystem** | Where our buyers currently spend €15-40 per script. The price anchor we're undercutting. |

---

## Open questions to research in later sessions

- [ ] Exact self-promo rules for r/FiveM and r/FiveMServers
- [ ] Cfx.re forum policy on commercial tools in Development vs Resources
- [ ] Actual going rate for a custom FiveM script on Tebex in 2026 (for the price-anchor tweet — currently using a €15-40 estimate that needs verifying)
- [ ] Framework market share: is Qbox genuinely taking share from QBCore?
- [ ] Search volume for "fivem script generator" vs "qbcore script ai" vs "esx to qbcore converter"
- [ ] Do any competitors offer deploy-to-server? (none found so far — worth confirming, it's a headline claim)
- [ ] Which FiveM YouTubers cover tooling, and do any take sponsorships

---

## Sources

- https://ai.swisser.dev/blog/fivem-ai-tool-comparison-2026
- https://ai.swisser.dev/fivem-script-generator
- https://www.rpforger.com/
- https://www.fivemscriptcreator.org/
- https://fivem-ai.com/
- https://pixelpilotai.com/en
- https://xgamingserver.com/blog/fivem-esx-vs-qbcore/
- https://rocketnode.com/blog/how-to-find-fivem-scripts
- https://disboard.org/servers/tag/fivem-scripts
- https://discord.me/servers/tag/fivem-scripts

---

## 2026-09-13, 22:00 UTC — Channel rules + real price anchors

### 🔴 Cfx.re **Releases** category is not available to us

From the official Releases Rules and FAQ (forum.cfx.re/t/releases-rules-and-faq/240725):

> "All paid releases must be sold through **Tebex** and abide to their Acceptable Use Policy."

> Releases must be "a complete product you want to share with others."

> "You may only include links to your Discord server or support website, to your
> Tebex store and to platforms hosting your marketing materials like YouTube but
> not to other social medias platforms."

**Two hard blockers for RP Forge:**
1. We sell through **Stripe**, not Tebex. There is no compliant way to post a
   paid release. Tebex is mandatory, not preferred.
2. The Releases category is scoped to FiveM *resources* — scripts, maps,
   vehicles, assets. RP Forge is a web SaaS tool, not a resource you install.
   It falls outside the category's scope entirely.

**Consequence: drop post R5.** It was written for Releases and cannot be posted
there in any form. Removed from the calendar.

The one useful thing in that rule: a **support website link is explicitly
permitted** on the forum, alongside Discord and YouTube. So a link to
rpforge.co is not inherently forbidden forum-wide — the problem is specifically
the Releases category's Tebex + resource requirements.

### 🟡 Cfx.re forum-wide advertising posture is strict

A moderator thread on Discord/website advertising (forum.cfx.re/t/.../1867140)
records the moderators' stated reasoning: they keep guidelines deliberately
blunt because "it's nearly impossible to scope what is and what isn't allowed"
without heavy manual moderation, so being strict is "more efficient" than
case-by-case exceptions.

Read that as: **a borderline post gets removed rather than judged charitably.**

This does not kill the R1 technical teardown for the Development/Discussion
category — that post's value is the content, and the product mention is a
one-line disclosure at the bottom. But it does mean R1 should be posted with
the expectation that it may be removed, and the disclosure should stay a
disclosure, not a pitch. Consider posting it with no link at all and letting
people ask.

### 🟠 Reddit rules — NOT verified, owner action required

Reddit is unreachable from this environment. `www.reddit.com` is blocked by the
fetch tool, and both `old.reddit.com/r/FiveM/about/rules.json` and
`/about.json` return an empty shell rather than JSON. I could not read the
rules, and I am not going to guess them.

**This stays blocking.** Before posting R2 or R3, open these by hand and read
the sidebar:
- https://www.reddit.com/r/FiveM/about/rules/
- https://www.reddit.com/r/FiveMServers/about/rules/

Look specifically for: a self-promotion ratio rule (commonly "1 in 10 posts"),
an outright ban on advertising or commercial links, a minimum account
age/karma gate, and whether a flair is required. Any of the first two changes
the posts materially.

### ✅ Real price anchors (replaces the unverified €15-40 estimate)

| What | Real 2026 range | Source |
|---|---|---|
| Pre-made store script | **$5–80** depending on category | store/marketplace survey |
| Small custom work (Fiverr tier) | **$80–90** typical; some gigs $5–30 | Fiverr FiveM category |
| Large custom systems (heist, economy core, dispatch, gamemode-scale) | **several hundred to a few thousand USD**, usually milestone-billed | fivesecured.com hire guide |
| Server exclusivity | a meaningful multiple on top | same |
| Source access / copyright transfer | the largest multiple | same |

My original tweet A8 claimed "Tebex pre-made €15-40" and "freelance €50-150 and
two weeks". The pre-made figure was too narrow at both ends and the freelance
figure was too low. **A8 rewritten with sourced numbers** — see
[[x-twitter]].

The stronger comparison is actually against *custom* work, not store scripts:
a store script is a different product (generic, already built, not yours). The
honest anchor is "$80-90 for a small custom script on Fiverr, hundreds to
thousands for a system" vs. our €0.50–€3.20 per generation.

**Sources:**
- https://forum.cfx.re/t/releases-rules-and-faq/240725
- https://forum.cfx.re/t/poll-allowing-a-discord-advertisement-within-the-releases-section-under-certain-guidelines/1867140
- https://forum.cfx.re/t/paid-content-in-releases/1798669
- https://fivesecured.com/guides/hire-fivem-developer
- https://www.fiverr.com/categories/programming-tech/buy/game-development/customization/fivem

---

## 2026-09-13, 23:15 UTC — FiveM YouTube ecosystem & sponsorship viability

**Question asked:** which FiveM YouTube channels cover tooling, and do any take
sponsorships?

**Short answer: sponsorship is probably a dead end for us, and the reason is
structural rather than budgetary.**

### The FiveM content ecosystem is owned by script stores

Nearly every significant FiveM channel and blog found is the content-marketing
arm of a Tebex script store, not an independent creator:

| Channel / site | What it actually is |
|---|---|
| Quasar Direct (YouTube) | Quasar Store's launch show — "13 scripts releasing LIVE + 11 previews" |
| quasar-store.com/docs, quasaruniversity.com | Quasar's docs + SEO blog |
| fivem-store.com/blog | FiveM Store's SEO blog (multiple near-duplicate "FiveM Scripting Tutorial" posts) |
| ybnlimax.com | YBN Limax Scripts' free-scripts funnel + tutorial blog |
| your-script.com/guides | Another store's guides funnel |
| "TOP 9 MEJORES SCRIPTS FIVEM" style channels | Affiliate/showcase channels monetised by store links |

**Why this blocks sponsorship:** these channels' entire business is selling
finished scripts for $5–80. RP Forge lets their audience generate a bespoke one
for €0.50. We are not a complementary advertiser — we're a substitute for the
product they make their money from. Asking Quasar to sponsor us is asking them
to advertise the thing that undercuts their catalogue.

Independent, non-store FiveM dev channels exist but none surfaced with enough
reach to be worth a paid placement. **Recommendation: drop paid sponsorship from
the plan** until a genuinely independent channel is identified. Don't spend time
pitching stores.

### ⚠️ Caveat on the FiveM marketing advice in circulation

Most FiveM growth writing (fivemcoach.com, rocketnode.com and similar) is about
advertising a **server** to **players**. We sell a tool to **server owners and
devs**. The advice does not transfer wholesale — "partner with streamers for
in-game perks" is meaningless for us, because our buyer isn't looking for
somewhere to play.

One idea from it does transfer, and it's the useful one:

> Channels that **compound** (clips, creators, forum presence, partnerships)
> build an asset you keep. Channels you **rent** (listing sites, paid upvotes,
> ads) buy a spike that ends when the spend ends.

That maps cleanly onto our situation: our 20+ finished videos and the comparison
article are compounding assets. There is no rentable channel worth buying here
anyway, which makes the choice easy.

Its explicit don'ts are worth keeping: no mass DMs, no bought Discord members,
and **don't advertise while you have a retention problem**. That last one is
pointed for us — we have no free tier and no public proof yet, so paid traffic
would land on a page with a €5 wall and nothing to establish trust. Fix the
funnel before buying attention. (Not that we're buying any.)

### 🟢 The real opening: educational SEO, not sponsorship

The most interesting finding is what those store blogs are *doing*. They publish
volumes of beginner content — "FiveM Lua Scripting Tutorial for Beginners
(2026)", "Master Lua Coding & Create Custom Game Servers" — aimed at people
learning to build their own scripts.

**Those readers are precisely our ICP.** Someone searching "how do I write a
FiveM script" is someone who needs scripts and doesn't have a developer. The
stores capture that traffic and funnel it to pre-made scripts. We could capture
it and funnel it to a tool that writes the script.

And critically: **this content is weak.** fivem-store.com alone has several
near-duplicate "FiveM Scripting Tutorial" posts, which is a signal of
volume-over-quality SEO. That's beatable with one genuinely good guide.

This is the same play as the comparison article and it reinforces it: **owned
educational content is our best channel**, not because it's clever, but because
every other route is either closed (Cfx.re Releases), unverified (Reddit), or
structurally hostile (store-owned YouTube).

Consequence: the "blog route" dependency for the comparison article is no longer
a one-article problem. It's the foundation of the primary channel. Raised in
BACKLOG.

### Quality bar worth knowing

Repeated advice across sources: the way to learn good FiveM code is to read
**Overextended's** open-source resources (ox_lib, oxmysql). That's the community's
reference standard. Worth checking our generated output against it — if our
resources read like Overextended's, that's a defensible quality claim; if they
don't, that's a product gap worth knowing about before someone else says it.

**Sources:**
- https://fivemcoach.com/en/blog/how-to-advertise-fivem-server
- https://rocketnode.com/blog/how-to-advertise-your-fivem-server
- https://www.youtube.com/watch?v=fSiyN-pgI5k (Quasar Direct)
- https://fivem-store.com/blog/fivem-scripting-tutorial-step-by-step-guide-to-master-lua-mods-servers/
- https://ybnlimax.com/blog/fivem-lua-scripting-tutorial-beginners/
- https://www.your-script.com/guides/fivem-lua-basics-guide
- https://forum.cfx.re/t/tutorial-fivem-scripting-for-beginners-lua/2490950

---

## 2026-09-14, 00:30 UTC — Output quality vs. the community bar (BACKLOG #4b, first pass)

> 🔴 **CORRECTED 2026-09-14 01:30 — read [[OUTPUT-AUDIT]] instead.**
> This entry credits the `grabsLeft` counter to the generator. It is wrong.
> `grabsLeft` is a **hand patch** (commit `d6528af`); the generated code
> contained a money-duplication exploit that paid $978,400 against a $40,000
> legitimate maximum. The error was writing this up without checking the file's
> git history first. The rest of the entry — ox_lib/oxmysql stack, manifest
> correctness, distance and job checks — holds and is re-verified in the audit.

**Question:** the community's stated standard for good FiveM code is
"read Overextended's resources" (ox_lib, oxmysql). Does our output meet it?

**Method:** inspected a real generated resource committed in the repo —
`generated/rpf_bankheist/` — rather than generating a fresh one.

### ✅ It builds on the Overextended stack, not around it

```lua
shared_scripts { '@ox_lib/init.lua', 'config.lua' }
server_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua' }
dependencies { 'ox_lib', 'qb-core', 'oxmysql' }
```

This is the right answer and worth knowing we get it right. Generated FiveM code
commonly reinvents what ox_lib already provides, or invents ox_lib functions
that don't exist (`ox_lib.notify_player()` being the canonical hallucination).
Ours declares the real dependencies and uses the real init paths.

Manifest is also correct on the two things that silently break resources:
`fx_version 'cerulean'` and `game 'gta5'` (not `'gtav'`).

### ✅ The server-side security posture is real, not decorative

Concrete patterns found in `generated/rpf_bankheist/server.lua`:

| Pattern | What it prevents |
|---|---|
| Server-side distance check with a latency margin (`> Config.InteractDist + 3.0`) | Triggering the heist from across the map |
| Police count checked server-side via `GetQBPlayers()`, testing both `job.name`/`job.type` **and** `onduty` | Off-duty officers counting toward the gate |
| `grabsLeft` per-player counter **in addition to** a grab debounce | A modded client minting dirty money by spamming the event — the debounce alone only limits speed, not total |
| Payout share computed server-side (`sharePerPlayer`) | Client-supplied amounts |

The `grabsLeft` comment in the generated source explicitly reasons about the
modded-client case. That's a distinction worth noting: it isn't just doing the
safe thing, it's doing it *for the stated reason*.

### What this licenses us to claim publicly

**Claimable, with evidence:**
- Generated resources declare and use the real ox_lib/oxmysql stack.
- Server-side validation of job, rank, on-duty status, distance and action
  budgets is present in real generated output.
- Money amounts are server-derived, not client-supplied.

**Still NOT claimable:**
- That every generation reaches this standard. **One resource inspected.** This
  is one good sample, not a measured rate. Do not turn it into "always".
- Anything about runtime behaviour on a live server. Nothing here was executed.

**To make it a real claim:** sample 5–10 generations across tiers and resource
types and record how many clear each check. Until then the honest phrasing is
"here is a resource it produced, go read it" — which is strong enough, and
happens to be more persuasive than a percentage anyway.

### Marketing consequence

This is the proof the playbook says we're missing. The strongest asset we have
isn't a claim about quality — it's a real generated resource someone can read.
Consider publishing `generated/rpf_bankheist/` as a browsable sample, and
quoting from it in content (the security guide written this shift already does).
