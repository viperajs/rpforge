# The "Why wait?" ad (Remotion)

A 20 s gaming-tech ad, cut to a 120 BPM track, with no voiceover: **GTA 6 lands
on consoles and PC players have to wait — so why wait? Build your own RP
server now, with RPForge.**

| file | format |
| --- | --- |
| `out/why-wait-9x16.mp4` | 1080×1920, 30 fps: Reels, TikTok, Shorts — "GTA 6 IS COMING." (`WhyWait`) |
| `out/why-wait-16x9.mp4` | 1920×1080, 30 fps: YouTube, X — the same (`WhyWaitWide`) |
| `out/why-wait-launch-9x16.mp4` | 1080×1920 — "GTA 6 IS HERE." (`WhyWaitLaunch`) |
| `out/why-wait-launch-16x9.mp4` | 1920×1080 — the same (`WhyWaitLaunchWide`) |
| `out/stills/whywait/1-hook.jpg` … `8-end-card.jpg` | review frames: one a shot, the last one the end card |

Paths here are relative to `marketing/video/`, where the commands run.

## Which cut to post, and until when

The hook's first line goes stale the day the game is out, so there are two
cuts of the same ad (`COPY` in `timing.ts`):

| cut | hook | second shot | post it |
| --- | --- | --- | --- |
| `why-wait-*` | GTA 6 IS COMING. / NOT ON PC. | PC PLAYERS WILL HAVE TO WAIT. | before the launch |
| `why-wait-launch-*` | GTA 6 IS HERE. / NOT ON PC. | PC PLAYERS STILL HAVE TO WAIT. | from launch day |

Checked on 2026-11-18: the game launches on 19 November 2026 on PlayStation 5
and Xbox Series X|S only, and no PC version has been announced. Both cuts stop
being true the day a PC version is released, and lose their point as soon as
one is announced with a date — **retire the ad then.** Nothing else on screen
carries a date.

## The message, shot by shot

Every time below is in `cues.json`. The picture (`timing.ts`) and the
soundtrack (`scripts/whywait/track.mjs`) both read it, so a word, a cut and a
hit are one number.

| s | shot | on screen |
| --- | --- | --- |
| 0–2 | hook (`scenes/Hook.tsx`) | "GTA 6" on the first frame over a lit night city, "IS COMING." on the next beat, then a red "NOT ON PC." stamp and the city powers down |
| 2–4 | wait (`Wait.tsx`) | cold light: "PC PLAYERS / WILL HAVE / TO WAIT.", a line a beat; a monitor on a bar that never moves, its padlock snapping shut |
| 4–6 | turn (`Turn.tsx`) | the drop: "WHY / WAIT?" fills the frame, then "TO EXPERIENCE / THE NEXT / LEVEL / OF ROLEPLAY?" |
| 6–10 | build (`Build.tsx`) | a slash wipe; a city rises block by block under "NOW IS THE / PERFECT TIME", "TO BUILD YOUR OWN / RP SERVER."; its lights come on and HEISTS, POLICE, JOBS, GANGS, ECONOMY, RACING are pinned to the roofs under "CREATE A / GTA 6-LIKE / EXPERIENCE." |
| 10–14 | product (`Product.tsx`) | "YOU / DESCRIBE IT." (a prompt types itself), "RP Forge / BUILDS IT." (files, three checks, "Script ready"), "YOUR SERVER, / SCRIPT BY SCRIPT." (four more requests land) |
| 14–16 | proof (`Proof.tsx`) | "MADE WITH / RPFORGE." over six in-game screenshots of a HUD |
| 16–20 | call to action (`Cta.tsx`) | "DON'T / WAIT.", "START / BUILDING.", a wipe to the end card: logo, rpforge.co, "Describe a FiveM script. It gets built.", a button, a note |

Over every shot (`fx/Overlays.tsx`, `Ad.tsx`): film grain, scanlines, a
vignette, and a small HUD frame whose status line follows the story — `PC //
PENDING`, `LOCKED`, `WAITING`, `UNLOCKING`, `BUILDING`, `LIVE`.

## What is drawn and what is real

- **The night city, the PC and the isometric city** (`art/`) are original
  vector art, drawn in code from seeds. Nothing is taken from the game, its
  trailers or its marketing. "GTA 6" is plain type in the ad's own typeface.
- **The ScriptForge window** in the product shot is an illustration of the
  flow — a request, the files, the checks, "Script ready". It is not a screen
  capture, and how long a build takes is not what it shows. The three checks it
  ticks ("Lua compiles", "Security checks", "UI wiring") are stages the product
  runs.
- **The six HUD tiles** are real: the in-game screenshots the site shows under
  "Made with RP Forge" (a HUD for an ESX server), copied from
  `frontend-react/public/showcase/` to `public/whywait/hud/`.

## Rules the ad keeps

- It sells a FiveM tool and says so: "DESCRIBE YOUR FIVEM SCRIPT", "YOUR SERVER
  · FIVEM", the site's own line on the end card, and "RPForge makes scripts for
  FiveM servers." under it. Nothing suggests RPForge works with GTA 6 itself.
  ("GTA 6-like experience" is the brief's phrase for what a server can feel
  like.)
- The end card says "Not affiliated with Rockstar Games or Take-Two
  Interactive."
