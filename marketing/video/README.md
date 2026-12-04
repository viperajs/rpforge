# RP Forge — short-form video

Each short has a folder of its own here; its raw footage is under
`assets/<name>/` and the finished file under `out/`.

| Short | Folder | Film |
|---|---|---|
| "unaware hook 01" — three mascot clips, 15–16 s, vertical | `unaware-hook-01/` | `out/rpforge-unaware-hook-01.mp4` |

## unaware-hook-01

A 15–16 s vertical short for FiveM server owners who have never heard of
RP Forge: three Higgsfield clips of the robot mascot cut together, a voice that
reads the captions, the captions popping in word by word as it says them, an
original soundtrack with a hit on every cut, and an end card that loops back
into the first frame.

| | |
|---|---|
| Clips | `assets/unaware-hook-01/clip1.mp4`, `clip2.mp4`, `clip3.mp4` (5 s each, 1080 × 1920, 24 fps) |
| Film | `out/rpforge-unaware-hook-01.mp4` — 1080 × 1920, 30 fps, H.264 + AAC, −14 LUFS |
| Cover | `out/rpforge-unaware-hook-01-cover.jpg` |
| Contact sheet | `out/rpforge-unaware-hook-01-contact-sheet.jpg` — one frame of every second, the same frame of each, picked so none is the light on a cut |
| Voice | `assets/unaware-hook-01/voice/take.mp3` and `take.json` — one take, with the second every word is spoken on |
| Music, voice and font licences | `assets/unaware-hook-01/MUSIC_LICENSE.md` |

### Build

Needs Node 20+, ffmpeg (with libx264) and Playwright's Chromium.

```bash
cd marketing/video && npm install
```

```bash
npm install --no-save playwright && npx playwright install chromium
```

```bash
npm run hook01
```

The second command is only for a machine that has no Playwright yet. `hook01`
stops at once when a clip or the voice take is missing, and otherwise runs, in
order (it never calls a service: the voice is the take kept in `assets/`):

| Step | Writes |
|---|---|
| `unaware-hook-01/overlay.mjs` | `.work/…/overlay/*.png` — the captions and the end card, one transparent frame each, drawn by Chromium in the site's font and colours; stops if a word or the logo leaves the safe area |
| `unaware-hook-01/audio.mjs` | `.work/…/master.wav` — the voice, the synthesised cue stepping down under it, the clips' own effects where they are kept, mastered to −14 LUFS |
| `unaware-hook-01/render.mjs` | the film and the cover |
| `unaware-hook-01/sheet.mjs` | the contact sheet (`--guides` draws the platform bands, into `.work/`) |
| `unaware-hook-01/check.mjs` | nothing: fails unless the captions are the brief's lines exactly, the voice was sent those lines and the address and nothing else, everything drawn is inside the safe area, the file is 1080 × 1920 / 30 fps / H.264 / AAC / 15–16 s, −14 LUFS ± 0.7 with the true peak under −1 dBTP, the hit on every cut is louder than what leads into it and than an ordinary beat, the voice stands 6 dB over the music and effects in every sentence (3 dB in its hardest word), and the last frame is the first |

### Cutting

Everything about the cut is in `unaware-hook-01/edit.mjs`: which frames of each
clip are used, whether its own sound is kept, the caption, the end card, the
cover frame.

A caption is shown a phrase at a time. Each phrase (a `page`) has its own place
on screen, so the words never sit on what the picture is showing at that moment
— in clip 2 the first phrase is over the anvil while the arm is in the screen,
and the second under the block the hammer is about to hit. All three captions
are drawn at one size.

The voice sets when a word pops. Each sentence is spoken in one piece, and one
of its words carries `at`, the frame that word is said on — "fix." on the
hammer, "sentence." as the rack turns green, "Again." once the hand is on the
visor. Every other word pops on the frame the voice reaches it.

The clips are 24 fps and the film is 30: every fourth source frame is shown
twice, nothing is interpolated. Frame numbers in `edit.mjs` are counted after
that. Sounds tied to the picture and not to a word (the hand landing in
clip 1, the clip's own cut in clip 2) are `marks`.

### The voice

One take, made by hand and kept in `assets/unaware-hook-01/voice/`:

```bash
ELEVENLABS_API_KEY=… npm run hook01:voice
```

sends the caption lines and the end card's address — spelled the way they are
said ("Five M", "R P Forge dot co."), built from `CAPTIONS` and `END_CARD` in
`edit.mjs`, so nothing else can be sent — to the voice, model and settings named
in `VOICE` there, and writes `take.mp3` and `take.json` (each word's start and
end). It costs about 120 characters of credit. Change a caption and the build
stops until there is a take that says it.

```bash
node unaware-hook-01/voice.mjs --plan
```

prints when each sentence is said in the film and the frame every word pops on,
without calling anything.

In the mix the music steps down 9 dB and the effects 7 dB while the voice
speaks, and the build measures how far the voice stands over them, sentence by
sentence. The voice waits for the hit on a cut to land before it starts.

```bash
npm run hook01:probe
```

prints, for each clip, what the file is, where it moves and where it is dead,
and writes a picture of every sixth frame and of its sound into `.work/` — what
the trims are chosen from.

### Rules the build holds

- **Words on screen** are the three caption lines, `rpforge.co`, the logo's own
  "RP Forge" and `QBCore · ESX · Qbox · Standalone`. `check.mjs` compares what
  the page drew with those strings; nothing else can be added without failing it.
- **Words spoken** are the three caption lines and the address, in that order.
  `check.mjs` compares the take's text with them.
- **Safe zones**: nothing of ours in the top 220 px or the bottom 380 px of the
  1080 × 1920 frame, nor within 56 px of the sides — measured on every frame,
  at the peak of every word's pop.
- **Brand**: the colours are read from `frontend-react/src/index.css` `:root`
  and the display font from `frontend-react/tailwind.config.ts` at build time;
  the logo is `promo/logo/mark.png`, the master that
  `frontend-react/public/logo-mark.png` was scaled down from.
- **Sound**: the music and effects are synthesised by `audio.mjs`; the voice is
  a stock voice of a text-to-speech service; a clip's own sound is kept only
  when it measures as effects (see `assets/unaware-hook-01/MUSIC_LICENSE.md`).

`HOOK01_ASSETS`, `HOOK01_OUT` and `HOOK01_WORK` point a build at other folders —
that is how the pipeline is tried on stand-in footage without a stand-in ever
landing in `assets/` or `out/`.
