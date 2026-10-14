# Fix my script + Screenshot → script Implementation Plan

> **For agentic workers:** executed inline in the session that wrote it
> (superpowers:executing-plans). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship "Fix my script" (zip/paste + console error → minimal, verified,
refunded-on-failure fix) and screenshot-to-script (PNG/JPEG/WebP as image blocks)
in the ScriptForge chat, with admin cost rows and tests.

**Architecture:** Pure, unit-tested modules on the backend (`fix_input`,
`fix_edits`, `image_upload`, `image_store`) wired into the existing chat endpoint,
SSE stream and credit hold; `ai_generator` gains the fix stream and image-aware
build/plan calls; the frontend reads zips in the browser (as Convert does),
assembles the fixed zip byte-for-byte and uploads screenshots.

**Tech Stack:** FastAPI + SQLAlchemy (SQLite/Postgres), Anthropic Python SDK 1.x,
Pillow, React + TS + JSZip, `node --test`.

**Spec:** `docs/superpowers/specs/2026-10-08-fix-my-script-and-screenshots-design.md`

## Global Constraints

- Branch `feature/fix-and-image`; never merge; never push without asking.
- Prices only from `backend/model_tiers.py`: Standard fix 1 credit ≤ 60 000 B, 2 ≤ 250 000 B; RPForge 2.0 fix 4 / 6.
- Zip ≤ 20 MB; code ≤ 250 000 UTF-8 bytes; console error required, ≤ 8000 chars.
- Escrow refusal text, verbatim: "This resource is encrypted (Asset Escrow). Only its author can edit it."
- Screenshot system text, verbatim: "The user attached a screenshot of a UI. Rebuild its layout, structure, colors and flow as original html/css/js plus the Lua it needs. Do not copy logos, brand names, watermarks or author credits from the image; use neutral placeholder names."
- Images: png/jpg/webp, ≤ 2 per message, ≤ 5 MB each, EXIF stripped, ≤ 1568 px long side, text ≥ 10 chars, deleted within 24 h of the generation finishing; no extra credits.
- Failed fix / no change / model error → refunded through the existing hold.
- Python 3.12 venv at `backend/.venv` (gitignored); `export JWT_SECRET=…` before tests. All existing tests stay green.

---

### Task 1: Fix pricing + cost guard in `model_tiers`
**Files:** Modify `backend/model_tiers.py`; Test `backend/tests/test_model_tiers.py`, `backend/tests/test_pricing.py`
**Produces:** `FIX_TIERS`, `FIX_MAX_CODE_BYTES = 250_000`, `FIX_BYTES_PER_TOKEN = 2.0`,
`fix_tier_keys() -> tuple`, `fix_credits(tier, code_bytes) -> int` (ValueError: tier/over cap),
`fix_brackets(tier) -> list[dict]`, `fix_max_tokens(tier) -> int`,
`fix_first_call_worst_usd(tier, code_bytes, system_bytes) -> float`,
`fix_retry_max_tokens(tier, credits, spent_usd, first_usage, limit_usd) -> Optional[int]`.
- [ ] tests: bracket edges (0, 60000, 60001, 250000, 250001 → ValueError), advanced refused, worst case per row ≤ floor (first call + guarded retry simulated over usages), retry guard never exceeds limit, `/models/tiers` exposes `fix`.
- [ ] implement; run `test_model_tiers.py`, `test_pricing.py`; commit.

### Task 2: `fix_input.py` — what is sent, refused, detected
**Files:** Create `backend/fix_input.py`; Test `backend/tests/test_fix_input.py`
**Produces:** `ESCROW_MESSAGE`, `FixInputError(ValueError)` (`.status`, `.code`),
`classify_path(name) -> "code"|"other"|"ignored-code"`, `is_minified(name, content) -> bool`,
`prepare_fix_files(files: list[dict], other_files: list[str]) -> PreparedFix`
(`files`, `other_files`, `code_bytes`, `root_prefix`), `detect_framework(files) -> (fw, reason)`,
`error_locations(error_text, names) -> list[(name, line)]`, `excerpts(files, locations) -> str`.
- [ ] tests: extensions, ignored dirs, minified, traversal/absolute/backslash/colon, duplicate (case-insensitive), wrapper folder stripped, escrow by `.fxap` name / `FXAP` content / NUL bytes, bytecode, code cap 250 000 (exact edge), file-count cap, framework detection matrix, Lua/NUI error locations + excerpts.
- [ ] implement; run; commit.

