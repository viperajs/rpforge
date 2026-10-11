# RP Forge launch video

15-second vertical launch spot for Shorts / TikTok / Reels — 1080×1920, 30 fps,
built with [Remotion](https://www.remotion.dev). The render is
`out/rpforge-launch.mp4`.

```bash
npm install
npm run studio      # scrub it in the browser
npm run render      # → out/rpforge-launch.mp4 (H.264 + AAC, ~2 min)
npm run still -- --frame=449 out/end.png    # one frame as a PNG
```

`npm run render -- --muted` renders it silent, for adding a platform sound on upload.

## Editing

| What | Where |
| --- | --- |
| Every on-screen word, the prices, the URL | `src/config.ts` |
| When things happen (frames) | `src/beats.ts` |
| Where the camera goes, and each shot's framing | `src/timeline.ts` |
| Positions and sizes inside each scene | `src/layout.ts` |
| Colours, fonts, platform safe zones | `src/brand.ts` |

Prices and credit costs come from `backend/pricing.py` and
`backend/model_tiers.py`; change them there first, then in `src/config.ts`.
Copy is laid out at fixed sizes, so after a longer edit scrub that beat in the
studio to check it still fits.

## The piece

| Time | Beat | Transition into it |
| --- | --- | --- |
| 0.0 s | **Hook** — "1 credit = 1 script.", moving from the first frame | — |
| 2.3 s | **Composer** — prompt typed, the `1 credit` tag lands on the button, click, `server.lua` streams in | the camera dives through the gap beside "=" |
| 6.7 s | **What a credit buys** — each cost drawn as that many credit tokens | whip pan right |
| 9.4 s | **No subscription. Credits never expire.** | rack focus: the list goes soft as the promise rises |
| 12.0 s | **End card** — Builder €19.99 / 50 credits, logo, URL, held to 15 s | pull back: the promise shrinks into the card's fine print |

Design notes:

- **One camera.** Each scene is a flat plane placed in one 3D space and
  projected with 2D transforms (`src/lib/camera.ts`), so text stays crisp and
  planes at different depths parallax. Each transition moves on a different
  axis — in, across, focus, out — and nothing ever cuts.
- **One recurring object.** The pricing page's orange square dot is the credit:
  the hook's full stop, the price tag on the button, the cost pips, the 50
  tokens in the pack.
- **One easing family** (`src/lib/motion.ts`): bezier curves for moves,
  springs with high damping for landings — one small overshoot at most.
- **Motion blur** is real temporal supersampling (`src/components/MotionBlur.tsx`),
  with the sample count following on-screen speed.
- **Safe zones.** Key text stays below the top 15%, above the bottom 20%, and
  left of the right-hand button rail (`RAIL` in `src/brand.ts`).
- The logo is a vector rebuild of `promo/logo/mark.png` (`src/components/Mark.tsx`),
  so it assembles from its three parts and stays sharp at any camera distance.

## Sound

`scripts/sfx.ts` synthesises the sound design into `public/sfx.wav` — no
samples or library music, so nothing to license or get claimed. It reads the
same timings as the picture (`src/beats.ts`, `src/cues.ts`) and runs
automatically before `studio` and `render`. Remotion stream-copies its AAC
track, which drops the encoder's 44 ms priming offset; the script writes cues
that much early so they land on their frames (re-measure after a Remotion
upgrade).

## Environment

Fonts (Outfit, Inter, JetBrains Mono) are bundled from npm — rendering needs
no network. Remotion downloads its own Chrome Headless Shell on first render;
where that is blocked, `remotion.config.ts` uses Playwright's headless shell
from `PLAYWRIGHT_BROWSERS_PATH`, or any browser in `REMOTION_BROWSER_EXECUTABLE`.
