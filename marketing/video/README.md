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
node scripts/stills.mjs            # stills at 1, 3, 6, 10, 16, 19 s -> out/frames/gta6-quiet-city/
node scripts/stills.mjs --guide    # the same with the off-limits zones tinted -> out/frames/gta6-quiet-city-guide/
```

`npm run render:gta6`, `thumb:gta6` and `stills:gta6` are the same commands.
`out/` is not committed. `review/gta6-quiet-city/` holds small JPEG copies of the
six stills, the cover and the safe-area check, for the pull request.

The first render downloads Remotion's own headless browser. To use a browser
that is already installed, set `REMOTION_CHROME_EXECUTABLE` to its path.

## Optional assets

Both files are optional and neither is in the repository yet. Drop them in and
render again; no code changes.

| File | Used for | When it is missing |
| --- | --- | --- |
| `assets/rec/plan-step.mp4` | 8.0–15.0 s: a real screen recording of the Plan step on rpforge.co | a grey placeholder labelled `SCREEN REC: Plan step` |
| `assets/vo/gta6-quiet-city.mp3` | the voice-over, from frame 0 | the short is silent (the file has no audio track) |

Notes on the recording:

- The product's UI is never drawn or imitated in these videos. The slot shows
  the recording as it is, muted, or the placeholder.
- It keeps its own shape and is fitted into an 860 x 842 box. A viewport close
  to square (about 1030 x 1010) fills the box; a wide desktop recording becomes
  a low strip that is hard to read on a phone.
- Seven seconds are used, from the recording's first frame. A shorter clip
  holds its last frame. Record at least 860 px wide; smaller clips are not
  enlarged.

The voice-over script is `scripts/gta6-quiet-city.txt`; the upload copy
(YouTube title and description, TikTok caption) is
`scripts/gta6-quiet-city-meta.md`. No speech is synthesised by the render.

## Where things are

- `src/gta6/copy.ts`: the timeline and every word drawn on screen. Change
  wording there and nowhere else.
- `src/gta6/scenes.tsx`: the six scenes. `src/gta6/Gta6QuietCity.tsx` puts them
  on the timeline over the city backdrop. `src/gta6/Thumbnail.tsx` is the cover.
- `src/components/City.tsx`: the night city, drawn in SVG from seeded random
  numbers (the same on every render). It is generic on purpose: no game art,
  no logos, no fonts from any game or publisher.
- `src/components/Caption.tsx`: the burned-in captions. Lines are written one
  by one, so line breaks never depend on wrapping.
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
