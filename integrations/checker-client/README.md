# @rpforge/checker-client

Shared by the RPForge integrations (`rpforge-mcp`, the editor extension): reads one FiveM resource folder and runs the free RPForge Script Checker API on it. Private, not published on its own: `rpforge-mcp` compiles it into its own `dist/checker-client`, and a bundler can take `src/index.ts` directly.

Pure Node 18+: `node:fs/promises`, `node:path`, the global `fetch`, `AbortController`, `TextDecoder`. No runtime dependencies, no top-level await and no `import.meta` in `src/` (so a CommonJS bundle works).

## API

```ts
import { collectResource, check, listRules } from "@rpforge/checker-client";

const resource = await collectResource("resources/[shops]/corner_shop");
// resource.files:   [{ path: "fxmanifest.lua", content: "…" }, …]   POSIX paths, text as on disk (a BOM dropped)
// resource.skipped: [{ path: "server.cfg", reason: "secret", detail: "server config" }, …]

const result = await check(resource.files, { framework: "auto", client: "mcp", clientVersion: "0.1.0" });
// result.summary  { errors, warnings, info }
// result.findings [{ ruleId, severity: "error" | "warning" | "info", file, line (1-based), column, message, hint, docsUrl }]
// result.raw      the API's JSON

const { rules } = await listRules();
```

- `collectResource(dir)` reads `fxmanifest.lua` / `__resource.lua` and the `.lua .js .ts .html .json .sql` files. It never reads `node_modules`, `.git`, `dist` or `stream` folders (at any depth), never follows links, skips files that are not UTF-8 or are over 1 MB, and never returns `server.cfg`, `.env` / `.env.*`, `*.key`, `*.pem` or a file that sets `sv_licenseKey` / `rcon_password`. Everything left out is in `skipped` with its reason.
- `checkLimits(files)` throws `CheckerLimitError` past 50 files or 2 MB of code (or 1 MB a file); `check` runs it before sending, and refuses a request body over 4 MB. A folder that holds several resources is refused by `collectResource`. The messages tell the user to check one resource at a time.
- `secretReason(path, content?)` says why a file must not be sent, for callers that build `files` themselves (an editor's unsaved buffers).
- Base URL: the `baseUrl` option, else env `RPFORGE_API_URL`, else `https://www.rpforge.co`. Calls `POST /api/v1/check` and `GET /api/v1/rules`.
- Errors all extend `CheckerError` (`code`, `message` written for people): `CheckerLimitError` (nothing was sent), `CheckerRateLimitError` (429, or 503 busy; `retryAfterSeconds` from Retry-After), `CheckerApiError` (`status`, the API's own `code` and message), `CheckerNetworkError` (`network`, `timeout`, `aborted`).

A request carries the files, the framework, and `client` / `client_version` when given. Nothing else.

## Tests

From `integrations/`: `npm test`. The fixture resource in `test/fixtures/sample_resource` is completed at test time (`test/fixture.ts`) with a `server.cfg`, `.env` files, keys and folders that must not be sent, so no secret-looking file is committed.
