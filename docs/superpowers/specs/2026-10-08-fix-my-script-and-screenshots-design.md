# Fix my script + Screenshot → script — design

Date: 2026-10-08 · Branch: `feature/fix-and-image` · Status: approved by the owner's `/goal` brief

Two ScriptForge features built from existing pieces (the chat, the converter's
in-browser zip reading, the validator + verification + one-retry pipeline, live
SSE streaming, the README generator, `model_tiers.py` pricing and the
never-charge-a-failure credit hold).

## 1. Fix my script

### What the user does

The chat composer gets a third mode next to Generate and Convert: **Fix**
(`/scriptforge?mode=fix`, navbar tab, `/fix` redirects there).

1. Attach the resource as a `.zip`, or paste files (`=== path ===` blocks, or one file).
2. Paste the console error (required, 10–8000 characters).
3. Optional note.
4. The framework is detected from `fxmanifest.lua` and the code (dependencies,
   `@qbx_core/`/`@es_extended/` imports, `exports['qb-core']`, `ESX.`, `QBX.`…)
   and pre-selected; the user can override it (QBCore / ESX / Qbox / Standalone).
5. Pick Standard or RPForge 2.0 (Advanced does not offer fixes). The button names
   the price for this resource's code size, e.g. "Fix · 1 credit".

### What is sent, what is refused (browser first, server again)

Same rules in `backend/fix_input.py` (authoritative on what the server receives)
and `frontend-react/src/lib/fix.ts` (reads the zip, gives instant feedback):

- **Sent to the model:** `.lua .js .html .htm .css .json` (so `fxmanifest.lua` and
  `__resource.lua` too).
- **Never sent, kept byte-for-byte in the output:** everything else — `stream/`,
  `.ytd/.ydr/.yft/.ytyp/.ogg/.awc`, images, fonts, `.sql`, `.md`, `.cfg`, `.txt`,
  anything under `node_modules/`, `.git/`, `__MACOSX/`, and minified bundles
  (`*.min.js`/`*.min.css`, or a `.js/.css/.json` with a line over 3000 characters).
- **Caps:** zip ≤ 20 MB (browser, before reading it); code sent ≤ 250 KB
  (250 000 UTF-8 bytes, both sides); ≤ 300 code files. Over a cap the user gets a
  clear message naming the biggest files — nothing is sent, nothing is charged.
- **Asset Escrow:** a `.fxap` file anywhere in the resource, or a `.lua`/`.js`
  whose bytes start with `FXAP` (or contain NUL bytes) → refused with exactly
  *"This resource is encrypted (Asset Escrow). Only its author can edit it."*
  Nothing is ever decoded. Compiled Lua bytecode (`\x1bLua`) is refused with its
  own message.
