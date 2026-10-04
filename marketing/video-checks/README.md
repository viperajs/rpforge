# ScriptForge automated checks: 20 s promo (Remotion + synthesised sound)

A standalone Remotion project. It is not part of the app and has its own
`package.json`; nothing here touches `frontend-react/` or `backend/`.

- 30 fps, 600 frames (20 s). Two compositions: `Square` (1080×1080, X) and `Reels` (1080×1920).
- Edited to a 120 BPM track: one beat = 15 frames, and every cut, slam and tick lands on the grid.
- Colours, fonts, chips, stage pills and the "Automated checks" panel copy the site
  (`frontend-react/src/index.css`, `VerificationPanel.tsx`, `Icon.tsx`). The end card uses the
  RP Forge mark from `promo/logo/mark.png`.

## Timeline (beats → frames)

| Beats | Frames  | Scene      | Content |
|-------|---------|------------|---------|
| 0–3   | 0–59    | `Hook`     | "Every RP Forge script / now gets checked / before you get it." — one line per beat, riser into the drop |
| 4–7   | 60–119  | `Pillars`  | Drop. Lua compile check · 18 security rules · Manifest + framework checks, then each turns into a tick |
| 8–11  | 120–179 | `Compile`  | Real Lua 5.4 compiler: four files tick on the off-beats; CfxLua syntax chips (`` `hash` ``, `+=`, `?.`) |
| 12–15 | 180–239 | `Scan`     | A client-sent `price` paid out → the real `client-trusted-value` finding, alarm + shake |
| 16–23 | 240–359 | `Catches`  | "18 security rules", seven rules with their real severities, one per beat |
| 24–27 | 360–419 | `Send`     | Breakdown. A real first draft with 1 high finding goes back for one automatic fix |
| 28–31 | 420–479 | `Fixed`    | Second drop. The delivered build: every stage passed, the panel's own retry note, "No extra cost. No second charge." |
| 32–35 | 480–539 | `Report`   | The real report on `generated/rpf_bankheist`; in the chat · Dashboard history · README |
| 36–39 | 540–599 | `End`      | Final hit. rpforge.co · Failed builds are never charged · QBCore · ESX · Qbox · Standalone |

`src/timeline.json` is the single source of timing for picture **and** sound.

## Attention layer (`src/Effects.tsx`)

On top of the scenes, all deterministic (particle "randomness" is a hash of the index):
the whole frame punches on every kick; whip cuts glitch for ~6 frames (RGB slices, jitter, skew,
with a digital stutter in the soundtrack); each drop fires two shockwave rings and a spark burst
(green on the "Fixed" drop) with a sparkle sound; text slams land with a red/cyan chromatic split;
embers drift up and brighten on the beat; film grain over everything. Per scene: an underline wipes
under "checked", a scanner beam sweeps the code before the flag, each rule row flashes as it stamps in,
the "18" glows, the delivered panel glows green, and the end card has slow light rays and a shine sweep.

## Where every on-screen fact comes from

`scripts/extract_data.py` writes `src/data.json`; nothing in it is typed by hand.

- **Scan scene:** lines 3–9 of `backend/tests/fixtures/security/client-trusted-value/vulnerable/server.lua`
  (the rule's vulnerable test fixture, labelled "example" on screen), and the finding the real pipeline
  (`backend/verify_pipeline.py`) reports on it.
- **Auto-fix scenes:** RPForge 2.0 on the `qbx-hunting` task in
  `benchmarks/results/2026-10-03-after-fixes/` (`retried: true`). The raw first and final outputs are
  re-scanned: first draft = 1 high `client-trusted-value` at `server/main.lua:360`, delivered = all stages passed.
- **Report scene:** the pipeline run on `generated/rpf_bankheist` (1 medium, `reward-no-distance-or-cooldown`).
  Run here without selene, so lint-only low findings a full server would add are not shown.
- **Rule list:** names and severities from `docs/security_rules.md`. **Compile check:** `backend/lua_lint.py`
  compiles every `.lua` file (fxmanifest.lua included) after rewriting CfxLua syntax.

## Sound

`scripts/soundtrack.mjs` synthesises everything: no samples and no library music, so there is nothing to
clear for copyright. A minor-key track (G | Am F C G | Am F C G | Am): four-on-the-floor kick with a
mid "knock" for phone speakers, claps, hats, offbeat bass with sidechain, detuned-saw pads, a 16th-note
arpeggio, reverb and ping-pong delay. Sound effects sit on the timeline's events: word slams, whooshes into
whip cuts, risers into both drops, ticks, rule stamps, the critical-finding alarm, a rewind and typing
for the fix, chimes for the fix and the end card. It is loudness-normalised with ffmpeg (two-pass
loudnorm) to −14 LUFS, true peak ≤ −1.5 dBTP.

## Commands

```bash
npm install
npm run data            # re-extract src/data.json from the repo (needs python3; run from this folder)
npm run sound           # public/soundtrack.wav from src/timeline.json (needs ffmpeg)
npm run studio          # preview in the browser, with sound
npm run stills          # stills/{square,reels}-NNN.png, one per scene; or: node scripts/stills.mjs 40 232
npm run render          # out/rpforge-checks-1080x1080.mp4 + out/rpforge-checks-1080x1920.mp4
```

`remotion.config.ts` and `scripts/stills.mjs` point Remotion at the container's Playwright headless shell.
On another machine, set `REMOTION_BROWSER` to a Chrome/Chromium binary.
