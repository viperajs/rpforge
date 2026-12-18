# Design variety — spec for Claude Code (2026-12-11, v2)

Repo: viperajs/rpforge, `main` at e44b04e. This file belongs in the repo at
`docs/handoff/design-variety.md`. The `/goal` to paste is at the end.

v2 (same day): more layout variants and themes, a speedometer choice, and a quality bar
(section 5) so the new looks are better, not only different.

## 1. Problem and cause

Users say every generated UI looks the same (Viper, 11.12). The cause is in the repo:

- Since 2026-12-03 every new UI is built on the UI kit: one `html/kit.css`, 6 themes, 3 bases
  (hud / panel / app), each base with one main markup skeleton.
- `ai/prompt_builder_spec.py` `LOOK_RULES` says a menu is "the kit's panel … never arrange them
  another way (no sidebar of categories, no sliding drawer)", a tablet is always "a sidebar of
  pages", and "HUDs, speedometers and status bars default to NEON ESPORTS".
- `ai/prompts/nui_kit.md` tells the build to "use each base's main markup" and to use a variant
  "only when the plan or the user asks for it in those words".
- Shape (radius, skew, badge shape, caps) is part of the theme, so two builds on one theme share
  colours and shapes and arrangement.

So a shop, a garage and a bank are the same panel in one of 6 colours, and nearly every HUD is
the same neon HUD. The kit stays: it was added because free-form CSS came out small, flat and
badly placed, and kit builds are cheaper and pass the checks without a retry. The fix is more
choice inside the kit and a planner that uses it.

## 2. Read first

- `CLAUDE.md`: the bullets **UI kit**, **NUI design module**, Design mode (`/ui/edit`,
  `/ui/redesign`), ScriptForge chat (the Plan step), and the test list.
- `backend/ui_kit.py` (`VERSION`, `kit_css`, `samples`, `bases_for`, `bases_in`, `plan_for_build`,
  `build_prompt`, `attach`, `DESIGN_NOTE`).
- `ai/ui_kit/`: `themes.json`, `core.css`, `hud.css`, `panel.css`, `app.css`, `hud.md`,
  `panel.md`, `app.md`, `icons.json`.
- `ai/prompts/nui_kit.md`, `ai/prompt_builder_spec.py` (`LOOK_RULES`, `nui_directions`,
  `look_rules`), `ai/prompts/scriptforge_ui_restyle.md`.
- `backend/ai_generator.py`: `kit_use`, `_build_user_prompt`, `stream_ui_redesign`,
  `stream_ui_restyle`, `build_ui_redesign_message`, `build_ui_restyle_message`.
- `backend/main.py`: `ui_redesign`, `UiRedesignRequest`, `_ui_stream`; `backend/model_tiers.py`:
  `UI_REDESIGN_CREDITS`, `ui_redesign_job`, the `UI_REDESIGN_*` / `UI_RESTYLE_*` caps;
  `backend/ui_versions.py`.
- `backend/tools/render_ui_kit_gallery.py` (it is under `backend/tools/`, not `tools/`).
- Tests: `backend/tests/test_ui_kit.py`, `test_prompt_builder_spec.py`,
  `test_prompt_builder_cloud.py`, `test_ui_preview.py`, `test_focused_prompt.py`;
  `frontend-react/tests/designMode.test.mjs`, `plan.test.mjs`.
- Frontend: `src/components/chat/DesignMode.tsx`, `src/lib/designMode.ts`, `src/lib/plan.ts`.

Numbers measured on `main` (use them as the "before" column):

| What | Today | Test limit today |
|---|---|---|
| `kit.css` | 63,782 bytes | < 72,000 |
| Build prompt, hud | 11,353 bytes | < 12,500 |
| Build prompt, panel | 14,982 bytes | < 16,500 |
| Build prompt, hud + panel | 20,022 bytes | < 23,000 |
| Build prompt, panel + app | 19,994 bytes | < 22,000 |
| Build prompt, all three | 25,034 bytes | < 28,500 |
| Live Standard build 03.12, HUD / shop / garage | $0.063 / $0.106 / $0.173 | — |
| Plan length 03.12, HUD / shop / garage | 406 / 585 / 580 words | — |

