# RPForge motion-graphics episodes (15 s, 1920×1080, 60 fps — and two longer cuts)

Short spots in one style: a hooded narrator in an LED mask, a rainy neon city,
the product happening around him. Each episode is one script and one file in
`episodes/`; everything else — the engine, the city, the narrator, the UI kit,
the end card, the score — is shared.

| Episode | What it says | Output |
|---|---|---|
| `showreel` | What RPForge is: describe → it writes for QBCore/ESX/Qbox/Standalone → checks it → a ready resource; convert frameworks in one click; no subscription needed, just credits. | `promo/rpforge-showreel.mp4` |
| `screenshot` | Screenshot → script: paste a screenshot of a UI, RPForge reads the layout, plans it with you for free, builds it as your own NUI, wired and checked; no logos copied, no extra credits. | `promo/rpforge-screenshot.mp4` |
| `design` | Design mode on the owner's in-game casino design (LuckyBet, demo money): describe the app, use it like in the game, click anything and say what to change; every change is a new version, Undo is free. | `promo/rpforge-design.mp4` |
| `casino` | A showcase of a script built with RPForge — the owner's LuckyBet dice casino: an in-game casino app; over or under, set the bet, roll; target, payout and win chance always on screen; fake money only. | `promo/rpforge-casino.mp4` |
| `casinoclip` | The same showcase (same script, its own take) cut from the owner's own footage of the app instead of the drawn one. | `promo/rpforge-casinoclip.mp4` |
| `casinolong` | **43 s, 16:9.** LuckyBet on the owner's real QBCore server: the chat it was built in (the request, QBCore, 9 files, the checks), Design mode, the phone, a deposit from the bank, seven games, wins and losses in the balance, in-game cash only. | `promo/rpforge-casinolong.mp4` |
| `casinoshort` | **24 s, 9:16** (TikTok, Reels, Shorts). The same story at a short's pace: captions on top, the phone big, the narrator's last line full frame. | `promo/rpforge-casinoshort.mp4` |
| `tiktok` | **25 s, 9:16**, for TikTok, which took `casinoshort` down: the same footage as a build story — a phone app on a real server, built in RPForge (request, 9 files, checked), Design mode, opening from the phone, "in-game currency only, no real money". | `promo/rpforge-tiktok.mp4` |
| `cover` / `coverwide` | **Stills**, 9:16 and 16:9: the `tiktok` cut's cover, to pin or post where the video isn't. "This phone app runs on a real FiveM server — RPForge built it": the player with the QBCore phone and the app's icon on its home screen, the files card's checks and file tabs (never its request line), the narrator, the brand and rpforge.co, the "no real money" label. The 9:16 keeps the headline, the game and the checks inside the middle 3:4 a TikTok profile grid shows. | `node render.js --ep cover --still 1 --out <dir>` (and `coverwide`) |
| `appcover` / `appcoverwide` | **Stills**, 9:16 and 16:9: the script itself — LuckyBet's screens as they ran on the owner's QBCore server (lobby, dice, mines, blackjack, roulette, wheel; frames without a "YOU WON" pop-up), "an in-game phone app for QBCore", built with RPForge, the "no real money" label. These show the games, so they are not the TikTok cover. | `node render.js --ep appcover --still 1 --out <dir>` (and `appcoverwide`) |

Everything is code — no stock footage, no game assets, no samples, no library
music — except the owner's own footage: `casinoclip` (`assets/`) and
`casinolong` / `casinoshort` / `tiktok` (`footage/`, below). The only outside service is
ElevenLabs for the voice.

## Build

```bash
tools/video/setup.sh                       # fonts (once per container)
pip install numpy scipy                    # audio.py
cd tools/video/showreel
EP=design                                  # or showreel, screenshot, casino, casinoclip

ELEVENLABS_API_KEY=… python3 take.py --ep $EP     # the take → data/$EP/take.json (needs api.elevenlabs.io)
python3 audio.py voice --ep $EP                   # → data/$EP/vo.mp3, vo.js (word timings)
node render.js --ep $EP --events                  # the cue sheet, from the picture's clock
python3 audio.py mix --ep $EP                     # → data/$EP/mix.wav, -14 LUFS
node render.js --ep $EP --video ../../../promo/rpforge-$EP.mp4 --audio data/$EP/mix.wav
```

`casinolong`, `casinoshort` and `tiktok` draw the owner's recordings. Put them in
`footage/src/` under the names `footage/clips.js` gives (they stay out of git),
then cut the clips into frames once: `python3 footage.py` (~150 MB of JPEGs in
`footage/frames/`, also out of git). A frame the render needs and can't find
stops it with that instruction.

Preview stills while working: `node render.js --ep $EP --still 3.2 --still 7.5 --out /tmp/x`
(each prints its render time), or `--contact 0.5` for one every half second.

`take.py` is the only step that touches the internet and uses nothing but
Python's standard library, so it can be run on any machine and its
`data/<ep>/take.json` committed — the rest runs offline.

