# marketing/video

Short vertical videos for TikTok, Reels and Shorts, rendered frame by frame so
a render is the same on any machine.

| Video | Output | Notes |
| --- | --- | --- |
| `patrick-01` | `out/rpforge-patrick-01.mp4` (1080×1920, 30 fps, H.264 + AAC, 13.7 s), `-cover.jpg`, `-contact.jpg` | `assets/patrick-01/CAPTIONS.md`, `assets/patrick-01/AUDIO_LICENSE.md` |

## Render

```bash
cd frontend-react && npm ci
```

```bash
cd marketing/video && npm install
```

```bash
node render.js patrick-01
```

One frame over the clip, for a look without a full render:

```bash
node render.js patrick-01 --still 9.6 /tmp/frame.png
```

Needs Node 18+, `ffmpeg` and `ffprobe` with libx264 and AAC on `PATH`
(`FFMPEG` / `FFPROBE` point at others; Playwright's bundled ffmpeg has neither
codec), and Playwright with its Chromium (`npm i -D playwright && npx playwright
install chromium` where it is not already installed; it is not a dependency
here so a machine's own copy is used).

## How a video is made

- `scenes/<name>.html` is every frame as a function of time: `window.render(t)`
  puts the page in the state of second `t`. No CSS animation, no timers.
  `window.SCENE` says how long each part is and where the clip is cut;
  `window.CUES` lists the sounds.
- `render.js` screenshots each frame with a transparent background and pipes
  them to ffmpeg, which lays them over the clip (trimmed, 24 → 30 fps, scaled to
  1080×1920 with Lanczos and a light sharpen), then mixes the sound, brings it
  to about −14 LUFS and writes the mp4, the cover and a contact sheet of the
  frame at every second with the safe zones drawn in.
- `lib/css.js` compiles the site's own stylesheet (`frontend-react/src/index.css`
  with the site's Tailwind config) for the scene. The product on screen is the
  app's markup in the app's CSS, at a phone's layout; what the scene adds of its
  own is listed under "NOT THE SITE'S" in the scene file.
- `lib/audio.js` synthesises every sound after the cut from the cue list. No
  samples and no library music.
- A scene may name a voice line (`SCENE.voice`: file, start, tempo, gain). It
  is mixed over the synthesised sound, which ducks under it; a missing file is
  reported and the render goes on without it.

## Rules a render enforces or a scene must keep

- Safe zones: nothing drawn in the top 220 px or the bottom 380 px of
  1080×1920. `render.js` measures every frame and fails the render otherwise.
- The product section shows only what the app shows: its labels, its file
  names, its states. No prices, times, promo dates or features that are not on
  the real screen.
- Fonts are the site's three families (Outfit, Inter, JetBrains Mono) from
  `@fontsource`, SIL Open Font License 1.1.
- Each video's `AUDIO_LICENSE.md` says where every sound comes from.
