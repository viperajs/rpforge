# What a person should still check

The film was built and judged unattended: renders, measurements and critic subagents that saw frames and
spectra, never a real screen or a real speaker. These are the things only a person can confirm.

## By ear

1. **The drop on real phones and laptop speakers** (13.07 s). On the phone-band proxy (400 Hz–6 kHz, 50 ms RMS)
   the hit is −12.1 dB against −14.6 for the board build and −16.9 for the end bed, but the proxy is a filter, not
   a phone. Play it on two phones at mid volume: the logo hit should be the biggest moment.
2. **The limiter at the drop.** It takes 4.5–4.9 dB off the first ≈80 ms of the hit (down from 7–8 dB). On good
   headphones, listen for a dull or squashed attack on the logo.
3. **Overall feel of the synthesized music.** Everything is generated in `audio.js` with no samples (no licence
   risk). It is clean and on the grid, but whether it sounds "premium" enough for the brand is taste.
4. **Platform loudness.** The master is −14.2 LUFS integrated, about −2 dBTP after AAC. YouTube/TikTok/Instagram
   will play it near their reference without turning it down much.

## By eye

5. **The air before the drop** (frames 780–783, 13.00–13.05 s) is near-black on purpose: the camera has flown
   through the board and the mark lands on 784. Confirm it reads as a breath, not a glitch.
6. **The NUI page's font.** The resource asks for Arial; the render container has no Arial and falls back to a
   metric-compatible sans. In-game (Chromium on Windows) it would be real Arial. Same layout, slightly different
   letterforms.
7. **9:16 safe areas.** Captions and the end card were placed inside the 5 % margins and away from the right
   strip where TikTok/Reels put their buttons, but check one upload preview on each platform.
8. **Small text at phone size**: the file names in the tree and the code lines are legible at 1080 px wide, but
   the code is proof, not reading material. Make sure the highlighted line `local payout = fish.price * amount`
   and its note read on a phone.

## Truth

9. **The depictions** listed in `facts.json` → `depictions` (rebuilt UI, restyled checks panel, emphasis in the
   prompt, the Plan label shortened, the board). Every claim on screen is traced to the repo, but someone who owns
   the brand should accept these simplifications.
10. **The offer**: "1 free credit · verify your email" is true today (`SIGNUP_FREE_CREDITS = 1`, granted on email
    verification, once per signup IP). If that constant changes, the end card must change (`scene.html`, and
    `tools/check_claims.py` does not read the film).
10b. **The free credit is not this build.** 1 credit buys one Standard generation; the run on screen is RPForge
    2.0 at 8 credits, and the button says so. On this exact task Standard delivered nothing in the 3 Oct benchmark
    (its then 16k output ceiling; it was never charged). Its budget has doubled since, but whoever posts the film
    should not caption it "try this for free".
11. **"RPForge 2.0 · 8 credits"** on the composer is the price today and on the day of the run (raised from 6 on
    2026-09-25, `backend/model_tiers.py`). If the tier price changes, the composer label must change.
12. **The run's date** "Real output · benchmark, 3 Oct 2026" is on screen; the check report was re-run on
    2026-10-18 (`qa/verify_report.json`).

## Harmless render noise

- The render log shows `net::ERR_TUNNEL_CONNECTION_FAILED` once: the NUI page posts `uiReady` to
  `https://qb-fishingjob/…` (FiveM's NUI callback URL, which only exists in-game). It changes nothing on screen.