**Order matters.** The voice-over's word timings decide every cut, so after a
new take re-run `voice`, `--events`, `mix` and the video. Without
`data/<ep>/vo.js` the episode falls back to the estimated timings in its
`FALLBACK` — fine for previews, wrong for the final.

## A new episode

1. Its script in `take.py`'s `SCRIPTS` — only claims the product backs (see below).
2. `episodes/<name>.js` defining `Shots` = `{ init, draw, samples, post, sfx, music, Q, T }`:
   `FALLBACK` word estimates and `CUES` (one pattern per word a cut or slam
   lands on, in order), shots keyed to them, its sound cues, and `music`
   (`drums`: where the beat comes in, `hit`: the logo slam, `pulse`: where the
   intro pulse starts). Copy the frame loop, opener and end card from an
   existing episode; `kit.js` has the rest.
3. Any new sound cue gets a voice in `audio.py`'s `place_sfx`.

Longer than 15 s: the length in `take.py`'s `LENGTHS`, `duration` in the
episode's `Shots`, and `music.bars` (the score keeps its tempo and goes round
its chords again). 9:16: `setFormat(1080, 1920)` at the top of the episode
file; the city is drawn in its own 1920×1080 space, so draw it scaled to cover
the frame, and pass `dy` to `endCard` and a position to `bubble`. Footage: the
clip in `footage/clips.js`, `Shots.prepare(times)` awaiting `Footage.need` for every
clip frame its motion-blur sub-frames (`times`) draw, `Footage.draw` / `Footage.phone` to draw them.

## How it is built

| File | What it does |
|---|---|
| `index.html` | Loads the modules and `episodes/<ep>.js` (`?ep=`). `window.render(t)` draws the frame for time `t`. |
| `lib.js` | Easing, deterministic noise, text helpers (`riseText`, `wordLine`, `scramble`). |
| `kit.js` | Shared by every episode: cue matching, the narrator's mouth, panels/chips/code/cursor/sparks, shake, the narrator's picture-in-picture, the opening, the end card, post settings. |
| `city.js` | The night city: baked sky/skyline plates (sharp + blurred), generic neon signs, freeway light trails, rain, bokeh. |
| `character.js` | The narrator. The LED mouth follows the voice's loudness and the letter being spoken. |
| `luckybet.js` | The owner's LuckyBet app (the Dice screen from their recording), drawn on a phone — shared by `design` and `casino`. |
| `footage/clips.js`, `footage.py`, `footage.js` | The owner's recordings for `casinolong` / `casinoshort`: the clip list (source, times, crop), the cutter (exact frame counts at 30 fps, `ffmpeg`), and the page's loader — frame-accurate, awaited before each frame is drawn. |
| `assets/luckybet-dice.png` | The real app for `casinoclip`: the phone cropped from the owner's recording of 2026-10-29, the median of its frames (the app doesn't move in it, so the median is the clean frame without the cursor), corners rounded. `episodes/casinoclip.js` only sets `window.CUT = 'clip'` and loads `casino.js`. |
| `episodes/*.js` | The edits: shots keyed to the voice-over, camera, motion-blur windows, the SFX cue list. |
| `post.js` | WebGL2: motion-blur accumulation in linear light, dual-Kawase bloom, an anamorphic streak, chromatic aberration, glitch, grain. |
| `main.js` | Per frame: N sub-frames of the 2D scene → accumulate → post. |
| `render.js` | Local HTTP server + 4 Chromium workers, each rendering a range of frames to an MJPEG segment; one final H.264 encode with the mix. |
| `take.py` | ElevenLabs TTS *with timestamps* → `data/<ep>/take.json` (stdlib only). |
| `audio.py` | The take fitted into the 15 s (a pitch-keeping stretch if it runs long), word/letter timings + loudness → `data/<ep>/vo.js`; the score and every sound effect synthesised with numpy/scipy; a mix whose levels are measured, not fixed. |

Speed notes, measured in this container (SwiftShader, no GPU):

- `--disable-accelerated-2d-canvas` — Skia's CPU raster is ~3× faster than the GPU path here.
- Never `shadowBlur` in the 2D scene: 16 neon signs with it cost 400 ms a frame; bloom gives the glow for free.
- Float render targets are **RGBA32F**: SwiftShader filters half floats ~3× slower.
- Frames leave the page as JPEG from `canvas.toDataURL` (~50 ms) — a page screenshot of the WebGL canvas took ~700 ms.

A full 900-frame render takes five to seven minutes on 4 cores.

## Claims on screen

Every claim is one the product makes elsewhere and the code backs.

**showreel:** QBCore / ESX / Qbox / Standalone; streaming output; validation
(Lua compile, security scan, manifest, NUI wiring — `verify_pipeline.py`'s
stages); a README with every script; Deploy to Server staging the files (the
server reads `deployed/mechanic_job` — the companion stages them, the owner
moves them and runs `ensure`); ESX → QBCore conversion; credits. The voice says
**"No subscription needed"** — not "no subscription": a monthly plan exists
since 2026-10-18 and `tools/check_claims.py` flags the bare phrase. The code on
screen is real Lua against each framework's real API, and the payout keeps the
server-side distance check the security rules ask for.

