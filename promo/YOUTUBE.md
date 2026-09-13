# YouTube pack — 3 promo videos

Files in this folder:

| Video | Length | Thumbnail |
|---|---|---|
| `rpforge-heist.mp4` | 44s | `thumbnails/heist.png` |
| `rpforge-heist-broll.mp4` | 48s | `thumbnails/heist.png` |
| `rpforge-hud.mp4` | 38s | `thumbnails/hud.png` |
| `rpforge-hud-broll.mp4` | 42s | `thumbnails/hud.png` |
| `rpforge-mdt.mp4` | 38s | `thumbnails/mdt.png` |
| `rpforge-mdt-broll.mp4` | 42s | `thumbnails/mdt.png` |

Each `-broll` file is the same cut behind a ~4-second cinematic cold open
(Minimax Hailuo 2.3, 1080p, 10 Higgsfield credits each — 30 total):

| Video | Cold open |
|---|---|
| heist | vault door cracking open, light spilling out, sparks and smoke |
| hud | supercar accelerating through a neon rain-slicked city at night |
| mdt | patrol-car interior, camera swinging onto a glowing terminal in the rain |

**Why 4 seconds:** 50-60% of viewer drop-off happens in the first three
seconds, and the guidance is to keep an intro under 5 seconds or cut it
entirely. The earlier 10-second opens were long enough to cause that cliff.

For each script upload the `-broll` version **or** the plain one, not both —
same thumbnail and description either way.

**Before you upload:** YouTube Studio has an "altered or synthetic content"
disclosure setting that applies to realistic synthetic footage. These cold
opens are photorealistic, so that setting is the one to consider. Nothing in
the videos' own text claims gameplay — the footage on screen after the open is
real screen capture of the generator.

## Launch trailer

`rpforge-launch.mp4` (1920x1080, 38s) and `shorts/rpforge-launch-short.mp4`
(1080x1920, 38s) — the announcement cut, ending on **LAUNCHING IN 2 DAYS**.
Covers: `covers/launch.png`, `covers/launch-short.png`.

Unlike everything else here it is not screen capture; it is rendered
deterministically from `launch/scene.html` (see `launch/README.md`), so it can
be rebuilt from the repo at any time. The Lua on screen is still real — verbatim
`generated/rpf_bankheist/server.lua`.

**It carries a relative countdown, so it expires.** "In 2 days" is on screen with
no date. Post it the day it is rendered, or re-render with a different number.

---

## Showcase — "actually running"

`rpforge-mdt-real.mp4` (1920x1080, 52.5s). Cover: `covers/mdt-real.png`.

Not a tour of the web app: one generated resource (`generated/rpf_mdt`) doing
real work. Its `server.lua` is loaded unmodified on Lua 5.4 against a real
MariaDB carrying its own generated schema, and its own NUI is driven in a real
browser against that. Every gate, validation and row on screen is the resource
deciding. Built by `promo/showcase/` — see `promo/showcase/README.md`.

The last card is a **what's real / what's stubbed** ledger, and it says plainly
that qb-core/ox_lib/oxmysql are stubbed, that no FiveM server is running (that
needs a Cfx licence key), and that none of it is gameplay footage. That card is
the point of the video — don't cut it.

---

## Shorts (9:16)

`shorts/` holds a vertical recut of each video, 1080x1920, for YouTube Shorts,
Reels and TikTok:

| Short | Length |
|---|---|
| `shorts/rpforge-heist-short.mp4` | 35s |
| `shorts/rpforge-hud-short.mp4` | 30s |
| `shorts/rpforge-mdt-short.mp4` | 29s |

These are not letterboxed crops of the landscape cut. Each is rebuilt for a
phone: the cold open is centre-cropped to 9:16, the title and outro cards are
re-rendered at 1080x1920, and the body frames the generator's code panel as a
1080x1080 window over a blurred backdrop, with the hook above it and the
feature line below. The panel crop (`620x620` at `695,290` in the capture) is
the same in the streaming and finished-result layouts, so the window never
jumps.

All under 60s, so they qualify as Shorts. Silent — add music on upload.

