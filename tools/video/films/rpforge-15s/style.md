# Style bible — RP Forge, 15 s

The brand as it ships on rpforge.co (`frontend-react/src/index.css`), lit like a product shoot. Nothing new
was invented for the film.

## Colour (6 families)

| Role | Value | Where |
|---|---|---|
| Ground | `#07070b` | Every frame; a 72 px grid at 2.8 % white drifts with the camera so moves read. |
| Surface | `#0d0d13` / `#13131a` / `#1c1c26`, composer `#101017`, lines at 7–12 % white | Cards, panels, chips. |
| Text | `#f0f0f5` (headlines `#fff`) | Headlines, UI labels. |
| Muted | `#a1a1aa` (labels lifted to `#c4c4cc`) | Secondary text (≥ 7:1 on the ground). |
| Accent | `#f97316` → `#fb923c`; wordmark gradient `#f97316 → #ef4444` | Buttons (with `#1a0b02` text, ≈7:1 — the product's white-on-orange measured 2.6–2.9:1), the mark, highlights, keywords in code. |
| OK | `#34d399` / `#6ee7b7` | Passed checks only. |

The framework logos (QBCore, ESX, Qbox) and the file-type dots keep their own colours, small. Light: one soft
orange pool (≤ 13 % alpha) follows the active component, plus a vignette. No other gradients.

## Type (local woff2 from `tools/video/bin/fonts`)

- **Outfit 900**, −2 % tracking (opened from −3.5 % after critics saw letters touching): headlines, 80–124 px.
- **Outfit 800**: the "9 files" counter (230–320 px) and the wordmark.
- **Inter 400–600**: UI text, 20–30 px.
- **JetBrains Mono 400–600**: file names, code, labels.

## Motion vocabulary

- **Arrive slowly, leave fast.** Entries: `outExpo` / `outQuint` over 18–34 frames, or a damped spring
  (2–3 Hz, ζ 0.45–0.72). Exits: `inCubic` over 10–22 frames, with directional blur on the way out.
- **Words** rise out of a mask with a 3-frame stagger and leave upwards with a 1.5-frame stagger; the checks headline instead punches in one word per check; the file count steps like an odometer, each new digit fading up in place.
- **Handoffs are made of content**, measured as screen rects so they land on the pixels they replace: the prompt
  becomes the chat bubble; the selected row opens into the code panel (the code revealed inside it); the price
  line's highlight flies onto the NUI's first price row; the checks card shrinks into the board; the camera flies
  through the board into the mark.
- **Anticipation:** the Generate button goes down to 0.88 and 30 % darker over 6 frames, contact on the beat, then pops back with a ring; the controls step back first.
- **Holds breathe:** noise drift of ±3 px, slow pushes of 3–5 %, a glow pulse on the beats in the end card.
- **Motion blur:** an SVG Gaussian per axis, set from each moving element's velocity (a 180° shutter).
- **Every value is a function of the frame number** (`render(t)`); no CSS animations, timers or randomness.

## Style frames

From the final render (`promo/rpforge-15s-*.mp4`, round 8): `qa/style-frame-1-hook.png` (f 0), `qa/style-frame-2-code.png`
(f 330), `qa/style-frame-3-board.png` (f 700) and the 9:16 `qa/style-frame-*-tall.png`.