**screenshot:** paste (or drop) a screenshot into Generate mode; the build
rebuilds its "layout, structure, colors and flow as original html/css/js plus
the Lua it needs" and copies no "logos, brand names, watermarks or author
credits", using a neutral name such as Corner Store — `ai_generator.SCREENSHOT_RULE`
and `SCREENSHOT_TURN_NOTE` word for word; the free Plan step sees the
screenshot and writes the Look & feel block the build follows; the NUI wiring
check is real (`nui_contract.py`: every name the page posts has a
`RegisterNUICallback`, focus is released); screenshots cost no extra credits.
ZEPHYRMART is made up — it is the example brand those prompts use.

**design:** the window is Design mode's own, from the owner's screen recording
of 2026-10-29 — the panel with the design's description and its instructions
("Use the page like in the game. To change something, switch to Edit (top
left, or S), click it and say what to change in the box next to it. Enter
sends it." and "Every change is a new version — Undo is free."), the Use page
/ Edit switch, Undo, New design and Close, the grid canvas and the phone. The
voice says only what that panel says. Its credit costs are left off the
screen (no prices), and the "Checks passed" chip stands for the panel's
"charged only if it passes the checks". The app is the recording's own design
too — LuckyBet, an in-game dice casino — with its "DEMO · FAKE MONEY" badge
kept on screen: play money inside the game, nothing to buy. Check the ad
rules of wherever it is posted; most platforms restrict gambling imagery,
even simulated.

**casino:** "built with RPForge" is the owner's own statement about the
script; the screen is the Dice screen from the same recording (`luckybet.js`,
shared with `design`) and nothing more — the other games are only the tab
names the recording has. The voice says what that screen shows: Roll over /
Roll under (the box names both; Roll over stays picked, so target, payout and
win chance stay 50.00, 1.98× and 49.99%), the bet amount (the 2× key doubles
it to $200, as its label says), Bet, and the three stats; the roll lands on
73.41, over the target, and pays what 1.98× pays on $200 (+$196). "Fake money
only" is the app's own "DEMO · FAKE MONEY" badge. The same ad-rule advice as
`design` applies.

**casinoclip:** the phone is the owner's recording itself and the cut shows
only what it shows: the app idle at 50.00. The voice is the same, but the
picture names the controls instead of using them — a box over Roll over, Roll
under, the bet amount (½, 2×, Max) and Bet as each is said, a light across
Bet on "roll" — with no press, no roll and no payout, since the recording has
none. The stat cards and the badge that fly out are crops of the recording.

**casinolong / casinoshort:** the owner's own recordings of 2026-11-02 —
LuckyBet running in game on their QBCore server (the HUD reads "MY QBCORE
SERVER"), and the ScriptForge chat and Design mode it was built in. "RP Forge
built it" is the owner's statement, and the chat shows the build: the request
("Create an in-game casino app for a FiveM roleplay server…"), QBCORE, 9 files,
the tabs, and the README's verification table ("RP Forge checked this resource
automatically before delivery") for "checked before you get them". "Opens from
the phone": the QBCore phone, then LuckyBet. "Move money in from your bank":
two deposits in the wallet, and the game's own HUD taking −$2,000 from the bank.
The seven games named are the seven played, each shown with its real result —
wins (Dice, Mines, Hi-Lo, Wheel) and losses (Blackjack, Roulette, a Mines mine).
"In-game cash only": the in-game build has no "DEMO · FAKE MONEY" badge because
it uses the game's money — in-game currency, nothing real; Design mode's
preview still shows the badge. Edit's box is shown open and empty, its cost
line covered (no prices). The chat's sidebar, its composer (credit costs), the
admin page and the recording bar are cropped out. These two use real GTA V
gameplay from the owner's server: check the platform's rules, and Rockstar's,
before running them as paid ads (organic posts of gameplay are the norm).

**tiktok:** TikTok removed `casinoshort`, most likely under its gambling
rules. This cut keeps the footage and drops what reads as gambling: the words
casino, bet and win (voice and captions), the payouts and "YOU WON" pop-ups,
the table games and the deposits. It says "in-game currency only, no real
money" and carries a "GTA V ROLEPLAY · IN-GAME CURRENCY · NO REAL MONEY" label
on every frame; it starts on the game (no black opening frame) and keeps text
and the narrator inside TikTok's safe area. Its claims are the long cut's,
fewer of them. Post it with TikTok's content disclosure set to "Your brand".
Nothing guarantees a platform's review; this removes what the first one was
most likely flagged for.

**cover:** the same rules as `tiktok`, for a picture that stays on the
profile. The app's own screens list its games, so the game frame is the
moment the QBCore phone shows its home screen, the app's icon boxed; the files
card shows its checks and file tabs, not the request line above them.

No episode shows prices, ratings, user counts, or claims about training a
model; only `casinolong`, `casinoshort`, `tiktok`, the covers and the app stills show game footage (the owner's own).
