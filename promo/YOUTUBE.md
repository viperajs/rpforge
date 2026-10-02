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

# Description — Everything in RP Forge (frame-by-frame film)

| File | Ratio | Length | Sound |
|---|---|---|---|
| `rpforge-everything.mp4` | 16:9, 1920x1080, **60 fps** | 1:42 | Yes — synthesized soundtrack + SFX |

The whole product in one video: describe → free plan → build every file →
validation → the three models → change it by chatting → framework converter →
deploy to server → history and zip download → English/Bulgarian → pricing.

**This one is motion graphics, not screen capture.** The app UI is recreated in
HTML to match the real thing (same copy, same prices, same flow) and animated
frame by frame (`tools/video/film/`). Don't describe it as real screen capture —
the walkthrough videos below are the ones that are.

**The soundtrack is ours** — synthesized by `tools/video/film/score.js`, not a
library track — so it can't draw a Content ID claim. Swap it for music from
YouTube's Audio Library if you prefer; `node film/render.js --silent` gives a
silent cut.

**Prices on screen are the regular ones** (€4.99 / €19.99 / €54.99). While the
launch promo runs the site shows lower prices, which only ever surprises a
viewer in their favour.

**Title**
> Everything RP Forge does, in 100 seconds — AI-built FiveM resources

Alternates:
- From one sentence to a running FiveM resource — the whole RP Forge tour
- Describe it, plan it, build it, ship it: RP Forge in 100 seconds

**Description**
```
RP Forge writes complete FiveM resources from a plain-English description — and this is everything it does, in about a hundred seconds.

Describe the script you want. You get a plan first, and plans are always free. When it looks right, build it: the manifest, config, client, server, NUI and a README, streamed in live.

Every build is checked before you pay. If it comes back cut off or broken, it's retried — and if it still isn't usable, you're not charged.

Three models, one price each: Standard (1 credit), Advanced (4) and RPForge 2.0 (8).

Change anything by chatting. Convert whole resources between QBCore, ESX and Qbox in one pass. Pair your server once and deploy any build from the browser — deploying is free. Every build is kept, with a zip and a README. The site speaks English and Bulgarian.

No subscription. Credit packs, and credits never expire.

Try it: https://www.rpforge.co

0:00 RP Forge in ten seconds
0:10 Describe it — get a free plan
0:22 Build every file
0:34 Validation and the three models
0:46 Change it by chatting, convert frameworks
1:04 Deploy to your server
1:16 History, Bulgarian, pricing

#FiveM #QBCore #ESX #Qbox #FiveMScripts #GTARP #AI #FiveMDevelopment
```

Chapters are checked against YouTube's rules: first at 0:00, all at least 10
seconds.

**Tags**
`fivem, fivem scripts, fivem ai, ai script generator, qbcore, esx, qbox, qbcore scripts, esx scripts, framework converter, fivem deploy, gta rp, fivem development, ai code generation, fivem server, roleplay server, rp forge`

**Pinned comment**
```
The UI in this video is an animated recreation of the app — same flow, same copy, same prices. Want to see the real thing? The walkthrough videos on the channel are straight screen capture.
```

---

# Description — 15-second Short (`shorts/rpforge-15s-short.mp4`)

1080x1920, 60 fps, 15 s, **with sound** (the same synthesized score, cut for
the Short). Built to stop the scroll: the first second is a word-per-beat hook,
"STOP / WRITING / FIVEM / SCRIPTS / BY HAND.", then one sentence typed, the
whole resource appearing file by file with a VALIDATED stamp, five feature
cards on the beat, and the logo strike into rpforge.co. Like the long film it
is motion graphics, not screen capture.

The ending fades to black and the hook starts from a bold word on frame 0, so
it loops cleanly — loops count toward Shorts retention.

**Title**
> Stop writing FiveM scripts by hand

**Description**
```
One sentence in, a whole FiveM resource out — manifest, config, client, server, NUI and a README. Checked before you pay: broken builds cost nothing. QBCore, ESX, Qbox. Plans are free. https://www.rpforge.co
#FiveM #QBCore #ESX #GTARP #FiveMScripts #AI
```

---

# Descriptions — three more 15-second Shorts