### Task 3: `fix_edits.py` — parse, apply, diff, judge
**Files:** Create `backend/fix_edits.py`; Test `backend/tests/test_fix_edits.py`
**Produces:** `parse_fix_response(text, known) -> ParsedFix(summary_wrong, summary_changed, blocks, errors)`,
`apply_fix(originals: list[dict], parsed) -> AppliedFix(files, changed, added, errors)`,
`split_conventions(text) -> (lf_text, bom, crlf)`, `restore_conventions(lf_text, bom, crlf)`,
`unified_diffs(originals, fixed, changed) -> list[dict]`,
`new_errors(before: list[str], after: list[str]) -> list[str]`,
`new_findings(before_report, after_report, changed) -> list[dict]`.
- [ ] tests: summary parsing, multiple edits per file, `=== x ===`-looking lines inside edits, new-file blocks, whitespace-tolerant match, ambiguous/missing SEARCH errors, unknown file, CRLF/BOM restored, untouched files identical, diffs counts, new-error filtering ignores line numbers.
- [ ] implement; run; commit.

### Task 4: Fix stream in `ai_generator` + prompt + notes
**Files:** Create `ai/prompts/scriptforge_fix.md`; Modify `backend/ai_generator.py`, `backend/readme_generator.py`; Test `backend/tests/test_fix_chat.py` (generator part)
**Consumes:** Tasks 1–3. **Produces:** `fix_system_prompt(framework) -> list[dict]`,
`build_fix_messages(prepared, error_text, note, framework, reason) -> list[dict]`,
`stream_fix_script(files, error_text, note, framework, model, tier, credits, other_files=(), detected_reason="", source_name="")`
yielding `chunk`/`file_start`/`done`; `_claude_stream(..., max_tokens=None, system=None, header_filter=None)`,
`_claude_complete(..., system=None)`; `readme_generator.build_fix_notes(...) -> dict`.
- [ ] tests (fake Anthropic client): happy path result shape, retry on bad SEARCH then success, retry skipped by cost guard, no-change → UnusableOutputError, compile error left → UnusableOutputError, truncated → UnusableOutputError, system prompt has framework API reference and is cached.
- [ ] implement; run; commit.

### Task 5: Fix in the chat endpoint
**Files:** Modify `backend/main.py`, `backend/chat_store.py`; Test `backend/tests/test_fix_chat.py`
**Produces:** `ChatSendRequest.files/other_files/error_text/source_name`, action `fix`,
`_chat_fix(...)`, chat message kinds `fix_request` (user) and `fix` (assistant), `serialize_message` → `fix` block.
- [ ] tests: price from model_tiers + `expected_credits` mismatch 409, advanced 400, escrow 400 with verbatim text, over cap 413, missing error 400, success charges 1/2/4/6, failure refunds (incl. trial bucket), busy 409, ownership, history/admin list label.
- [ ] implement; run all chat suites; commit.

