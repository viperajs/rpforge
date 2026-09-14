---
name: RP Forge Marketing & Growth
description: Positioning, competitive landscape, channels, and go-to-market state for RP Forge
type: marketing
---

Live site: https://www.rpforge.co
**Workspace: the separate repo `viperajs/rpforgemarketing`** (an Obsidian vault the
owner syncs via the Obsidian Git plugin) — NOT a folder in this repo. Marketing
notes were moved out of the product repo on 2026-09-14.

## Positioning
**"Pay for scripts, not for months."** Every direct competitor (RPForger
$9.99/mo, SwisserAI $9.99–39.99/mo, bldr.chat, fivem-ai.com, PixelPilot,
Intelliscripts) is a monthly subscription. RP Forge is prepaid credits that
never expire. FiveM server owners build in bursts, so subscriptions overcharge
them through quiet months. This lane is ours and competitors can't take it
without abandoning their revenue model.

## The three claims that sell
1. **No subscription** — €5 for 10 complete resources, no expiry.
2. **Not charged for broken output** — completeness-gated billing. No competitor
   claims this. Strongest trust line we have, currently invisible in the UI.
3. **Whole resource, deployed** — 9 files including a working NUI, pushed to
   your server from the browser. No competitor found offers deploy.

## Known weaknesses (be first to say them)
- No free tier. PixelPilot and SwisserAI both have one. Top conversion blocker.
- Absent from competitor-authored comparison round-ups that rank for the buying query.
- No public proof — zero testimonials, zero named servers using it.
- Deploy's last step is manual (FiveM sandbox — genuinely unfixable).

## Tone
Builder-to-builder, first person. Show real footage, never mockups. Volunteer
the limitation before anyone asks — the pinned comment on every promo video
admits the scripts weren't run on a live server. Honesty is the positioning,
not a disclaimer. No hype adjectives; FiveM devs are immune to Tebex-speak.

## Open finding — site headline is off-target
The live headline says "AI Tools for GTA 6 Roleplay Servers". The product is
FiveM and buyers search "FiveM script generator" / "QBCore script AI" /
"ESX to QBCore converter". Top item in `BACKLOG.md` (in rpforgemarketing).

## Channels, in order of trust
Cfx.re forum (official, strictest, highest trust — lead with a pure-value
technical post) → r/FiveM, r/FiveMServers → FiveM dev Discords (Mods & Bases,
DevNEXUS — be present a week before posting) → YouTube (20+ finished videos in
`promo/` already built and unposted) → X.

## Assets that exist and are unused
`promo/` holds 6 promo cuts, 4 walkthroughs, 9 Shorts, covers, thumbnails and a
channel banner — all finished. Their descriptions in `promo/YOUTUBE.md` still
say "launching soon" with a `[YOUR LINK]` placeholder; corrected versions are in
`content/youtube-updated.md` (in rpforgemarketing).

## Claim discipline — learned the hard way
Two false claims reached drafts in two nights, both from writing confident copy
without opening the file. **Nothing parses or executes code on the production
path** — `script_validator.py` is "pure string analysis", and `backend/tools/`
(lint, runtime harness, NUI harness) is dev-time only, never in the request
path. So "syntax-checked", "tested" and "runs" are NOT available for product
copy. See `CLAIMS-AUDIT.md` (in rpforgemarketing).

The buyer is technical and will check. Overstating a dev tool fails in the worst
way: they verify, then post about it.

## The best story we have
Our own generated heist shipped a money-duplication exploit — a 300ms debounce
that passed every static check but paid $978,400 against a $40,000 legitimate
maximum when fired 200 times on a runtime stub. We publish it. No competitor
publishes their own exploit, and a technical buyer who sees a vendor admit one
trusts everything else more. Full detail in `OUTPUT-AUDIT.md` (in rpforgemarketing).

## How to apply
Marketing work happens in the **rpforgemarketing** repo, cloned to
`/home/user/rpforgemarketing`. If that path is missing (the container is wiped
between sessions), clone it first:
`git clone https://github.com/viperajs/rpforgemarketing /home/user/rpforgemarketing`

Read `PLAYBOOK.md` first for verified
claims and `CLAIMS-AUDIT.md` before any validation claim — never invent a
product claim. Log every session in `LOG.md` (in rpforgemarketing). Nothing is posted
automatically; all content is prepared for human copy-paste.
