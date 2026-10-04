# RPForge 2.0 promo (20 s, Remotion)

A standalone Remotion project. It is not part of the app and has its own
`package.json`; nothing here touches `frontend-react/` or `backend/`.

- 30 fps, 600 frames. Two compositions: `Square` (1080×1080, X) and `Reels` (1080×1920).
- Silent: no music, no voiceover. Text only, no logos.
- Colors and fonts come from `frontend-react/tailwind.config.ts` and `src/index.css`
  (`src/theme.ts`). Outfit, Inter and JetBrains Mono are bundled from @fontsource (`public/fonts/`).

## Scenes

| Frames  | Component             | Content |
|---------|-----------------------|---------|
| 0–60    | `TitleScene`          | "RPForge 2.0", then "runs on Claude Opus 5.5" |
| 60–180  | `PromptScene`         | The prompt typed into a `.chat-composer` look-alike (Framework QBCore, Model "RPForge 2.0 · 8 credits") |
| 180–330 | `CodeScene`           | `.chat-files` card: tabs appear one by one, code streams in with github-dark highlighting |
| 330–450 | `ChecksScene`         | Five checks that run on every build, one tick every 20 frames |
| 450–540 | `FrameworksScene`     | QBCore · ESX · Qbox · Standalone (the Framework dropdown's options) |
| 540–600 | `OutroScene`          | rpforge.co · "Free trial: 5 Standard generations" |

## Honesty rules this video follows

- **Code is real.** `scripts/extract-code.mjs` copies verbatim line ranges out of
  `generated/rpf_bankheist/` into `src/code/excerpts.json`, and the gutter shows
  the real line numbers. Re-run the script after changing a range; never hand-edit the JSON.
- **Every check is real** (see the comments in `src/scenes/ChecksScene.tsx`):
  `game 'gta5'` and manifest-file checks, `find_incomplete_files`, the
  money/item removal checks, and the one correction retry in
  `ai_generator._complete_validated`. No Lua compiler runs on main, so the video doesn't claim one.
- It says "runs on Claude Opus 5.5", with no benchmarks and no "own model"/"trained" claims.

## Commands

```bash
npm install
npm run studio          # preview in the browser
npm run stills          # stills/{square,reels}-{030,120,250,400,500,580}.png
npm run render          # out/rpforge2-promo-1080x1080.mp4 + out/rpforge2-promo-1080x1920.mp4
```

`remotion.config.ts` points Remotion at the container's Playwright headless
shell. On another machine, set `REMOTION_BROWSER` to a Chrome/Chromium
binary, or remove that line so Remotion downloads its own.

Reels safe area: every scene keeps its content between y=290 and y=1530
(`src/layout.ts`), clear of the top 250px and bottom 350px.
