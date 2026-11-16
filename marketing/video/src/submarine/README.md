# The submarine short (Remotion)

**"How do sailors escape a sinking submarine?"** is a 20 s bait-and-switch short.

- **0–16.5 s:** a calm explainer on how a sailor leaves a sunken submarine
  through its escape chamber. It never mentions RPForge, FiveM or code.
- **16.5–20 s:** on the last sentence of the same voiceover, it pivots to
  RPForge with no pause.

| file | format |
| --- | --- |
| `out/submarine-short-9x16.mp4` | 1080×1920, 30 fps: Reels, TikTok, Shorts (`SubmarineShort`) |
| `out/submarine-short-16x9.mp4` | 1920×1080, 30 fps: YouTube, X (`SubmarineShortWide`) |
| `out/stills/submarine/1-hook.png` … `7-end.png` | review frames: one per scene and the last frame |

Paths here are relative to `marketing/video/`, where the commands run.

> **The voiceover is a DRAFT.** It is the requested voice, "Noah – Confident
> Canadian Narrator" (`9hb1f7xQcMLB90qbYSY3`), at the voice's speed 1.2. It was
> recorded on 2026-11-16 through the voice connector on a **free plan**, and
> free-plan audio is not licensed for commercial use.
>
> Through the API, the free plan refuses this library voice (HTTP 402
> `paid_plan_required`), so `scripts/submarine/vo.mjs` stops there. This take
> was timed with `scripts/submarine/align.mjs` instead.
>
> Before publishing:
>
> 1. Record the take on a paid plan (the key comes from `.env.local`,
>    `ELEVENLABS_API_KEY`, and is never printed):
>    ```bash
>    npm run sub:vo && npm run sub:place
>    ```
>    A take recorded in the voice app works too:
>    ```bash
>    npm run sub:align -- take.mp3 && npm run sub:place
>    ```
> 2. Rebuild the audio and the video, then check them:
>    ```bash
>    npm run sub:audio && npm run sub:render && npm run sub:check
>    ```
> 3. Drop `.DRAFT` from the three file names in `public/submarine/vo/`, from
>    `FILES` in `scripts/submarine/script.mjs`, and from the take's import and
>    `VO_FILE` in `src/submarine/timing.ts`.

## The voiceover

> How do sailors escape a sinking submarine? One at a time, they climb into a
> small escape chamber and plug their suit into the ship's air supply. The suit
> fills up like a balloon. Then the chamber floods, until the pressure inside
> equals the sea outside. The hatch opens, and the sailor rockets to the
> surface... straight to RPForge, where you describe a FiveM script and it gets
> built.

It is one take (`scripts/submarine/script.mjs`). The text sent to the voice
spells the two names the way they are said: "R P Forge" and "Five M". It states
no depth or pressure figures.

`scripts/submarine/place.mjs` writes `src/submarine/cut.json`, the take's place
on the timeline (`scripts/lib/place.mjs`). It works the same way for any
new take:

- Each sentence is one segment, cut in the quietest moment around it.
- Each scene cut is the first word of its sentence. That word lands as near
  the brief's time as the take allows.
- "surface..." ends 0.12 s before "straight", and "straight" lands on 16.5 s,
  so there is no pause at the pivot.
- The pivot sentence is split only at its real pauses. Each pause keeps up to
  0.18 s, never more than the take had, so "RPForge," still has its breath.
  Then the whole sentence plays at one rate that ends "built" by 19.93 s.

This take is 20.6 s of speech:

- Sentences 1–5 play at their own pace (1.0×), with only the pauses between
  sentences cut.
- The pivot sentence plays at 1.031×.
- "built" ends at 19.88 s.

`src/submarine/timing.ts` maps every word through the cut list and takes every
scene cut, cue and caption from it (`scripts/submarine/words.mjs` does the same
for Node). A new take moves everything with it.

### The scenes are later than the brief's times

The brief asks for cuts at 2.5 / 6 / 8.5 / 12 / 16.5 s. Sentence 2 alone takes
5.1 s at the narrator's pace, so the cuts land on these words instead:

| word | brief | here |
| --- | --- | --- |
| "One at a time" | 2.5 s | 2.50 s |
| "The suit fills up" | 6.0 s | 7.80 s |
| "Then the chamber floods" | 8.5 s | 9.60 s |
| "The hatch opens" | 12.0 s | 14.04 s |
| "straight" | 16.5 s | 16.50 s |

Meeting them would mean playing sentence 2 at about 1.5× and sentence 4 at
about 1.2× — no longer a calm narrator.

## Scenes (cut on the words)