## 3. Rules that hold for everything below

1. **The kit's invariants stay.** One file, `html/kit.css`, the same in every new resource. No
   model reads or writes it (`ui_kit.without` / `is_kit`, `fix_input.is_ui_kit`, `lib/fix.ts`
   `isUiKit` are not changed). CSS only. Nothing Chromium 103 cannot parse (the existing test
   decides). Fonts only through the one `@import` that opens the file.
2. **Old pages do not change.** `ui_kit.VERSION` goes 1 → 2. A page with no `data-layout` and no
   `data-accent` must render under kit v2 exactly as under v1: variant and accent rules match
   only when the attribute is there. A resource built on v1 keeps its own copy on an update, as
   today (`KitUse.existing`).
3. **One catalog.** Themes, variants and accents are listed in `ai/ui_kit/themes.json`. The
   planner's catalog, the build prompt's maps, the gallery, the tests and the page read that
   file. No name is typed twice in code.
4. **No invention.** A plan names only what the catalog has: no hex codes, pixel or rem values,
   font names, radii, glows or timings the user did not give.
5. **The user's words win.** A style, colour or layout the user asked for is used, even when it
   repeats an earlier build.
6. **Cost does not go up.** Build prompt sizes stay within today's test limits. No new model
   call anywhere in plan or build. The live runs in section 9 must not cost more than 03.12.

## 4. Layout variants (the main fix)

A variant is chosen with `data-layout="<key>"` on the root element of that base's skeleton, not
on `<html>`: one page can hold a HUD and a menu, each with its own variant.

Minimum set (names are suggestions; keep keys short and lowercase):

