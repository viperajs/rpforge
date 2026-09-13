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
`content/x-twitter.md`.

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
