# RPForge marketing video (Remotion)

**"How a sword is forged"** — a 20 s bait-and-switch short.

- **0–16.5 s:** a calm explainer on how a blacksmith forges a sword. It never mentions RPForge, FiveM or code.
- **16.5–20 s:** on the last sentence of the same voiceover it pivots to RPForge, with no pause.

| file | format |
| --- | --- |
| `out/forge-short-9x16.mp4` | 1080×1920, 30 fps — Reels, TikTok, Shorts |
| `out/forge-short-16x9.mp4` | 1920×1080, 30 fps — YouTube, X |
| `out/stills/1-forge.png` … `6-end.png` | review frames: one per scene and the last frame |

> **The voiceover is a DRAFT.** It is the requested voice, "Noah – Confident
> Canadian Narrator" (`9hb1f7xQcMLB90qbYSY3`), recorded through the voice
> connector on a **free plan**. Free-plan audio isn't licensed for commercial use.
>
> Through the API, the free plan refuses this library voice (HTTP 402
> `paid_plan_required`). So `scripts/vo.mjs` stops there, and the take was timed
> with `scripts/align.mjs` instead.
>
> Before publishing:
>
> 1. Record the take on a paid plan:
>    ```bash
>    npm run vo
>    ```
>    This runs `scripts/vo.mjs`, then `scripts/place-cut.mjs`. A take recorded
>    in the voice app also works:
>    ```bash
>    npm run align -- take.mp3 && npm run place
>    ```
> 2. Rebuild the audio and the video:
>    ```bash
>    npm run audio && npm run render && npm run check
>    ```
> 3. Drop `.DRAFT` from the file names in `public/vo/` and from `VO_FILE` /
>    `VO_TIMING` in `src/timing.ts`.

## The voiceover

> When a blacksmith forges a sword, the steel is heated until it glows orange.
> Then it's hammered flat, folded, and hammered again, to push the weak spots
> out. Then the blade is plunged into oil, and it hardens in seconds...
> straight out of RPForge, where you describe a FiveM script and it gets built.

It is one take (`scripts/script.mjs`). The text sent to the voice only spells
the two names as they are said: "R P Forge" and "Five M".

`scripts/place-cut.mjs` writes `src/cut.json`, which places the take on the
timeline. It works the same way for any new take:

- The take is split into phrases at its own pauses.
- Each scene cut lands on a word:

  | word | time | cut |
  | --- | --- | --- |
  | "heated" | 3.0 s | forge → anvil |
  | "to push" | 8.0 s | diagram |
  | "Then the blade" | 12.0 s | quench |
  | "straight" | 16.5 s | the pivot |

- "seconds..." ends 0.12 s before "straight", so there is no pause at the pivot.
- A phrase that opens a scene is placed so its first word, not the pause
  before it, lands on the scene's time.
- Every cut sits in a real pause in the audio (`scripts/envelope.mjs`). The
  transcriber's word times can be a quarter of a second off: it had "Five"
  0.24 s late, and a cut there was heard as "FEM".
- The take is Noah at the voice's speed 1.2 (17.2 s). Its speeds on the
  timeline (pitch kept):
  - Sentences 1–2 play at 1.0×, the diagram and quench lines at 0.97×.
  - The pivot sentence plays at 1.04×, cut only at its one real pause, after
    "RP Forge,". The transcript hears "RP Forge" and "5M".
  - At the voice's normal speed the same sentence had needed 1.38×.
- Sentence one starts at 0.2 s. The last word ends at 19.91 s.

## Scenes (cut on the words)

| # | starts on | what is on screen |
| --- | --- | --- |
| 1 | the first word, 0 s | **The forge:** coals glow up. A grey bar slides onto them and heats through dull red to orange. The HUD chip counts 430 °C → 1200 °C and reaches it just before the cut. |
| 2 | "heated", 3.0 s | **The anvil:** the glowing bar flares on "orange". The hammer strikes on a steady beat: a quarter of the time between the two "hammered"s, so both of them and "flat" land on a strike. Each strike throws sparks and flattens the bar. On "folded" the bar's right half swings over, then the next strikes flatten it again. The chip counts the strikes. |
| 3 | "to push", 8.0 s | **Top-down diagram:** the blade's shape on a blueprint grid. Green arrows push the weak spots out through the edges, then the steel reads even. |
| 4 | "Then the blade", 12.0 s | **The quench:** the blade plunges into oil, steam bursts and the oil ripples. On "hardens" it snaps from orange to cold steel-blue, then rises slowly toward the camera. |
| 5 | "straight", 16.5 s | **The pivot:** the rising blade's point sweeps up the screen to near-black with a faint orange glow. The logo and wordmark land on "RPForge". A card types "police MDT for QBCore", then shows "Script ready" ✓ on "built". The last frame shows rpforge.co. |

Captions come from the take's own word timings (`src/timing.ts`). Each group
comes in whole on its first word and stays on one line, sized to fit:

- **Scenes 1–4:** white, lowercase, bold, one to three words at a time.
- **Scene 5:** big uppercase in the brand orange, in the groups STRAIGHT OUT OF
  / RPFORGE / WHERE YOU DESCRIBE / A FIVEM SCRIPT / AND IT GETS BUILT.

All text stays in the safe area:

- **9:16:** between y = 230 and y = 1440, clear of the right-side action
  icons. Scenes 1–4 use x = 230..850; scene 5's groups use x = 160..920.
- **16:9:** centred, above the progress bar.

## Sound

Four effects, synthesised by `scripts/sfx.mjs` (no samples) and mixed under
the voice in `src/Short.tsx`:

- fire crackle under scenes 1–2
- a hammer hit on every strike, on the beat
- a hiss on the quench
- one low hit on the logo

`scripts/cut-vo.mjs` levels the voice to about −14 LUFS with a look-ahead
limiter.

## Checks

- `npm run check` transcribes a rendered video and runs two checks:
  - **`scripts/check-sync.mjs`:** each caption group must appear within 0.15 s
    of its first spoken word. Every other word must be within 0.2 s, or heard
    inside its own span: the transcriber's word stamps jitter by about ±0.15 s
    in fast speech.
  - **`scripts/check-hits.mjs`:** every strike must have a hammer transient in
    the audio.
- `node scripts/render.mjs at 3.5 9.1 [--wide]` renders check frames at the
  given seconds.

## Art

- Original flat vector shapes only: simple shapes and soft gradients, no
  outlines, photos or borrowed assets.
- Brand colours come from `frontend-react/src/index.css`.
- The logo mark is `promo/logo/mark.png`, beside the site's wordmark.
- Fonts are the site's own Outfit, Inter and JetBrains Mono (SIL OFL), in
  `public/fonts/`.

## Commands

```bash
npm install
npm run studio      # preview and scrub in Remotion Studio
npm run vo          # record the take on a paid plan, then place it (key: ELEVENLABS_API_KEY in .env.local, never printed)
npm run align -- take.mp3   # time a take recorded elsewhere; then npm run place
npm run audio       # cut the take to the timeline + synthesise the effects
npm run render      # both videos and the six stills into out/
npm run check       # caption sync + hammer hits on a render
```

`scripts/render.mjs` uses `REMOTION_BROWSER` when it is set, else a Playwright
headless shell under `/opt/pw-browsers` when there is one.

Content rules for this video:

- no vendor names
- no "AI checker"
- no "own trained model"
- no sale or event promos
- no prices
- no guarantees
