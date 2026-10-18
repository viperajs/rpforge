# Problems found in round 1 (recheck each one in round 2)

Each line is something a critic reported against the round-1 render. A round-2 critic should check each one
against the new render and say fixed / not fixed / changed.

1. No hook: frame 0 was a static headline + a small UI card; typing 15–17 px text at human speed.
2. Product category missing: "FiveM" / "AI" never on screen; no brand mark on frame 0.
3. Words → button "pour" read as a glitch: words piled up (3.2–3.6 s), then a near-empty frame (~4.0 s); the plan card appeared far from the composer.
4. One frame almost blank (f244) between the send button and the plan card.
5. Push-in cropped the prompt at the left frame edge (16:9 and 9:16); the 9:16 composer slid under its headline.
6. Plan → files: plan text, the outgoing headline, a "0 files" counter and the new headline all overlapped (≈6.6–6.9 s).
7. File rows overlapped each other while inserting and re-sorted; the 9th row was clipped by the card.
8. The "N files" counter ran ahead of the visible rows.
9. The selected row (server/main.lua) was orange text on an orange bar: 1.28:1.
10. Proof points held too briefly: "9 files" 0.45 s, "1,148 lines" 0.18 s, "No issues found" 0.23 s.
11. Files → code and code → checks were plain see-through dissolves (text over text).
12. An orange slab filled the frame at the files → code handoff.
13. Code shot: tilted card scrolling ~50 lines/s, nothing highlighted, code running into the right edge.
14. White text on the orange buttons: 2.5–2.9:1.
15. The orange dot covered the "N" of "No issues found" and sat on the header.
16. Layouts repeated (headline + card split three times); scale barely varied; ~30 % dead time (plan hold, checks hold, a 2.6 s static end card).
17. 9:16: lower half empty in several scenes; content in the right overlay strip (x > 950); "Free." touching y 1500.
18. Plan card body was copy written for the film (not traceable); the Dependencies line dropped /onesync; the plan depiction wasn't flagged.
19. Logo landed 5–16 frames after the boom; the boom was sub-only (inaudible on phones) and muddy against the music's sub.
20. Button press sounds 11 dB too hot → limiter pumping at the downbeat and the drop.
21. CTA ping buried under the music; first file tick masked.
22. Effects tail cut to digital zero mid-waveform at 13.53 s.
23. Music: bass-heavy and dull on top, empty high end in the intro with clicky typing over it, a 2-beat loop repeating for 7 s, the same whoosh at every scene change, an ending that just fades.
24. True peak of the music-only file at −1.25 dBTP (tight).