- No prices, sales, guarantees, "AI checker" or "own trained model", and no
  claim about speed.
- **This copy is for the ad only.** `tools/check_claims.py` fails on "GTA 6" in
  the site's own pages (the product is a FiveM tool); do not paste these lines
  there.

## The look

- **Type:** Barlow Condensed Black Italic for the headlines
  (`public/whywait/fonts/`, SIL Open Font License, `OFL.txt` beside the files);
  the wordmark, the window and the code keep the site's Outfit, Inter and
  JetBrains Mono. Every headline is measured and fitted to its column
  (`fx/Type.tsx` `fit`), so the frame waits for the fonts.
- **Colour:** the site's near-black, orange and red (`theme.ts` `K`, `HEAT`),
  a steel blue for the two cold shots, and cyan and magenta fringes for the
  glitches.
- **Moves** (`fx/Type.tsx`, all pure functions of time): `Slam` (arrives big
  and blurred, lands in five frames), `Rise` (out of a mask), `RgbTxt` (colour
  fringes that close), `Slices` (bands that jump sideways), `shake`. Between
  shots: a glitch, a hard cut on a flash, the diagonal `Slash` wipe (twice), a
  dive into the city, a whip to the side.
- **Safe areas** (`theme.ts` `useBox`): in 9:16 every word stays in
  x 160–920, y 240–1430, clear of the apps' icons and caption bar; in 16:9 in
  x 260–1660, y 80–980. Art may run past them; type may not.

## The soundtrack

`scripts/whywait/track.mjs` writes `public/whywait/audio/track.wav` (stereo,
44.1 kHz) from nothing but arithmetic: `scripts/whywait/synth.mjs` has the
drums, bass, a seven-saw chord stab, a pluck, a pad, the effects, a reverb, a
ping-pong delay and a limiter. No samples and no voice, so there is nothing to
license and nothing marked DRAFT. A run writes the same file every time.

- **0–2 s:** a low hit and a brassy blast under "GTA 6"; on the stamp a slam,
  metal, and the pitch of everything falling as the power goes.
- **2–4 s:** a clock ticking, a thud a line, the padlock, a riser and a snare
  roll into 45 ms of silence.
- **4–16 s:** G minor, a chord every two seconds (Gm · E♭ · B♭ · F · Gm · E♭,
  then F under the two hits and home to G minor on the logo):
  four on the floor, claps, hats, a bass that pumps with the kick, chord stabs
  on the words, an arpeggio from the build on. The interface plays on top: keys
  as the prompt types, a note a file, two notes a check, a chime on "Script
  ready", a note a tile. The kick drops out while the prompt is typed and for
  the last beat before the hit at 16 s.
- **16–20 s:** two hits, the wipe, silence, one low hit on the logo, and a
  chord that rings out under a soft pulse.

The mix leans to the middle on purpose (a phone has no sub-bass): the table
`ww:audio` prints shows each bus's level in each part. It measures about
−13 LUFS with the true peak under −2 dBTP.

**It was balanced by measurement, not by ear** — levels, spectrum and where the
hits land. Listen to it before posting. To use a licensed track instead, pick
one at 120 BPM whose drop can sit on 4.0 s, save it over `track.wav` and run
`npm run ww:render`; the cuts are all on that grid.

## Commands

```bash
npm install
```

```bash
npm run ww:audio
```

```bash
npm run ww:render
```

```bash
npm run ww:check
```

- `ww:audio` rebuilds the soundtrack from `cues.json`.
- `ww:render` writes the stills and the four videos. `-- stills`, `-- video`,
  `-- video --only=launch-9x16` and `-- at 4.2 9.6 [--wide] [--launch]` (single
  check frames) do less.
- `ww:check` fails unless each video is 600 frames at 30 fps with sound, the
  mix is within −16..−12 LUFS with the true peak at or under −1 dBTP, the sound
  jumps within a frame of each of the 18 hits the picture is cut to, and the
  silence before the two drops and the logo is silent.
- `npm run ww:studio` opens the compositions for scrubbing.

The videos are encoded at CRF 23 (x264 `slow`), about 8 MB each. The shorts'
CRF 18 made them 15 MB for no visible gain: every shot pushes in slowly on
detailed art, which is expensive to encode. `WW_CRF=18 npm run ww:render --
video` gives the larger files. The review stills are JPEG for the same reason:
with grain on every frame a PNG is 2 MB.

## Changing it

- **A time:** edit `cues.json`, then `npm run ww:audio` so the track follows,
  then render. `ww:check` fails if the sound and the cut list disagree.
- **A line:** `timing.ts` (`COPY`, `PROMPT`, `FILES`, `CHECKS`, `MORE_PROMPTS`,
  `FEATURES`) and the scene that sets it. Headlines fit themselves to their
  column.
- **Shared with the shorts:** `src/brand.ts`, `src/fonts.ts`,
  `src/kit/motion.ts` and `scripts/lib/{key,render,check,stt,synth,cut}.mjs`
  are byte-for-byte the files of `feature/ejection-short` (only the ones the
  ad uses are here), so the branches merge cleanly except `package.json`.
  Everything of the ad's own is in `src/whywait/`, `scripts/whywait/` and
  `public/whywait/`.
