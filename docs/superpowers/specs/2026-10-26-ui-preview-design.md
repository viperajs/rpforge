# UI Preview + click-to-edit → Design mode (2026-10-26)

A generated resource with a NUI page gets an **Open Design mode** button under
its code: a full-screen view (like v0/Lovable) where the page runs in a
sandboxed frame with a FiveM shim, the owner pins elements on it and tells the
AI what to change (or asks for a whole new design). Every edit is a new
**version** of the generation; Undo goes back one and any version can be shown
again, free.

## 0. Design mode (the screen)

`components/chat/DesignMode.tsx`, portalled over the page; the pure half —
the canvas math, the pick, the request — is `lib/designMode.ts`
(`tests/designMode.test.mjs`). It replaced the first version's inline "UI
Preview" tab and its composer chip (`UiPreview.tsx`, `lib/uiSelection.ts`),
and on the owner's ask (2026-10-26) it was made simpler: no Select button and
one element at a time.

- **Entry:** one primary button under the code in every files card with a NUI
  page (chat and Account history).
- **Layout:** the history on the left (340 px, can be hidden), the canvas on
  the right. Toolbar: Undo, **New design · 2 credits** (a popover with an
  optional style line), Close (Esc), and a **…** menu: the versions (picking
  one is `POST …/ui/restore`), "Use the page (clicks go to it)" (S toggles
  it), Reload, Developer tools, and what an edit costs. Footer: "Preview of the
  page only – game logic runs on your server."
- **Canvas:** the frame is 1920 × 1080, scaled with a CSS transform to fit
  (`fitFrame`, aspect kept, centred, recomputed on resize) over a dusk-lit
  "game screen". On load the Lua's open event is sent (`onLoadMessages`); with
  none, or when the page still shows nothing (`check` → `visibility`), the
  frame is told to `reveal` its hidden top-level containers and a hint says so.
- **Picking:** clicking the page always picks (unless an edit runs or the
  owner chose to use the page). The frame posts the hovered element's rect and
  tag (`hover`) — the parent draws a 2 px blue outline and a `<tag>` label; a
  click posts `picked` with its rect, and the parent places a pin and an input
  beside it (rect × scale + the frame's offset, `pinPoint` / `inputBox`). The
  frame keeps posting its rect (`track` → `rects`). Clicking another element
  moves the pin there with the words written so far. Enter sends it: one
  element edit (`editRequest`), one credit.
- **Result:** the pin spins while it runs; then the page reloads, the element
  flashes blue for 2 s, and the history shows "Changed: …" with View diff
  (red/green) and Undo. A failure shows "Couldn't apply, not charged" and Retry
  (the pin stays).
- **Developer tools** (closed by default, in the … menu): Send event and the
  NUI callbacks log.
- Not inside Design mode: the "Did this script work?" rating and the bug-report
  line (they stay on the files card). Below 768 px it is a preview only, with
  "Use a desktop for editing".
- The API still takes up to 5 pins in one edit (section 3); the screen sends one.

## 1. The preview frame

### Why not `srcdoc`

The site's Content-Security-Policy (`csp.ts`, a `<meta>` on every built page)
runs scripts only by hash. An `about:srcdoc` frame **inherits its parent's
policy** (so do `data:` and `blob:` documents), so every inline script of a
NUI page in a `srcdoc` frame is blocked in production — the preview would only
ever work on the dev server. Loosening the site's own policy for it is not an
option.

### What we do instead

`public/nui-preview.html` — a static shell with its **own** strict policy (a
`<meta>` in the file, and the same as a header in `vercel.json`):

```
default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline';
img-src data: blob:; font-src data:; media-src data: blob:; connect-src 'none';
frame-src 'none'; worker-src 'none'; form-action 'none'; base-uri 'none'; object-src 'none'
```

The page embeds it as `<iframe sandbox="allow-scripts" src="/nui-preview.html">`
— **never `allow-same-origin`**: the frame's origin is opaque, so it can't read
the site's localStorage (the login token), cookies or anything else of the
site's. The shell waits for one `render` message from its parent
(`event.source === window.parent`) and `document.write`s the assembled page into
itself — the same Document, so its policy stays. No request ever leaves the
frame: `connect-src 'none'`, and images/fonts only as `data:`/`blob:`.

The site's own policy gets `frame-src 'self'` (the shell); `vercel.json` sends
the shell `frame-ancestors 'self'` / `X-Frame-Options: SAMEORIGIN` instead of
the site-wide `DENY`.

### Assembling the page (browser, `lib/nuiPreview.ts`, pure)

- The page is fxmanifest's `ui_page`, else the only/first `.html` file.
- Local `<link rel=stylesheet>` and `<script src>` are inlined from the
  generation's files (paths resolved against the page; `nui://<res>/…` and
  `https://cfx-nui-<res>/…` too). `</script` inside inlined code is escaped.
