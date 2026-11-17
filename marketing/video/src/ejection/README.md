# The ejection short (Remotion)

**"How does a fighter pilot escape a falling jet?"** is a 20 s bait-and-switch short.

- **0–16.5 s:** a calm explainer on how a pilot ejects from a falling jet. It
  never mentions RPForge, FiveM or code.
- **16.5–20 s:** on the last sentence of the same voiceover, it pivots to
  RPForge with no pause.

| file | format |
| --- | --- |
| `out/ejection-short-9x16.mp4` | 1080×1920, 30 fps: Reels, TikTok, Shorts (`EjectionShort`) |
| `out/ejection-short-16x9.mp4` | 1920×1080, 30 fps: YouTube, X (`EjectionShortWide`) |
| `out/stills/ejection/1-hook.png` … `6-end.png` | review frames: one per scene, the last one the final frame |

Paths here are relative to `marketing/video/`, where the commands run.

> **The voiceover is a DRAFT.** It is the requested voice, "Noah – Confident
> Canadian Narrator" (`9hb1f7xQcMLB90qbYSY3`), at the voice's speed 1.2. It was
> recorded on 2026-11-17 through the voice connector on a **free plan**, and
> free-plan audio is not licensed for commercial use.
>
> Through the API, the free plan refuses this library voice (HTTP 402
> `paid_plan_required`), so `scripts/ejection/vo.mjs` stops there. This take
> was timed with `scripts/ejection/align.mjs` instead.
>
> Before publishing:
>
> 1. Record the take on a paid plan (the key comes from `.env.local`,
>    `ELEVENLABS_API_KEY`, and is never printed):
>    ```bash
>    npm run ej:vo && npm run ej:place
>    ```
>    A take recorded in the voice app works too:
>    ```bash
>    npm run ej:align -- take.mp3 && npm run ej:place
>    ```
> 2. Rebuild the audio and the video, then check them:
>    ```bash
>    npm run ej:audio && npm run ej:render && npm run ej:check
>    ```
> 3. Drop `.DRAFT` from the three file names in `public/ejection/vo/`, from
>    `FILES` in `scripts/ejection/script.mjs`, and from the take's import and
>    `VO_FILE` in `src/ejection/timing.ts`.

## The voiceover

> How does a fighter pilot escape a falling jet? The pilot pulls a handle
> between their knees. The canopy blows off. A rocket under the seat fires,
> throwing the pilot clear of the tail. A small chute steadies the fall, the
> seat drops away, and the main parachute opens... straight to RPForge, where
> you describe a FiveM script and it gets built.

It is one take (`scripts/ejection/script.mjs`). The text sent to the voice
spells the two names the way they are said: "R P Forge" and "Five M".

`scripts/ejection/place.mjs` writes `src/ejection/cut.json`, the take's place on
the timeline. It works the same way for any new take:

- **Placement** (`scripts/lib/place.mjs`): each sentence is one segment, cut in
  the quietest moment around it. Each sentence's first word lands on the
  brief's time when the take allows it.
- **No pause at the pivot:** "opens..." ends 0.12 s before "straight", and
  "straight" lands on 16.5 s.
- **The pivot sentence** keeps up to 0.18 s at its comma, never more than the
  take had, and ends "built" by 19.93 s.
- **The sentence before the pivot** (`scripts/lib/breathe.mjs`): ending it at
  the pivot would start it a second after its 11 s time. So it starts as near
  11 s as the sentence before it allows, and the spare time goes into its two
  commas. That gives the small chute, the seat dropping away and the main
  parachute a beat each.

This take is 17.4 s of speech:

- Every sentence plays at its own pace (1.0×), the pivot sentence included.
- The scene cuts land on these words:

  | word | brief | here |
  | --- | --- | --- |
  | "The pilot pulls" | 2.5 s | 2.50 s |
  | "The canopy blows off" | 5.0 s | 5.00 s |
  | "A rocket under the seat" | 7.5 s | 7.50 s |
  | "A small chute" | 11.0 s | 11.16 s (the earliest after "tail" ends) |
  | "straight" | 16.5 s | 16.50 s |

- "fall," and "away," are each followed by about 0.6 s of silence. The breath
  after "RPForge," is 0.2 s.
- "built" ends at 19.64 s.

`src/ejection/timing.ts` maps every word through the cut list and takes every
scene cut, cue and caption from it (`scripts/ejection/words.mjs` does the same
for Node). A new take moves everything with it.

## Scenes (cut on the words)

