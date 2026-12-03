# RP Forge — "unaware" short, 15 s

A vertical motion-graphics ad for people who have never heard of RP Forge:
FiveM server owners who need a script, have a broken one, or need one moved to
another framework. It opens on their problem and names the product at second 4.

| | |
|---|---|
| Film | `out/rpforge-unaware-15s.mp4` — 1080 × 1920, 30 fps, H.264 + AAC, 15.000 s, −14 LUFS |
| Cover | `out/rpforge-unaware-15s-cover.jpg` (frame 186) |
| Contact sheet | `out/contact-sheet.jpg` — the frame each second starts on |

Everything is code: the picture is a [Remotion](https://www.remotion.dev)
composition, the soundtrack is synthesised by a script, and the voice is one
cached ElevenLabs take. A build is reproducible to the frame and the sample.

> **Before this runs as an ad:** the cached voice is a stand-in made on a free
> ElevenLabs plan, which is non-commercial. Generate the final take on a paid
> plan (see [Voice-over](#voice-over)); nothing else needs to change.

## Build

Needs Node 20+, ffmpeg, and a Chrome headless shell (a Playwright image has
one; otherwise Remotion fetches its own on the first run, or point
`CHROME_HEADLESS_SHELL` at one).

```bash
cd marketing/video && npm install
```

```bash
npm run build
```

`build` runs, in order:

| Step | Script | Writes |
|---|---|---|
| `npm run assets` | `scripts/sync-assets.mjs` | `public/fonts`, `public/brand` (the site's fonts and logo mark) |
| `npm run vo` | `scripts/vo.mjs` | `public/audio/vo.wav`, `src/data/vo.json` — reuses `vo/cache/`, so it calls the API only when the script, voice or model changed |
| `npm run audio` | `scripts/audio.mjs` | `public/audio/mix.wav` — music + effects + voice, mastered |
| `npm run render` | `scripts/render.mjs` | the film and the cover |
| `npm run sheet` | `scripts/contact-sheet.mjs` | the contact sheet |
| `npm run check` | `scripts/check.mjs` | nothing: fails unless the file is 1080 × 1920, 30 fps, H.264, 450 frames, ≤ 15.0 s, −14 LUFS ± 0.5, true peak ≤ −1 dBTP, and says when the voice is the stand-in |

While working on it: `npm run studio` (Remotion's preview), `npm run typecheck`,
and `node scripts/stills.mjs 0 119 253 --guides` (single frames with the
platform safe zones drawn, into `.work/stills/`).

## Voice-over

The text (`vo/script.json`, about 14 s):

> Need a FiveM script but can't code it? Describe it in one sentence, and
> RP Forge writes the whole resource. Script broken? Paste the error, get the
> fix. ESX to QBCore? Converted. rpforge.co

- Voice: **Noah – Confident Canadian Narrator**, `9hb1f7xQcMLB90qbYSY3`.
  Model `eleven_v4`, the with-timestamps endpoint.
- Three words are spelled for the voice and shown as written: "Five-M",
  "QB-Core?", "RP Forge dot co."
- The key is read from `ELEVENLABS_API_KEY` in `marketing/video/.env.local`
  (or the repository's `.env.local`). It goes into one request header and is
  never printed, logged or written to a file; both files are git-ignored.
- The take is cached as `vo/cache/<hash>.mp3` with its alignment in
  `<hash>.json` (the hash covers the voice, the model and the text), and both
  are committed: a re-render never bills again.
- `vo.mjs` cuts the take at the pauses between its five lines and lays each
  line where `vo/script.json` puts it (`at`, seconds). Words, characters and a
  loudness curve go to `src/data/vo.json` on the film's own clock — the
  captions, the mouth and the cues all read from there, so a new take re-syncs
  everything.

**The cached take is a stand-in.** ElevenLabs refuses library voices such as
Noah to free plans (402 `paid_plan_required`), so `vo.mjs` fell back to a
premade voice the free plan may use (Liam, `TX3LPaxmHKxFdv7VOQHJ`). A free plan
is also non-commercial. For the final film, on a paid plan:

```bash
npm run vo
```

```bash
npm run build
```

The first asks for Noah (one request, 197 characters) and caches it; the
second rebuilds picture and sound around the new take's timing. Check the
contact sheet again afterwards: a different voice paces the lines differently,
and each line must still end before the next one's `at`.

## How it is put together

```
vo/script.json            the words, the voice, where each line starts
src/cues.mjs              the cue sheet: scene cuts on the music's beats, the
                          rest on the voice — read by picture AND sound
src/timing.ts             the same cues, typed, plus the take's words
src/theme.ts              colours and fonts copied from frontend-react
src/layout.ts             where things stand (site px → video px)
src/director.ts           the mascot's performance: keyframes, visemes, blinks
src/components/Mascot.tsx the character rig (SVG)
src/components/ui.tsx     the site's own pieces at their CSS sizes
src/components/fx.tsx     motion blur, sparks, backdrop, grain
src/components/Captions.tsx  word-by-word captions
src/scenes/*.tsx          Hook, Generate, Fix, Convert, EndCard
src/Video.tsx             the stage: layers, camera, flashes, loop
scripts/audio.mjs         the soundtrack
```

Every frame is a pure function of the frame number (analytic springs,
keyframe tracks, seeded noise), so renders are identical run to run.

| Time | Beat |
|---|---|
| 0–2.3 s | Hook: a console full of script errors, a server row at "0 players", the mascot pops in |
| 2.3–6.6 s | One sentence is typed, the mascot taps Generate, seven files burst out and are checked off |
| 6.6–9.4 s | A red console error is pasted into Fix; the hammer mends the broken file; the diff and the green check |
| 9.4–12.2 s | "ESX" is struck and flows into "QBCore" |
| 12.2–15 s | The logo is forged: mark, wordmark, rpforge.co, "QBCore · ESX · Qbox · Standalone" |

The hook's entrance starts under the end card (frames 437–449 render the hook
at −13 … −1), and the soundtrack's tails wrap round, so the last frame runs
into the first with no seam.

**Sync.** The music is 128 BPM: 32 beats are exactly 15 s. Scene cuts and
hammer blows sit on beats; typing, the tap, the caption words, the mouth and
the address on the end card sit on the voice's timestamps.

**The character** ("Forgebot") is an original SVG rig: a small blacksmith
robot with a hammer. Its mouth is driven by the alignment (a mouth shape per
character being spoken, opened by the voice's loudness); it blinks, breathes,
squashes and stretches on landings and on the words it leans into, and it acts
on the interface — taps Generate, carries the error into the Fix box, hammers
the broken file whole, strikes the word and the logo.

**Safe zones.** Nothing that has to be read is in the top 220 px or the bottom
380 px. Captions sit in a band at y 236–446, the interface below it, the
character under that; `--guides` on `stills.mjs` draws both zones.

## What on screen is the real product

Every interface piece is rebuilt from `frontend-react` at the site's own CSS
sizes and scaled up, with its real strings. Nothing shows a price, a credit
count or a model name.

| On screen | Source |
|---|---|
| Colours, gradient, fonts | `src/index.css` `:root`, `tailwind.config.ts` |
| The chat composer, framework chips, Generate / Convert / Fix toggle, the Fix fields ("Attach the resource (.zip)", "or paste its files", both placeholders), "Convert to QBCore" | `components/chat/Composer.tsx`, `components/FrameworkPicker.tsx` |
| "Bank heist with a hacking minigame" | an idea the empty chat offers, `lib/emptyState.ts` |
| "Generating your script…", "Checking your script…", "Finding the problem and fixing it…", "Converting…" | `lib/turn.ts` |
| The file rows, "Automated checks", "No issues found" | `components/chat/FilesCard.tsx`, `VerificationPanel.tsx` |
| The Fix result: "Fixed", "1 file changed", the diff | `components/chat/FixCard.tsx`, `DiffView.tsx` |
| The error and its one-line fix | the repository's own fixture, `backend/tests/fixtures/fix/qb-broken-shop` |
| The mark and wordmark | `promo/logo/mark.png`, `components/BrandMark.tsx` |

The Fix and Convert buttons are shown as they look before a resource is
attached (no price on them, dimmed), because that is the only state in which
the real buttons carry no number. Framework chips are text only: the site's
chips carry third-party logos, which an ad must not.

Two things are deliberately **not** RP Forge: the error console and the
"Your server · 0 players" row in the hook. They stand for the viewer's own
server console and server list, and carry no brand.

## Claims

Only what the live site does today. The film and its captions say that RP Forge
writes a whole resource from a description, fixes a script from a pasted
error, and converts between ESX, QBCore and Qbox. They do not say or show:
an "AI checker", a model of our own, "100%", "safe", that code is run, a price,
a promo date, or any vendor or competitor. Offers belong in the post's caption.

## Licences

See [LICENSES.md](LICENSES.md): the music and effects are original
(synthesised by `scripts/audio.mjs`), the fonts are SIL OFL, the voice needs a
paid ElevenLabs plan before commercial use, and Remotion is free up to three
people.