## Covers

`covers/` holds:

| File | Size | Use |
|---|---|---|
| `covers/short-heist.png` | 1080x1920 | Shorts cover |
| `covers/short-hud.png` | 1080x1920 | Shorts cover |
| `covers/short-mdt.png` | 1080x1920 | Shorts cover |
| `covers/channel-banner.png` | 2560x1440 | Channel banner |

The landscape thumbnails for the normal videos are still in `thumbnails/`
(1280x720).

The banner is built to YouTube's crop rules: every element sits inside the
centre **1546x423** safe area, which is the only region guaranteed to survive
on a TV or phone. The headline is set on a single line for that reason — at a
larger size it wrapped, overflowed the safe box and got cropped.

## Walkthrough videos — "How it works"

The onboarding format: how to start, what you get, ending on Coming Soon.
**One per script**, each using that script's own generation footage and its own
NUI, plus a combined version covering all three.

| Script | 16:9 | 9:16 Short | Covers |
|---|---|---|---|
| Bank heist | `rpforge-heist-howto.mp4` (77s) | `shorts/rpforge-heist-howto-short.mp4` (51s) | `covers/heist-howto.png` · `covers/heist-howto-short.png` |
| HUD | `rpforge-hud-howto.mp4` (69s) | `shorts/rpforge-hud-howto-short.mp4` (46s) | `covers/hud-howto.png` · `covers/hud-howto-short.png` |
| Police MDT | `rpforge-mdt-howto.mp4` (72s) | `shorts/rpforge-mdt-howto-short.mp4` (48s) | `covers/mdt-howto.png` · `covers/mdt-howto-short.png` |
| All three | `rpforge-how-it-works.mp4` (95s) | `shorts/rpforge-how-it-works-short.mp4` (55s) | `covers/howto.png` · `covers/howto-short.png` |

Landscape covers are 1280x720, Shorts covers 1080x1920. Every Short is under
the 60s limit. All silent — add music on upload.

Structure, identical across all of them, with each step card followed by the
real footage of that step:

1. **&lt;Script&gt;, built by AI** — logo, what it is
2. **1 · Pick your framework** — the framework and model-tier pickers
3. **2 · Describe it in plain English** — that script's brief being typed
4. **3 · Hit Generate** — the generation streaming live
5. **What you get** — the finished 9-file resource and its file tabs
6. **And the UI actually works** — that script's NUI running
7. **Coming Soon**

Nothing is mocked up: the app footage is each script's real generation run, and
the NUI footage is the generated interfaces actually running (`nui-demos/`).

Built by `build_script_video.sh <slug> <recDir> <nuiFile> <submit> <complete>
<end> <wide|tall>`, so re-cutting any of them is one command.

---

# Description — What RP Forge does (presenter cut)

| File | Ratio | Length | Cover |
|---|---|---|---|
| `rpforge-what-it-does.mp4` | 16:9 | 46s | `covers/what-it-does.png` |
| `shorts/rpforge-what-it-does-short.mp4` | 9:16 | 46s | `covers/what-it-does-short.png` |

Silent — add music on upload. Hosted by the RP Forge avatar; he is **not**
lip-synced (see `promo/presenter/README.md` for why), so nothing on screen
implies he is speaking.

**Title**
> Everything RP Forge does, in 45 seconds

Alternates:
- Describe a FiveM script. Get the whole resource.
- The AI that writes your FiveM scripts — QBCore, ESX, Qbox

**Description**
```
RP Forge writes complete FiveM resources from a plain-English description.

Not a snippet — the whole thing: fxmanifest, config, client, server, the NUI and the SQL schema. QBCore, ESX, Qbox or Standalone.

Already have a script on the wrong framework? Paste the whole resource in and get it converted, every file, cross-file consistent.

Then push it to your server. Pair your FiveM server once and deploy any generation from the browser.

No subscription. Credits are bought once and never expire, one credit is one generation, and a generation that fails doesn't charge you.

The Police MDT at 0:13 is real footage of a generated resource actually running against a real database — not a mockup.

https://www.rpforge.co

0:00 What it is
0:06 One prompt, the whole resource
0:13 A generated script, actually running
0:21 Framework converter
0:27 Deploy to your server
0:32 Pricing
0:38 rpforge.co

#FiveM #QBCore #ESX #Qbox #FiveMScripts #GTARP #AI #FiveMDevelopment
```

