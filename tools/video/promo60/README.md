# 60-second promo pipeline (`promo/rpforge-60s.mp4`)

Builds the 60 s, 16:9 RP Forge promo from four kinds of material:

| Layer | Made by | Where it ends up |
|---|---|---|
| Real UI footage | `demo_server.py` + `capture.py` + `assemble.py` | `work/cap/*.mp4` |
| Graphics (hook, labels, step pills, highlights, end card) | `overlay.html` → `render_overlay.py` | `work/edit/overlay*.mov` (alpha) |
| Background scenes (3 a.m. console, forge embers) | `scenes.html` → `render_scene.py` | `work/gen/fb_*.mp4` |
| Cinematic AI shots (optional) | Buzzy (Veo 3.1 / Seedance 2.5) | `work/gen/clips/S02…S11.mp4` |
| Narration | `make_vo.py` (Kokoro TTS, voice `af_heart`) | `work/vo/` |
| Score | `music.py` (numpy synthesis, no samples) | `work/edit/music.wav` |

`edit.py` cuts it all together frame by frame (speed ramps, punch-in zooms,
crossfades) and lays the graphics on top. `mix.py` places the narration, the
shots' own sound, the synthesised effects (`../sfx.js`) and the score, ducks
the score under the voice and normalises to −14 LUFS. `make_srt.py` writes
captions from the same narration timings.

All intermediate files go to `$PROMO60_WORK` (default `./work/`, gitignored).

## Two cuts from one edit

- `MODE=fallback` — local material only: the real UI, the real generated NUIs
  in `promo/nui-demos/`, the existing b-roll cold opens in `promo/*-broll.mp4`,
  and the two HTML scenes. This is what `promo/rpforge-60s.mp4` is today.
- `MODE=ai` (default) — the same edit with the Buzzy shots
  (developer at 3 a.m., heist, police, street race, mechanic, developer typing,
  city lights, vault, sunrise, embers). Drop each shot in
  `work/gen/clips/<ID>.mp4`; missing ones fall back to labelled placeholders,
  so the timing can be checked before every shot exists. Re-render
  `overlay.mov` with `--key overlay` for this mode.

## Rebuilding

```bash
# 0. once: fonts for the graphics, Python deps for the capture/render
tools/video/setup.sh
python3.12 -m venv work/venv && work/venv/bin/pip install -r backend/requirements.txt \
    playwright==1.56.0 kokoro-onnx soundfile numpy pillow   # (psycopg2 not needed)

# 1. real UI footage — the real backend with the model calls replayed from
#    generated/rpf_mdt (build) and generated/rpf_bankheist_esx (conversion)
DEMO_RES=rpf_mdt ./start_backend.sh &          # see demo_server.py; port 8010
(cd frontend-react && VITE_API_URL=http://localhost:8010 npx vite --port 5173)
for s in build convert fix shot; do
  ASSETS=work/assets python capture.py work/cap/$s $s && python assemble.py work/cap/$s work/cap/$s.mp4
done

# 2. narration, scenes, graphics, score
python make_vo.py "$PROMO60_WORK" af_heart 1.0 work/vo/af_heart     # lines in vo_lines.json
python render_scene.py console work/gen/fb_console.mp4
python render_scene.py sparks  work/gen/fb_sparks.mp4
python render_overlay.py work/edit/overlay_fb.mov --key overlay_fb
node make_sfx.js work/edit/overlay_fb.sfx.json work/edit/sfx.wav
python music.py work/edit/music.wav

# 3. picture, sound, mux
MODE=fallback python edit.py work/edit/video.mp4
MODE=fallback python mix.py  work/edit/audio.wav
ffmpeg -i work/edit/video.mp4 -i work/edit/audio.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 256k \
  -movflags +faststart -shortest promo/rpforge-60s.mp4
```

`python edit.py out_dir --stills 12.0 30.5 …` renders single frames for review
without encoding the whole minute.

## What is real

- Every UI frame is the current app running locally. The model calls are
  replaced by a stand-in that replays resources RP Forge really generated
  (`generated/rpf_mdt`, and `generated/rpf_bankheist_esx` for the QBCore → ESX
  conversion) at a fixed speed. The checks panel ("No issues found", Lua 5.4
  compile, security rules, NUI wiring) is the real verification pipeline run
  on those files.
- The NUI shots (`promo/nui-demos/`) are the generated interfaces running.
- The FiveM console in the hook is illustrative: typical error lines, not
  from a specific server.
- Narration is synthetic (Kokoro, Apache-2.0). The score and effects are
  synthesised in code, so there is nothing to clear for Content ID.
