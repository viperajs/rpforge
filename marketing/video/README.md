# RP Forge marketing videos (Remotion)

Vertical shorts for YouTube Shorts and TikTok, written as React components and
rendered with [Remotion](https://www.remotion.dev). Everything a video draws is
in this folder; nothing here is imported by the site or the backend.

```bash
cd marketing/video
npm install
npm run studio        # preview and scrub in the browser
```

## Videos

| Composition | What | Size | Length |
| --- | --- | --- | --- |
| `Gta6QuietCity` | "GTA 6 is out. Your FiveM city just went quiet." | 1080 x 1920, 30 fps | 600 frames, 20.0 s |
| `Gta6QuietCityThumb` | its cover (a still) | 1080 x 1920 | one frame |

```bash
npx remotion render Gta6QuietCity out/gta6-quiet-city.mp4        # the short
npx remotion still Gta6QuietCityThumb out/gta6-quiet-city-thumb.png
node scripts/stills.mjs            # one still per caption -> out/frames/gta6-quiet-city/
node scripts/stills.mjs --guide    # the same with the off-limits zones tinted -> out/frames/gta6-quiet-city-guide/
node scripts/stills.mjs 2.5 7.9    # any other moments, in seconds
```

`npm run render:gta6`, `thumb:gta6` and `stills:gta6` are the same commands.
`out/` is not committed. `review/gta6-quiet-city/` holds small JPEG copies of the
stills, the cover and the safe-area check, for the pull request.

The first render downloads Remotion's own headless browser. To use a browser
that is already installed, set `REMOTION_CHROME_EXECUTABLE` to its path.

## Timeline of `Gta6QuietCity`

The scenes follow the voice-over sentence by sentence, and every caption word
lands on the frame it is spoken (two frames early, so the eye is there first).

| Time | On screen | Caption | The voice says |
| --- | --- | --- | --- |
| 0.0–3.45 s | the empty street at night; the camera pushes in, the windows go dark | "GTA 6 is out." then, on the beat, "Not on PC." | "GTA 6 is out on consoles. Not on PC." |
| 3.45–7.73 s | a server's player list; the slots go grey one by one | "FiveM is still GTA V." | "FiveM is still GTA V, and your city just went quiet." |
| 7.73–10.13 s | one job card swings in (mechanic) | "Ship one new job before they come back." | the same |
| 10.13–15.9 s | the Plan step recording (or its placeholder) | "Describe the job in plain English." / "Edit the plan. Planning is free." / "You pay when you hit Generate." | "Describe it in plain English at rpforge.co. Planning is free. You pay when you hit Generate." |
| 15.9–18.0 s | the file list types in | "Check it on a dev server first." | the same |
| 18.0–20.0 s | end card: `rpforge.co`, "1 free credit after email verification" | | (silence) |

## Assets

| File | Used for | When it is missing |
| --- | --- | --- |
| `assets/vo/gta6-quiet-city.mp3` | the voice-over, from frame 0 (in the repository) | the short is silent (the file has no audio track) |
| `assets/rec/plan-step.mp4` | 10.13–15.9 s: a real screen recording of the Plan step on rpforge.co (not in the repository yet) | a grey placeholder labelled `SCREEN REC: Plan step` |

Drop a file in and render again; no code changes.

### Voice-over

`assets/vo/gta6-quiet-city.mp3` is a synthetic voice reading
`scripts/gta6-quiet-city.txt` word for word. It is one take with the pauses
between sentences shortened (the speech itself is untouched), levelled to about
-17 LUFS and padded to 20 s. No speech is synthesised by the render: the file is
an asset like any other.

To replace it with another recording:

1. Save the new file under the same name. Keep the sentences in the same order
   and leave the last two seconds (the end card) silent.
2. Re-time `src/gta6/copy.ts`: `SCENES` holds the second each scene starts at
   (a little before its first word), and every caption has `cues`, the second
   each of its words is spoken at. A transcript with word timestamps gives both.
3. Render `node scripts/stills.mjs --guide` and the short, and check it with
   the sound on.

The upload copy (YouTube title and description, TikTok caption) is
`scripts/gta6-quiet-city-meta.md`.

### Screen recording

- The product's UI is never drawn or imitated in these videos. The slot shows
  the recording as it is, muted, or the placeholder.
- It keeps its own shape and is fitted into an 860 x 842 box. A viewport close
  to square (about 1030 x 1010) fills the box; a wide desktop recording becomes
  a low strip that is hard to read on a phone.
- 5.8 seconds are used, from the recording's first frame. A shorter clip
  holds its last frame. Record at least 860 px wide; smaller clips are not
  enlarged.

## Where things are

- `src/gta6/copy.ts`: the timeline, every word drawn on screen and the cue of
  each word. Change wording and timing there and nowhere else.
- `src/gta6/scenes.tsx`: the six scenes. `src/gta6/Gta6QuietCity.tsx` puts them
  on the timeline over the city backdrop. `src/gta6/Thumbnail.tsx` is the cover.
- `src/components/City.tsx`: the night city, drawn in SVG from seeded random
  numbers (the same on every render): three rows of buildings that move against
  each other as the camera pushes in, rain, fog, and windows that go dark on
  "Not on PC." and come back on once the job ships. It is generic on purpose:
  no game art, no logos, no fonts from any game or publisher.
- `src/components/Caption.tsx`: the burned-in captions. Lines are written one
  by one, so line breaks never depend on wrapping; each word lands on its cue.
- `src/components/fx.tsx`: the shake, the ring, the sparks, the embers and the
  band of light.
- `src/theme.ts`: the site's palette and the safe area.

## Safe area

Shorts and TikTok draw their own UI over the frame, so no text goes in the
bottom 20%, the right 12% or the top 200 px (`SAFE` in `src/theme.ts`). Cards
and captions are centred on that area, not on the frame. After changing any
text, render `node scripts/stills.mjs --guide` and look at every still: all
type must sit inside the dashed box.

## Third-party pieces

- Remotion has its own licence: free for individuals and small teams, a
  company licence above that. See https://www.remotion.dev/license.
- Fonts: Outfit and JetBrains Mono from `@fontsource` (SIL Open Font License),
  bundled from npm so a render needs no network.
- The wrench glyph is from Lucide (ISC). The other glyphs are drawn here.
- `assets/brand/mark.png` is a copy of `promo/logo/mark.png`.
