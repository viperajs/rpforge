# Critic ledger

Each round, fresh critic subagents that never saw the build judged the render: 16:9 frames, 9:16 frames, a
sound-off read (a 2 fps silent sheet only), sync and loudness, a fact check, and a director's review. The builder
fixed the biggest problems first, re-rendered, and new critics rechecked every earlier item (`qa/r1-issues.md`).

## Round 1 → round 2

Verdicts on round 1: all six "one more pass", except the sound-off read ("understood").

| # | Problem (round 1) | Before | After (round 2) |
|---|---|---|---|
| 1 | No hook; tiny typed text on frame 0 | prompt at 15–17 px, static headline | frame 0 is the prompt at ~50 px (16:9) / 42 px (9:16), key phrases in orange; pull-back to the composer by 1.6 s |
| 2 | Product category missing | "FiveM"/"AI" never on screen, no mark on frame 0 | mark + "RP Forge · AI FiveM Script Generator" from frame 0 (site title, facts.json `category`) |
| 3 | Words → button looked like a glitch; empty frame ≈4.0 s | words piled up, 1 blank frame (f244: 0 bright px) | the prompt moves into the chat bubble whole; the plan card grows out of the composer's own rect; no blank frame |
| 5 | Push-in cropped the prompt; 9:16 composer under its headline | text at x = 0 for 1.1 s | the camera pulls back instead of pushing; the headline is gone from the hook |
| 6 | Plan → files: four layers of text overlapping | ≈18 frames | the plan clears in 12 frames before the counter (which appears at the first landed row) and the headline arrive |
| 7, 8 | Rows overlapped/re-sorted; the 9th row clipped; the counter ran ahead | 12 of 21 sampled frames overlapping | rows land in fixed slots (fly-in from the plan's names); the card fits 9 rows; the counter steps on each landing |
| 9 | Selected row orange on orange | 1.28:1 | white text on a 16 % orange tint with an orange left rule |
| 10 | Proof points too brief | 9 files 0.45 s, 1,148 lines 0.18 s, No issues found 0.23 s | 9 files ≈1.1 s, 1,148 lines ≈0.75 s, No issues found ≈1.2 s with the dot parked beside it |
| 11, 12 | See-through dissolves; orange slab at files → code | 50 % double exposures; full-frame orange | the selected row opens into the code panel (dark, no motion blur); outgoing layers clear before incoming text |
| 13 | Tilted fast code scroll, nothing highlighted | ~50 lines/s | flat panel, push-in on `local payout = fish.price * amount`, highlight + note "Price from a server-only config" |
| 14 | White on orange buttons | 2.5–2.9:1 | #1a0b02 on #f97316 (≈7:1) |
| 16 | Repeated split layouts, ~30 % dead time | 3× headline + card | 7 scenes: macro type, thread + plan, full-frame counter + tree, code macro, NUI, centred checks, lockup; holds ≤ 1.2 s |
| — | No FiveM identity / no payoff | abstract UI only | the resource's own NUI page, live, with the server's real prices |
| 18 | Plan body was film copy; /onesync dropped | 30 untraceable words | plan card = the four summary lines only, all from the run; /onesync restored; depictions listed in facts.json |
| 19 | Logo late on the boom; boom inaudible on phones | big scale-up +5.5 f, full size +16 f; sub only | the mark grows over 781–793 (outBack); the impact = 60–120 Hz punch + 1–4 kHz transient + a sub tail tuned to the drop's low C |
| 20 | Presses 11 dB hot, limiter pumping | −3 dBFS pre-master, ≈5.5 dB gain dips | −6 dB, soft-clipped |
| 21–22 | CTA ping buried; tail cut mid-waveform | −1.8 dB under the music; a hard stop at 13.53 s | CTA at 3.5 kHz +4 dB; every effect ends with a 40 ms fade |
| 23 | Dull, repetitive music, one whoosh for everything | 7 s two-beat loop, the same swell ×5 | a bed from frame 0 that opens on the press, a shaker for air, a chord change at every scene, arp patterns per scene, tom fills, six different transition sounds, a final stab that rings out |
| 24 | Music-only TP −1.25 dBTP | | loudnorm target −2.0 dBTP → −1.9 / −2.0 dBFS |

Measured after round 2 (builder's own numbers, pending the critics): mix −13.9 LUFS, peaks −1.9 dBFS; kicks
within 0.24 frame of the grid (28/28); effect hits within 0.2 frame of `timing.json` (20/20).

## Round 2 → round 3

Verdicts on round 2: fact check "ship", sound-off "understood"; 16:9, 9:16, sync and director "one more pass".

| Problem (round 2) | Before | After (round 3) |
|---|---|---|
| Blank frames on the beat | f112–122 (0 % readable px), f370–375, f589–595 | the plan card sits behind the composer, which slides away to reveal it; the code is present from its first frame; the checks overlap the NUI's exit — measured blank frames: 0 in 16:9 |
| Code → NUI and NUI → checks were cross-fades | blur + dissolve | the highlighted price bar flies out of the code onto the NUI's Mackerel row; the checks card slides up opaque |
| Price pill short, leader through `pcall`, code frozen 0.57 s | 0.6–1.0 s | 1.2 s on the blank line above, no leader, the push continues through the hold |
| Drop inaudible on phones | phone-band envelope −9 dB at the hit | a chord stab, a louder 1–4 kHz transient, a clap on the drop, the riser ducked: the drop became the loudest 50 ms on the phone proxy (−2.3 dB peak vs −5.2 riser) |
| Reveal sounds ahead of their fades | ≈2 frames | reveals reach ~50 % on their cue (0–1 frame) |
| Music dull, flat, same swell ×3, hiss | 4 kHz −10…−25 dB | a +3 dB shelf above 5 kHz, a build on the arp/hats, distinct transition sounds, crash tails low-passed |
| "NUI" jargon; no category on the end card | | "In-game UI included."; "AI FiveM Script Generator" under the wordmark |
| The orange dot read as a warning | amber beside a green pill | it lands as the pill's green status dot, lifts off orange |
| One reveal for every headline | 4× mask-up | "Checked before you get it." punches in one word per check; the counter rolls like an odometer |

## Round 3 → round 4

Verdicts on round 3: fact check "ship", sound-off "understood"; 16:9, 9:16, sync and director "one more pass". The
director's main charge: a feature list with no single idea, and the plan scene was both the least true (a
reconstruction; the run had no plan) and the slowest. The sync critic found that `loudnorm`'s linear mode had been
falling back to dynamic AGC.

| Problem (round 3) | Before | After (round 4) |
|---|---|---|
| Plan scene: a reconstruction, slow, the source of most text collisions | 2.3 s, f121–126 and f255–292 collisions | removed; the composer shows Plan off / "Generate · 8 credits", as the run was made |
| No single idea; the logo lands on a blurring checklist | five equal claims | a closing board — every real artifact in one frame under "One description. The whole resource." (site copy) — and the camera flies through it into the mark |
| File names crossing in flight | ≈0.45 s of overlaps | rows land in fixed lanes, one per 16th; nothing crosses |
| Code faded in over the list; empty row box | 4 + 2 frames | the code is revealed inside the opening row (a clip), opaque; the list leaves underneath |
| Master acted as an AGC; pumping; flat; TP −1.3 dBTP | LRA 1.8 LU; 6.5 dB GR at the drop, 4.8 dB at the press | one linear gain + a 4×-oversampled limiter: LRA 3.1 LU, no drift, AAC true peak −1.5 dBTP |
| Drop not louder than the riser/beats on phones | −19.3 vs −17.8 / −18 dBFS (above 200 Hz) | 50 ms RMS above 200 Hz: drop −12.5, riser −16.5, median beat −16.1 dB |
| No build | flat short-term loudness | no kick under the hook, kick from the press, thinner drums under the code, claps from the NUI, 16ths from the checks, the bus riding up ≈3 dB to the riser |
| Send press invisible | 2–6 px | 6 % press + an orange ring, a 2–5 kHz click |
| 9:16: empty top band, NUI into the right strip, tiny captions | y 220–720 empty; x 983 | the "Build a FiveM script with AI" line in the top band, composer raised; NUI anchored left; captions 30 px |
| The offer next to an 8-credit build | "Start with 1 free credit" | the site's own line: "1 free generation after email verification" |

Measured on round 4 (`qa/measure-r4.json`, builder's numbers): both formats 15.000 s / 900 frames / 60 fps;
−14.1 LUFS, −1.5 dBTP, LRA 3.1 LU; no frozen stretch over 0.1 s; 0 blank frames; kicks within 0.24 frame of
the grid (24/24), effect hits within 0.24 frame of `timing.json` (25/25).

## Round 4 → round 6 (round 5 was a builder-only pass, checked by measurement)

Verdicts on round 4: fact check "ship" after one correction (the benchmark sent a wrapped prompt, depiction #1
fixed); sound-off "understood"; 16:9, 9:16, sync and director "one more pass" (`qa/r4-issues.md`).

| # | Problem (round 4) | Before | After (round 6) |
|---|---|---|---|
| 1 | The prompt crossed the composer's rows at the press | f117–119 | the controls step back over send−8..send; the prompt leaves above them |
| 2 | Press invisible, result late | no scale-down, +2–3 f | 0.88 scale + 30 % darker over 6 f, contact on the beat, ring on release |
| 3 | Code reveal snapped early, spilled, top line sliced | row snap at 250 | the row opens by clip-path from 252 on the thunk; the code is masked inside it, top/bottom fades |
| 4–5 | Headlines over the next card; board tiles crossing | f472–474, f595–601, f619–631 | each headline clears before the next card; tiles fly in their own lanes with a spring and land in fixed slots |
| 6 | Mark faded in before the drop; stray periods; empty frames | 3–9 f early | the camera zooms through the board (blur rises with speed); the mark appears on 784 with an outBack pop |
| 7 | 9:16 pill in the platform strip; NUI/checks small | x 1005 | the pill is clamped inside x 930; NUI × 1.58, checks rows enlarged |
| 8 | NUI see-through at entry; bar over a half headline | | NUI opaque from its first frame; the bar flies after the headline is set |
| 9 | Proof points short | No issues 0.48 s, 1,148 lines 0.72 s | holds lengthened; finished in round 8 (below) |
| 10 | "1 free generation…" after an 8-credit build | | "1 free credit · verify your email" (true: `SIGNUP_FREE_CREDITS = 1`, granted on verification) |
| 11 | Odometer slices; card 2 px inside the margin | | a single rolling digit; card inside the 5 % margin |
| 12 | Drop limited 6.3 dB; riser top louder than the hit on phones; board ticks masked; TP −1.43 dBTP; kick limited on every second-half beat; cold start | | riser band-passed ≤ 4.5 kHz and silent for 2 frames before 784; layered hit; kick 0.37 in the second half; master TP −2.1 dBTP; an 8 ms start ramp |

Measured on round 6 (`qa/measure-r6.json`): −14.0 LUFS, −2.1 dBTP, LRA 3.0 LU; blank frames only 781–782 (the
deliberate air before the drop).

## Round 6 → round 8

Verdicts on round 6: all critics "one more pass", on smaller items. The sync critic's main charge: the master
limiter still took ≈7 dB off the drop, so it did not stand far enough above the build.

| Problem (round 6) | Before | After (round 8) |
|---|---|---|
| The limiter flattened the drop | 7.2–7.8 dB GR (10 ms windows) | the drop's clap, stab and crash given 6–15 ms attacks and longer bodies, the clap halved, the bus boost at the hit removed. The builder measured 4.5–4.9 dB on 10 ms windows; the round-8 critic, on 2 ms windows, still found **6.6–7.0 dB at +16–22 ms** — the builder's claim was wrong (window too long) |
| The hit not clearly above the board build on phone speakers | 400 Hz–6 kHz: hit −14.4 vs board −14.7 dB (50 ms RMS peak) | builder: hit −12.1, board −14.6; the critic, from the MP4: the hit beat the loudest other section (checks) by only ≈1.7 dB |
| Second-half kick limited on every beat | 2–3 dB GR per beat | kick 0.32 from the checks to the logo: worst beat ≤ 2 dB GR |
| Board ticks off the tile landings | tile start + 6 f | tile start + 13 f, on the spring's first stop |
| Riser and snare roll too bright at the top | | the snare roll's ramp halved |
| "No issues found" short; checks slow | full size ≈0.55 s | checks tick at 490/504/516/524/530, "No issues found" from 536 (≈0.87 s before the pull-back) |
| Odometer blink between digits | 1 frame near-empty per step | the next digit fades 60→100 % in place, the count pops 7 % on each landing |
| 9:16 NUI caption over the checks' entry; NUI near the left edge | | the caption leaves 26 f before the checks; NUI x 30 |

## Round 8 → round 9 (the final cut)

Verdicts on round 8: director "ship" (one note: the free credit is not the 8-credit build shown — now in
`facts.json` → `not_claimed` and `notes-for-humans.md`); picture and sound "one more pass". From here every
gain-reduction number is measured on 2 ms windows with the limiter's 96-sample lag removed.

| Problem (round 8) | Before | After (round 9) |
|---|---|---|
| Drop still limited ≈7 dB: clap, stab, crash and the 1–4 kHz layer peaked together at +15 ms | 6.8 dB at +16 ms; music stem +3.4 dB at the hit vs −0.9 elsewhere | the stab's attack moved to 60 ms (body, not transient), the clap's second hit cut to 0.5: 4.9 dB max, on the body at +60 ms (2.9 dB over the first 12 ms). The recheck found the music stem at the hit still ≈3 dB over the board's kick peaks (the builder had claimed parity) |
| Hit only ≈1–2 dB over the middle of the film on a phone | checks −13.6 vs hit −12.7 (50 ms) | the NUI zip −2.5 dB, claps −2 dB, the bus ride flat 0.93 through files–NUI, 0.86 under the checks, then up to 1.2 over the board: hit −11.7 vs checks −13.6 / board −13.7 (50 ms); −13.5 vs −15.8 / −16.6 (400 ms) |
| The send limited 4.6 dB | | the first kick at 0.8: 4.2 dB |
| No real air before the drop | 782–783 at −20 dBFS, ≈5 dB under the riser | the bus drops to 0.25 for 2 frames, the whoosh fades out over them: −23 dBFS full band, music stem −41 dBFS |
| Prompt text over the tree card's label | f118–124 (worse in 9:16) | the label fades in only as the bubble finishes (from 128) |
| Logo reached full size ≈4 frames after the hit; tiny mark on 783 | 60 % size on 784 | nothing on 783; the mark slams in at 116 % on 784 and settles in ≈10 frames |
| "No issues found" weakest proof point | dim teal 22 px | brighter green, 27 px, a glow pulse when it lands |
| 9:16 board: checks and NUI tiles touching | 0 px | ≈25 px gap (NUI y 900, bubble y 1250) |
| End tagline small and grey | 26–28 px #d4d4d8 | 32–34 px #ececf1 |

Left as taste (named by the round-8 critics): the closing board's length (≈3.3 s), "1,148 lines" at ≈0.83 s,
a quieter first second than the file count, the offer wording putting the email step after the credit.

Recheck of round 9 (a fresh critic, every row above measured independently): **ship**. All rows confirmed except
the music-stem claim, corrected above; the hit's phone-band margin measured +2.3–2.5 dB over the checks (50 ms)
and +2.7 dB (400 ms). Minor items it found and left as they are:
- 16:9 f124–127: the darkest frames of the film (mean luma 8.8) — the composer has gone and the tree card is still
  empty while the bubble flies; a side effect of holding the label back until the bubble has passed.
- f128: the first row and "1 file" arrive 2 frames before the folder label.
- f590 headline exit leaves clipped glyph fragments for a frame; 16:9 f772 the checks tile is cropped at the right
  edge during the fly-through.
