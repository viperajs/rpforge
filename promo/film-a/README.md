# Film A — "AI blocks an exploit in a FiveM script"

A 15-second, 1080x1920, 60 fps launch film for TikTok / Shorts / Reels: one continuous
take at 120 BPM that loops (the last frame is the first frame). No intro: frame 0 is the
finished result and the thumbnail.

**Output:** `out/rpforge-film-A.mp4` · beat map: [`BEATMAP.md`](BEATMAP.md) · stills: `out/keyframes/`

## Reuse it for another topic

Change **only** the `copy` object at the top of `film.html` (every word, price, the URL and
the topic live there) and the footage, then re-render. Keep each beat at 6 words or fewer;
`BEATMAP.md` lists what is visible when.

## Inputs

| File | What | Where it comes from |
|---|---|---|
| `inputs/footage.webm` | 2 s of FiveM footage, 9:16, 60 fps, all-intra VP9 | `tools/prep_footage.sh <recording> <start-s> [crop-x] [source-fps]` |
| `inputs/editor.png`, `result.png`, `pricing.png` | Real RPForge UI | `tools/capture_ui.cjs` (see below) |
| `inputs/shots.json` | Where the prompt box, button, guard line and pack cards sit in those screenshots | written by `capture_ui.cjs`; edit it by hand for your own screenshots |
| `inputs/music.mp3`, `assets/sfx/*.wav` | Mixkit track + 31 SFX (not committed: the licence allows them in a video, not redistribution) | `tools/fetch_audio.sh` |
| `assets/fonts/` | Outfit 800 (wordmark), Inter (UI), JetBrains Mono (labels) — OFL | committed |

**The footage in this cut is a stand-in.** There is no FiveM recording of a blocked exploit in
the repo yet, so `inputs/footage.webm` is cut from the cold open of `promo/rpforge-hud-broll.mp4`
(an AI-generated city shot): `tools/prep_footage.sh ../rpforge-hud-broll.mp4 1.9 0.55 24` (the last argument motion-interpolates its 24 fps source to 60).
Replace it with a real 8–15 s capture where the exploit attempt gets refused before posting —
the toast on frame 0 claims exactly that. The film uses 1.5 s of the clip from `<start>`
(0.5 s under beat 30, 1 s under beats 1–2).

The screenshots are the real UI from this repo, driven locally with the fake-AI backend
(`backend/tests/manual_run_fake_chat_server.py`, `FAKE_VARIANT=transfer`, whose `server.lua`
returns early on `amount <= 0`): run it on :8010 and Vite on :5173
(`VITE_API_URL=http://localhost:8010 npx vite --port 5173`), then
`node tools/capture_ui.cjs "Safe cash transfer"`.

## Render

```bash
cd promo/film-a
tools/fetch_audio.sh                          # music + SFX from Mixkit
node tools/render.cjs --cues                  # SFX cue list from film.html -> out/cues.json
python3 tools/audio.py                        # music edit + SFX, -14 LUFS -> out/audio.wav
node tools/render.cjs                         # -> out/rpforge-film-A.mp4 (~15 min)
python3 tools/check.py                        # one frame per beat + single-frame pop scan

node tools/render.cjs --stills 0,6.9,11.8,13.75   # quick stills while editing
```

Needs Node + Playwright's Chromium (`/opt/pw-browsers/chromium`), ffmpeg with libx264 and
libvpx-vp9, and Python 3 with numpy, soundfile and Pillow.

## How it is built

- **One HTML file, pure in t.** `seek(t)` computes every style from the time; no CSS
  transitions, no timers, nothing carried from one frame to the next. Springs are closed-form
  step responses, and a value with many targets is the sum of one spring per change
  (`track`), so it stays a pure function of t. `loopTrack` adds the previous loop's springs so
  the cursor is already moving on frame 0.
- **Liquid glass.** Each glass element holds its own clone of the scene behind it, filtered by
  an SVG `feImage` displacement map (a rounded-rect distance field, or a canvas distance field
  for glass letters and the goo) through three `feDisplacementMap`s at slightly different
  scales — one per colour channel — plus a rim light and a shadow. `backdrop-filter: url()`
  misreads displacement maps in Chromium, hence the clones. Rim displacement is kept below a
  slope of 1 so the image never folds over.
- **Camera.** Screen = Q + (world − P)·Z with Q the centre of the safe zone; each stage has
  its own P/Z on springs, and the cursor scales with Z.
- **Footage.** All-intra VP9 (the Chromium that Playwright drives has no H.264 decoder),
  loaded as a blob URL (no range requests needed); every seek awaits `seeked`.
- **Motion blur.** 4 subframes per frame (shutter = the last ¾ of the frame), blended with
  ffmpeg `tmix`, encoded at 60 fps.