**Tags**
`fivem, fivem scripts, qbcore, esx, qbox, fivem script generator, ai fivem, gta rp, fivem development, ai code generation, roleplay server, fivem server, lua, fivem mdt`

**Short description**
```
Describe a FiveM script, get the whole resource — manifest, client, server, NUI, SQL. QBCore, ESX, Qbox. Convert between frameworks, deploy from the browser. Credits never expire. rpforge.co
#FiveM #QBCore #GTARP #AI
```

---

# Description — rpf_mdt, actually running

| File | Ratio | Length | Cover |
|---|---|---|---|
| `rpforge-mdt-real.mp4` | 16:9 | 52.5s | `covers/mdt-real.png` |

Silent — add music on upload.

**Title**
> My AI wrote a FiveM police MDT. Here it is actually running.

Alternates:
- I ran an AI-generated FiveM resource for real — not just the generator UI
- AI-generated Police MDT, running against a real database
- Does AI-generated FiveM code actually work? I ran it to find out

**Description**
```
Every AI script demo shows you the generator. Almost none show you the script running.

So this one does. This is rpf_mdt — a Police MDT that RP Forge generated for QBCore — doing real work.

Its server.lua is loaded unmodified and executed on Lua 5.4, the version its own fxmanifest declares. The database is MariaDB, with the schema created by the resource's own generated install.sql. The interface is the resource's own NUI — its HTML, CSS and JS straight off disk — driven by real clicks against that database.

Everything you see decided on screen is the generated code deciding it:

— An off-duty officer and a mechanic both get refused. Job, duty and grade are re-checked server-side; the client never decides.
— A plate typed as "  47ktz881  " comes back as 47KTZ881, flagged stolen, with the owner joined on. The resource trims it and upper-cases it itself.
— A report with an empty title is rejected. So is one over 100 characters. So is one filed by the mechanic.
— A grade 1 officer can't serve a warrant. A grade 3 can. Serving the same warrant a second time fails — the UPDATE carries AND status = 'active', so it matches zero rows. Two officers racing the same warrant cannot both win.

That last one is the part I'd want to see if I were buying. It's a real race condition guard, proven against a real database.

Now the honest half, and it's the last card in the video rather than buried here:

qb-core, ox_lib and oxmysql are stubbed — they're third-party resources, not mine to ship, so only their API surface is provided. The NUI-to-client-to-server hop is HTTP here; CEF does that in FiveM. No FiveM server is running: FXServer won't start any resource without a Cfx licence key. And there's no game world in this — none of it is gameplay footage and it doesn't pretend to be.

Test on your own dev server before going live. That goes for any generated script, mine included.

RP Forge is live.
https://www.rpforge.co

0:00 The resource
0:10 Citizen search
0:13 Plate lookup
0:17 Serving a warrant
0:21 Filing a report
0:33 server.lua on real Lua 5.4
0:46 What's real, what's stubbed

#FiveM #QBCore #FiveMPolice #FiveMScripts #GTARP #AI #FiveMDevelopment
```

**Tags**
`fivem, fivem mdt, police mdt, qbcore mdt, fivem police scripts, qbcore scripts, fivem scripts, gta rp, fivem development, fivem ai, ai code generation, ai generated code, fivem server, roleplay server, lua`

**Short description**
```
Not the generator — the generated script. An AI-written QBCore police MDT running on real Lua against a real MariaDB, gates and all. What's stubbed is on screen at the end. RP Forge — live at rpforge.co
#FiveM #QBCore #GTARP #AI
```

---

# Description — Launch trailer

| File | Ratio | Length | Cover |
|---|---|---|---|
| `rpforge-launch.mp4` | 16:9 | 38s | `covers/launch.png` |
| `shorts/rpforge-launch-short.mp4` | 9:16 | 38s | `covers/launch-short.png` |