All 1080x1920, 60 fps, with sound, motion graphics (not screen capture). Every
caption below is under 100 characters, so it fits a Shorts title or a TikTok
caption as-is.

| File | Hook | Caption (≤100 chars) |
|---|---|---|
| `shorts/rpforge-convert-15s.mp4` | Got a QBCore script on an ESX server? | `Got a QBCore script on an ESX server? Convert it in one pass. rpforge.co #FiveM #QBCore #ESX` |
| `shorts/rpforge-deploy-15s.mp4` | Still uploading every script? | `Still uploading every FiveM script by hand? Push it from the browser. rpforge.co #FiveM #GTARP` |
| `shorts/rpforge-not-charged-15s.mp4` | AI wrote broken code? You pay 0. | `AI wrote broken code? You pay 0. Only complete, validated builds count. rpforge.co #FiveM #GTARP` |

| `shorts/rpforge-price-4s.mp4` (4 s) | Six store prices → £270 | `Premium FiveM scripts: £30–£72 each. Or build your own for ≈€1.47. rpforge.co #FiveM #GTARP` |
| `shorts/rpforge-voice-31s.mp4` (31 s, **narrated**) | Stop writing FiveM scripts by hand. | `Stop writing FiveM scripts by hand. Describe it, build it, ship it. rpforge.co #FiveM #GTARP` |

Alternates:
- Convert — `QBCore → ESX in one pass. Whole resource, one charge. rpforge.co #FiveM #QBCore #ESX #Shorts`
- Deploy — `Pair once, deploy any FiveM build from the browser. Deploying is free. rpforge.co #FiveM #Shorts`
- Not charged — `Cut-off build? Credits back. Validated build? Then it counts. rpforge.co #FiveM #FiveMScripts`

The price bumper never names the store or shows its logo, and says "or build
your own", not "the same scripts for less" — keep replies to comments in that
line too.

The deploy Short shows the one manual step (move the folder, run `ensure`) in
its console — don't reply to comments saying it's fully one-click.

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

RP Forge is launching soon.
[YOUR LINK]

0:00 Pairing your server
0:17 Deploying a generation
0:34 The one manual step

#FiveM #QBCore #ESX #FiveMScripts #GTARP #AI #FiveMDevelopment
```

**Tags**
`fivem, fivem deploy, fivem server, deploy fivem script, fivem scripts, qbcore, esx, fxserver, fivem resource install, gta rp, fivem development, fivem ai, ai code generation, roleplay server`

**Short description**
```
Pair your FiveM server once, then push any generated resource to it from the browser. Deploying is free. Last step's manual — the sandbox won't allow otherwise. RP Forge, launching soon. [YOUR LINK]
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

RP Forge is launching soon.
[YOUR LINK]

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
Paste a whole QBCore resource, get ESX back — 8 files, one pass, one charge. Every money call and job check rewritten; the SQL left alone. RP Forge, launching soon. [YOUR LINK]
#FiveM #QBCore #ESX #GTARP #AI
```

---

# Descriptions — walkthrough videos

Chapters below are checked against the real cut and against YouTube's rules:
first chapter at 0:00, at least three, none shorter than 10 seconds. Replace
`[YOUR LINK]` before uploading.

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

RP Forge is launching soon.
[YOUR LINK]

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

RP Forge is launching soon.
[YOUR LINK]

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

RP Forge is launching soon.
[YOUR LINK]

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
I described a bank heist to my AI and it wrote all 9 files — Lua, NUI minigame, SQL schema. The minigame at the end is the generated one, running. RP Forge, launching soon. [YOUR LINK]
#FiveM #QBCore #GTARP #FiveMScripts #AI
```

**HUD Short**
```
One paragraph in, a complete QBCore HUD out — rings, vehicle panel, saved settings, 9 files. That's the generated HUD running at the end. RP Forge, launching soon. [YOUR LINK]
#FiveM #QBCore #FiveMHUD #GTARP #AI
```

**MDT Short**
```
Citizens, vehicles, reports, warrants — a full police MDT written by AI from one paragraph. The terminal at the end is the generated one. RP Forge, launching soon. [YOUR LINK]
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

Try it: [YOUR LINK]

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

Try it: [YOUR LINK]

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

Try it: [YOUR LINK]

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
