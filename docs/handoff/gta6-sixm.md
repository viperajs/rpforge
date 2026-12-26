# GTA VI (SixM) as a separate platform: spec for Claude Code (2026-12-25)

Repo: viperajs/rpforge, `main` at fad9b2d. SixM = github.com/PlaySixM (sixm.win), version 0.2.47.
Other projects use the same name; this is the only one meant here.

**Status 2026-12-25:** step 1 is merged (PR #102). Step 2 is on `feature/gta6-backend` (PR #104). Step 3 is on
`feature/gta6-switch`, on top of it; `/models/tiers` now reads the login and names the games only for an account that has
both. The live check of step 2 (`backend/tests/manual_verify_sixm.py`) has not been run yet.

**2026-12-26:** the owner's first real build (a HUD, on Pro) passed our checks, but 5 of the 9 tests it wrote fail in
SixM's offline kit and its money did not stay current. `fix/gta6-tests-and-hud` corrects the prompts, reports those
two test mistakes and says in the README that `test.lua` was not run. The second build (on the new prompts) had the timer,
the restart and the tests right, but sent everything through `msix.ui.send`, which refuses a resource's own event names:
now blocked by `ui-send-own-event`, and the index and both prompts say which function a page gets its data from.
The third build (a coffee stand, on RPForge 2.0) refused with codes such as `"too-far"`, on which `msix.ui.error` raises: 3 of its
9 tests fail in the kit, now blocked by `ui-error-code`. It also said that SixM can not open a page from a prompt: both
prompts now say how (`online.page.open`), and that a text never names a hotkey.
The build prompt also has the exact form of SixM's map events (waypoint, objective line, map icons and their kinds), which it
had only named; `ui-send-unknown-field` (medium) reports a field those forms do not have.

## 1. The rule

One build = one platform. The user picks the game, `backend/platforms.py` resolves it, and the
model gets that platform's files only. The model never decides and never sees both.

| | GTA V (`gta5-fivem`, default) | GTA VI (`gta6-sixm`, off) |
|---|---|---|
| Frameworks | QBCore, ESX, Qbox, Standalone | none: the framework value is `SixM` |
| Manifest | `fxmanifest.lua` | `resource.toml` |
| Code | client + server Lua, natives, SQL | server Lua only, `msix.*` |
| UI | NUI, `SendNUIMessage` | `ui/<name>/` page, `api.json`, no inline scripts |
| Prompt | `script_prompt.py`, `ai/prompts/*` (unchanged) | `platforms.system_blocks()` |
| Checks | `script_validator`, `verify_pipeline` (unchanged) | `sixm_check.check()` + `lua_lint` |

## 2. What the pack adds (step 1, nothing existing is changed)

| File | What it does |
|---|---|
| `ai/platforms/platforms.json` | The list of platforms and what each one reads |
| `ai/platforms/README.md`, `ai/platforms/gta6-sixm/CLAUDE.md` | The rules for people and for Claude Code |
| `ai/platforms/gta6-sixm/system.md` | The build prompt |
| `ai/platforms/gta6-sixm/api_index.md` | All 233 `msix.*` functions, one line each (generated) |
| `ai/platforms/gta6-sixm/source/` | SixM's API catalogue, unchanged, with its licence and commit |
| `backend/platforms.py` | Picks the platform, stops a mismatch, builds the two prompt blocks |
| `backend/sixm_check.py` | Checks a generated resource against the catalogue |
| `backend/tools/sync_sixm.py` | Pulls a new SixM version and prints what was added and removed |
| `backend/tests/test_platforms.py`, `test_sixm_check.py`, `fixtures/sixm/answer.txt` | Tests |

Checked on 2026-12-25: 24 new tests pass; the checker has 0 critical and 0 high findings on
SixM's 37 official resources; the sample answer goes through `parse_script_output` unchanged and
passes its 6 tests in SixM's offline test kit. **Not checked:** no live model call was made with
the new prompt, and nothing was run in the game.

## 3. Step 2: backend, admins only

- `ChatSendRequest.platform` (max 20, default ""), `Conversation.platform` (default `gta5-fivem`,
  with a migration like the others in `models.py`). The platform of a chat never changes.
- `chat_send`: `platforms.resolve(req.platform, text, files, stored=...)` before the size gate, the
  quote and the hold. `PlatformMismatch` is a 409 `platform_mismatch`. A GTA VI request by an
  account that is not admin is refused the same way as an unknown platform.
- For `gta6-sixm`: skip `preprocess_description`, framework detection, `_IMPORTANT_DEPS`, the UI kit
  and design module, and the FiveM planner rules. `bg_translate.to_english` stays.
- A ContextVar beside `_generation_framework` holds the platform; `_load_system_prompt` returns
  `platforms.system_blocks()` as text blocks, each with `cache_control`.
- `_complete_validated`: for `gta6-sixm` the report is `lua_lint` + `sixm_check.check`; blocking
  findings use the same single retry and the same never-charge rule. No FXServer boot, no
  `security_scan`, no `find_missing_manifest_files`.
- README: a SixM variant (grants, player commands, `resource ensure`), never the FiveM text.
- Plan step: its own short planner prompt from the same folder. If it is not ready, GTA VI
  builds run with Plan off.
- Refused for GTA VI for now, before any hold: convert, fix, Design mode, Deploy, screenshots,
  build in parts.
- `generations.input_params` gets `platform`; `/admin/costs` shows GTA VI on its own row.

## 4. Step 3: the switch on the page, admins only

- A `GTA V | GTA VI` choice above the framework chips; GTA VI hides the framework chips, Convert,
  Fix, Deploy and Design mode. Its state is saved with the chat.
- It is shown only when `/models/tiers` says the platform is on for this account.
- `tools/check_claims.py` keeps refusing GTA 6 copy everywhere except this one component.
- Wording: "for SixM", "works with SixM". No SixM logo, no claim that Rockstar, Take-Two or SixM
  made or approved it.

## 5. Step 4: open it to customers. The owner's decision, not a task

Do not do this step from a goal. Facts to decide on, as of 2026-12-25:

- SixM needs an unofficial PC port of GTA VI. Its launcher lists LarpCity and VODKA as hosts.
  Take-Two had VODKA and eight more repositories removed on 2026-12-22, at least four of them multiplayer
  projects (VIMP, FasterMP, ReVIved-MP, ViceM), and VODKA was discontinued on 2026-12-24.
  The notice points at FasterMP's guide for porting FiveM resources. SixM is not named in it.
- Rockstar's Mod Guidelines (2026-09-10) limit multiplayer modding, and paid work on it, to its
  licensed Creator Platform. RP Forge earns its money on FiveM, which Rockstar owns.
- So no FiveM to SixM converter, no GTA 6 ads and no paid GTA VI builds before a lawyer has
  looked at it or Rockstar has an official platform. The structure stays useful either way: an
  official one becomes a third folder.

## 6. Goals to paste

### Step 1
```
/goal Add the GTA VI platform pack to the repo, wired to nothing. Branch feature/gta6-platform-pack from main. The files are already unpacked in the working tree: ai/platforms/, backend/platforms.py, backend/sixm_check.py, backend/tools/sync_sixm.py, backend/tests/test_platforms.py, backend/tests/test_sixm_check.py, backend/tests/fixtures/sixm/, docs/handoff/gta6-sixm.md. Read docs/handoff/gta6-sixm.md and ai/platforms/README.md first. Do not change any existing prompt, route or page. In the root CLAUDE.md add one short bullet under Architecture: platforms live in ai/platforms, backend/platforms.py picks one per build, GTA VI files are never mixed with the FiveM prompts, and the flag RPFORGE_GTA6 is off. Add RPFORGE_GTA6= to backend/.env.example with one line of explanation. Add both test files to the suite list in CLAUDE.md. Done when: both new suites pass, every existing backend suite still passes, git diff shows no change to existing files other than CLAUDE.md and backend/.env.example, and a PR to main is open.
```

### Step 2
```
/goal Build GTA VI (SixM) resources in the chat for admin accounts only, behind RPFORGE_GTA6=1. Follow section 3 of docs/handoff/gta6-sixm.md exactly. Branch feature/gta6-backend from main, after the pack PR is merged. Read backend/platforms.py, backend/sixm_check.py, ai/platforms/gta6-sixm/system.md, then chat_send, _chat_build, _load_system_prompt and _complete_validated. Hard rules: with the flag off or for a non-admin nothing changes, and the GTA V prompt blocks stay byte-identical (add a test that compares them with main's); one model call gets files of one platform only (add a test that captures the request of a GTA VI build and finds no FiveM prompt text, and the reverse); a mismatch, a non-admin or an unsupported action is refused before any hold; the never-charge-a-failure rule and the single correction retry stay as they are. Test with a faked client that answers backend/tests/fixtures/sixm/answer.txt: delivered and charged once; the same answer with a FiveM call in main.lua twice: refunded. Then add backend/tests/manual_verify_sixm.py (live API, --max-usd 1 hard stop, skipped by the loop): coffee stand, taxi job, garage; print each finding, the retry, tokens and cost. Do not run it without asking me. Done when all suites pass and a PR is open that lists what is refused for GTA VI.
```

### Step 3
```
/goal Add the game switch to the ScriptForge composer for admins, as section 4 of docs/handoff/gta6-sixm.md says. Branch feature/gta6-switch from main, after the backend PR is merged. GTA V stays the default and looks as it does today for everyone else: no new element, no new request field sent. When GTA VI is on for the account, show "GTA V | GTA VI" above the framework chips; GTA VI hides the framework chips, Convert, Fix, Deploy and Design mode, and sends platform "gta6-sixm" with framework left out. A 409 platform_mismatch shows its message with a button that switches the game. A reopened chat shows its own game and cannot change it. No SixM logo, no GTA 6 text on any public page, and tools/check_claims.py still fails on GTA 6 copy anywhere except this component. Tests in frontend-react/tests for the switch, the hidden controls and the mismatch notice. Done when npm test, npm run build and tools/check_claims.py pass and a PR is open with a screenshot of both states on desktop and phone.
```