Silent — add music on upload. **The countdown is relative: it says "in 2 days"
with no date on screen, so it is only correct if posted the day it was rendered.**

**EXPIRED — do not upload as-is.** It ends on "LAUNCHING IN 2 DAYS" and RP Forge
went live on 2026-09-06. Re-render with different copy (`s7l1`/`s7l2` in
`promo/launch/scene.html`) or use the presenter cut below instead.

**Title**
> RP Forge — launching in 2 days

Alternates:
- I built an AI that writes FiveM scripts. It launches in 2 days.
- Lore, missions, NPCs and full FiveM scripts — RP Forge launches in 2 days

**Description**
```
RP Forge launches in 2 days.

Describe what you want in plain English and get a complete FiveM resource back — fxmanifest, config, client, server, NUI and SQL — for ESX, QBCore or Qbox. Lore, missions and NPCs too.

Paste a whole resource in and convert it between frameworks. Pair your FiveM server once and push any generation straight to it.

No subscription. Credits are bought once and never expire, one credit is one generation, and a generation that fails doesn't charge you.

The code panel in this video is real output — it's the server.lua from a generated bank heist, not a mockup.

https://www.rpforge.co

0:00 RP Forge
0:06 What it makes
0:11 ScriptForge writes a resource
0:21 Framework converter
0:25 Deploy to your server
0:29 Pricing
0:32 Launching in 2 days

#FiveM #QBCore #ESX #FiveMScripts #GTARP #GTA6 #AI #FiveMDevelopment
```

**Tags**
`fivem, fivem scripts, qbcore, esx, qbox, fivem script generator, gta rp, gta 6 rp, fivem development, fivem ai, ai code generation, roleplay server, fivem server, lua`

**Short description**
```
RP Forge launches in 2 days. Describe a FiveM script, get the whole resource — manifest, client, server, NUI, SQL. ESX, QBCore, Qbox. No subscription, credits never expire. https://www.rpforge.co
#FiveM #QBCore #GTARP #AI
```

---

# Description — Deploy to Server

| File | Ratio | Length | Cover |
|---|---|---|---|
| `rpforge-deploy.mp4` | 16:9 | 49s | `covers/deploy.png` |
| `shorts/rpforge-deploy-short.mp4` | 9:16 | 43s | `covers/deploy-short.png` |

**Both have a narration track** — the only videos in the set that aren't silent.
See `HOW-TO-ADD-SOUND.md`.

**Title**
> Deploy a FiveM resource to your server straight from the browser

Alternates:
- I built one-click deploy into my FiveM script generator
- From browser to server: deploying an AI-generated FiveM resource

**Description**
```
Generating a script is only half the job. You still have to get it onto the server.

So I built deploy into RP Forge. Pair your server once, then push any generation to it from the browser — no FTP, no zip, no dragging folders around.

How it works: you drop a small companion resource into your server, run a pairing code in the console, and the server shows up in your dashboard. From then on, every generation has a Deploy button.

Deploying is free. The generation was already paid for when you made it — pushing it to a server doesn't cost another credit.

One honest note, and it's in the video: the last step is manual. FiveM's server sandbox won't let one resource write into another resource's folder at runtime, so the files are staged inside the companion's own folder and you move them into resources/ and run ensure. Everything up to that point is automatic. I'd rather show you that than pretend it's one click.

RP Forge is live.
https://www.rpforge.co

0:00 Pairing your server
0:17 Deploying a generation
0:34 The one manual step

#FiveM #QBCore #ESX #FiveMScripts #GTARP #AI #FiveMDevelopment
```

**Tags**
`fivem, fivem deploy, fivem server, deploy fivem script, fivem scripts, qbcore, esx, fxserver, fivem resource install, gta rp, fivem development, fivem ai, ai code generation, roleplay server`

**Short description**
```
Pair your FiveM server once, then push any generated resource to it from the browser. Deploying is free. Last step's manual — the sandbox won't allow otherwise. RP Forge — live at rpforge.co
#FiveM #QBCore #GTARP #AI
```

