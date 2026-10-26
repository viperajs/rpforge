# RPForge showreel (15 s, 1920×1080, 60 fps)

A motion-graphics spot: a hooded narrator in an LED mask tells you what RPForge
is while the product happens around him — the prompt is typed and sent, a
`server.lua` streams in, the four framework badges slam in on their words, a
scan validates it, the files fold into a folder that drops into a server, an
ESX snippet decodes into QBCore, a credit token spins in and flips into the
logo. Output: `promo/rpforge-showreel.mp4`.

Everything is code — no stock footage, no game assets, no samples, no library
music. The only outside service is ElevenLabs for the voice.

## Build

```bash
tools/video/setup.sh                       # fonts (once per container)
pip install numpy scipy                    # audio.py
cd tools/video/showreel

ELEVENLABS_API_KEY=… python3 take.py          # the take → data/take.json (needs api.elevenlabs.io)
python3 audio.py voice                        # → data/vo.mp3, data/vo.js (word timings)
node render.js --events data/events.json      # the cue sheet, from the picture's clock
python3 audio.py mix                          # → data/mix.wav, -14 LUFS
node render.js --video ../../../promo/rpforge-showreel.mp4 --audio data/mix.wav
```

Preview stills while working: `node render.js --still 3.2 --still 7.5 --out /tmp/x`
(each prints its render time), or `--contact 0.5` for one every half second.

`take.py` is the only step that touches the internet and uses nothing but
Python's standard library, so it can be run on any machine and its
`data/take.json` committed — the rest runs offline.

**Order matters.** The voice-over's word timings decide every cut, so after a
new take re-run `voice`, `--events`, `mix` and the video. Without `data/vo.js` the scene
falls back to the estimated timings in `shots.js` (`FALLBACK`) — fine for
previews, wrong for the final.

## How it is built

| File | What it does |
|---|---|
| `index.html` | Loads the modules. `window.render(t)` draws the frame for time `t`. |
| `lib.js` | Easing, deterministic noise, text helpers (`riseText`, `wordLine`, `scramble`). |
| `city.js` | The night city: baked sky/skyline plates (sharp + blurred), generic neon signs, freeway light trails, rain, bokeh. |
| `character.js` | The narrator. The LED mouth follows the voice's loudness and the letter being spoken. |
| `shots.js` | The edit: eight shots, cue matching against the voice-over, camera, shake, motion-blur windows, post settings, the SFX cue list. |
| `post.js` | WebGL2: motion-blur accumulation in linear light, dual-Kawase bloom, an anamorphic streak, chromatic aberration, glitch, grain. |
| `main.js` | Per frame: N sub-frames of the 2D scene → accumulate → post. |
| `render.js` | Local HTTP server + 4 Chromium workers, each rendering a range of frames to an MJPEG segment; one final H.264 encode with the mix. |
| `take.py` | ElevenLabs TTS *with timestamps* → `data/take.json` (stdlib only). |
| `audio.py` | The take fitted into the 15 s (a pitch-keeping stretch if it runs long), word/letter timings + loudness → `data/vo.js`; the score and every sound effect synthesised with numpy/scipy; the mix. |

Speed notes, measured in this container (SwiftShader, no GPU):

- `--disable-accelerated-2d-canvas` — Skia's CPU raster is ~3× faster than the GPU path here.
- Never `shadowBlur` in the 2D scene: 16 neon signs with it cost 400 ms a frame; bloom gives the glow for free.
- Float render targets are **RGBA32F**: SwiftShader filters half floats ~3× slower.
- Frames leave the page as JPEG from `canvas.toDataURL` (~50 ms) — a page screenshot of the WebGL canvas took ~700 ms.

The full 900-frame render takes about five minutes on 4 cores.

## Claims on screen

Every claim is one the product makes elsewhere and the code backs:
QBCore / ESX / Qbox / Standalone; streaming output; validation (Lua compile,
security scan, manifest, NUI wiring — `verify_pipeline.py`'s stages); a README
with every script; Deploy to Server staging the files (the server reads
`deployed/mechanic_job` — the companion stages them, the owner moves them and runs `ensure`); ESX → QBCore
conversion; credits. The voice says **"No subscription needed"** — not "no
subscription": a monthly plan exists since 2026-10-18 and
`tools/check_claims.py` flags the bare phrase. No prices, ratings, user counts,
GTA/Rockstar marks or claims about training a model.

The code on screen is real Lua against each framework's real API
(`exports['qb-core']:GetCoreObject()`, `ESX.GetPlayerFromId`,
`xPlayer.addAccountMoney`, `Player.Functions.AddMoney`, `exports.qbx_core`), and
the payout keeps the server-side distance check the security rules ask for.
