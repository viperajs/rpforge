# RP Forge shorts (A/B test)

Two vertical videos for YouTube Shorts, TikTok and Reels, built with
[Remotion](https://www.remotion.dev). Same offer, two presentation styles:

| Composition | Style | Length |
|---|---|---|
| `VersionA` | Pain → solution: hook over hand-typed code, three pains crossed out, the app building a script, the three packs, CTA + `SHORTS-A` | 30 s |
| `VersionB` | Price first: "1 credit = 1 script. €0.40.", a rolling price list ending on FREE, "No subscription. Credits never expire.", the Builder pack, CTA + `SHORTS-B` | 30 s |

Both are 1080×1920 at 30 fps, H.264 MP4 with a voiceover (AAC, about
-14 LUFS), and work muted too: every line is also on screen.

## Edit, then re-render

Everything the videos say (copy, prices, URL, promo codes, the launch-bonus
line, the code in the mock app, the voiceover lines, optional music) is in
**`src/config.ts`**.

```bash
cd rpforge-shorts
npm install          # first time only
npm run voice        # only after changing VOICE (the narration) in config.ts
npm run render       # both videos → out/VersionA.mp4, out/VersionB.mp4
npm run render:a     # just Version A
npm run render:b     # just Version B
npm run studio       # live preview in the browser while you edit
```

The first render downloads Remotion's headless Chrome once.

Headlines shrink to fit the safe area, so longer copy stays inside it, but
the biggest type comes from short lines. After a copy change, check the
layout without rendering whole videos:

```bash
npm run stills                          # a frame every 1.5 s of both versions
node scripts/stills.mjs VersionA 95 400 # chosen frames
```

The stills land in `out/stills/` with the platform-UI zones shaded red. In
the Studio, set the `showSafeZones` prop to `true` for the same overlay.

## Safe zones

Platform UI covers the top 15% (y < 288) and bottom 20% (y > 1536) of a
vertical video. All text stays between those lines and at least 96 px from
the sides (`SAFE` in `src/theme.ts`); only the background runs edge to edge.

## Voiceover

The narration is `VOICE` in `src/config.ts`: one line per beat, each with the
second it starts at, timed to the picture. It is synthesized locally with
[Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (Apache-2.0, free for
commercial use), voice `af_heart`, and the WAVs are committed in
`public/voice/`, so rendering needs nothing extra.

After editing a line:

```bash
npm run voice                         # regenerate the narration (about a minute)
npm run voice -- VersionB             # just one version
npm run voice -- --say "Try a line."  # audition a line first → .cache/kokoro/say-1.wav
```

The first run downloads the model (92 MB) and the voice into `.cache/kokoro/`.
`npm run voice` prints each line's length against the time before the next
one; a line that would overlap is sped up a little (up to `VOICE.maxSpeed`),
and one that still doesn't fit is flagged so you can shorten it or move the
next line. Write lines the way they're said ("four ninety-nine", not
"€4.99"). If you edit the lines and render without regenerating, the render
stops with an error instead of shipping old narration.

To use your own recordings instead: save them as `public/voice/VersionA/01.wav`,
`02.wav`… (one per line, same order, WAV), then `npm run voice -- --keep-audio`
re-measures them. `enabled: false` turns a version's voiceover off.

## Music

There's no music, so you can pick the track. Either add it in each
platform's editor (for promotional posts, use the platform's commercial /
royalty-free library), or render it in:

1. Put an audio file you have the rights to in `public/audio/`.
2. Set its path in `MUSIC` in `src/config.ts`, e.g. `file: 'audio/track.mp3'`
   (per version, so the two cuts can share a track or not).
3. Re-render. The track loops if it's short, fades in and out, and dips to
   `MUSIC.underVoice` (30%) while the voice speaks.

## Layout

```
src/config.ts          everything the videos say, voiceover included
src/theme.ts           colors, fonts, safe area, spring presets
src/timeline.ts        scene lengths (shared with the voice script)
src/versionA/          Hook, Pain, Fix (mock app), Offer
src/versionB/          Hook, CreditList (+ Odometer), NoSubscription, BuilderCard
src/components/        shared: Headline (fit-to-width), Eyebrow, CTA, Background…
public/brand/mark.png  the logo (from promo/logo/)
public/voice/          narration WAVs + manifest.json (from npm run voice)
scripts/voice.ts       the narration generator (Kokoro on onnxruntime-node)
scripts/stills.mjs     layout-check stills
```

Fonts (Outfit, Inter, JetBrains Mono) come from npm `@fontsource-variable`
packages and are bundled, so rendering needs no network.