---

# Description — Framework Converter

| File | Ratio | Length | Cover |
|---|---|---|---|
| `rpforge-convert.mp4` | 16:9 | 51s | `covers/convert.png` |
| `shorts/rpforge-convert-short.mp4` | 9:16 | 39s | `covers/convert-short.png` |

**Title**
> I pasted a whole QBCore resource into my AI and got ESX back

Alternates:
- Convert a FiveM resource from QBCore to ESX in one paste
- My AI converts whole FiveM resources between frameworks — 8 files, one click

**Description**
```
Converting a FiveM script between frameworks is the boring half of running a server. Every money call, every job check, every event name, across every file — and if you miss one, it breaks quietly.

So I built it into my AI. Paste the whole resource, pick the target framework, done.

In this video I paste the complete 8-file QBCore bank heist — fxmanifest, config, client, server, the NUI and the SQL — and get ESX back in one pass:

exports['qb-core']:GetCoreObject()      →  exports['es_extended']:getSharedObject()
player.Functions.GetItemByName(item)    →  xPlayer.getInventoryItem(item)
player.Functions.AddMoney('black_money')→  xPlayer.addAccountMoney('black_money')
dependencies { 'qb-core' }              →  dependencies { 'es_extended' }

The SQL schema passes through untouched, because it's framework-agnostic — and I checked it byte for byte.

It's one charge for the whole resource, not per file.

I also checked the output rather than trusting it: no QBCore idioms left anywhere in the code, the converted server file loads and runs on an ESX runtime, and the security fix that was in the original is still there afterwards.

RP Forge is live.
https://www.rpforge.co

0:00 Pasting a whole QBCore resource
0:17 Converting
0:28 The converted resource
0:41 What actually changed

#FiveM #QBCore #ESX #FiveMScripts #GTARP #AI #FiveMDevelopment
```

**Tags**
`fivem, fivem scripts, qbcore to esx, esx to qbcore, framework converter, fivem converter, qbcore, esx, qbox, convert fivem script, gta rp, fivem development, fivem ai, ai code generation, fivem server, roleplay server`

**Short description**
```
Paste a whole QBCore resource, get ESX back — 8 files, one pass, one charge. Every money call and job check rewritten; the SQL left alone. RP Forge — live at rpforge.co
#FiveM #QBCore #ESX #GTARP #AI
```

---

# Descriptions — walkthrough videos

Chapters below are checked against the real cut and against YouTube's rules:
first chapter at 0:00, at least three, none shorter than 10 seconds. Replace
`https://www.rpforge.co` before uploading.

## 1 — Bank Heist walkthrough (`rpforge-heist-howto.mp4`, 1:17)

**Title**
> I described a bank heist to my AI — it wrote all 9 files

**Description**
```
I built an AI that writes complete FiveM resources from a plain-English description. Not snippets. The whole resource.

In this video I ask it for a Pacific Standard bank heist on QBCore: thermite required, at least 4 police online, an NUI circuit-tracing minigame on the vault door, a drilling progress bar, a dirty-money payout, and a 2-hour cooldown stored in MySQL so it can't be farmed.

It wrote 9 files — fxmanifest.lua, config.lua, client.lua, server.lua, sql/install.sql, a full html/css/js NUI, and a README.

At the end you can see the generated minigame actually running: tracing a path across the grid, a failed attempt burning one of the three tries, then a winning path.

Everything here is real screen capture — the generator running, and the generated UI running. There's no gameplay footage in this one.

RP Forge is live.
https://www.rpforge.co

0:00 What it is, and picking the framework
0:20 Describing the heist in plain English
0:30 The AI writes every file
0:44 What you actually get
0:59 The minigame, running

#FiveM #QBCore #FiveMScripts #GTARP #AI #FiveMDevelopment
```

**Tags**
`fivem, fivem scripts, qbcore, qbcore scripts, fivem bank heist, fivem heist script, fivem nui, gta rp, fivem development, fivem ai, ai code generation, fivem server, roleplay server, fivem resource`