| # | starts on | what is on screen |
| --- | --- | --- |
| 1 | 0 s | Deep dark water, light from far above, the sea floor below. A submarine silhouette tilts nose-down as it sinks, one red warning light pulsing (with the alarm). Bubbles burst out on "sinking". The question is on screen. |
| 2 | "One" 2.50 s | Inside the narrow steel escape chamber, lit warm from above. The lower hatch glows from below. The sailor, in a bright orange survival suit, climbs up through it pushing on its rim ("they climb", 3.19 s) and steps forward. The hatch swings shut behind him. He reaches the hose from his chest to the wall valve ("and plug", 5.38 s) and it clicks in ("suit", 6.39 s). The valve light, red and pulsing until then, turns green on "air supply" (7.17 s). |
| 3 | "The suit" 7.80 s | Close on his upper body. Air runs down the hose, and the suit and hood fill up like a balloon on "fills up like a balloon" (8.38–9.35 s). The chip at the top counts **SUIT PRESSURE** 0% → 100% and turns green. |
| 4 | "Then" 9.60 s | Wide again. Water jets from the floor vents on "floods" (10.52 s) and rises over his head by "equals" (12.52 s), then fills the chamber. Under water he lifts a little and air streams from his hood. The chips **INSIDE** and **OUTSIDE** count until the numbers match on "outside" (13.49 s) and turn green. |
| 5 | "The hatch" 14.04 s | Close on the top hatch. Its wheel spins, the hatch opens on "opens" (14.49 s) with a clunk, light from the sea pours in, and he rises off the hose toward it. At 14.94 s ("sailor") it cuts to open water. He rides up past bubbles that stream faster on "rockets" (15.32 s). The water lightens, the surface comes into view on "surface" (15.88 s), and he shoots out of the top of the frame. |
| 6 | "straight" 16.50 s | The dark rises after him to near-black with a faint orange glow. The RPForge mark and wordmark come in on "RPForge" (16.96 s) with one low hit. A card fades in on "where" (17.77 s): its prompt types "police MDT for QBCore" on "describe a FiveM script" (17.94–19.17 s), a short build bar runs, then "Script ready" with a check on "built" (19.69 s). rpforge.co is on the last frame. |

The chips' numbers have no unit and are not real values: they show the idea,
the two sides meeting. Every shot pushes in slowly, and something new happens
at least every 1.5 s.

## Art

All of it is our own flat vector art, drawn in code: simple shapes, soft
gradients, no outlines, no photos.

- **Sailor:** `src/submarine/art/Sailor.tsx`. One `inflate` value puffs the suit and the
  hood.
- **Submarine:** `src/submarine/art/Submarine.tsx`.
- **Bubbles:** `src/submarine/art/Bubbles.tsx`.
- **The chamber:** `src/submarine/scenes/Chamber.tsx`. The hinged hatch lids are discs
  projected on their hinges.

Everything is drawn on a 1080×1080 stage (`src/kit/Stage.tsx`). Each format
places that stage, and each shot's camera holds a stage point at a spot of the
frame.

## Captions and safe areas

- **Scenes 1–5:** white, lowercase, bold Inter, 1–3 words at a time, with a
  soft shadow, in the lower third.
- **Scene 6:** big uppercase Outfit in the brand orange: STRAIGHT TO / RPFORGE /
  WHERE YOU DESCRIBE / A FIVEM SCRIPT / AND IT GETS BUILT.
- **Timing:** a group comes in whole on its first word and stays until the next
  one (`src/kit/Captions.tsx`, groups in `src/submarine/captions.json`).
- **Safe areas (9:16):** all text sits between y 230 and y 1440. Lowercase
  captions use x 230–850 and the loud lines x 160–920, so nothing touches the
  right-hand icons or the bottom caption bar (`src/kit/layout.ts`).

## Sound

The sound effects are synthesised from sines and seeded noise
(`scripts/submarine/sfx.mjs`), so every run writes the same files:

- a low underwater hum (scenes 1–5)
- the alarm's pulse, in step with the red light (until the valve turns green)
- the hose's click
- the air hiss on the inflate
- the water rush on the flood
- the wheel's ratchet and a metal clunk on the hatch
- a whoosh on the ascent
- one low hit on the logo

`scripts/lib/cut.mjs` brings the voice to about −14 LUFS under a −1.5 dBFS
limiter. The finished mix measures −15.5 LUFS with a true peak of −1.6 dBTP.

## Checks

`npm run sub:check` (`scripts/submarine/check.mjs`) checks both videos in `out/`:

1. **Loudness:** it fails outside −16 to −12 LUFS, or with a true peak over
   −1 dBTP.
2. **Caption sync:** it transcribes each video's own audio and compares every
   word's start with its caption time.
   - A caption group must appear within 0.15 s of its first spoken word.
   - Any other word must be within 0.2 s of its time, or heard inside its own
     span. The transcriber's stamps jitter by about ±0.15 s.

This render passes both:

- all 69 words matched, none out of sync;
- group starts within 0.12 s;
- the largest offset is 0.22 s, on "FiveM", inside its span.

## Commands

| | |
| --- | --- |
| `npm run sub:studio` | preview in Remotion Studio |
| `npm run sub:vo` | record the take through the API (paid plan) |
| `npm run sub:align -- take.mp3` | time a take recorded elsewhere |
| `npm run sub:place` | write `cut.json` from the take |
| `npm run sub:audio` | cut the take, synthesise the sound effects |
| `npm run sub:render` | both videos and the seven stills (`… at 3.5 9.1 [--wide]` for check frames) |
| `npm run sub:check` | loudness and caption sync of both videos |
| `npm run typecheck` | TypeScript |

Rendering uses `REMOTION_BROWSER` if it is set, else a Playwright headless
shell under `/opt/pw-browsers`, else the browser Remotion downloads.

## Where things are

- `src/kit/` and `scripts/lib/` hold what any short can reuse: layout and safe
  areas, the stage camera, motion helpers, captions, HUD chips, the end card,
  the voice API, transcription, alignment, placement, cutting, sound synthesis,
  rendering and the checks.
- `src/submarine/` and `scripts/submarine/` hold this short.

Content rules: no vendor names, no prices or sales, no guarantees, no "AI
checker", no "own trained model".
