# RPForge partner video

A 19-second promo for the partner program, rendered frame by frame with
[Remotion](https://www.remotion.dev/) (React), with a local AI voiceover.

| Output | Size | For |
|---|---|---|
| `out/partner-vertical.mp4` | 1080×1920 | Shorts, TikTok, Reels |
| `out/partner-horizontal.mp4` | 1920×1080 | X, Discord |

Both: 30 fps, H.264 (yuv420p, BT.709) + AAC 192k, loudness −14 LUFS.

## Commands

```bash
npm run setup     # once: npm packages, Python venv, Kokoro weights (~360 MB)
npm run build     # speak changed lines, then render both videos   ← after editing the script
npm run render    # render only (after changing colours, logo or layout)
npm run render -- vertical    # one format only
npm run studio    # live preview in the browser, scrub the timeline
```

`npm run build` is the one command to run after any edit. It re-speaks only the
lines whose text or voice settings changed and reuses the rest.

## How it fits together

1. `scripts/voice.py` reads `script.json` and speaks each line into
   `assets/voice/line-N.wav`. It trims the silence, measures every file, and
   finds each word's timing. Clause boundaries are snapped to the real pauses
   in the audio, and the words inside a clause share its time by length. It
   writes everything to `src/timeline.json`.
2. Each scene lasts `pauseBefore + spoken line + pauseAfter`, rounded to whole
   frames. The last scene adds `ctaHold`. Change the voice and the video
   follows; picture and voice can't drift.
3. Remotion (`src/`) draws the scenes from `timeline.json` and `brand.json`.
4. `scripts/render.sh` renders, then runs a two-pass loudness normalisation
   that copies the picture untouched.

## Change the text

Edit `script.json` → `lines[].text`, then run `npm run build`.

- Wrap words in `*stars*` to colour them orange on screen
  (`"Running a *FiveM* server?"`). The stars are never spoken.
- `[shown|spoken]` puts one thing on screen and has the voice say another:
  `*[€0.30|thirty cents]*` shows the price and says "thirty cents". The
  on-screen word lasts as long as the spoken words.
- **Scene 1 (hook):** the first clause is the question ("Running a FiveM
  server?"). In the rest, the starred word is the giant price (on screen from
  frame 0, so it is also the thumbnail) and the other words are its label
  ("Scripts from"). `priceLabel` is the line under the price, and `footnote` is
  the small print at the bottom. **Keep the price true:** €0.30 is the
  300+ credit monthly plan's rate in `backend/pricing.py`, and one Standard
  script costs 1 credit. If pricing changes, change the line and the footnote.
- Every line is burned in as captions that light up word by word. In scenes 1,
  2 and 5 the headline *is* the spoken line, so it doubles as the caption. In
  scenes 3 and 4 a caption bar at the bottom shows it.
- **Scene 3 cards:** `cards[].title` / `sub` / `icon` (`percent`, `bolt`,
  `chat`, `check`, `ticket`). `cue` is the spoken word that makes the card pop
  in. If the word isn't in the line, the cards are spread evenly across it.
- **Scene 4 code:** `code` (use `\n` for new lines), `file`, `framework`. The
  typing speed adapts to the scene's length.
- **Scene 5:** the part before the first `?`/`.`/`,` becomes the small line
  above the headline ("Want in?").
- **Pauses:** `pauseBefore` / `pauseAfter` per line (seconds), or the defaults
  under `timing`. `timing.ctaHold` is the hold at the end.
- The `scene` value picks the layout (`hook`, `logo`, `benefits`, `code`, `cta`).
  Keep one line per scene.

## Change the voice

In `script.json` → `voice`:

- `kokoroVoice`: the current voice is `am_michael` (calm, US male). Other male
  voices: `am_fenrir`, `am_puck`, `am_adam`, `am_onyx`, `am_echo`, `am_eric`,
  `am_liam`, and British `bm_george`, `bm_lewis`, `bm_daniel`, `bm_fable`
  (set `kokoroLang` to `en-gb` for these). Kokoro's own quality grades rank
  michael, fenrir and puck highest among the US male voices.
- `speed`: 1.1 now (it was 0.9 in the first, 25 s cut). Lower is slower and calmer,
  and makes the video longer.
- **Piper fallback:** run `npm run setup -- --piper` once, then either set
  `"engine": "piper"` or run `npm run voice -- --engine piper`, then
  `npm run render`. The voice is `en_US-ryan-medium` (change `piperModel`).
  The Piper weights come from Hugging Face, which was blocked where this was
  built, so this path is checked against the Piper API but has not been run
  end to end.

`npm run voice -- --force` re-speaks every line.

## Change colours, logo, links

`brand.json`, then `npm run render`:

- `colors.accent` (`#F97316`), `accentLight`, `background`, `surface`, `text`, `muted`.
- `logo`: a file in `assets/`. **`assets/logo.png` is a placeholder copied from
  `promo/logo/mark.png`.** Replace it with your file (transparent PNG works best,
  any aspect ratio). If your logo already contains the name, set
  `"showWordmark": false`, which hides the "RPForge" text drawn next to it.
- `discord`, `site`: the text on the CTA.
- `gameplayOpacity`: see below.

Fonts are Inter (text), Outfit (wordmark) and JetBrains Mono (code). They
ship in `node_modules`, so a render never needs the network. To swap them, see
`src/fonts.ts`.

## Gameplay behind scene 1

Put a clip (`.mp4`, `.webm`, `.mov`, `.mkv`) in `assets/gameplay/` and run
`npm run build`. The first file alphabetically plays muted behind the hook at
`gameplayOpacity` (0.22), desaturated and fading into the background.
`assets/gameplay/` is gitignored. Use only footage you have the rights to.

## Music and sound

There is no music track from anywhere. `scripts/voice.py` (`music_bed`)
synthesises a soft pad that changes chord with each scene, plus a sub bass, a
quiet pluck pulse, a low hit on the first frame and a whoosh into each scene.
It is ducked 8 dB under the voice and sits about 14 dB below it overall. It's
all generated from sine waves and noise, so there is nothing to license.
`script.json` → `music.enabled: false` turns it off, and `music.volume` scales
it (1.0 = current).

To use a track of your own instead, **CC0 only**, put it in `assets/audio/`
and set `"file": "audio/your-track.mp3"` under `music`. It is ducked under the
voice automatically, and `volume` 1.0 is a sensible starting point. Write its
source and licence here:

| Track | Source | Licence |
|---|---|---|
| (none, generated bed) | `scripts/voice.py` | n/a |

## Licences

| Part | Licence |
|---|---|
| Kokoro-82M weights | Apache 2.0 (commercial use OK) |
| kokoro-onnx (runner) | MIT |
| Piper (fallback) | MIT |
| Inter, Outfit, JetBrains Mono | SIL Open Font License |
| Music and sound effects | generated in code in this folder |
| Remotion | [Remotion License](https://www.remotion.dev/license): free for individuals and companies of up to 3 people; larger companies need a company licence |

Remotion downloads its own headless Chrome. Where that is blocked, `render.sh`
uses a Playwright headless Chromium if one is installed, or the one you name in
`REMOTION_BROWSER`.

## Files

```
script.json        lines, voice, pauses, music       ← edit
brand.json         colours, logo, links              ← edit
assets/            logo.png, gameplay/, voice/ (generated), audio/music.wav (generated)
scripts/           setup.sh, voice.sh → voice.py, render.sh
src/               Remotion: Root (two compositions), PartnerVideo, scenes/, components/
src/timeline.json  generated by voice.py: never edit by hand
out/               the rendered videos (+ voice-preview.m4a, all lines back to back)
```