## 2 — HUD walkthrough (`rpforge-hud-howto.mp4`, 1:09)

**Title**
> My AI built a complete FiveM HUD from one paragraph

**Description**
```
One prompt, one complete QBCore HUD resource — written by an AI I built.

I asked for circular status rings (health, armour, hunger, thirst, stamina, voice), a vehicle panel with speedometer, fuel, engine health and seatbelt, a settings menu to toggle each element, kmh/mph switching, HUD scale, and per-player preferences saved to MySQL and reloaded on join.

It wrote 9 files including the full NUI and the SQL schema. The server side clamps the scale, coerces the booleans and uses prepared statements, so a modded client can't push junk into your database.

At the end you can see the generated HUD actually running — rings draining, speedometer climbing, fuel and engine bars, seatbelt indicator.

Real screen capture throughout: the generator, then the generated interface.

RP Forge is live.
https://www.rpforge.co

0:00 What it is, and picking the framework
0:19 Describing the HUD
0:30 The AI writes every file
0:42 What you actually get
0:55 The HUD, running

#FiveM #QBCore #FiveMHUD #GTARP #AI #FiveMDevelopment
```

**Tags**
`fivem, fivem hud, qbcore hud, fivem scripts, qbcore scripts, fivem ui, fivem nui, gta rp, fivem development, fivem ai, ai code generation, fivem server, roleplay server`

## 3 — Police MDT walkthrough (`rpforge-mdt-howto.mp4`, 1:12)

**Title**
> My AI wrote a full police MDT for FiveM — citizens, vehicles, reports, warrants

**Description**
```
A mobile data terminal is one of the bigger things you can ask for on a QBCore server. Four tabs, a lot of database work, and every write has to be validated server-side or your officers can be spoofed.

I described it in one paragraph and the AI I built wrote the whole resource: citizen search with licences and criminal record, plate lookup with registered owner and stolen flag, incident reports with charges, and active warrants you can mark as served — plus the SQL schema for every table.

Every callback re-checks the officer's job and rank on the server and uses parameterised queries. Nothing is trusted from the NUI.

At the end you can see the generated MDT actually running — searching a citizen, pulling up their record and registered vehicles with the stolen flag, then reports and warrants.

Real screen capture throughout: the generator, then the generated interface.

RP Forge is live.
https://www.rpforge.co

0:00 What it is, and picking the framework
0:21 Describing the MDT
0:31 The AI writes every file
0:41 What you actually get
0:54 The MDT, running

#FiveM #QBCore #FiveMPolice #GTARP #AI #FiveMDevelopment
```

**Tags**
`fivem, fivem mdt, police mdt, qbcore mdt, fivem police scripts, qbcore scripts, fivem scripts, gta rp, fivem development, fivem ai, ai code generation, fivem server, roleplay server`

## Shorts descriptions

Shorts don't use chapters and the description is barely shown — keep it to a
line plus tags.

**Heist Short**
```
I described a bank heist to my AI and it wrote all 9 files — Lua, NUI minigame, SQL schema. The minigame at the end is the generated one, running. RP Forge — live at rpforge.co
#FiveM #QBCore #GTARP #FiveMScripts #AI
```

**HUD Short**
```
One paragraph in, a complete QBCore HUD out — rings, vehicle panel, saved settings, 9 files. That's the generated HUD running at the end. RP Forge — live at rpforge.co
#FiveM #QBCore #FiveMHUD #GTARP #AI
```

**MDT Short**
```
Citizens, vehicles, reports, warrants — a full police MDT written by AI from one paragraph. The terminal at the end is the generated one. RP Forge — live at rpforge.co
#FiveM #QBCore #FiveMPolice #GTARP #AI
```

## Pinned comment (all six)

```
These resources are generated and statically validated — Lua and JS
syntax-checked, manifest verified, server logic and the NUI both exercised.
They have not been run on a live FiveM server in this video. Test on your own
dev server before going live.
```

---

# Descriptions — original promo cuts

## 1 — Bank Heist

