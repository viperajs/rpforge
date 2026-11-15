# RPForge marketing video (Remotion)

**"How a sword is forged"** — a 20 s bait-and-switch short. For 16.5 s it is a
calm explainer on how a blacksmith forges a sword, with no mention of RPForge,
FiveM or code. At 16.5 s, on the last sentence of the same voiceover, it pivots
to RPForge with no pause.

| file | format |
| --- | --- |
| `out/forge-short-9x16.mp4` | 1080×1920, 30 fps — Reels, TikTok, Shorts |
| `out/forge-short-16x9.mp4` | 1920×1080, 30 fps — YouTube, X |
| `out/stills/1-forge.png` … `6-end.png` | review frames: one per scene and the last frame |

> **The voiceover is a DRAFT.** The script asks for the voice "Noah – Confident
> Canadian Narrator" (`9hb1f7xQcMLB90qbYSY3`). It is a library voice, and the
> account's free plan can't use library voices through the API (HTTP 402
> `paid_plan_required`). So `scripts/vo.mjs` recorded this take with a built-in
> narrator voice. Free-plan audio isn't licensed for commercial use either.
> Before publishing:
>
> 1. On a paid plan, run `npm run vo` (it records Noah), then `npm run audio`
>    and `npm run render`.
> 2. Drop `.DRAFT` from the file names in `public/vo/` and from `VO_FILE` /
>    `VO_TIMING` in `src/timing.ts`.
>
> Every cut and caption follows the new take's timings by itself.

## The voiceover

> When a blacksmith forges a sword, the steel is heated until it glows orange.
> Then it's hammered flat, folded, and hammered again, to push the weak spots
> out. Then the blade is plunged into oil, and it hardens in seconds...
> straight out of RPForge, where you describe a FiveM script and it gets built.

It is one take. The text sent to the voice spells only the two names as they
are said ("R P Forge", "Five M"). `src/cut.json` places the take on the
timeline:

- Cuts fall only in the silences between phrases.
- The take is placed so the brief's scene cuts land on words: "heated" at
  3.0 s, "to push" at 8.0 s, "Then the blade" at 12.0 s and "straight" at
  16.5 s.
- The forge half plays at 1.0× and 0.97×. The pivot sentence plays at 1.22×,
  pitch kept, so it fits 16.5–20 s. The last word ends at 19.9 s.
- "seconds..." runs straight into "straight out of", with 0.12 s between them.

## Scenes (cut on the words)

| # | starts on | what is on screen |
| --- | --- | --- |
| 1 | the first word, 0 s | **The forge:** coals glow up, a grey bar slides onto them and heats through dull red to orange. HUD chip: 430 °C → 1200 °C, reached just before the cut. |
| 2 | "heated", 3.0 s | **The anvil:** the glowing bar is on the anvil and flares on "orange". Seven strikes on the beat: one after "orange", then "hammered", "flat", one after the fold, "hammered", "again" and one more. Each strike throws sparks and flattens the bar. On "folded" the bar's right half swings over. The chip counts the strikes. |
| 3 | "to push", 8.0 s | **Top-down diagram:** the blade's shape on a blueprint grid. Green arrows push the weak spots out through the edges, then the steel reads even. |
| 4 | "Then the blade", 12.0 s | **The quench:** the blade plunges into oil, steam bursts and the oil ripples. On "hardens" it snaps from orange to cold steel-blue, then rises slowly toward the camera. |
| 5 | "straight", 16.5 s | **The pivot:** the rising blade's point sweeps up the screen to near-black with a faint orange glow. The logo and wordmark land on "RPForge". A card types "police MDT for QBCore", then "Script ready" ✓ on "built". The last frame shows rpforge.co. |

Captions come from the take's own word timings (`src/timing.ts`). Each group
comes in whole on its first word and stays on one line, sized to fit:

- **Scenes 1–4:** white, lowercase, bold, one to three words at a time.
- **Scene 5:** big uppercase in the brand orange, in the groups STRAIGHT OUT OF
  / RPFORGE / WHERE YOU DESCRIBE / A FIVEM SCRIPT / AND IT GETS BUILT.

All text stays in the safe area:

- **9:16:** between y = 230 and y = 1440, clear of the right-side action icons.
  Scenes 1–4 use x = 230..850; scene 5's groups use x = 160..920.
- **16:9:** centred, above the progress bar.

## Sound

The four effects are synthesised by `scripts/sfx.mjs` (no samples) and mixed
under the voice in `src/Short.tsx`:

- fire crackle under scenes 1–2
- a hammer hit on every strike
- a hiss on the quench
- one low hit on the logo

## Art

- Original flat vector shapes only: simple shapes and soft gradients, no
  outlines, photos or borrowed assets.
- Brand colours come from `frontend-react/src/index.css`.
- The logo mark is `promo/logo/mark.png`.
- Fonts are the site's own Outfit, Inter and JetBrains Mono (SIL OFL), in
  `public/fonts/`.

## Commands

```bash
npm install
npm run studio      # preview and scrub in Remotion Studio
npm run vo          # record the take (key: ELEVENLABS_API_KEY in .env.local, never printed)
npm run audio       # cut the take to the timeline + synthesise the effects
npm run render      # both videos and the six stills into out/
node scripts/render.mjs at 3.5 9.1 [--wide]   # check frames at given seconds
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
