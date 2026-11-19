# Higgsfield clips

AI-generated footage used in the promo videos. Everything else in them is real:
screen recordings, in-game footage, and type set in the browser.

| File | What it is | Used in |
|---|---|---|
| `forge-anvil.mp4` | A hammer striking a glowing ingot on an anvil. 5 s, 720x1280, 24 fps, no sound. The hammer lands on frame 21 (0.875 s). | `shorts-v2/black-friday-short.mp4` (the hook and, blurred, the end card) |

## forge-anvil.mp4

Generated 2026-11-19 on Higgsfield with Kling 3.0 (`kling3_0`, mode `std`,
sound off, 9:16, 5 s; 7.5 credits). Prompt:

> Vertical cinematic shot inside a dark blacksmith's forge at night. In the lower
> half of the frame sits a heavy black iron anvil with a glowing orange-hot steel
> ingot resting on it. A blacksmith's hammer swings down from above and strikes
> the ingot: a huge burst of bright orange sparks explodes outward toward the
> camera in slow motion, then glowing embers drift slowly upward through the air.
> Pitch-black background with a faint violet and magenta neon glow reflecting on
> the wet metal surfaces. The upper third of the frame stays dark and almost
> empty, only a few drifting embers. Slow dolly push-in toward the anvil, shallow
> depth of field, anamorphic lens flare, high contrast, fine film grain,
> photoreal. Only a gloved hand and the hammer are visible, no faces. No text, no
> letters, no logos, no watermark.

The prompt asks for no text because video models garble lettering: every word
in the finished video is real type, added by `tools/video/scenes/black-friday.html`.