| # | starts on | what is on screen |
| --- | --- | --- |
| 1 | 0 s | A dusk sky. A jet silhouette falls nose-down through it, trailing smoke, its cockpit and fin light flashing red with the alarm. It lurches on "falling". The question is on screen. |
| 2 | "The pilot" 2.50 s | The cockpit, seen from the instrument panel: the pilot in the seat, the sky only through the canopy behind, a red warning lamp on the console. The warning flashes on the visor. On "pilot" the gloves leave the thighs, take the yellow-and-black striped handle between the knees on "pulls" and pull it up on "handle". The camera pushes in and the seat shudders. |
| 3 | "The canopy" 5.00 s | The cockpit from the side. On "blows" (5.56 s) a flash runs along the canopy's rail, smoke bursts out and the canopy flies up and back, tumbling. The wind streaks thicken around the exposed pilot. |
| 4 | "A rocket" 7.50 s | The seat creeps up its rails, then on "fires" (8.73 s) the rocket under it lights and throws the seat out of the top of the frame on a column of flame and smoke. On "throwing" (9.37 s) it cuts to a side-view diagram: the jet as a flat profile on a navy grid that scrolls past. A green arc draws itself behind the seat as it climbs out of the cockpit and back over the tail, a marker shows the gap as it passes the fin, and a check lands at the end of the arc as "tail" ends. |
| 5 | "A small chute" 11.16 s | The seat and pilot tumble down past rising clouds. A small chute pops out on "chute" and the tumbling dies away on "steadies". On "drops" the seat falls away and the legs hang free. On "main" a streamer pulls out, and on "opens" (16.13 s) the orange-and-white canopy blooms; the pilot swings under it. |
| 6 | "straight" 16.50 s | The dark comes down from the top to near-black with a faint orange glow. The RPForge mark and wordmark come in on "RPForge" (16.92 s) with one low hit. A card fades in on "where": its prompt types "police MDT for QBCore" on "describe a FiveM script", a short build bar runs, then "Script ready" with a check on "built" (19.44 s). rpforge.co is on the last frame. |

Every shot pushes in or moves, and something new happens at least every 1.5 s.

## Art

All of it is our own flat vector art, drawn in code: simple shapes, soft
gradients, no outlines, no photos. The jet is a generic single-seat fighter, no
real type, with no markings or numbers. The flight suit carries no patches.

- **The jet:** `src/ejection/art/Jet.tsx`. The diagram draws it as a flat profile.
- **The pilot and the seat:** `src/ejection/art/Pilot.tsx`. The front view
  reaches its gloves to the handle with a two-bone arm. The side view sits, or
  hangs from the parachute.
- **Both parachutes and the streamer:** `src/ejection/art/Chute.tsx`.
- **Clouds and smoke:** `src/ejection/art/Sky.tsx`.

Everything is drawn on a 1080×1080 stage (`src/kit/Stage.tsx`). Each format
places that stage, and each shot's camera holds a stage point at a spot of the
frame.

## Captions and safe areas

- **Scenes 1–5:** white, lowercase, bold Inter, 1–3 words at a time, with a
  soft shadow, in the lower third.
- **Scene 6:** big uppercase Outfit in the brand orange: STRAIGHT TO / RPFORGE /
  WHERE YOU DESCRIBE / A FIVEM SCRIPT / AND IT GETS BUILT.
- **Timing:** a group comes in whole on its first word and stays until the next
  one (`src/kit/Captions.tsx`, groups in `src/ejection/captions.json`).
- **Safe areas (9:16):** all text sits between y 230 and y 1440. Lowercase
  captions use x 230–850 and the loud lines x 160–920, so nothing touches the
  right-hand icons or the bottom caption bar (`src/kit/layout.ts`).

## Sound

The sound effects are synthesised from sines and seeded noise
(`scripts/ejection/sfx.mjs`), so every run writes the same files:

- the cockpit's alarm pulse, two beeps every 0.8 s in step with the red light (until the canopy goes)
- a sharp bang when the canopy blows
- the rocket's roar
- a fabric snap for the small chute and a deeper one for the main
- one low hit on the logo
- a soft wind under scenes 1–5 (an addition to the brief's list)

`scripts/lib/cut.mjs` brings the voice to about −12 dBFS RMS, and
`scripts/ejection/audio.mjs` lifts it 2 dB more under the same −1.5 dBFS
limiter. This take pauses longer than the submarine short's, and had measured
−16.6 LUFS. The finished mix measures −15.7 LUFS with a true peak of −3.2 dBTP.

## Checks

`npm run ej:check` (`scripts/ejection/check.mjs`) checks both videos in `out/`:

1. **Loudness:** it fails outside −16 to −12 LUFS, or with a true peak over
   −1 dBTP.
2. **Caption sync:** it transcribes each video's own audio and compares every
   word's start with its caption time.
   - A caption group must appear within 0.15 s of its first spoken word.
   - Any other word must be within 0.2 s of its time, or heard inside its own
     span.

This render passes both:

- all 62 words matched, none out of sync;
- every caption group appears within 0.06 s of its first spoken word;
- the largest offset is 0.16 s, on "FiveM", inside its span.

## Commands

| | |
| --- | --- |
| `npm run ej:studio` | preview in Remotion Studio |
| `npm run ej:vo` | record the take through the API (paid plan) |
| `npm run ej:align -- take.mp3` | time a take recorded elsewhere |
| `npm run ej:place` | write `cut.json` from the take |
| `npm run ej:audio` | cut and lift the take, synthesise the sound effects |
| `npm run ej:render` | both videos and the six stills (`… at 3.5 9.1 [--wide]` for check frames) |
| `npm run ej:check` | loudness and caption sync of both videos |
| `npm run typecheck` | TypeScript |

## Where things are

- `src/kit/` and `scripts/lib/` hold what any short can reuse. They are
  byte-for-byte copies of the submarine short's, plus `scripts/lib/breathe.mjs`.
- `src/ejection/` and `scripts/ejection/` hold this short.

Content rules: no vendor names, no real aircraft or air force markings, no
prices or sales, no guarantees, no "AI checker", no "own trained model".
