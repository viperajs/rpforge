# Free FiveM Script Checker — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A public, no-login, no-AI `/fivem-script-checker` page that runs RP Forge's deterministic FiveM checks over a pasted or zipped resource, counts only aggregates, and funnels to Fix / Convert.

**Architecture:** One pure backend module (`script_checker.py`) holds the rule catalog and `check()`, built on the existing `lua_ast` tokenizer/parser, `lua_lint.lua_syntax`, `security_scan`'s manifest stage and `fix_input.detect_framework`. `zip_extract` grows a parametrised `extract_zip(data, limits)` that also returns every entry name. `main.py` adds three public endpoints (rate-limited per IP, nothing stored but counters in `checker_stats`) and one admin read. The frontend adds a prerendered public page with its pure helpers, an API module, a rule-copy module and an admin tab.

**Tech Stack:** FastAPI + SQLAlchemy (SQLite/Postgres), lupa (Lua 5.4 compile), React + Vite + TypeScript, `node --test`, `unittest`.

**Spec:** `docs/superpowers/specs/2026-11-09-script-checker-design.md`

## Global Constraints

- No AI call anywhere on the checker path; `script_checker.py` must not import `ai_generator`.
- Never store submitted code, file names or IPs; only `checker_stats` rows (`checks`, `checks:<mode>`, `rule:<id>`, `cta:<target>`).
- Zip: ≤ 2 000 000 bytes, ≤ 50 files, ≤ 10 000 000 declared uncompressed, ≤ 2 000 000 bytes of code text, 1 000 000 a file; in memory only, nothing run.
- Code extensions read: `lua js json html css cfg`.
- Rate limit: 30 checks per IP per hour (`RL_CHECKER_MAX`, `RL_CHECKER_WINDOW`), friendly 429.
- Copy: English, plain, calm; never "100%", never "correct", never a claim about security.
- Every rule: a positive and a negative test. A rule without both does not ship.
- Backend tests run with `backend/.venv/bin/python` (3.12) and a throwaway `JWT_SECRET`.

---

### Task 1: `zip_extract.extract_zip(data, limits)` with every entry name

**Files:** Modify `backend/zip_extract.py`; Test `backend/tests/test_zip_uploads.py` (keeps passing) + new cases in `backend/tests/test_script_checker.py` (Task 5).

**Interfaces produced:**
```python
@dataclass(frozen=True)
class Limits:
    max_zip_bytes: int; max_entries: int; max_files: int; max_file_bytes: int
    max_total_bytes: int; max_declared_bytes: int; extensions: frozenset
CONVERT_LIMITS = Limits(15_000_000, 1000, 60, 1_000_000, 2_000_000, 0, ALLOWED_EXTENSIONS)  # 0 = no declared-total cap
@dataclass
class Extracted:
    files: list[dict]   # [{name, content}] code files, manifest first
    names: list[str]    # every non-directory entry, root prefix stripped
    root: str           # the stripped prefix without its slash, '' when none
def extract_zip(data: bytes, limits: Limits = CONVERT_LIMITS) -> Extracted
def extract_zip_files(data: bytes) -> list[dict]   # unchanged behaviour: extract_zip(data).files
```
`max_declared_bytes` sums `file_size` of every candidate entry (images too) and refuses the zip when over; `max_entries` counts candidates (non-directory, not `__MACOSX/`/`.DS_Store`).

- [ ] Refactor `extract_zip_files` into `extract_zip`, keeping every existing message.
- [ ] Run `test_zip_uploads.py` and `test_convert_multi.py`: PASS unchanged.

### Task 2: `security_scan.manifest_findings(files)`

**Files:** Modify `backend/security_scan.py` (after `analyse`).

```python
def manifest_findings(files: list[dict]) -> list[dict]:
    """The manifest-stage rules alone (game, wrong exports, missing imports,
    undeclared dependencies), framework unknown — for the public checker."""
```
Builds `Manifest` + `LuaFile`s like `analyse` and returns `_dedupe(_manifest_findings(files, lua_files, manifest, None))`.

