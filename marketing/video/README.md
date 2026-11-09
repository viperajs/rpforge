# Script Checker promo video

A 30–35 s promo for the free FiveM Script Checker (`/fivem-script-checker`),
built with [Remotion](https://www.remotion.dev/). Two renders from the same
scenes: 1080×1920 (9:16) and 1920×1080 (16:9), H.264 + AAC, plus a poster PNG
each. Only the source is committed; `out/`, `assets/` (voiceover), generated
audio, screenshots and `.env.local` are ignored.

The script is `src/script.mjs`. The captions are those lines, word for word,
and nothing in the video says more than them.

## Pipeline

```bash
cd marketing/video && npm install

# 1. Footage: real UI through Playwright at deviceScaleFactor 3.
#    Production when it is reachable, else the local stack:
#    backend on :8000 and `npm run dev` in frontend-react on :5500.
BASE_URL=https://www.rpforge.co npm run shots      # or http://127.0.0.1:5500

# 2. Voiceover (ElevenLabs "Noah", voice_id in src/script.mjs), -14 LUFS.
#    Uses, in order: assets/voiceover.mp3 (one recording of the whole script,
#    split at the 6 longest pauses), assets/vo/lineN.mp3 (one clip per line),
#    or the ElevenLabs API with ELEVENLABS_API_KEY in .env.local for lines
#    still missing (--fresh regenerates every line through the API). A line
#    with no audio gets a silence placeholder and is named in the output so
#    it can be replaced. Node's fetch needs NODE_USE_ENV_PROXY=1 behind a
#    proxy; where the proxy injects the key, any placeholder value works.
npm run vo                     # add --no-scene-6 to drop line 6
npm run vo:showreel            # the 15 s cut's five lines

# 3. Render both formats to out/, with posters, then look at them.
CHROME_PATH=/path/to/chrome npm run render   # CHROME_PATH optional
npm run check                  # frames, sizes, scene-vs-voice alignment
```

`npm run studio` opens the Remotion Studio for the four compositions:
`Checker-9x16` and `Checker-16x9` (the 30–35 s cut) and `Showreel-9x16` and
`Showreel-16x9` (a 15 s cut with its own five-line narration in
`src/script.mjs`, audio from `npm run vo:showreel`).

## How the pieces fit

- `scripts/screenshots.mjs` — drives the page: empty, the three-file paste
  (`game 'gtav'`, `io.open` in a client script, a text field with no
  `SetNuiFocus`), the result, a clean zip (the repo's `corner-shop` fixture,
  "No issues found by these checks."), the navbar with Script Checker · Free.
  Writes `public/shots/meta.json` with the measured rectangles (in screenshot
  pixels) the scenes push-zoom onto.
- `scripts/voiceover.mjs` — trims, shortens pauses, speeds every line by one
  common factor (≤ 1.2×) when the lines would run past 34 s, normalizes to
  -14 LUFS, writes `public/audio/timing.json`. Also synthesizes the soft whoosh
  and click in `public/sfx/` with ffmpeg (royalty-free by construction).
- `src/timeline.mjs` — scene timing from the line durations: each scene
  starts on the first frame of its line's audio; the end card is on at least
  2.5 s. Word timing for the captions is estimated by character length.
- `src/scenes/*` — one scene per line. Scene 6 is an animated code card with
  our own QBCore snippet (`scripts/highlight.mjs` → `src/generated/snippet.json`
  through Shiki): the job check, then grade compared to grade.
- `scripts/check-frames.mjs` — ffprobe, 8 frames per video into `out/frames/`,
  the peak luma of every frame's unsafe bands (9:16: top 220 px and bottom
  420 px must hold no text; 16:9: nothing at the frame's edges), and each scene
  start against where its line's voice begins in the render, found by
  cross-correlating the line's WAV with the rendered audio (within 0.1 s).
- `scripts/check-copy.mjs` — the honesty audit: the script lines equal the
  brief word for word, every other string a scene renders is on its allowed
  list, and no ruled-out word (AI, 100%, Black Friday, user counts, vendors)
  appears anywhere a viewer could read. `npm run check` runs both.

Brand tokens in `src/theme.ts` mirror `frontend-react/src/index.css` and
`tailwind.config.ts`; the mark is `frontend-react/public/icon-512.png`.
