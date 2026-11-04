# Heist comparison video (Remotion)

A 50 s video, 16:9 and 9:16, both 30 fps H.264. It renders silent; `voice.py` adds the narration, and music goes under it afterwards.
The same prompt, "generate a heist mini game with an NUI scoreboard", was given to RPForge AI
and to another AI generator. The other generator is never named and its logo and URL never
appear. Its code is shown only as short snippets around each bug.

| Time | Scene |
|---|---|
| 0–4 s | Hook: "Same prompt. Two AI generators." and the prompt typing in |
| 4–20 s | Another AI generator: its NUI running, then frozen with three code callouts: "Can't be won", "Errors on the first click", "Infinite money exploit" |
| 20–40 s | RPForge AI: lockpick, thermite weld, wire cut, keypad drop-off and the crew scoreboard. Labels: "4 stages", "Server-verified mini-games", "No client-trusted money", "Auto-validated before delivery" |
| 40–46 s | Side-by-side table |
| 46–50 s | "RPForge AI · Scripts that actually run." and rpforge.co |

Every claim, with its file and line in each resource, is in [CLAIMS.md](CLAIMS.md). Every quoted
line in `src/data.ts` is verbatim from the other generator's files: the snippets are checked line by line
before a render. Change the copy and the claims together.

## Build

```bash
npm install
# 1. Footage: each NUI in Playwright, frame by frame, at 2x. Extract each zip into its own folder first.
#    No Lua runs: the pages get the messages their client scripts would send.
THEIRS_HTML=<their resource>/html OURS_HTML=<heist>/html node capture.js     # → public/footage/*.mp4
# 2. The quoted code against their files (fails on any difference)
node check-snippets.mjs <their resource>
# 3. Preview / render
npx remotion studio
npx remotion render src/index.ts Landscape out/rpforge-heist-compare-16x9.mp4
npx remotion render src/index.ts Vertical  out/rpforge-heist-compare-9x16.mp4
node stills.mjs out Vertical 360 1000     # single frames to check a layout
# 4. Narration: one line per beat, muxed in (the picture is copied) → out/*-voice.mp4 + out/vo.wav
ELEVENLABS_API_KEY=… python3 voice.py out/rpforge-heist-compare-16x9.mp4 out/rpforge-heist-compare-9x16.mp4
ELEVENLABS_API_KEY=… python3 voice.py --cut short out/rpforge-heist-compare-short.mp4
#    (no key: KOKORO_DIR=<dir with kokoro-v1.0.onnx + voices-v1.0.bin> gives a stand-in voice)
```

The lines and their start times are in `voice.py`. Each says only what the screen shows.
The script stops if a line would run into the next one.

Set `REMOTION_BROWSER` (stills) or `--browser-executable` (render) to use a Chrome Headless
Shell already on the machine. The footage and the renders stay out of git: they contain the
other generator's UI.

**Capture:** each page runs on Playwright's paused fake clock. CSS animations are driven
from the same virtual time, and each frame is a 3840×2160 screenshot, so the footage is
frame-exact. The pages get a dark gradient background in place of the game. The other page
asks for 'Segoe UI' first (what FiveM on Windows shows). This machine has none, so it gets
Inter rather than a fallback serif. Our page's preview ticker is replaced by the scoreboard
updates each clip sends. Each clip's key presses are timed from the challenge it was given,
so every pin, seam and code lands.