- [ ] Test in `test_script_checker.py`: a resource with `exports['es_extended']:GetCoreObject()` yields `framework-wrong-export`; the clean sample yields nothing.

### Task 3: `script_checker.py` — catalog and rules (TDD, one rule at a time)

**Files:** Create `backend/script_checker.py`; Test `backend/tests/test_script_checker.py`.

**Interfaces produced:**
```python
CODE_EXTENSIONS = frozenset({"lua", "js", "json", "html", "css", "cfg"})
MAX_FILES = 50; MAX_ZIP_BYTES = 2_000_000; MAX_DECLARED_BYTES = 10_000_000
MAX_TOTAL_BYTES = 2_000_000; MAX_FILE_BYTES = 1_000_000
ZIP_LIMITS = zip_extract.Limits(...)
RULES: dict[str, dict]  # id -> {severity, title, why, fix}
class CheckInputError(ValueError)  # user-facing message
def validate_paste(files) -> list[dict]      # names safe + code ext + caps, else CheckInputError
def check(files, *, all_names=None, resource_name=None) -> dict
def finding(rule, file, line, message) -> dict
```
Rules and tests (each test class: `test_fires` + `test_quiet`):
`manifest-fx-version-missing`, `manifest-game-missing`, `manifest-game-invalid`, `manifest-file-missing` (globs: `client/*.lua` matching, a glob matching nothing fires, paste mode never fires), `manifest-ui-asset-not-listed` (script/link/img local refs, `files { 'html/**' }` covers, `http` ui_page skipped), `lua-syntax-error` (line number), `lua-restricted-library` (comment and string do not fire; `local io` does not; member `.io` does not; `package.path` fires), `lua-duplicate-framework-local`, `nui-input-without-focus` (no client Lua → note, not finding; `SetNuiFocus(true, true)` quiet; `SetNuiFocus(show, show)` quiet), `save-resource-file-other-resource` (literal ≠ root fires; `GetCurrentResourceName()` quiet; unknown name quiet), `filesystem-permission-at-runtime` (`ExecuteCommand('add_filesystem_permission …')` fires, `ExecuteCommand(('add_filesystem_permission %s'):format(x))` fires, a comment quiet), `framework-mixed` (ESX + QBCore fires; QBCore + Qbox quiet; `Config.Framework` quiet; `GetResourceState` quiet), `framework-wrong-export`, `manifest-missing-import`, `manifest-undeclared-dependency` (via Task 2).
Also: `RulePairTest` asserts every id in `RULES` has a `Rule…Test` class with both tests; `check()` on the corner-shop fixture (`tests/fixtures/ui/corner-shop`) has 0 errors; the result's counts equal the findings; `framework` for the fixture is `Standalone`; a QBCore manifest gives `QBCore`.

### Task 4: counters — `checker_stats.py` + model

**Files:** Modify `backend/models.py` (table `CheckerStat`: `key` String primary, `count` Integer not null default 0); Create `backend/checker_stats.py`.

```python
def bump(db, keys: dict[str, int]) -> None   # UPDATE, INSERT on miss, UPDATE again on IntegrityError; commits
def snapshot(db) -> dict[str, int]
def admin_view(db) -> dict   # {checks, by_mode: {paste, zip}, rules: [{id,title,severity,count}], cta: {fix, convert, generate}}
```
- [ ] Tests: bump twice → 2; two keys; snapshot; admin_view lists every rule with 0.

### Task 5: endpoints

**Files:** Modify `backend/main.py` (imports, `_BODY_LIMITS["/checker/check/zip"] = 2_100_000`, routes after the analytics block), `backend/rate_limit.py` (`checker_limiter`, `limit_checker`), `backend/.env.example` (`RL_CHECKER_*`).

