# RP Forge explainer — for server owners who have never heard of it

A 74-second motion-graphics explainer, made with [Remotion](https://www.remotion.dev) in two cuts laid out
separately (not cropped from each other). It starts with the viewer's problem, names RP Forge only after it,
then shows each tool on a recreation of the site's real screens, driven by a small blacksmith robot.

| File (`out/`) | What |
|---|---|
| `rpforge-unaware-explainer-9x16.mp4` | 1080×1920, 30 fps, H.264 (High, yuv420p), AAC 48 kHz — Reels, Shorts, TikTok |
| `rpforge-unaware-explainer-16x9.mp4` | 1920×1080, same — YouTube, the site, Discord |
| `rpforge-unaware-explainer-9x16.jpg`, `-16x9.jpg` | Covers |
| `rpforge-unaware-explainer-9x16-contact.jpg`, `-16x9-contact.jpg` | One frame per second of each final file, with its time |

Loudness, measured on the final files: see [Sound](#sound).

> **The voice in these files is a placeholder.** The video is timed for ElevenLabs' *Noah – Confident Canadian
> Narrator*, which needs a paid ElevenLabs plan. See [Voice-over](#voice-over) — one command swaps it in and
> re-times everything.

## The story

| # | Chapter | Narration | On screen |
|---|---|---|---|
| 1 | The problem | You run a FiveM server. You need a script, a job, a heist, a shop, and you can't write it. Or you bought one and it throws errors. Or it's ESX, and your server runs QBCore. | The viewer's own server: 0 players, the things it needs, an empty editor, a bought `shop.zip` whose console fills with script errors, an ESX script against a QBCore server. Not RP Forge's UI. |
| 2 | Reveal | This is RP Forge. | One blow on the anvil; the sparks settle into the mark, the wordmark lands. |
| 3 | Describe it | Describe what you want in plain words. It can plan it first, and the plan is free. Then it writes the whole resource: manifest, config, client, server, database, even the UI. For QBCore, ESX, Qbox or standalone. | ScriptForge's composer, the Plan switch and its *Plan · free* button, the plan card and Generate, the files of a real build written one by one, the four frameworks. |
| 4 | Screenshot to script | Have a screenshot of a UI you like? Drop it in, and it builds one like it. | A shop screenshot dropped on the composer, sent, and a shop UI built from it. |
| 5 | Fix my script | Script broken? Upload it, paste the console error, and get the fix back as a diff: what was wrong and what changed. | A file cracking on its compile error, the Fix composer with the zip and the console error, the fix card: what was wrong, what changed, the checks, the diff. |
| 6 | Convert | Need it on another framework? Convert it. | The build's ESX `server.lua` lines turning into QBCore's on *Convert to QBCore*. |
| 7 | Checked | Every build is checked before you download it. If a build fails, you don't pay, and pack credits never expire. | The build's checks going green one by one, its Download button; a failed turn with the server's own message; the Account page's credit card. |
| 8 | Free Script Checker | Got a script from somewhere else? Run it through the free Script Checker first. | A zip struck into the checker, the page's result: three findings with file and line. |
| 9 | Start | rpforge.co. Start with one free credit. | Mark, wordmark, rpforge.co, *QBCore · ESX · Qbox · Standalone*, the home page's closing call to action. |

The narration lives in `src/data/vo-script.json`. Every chapter's length, every caption word, the robot's mouth,
every beat of the picture, every sound effect and the music's sections come from the voice-over's alignment
(`src/lib/timeline.ts` → `src/lib/beats.ts`), so a new take re-times the whole video by itself.

## Claims and where the code says so

Every sentence the video says or shows about the product, and the code it was checked against.

| Claim | Checked against |
|---|---|
| Describe it in plain words | `frontend-react/src/components/chat/Composer.tsx:236` (the placeholder "Describe your script — English or Bulgarian"); `backend/main.py:3372` `_build_spec` (the chat's `build` action builds from the description) |
| It can plan it first, and the plan is free | `backend/main.py:3290` `_chat_plan` (no hold, a 0-credit `chat_plan` row); the plan card's line "plans are free" `frontend-react/src/components/chat/MessageList.tsx:251`; the send button's *Plan · free* |
| It writes the whole resource: manifest, config, client, server, database, the UI | The build the home page replays, `frontend-react/src/lib/demos/coffeeShop.ts` (written by `backend/tools/render_home_demo.py` from a recorded Standard build): `fxmanifest.lua`, `config.lua`, `client.lua`, `server.lua`, `sql/install.sql`, `html/index.html`, `html/style.css`, `html/script.js` |
| For QBCore, ESX, Qbox or standalone | `frontend-react/src/components/FrameworkPicker.tsx`; the framework allowlist `backend/main.py:648` `canonical_framework`; the build profiles in `backend/script_prompt.py` |
| Drop a screenshot in, and it builds one like it | Drag and drop on the composer, `frontend-react/src/components/chat/Composer.tsx:430` (`onDrop`) and `frontend-react/src/lib/images.ts`; `POST /uploads/images` `backend/main.py:3941`, `backend/image_upload.py`; `SCREENSHOT_RULE` `backend/ai_generator.py:397` (it rebuilds the layout; names in the screenshot are never copied, hence "one *like* it") |
| Upload it, paste the console error, get the fix back as a diff: what was wrong and what changed | `frontend-react/src/lib/fix.ts` (the zip, read in the browser), the Fix composer's console-error box; `backend/fix_input.py`; `backend/ai_generator.py:2778` `stream_fix_script`; `backend/fix_edits.py:360` `unified_diffs`; `frontend-react/src/components/chat/FixCard.tsx:171,177` ("What was wrong", "What I changed") |
| Convert it to another framework | `backend/main.py:2789` `_run_convert`, `backend/ai_generator.py:2496` `stream_convert_script` (ESX ⇄ QBCore ⇄ Qbox); the composer's Convert mode |
| Every build is checked before you download it | `backend/ai_generator.py:1577` `_complete_validated` runs `verify_pipeline.verify` (`:1641`) on every build before it is delivered; the stages on screen are the replayed build's own (`coffeeShop.ts` `checks.stages`) |
| If a build fails, you don't pay | `backend/main.py:1908` `_save_generation` releases the hold on any failure (`_refund_credits`, `:1781`); the failed turn's text "AI generation failed. No credit was charged." is the server's own (`backend/main.py:2222`, `:2266`) |
| Pack credits never expire | `frontend-react/src/pages/Dashboard.tsx:188` ("Pack credits never expire. Failed generations are never charged."), the card the video shows; `backend/pricing.py` (only a monthly plan's credits expire, which is why the narration says *pack* credits) |
| The free Script Checker | `frontend-react/src/pages/ScriptChecker.tsx:136` ("Free FiveM Script Checker", eyebrow "Free tool"); `backend/script_checker.py:1300` `check` (no account, no credits, no model call); `POST /checker/check` `backend/main.py:6484` |
| Start with one free credit | `backend/main.py:121` `SIGNUP_FREE_CREDITS = 1`, granted when the email is verified; "Start with one free credit" `frontend-react/src/pages/Home.tsx:243`; "1 free credit when you verify your email." `frontend-react/src/lib/i18n.tsx:53`; *Open ScriptForge* `Home.tsx:250` |
| QBCore · ESX · Qbox · Standalone (end card) | The home page's framework strip, `frontend-react/src/pages/Home.tsx:109`, and `FrameworkPicker.tsx` |

Left out on purpose: prices, promotion dates, "AI checker", "own/trained model", "100%", "safe", "we run your
code", and any vendor's or competitor's name. The only "AI" on screen is the server's own failure message,
shown as the chat shows it, and the only price is the in-game coffee's $5 in the real build's description.

## What is real and what is illustration

Real product output, produced by RP Forge's own code:

- **The build** (chapters 3, 6, 7): the coffee-shop resource the home page replays, its files, line counts and
  verification stages (`frontend-react/src/lib/demos/coffeeShop.ts`, imported as is).
- **The fix** (chapter 5): the broken resource is the test fixture `backend/tests/fixtures/fix/qb-broken-shop`
  (a real syntax error and a wrong qb-core export) with the console error FXServer prints for it. The fix is
  applied by `backend/fix_edits.py`, diffed by its `unified_diffs()`, and checked by `verify_pipeline` and the
  Script Checker (`scripts/sample_data.py` → `src/data/fix-sample.json`).
- **The checker result** (chapter 8): `backend/script_checker.check()` on `data/checker-sample/car_dealer`, an
  inert sample resource with three classic problems (`src/data/checker-sample.json`).

Written or drawn for the video (an illustration of what the product does, not a recording of it):

- The fixer's answer text in chapter 5 (WHAT WAS WRONG / WHAT I CHANGED and its edits, in the exact format
  `ai/prompts/scriptforge_fix.md` asks for), and the sample resource of chapter 8.
- The plan card's text in chapter 3 (the build itself ran with Plan off).
- The screenshot in chapter 4 (`data/screenshot/shop.html`, no brand) and the "General Store" UI built from it.
- The QBCore lines of chapter 6, written with qb-core's own API (`docs/framework-research/qbcore.md`).
- The problem montage of chapter 1 (the viewer's server, the empty editor, the console), the robot, and the
  covers' composition.

Every UI piece is the site's own markup and CSS: the video imports `frontend-react/src/index.css` itself
(`src/styles.ts`), recreates the components named in each scene's header comment, and uses the site's fonts
(Outfit, Inter, JetBrains Mono), its mark (`frontend-react/public/logo-mark.png`) and its framework logos
(`frontend-react/public/frameworks/`). No screen shows a button or number the site does not have.

## Voice-over

| | |
|---|---|
| Final voice | **Noah – Confident Canadian Narrator**, voice id `9hb1f7xQcMLB90qbYSY3` |
| Model | `eleven_v4`, `POST /v1/text-to-speech/{voice}/with-timestamps`, `mp3_44100_128` |
| Script | `src/data/vo-script.json` (866 characters) |
| Cache | `vo/cache/<first 16 hex of the sha256 of voice, model, format and text>.mp3` + `.json` (the endpoint's character alignment); a text already cached is never sent again |
| In use | `public/audio/vo.mp3` and `src/data/vo-alignment.json` |

**This cut uses a local placeholder voice**: Kokoro-82M, voice `am_michael` (Apache-2.0), spoken by
`scripts/vo_placeholder.py`, which writes the same three files in the same format so the whole video was timed
the way the real take will time it. The ElevenLabs take could not be made here: the checkout has no `.env.local`,
the session reached ElevenLabs through a proxy that adds the account's key, and that account is on the free
plan — its API refuses library voices such as Noah, and the 866-character script was more than the characters
left that month.

**The final voice-over must be generated on a paid ElevenLabs plan**: audio made on the free plan is for
non-commercial use only. With a paid plan's key:

```bash
cd marketing/video
echo 'ELEVENLABS_API_KEY=…' > .env.local            # git ignores it; vo.py never prints it
python3 scripts/vo.py                               # vo/voice.json "use": "final" → Noah, eleven_v4
node scripts/export-timeline.mts                    # chapters, beats, cues, music marks from the new alignment
node scripts/render.mjs video 9x16 && node scripts/render.mjs video 16x9
python3 scripts/audio.py --mux 9x16 16x9            # mix, -14 LUFS, mux into out/
scripts/contact-sheet.sh 9x16 16x9                  # then look at both sheets
```

`vo.py` refuses an alignment whose characters are not the script's text. If Noah's pace makes the video longer
than 75 s, shorten a line in `vo-script.json` rather than speeding the take up.

## Sound

- **Music and sound effects are original**, synthesized by `scripts/audio.py` from oscillators and noise: no
  samples, no loops, no third-party or generated audio of any kind, so no licence from anyone else is needed;
  they belong to this repository like its code. The score: a D-minor drone with a heartbeat kick under the
  problem, silence and a D-major swell on the reveal, a 100 BPM groove (D–A–Bm–G) from the first tool to the end
  card, its drums out for a bar when the script breaks, and a final chord on the last hit. Every effect (whooshes, pops,
  hammer hits, sparks, keys, the paste, the crack, the chime) is placed on the frame the picture uses.
- **Mix**: voice high-passed and gently compressed; music ducked 10 dB under the voice (40 ms in, 450 ms out);
  master to **-14 LUFS integrated, true peak -1.5 dBTP** (ceiling -1 dBTP), 48 kHz. `build/mix-report.json` has
  the numbers, `build/stem-*.wav` the stems.

Measured on the final files with ffmpeg's `ebur128` (true peak on):

| File | Integrated | True peak | LRA |
|---|---|---|---|
| 9x16 | -14.1 LUFS | -1.3 dBTP | 1.8 LU |
| 16x9 | -14.1 LUFS | -1.3 dBTP | 1.8 LU |

## Making it

Requirements: Node 20+, Python 3.10+ with numpy and scipy, ffmpeg (libx264 for the encode, `drawtext` for the contact sheets),
Chromium: `REMOTION_BROWSER` names one; otherwise the headless shell of this repository's cloud sessions when it
is there, else Remotion downloads its own (`webpack.cjs`).

```bash
cd marketing/video
npm ci
npx tsc --noEmit
npx remotion studio src/index.ts                     # Explainer-9x16, Explainer-16x9, Cover-9x16, Cover-16x9
node scripts/render.mjs stills 9x16 600,1200 0.5     # spot checks → build/stills/
node scripts/render.mjs sheet 16x9 0.25              # one still a second → build/sheet-16x9/
node scripts/render.mjs cover 9x16                   # → out/rpforge-unaware-explainer-9x16.jpg
```

`render.mjs video` draws every frame in a page of its own (`renderStill`, four pages at a time,
`REMOTION_CONCURRENCY`) into `build/frames-<cut>/`, then encodes them in one pass with ffmpeg (H.264, CRF 16,
BT.709) into `build/<cut>-silent.mp4`; `REMOTION_RESUME=1` keeps the frames of an interrupted run. Remotion's
`renderMedia` draws frame after frame in the same few pages, and there a page now and then kept a region of an
earlier frame: a caption that had already gone, half a word of the one before. Two renders of the same cut differed
on about 200 of their 2,229 frames. A page that has drawn nothing before cannot keep anything. For a related reason the
site's CSS transitions and keyframe animations are off in the video (`src/video.css`): they run on the browser's
clock, not the frame, so the chat's pulsing dot and the Plan switch's knob are worked out from the frame instead.

The sample data is regenerated from the backend with `python marketing/video/scripts/sample_data.py` (the
backend's requirements installed), the screenshot with `node scripts/make-screenshot.mjs` (Playwright), the reveal's spark
targets with `python3 scripts/logo_points.py`.

Layout rules: every scene lays out from `src/lib/layout.ts`. The 9:16 cut keeps the top 220 px and the bottom
380 px clear of anything that matters (`SAFE` in `src/lib/format.ts`) for the platforms' own buttons and
captions. Where the robot's hammer meets a button, the button's position comes from
`node scripts/render.mjs probe <cut> <frames>`, not from guesswork.

## Licences

- Remotion: free for individuals and for companies of up to 3 employees; larger companies need a company
  licence ([remotion.dev/license](https://www.remotion.dev/license)).
- Fonts (Outfit, Inter, JetBrains Mono, through @fontsource): SIL Open Font License 1.1.
- highlight.js: BSD-3-Clause.
- Kokoro-82M (the placeholder voice in this cut, replaced by the final take): Apache-2.0.
- Music, sound effects, the robot and every drawing: original, made for this repository.
