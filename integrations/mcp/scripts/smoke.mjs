// Starts the built server (dist/index.js, or the entry given as the first
// argument, e.g. an installed package's bin) over stdio the way an MCP client
// does, against a local stand-in for the checker API, and checks the three
// tools end to end. Needs `npm run build` first; nothing leaves the machine.
// Runs on every Node the package supports (CI runs it on Node 18).
import assert from "node:assert/strict";
import { mkdtemp, mkdir, rm, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";

const here = dirname(fileURLToPath(import.meta.url));
const entry = process.argv[2] ? resolve(process.argv[2]) : join(here, "..", "dist", "index.js");

const requests = [];
const api = createServer((req, res) => {
  let body = "";
  req.on("data", (chunk) => (body += chunk));
  req.on("end", () => {
    requests.push({ method: req.method, url: req.url, body });
    res.setHeader("content-type", "application/json");
    if (req.method === "GET" && req.url === "/api/v1/rules") {
      res.end(JSON.stringify([{ rule_id: "manifest-game-invalid", severity: "error", title: "game is not gta5", description: "FXServer does not load it.", hint: "Use game 'gta5'.", docs_url: null }]));
      return;
    }
    if (req.method === "POST" && req.url === "/api/v1/check") {
      const files = JSON.parse(body).files;
      res.end(JSON.stringify({
        checker_version: "1.0.0", rules_version: "000000000000", framework: "Unknown",
        summary: { errors: 1, warnings: 0, info: 0 },
        findings: [{ rule_id: "manifest-game-invalid", severity: "error", file: files[0].path, line: 2, column: null, message: "game 'gtav' is not a game FXServer knows", hint: "Use game 'gta5'.", docs_url: null }],
        notes: [],
      }));
      return;
    }
    res.statusCode = 404;
    res.end(JSON.stringify({ error: { code: "not_found", message: "Not found." } }));
  });
});
await new Promise((ok) => api.listen(0, "127.0.0.1", ok));
const base = `http://127.0.0.1:${api.address().port}`;

const folder = await mkdtemp(join(tmpdir(), "rpforge-smoke-"));
const resource = join(folder, "smoke_resource");
await mkdir(resource);
await writeFile(join(resource, "fxmanifest.lua"), "fx_version 'cerulean'\ngame 'gtav'\n");
await writeFile(join(resource, "server.cfg"), 'sv_licenseKey "smoke-placeholder"\n');
await writeFile(join(resource, ".env"), "SMOKE=smoke-placeholder\n");

const transport = new StdioClientTransport({
  command: process.execPath,
  args: [entry],
  env: { ...process.env, RPFORGE_API_URL: base },
  stderr: "inherit",
});
const client = new Client({ name: "rpforge-smoke", version: "0.0.0" });
try {
  await client.connect(transport);
  const { tools } = await client.listTools();
  assert.deepEqual(tools.map((t) => t.name).sort(), ["check_code", "check_resource", "list_rules"]);

  const res = await client.callTool({ name: "check_resource", arguments: { path: resource } });
  const text = res.content[0].text;
  assert.equal(res.isError, undefined, text);
  assert.match(text, /^RPForge Script Checker: 1 error, 0 warnings, 0 info/);
  assert.match(text, /fxmanifest\.lua:2 \[error\] manifest-game-invalid — game 'gtav' is not a game FXServer knows\. Hint: Use game 'gta5'\./);
  assert.match(text, /- server\.cfg \(server config\)/);
  assert.match(text, /- \.env \(environment file\)/);
  const sent = JSON.parse(requests.at(-1).body);
  assert.deepEqual(sent.files.map((f) => f.path), ["fxmanifest.lua"]);
  assert.equal(sent.client, "mcp");
  assert.ok(!requests.at(-1).body.includes("smoke-placeholder"));

  const one = await client.callTool({ name: "check_code", arguments: { filename: "fxmanifest.lua", content: "fx_version 'cerulean'\ngame 'gtav'\n" } });
  assert.match(one.content[0].text, /Checked fxmanifest\.lua\./);

  const rules = await client.callTool({ name: "list_rules", arguments: {} });
  assert.match(rules.content[0].text, /manifest-game-invalid \[error\] — game is not gta5/);
  console.log(`smoke ok on Node ${process.versions.node}: ${tools.length} tools, ${requests.length} API requests`);
} finally {
  await client.close();
  api.close();
  await rm(folder, { recursive: true, force: true });
}
