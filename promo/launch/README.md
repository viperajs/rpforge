# Launch trailer

The "launching in 2 days" announcement cut, built from the repo's own brand
assets and its own generated output.

| File | Size | Length |
|---|---|---|
| `../rpforge-launch.mp4` | 1920x1080 | 38s |
| `../shorts/rpforge-launch-short.mp4` | 1080x1920 | 38s |
| `../covers/launch.png` | 1920x1080 | end-card still |
| `../covers/launch-short.png` | 1080x1920 | end-card still |

Both cuts are the **same 38-second timeline**, laid out for their own frame —
not a letterboxed crop. Under 60s, so the vertical one qualifies as a Short /
Reel / TikTok.

**Silent**, like every other video here except the deploy one. Add music on
upload (`../HOW-TO-ADD-SOUND.md`).

## The beats

| t | Beat |
|---|---|
| 0.0 | Logo ignites out of an ember field |
| 6.2 | *Build Your GTA 6 RP Server with AI* |
| 11.2 | ScriptForge: a prompt is typed, six files appear, `server.lua` streams in, validated for 1 credit |
| 21.4 | Framework converter — ESX → QBCore → Qbox |
| 25.7 | Deploy to a paired FiveM server |
| 29.2 | Credit packs, no subscription |
| 32.4 | **LAUNCHING IN 2 DAYS** |

**The countdown is relative, so the video is only correct for two days.** It
says "in 2 days" with no date on screen — post it the day it is rendered, or
re-render with the number changed (`s7l1`/`s7l2` in `scene.html`).

Everything on screen is real: the Lua in the code panel is lifted verbatim from
`generated/rpf_bankheist/server.lua`, the packs are the live `CREDIT_PACKS`
prices, and the deploy card ends on `action_required` — move the folder, then
`ensure` — which is what the companion actually reports, not a fake one-click.

## Rebuilding

```bash
npm install                      # playwright-core + ffmpeg-static (devDependencies)
node promo/launch/render.mjs                 # both formats
node promo/launch/render.mjs --format wide   # 1920x1080 only
node promo/launch/render.mjs --format tall   # 1080x1920 only
```

Chromium is found at `/opt/pw-browsers/chromium`; override with `CHROMIUM_PATH`.
Brand fonts (Outfit, Inter, JetBrains Mono) are downloaded once into
`.fonts-cache/`, which is gitignored — the render is offline after that.

## How it renders

`scene.html` is not a video and not a recording of one. It exposes
`window.seek(t)`, which derives **every** visual — element transforms, the
typing, the code stream, each ember's position — from `t` alone. `render.mjs`
steps that function frame by frame and pipes the screenshots into ffmpeg.

That matters for two reasons: a slow machine can never drop or duplicate a
frame the way a screen recording would, and the same commit always produces the
same video. It also means the file opens in a normal browser as a live preview
(the playback loop is skipped under automation, via `navigator.webdriver`).

Two gotchas worth keeping in mind if you edit it:

- The ember field is seeded (mulberry32). Any PRNG you swap in has to be
  seeded too, or consecutive frames will jitter into noise.
- The code panel's `--codeH` must include its own vertical padding, or the
  bottom line clips mid-glyph.
