# Presenter video — "what RP Forge does"

A host-fronted feature video built around the RP Forge avatar.

| File | |
|---|---|
| `../rpforge-what-it-does.mp4` | 1920x1080, 46s |
| `../shorts/rpforge-what-it-does-short.mp4` | 1080x1920, 46s |
| `../covers/what-it-does{,-short}.png` | end-card stills |
| `presenter.png` | the avatar (AI-generated, supplied by the owner) |
| `launch-banner.png` | the launch banner the avatar arrived with — kept as a brand asset |

Silent, like the rest of `promo/` — add music on upload (`../HOW-TO-ADD-SOUND.md`).

## The presenter is not lip-synced, on purpose

A talking-head cut with generated speech was priced first: **135 credits for a
single 15s clip**, 45 for the shortest possible 5s one, against a balance of
24.55. It does not fit, so this version uses the avatar as a **host** instead —
big at the open and close, and a small corner "reaction cam" through the feature
beats — while the product carries the middle. Nothing here pretends he is
speaking.

If the budget ever exists, the lip-synced route is Higgsfield's `ugc-review-video`
workflow (seedance_2_5, `mode:"omni_reference"`, `generate_audio:true`), and its
safety gate matters: a generated creator is a **host, never a customer**. No
invented ownership, results, or testimonial.

## The beats

| t | Beat |
|---|---|
| 0:00 | Host open — "AI that writes your FiveM scripts" |
| 0:06 | One prompt → the whole resource; QBCore / ESX / Qbox / Standalone |
| 0:13 | **Real footage** — the generated MDT actually running |
| 0:21 | Framework converter, ESX → QBCore → Qbox |
| 0:27 | Deploy to a paired server |
| 0:32 | Credit packs — never expire, failed generations are free |
| 0:38 | Host close → **rpforge.co** |

Every claim is checkable in the repo: the six files are what ScriptForge emits,
the packs are the live `CREDIT_PACKS`, "a failed generation never costs one" is
`_save_generation` only charging when the output is usable, and the footage at
0:13 is the real capture from `../showcase/`.

## Rebuilding

```bash
npm install                                # playwright-core + ffmpeg-static
node promo/presenter/render.mjs            # both formats
node promo/presenter/render.mjs --format wide
node promo/presenter/render.mjs --spot 2,9,17,24,30,36,43   # stills, no encode
```

Fonts come from `../launch/.fonts-cache/`, shared with the launch trailer. The
showcase capture is transcoded to `nui.webm` (VP9, gitignored) because
Playwright's Chromium has no H.264 decoder.

## One trap worth knowing

`seek(t)` writes an inline `transform` on every animated element each frame, so a
CSS `transform` on the same element is silently clobbered. The vertical cut needs
the 1100px-wide capture scaled into a 1080px frame; that scale therefore lives in
`--shotScale` and is multiplied inside `seek()`, not set in CSS.