### Task 6: Image upload, storage, sweeper
**Files:** Create `backend/image_upload.py`, `backend/image_store.py`; Modify `backend/models.py`, `backend/main.py`, `backend/rate_limit.py`, `backend/requirements.txt`; Test `backend/tests/test_image_upload.py`
**Produces:** `process_image(data) -> ProcessedImage(media_type, data, width, height, original_size)`,
`ImageRejected(ValueError)`, `UploadedImage` model, `Generation.image_count` (+ `_migrate_generation_images`),
`image_store.create/get_owned/attach/images_for_turn/mark_used/purge_expired/serialize_for_messages`,
`POST /uploads/images`, `GET /uploads/images/{id}`, `DELETE /uploads/images/{id}`, lifespan sweeper.
- [ ] tests: png/jpg/webp accepted, gif/svg/text refused, > 5 MB 413, bomb refused, EXIF/GPS/ICC/text chunks gone, orientation applied, downscale 1568, owner-only read, pending cap, expiry + purge, chat/user deletion.
- [ ] implement; run; commit.

### Task 7: Images in plan/build/edit calls
**Files:** Modify `backend/ai_generator.py`, `backend/main.py`; Test `backend/tests/test_image_upload.py`
**Produces:** `SCREENSHOT_RULE` (verbatim), `image_blocks(images)`, `stream_generate_script(..., images=None)`,
`stream_edit_script(..., images=None)`, `stream_expand_script_prompt(..., images=None)`, `_save_generation(..., image_count=0)`.
- [ ] tests: build request carries image blocks first + the system block after the cached ones + NUI module on; text < 10 chars refused; > 2 ids refused; foreign/expired id refused; images reused by the build after a plan; image_count + log line; expiry moved to finish + 23h30m.
- [ ] implement; run; commit.

### Task 8: Admin rows + ceiling fix
**Files:** Modify `backend/admin_metrics.py`, `backend/main.py`; Test `backend/tests/test_admin_overview.py`, `backend/tests/test_model_tiers.py`
**Produces:** `admin_metrics.cost_table(rows, usd_to_eur) -> list[dict]`, overview `fix:<tier>`/`image:<tier>` rows, `output_ceiling_usd` = one shared budget.
- [ ] tests: rows partition (fix/image/tier/plan), avg & worst per credit (EUR/USD), `over_floor` at COST_FLOOR_PER_CREDIT for fix and screenshot rows, existing assertions unchanged.
- [ ] implement; run; commit.

### Task 9: Frontend libs + tests
**Files:** Create `frontend-react/src/lib/fix.ts`, `frontend-react/src/lib/images.ts`, `frontend-react/tests/fix.test.mjs`, `frontend-react/tests/images.test.mjs`; Modify `frontend-react/src/lib/chat.ts`, `frontend-react/src/types.ts`, `frontend-react/package.json` (test glob unchanged)
**Produces:** `readFixZip(file) -> FixSource`, `parsePastedFiles(text, error) -> FixFile[]`, `fixPrice(tiers, tier, bytes)`,
`detectFramework(files)`, `encodeText(text, encoding)`, `assembleFixedZip(source, result) -> Blob`, `checkImageFile(file)`, `uploadImage(file)`, `imageUrl(id)`.
- [ ] tests; `npm test`; commit.

### Task 10: Frontend UI
**Files:** Modify `Composer.tsx`, `ScriptForge.tsx`, `MessageList.tsx`, `liveStream.ts`, `Dashboard.tsx`, `Icon.tsx`, `index.css`, `Navbar.tsx`, `App.tsx`; Create `components/chat/FixCard.tsx`, `components/chat/DiffView.tsx`, `components/chat/ImageThumbs.tsx`
- [ ] Fix mode (attach/paste, error box, detected framework, Standard/RPForge 2.0 prices, refusals), FixCard (summary, diffs, downloads, checks, rating), screenshot attach + thumbnails, history labels; `npm run build`; commit.

### Task 11: Docs, full verification, E2E
**Files:** Modify `CLAUDE.md`; Create `backend/tests/fixtures/fix/qb-broken-shop/…`, `backend/tests/manual_verify_fix_and_image.py`
- [ ] all backend suites + `npm test` + `npm run build` + `tools/check_claims.py`.
- [ ] live E2E through the UI: broken QBCore resource fixed; shop screenshot → working NUI (preview renders, NUI wiring passes, no copied brand).
- [ ] code review pass; commit; report.
