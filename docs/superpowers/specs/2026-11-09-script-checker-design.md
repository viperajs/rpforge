# Free FiveM Script Checker — design (2026-11-09)

A public page, `/fivem-script-checker`, that runs RP Forge's deterministic
static checks over a FiveM resource a visitor pastes or uploads, with no
account, no credits and no AI call. Its job is marketing: search traffic
("fivem script checker", "fxmanifest gtav error"), a useful free tool, and a
calm funnel into Fix my script and the converter. The checks must be trusted,
so a false positive is worse than a miss: every rule ships with a positive and
a negative test, and heuristic rules (the taint analysis in `security_scan`,
the NUI contract that needs tree-sitter) stay out.

## Backend

### `script_checker.py` (pure, no I/O)

`check(files, *, all_names=None, resource_name=None) -> dict` runs every rule
and returns:

```
{
  "framework": "QBCore" | "ESX" | "Qbox" | "Standalone", "framework_reason": str,
  "errors": int, "warnings": int,
  "findings": [{"rule", "severity": "error"|"warning", "file", "line", "message", "fix"}],
  "checked": [names of the code files the rules ran over],
  "notes": [sentences about what could not be checked],
}
```

`files` is `[{name, content}]` of the code files (`.lua .js .json .html .css
.cfg`, the public `CODE_EXTENSIONS`); `all_names` is every file name the
upload carried, code or not (zip mode only — it is what the "file in the
manifest does not exist" rule compares against; `None` in paste mode skips that
rule, since a paste is rarely the whole resource); `resource_name` is the zip's
root folder (the real resource name) when known.

`RULES` is the catalog, one entry per rule id: `severity`, `title`, `why` (one
line), `fix` (one line). The page's plain-text rule list and the admin counters
read from it (the frontend keeps a copy in `src/lib/checkerRules.ts`; a test on
each side keeps the two identical by id).

Rules (id — severity — detection):

- `manifest-fx-version-missing` — error — an `fxmanifest.lua` is present and no
  `fx_version` directive is in it.
- `manifest-game-missing` — error — `fxmanifest.lua` has an `fx_version` but no
  `game`/`games` directive.
- `manifest-game-invalid` — error — `game`/`games` names a value outside
  gta5/rdr3/common (`'gtav'`). Line of the directive. Reuses
  `security_scan.Manifest`.
- `manifest-file-missing` — error — zip mode only: a path a script or `files`
  directive or `ui_page` names does not exist among the zip's files. A pattern
  with a glob (`client/*.lua`, `html/**`) is matched with `fnmatch` against every
  name and fails only when nothing matches. `@other/…` imports are skipped.
- `manifest-ui-asset-not-listed` — error — the `ui_page`'s HTML (when that page
  is among the files) references a local script/stylesheet/image (`src`/`href`
  without a scheme, `nui://`, `//`, `data:` or `#`) that no `files` pattern
  covers; also the `ui_page` itself when no pattern covers it. An `http(s)`
  `ui_page` skips the rule.
- `lua-syntax-error` — error — the real Lua 5.4 compiler (`lua_lint.lua_syntax`,
  CfxLua rewritten first) refuses a `.lua` file. File and line.
- `lua-restricted-library` — error — `io.<x>` / `package.<x>` in a Lua file,
  read from `lua_ast.tokenize` (comments dropped, strings one token), so
  `-- io.open` and `"package.path"` never match; a `local io` / parameter
  `io` in the file, or `.io` / `:package` as a member, never matches.
- `lua-duplicate-framework-local` — warning — `local QBCore/ESX/Framework =`
  at the top level twice in one file (`script_validator._DUP_LOCAL_RE`).
- `nui-input-without-focus` — error — an `.html` has a text input or textarea
  (`security_scan._TEXT_INPUT_RE`) and at least one client-side Lua file is in
  the input but none calls `SetNuiFocus(true, true)` (or `SetNuiFocus` with a
  non-literal argument, which is treated as unknown and passes). Without any
  client Lua the rule is skipped with a note.
- `save-resource-file-other-resource` — error — `SaveResourceFile`'s first
  argument is a string literal that differs from the resource's name (the zip
  root folder, else the manifest's `name`); skipped when neither is known or
  the argument is anything but a literal.
