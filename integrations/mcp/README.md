# rpforge-mcp

An MCP server that runs the free [RPForge Script Checker](https://www.rpforge.co/fivem-script-checker) on a FiveM resource folder, from Claude Code, Cursor or any other MCP client.

The checker reads a resource's manifest and its Lua, JavaScript, TypeScript, HTML, JSON and SQL files, and reports problems by file and line: a manifest FXServer will not load, Lua that does not compile, NUI files the manifest does not list, code for two frameworks mixed together, code that loads and runs text from the internet, and more. Each finding comes with a hint on how to fix it.

It is a static check: the code is read, never run, and it is not stored. A resource with no findings can still have bugs or security problems. A clean result is not a security guarantee.

## Install

Needs Node.js 18 or newer.

Claude Code:

```sh
claude mcp add rpforge -- npx -y rpforge-mcp
```

Cursor and other MCP clients: add the server to the client's `mcp.json` (in Cursor, `.cursor/mcp.json` in a project or `~/.cursor/mcp.json` for all of them):

```json
{
  "mcpServers": {
    "rpforge": {
      "command": "npx",
      "args": ["-y", "rpforge-mcp"]
    }
  }
}
```

Then ask your assistant to check a resource, for example "check resources/[shops]/corner_shop with rpforge".

## Tools

| Tool | Input | What it does |
| --- | --- | --- |
| `check_resource` | `path`, `framework` (optional) | Checks one resource folder: the folder that holds `fxmanifest.lua`. |
| `check_code` | `filename`, `content`, `framework` (optional) | Checks the text of one file. `filename` is its path inside the resource, such as `client/main.lua` or `fxmanifest.lua`. |
| `list_rules` | none | Lists the checker's rules: id, severity, what each catches and how to fix it. |

`framework` is `auto` (the default: the checker works it out from the files), `qbcore`, `qbox`, `esx` or `standalone`.

The answer starts with the counts, then lists the findings file by file:

```text
RPForge Script Checker: 1 error, 0 warnings, 0 info (framework: QBCore).
Checked 7 files in /home/me/server/resources/[shops]/corner_shop.

fxmanifest.lua:2 [error] manifest-game-invalid — game 'gtav' is not a valid FiveM game name — use 'gta5'. Hint: Use game 'gta5' for FiveM.

Not sent (5):
- .env (environment file)
- server.cfg (server config)
- 3 files of types the checker does not read: README.md, html/logo.png, html/style.css

Static check only: the code was not run and is not stored. A clean result is not a security guarantee.
```

Each tool also returns the checker's JSON answer as `structuredContent`. For `check_resource` it also holds the files that were sent and, of the ones that were not, the same ones the text names (`skipped`), with how many there were in all (`skipped_total`) and of each kind (`skipped_by_reason`).

## What is sent

Each check makes one request to the RPForge checker (`https://rpforge.onrender.com`, or `RPFORGE_API_URL`) with:

- each file's path and its text: `fxmanifest.lua` or `__resource.lua`, and the `.lua`, `.js`, `.ts`, `.html`, `.json` and `.sql` files. `check_resource` sends the paths under the resource folder's own name (`corner_shop/client/main.lua`), which is how the checker learns what the resource is called; nothing of the path above that folder is sent;
- the framework, `auto` unless you pick one;
- the client's name, `mcp`, and this package's version.

Nothing else: no account, no folder path outside the resource, no usage data. The package collects no telemetry and makes no request you did not ask for.

Files are sent as they are (text that is not UTF-8 is read as windows-1252). Anything written in them, such as a Discord webhook URL in `config.lua`, goes with them: take it out first if it should not leave your machine.

## What is never sent

- `server.cfg`, in any folder
- `.env` and `.env.*` files
- `*.key` and `*.pem` files
- any file that names `sv_licenseKey` or `rcon_password` anywhere but in a `GetConvar` read — `set rcon_password …`, `SetConvar('sv_licenseKey', …)`, a table key, a comment — and any file that holds a `cfxk_` license key. A file that only reads them with `GetConvar('sv_licenseKey', …)` is sent.
- the `node_modules`, `.git` and `stream` folders, which are not even read. A `dist` folder is read like any other: a manifest can run a built script from it.
- links (not followed), UTF-16 and binary files, files and folders with a control character, `===`, `:` or `\` in their name, and every other file type: images, sounds, models, `.md`, `.cfg` and so on

`check_resource` says what it did not send and why: up to ten names of each kind, and how many more there are. `check_code` refuses a file named like a secret, or one with such content, and sends nothing.

## Limits

- One resource per check: the folder that holds `fxmanifest.lua`. A folder with no `fxmanifest.lua` (or `__resource.lua`) at its top is refused, and no file in it is read. When its subfolders hold resources (a `resources/` folder), the answer says so; check them one at a time.
- Up to 50 files and 2 MB of code per check. A resource over that is told it is too large for one check; its files can still be checked one at a time with `check_code`. A file over 1 MB is not sent and is listed as such.
- The limits are checked before anything is sent.

## Rate limit

The free checker takes a limited number of checks an hour from one IP address (currently 30), counted together with the checker on rpforge.co. Past that, the tool answers with how long to wait.

## Configuration

`RPFORGE_API_URL` sets the checker's address (default `https://rpforge.onrender.com`), for example to try a local backend:

```sh
claude mcp add rpforge -e RPFORGE_API_URL=http://localhost:8000 -- npx -y rpforge-mcp
```

In an `mcp.json`, put it under `"env": { "RPFORGE_API_URL": "http://localhost:8000" }` next to `"args"`.

## Development

The package lives in `integrations/mcp` of the RPForge repository and shares `integrations/checker-client` (file collection and the API client) with other integrations. From `integrations/`:

```sh
npm install
npm run build
npm test
```

The build (`esbuild.mjs`) bundles the server and everything it needs into one file, `dist/index.js`: the published package has no dependencies, so what `npx` runs is exactly what was built and tested. The licenses of the bundled packages are in `dist/THIRD-PARTY-NOTICES.txt`.

`npm run smoke` in `integrations/mcp` starts the built server over stdio, the way an MCP client does, against a local stand-in for the API. To test the package as it would be installed, pack it and pass the installed file: `npm pack`, install the `.tgz` in an empty folder, then `node scripts/smoke.mjs <that folder>/node_modules/rpforge-mcp/dist/index.js`.

To try the tools by hand, build, then run the MCP Inspector from `integrations/mcp`:

```sh
npx @modelcontextprotocol/inspector node dist/index.js
```

Connect, open Tools and choose List Tools: it shows `check_resource`, `check_code` and `list_rules`. Set `RPFORGE_API_URL` in the Inspector's environment fields to point the calls at a local backend.

## License

MIT
