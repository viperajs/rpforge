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
