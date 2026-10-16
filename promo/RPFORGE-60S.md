# RP Forge — 60-second promo

| File | What |
|---|---|
| `rpforge-60s.mp4` | 60.0 s, 1920×1080, 30 fps, H.264 + AAC, −15 LUFS integrated, −1 dBTP peak |
| `rpforge-60s.en.srt` | English captions, timed to the narration (upload them — most feeds autoplay muted) |

Source and rebuild steps: `tools/video/promo60/README.md`.

## Structure

| Time | Picture | Narration |
|---|---|---|
| 0:00 | FiveM console errors, **STILL WRITING / LUA BY HAND?** | "Still writing FiveM scripts by hand?" |
| 0:03 | 3 a.m. FXServer console filling with script errors | "Three a.m. Another nil value. Another night your server idea doesn't ship." |
| 0:08 | HEISTS · POLICE MDTs · CUSTOM HUDs · MINIGAMES | "Heists. Police MDTs. Custom HUDs. Minigames." |
| 0:13 | The 8 files of a real resource, line counts ticking up | "Every idea is a whole resource someone has to build." |
| 0:16 | ScriptForge, empty chat | "Now, you just describe it." |
| 0:18 | Real flow: QBCore picked, description typed, free plan, Generate, files written live | "Pick QBCore, ESX or Qbox. Check a free plan. Hit generate, and watch every file get written." |
| 0:26 | File tabs, then the generated MDT running | "Client, server, config, SQL. Even the UI." |
| 0:30 | The real Automated checks panel, rows highlighted | "Every build is compiled as Lua 5.4 and security-checked before you get it." |
| 0:35 | Vault blown open, **Failed means free.** | "And if a build fails? It's free." |
| 0:38 | Convert (QBCore → ESX), Fix my script, Screenshot → script | "Convert scripts between frameworks. Fix a broken one from its console error. Rebuild a UI from a screenshot." |
| 0:46 | Three generated UIs running side by side | "Build the server you've been picturing." |
| 0:51 | Logo, **Describe a FiveM script. Get every file.**, rpforge.co | "RP Forge. Describe a FiveM script. Get every file. Start free at rpforge.co." |

Every claim is one the site already makes (`pages/Home.tsx`, the composer's
own copy): compiled as Lua 5.4 and run through security and manifest checks;
"Failed means free — credits are only spent when you get a working result";
free plans; one price for a whole-resource conversion; "Not fixed? Not
charged."; the end card's small print is `home.hero.note` word for word
("1 free generation after email verification · No subscription · Credits
never expire").

## What is real, what is not

- **UI footage is the current app**, recorded at 1920×1080 from a local run.
  The model calls are replaced by a stand-in that replays resources RP Forge
  really generated: `generated/rpf_mdt` for the build and
  `generated/rpf_bankheist_esx` for the QBCore → ESX conversion. The checks
  panel is the real verification pipeline run on those files (MDT: no issues
  found). Fix my script and Screenshot → script are shown up to the moment
  they are sent, not their results.
- **NUI shots** are the generated interfaces running (`nui-demos/`).
- **Cinematic shots**: the vault and the patrol car are the existing b-roll
  cold opens (`rpforge-heist-broll.mp4`, `rpforge-mdt-broll.mp4`; photoreal AI
  footage — see the synthetic-content note in `YOUTUBE.md`).
- **The 3 a.m. console** is a designed scene with typical FiveM error lines,
  not a capture of a specific server.
- **Narration**: synthetic voice (Kokoro TTS, `af_heart`, Apache-2.0).
  **Score and sound effects** are synthesised in code — nothing to clear for
  Content ID.

## Upload copy

**Title**
> Describe a FiveM script. Get every file. — RP Forge in 60 seconds

**Description**
```
Describe a FiveM script in plain English and get the whole resource: fxmanifest, client, server, config, SQL and the NUI — for QBCore, ESX, Qbox or Standalone.

Turn on Plan to see and edit a free plan first. Every build is compiled as Lua 5.4 and run through FiveM security and manifest checks before you get it, and credits are only spent when you get a working result.

Already have a script? Convert it between QBCore, ESX and Qbox, fix it from its console error, or rebuild a UI from a screenshot.

1 free generation after email verification · No subscription · Credits never expire
https://www.rpforge.co

#FiveM #QBCore #ESX #Qbox #FiveMScripts #GTARP #FiveMDevelopment
```

## Buzzy shots (planned, not in this cut)

A second cut of the same edit uses cinematic shots generated in Buzzy (Veo 3.1
and Seedance 2.5, 1080p): the developer at 3 a.m. and again at sunrise, the
developer typing into ScriptForge, a thermite heist, a police MDT in a patrol
car, a street race, a mechanic job, the city's lights coming on, the vault
opening and forge embers behind the end card. `tools/video/promo60/edit.py`
(`MODE=ai`) already has their slots. Only one shot (the thermite heist) had
finished when this cut was made. The rest were still queued in Buzzy, and the
session's network policy blocked downloads from Buzzy's file host
(`res-prod.buzzy.now`).
