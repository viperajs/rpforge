# HUD audit — 2026-09-10

Original resource extracted from the user's pasted output; no source fixes applied.

## Results

- Lua syntax: passed (Lua 5.5.1 parser, not FiveM's runtime).
- JavaScript syntax: passed (Node).
- Mock Lua runtime: 10 passed, 2 failed.
- Chrome desktop UI: 11 passed, 2 failed.
- Deterministic animation test: 1 passed, 1 failed.
- Follow-up in-app browser run: 11 passed, 2 failed at desktop and at 390px viewport width.
- Browser console also reported a MutationObserver error; neither the original HUD
  nor the simulator uses MutationObserver. Its source was not established, so this
  audit does not claim a clean browser console.

The two late-readiness failures in Lua and browser scenarios describe the same issue:
if initial NUI messages are lost before the UI is ready, there is no handshake or
retry. The HUD stays hidden. Toggling pause restores visibility but not balances.
The browser reproduces the missing-message condition; the Lua mock executes the
original client and drops messages before 1000ms. This does not establish how often
FiveM itself encounters this condition.

Animation continuity also fails: at the same simulated timestamp, a new money
update jumps from $88 to $100 before proceeding to $200. The final balance is correct.

README installation instructions conflict: two different resource folder names and
ensure commands are given. No original code or README has been changed.

## Run locally

From this directory:

```sh
python3 -m http.server 5510 --bind 127.0.0.1
```

Open http://127.0.0.1:5510 and click the UI test button. The page loads the original
HTML/CSS/JS in an iframe. Controls imitate NUI messages; no account, credits or
external services are used. The simulator does not execute Lua in the browser.

Separate deterministic checks:

```sh
lua test_client.lua
node test_animation.cjs
```

Both return nonzero while the documented failures remain. Real QBCore events,
CEF rendering, vehicle behavior, game focus and server integration require FiveM.