- **Encodings:** files are decoded as UTF-8; a file that is not valid UTF-8 is
  decoded as windows-1252 (lossless) and its changed version is written back in
  windows-1252. A BOM and CRLF line endings are kept (the server normalises to LF
  for the model and restores the file's own convention afterwards).

### Pricing (`backend/model_tiers.py`, served by `/models/tiers`)

```
FIX_TIERS = {
  "standard": brackets ≤60 000 B → 1 credit, ≤250 000 B → 2 credits; output budget 16384
  "pro":      brackets ≤60 000 B → 4 credits, ≤250 000 B → 6 credits; output budget 49152
}
```

The model and effort are the tier's (Sonnet 5.5 low / Opus 5.5 medium). Each tier
entry of `/models/tiers` carries `fix: [{max_bytes, credits}]` (null for Advanced),
so the composer prices from the server, never from a local copy. A Standard fix may
be paid with trial credits like any Standard generation (whole hold or none).

**Cost floor.** Code tokenises at ~2.5 bytes/token on the Sonnet/Opus 5.5
tokenizer (measured with `count_tokens`; worst real file 2.06), so worst-case math
uses 2.0. The first call at the largest input of its bracket and the full output
budget stays under `COST_FLOOR_PER_CREDIT` (€0.30) per credit. The correction
retry is **cost-guarded**: it runs only with the output budget that keeps the real
spend so far + the retry's worst case under `credits × COST_FLOOR_PER_CREDIT`
(USD via `USD_TO_EUR`), and only when that is at least what the first call used.
`tests/test_pricing.py` checks every fix price row against the floor.

### Model call (one call + at most one retry)

- **System prompt** (cached per framework): `ai/prompts/scriptforge_fix.md` +
  the framework's build profile (`script_prompt`) + its verified API reference
  (`prompt_builder_spec.framework_api_reference`) — wrong export/function names are
  a top cause, and this is where the right ones live.
- **User message:** framework (and why it was detected), the console error, the
  numbered lines the error points at (`@res/client/main.lua:42` → ±4 lines), the
  note, the names of the files not sent, then every code file as `=== path ===`.
- **Answer format:** `WHAT WAS WRONG` / `WHAT I CHANGED` bullet lists, then one
  `=== path ===` block per changed file with `<<<<<<< SEARCH / ======= / >>>>>>>
  REPLACE` edits (a block without markers = a new file's full content). Edits keep
  every untouched line byte-for-byte and cost a fraction of re-emitting files.
- **Checks** (`backend/fix_edits.py` + the existing pipeline):
  1. every edit applies (exact match, then a trailing-whitespace-tolerant match;
     ambiguous or missing → error);
  2. at least one file changed;
  3. the existing validator on the changed files — only errors the fix
     *introduced* count (the user's own code is not held to our generator's style
     rules);
  4. `verify_pipeline.verify` on the whole fixed resource, never with the FXServer
     boot (the user's own code, the operator's license key) — Lua that does not
     compile in any loaded file blocks (an untouched broken file means the fix is
     incomplete); critical/high security findings that are *new* in changed files
     ride the retry but never block delivery.
- 1, 3 or 4 failing → the single correction retry (if the budget/cost guard allows);
  still failing, nothing changed, truncated, or a model error → `UnusableOutputError`
  → the hold is refunded like every failed generation.

### Result

Generation `type = "fix"`, chat message `kind = "fix"`. Output:
`kind`, `title`, `framework`, `summary {wrong[], changed[]}`, `changes[] {name,
status, diff, added, removed}` (unified diff), `files` (every code file after the
fix + `RPFORGE_FIX.md` notes, each with its `encoding`), `unchanged_count`,
`other_files_count`, `notes_file`, `source_name`, `verification`, `model`, `usage`.

The **FixCard** shows What was wrong / What I changed, the per-file diffs (with a
full-file view), the checks and the rating bar. **Download fixed resource** builds
the zip in the browser from the original zip still in memory: untouched entries
are copied byte-for-byte, changed files replaced, `RPFORGE_FIX.md` added. After a
reload the card asks for the original zip again (or offers the code files only).
Deploy to Server is not offered for fixes (the resource is already on the server).

## 2. Screenshot → script

- Generate mode gets **Add screenshot**: PNG/JPEG/WebP, ≤ 2 per message, ≤ 5 MB
  each (checked in the browser and again on the server). Each picked image is
  uploaded at once to `POST /uploads/images` and comes back as an id + thumbnail.
- **Server processing** (`backend/image_upload.py`, Pillow): the format is read
  from the bytes, not the name (a phone's multi-picture JPEG counts as a JPEG);
  ≤ 16.7 MP before decoding (decompression bombs; WebP ≤ 4.2 MP, since Pillow's
  only WebP decoder takes four times the decoded size); decoded within the 512 MB
  instance — a JPEG at 1/2–1/8 scale, anything else box-reduced a strip of rows at
  a time and freed before the final resample — one upload at a time; EXIF
  orientation applied, then the pixels copied into a fresh image so no EXIF, ICC,
  XMP or text chunk survives; first frame only; downscaled to ≤ 1568 px on the long
  side; re-encoded in its own format.
- **Storage:** `uploaded_images` table (bytes in the DB, owner, message,
  generation). An unused image expires 24 h after upload; once a generation using
  it finishes (delivered or failed) it expires 23 h 30 min later. A sweeper (at
  startup, then every 15 min) deletes the bytes; reads ignore expired rows at once.
  Deleting a chat or a user deletes theirs. Past 8 uploaded-but-unsent screenshots
  the oldest are deleted rather than the upload refused, and the composer deletes
  the ones it drops (removed mid-upload, or left behind by a thread switch).
- **Using them:** `image_ids` on a `plan` or `build` turn (text ≥ 10 characters
  required). A build/plan sees the images attached since the thread's last
  delivered build (newest 2). The build's user turn becomes image blocks + text,
  the NUI design module is switched on, and a system block is appended after the
  cached ones: *"The user attached a screenshot of a UI. Rebuild its layout,
  structure, colors and flow as original html/css/js plus the Lua it needs. Do not
  copy logos, brand names, watermarks or author credits from the image; use neutral
  placeholder names."* The free planner gets the images too, with the same rule.
- **Names are checked, not just forbidden** (added after a live run named the whole
  resource after the screenshot's logo): right after the images the build's turn
  asks for one line first — `SCREENSHOT NAMES: …` (logos, titles, watermarks,
  credits it reads) — and any of those names in a file or path is a validation
  error. It rides the one retry; a build that still carries it is not delivered.
- **Price:** unchanged — no extra credits. `generations.image_count` (new column)
  and the billing log line record the image count next to the input tokens.

## 3. Admin

- `/admin/costs` rows partition the generations: plan overhead · `fix:<tier>` ·
  `screenshot:<tier>` · `<tier>`. Every row gains `avg/worst` cost per credit (USD and
  EUR), the worst generation id, `cost_floor_eur` and `over_floor`; image rows add
  the image count and average input tokens.
- The overview's tier table (what the panel shows) gets the same fix and
  screenshot rows when they have data; fix rows alert per credit at the floor,
  screenshot rows use their tier's alert. Fixes no longer land in the Standard/Pro
  build rows (a 2-credit fix was judged per 1 credit there).
- Fixed on the way: the output-ceiling column still counted two full budgets per
  generation since the budget became shared (2026-10-05).

## 4. Tests

Backend (new suites): `test_fix_input.py` (filtering, caps, escrow, framework
detection, error locations), `test_fix_edits.py` (parsing, applying, encodings,
diffs, new-error filtering), `test_fix_chat.py` (endpoint: price from
`model_tiers`, refund on failure/no change/escrow, cost-guarded retry, trial,
tier refusals, ownership), `test_image_upload.py` (type/size/count validation, EXIF
and metadata stripped, downscale, bombs, endpoints, build content blocks, image
count recorded, expiry + sweeper), admin rows in `test_admin_overview.py` /
`test_model_tiers.py`, fix rows in `test_pricing.py`'s cost-floor test. Frontend:
`tests/fix.test.mjs` (zip classification, caps, escrow bytes, framework
detection, pricing from the catalog, windows-1252, byte-for-byte zip assembly) and
`tests/images.test.mjs`. `backend/tests/manual_verify_fix_and_image.py` runs both
features against the live API (spends credits; not in the loop).

## Found on the way (live runs, 2026-10-08)

- `script_validator.find_unchecked_remove_then_add` read two helpers
  (`return …RemoveMoney(…)` / `return …AddItem(…)`) as one unchecked flow and
  refused a correct build twice; a returned removal is the caller's to check and a
  new named function starts fresh.
- QBCore builds rolled a purchase back after a failed AddItem (tripping the same
  rule); the QBCore profile now says to check `exports['qb-inventory']:CanAddItem`
  before charging (docs/framework-research/qbcore.md R14), and the rule's
  correction says the same.
- The fixer changed an event name the log never mentioned and called a real
  qb-core function unknown; it now changes only what the log shows or what
  certainly breaks, and notes the rest unchanged.
- `admin_metrics.output_ceiling_usd` still counted two full budgets (failing
  `test_admin_overview` on main).

## Code review (2026-10-08), fixed

An independent review of the branch found, and this branch fixes:

- **Memory:** decoding kept three full-size copies (a 16.7 MP PNG 238 MB, a 40 MP
  WebP ~1 GB) on a 512 MB instance, where an OOM kill strands every running
  build's credit hold. Now each format peaks under ~120 MB at its cap, measured
  by the test; uploads decode one at a time.
- **A fix missing from the download:** a zip `a/b/x.lua` without a manifest lost
  `a/` in the browser and `b/` on the server, so the rebuilt zip kept the
  unfixed file. The server still gives the fixer a root-level resource but puts
  its folder back on every name; `assembleFixedZip` refuses a fix it can't place.
- **Screenshot names:** "QBCore", "ox_lib", "Burger Shot" or the user's own
  server name made builds fail; the user's words, FiveM's and the game world's
  names are exempt now.
- **Waiting screenshots** past the cap delete the oldest instead of locking the
  user out for 24 h; the composer deletes the ones it drops.
- **Fixes never run the FXServer boot** (the user's code, the operator's key).
- **Edits:** an empty REPLACE deletes; a markerless block only creates a new
  file (a garbled marker had overwritten index.html with marker text), never a
  not-sent file's name; mixed line endings stay on untouched lines; UTF-16 files
  are asked to be saved as UTF-8, not called encrypted.
- **Cost floor:** every part of the request around the code is capped where it
  is built (headers, excerpts, the not-sent list, a 2000-character note).
- A failed correction call keeps a deliverable first answer (fixes and builds);
  the validator's new-function reset applies to top-level functions only; the
  composer keeps a hand-picked framework when a refused fix comes back.

## Verified end to end (local, live API)

- `tests/fixtures/fix/qb-broken-shop` + its console log through the UI on
  Standard (1 credit, ~5 s): both bugs fixed, every Lua file compiles, the
  rebuilt zip's untouched entries (config, manifest, `.ytd`, `.ydr`, `.png`,
  `.sql`) byte-identical, `RPFORGE_FIX.md` added. An aborted first run was
  refunded.
- `tests/fixtures/screenshots/shop_ui.jpg` through the UI on Standard: a QBCore
  shop NUI that follows the screenshot's layout and palette under a neutral name,
  every verification stage passed (NUI wiring included), driven in a browser like
  FXServer would (open → add → bank → buy → close) with the right callback
  payloads and no JS errors. `tests/manual_verify_fix_and_image.py` repeats both.

## Out of scope (possible follow-ups)

Choosing which code files to send; `.sql` files in a fix; a server-side zip
upload endpoint for fixes; Deploy to Server for fix results.