```python
class CheckerFile(BaseModel): name: str = Field(min_length=1, max_length=300); content: str = Field(max_length=1_000_000)
class CheckerRequest(BaseModel): files: list[CheckerFile] = Field(min_length=1, max_length=50)
class CheckerCtaRequest(BaseModel): target: Literal["fix", "convert", "generate"]
POST /checker/check -> script_checker.check(...) + bump
POST /checker/check/zip (UploadFile) -> extract_zip(data, ZIP_LIMITS) → check(files, all_names=names, resource_name=root)
POST /checker/cta -> bump({"cta:<target>": 1}); 204
GET /admin/checker -> checker_stats.admin_view(db)
```
`limit_checker` 429 detail: `{"error": "rate_limited", "message": "You've run 30 checks in the last hour. Try again in N minutes."}`. A `CheckInputError` / `ZipExtractionError` is a 400 with `{"error": "bad_input", "message": str(e)}`. The check runs through `run_in_threadpool`.
- [ ] Tests: paste check end to end (gtav line number), zip check (file-missing), traversal/over-size/51 files/declared-total bomb/lying header → 400 or 413 with a sentence; 413 over the body cap; rate limit 31st call; AI client Mock never called; `script_checker` has no `ai_generator` in `sys.modules` dependency graph (static import check of the source); counters after a check; `/admin/checker` needs the admin session; no `generations` row written.

### Task 6: frontend — pure helpers, rules copy, API

**Files:** Create `frontend-react/src/lib/scriptChecker.ts`, `src/lib/checkerRules.ts`, `src/lib/checkerApi.ts`; Test `frontend-react/tests/scriptChecker.test.mjs`.

```ts
export const CHECKER_PATH = '/fivem-script-checker';
export const MAX_ZIP_BYTES = 2_000_000, MAX_FILES = 50, MAX_FILE_BYTES = 1_000_000, MAX_TOTAL_BYTES = 2_000_000;
export const CODE_EXTENSIONS = ['lua','js','json','html','css','cfg'];
export interface CheckFinding { rule: string; severity: 'error'|'warning'; file: string|null; line: number|null; message: string; fix: string }
export interface CheckResult { framework: string; framework_reason: string; errors: number; warnings: number; findings: CheckFinding[]; checked: string[]; notes: string[] }
export function fileNameProblem(name: string): string | null
export function pasteProblem(files: {name: string; content: string}[]): string | null
export function zipProblem(name: string, size: number): string | null
export function groupFindings(r: CheckResult): { file: string; findings: CheckFinding[] }[]  // manifest first, then by name; null file last as 'Resource'
export function summaryText(r: CheckResult): string   // 'No issues found by these checks.' | 'N errors, M warnings'
export function checkErrorMessage(status: number | null, body: any): string
// checkerRules.ts
export const CHECKER_RULES: { id: string; title: string; severity: 'error'|'warning'; text: string }[]
// checkerApi.ts
export function checkFiles(files): Promise<CheckResult>; checkZip(file: File): Promise<CheckResult>; recordCta(target): void
```
- [ ] Tests: helpers; `CHECKER_RULES` ids equal the ids in `backend/script_checker.py` (regex over the file) and severities match; no copy matches `/100%|guarantee|secure(d|s)? your/i`.

### Task 7: frontend — page, route, SEO, footer, sitemap

**Files:** Create `src/pages/ScriptChecker.tsx`; Modify `src/App.tsx`, `src/lib/routes.ts` (PUBLIC_PATHS + `/fivem-script-checker`), `src/lib/seo.ts` (ROUTE_SEO entry), `vercel.json` (rewrite group), `public/sitemap.xml`, `src/components/Footer.tsx` (Product → "Script checker"), `src/components/admin/VisitorsTab.tsx` PAGE_NAMES.
- [ ] `npm test` (routes.test ties the four together) and `npm run build` (prerender writes `dist/fivem-script-checker/index.html` containing the h1 and every rule title).

### Task 8: admin tab

**Files:** Create `src/components/admin/CheckerTab.tsx`; Modify `src/pages/Admin.tsx` (tab `checker`, icon `check`).
- [ ] Renders checks by mode, the rules table, CTA clicks; `tsc -b` clean.

### Task 9: docs

**Files:** Modify `CLAUDE.md` (what the checker is, where the rules live, how to add one; the test suite line; the frontend test line), `backend/.env.example`.
- [ ] Full backend loop green, `npm test` green, `npm run build` green.
