# Film A — beat map

120 BPM, 30 beats of 0.5 s, one continuous take, 1080x1920, loops (last frame = first frame).
Topic: **AI blocks an exploit in a FiveM script**. Every word on screen comes from `copy` in
`film.html`; the right-hand column counts the film's own words visible in that beat (max 6).
UI text inside the real screenshots is not counted — the camera keeps it behind the copy.

Safe zone: key content stays between y = 288 (top 15%) and y = 1536 (bottom 20%).

| Beat | Time | What happens | Words |
|---|---|---|---|
| **Open** |||
| 1 | 0.0 | Frame 0 = the thumbnail: FiveM footage, glass toast "AI blocked this exploit" already up, cursor already moving. The toast pulses on the kick (an impulse: zero at frame 0). | 4 |
| 2 | 0.5 | Click on the toast. Six iris blades close over it (hexagonal aperture, blades = two vertices + both edge extensions + the short arc). | 4 |
| 3 | 1.0 | The iris snaps open onto the RPForge editor screenshot; the opening is a circle that becomes a rounded rectangle filling the frame. | 0 |
| 4 | 1.5 | Camera zooms on the prompt box; "Safe cash transfer" types in, orange caret. | 4 |
| **Generate** |||
| 5 | 2.0 | Camera follows the cursor to Generate; the "1 credit" tag pops from zero on a spring *before* the click. | 6 |
| 6 | 2.5 | Click. The button collapses into a track, the orange fill draws across; the editor contracts into the bar. | 3 |
| 7 | 3.0 | The bar narrows and the result unfolds from behind it like a paper map: centre, then the plus, then the corners. | 0 |
| 8 | 3.5 | The map splits into 3 tiles that partition it exactly, then reflows into a bento (code / title / checks). | 0 |
| 9 | 4.0 | The click at 3.72 zooms into the code tile; the zoom lands on the second hit of the track (4.0 s). | 0 |
| 10 | 4.5 | The guard line `amount <= 0 then return end` gets a red box; "Exploit denied" rises out of its line. The only red. | 2 |
| **Glass** |||
| 11 | 5.0 | Glass letters "1 credit" pop in one by one over the code (per-glyph canvas distance fields: map, mask, highlights). | 2 |
| 12 | 5.5 | They melt into one droplet (goo: blur + alpha threshold, the sharp letters composited atop) that stretches into a glass toolbar. | 2 |
| 13 | 6.0 | Click the adjust icon: the toolbar becomes a slider panel — Standard, Advanced, RPForge 2.0. | 6 |
| 14 | 6.5 | Press the knob: it turns into a glass lens; drag — the cost rolls 1 → 4 credits. | 6 |
| 15 | 7.0 | Drag on — 4 → 8 credits. | 6 |
| 16 | 7.5 | The panel drains into the lens; the lens spreads over the "Failed build" chip and **FREE** lands (camera punch, biggest moment). | 3 |
| **Price** |||
| 17 | 8.0 | The lens lifts into a glass orb (shadow grows). | 3 |
| 18 | 8.5 | The pricing screenshot opens inside the orb as a circle. | 3 |
| 19 | 9.0 | The orb expands past the corners and fills the frame. | 0 |
| 20 | 9.5 | "No subscription." rises out of a hairline. | 2 |
| 21 | 10.0 | "Credits never expire." rises out of a second hairline. | 5 |
| 22 | 10.5 | The lines sink back; the screenshot reflows into three pack cards (each card's crop slides out through its own mask while the new copy rises). | 6 |
| 23 | 11.0 | Click Builder: orange paints across it, the other packs slide out, camera zooms in, "Choose Builder" pops in. | 4 |
| 24 | 11.5 | Click "Choose Builder": the button morphs into a black pill "€19.99 / 50 credits". | 5 |
| **Close** |||
| 25 | 12.0 | The pill becomes a circle: a check draws, "Paid" rises; both shrink into an orange period. | 3 |
| 26 | 12.5 | The black circle floods the frame edge to edge in 0.3 s (overscaled past the far corners); the period rides up to centre. | 0 |
| 27 | 13.0 | Black. The wordmark springs out of its orange period (every letter at its offset × k, drawn k wide, so they stay touching); URL below in mono. | 2 |
| 28 | 13.5 | The URL underline draws across. | 2 |
| 29 | 14.0 | The letters squeeze back into the period like an accordion; the black contracts into a pill on the footage and the period grows into the toast's badge. | 2 → 0 |
| 30 | 14.5 | The black pill contracts into the badge, revealing the glass toast; its text rises. t = 15 = frame 0. | 4 |

## Sound

| Time | Music (Mixkit "Savana", 120 BPM) |
|---|---|
| 0–4 s | Main section, starts on a kick (no riser) |
| 4.0 s | The drop after the track's breakdown: the second hit lands on beat 9 |
| 12–15 s | The quiet breakdown, under the black close |
| 15 s → 0 | The kick returns on the loop point |

45 SFX cues (`CUES` in `film.html`), one downloaded Mixkit file per event, each placed so its
measured peak lands on the cue. Mix loudness-normalised to −14 LUFS, true peak −1.5 dBTP.
