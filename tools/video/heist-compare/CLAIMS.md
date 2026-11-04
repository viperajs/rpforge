# On-screen claims and their proof

Competitor = `generate_a_heist_mini_game_with_an_nui_s/` (the 5e8288fa zip).
Ours = `heist/` (the cb826223 zip). No Lua from either was run: every `.lua`
file was compiled with Lua 5.4 (`load`, never called) and read by hand. The
only Lua that ran is a 6-line reproduction of the scoping rule, written for
this check.

## Another AI generator: 3 bugs (all hold)

### 1. "Can't be won": the server rejects every winning score
- `config.lua:5`: `Config.TargetScore = 100`
- `config.lua:6` and `config.lua:8`: `ScorePerHit = 5`, `KeySequenceLength = 8`
- `server/main.lua:118`: `local maxPossibleScore = Config.KeySequenceLength * Config.ScorePerHit` (= 40)
- `server/main.lua:119-121`: `if score > maxPossibleScore or score < 0 then … return {success = false, message = 'Invalid score'}`
- `server/main.lua:129`: `local success = score >= Config.TargetScore`. Any score of 100+ was already refused at line 119.
- `html/script.js:100-104`: the key sequence loops when it ends, so scores keep climbing past 40.
  The UI shows the target as 100 (`html/script.js:44`).
- Result: the success reward is unreachable. A player who scores over 40 gets
  "Invalid score" and no reward at all, not even the $500 consolation.

### 2. "Errors on the first click": Start Heist calls a nil value
- `client/main.lua:18-20`: the ox_target option's `onSelect` calls `startHeist(i)`.
- `client/main.lua:26-28`: the leaderboard option calls `openLeaderboard()`.
- `client/main.lua:36` and `client/main.lua:116`: both are declared later, as `local function`.
  A Lua local is only in scope after its declaration (Lua 5.4 manual §3.5), so lines 19 and 27 read the globals
  `startHeist` / `openLeaderboard`. Nothing defines those globals.
- The same structure, reproduced in Lua 5.4, gives:
  `attempt to call a nil value (global 'startHeist')`.
- Result: "Start Heist" (and "View Leaderboard") throw a script error, and the heist never starts.
  The resource keeps running, so the video says "errors", not "crashes".

### 3. "Infinite money exploit": submitScore pays $500 per call, no heist needed
- `server/main.lua:109-151`: the `rp-heist:server:submitScore` callback checks the player, the
  location index and the score range only. It never checks that a heist was started, or that it was
  started by this player, and it has no cooldown or once-only check.
- `server/main.lua:102-104`: cooldowns are set by `startHeist`, but `submitScore` never reads them.
- `server/main.lua:129-135`: any score from 0 to 40 is below 100, so it pays `Config.FailureReward`.
- `config.lua:25-29`: `FailureReward = { money = 500, moneyType = 'cash' }`.
- Result: a modified client calling the callback in a loop gets $500 cash per call.

## RPForge AI: claims (all hold)

- **4 stages, a mini-game each**
  - `config.lua:53`: `StageLabels = Lockpick, Thermite Weld, Cash Grab, Drop-Off`.
  - `server/main.lua:241-262`: `beginAction` opens lockpick, weld, grab (wire cut) and handoff (keypad).
  - `client/main.lua:12-31`: the same four map to the mini-game modes `lockpick`, `weld`, `wirecut`, `keypad`.
- **Server-verified mini-games** (each result is checked on the server against a challenge the server made)
  - Lockpick, `server/main.lua:95-119`: the pins are generated on the server, and `checkLockpick`
    re-computes every pin angle from the reported timings. Used at `server/main.lua:444`.
  - Weld, `server/main.lua:127-154`: `checkWeld`, used at `server/main.lua:491`.
  - Wire cut, `server/main.lua:156-185`: the answer never leaves the server. Compared at `server/main.lua:541`.
  - Keypad, `server/main.lua:414`: the code is made on the server. Compared at `server/main.lua:588`.
- **No client-trusted money**: `heist:server:handOff` (`server/main.lua:600-660`) takes only an action id from the client.
  - The id must match the server's own pending, won keypad action (`server/main.lua:604-605`).
  - Bags owed come from the server's own count (`server/main.lua:614`).
  - Each bag is removed one by one and counted (`server/main.lua:618-624`).
  - The pay is `bags × Config.PayPerBag` (`server/main.lua:637-638`).
  - The cash bag itself is granted only after a won wire cut, within the server's per-player cap and a distance check (`server/main.lua:550-577`).
- **Auto-validated before delivery**: the resource's `README.md:68-85` holds RP Forge's verification
  report: static validation, Lua 5.4 compile + lint, security rules, NUI wiring and manifest checks.
  - Not all of it passed: the security stage reports one **high** finding, at `server/main.lua:640`
    (`client-trusted-value`).
  - On reading the code, that finding is a false positive. The amount is computed from server
    state, as above, and the only client value is the action id. The video says "auto-validated",
    never "passed every check".
- **Starts without errors**: every `.lua` compiles, and no function is used before its local declaration.
- **Can it be won**: each stage leads to the next (`server/main.lua:453`, `500`, `313`), and the handoff pays out.
  - The browser mini-games use the same formulas the server checks: lockpick angle
    `html/script.js:349-352` vs `server/main.lua:90-93`, weld position `html/script.js:449-452` vs `server/main.lua:121-125`.
- **Mini-games 1 vs 4**: the competitor's only mini-game is the key sequence (`html/script.js:29-149`).