**Title**
> I described a bank heist to my AI and it wrote the whole FiveM resource

Alternates:
- My AI wrote a QBCore bank heist with an NUI minigame — in one prompt
- FiveM bank heist script, written by AI in under 3 minutes

**Description**
```
I built an AI that writes complete FiveM resources from a plain-English description — not snippets, the whole thing.

In this video I asked it for a Pacific Standard bank heist for QBCore: thermite item required, 4 police minimum, an NUI circuit-tracing minigame on the vault door, a drilling progress bar, dirty-money payout and a 2-hour MySQL cooldown so it can't be farmed.

It produced 9 files: fxmanifest.lua, config.lua, client.lua, server.lua, sql/install.sql, a full html/css/js NUI, and a README.

Everything you see is real screen capture of the tool running — no gameplay footage in this one, this is the generation itself.

Try it: https://www.rpforge.co

00:00 The prompt
00:06 ScriptForge writes the resource
00:29 The finished resource

#FiveM #QBCore #FiveMScripts #GTARP #AI
```

**Tags**
`fivem, fivem scripts, qbcore, qbcore scripts, fivem bank heist, fivem heist script, gta rp, fivem development, fivem ai, ai code generation, fivem nui, fivem server, roleplay server, fivem resource`

---

## 2 — HUD

**Title**
> My AI built a complete FiveM HUD from one sentence

Alternates:
- QBCore HUD script written entirely by AI — status rings, vehicle panel, saved settings
- I asked an AI for a FiveM HUD. It wrote all 9 files.

**Description**
```
One prompt, one complete QBCore HUD resource.

I asked my AI for circular status rings (health, armour, hunger, thirst, stamina, voice), a vehicle panel with speedometer, fuel, engine health and seatbelt, a settings menu to toggle each element, kmh/mph switching, HUD scale — and per-player preferences saved to MySQL and reloaded on join.

It wrote 9 files including the full NUI and the SQL schema. The server side clamps the scale, coerces the booleans and uses prepared statements, so a modded client can't push junk into your database.

This is real screen capture of the generator running.

Try it: https://www.rpforge.co

00:00 The prompt
00:06 ScriptForge writes the resource
00:24 The finished resource

#FiveM #QBCore #FiveMHUD #GTARP #AI
```

**Tags**
`fivem, fivem hud, qbcore hud, fivem scripts, qbcore scripts, fivem ui, fivem nui, gta rp, fivem development, fivem ai, ai code generation, fivem server, roleplay server`

---

## 3 — Police MDT

**Title**
> My AI wrote a full police MDT for FiveM — citizens, vehicles, reports, warrants

Alternates:
- I described a police MDT to an AI and got 9 working files
- QBCore MDT script generated by AI in under 2 minutes

**Description**
```
A mobile data terminal is one of the bigger things you can ask for on a QBCore server — four tabs, a lot of database work, and every write has to be validated server-side or your officers can be spoofed.

I described it in one paragraph and my AI wrote the whole resource: citizen search with licences and criminal record, plate lookup with registered owner and stolen flag, incident reports with charges, and active warrants you can mark served. Plus the SQL schema for every table.

Every callback re-checks the officer's job and rank on the server and uses parameterised queries — nothing is trusted from the NUI.

Real screen capture of the generation, start to finish.

Try it: https://www.rpforge.co

00:00 The prompt
00:06 ScriptForge writes the resource
00:24 The finished resource

#FiveM #QBCore #FiveMPolice #GTARP #AI
```

**Tags**
`fivem, fivem mdt, police mdt, qbcore mdt, fivem police scripts, qbcore scripts, fivem scripts, gta rp, fivem development, fivem ai, ai code generation, fivem server, roleplay server`

---

## Pinned comment (all three)

```
These are generated, statically validated resources — Lua and JS syntax-checked,
manifest verified, no missing files. They have not been run on a live server in
this video. Test on your own dev server before going live.
```

Being upfront about this is worth more than the extra click. FiveM server owners
will find out in ten minutes anyway, and "honest about what it does" is a much
better reputation for a paid tool than "overpromised".