- `filesystem-permission-at-runtime` — error — `ExecuteCommand(...)` whose
  first argument is a string literal (or a `:format`/`string.format` of one)
  containing `add_filesystem_permission`.
- `framework-mixed` — warning — ESX API (`ESX.`, `exports['es_extended']`,
  `esx:getSharedObject`) and QBCore/Qbox API (`QBCore.`, `exports['qb-core']`,
  `exports.qbx_core`, `QBX.`) in one resource, from Lua tokens; skipped when
  any Lua file reads `Config.Framework` or calls `GetResourceState`. QBCore
  with Qbox is not a mix.
- `framework-wrong-export` — error — `exports['es_extended']:GetCoreObject()`,
  `exports['qb-core']:getSharedObject()`, `exports['qbx_core']:GetCoreObject()`,
  `…:GetPlayerFromId()` on a core export (security_scan's manifest stage).
- `manifest-missing-import` — error — `lib.` used without `@ox_lib/init.lua`,
  `MySQL.` used server-side without `@oxmysql/lib/MySQL.lua` (security_scan).
- `manifest-undeclared-dependency` — warning — `exports['x']` used and `x` is
  neither in `dependencies` nor imported nor checked with `GetResourceState`
  (security_scan).

The last three come from `security_scan.manifest_findings(files)`, a new public
wrapper around its manifest stage with `framework=None` (so its own framework
mismatch rule, which needs a declared framework, does not run). Their
severities are mapped to error/warning here.

Framework: `fix_input.detect_framework(files)` (manifest first, then the code).

### Zip (`zip_extract.py`)

`extract_zip(data, limits) -> Extracted(files, names, root)` generalises
`extract_zip_files`, which becomes a wrapper with the converter's defaults.
`Limits`: `max_zip_bytes`, `max_entries` (files of any kind), `max_files`
(code files read), `max_file_bytes`, `max_total_bytes` (code text),
`max_declared_bytes` (every entry's declared uncompressed size), extensions.
`names` is every non-directory entry after the root prefix is stripped (what
the manifest rule compares against); `root` the prefix without its slash. The
checker's limits: 2 MB zip, 50 files, 10 MB declared uncompressed, 2 MB of code
text, 1 MB a file. Same refusals as today (traversal, links, passwords,
unknown compression, lying headers, damage), each a one-sentence message.

### Endpoints (`main.py`)

- `POST /checker/check` — JSON `{files: [{name, content}]}`: ≤ 50 files, safe
  relative names, code extensions only, ≤ 2 MB of text (the default body cap).
  Paste mode: `all_names=None`.
- `POST /checker/check/zip` — multipart `file`: body cap 2.1 MB
  (`_BODY_LIMITS`), extracted in memory, `all_names` = the zip's names.
- Both: per-IP `rate_limit.checker_limiter` (30 an hour, `RL_CHECKER_MAX` /
  `RL_CHECKER_WINDOW`), 429 `{"error": "rate_limited", "message": "You've run
  30 checks in the last hour. Try again in N minutes."}`; the check runs in a
  worker thread; nothing of the request is logged or stored; the counters
  `checks`, `checks:<mode>` and `rule:<id>` (once per check per rule) are
  bumped after the result is built.
- `POST /checker/cta` — `{target: "fix" | "convert" | "generate"}` → bumps
  `cta:<target>`. Same limiter family as the analytics events.
- `GET /admin/checker` — `{checks, by_mode, rules: [{id, title, severity,
  count}] (every rule, zero included), cta: {fix, convert, generate}}`, behind
  `_require_admin`.

### Counters (`checker_stats.py`, table `checker_stats`)

`key` (primary) → `count`. `bump(db, keys)` is one `UPDATE … SET count = count
+ ? WHERE key = ?` per key and an INSERT when no row matched (an IntegrityError
from a racing insert falls back to the UPDATE). `snapshot(db)` returns the map.
Nothing else is written: no code, no file names, no IP.

## Frontend

- Route `/fivem-script-checker` in `PUBLIC_PATHS`, `ROUTE_SEO` (title "Free
  FiveM Script Checker for QBCore, ESX and Qbox", a ≤ 160-character
  description), `vercel.json`'s prerender rewrite, `public/sitemap.xml`, and the
  footer's Product column ("Script checker"). Prerendered like the landing
  pages: the whole page, rules list included, is in the HTML.
- `pages/ScriptChecker.tsx`: header (eyebrow, h1, lead), a mode switch (Paste
  files / Upload a zip), the input, a Check button, results, the CTA, then the
  static sections: how it works, every rule with its one-line explanation,
  what it does not check, and the related landing pages.
  - Paste: a list of file rows (name input + textarea), starting with one
    `fxmanifest.lua` row; "Add file"; a name must be a relative path with a code
    extension.
  - Zip: one file input (`.zip`, ≤ 2 MB), checked in the browser first
    (size, extension) with the same sentences the server uses.
  - Results: "Framework: X · N errors · M warnings" or "No issues found by these
    checks" (never a claim of correctness), findings grouped by file with
    severity pill, `file:line`, why, fix. Then the CTA card: "Fix or convert it
    with RPForge" with two links — Fix my script (`/scriptforge?mode=fix`) and
    Convert (`/scriptforge?mode=convert`) — each posting `POST /checker/cta`
    on click. The user's files are never sent anywhere by the CTA.
  - Errors (rate limit, zip refusal, network) render inline under the button;
    no toast, so no file name reaches the admin journey log.
- `lib/scriptChecker.ts` (pure): limits, `CODE_EXTENSIONS`, `fileProblem(name,
  size)`, `zipProblem(file)`, `groupFindings(result)`, `summaryText(result)`,
  `errorMessage(status, body)`; `lib/checkerRules.ts`: the rule list copy (id,
  title, explanation) the page renders; `lib/checkerApi.ts`: the three calls.
- Admin: tab "Checker" (`components/admin/CheckerTab.tsx`): checks run by
  mode, rule counts as a table, CTA clicks.

## Tests

Backend `tests/test_script_checker.py`: for every rule a positive and a
negative resource (`RulePairTest` iterates `RULES` and fails on a rule without
both); zip refusals (traversal, over 2 MB, 51 files, a declared total over
10 MB, a header that lies) through the endpoint as 400/413 with one sentence;
the rate limit (31st call a 429 with the friendly message, limiter reset in
`setUp`); the AI client (`ai_generator._anthropic_client` set to a Mock and
`ai_generator._client` the local-model httpx client) untouched after a check,
and `script_checker` importing nothing from `ai_generator`; counters after a
check (`checks`, `rule:<id>` once per check, no other table grows); the admin
endpoint behind the session; the frontend rule copy's ids equal to `RULES`;
`tests/test_zip_uploads.py` keeps passing on the wrapper.

Frontend `tests/scriptChecker.test.mjs`: `fileProblem`, `zipProblem`,
`groupFindings`, `summaryText` ("No issues found by these checks" with no
findings, never "100%"), `errorMessage` for 429/400/413/network; the rule
copy against `backend/script_checker.py`'s ids; the page copy free of hype
words. `routes.test.mjs` already ties the route to vercel.json, the sitemap and
App.tsx.

## Bounds (added 2026-11-18)

The security review of 2026-11-18 (finding 6) found that one anonymous request could occupy the server.
Since then a check is bounded in what it costs and says — `script_checker.py`'s constants are the numbers:

- each rule lists its first `MAX_FINDINGS_PER_RULE` findings; the counts are what was found and a note says
  how many are not listed;
- the manifest's first `MAX_MANIFEST_ENTRIES` path entries and the page's first `MAX_PAGE_REFS` assets are
  judged, with a note when there were more;
- `check()` stops `CHECK_BUDGET_SECONDS` after it started, with a note and what it had found;
- patterns are built once and never matched by backtracking (`_glob_matcher`, `_slow_match`); the HTML
  readers and `Manifest.role_of` read their input once;
- checks run one at a time (`main.CHECKER_SLOTS`); one that waits `CHECKER_WAIT_SECONDS` for its turn is
  answered 503 `busy`;
- text that is not valid UTF-8 (a lone surrogate) is a 400 `bad_input`.

Nothing a rule decides changed: the 20 calibration resources give byte for byte the results they gave.

## Out of scope

Saving results, sharing links, the taint rules, NUI contract rules that need
tree-sitter, selene, the FXServer boot, Bulgarian copy.
