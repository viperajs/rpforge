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

fxmanifest.lua:2 [error] manifest-game-invalid — game 'gtav' is not a game FXServer knows. Hint: Use game 'gta5' for FiveM.

Not sent (4):
- .env (environment file)
- server.cfg (server config)
- 2 files of types the checker does not read: README.md, html/logo.png

Static check only: the code was not run and is not stored. A clean result is not a security guarantee.
```

Each tool also returns the checker's JSON answer as `structuredContent` (for `check_resource`, with the files it sent and the ones it did not).

## What is sent

Each check makes one request to the RPForge checker (`https://www.rpforge.co`, or `RPFORGE_API_URL`) with:

- each file's path inside the resource and its text: `fxmanifest.lua` or `__resource.lua`, and the `.lua`, `.js`, `.ts`, `.html`, `.json` and `.sql` files;
- the framework, `auto` unless you pick one;
- the client's name, `mcp`, and this package's version.

Nothing else: no account, no folder path outside the resource, no usage data. The package collects no telemetry and makes no request you did not ask for.

Files are sent as they are. Anything written in them, such as a Discord webhook URL in `config.lua`, goes with them: take it out first if it should not leave your machine.

## What is never sent

- `server.cfg`, in any folder
- `.env` and `.env.*` files
- `*.key` and `*.pem` files
- any file that sets `sv_licenseKey` or `rcon_password`, such as `set rcon_password …` or `SetConvar('sv_licenseKey', …)`. A file that only reads them with `GetConvar` is sent.
- the `node_modules`, `.git`, `dist` and `stream` folders, which are not even read
- links (not followed), files that are not UTF-8 text, and every other file type: images, sounds, models, `.md`, `.cfg` and so on

`check_resource` lists every file it did not send, with the reason. `check_code` refuses a file named like a secret, or one that sets either value, and sends nothing.

## Limits

- One resource per check: the folder that holds `fxmanifest.lua`. A folder with no manifest of its own whose subfolders hold resources (a `resources/` folder) is refused; check them one at a time.
- Up to 50 files and 2 MB of code per check. A file over 1 MB is not sent and is listed as such.
- The limits are checked before anything is sent.

## Rate limit

The free checker takes a limited number of checks an hour from one IP address (currently 30), counted together with the checker on rpforge.co. Past that, the tool answers with how long to wait.

## Configuration

`RPFORGE_API_URL` sets the checker's address (default `https://www.rpforge.co`), for example to try a local backend:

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

`npm run smoke` in `integrations/mcp` starts the built server over stdio, the way an MCP client does, against a local stand-in for the API.

To try the tools by hand, build, then run the MCP Inspector from `integrations/mcp`:

```sh
npx @modelcontextprotocol/inspector node dist/index.js
```

Connect, open Tools and choose List Tools: it shows `check_resource`, `check_code` and `list_rules`. Set `RPFORGE_API_URL` in the Inspector's environment fields to point the calls at a local backend.

## License

MIT
