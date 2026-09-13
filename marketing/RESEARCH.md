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
