# @rpforge/checker-client

Shared by the RPForge integrations (`rpforge-mcp`, the editor extension): reads one FiveM resource folder and runs the free RPForge Script Checker API on it. Private, not published on its own: `rpforge-mcp` compiles it into its own `dist/checker-client`, and a bundler can take `src/index.ts` directly.

Pure Node 18+: `node:fs/promises`, `node:path`, the global `fetch`, `AbortController`, `TextDecoder`. No runtime dependencies, no top-level await and no `import.meta` in `src/` (so a CommonJS bundle works).

## API

```ts
import { collectResource, check, listRules } from "@rpforge/checker-client";

const resource = await collectResource("resources/[shops]/corner_shop");
// resource.name:    "corner_shop"                                   the folder's name
// resource.files:   [{ path: "fxmanifest.lua", content: "…" }, …]   POSIX paths, text as on disk (a BOM dropped)
// resource.skipped: [{ path: "server.cfg", reason: "secret", detail: "server config" }, …]

const result = await check(resource.files, { framework: "auto", client: "mcp", clientVersion: "0.1.0", resourceName: resource.name });
// result.summary  { errors, warnings, info }
// result.findings [{ ruleId, severity: "error" | "warning" | "info", file, line (1-based), column, message, hint, docsUrl }]
// result.raw      the API's JSON

const { rules } = await listRules();
```

- `collectResource(dir)` reads `fxmanifest.lua` / `__resource.lua` and the `.lua .js .ts .html .json .sql` files. A folder with no manifest at its top is refused before any file is opened (`no_manifest`; `several_resources` when folders inside it have one). It never reads `node_modules`, `.git` or `stream` folders (at any depth) and never follows links. Text that is not UTF-8 is read as windows-1252; UTF-16 and binary files, files over 1 MB, and names the API refuses (a control character, `===`, `:` or `\`, a path over 300 characters) are skipped. It never returns `server.cfg`, `.env` / `.env.*`, `*.key`, `*.pem`, a file that names `sv_licenseKey` or `rcon_password` anywhere but in a `GetConvar` read, or a file that holds a `cfxk_` license key. Everything left out is in `skipped` with its reason.
- `checkLimits(files)` throws `CheckerLimitError` past 50 files or 2 MB of code (or 1 MB a file); `check` runs it before sending, and refuses a request body over 4 MB. `collectResource` counts the files before it reads them; one resource over a cap is told it is too large for one check, and only a folder that holds other resources is told to check one at a time.
- `check(files, { resourceName })` sends the paths under the folder's name (`corner_shop/fxmanifest.lua`), which is how the API learns the resource's name; the findings come back on the paths as given. The name is left out unless the files hold exactly one manifest, at the top.
- `secretReason(path, content?)` says why a file must not be sent, for callers that build `files` themselves (an editor's unsaved buffers).
- Base URL: the `baseUrl` option, else env `RPFORGE_API_URL`, else `https://rpforge.onrender.com` (`DEFAULT_BASE_URL`, the one place it is written). Calls `POST /api/v1/check` and `GET /api/v1/rules`. A 404 that is not the API's own `not_found` says there is no checker API at that address.
- Errors all extend `CheckerError` (`code`, `message` written for people): `CheckerLimitError` (nothing was sent), `CheckerRateLimitError` (429, or 503 busy; `retryAfterSeconds` from Retry-After), `CheckerApiError` (`status`, the API's own `code` and message), `CheckerNetworkError` (`network`, `timeout`, `aborted`).

A request carries the files, the framework, and `client` / `client_version` when given. Nothing else.

## Tests

From `integrations/`: `npm test`. The fixture resource in `test/fixtures/sample_resource` is completed at test time (`test/fixture.ts`) with a `server.cfg`, `.env` files, keys and folders that must not be sent, so no secret-looking file is committed. `test/fixtures/my_shop.json` is a resource the web checker's zip upload reports three errors in: `test/parity.test.ts` pins the request the client sends for it, and `backend/tests/test_checker_api.py` (`ClientParityTest`) checks that this request finds what the zip upload finds.
