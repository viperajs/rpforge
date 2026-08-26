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

## Walkthrough — "How it works"

The onboarding video: how to start, what you get, ending on Coming Soon.

| File | Ratio | Length | Cover |
|---|---|---|---|
| `rpforge-how-it-works.mp4` | 16:9 | 95s | `covers/howto.png` (1280x720) |
| `shorts/rpforge-how-it-works-short.mp4` | 9:16 | 55s | `covers/howto-short.png` (1080x1920) |

Structure — every step card is followed by the real footage of that step:

1. **How RP Forge works** — logo, one-line promise
2. **1 · Pick your framework** — the framework and model-tier pickers
3. **2 · Describe it in plain English** — the prompt being typed
4. **3 · Hit Generate** — the generation streaming live
5. **What you get** — the finished 9-file resource and its file tabs
6. **And the UI actually works** — the generated NUIs running: the vault
   minigame being played and won, the HUD, the MDT
7. **Coming Soon**

Nothing is mocked up: the app footage is a real generation, and the NUI footage
is the generated interfaces actually running (see `nui-demos/`). Both cuts are
silent — add music on upload.

The Short is 55s, inside the Shorts limit. Its step-1 segment frames the *left*
control column of the app rather than the output panel, so the card and the
footage are showing the same thing.

---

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