- External scripts/stylesheets (CDNs, Google Fonts) are removed and listed in a
  notice ("not loaded in the preview"); the policy would block them anyway.
- Two scripts go first in `<head>`: the **shim** and the **picker**.

### The shim (runs before any page script)

- `GetParentResourceName()` returns the resource's folder name (the same name
  the README's `ensure` line uses).
- `fetch('https://<resource>/<cb>', …)` (also `cfx-nui-<resource>`, and
  `XMLHttpRequest`, which `$.post` uses) never touches the network: the call is
  posted to the parent (`{rpforge:'callback', name, body}`, body cut at 2 KB)
  and answers `{"ok":true}`. Any other request is rejected.
- Events from the parent (`{rpforge:'event', payload}`) are re-dispatched on
  `window` as a `message` event whose `data` is the payload — what
  `SendNUIMessage` does in the game. The parent's own message never reaches the
  page's listeners (`stopImmediatePropagation` from the first listener).
- Uncaught page errors are posted to the parent (shown in the log).

### Events (backend, `nui_preview.events`)

`GET /generations/{id}/ui` parses the client Lua with `lua_ast`: every
`SendNUIMessage({...})` table literal gives one event — its dispatch key/value
(`type`/`action`/…, the keys `nui_contract` uses), the literal fields, and
`Config.X` fields resolved from the config's literal tables. Fields the Lua
fills at run time get a sample value from their name and how the page reads
them (`data.items.forEach` → `[]`). The first event that opens the UI
(`open`/`show`/…, or `show = true`) is sent automatically on load. Each event is
a button; its payload can be edited before sending.

The panel is labelled **"UI Preview – game logic (Lua) does not run here"**.
It is free.

## 2. Picking an element

"Select element" posts `{rpforge:'picker', on}` to the frame. The picker
outlines the hovered element and, on click (the page's own handler doesn't
run), posts `{rpforge:'picked', element:{selector, tag, id, classes, text,
html, file}}`: a unique CSS selector, the trimmed text (≤ 200 chars), the
`outerHTML` cut at 2 KB, and `file` — the page's file when the element was in
the HTML as loaded, `null` when a script created it.

The parent accepts a message only when `event.source === iframe.contentWindow`,
checks every field's type and size (`readPreviewMessage`), and shows all of it
as text — never as HTML. In the chat, the composer shows a chip
`Selected: div.card – 'Buy'` with a remove button; the send button becomes
"Edit element · Free (2 left)" / "· 1 credit". Outside the chat (Account
history) the panel has its own instruction box.

## 3. Element edit — `POST /generations/{id}/ui/edit` (SSE)

Body: `element` + `instruction` (3–2000 chars), or Design mode's `pins`
(1–5 `{element, instruction}`; a pin's words may be empty when `instruction`
— for all of them — has 3+; at most 4000 characters of instructions in all),
`base_version`, `expected_credits`. Every pin goes in one call: the request
names each element with its own words (`build_ui_edit_message`), and the
version stores the selectors as one selector list.

1. Owner's generation with an HTML file (not a Fix result), at `base_version`
   (else 409 `version_changed`), no other UI job on it (409 `busy`).
2. Price: a free edit when `generations.ui_free_edits_used < 2` — taken by one
   conditional UPDATE, so two tabs can't both take the second — else a
   1-credit hold (`_reserve_credits`, Standard: the trial may pay).
   `expected_credits` must match (409 `price_changed`).
3. **Only the relevant files** go to the model: the page(s), the stylesheets
   that name the elements' ids/classes/tags and the scripts that name their
   ids/classes (`nui_preview.relevant_files`, ≤ 60 KB, else refused before any
   hold).
4. The model (Standard, Sonnet 5.5, `ai/prompts/scriptforge_ui_edit.md`)
   answers WHAT I CHANGED + SEARCH/REPLACE blocks only — `fix_edits` parses and
   applies them (whole lines, exactly one match, never a new file).
