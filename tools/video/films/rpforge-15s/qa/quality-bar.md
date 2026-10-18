# Quality bar: results on the final cut (round 9)

Measured on `promo/rpforge-15s-wide.mp4` and `promo/rpforge-15s-tall.mp4` (= `out/rpforge-15s-*-r9.mp4`)
with `qa.py` (`qa/measure-r9.json`), `beats.py` (`timing.json`) and the measurements quoted below.

| Bar | Result | Pass |
|---|---|---|
| Exact duration, size, frame rate | 15.000 s, 900 frames, 60/1 fps; 1920×1080 and 1080×1920; AAC 48 kHz 256 kb/s, 15.000 s | ✅ |
| Frame one finished | f0 is a composed frame: the prompt at headline size with its orange phrases, the composer, the "RP Forge · Build a FiveM script with AI" line (`qa/style-frame-1-hook*.png`) | ✅ |
| ≤ 1 s frozen per 30 s, no still over 0.5 s | longest still 0.07 s (16:9) / 0.12 s (9:16); frozen > 0.5 s: 0.0 s. "Low motion" (holds that breathe at ±3 px) 4.15 s / 4.63 s | ✅ |
| Text contrast ≥ 4.5:1 | lowest pair is the code gutter's line numbers, 5.7:1; muted captions 6.6–7.8:1; text on the orange button/note 6.9:1; everything else ≥ 8.9:1 (WCAG formula on the CSS colours). The generated NUI page keeps its own colours (verbatim output), incl. its dim disabled Sell buttons | ✅ (film text) |
| No collisions | the round-8 collisions (prompt over the tree label, 9:16 board tiles touching) fixed in round 9; rechecked by a fresh critic (see `ledger.md`) | ✅ |
| Inside safe margins | static content inside 5 %; 9:16 lower half clear of the right button strip (x ≲ 960) | ✅ |
| Brand colours match in the render | ground at top centre RGB (7, 6, 9) / (7, 6, 11) against `#07070b`; the accent present (151 k / 189 k orange pixels across sampled frames); palette from `frontend-react/src/index.css` | ✅ |
| Cuts and hits within 1 frame of the beat | every scene starts on a beat (frames 112, 252, 364, 476, 588, 784 = beats 4, 9, 13, 17, 21, 28); 24/24 kicks within 0.24 frame of the grid; 25/25 effect hits within 0.24 frame of their picture cue (onsets measured in the rendered stems) | ✅ |
| Loudness ~ −14 LUFS, no clipping | −14.1 LUFS integrated, −2.6 dBTP (4× oversampled, from the MP4); LRA 1.7 LU. Limiter: ≤ 4.9 dB on the logo hit (on its body at +60 ms, 2 ms windows), 4.2 dB on the send, ≤ 2.2 dB elsewhere | ✅ |
| Effects below music and voice | no voice. Effects bus −24.5 LUFS vs music −18.6 LUFS integrated; never above the music over any 400 ms window (closest −2.4 dB, at the checks) | ✅ |
| Understood with the sound off | every critic round's sound-off read (a 2 fps silent sheet, `qa/soundoff-r*.png`) restated the idea; round 8: "You type one fishing-job description into RP Forge, and it hands back a whole FiveM resource: 9 files and 1,148 lines of real code, its own in-game UI, and checks run before you get it. Then rpforge.co, with 1 free credit when you verify your email." | ✅ |
| Every claim in facts.json, nothing invented | every on-screen claim has a source line in `facts.json`; no testimonials, ratings, user counts, speeds or "secure". The code, file list, line count and NUI page are real benchmark output; the price (8 credits) and the offer (1 free credit on verification) are the backend's constants; staged elements are listed under `depictions` | ✅ |
| Anything generated is labelled | "Real output · benchmark, 3 Oct 2026" under the files; "Its own html/index.html" under the NUI; the music and effects are synthesized (no samples) | ✅ |
| Judged: beside the references without looking weaker | the round-8 director: "ship … premium and on-brand"; picture and sound "one more pass" on round 8; a fresh recheck of round 9: "ship" (`ledger.md`). Taste and minor items left open are listed there | judged |

Notes:
- LRA fell from 3.0 to 1.7 LU in round 9: the middle of the film was brought down so the logo hit stands above it
  on phone speakers (400 Hz–6 kHz proxy, loudest 50 ms: hit −11.7 dB vs checks −13.6, board −13.7, end bed
  −15.7; 400 ms: −13.5 vs −15.8 / −16.6 / −19.7). The build still rises ≈3 dB into the riser.
- The two dark frames before the hit (782–783) sit at −23.7 dBFS full band, ≈10 dB under the riser's top.
