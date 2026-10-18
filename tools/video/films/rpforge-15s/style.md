# Style bible — RP Forge, 15 s

The brand as it ships on rpforge.co (`frontend-react/src/index.css`), lit like a product shoot. Nothing new
was invented for the film.

## Colour (6 families)

| Role | Value | Where |
|---|---|---|
| Ground | `#07070b` | Every frame; a 72 px grid at 2.8 % white drifts with the camera so moves read. |
| Surface | `#0d0d13` / `#13131a` / `#1c1c26`, composer `#101017`, lines at 7–12 % white | Cards, panels, chips. |
| Text | `#f0f0f5` (headlines `#fff`) | Headlines, UI labels. |
| Muted | `#a1a1aa` | Secondary text, the call-to-action sentence (≥ 7:1 on the ground). |
| Accent | `#f97316` → `#fb923c`; wordmark gradient `#f97316 → #ef4444` | The carrier block, buttons, the mark, "Free.", keywords in code. |
| OK | `#34d399` / `#6ee7b7` | Passed checks only. |

The framework logos (QBCore, ESX, Qbox) and the file-type dots keep their own colours, small. Light: one soft
orange pool (≤ 13 % alpha) follows the active component, plus a vignette. No other gradients.

## Type (local woff2 from `tools/video/bin/fonts`)

- **Outfit 900**, −3.5 % tracking: headlines, 96–148 px, masked line by line.
- **Outfit 800**: the "9 files" counter (230–320 px) and the wordmark.
- **Inter 400–600**: UI text, 20–30 px.
- **JetBrains Mono 400–600**: file names, code, labels.

## Motion vocabulary

- **Arrive slowly, leave fast.** Entries: `outExpo` / `outQuint` over 18–34 frames, or a damped spring
  (2–3 Hz, ζ 0.45–0.72). Exits: `inCubic` over 10–22 frames, with directional blur on the way out.
- **Words** rise out of a mask with a 3-frame stagger and leave upwards with a 1.5-frame stagger.
- **The carrier** (one orange block) flies on arcs with squash on take-off and landing and stretch in flight.
  It's always a measured screen rect, so every handoff lands on the pixels of what it replaces.
- **Anticipation:** buttons inhale (scaleX +5 %, scaleY −10 %) for 12–14 frames before the hit.
- **Holds breathe:** noise drift of ±3 px, slow pushes of 3–5 %, a glow pulse on the beats in the end card.
- **Motion blur:** an SVG Gaussian per axis, set from each moving element's velocity (a 180° shutter).
- **Every value is a function of the frame number** (`render(t)`); no CSS animations, timers or randomness.

## Style frames

Rendered in code from `scene.html` (`node render.js <fmt> qa/sf.png --still <frames>`):
`qa/style-frame-1-describe.png` (f 0), `qa/style-frame-2-files.png` (f 470), `qa/style-frame-3-checks.png` (f 690),
plus the 9:16 versions `qa/style-frame-*-tall.png`.