5. Checks on the result: every block applied, something changed, validator
   errors the edit introduced in the changed files, `verify_pipeline` on the
   whole resource (`boot=False`): Lua that doesn't compile, new critical/high
   findings in the changed files (the NUI wiring rules among them).
6. Any of those → **one** correction retry (cost-guarded like a fix's). Still
   failing → not delivered: the hold is refunded / the free edit given back.
7. Delivered → a new `generation_versions` row (the whole file set after the
   edit), `generations.ui_version` moved by compare-and-swap from
   `base_version` (a lost race fails uncharged), and a `ui_edit` generation row
   that is the billing record (model, token usage, credits).

The stream is a normal paid stream (`_sse_response`): its commit point is the
end of the first model call. Leaving before it cancels uncharged; after it the
edit finishes on the server and shows up as the newest version.

The page re-renders the preview, outlines the edited element for 2 s
(its old selector) and shows the diff (red/green, `DiffView`).

## 4. New design — `POST /generations/{id}/ui/redesign` (SSE)

1 credit, Standard. The model gets the NUI files (≤ 40 KB), the client Lua's
NUI lines (every `SendNUIMessage` / `RegisterNUICallback` / `SetNuiFocus`, with
context), the contract summary (what the Lua sends, which callbacks exist,
which the page posts) and the NUI design module (`nui_design.md`), and answers
with **every NUI file, under the same names** — no Lua, no manifest, no new or
dropped files. Checked: the Lua is byte-for-byte the same; every value the Lua
sends still has a branch (nui wiring findings); every callback the old page
posted is still posted, and nothing new is posted that the Lua doesn't
register (`nui_contract.contract`); plus the edit's checks. One retry, then
uncharged.

## 5. Versions and Undo

`generation_versions` (new table): `generation_id`, `version` (2, 3, …; the
generation's own output is version 1), `base_version`, `kind`
(`ui_edit|ui_redesign`), `files` (JSON), `changes` (diffs), `instruction`,
`selector`, `credits_charged`, `free`, `billing_generation_id`, `created_at`;
unique `(generation_id, version)`.

The generation's own row stays the billing record of the build and is never
rewritten. Readers that show or use the resource read the **current version**
(`ui_versions.current_files`): the chat thread, Account history, Deploy, the
files an "Update script" build edits.

`POST /generations/{id}/ui/undo` `{version}` moves `ui_version` back to that
version's `base_version` (compare-and-swap). Free; the undone version stays in
the history; a new edit after an undo starts from the version shown.

`POST /generations/{id}/ui/restore` `{version, to}` (Design mode's version
list) shows any version — 1 or a saved one — while `version` is still the one
shown (compare-and-swap, `ui_versions.restore`). Free; nothing is deleted.

## 6. Credits and cost

`model_tiers.py`: `UI_EDIT_FREE_PER_GENERATION = 2`, `UI_EDIT_CREDITS = 1`,
`UI_REDESIGN_CREDITS = 1`, the model tier, output budgets and input caps (`UI_EDIT_MAX_PINS = 5` pins and
`UI_EDIT_INSTRUCTIONS_MAX_CHARS = 4000` in one edit, both in its worst case). A test
keeps the worst first call of each (cold cache, biggest input, whole budget)
under the cost floor per credit — a free edit is held to the same line.
Charged only when delivered (the hold is taken first and released on every
failure, as everywhere else). Every call's spend is recorded on the `ui_edit` /
`ui_redesign` row, which `/admin/costs` shows as rows of their own
("UI edits · Standard", "UI redesigns · Standard"); they are never counted as
builds.

## Out of scope / open

- External assets (CDN scripts, Google Fonts, images by URL) are not loaded.
- `<form>` submit handlers don't fire (`sandbox` without `allow-forms`).

## 7. Prices and the big-UI new design (2026-10-27)

The owner set the prices for a good margin at the €0.30-per-credit floor:
**an element edit 1 credit** (no free edits — `UI_EDIT_FREE_PER_GENERATION = 0`;
the free-edit mechanism stays for a later offer), **a new design 2 credits**.
Typical cost ~€0.04 an edit and ~€0.15 a new design; the worst first calls
~€0.20 and ~€0.28.

A new design of a UI past `UI_REDESIGN_MAX_CODE_BYTES` (40 KB — a generated
phone is ~90 KB) is a **restyle** (`ai_generator.stream_ui_restyle`,
`ai/prompts/scriptforge_ui_restyle.md` + the NUI design module): the model
changes the look — colours, fonts, shapes, icons — with SEARCH/REPLACE edits
across every NUI file, the layout and code kept, checked like an element edit
plus the redesign's contract (every message still handled, every callback still
posted, nothing new posted). Up to `UI_RESTYLE_MAX_CODE_BYTES` (100 KB), output
budget `UI_RESTYLE_MAX_TOKENS`; past that a 413 says to change it element by
element. `GET …/ui` says which (`redesign`: 'redesign' | 'restyle' | null) and the
popover says what will change.

Design mode also lets a page's own browser preview run: when its code tells
the game from a plain browser (`typeof GetParentResourceName …`, what
nui_design.md asks every build for), the shim leaves `GetParentResourceName`
undefined and no Lua event is sent on load — the page opens itself with its
sample data (a phone's apps, contacts, bank).


## 8. The page as the game shows it (2026-11-23)

The owner opened an "advanced HUD" and Design mode showed only its settings
menu: on load it sent the first `opens` event the backend found, and for a
HUD that is the menu. `nui_preview.events` read only `SendNUIMessage({...})`
literals, so the HUD's own `buildPayload()` message was never found, a
helper's parameters became "Sample", every NUI callback answered
`{"ok":true}` (an MDT search threw on it) and the page's Google fonts were
removed. Verified on origin/main ef3e5a4 on eight resources of the repo.

- **What the Lua sends** — `nui_lua.py` runs every handler of the client Lua
  abstractly over lua_ast (nothing executes): local tables with their later
  fields, the richest branch of an unknown `if`, one message per helper call
  site, both branches of `a and 'show' or 'hide'`, a resource function's
  table followed, the server's answer to a `lib.callback.await` /
  `TriggerCallback` and the rows its SELECT gives. Unknown values get samples
  a player would see (`nui_samples.py`, from how the page uses the field, the
  Lua's kind and the name). Work is bounded (steps, depth, calls per
  function, payload size).
- **Roles and screens** — each message is `state` (the page's own look),
  `screen` (sent while code that took NUI focus runs, a value such a screen
  opens with, or a notification) or `close` (never sent by itself). Screens
  carry their messages in order and a plain label: the argument that picks
  them ("Settings"), the command or event ("/mdt", "Start minigame"), else
  the message ("Menu").
- **Callback answers** — `GET …/ui` sends `callbacks`; the runtime answers a
  callback from them, any other with `{"ok":true}` as before.
- **On load** — Auto plays the state (a HUD opens on the HUD), else the page's
  own preview, else the first screen on top of the state, else the reveal.
  The toolbar's Screen control picks any view; a screen opens over the state,
  as in the game. An event list without roles keeps the single opener.
- **Fonts** — the eight Google families of nui_design.md are hosted under
  `public/fonts/nui` (Fontsource, SIL OFL) and written into the page as
  `data:` URLs when it asks for them. No CSP change; the frame asks no one.
- **Images** — not needed for the repo's resources (none loads another
  resource's image or a web address); left until a real corpus shows one.
- **A wider corpus** — then checked on four builds the 2026-10-03 benchmark
  recorded (coffee shop on Standard and RPForge 2.0, fishing job, hunting
  job; `UiMessagesBenchmarkTest`) and sixteen official QBCore/Qbox/ESX
  resources cloned outside the repo. What it changed: a table filled 1..n or
  an empty one goes to the page as an array, as FiveM's `json.encode` sends
  it (the fishing market had been `{"1": …}` and its page drew no rows); a
  `for i = a, b` with known bounds runs each step; a panel switched by a
  local or an `and/or` is a screen per word (Rental / Market, Butcher /
  License); an interaction's label names its screen ("Buy coffee ($5)");
  samples match flag prefixes case-sensitively (`inVehicle`, never
  `inventory`) and a plural the page loops over is a list. The official
  Vue and CDN pages still cannot run in the frame (no network), as before.
- **Not done: a callback's follow-up messages.** When the page posts a
  callback whose Lua answers with a `SendNUIMessage` instead of `cb(…)`
  (the coffee shop's `result` after Buy), the preview answers the callback
  but sends no message, so the page waits. The messages are known per
  callback; playing them after the answer is a possible next step.