| Base | Variants | Notes |
|---|---|---|
| panel | `grid` centred card grid (today's, the default) · `catalog` categories down the left, cards on the right · `list-detail` list on the left, selected record on the right · `drawer` full-height side drawer · `sheet` bottom sheet with a card carousel · `showcase` two columns with one big preview · `compact` a small context menu docked to one side · `dashboard` stat tiles on top, lists under them (boss menu, bank, society) · `dialog` one small centred form or confirmation | at least 8 |
| hud | `badges` hexagon status badges (today's, the default) · `bars` status bars · `rings` circular gauges · `pills` icon pills with a number · `strip` one bar along the bottom edge · `arc` values on an arc beside the minimap · `minimal` icons and numbers only, no containers | at least 6 |
| hud speedometer | `dial` round (today's) · `sweep` half-circle · `linear` bar · `digital` big number with gear and unit | 4, chosen with `data-speedo` on the speedometer; each HUD variant has a default one |
| app | `sidebar` (today's, the default) · `tabs` top tabs · `dock` icon dock · `window` a laptop window with a title bar · `mdt` dense three-pane records screen | at least 5 |

For each variant:

- **Markup.** A documented skeleton in `ai/ui_kit/<base>.md`, with sample values, like today's.
  Parts keep the same class names in every variant of a base (`.panel-head`, `.tabs`, `.item`,
  `.row`, `.aside`, `.panel-foot`, `.stat`, `.speedo` …), so `script.js` is written the same
  way whatever the variant. A variant may reorder or wrap parts and add a few parts of its own.
- **Rules.** In `<base>.css` under `[data-layout="<key>"]`. The existing modifiers
  (`.screen--right`, `.screen--left`, `.panel--xl`, `.panel--tall`, `.grid`, `.list`, `.split`)
  keep working.
- **Shape language, not only arrangement.** Each variant also sets density, card style (filled /
  outlined / flat), header style, and how strongly the theme's radius and skew apply. Do it with
  variant-level custom properties that scale or switch the theme's tokens. A variant never sets
  a colour token, so every theme × variant still reads as that theme.
- **Its own entrance.** Each menu and app variant opens and closes its own way (a card fades and
  scales, a drawer slides from its side, a sheet rises, a dialog drops in), from the motion
  tokens of section 5.
- **Catalog entry.** In `themes.json` under its base: `key`, `name` (what the plan writes),
  `look` (at most 8 words, for the user), `suits` (what kinds of resource it fits).
- **Places still work.** A HUD variant keeps the zones `tl tc tr ml mr bl bc br` (`bl` beside
  the minimap). A menu variant that has a fixed side (drawer, sheet) says in its doc which
  `Layout:` places it accepts.

Build prompt (`ui_kit.build_prompt`, `ai/prompts/nui_kit.md`):

- Send **only the skeleton of the chosen variant** for each base, plus the shared parts list.
  Five panel skeletons in one prompt would break the size limits and raise every build's cost.
- Add a variant map beside the theme map: the plan's `Variant:` name → `data-layout` key. With
  no Variant line (old plans, Plan off) the server names the variant in the build's user prompt
  (section 6); the model never picks blind.
- Replace the paragraph "Use each base's main markup … a variant only when the plan or the user
  asks for it in those words".
- The prompt is cached per set of bases today; it becomes per bases + variants. That is fine.

## 5. More looks, and better ones

**Themes.** Add at least 10 to `themes.json` and `core.css` (16 or more in total). Suggested,
each for a kind of server the six do not cover:

| Theme | Look | Suits |
|---|---|---|
| PAPER | light, editorial: ink on off-white, thin rules | city hall, licences, newspapers, real estate |
| FROST | frosted glass made without `backdrop-filter` (FiveM cannot blur the game): translucent layers, soft borders, a top highlight | phones, banks, modern shops |
| TERMINAL | CRT green or amber on black, scanlines, monospace | hacking, heists, old computers |
| DEPARTMENT | police blue and white, stripes and badge shapes | police, sheriff, dispatch |
| MEDIC | clean white and red, rounded, calm | EMS, hospital, pharmacy |
| GRAFFITI | street: marker headings, tape and spray edges | gangs, street shops, drugs |
| PASTEL | soft candy colours, big radii | clothing, barbers, cafes |
| CARBON | motorsport: carbon weave, a red line, condensed italic numbers | tuners, dealers, racing |
| BRUTAL | thick borders, hard offset shadows, yellow and black | pawn shops, black markets |
| RUSTIC | wood, leather and brass tones, serif headings | ranches, hunting, fishing, bars |
| HOLO | dark with iridescent gradient borders | nightlife, VIP, crypto |
| ARCADE | pixel type, chunky frames | arcades, minigames, events |

Each theme:

- Has the complete token set, with the same names as `[data-theme="neon"]` (colours, `--c-*`
  value colours, `--r`, `--r-lg`, `--skew`, `--glow`, `--tab`, `--caps`, `--track-em`, weights,
  the three font tokens, `--shape`, `--shadow`).
- Has **one signature no other theme has** (scanlines, a carbon weave, a taped edge, an offset
  shadow, a gradient border), drawn in CSS only — gradients, masks, clip-path, borders — in a
  small block of its own under `[data-theme="<key>"]` (aim under 700 bytes). No image files.
- Differs in shape, not only colour: no two themes share the same `--r`, `--r-lg`, `--skew`,
  `--caps`, `--shape` and heading font together. Two themes are told apart in a grey thumbnail.
- Fonts: the eight families the `@import` already loads (Barlow Condensed, Chakra Petch, Cinzel,
  IBM Plex Mono, Manrope, Montserrat, Orbitron, Rajdhani) first. At most four new families
  (a marker face, a pixel face …), added to that same `@import`, each with the `Bahnschrift` /
  `Segoe UI` fallback. At most two families a theme.
- Is readable over the game, day and night: `--text` on `--solid` and `--on-accent` on
  `--accent` at a contrast of at least 4.5:1. A light theme's panels are opaque enough that a
  bright sky behind them does not wash out the text.
- Has `name`, `look` (at most 12 words) and `suits` in the catalog, like the six there now.

**Accents.** `data-accent="<key>"` on `<html>`, about 10 keys (for example blue, cyan, teal,
green, lime, amber, orange, red, pink, violet). An accent sets only `--accent`, `--accent-hi`
and `--on-accent`. Each theme lists the accents it allows in `themes.json` (LUXURY stays gold;
TACTICAL keeps amber and a few others). The same 4.5:1 rule holds for every allowed pair. A
colour the user asked for goes on the `Custom:` line as today and then no `data-accent` is set.

**Quality bar.** More looks are worth nothing if they look cheap. Every theme × variant must
read as finished work, at the level of the UI packs server owners pay for. Copy no existing
product's design, name or assets. What "finished" means here:

1. **Depth.** Three surface levels (panel, raised part, overlay) per theme, each with its own
   fill, border and shadow; a top highlight or inner line where the theme calls for it. No flat
   single-colour boxes.
2. **Type.** One scale for every base (display, title, label, body, number) from tokens;
   tabular numbers for money, speed and timers; letter spacing set per theme, never default.
3. **Rhythm.** Spacing on a 0.25rem grid; the same padding for the same kind of part in every
   variant.
4. **Every state is drawn.** Hover, pressed, keyboard focus, selected, disabled, loading (a
   skeleton), empty (an icon and one line) and error, as `is-*` classes shown in each skeleton.
   Generated menus look unfinished mostly because these are missing.
5. **Motion.** Durations and easing as tokens. Open and close per variant, a short stagger on
   lists (an index variable, CSS only), value changes on meters, toasts in and out, a button
   press. `prefers-reduced-motion` turns it all off.
6. **Icons.** Add the icons the new skeletons need and at least 20 more for common shops,
   garages, banks and jobs (`icons.json`); one icon container style per theme.
7. **Real sample content** in every skeleton: plausible names, prices and counts, a long name
   that must truncate, a sold-out item, an empty list.
8. **Any screen.** Nothing overflows, overlaps or covers the minimap at 1280×720, 1920×1080,
   2560×1080 and 3440×1440.
9. **Look at it.** After the kit is built, render the contact sheets and judge every tile
   against points 1–8; fix what fails; do it at least twice. Note in the PR what each pass
   changed. A theme or variant that still looks weak is cut, not shipped: a smaller set of good
   looks beats the minimum counts, and the PR says which were cut and why.

## 6. The planner picks, with variety

**The Look block** (`LOOK_RULES`) becomes five dashed lines: `Base:`, `Style:`, `Variant:`,
`Layout:`, `Custom:`.

- `Variant:` — one variant name per base from the catalog, a dash, its look in a few words, the
  other names in parentheses so the user can ask for one (same shape as `Style:`). Two bases →
  two names joined with "and", in the order of the `Base:` line. A HUD with a speedometer may
  name its speedometer style after the HUD variant; without one the variant's default is used.
  The no-repeat rule below counts theme + variant, not the speedometer or the accent.
- `Style:` — as today; the accent, when one is used, is written after the style's name.
- `Layout:` — still what is on screen, where, and when it shows. Remove "never arrange them
  another way (no sidebar of categories, no sliding drawer)" and "a tablet app is a sidebar of
  pages"; the arrangement is now the Variant line's job.
- Remove "HUDs … default to NEON ESPORTS". The planner picks the style and the variant whose
  `suits` fit the resource; mark in the catalog which styles suit a HUD.
- The rule "never describe how a part is drawn (bars, rings, badges)" stays, except for the
  variant names themselves.
- The block's word allowance is 70 words today. Raise it only as far as the fifth line needs,
  and report the plan lengths of the live runs against 406 / 585 / 580 words.

**Everything that reads the block must read five lines and still accept four:**
`ui_kit.bases_for`, `ui_kit.plan_for_build` (cut the Variant line to its name, as the Style line
is cut; words the catalog does not have are the user's and stay), `wants_nui_design`,
`lib/plan.ts`, the plan card. A plan from before this change (no Variant line) builds as today.

**No repeat.**

- Record the look of every delivered kit build on its generation (`input_params` is JSON, so no
  migration): `{base, theme, variant, accent}` read from the delivered page itself, not from the
  plan (suggested: `ui_kit.look_of(files)`).
- "That account's last 3 UI builds" = the 3 newest delivered chat builds of that user that
  shipped a kit page, in any conversation. Design mode jobs, screenshot builds, pre-kit pages,
  failed builds and other accounts do not count.
- "The user said nothing about the look" is decided by code, not by the model: the user's own
  words for this plan (`chat_store.plan_requests`, after `bg_translate`) name no style, variant,
  accent, colour or arrangement, and no screenshot is attached. Bulgarian counts.
- When that holds, the plan's theme + variant pair must not equal any of the last 3. Enforce it
  in code. Preferred: before the planner call, give the planner the recent pairs as one line in
  its user turn (not in the cached system block) and, after the plan, check the pair; a repeat
  that still slips through is corrected in the stored plan's Style / Variant lines by code —
  change the variant first, then the theme, always to one whose `suits` fits, chosen
  deterministically. Never a second model call. Pick the mechanism that fits how the plan is
  streamed and stored; the tests hold the outcome.
- With fewer than 3 earlier builds the rule uses what there is. An update of a delivered
  resource keeps its look unless the change asks for another.
- **Plan off** has no Look block: the server picks theme, variant and accent the same way (fit,
  then no repeat) and names them in the build's user prompt (`_build_user_prompt`).

## 7. "Try another look" in Design mode

One button in Design mode's toolbar, shown only for a page built on the kit.

- It gives the same resource a theme + variant (+ accent) that no version of this generation has
  used. The server picks it: it fits the resource's base, was not used on this generation
  (`generation_versions`, read with `look_of`), and where possible is not one of the account's
  last 3. When every pair has been used, start again from the oldest.
- Same endpoint and money path as "New design": `POST /generations/{id}/ui/redesign` with a flag
  (suggested `another_look: true`; the note stays optional). `UI_REDESIGN_CREDITS` (2 today),
  `expected_credits`, `base_version` compare-and-swap, the hold, the commit point, the one
  cost-guarded correction retry, refunds, `_UI_JOBS`, the 413 past `UI_RESTYLE_MAX_CODE_BYTES`,
  and a `ui_redesign` billing row whose params carry the mode and the look. Do not add a price.
- Up to `UI_REDESIGN_MAX_CODE_BYTES` the page is written out again (`stream_ui_redesign`): the
  message carries `DESIGN_NOTE`, the target look and the target variant's skeleton, inside
  `UI_REDESIGN_SYSTEM_MAX_BYTES`. Above it the restyle path works by edits and its prompt keeps
  the layout, so there the job changes theme and accent only and the result says so.
- A page on kit v1 gets the current kit file with the new version (v2 renders v1 markup
  unchanged, rule 2).
- The contract holds as for any redesign: Lua byte for byte the same, every message and callback
  kept (`nui_contract.contract`, `_contract_problems`).
- Undo, restore and the version list work as today. The version list names the look
  ("Another look: PAPER · LIST + DETAIL").
- Page logic goes in `lib/designMode.ts` with tests; `DesignMode.tsx` only renders it.

Put this in the PR description as a note, and do not build it: a theme or accent change alone is
one attribute and needs no model call. Whether that becomes a cheaper or free action is the
owner's decision.

## 8. Tests

`backend/tests/test_ui_kit.py` (keep every test that is there):

- Every theme has the full token set; every accent sets exactly its three tokens; every theme's
  allowed accents exist; the contrast rule for each theme and each allowed theme × accent.
- No two themes share the same shape tokens and heading font; every theme has its signature
  block; at most two font families a theme.
- Every variant in the catalog has a skeleton in its base's doc and rules under
  `[data-layout="<key>"]`; every class, icon and `data-stat` the docs name has a rule, per
  variant (`DocsTest`). The same for every `data-speedo` style.
- Every skeleton shows the states of section 5 and each `is-*` class it uses has a rule; a
  `prefers-reduced-motion` block switches the kit's animations and transitions off.
- No variant or accent selector matches a root without the attribute (the v1 guarantee).
- Chromium 103: the existing parser test covers the new CSS.
- `Variant:` line parsing: bold or list markup, one base and two, an unknown name → the default,
  a speedometer style named or left out, a four-line plan; `plan_for_build` on the Variant line,
  the user's own words kept.
- `build_prompt`: only the chosen variant's skeleton is in it; sizes within today's five limits
  (table in section 2). If one must rise, say why in the PR.
- No repeat: three recent pairs and a silent user → a pair outside them; a style or layout in
  the user's words → kept though it repeats; Bulgarian; fewer than 3 builds; another account's
  builds, Design mode jobs and screenshot builds not counted; the same input gives the same pick.
- Plan off: the build's user prompt names a look, and not a recent one.
- Kit size: measure it, set the limit just above with the date in the comment, report it. Aim
  under 160 KB (it ships in every resource and every player downloads it).
- The gallery writes every base × variant × theme.

Elsewhere:

- `test_prompt_builder_spec.py` / `test_prompt_builder_cloud.py`: the five-line block, the
  catalog equal to the kit's, the no-invention rules on every type, the recent-looks line in the
  planner's user turn and absent from the system block.
- `test_ui_preview.py`: another look — price, a stale price's 409, busy, compare-and-swap, undo,
  a look not used before, the contract kept, a failure refunded, a pre-kit page refused, the
  theme-only job above the redesign cap, the worst first call still under the cost floor.
- Frontend: `designMode.test.mjs` (when the button shows, its label and price, the request),
  `plan.test.mjs` (five lines and four).
- Run every backend suite (the loop in CLAUDE.md, with a throwaway `JWT_SECRET`), `npm test` and
  `npm run build`.

## 9. Gallery, contact sheets and live runs

**Gallery.** `backend/tools/render_ui_kit_gallery.py <dir>` writes every base × variant × theme
and one accent strip per theme. Add a way to write contact sheets (Playwright's Chromium is
already used by `tests/manual_pay_checkout.py`): one PNG per base, each tile a 1920×1080 page
scaled down and labelled theme · variant, plus one sheet of the states and one of a few looks
at 1280×720, 2560×1080 and 3440×1440. Commit them under `docs/design-variety/`. Also render
today's v1 samples under kit v1 and kit v2 and compare the screenshots; the PR lists any
difference (none is expected). These sheets are what the two review passes of section 5 judge.

**Live runs.** Add `backend/tests/manual_verify_ui_variety.py` in the style of the other
`manual_verify_*.py` scripts: live Anthropic API, a hard stop `--max-usd` (default 3), skipped
by the test loop. Through the real plan → build path on Standard, one test account:

1. A QBCore HUD, a 24/7 shop, an ESX garage — the 03.12 ideas. For each it prints the plan's
   word count, theme / variant / accent, every verification stage, whether the correction retry
   ran, calls, tokens and cost.
2. Pass: every stage passes, no correction retry, cost at most $0.063 (HUD), $0.106 (shop),
   $0.173 (garage). A run over its number is run once more and both are reported; twice over is
   a failure to report, not to hide.
3. The same three ideas a second time on the same account: each gets a theme + variant different
   from its first run.
4. One "Try another look" on the shop: delivered, contract kept, cost printed.

**Screenshots.** Each live build's page in its browser-preview mode at 1920×1080. "Before" is the
same idea built on `main`: reuse the 03.12 files if they are kept, otherwise build once on
`main` and list that cost separately.

## 10. Don't touch

Prices, credits, tiers and every number in `model_tiers.py`; the free Script Checker; the
Handling Tuner; screenshot builds and resources built before the kit (they keep the design
module); the verification pipeline and its rules; the element-edit path of Design mode; the
rules that keep `kit.css` away from every model.

Not in this PR: new bases (a phone, full-screen screens such as a death or loading screen, a
scoreboard, minigames). They are a feature of their own.

## 11. Deliver

- Branch `feature/design-variety` from `main`. One PR, compare `main...feature/design-variety`.
  Do not merge.
- `CLAUDE.md` updated in its own style: the UI kit bullet, the Design mode bullet, the test list.
- PR description: the contact sheets; what each of the two review passes changed and which
  looks were cut; the three live builds before / after side by side; the second-run looks; kit
  size and the five build-prompt sizes before / after; the planner prompt size before / after;
  cost of every live call; the decisions you made where this spec left a choice; the
  free-theme-change note; anything not done.

Stop and ask, rather than guess, when: a v1 page would render differently under v2; a price, cap
or tier number would have to change; a build prompt cannot stay inside its limit; a live run
fails twice.

---

## The /goal to paste (under 4,000 characters)

```
/goal Design variety: generated UIs stop looking alike, without leaving the UI kit

Spec: docs/handoff/design-variety.md. Read all of it first and follow it; where it says more than this goal, the spec decides. If the file is not in the repo, it is the message sent just before this goal: save it at that path as the first commit. If you have neither, stop and ask.

Why: since the UI kit (2026-12-03) every new UI is one of 6 themes on one fixed skeleton per base; a shop, a garage and a bank are the same panel in another colour. Keep the kit; add variety and polish inside it.

Build (names, limits and tests are in the spec):
1. Layout variants: data-layout on each base's root. Panel at least 8, HUD at least 6 plus 4 speedometer styles (data-speedo), app at least 5. Each changes arrangement and shape language, never colours. No data-layout = today's look exactly (kit VERSION 2; old pages unchanged).
2. Looks: at least 10 new themes (16+ in all), each with the full token set, its own shape and one CSS-only signature, and data-accent (about 10 accents, allowed per theme). CSS only, Chromium 103, fonts from the one @import.
3. Quality bar (spec section 5): depth, type scale, spacing rhythm, every state drawn (hover, pressed, focus, selected, disabled, loading, empty, error), motion with reduced-motion off, more icons, real sample content, no overflow from 1280x720 to 3440x1440. Review the contact sheets against it at least twice; cut a look that stays weak rather than ship it.
4. One catalog: themes, variants, speedometers and accents live in ai/ui_kit/themes.json; planner, build prompt, gallery, tests and the page read it.
5. Planner: the Look block gets a fifth line, Variant:. It picks what fits the script. When the user's words ask for no look, the theme+variant must not repeat that account's last 3 delivered UI builds: enforced in code, tested, no extra model call. The user's own words always win. No hex codes, sizes or invented parts. Plan-off builds vary too. Old four-line plans still build.
6. Build prompt: only the chosen variant's skeleton is sent; sizes stay within today's limits in test_ui_kit.BuildPromptTest.
7. Design mode: "Try another look" gives the same resource a theme+variant not used on it before, through POST .../ui/redesign at UI_REDESIGN_CREDITS, with the same hold, commit point, retry, refund, versions and undo.
8. CLAUDE.md updated in its own style (UI kit, Design mode, test list).

Don't touch: prices, credits, tiers, model_tiers numbers, the free Script Checker, Handling Tuner, screenshot builds and pre-kit pages, the verification pipeline, the rules that keep kit.css away from every model. No new bases (phone, full-screen screens) in this PR.

Done when all of these hold:
- backend/tools/render_ui_kit_gallery.py writes every base x variant x theme; contact-sheet PNGs (looks, states, four resolutions) are committed and shown in the PR with what each review pass changed.
- Every backend suite passes (the loop in CLAUDE.md); npm test and npm run build pass; the tests the spec lists exist.
- Kit size (63,782 bytes before) and the build and planner prompt sizes are reported before/after.
- Live Standard runs through the real plan -> build path (a QBCore HUD, a 24/7 shop, an ESX garage) pass every stage with no correction retry and cost at most $0.063 / $0.106 / $0.173; a second run of each on the same account gets a different theme+variant; one live "Try another look" is delivered with its cost printed. Hard stop: $3 for all live calls.
- Branch feature/design-variety from main, one PR, not merged. PR description: contact sheets, looks cut and why, the 3 builds before/after, sizes before/after, cost per live call, your decisions, anything not done.

Stop and ask instead of guessing if a v1 page would render differently, a price or cap would have to change, a build prompt cannot stay inside its limit, or a live run fails twice.
```
