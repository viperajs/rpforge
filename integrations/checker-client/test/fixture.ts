// Builds a resource folder for the tests: the committed sample resource plus
// what must never be sent (server.cfg, .env files, keys, a file that sets the
// license key) and what is never read (node_modules, .git, dist, stream).
// The secret-looking files are written at test time, so none is committed;
// their values are placeholders.
import { cp, mkdir, mkdtemp, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const SAMPLE = join(dirname(fileURLToPath(import.meta.url)), "fixtures", "sample_resource");

/** Every path collectResource must send for the folder makeResource builds, in its order. */
export const SENT = [
  "fxmanifest.lua",
  "client/main.lua",
  "html/app.js",
  "html/index.html",
  "server/main.lua",
  "shared/types.ts",
  "sql/install.sql",
];

/** path → reason for what must not be sent. */
export const NOT_SENT: Record<string, string> = {
  ".env": "secret",
  ".env.local": "secret",
  ".git/": "folder",
  "README.md": "file-type",
  "server.cfg": "secret",
  "certs/server.key": "secret",
  "certs/server.pem": "secret",
  "client/latin1.lua": "not-utf8",
  "client/linked.lua": "symlink",
  "dist/": "folder",
  "html/big.js": "too-large",
  "html/logo.png": "file-type",
  "html/settings.json": "secret",
  "node_modules/": "folder",
  "server/license.lua": "secret",
  "stream/": "folder",
};

/** Text that must never appear in a request. */
export const SECRET_VALUES = ["fixture-license-placeholder", "fixture-rcon-placeholder", "FIXTURE_ENV_PLACEHOLDER"];

const temps: string[] = [];

async function put(root: string, path: string, content: string | Uint8Array): Promise<void> {
  const abs = join(root, ...path.split("/"));
  await mkdir(dirname(abs), { recursive: true });
  await writeFile(abs, content);
}

export async function tempDir(): Promise<string> {
  const dir = await mkdtemp(join(tmpdir(), "rpforge-checker-"));
  temps.push(dir);
  return dir;
}

export async function makeResource(): Promise<string> {
  const root = join(await tempDir(), "sample_resource");
  await cp(SAMPLE, root, { recursive: true });
  await put(root, "server.cfg", 'endpoint_add_tcp "0.0.0.0:30120"\nsv_licenseKey "fixture-license-placeholder"\nset rcon_password "fixture-rcon-placeholder"\n');
  await put(root, ".env", "RPFORGE_FIXTURE=FIXTURE_ENV_PLACEHOLDER\n");
  await put(root, ".env.local", "RPFORGE_FIXTURE=FIXTURE_ENV_PLACEHOLDER\n");
  await put(root, "certs/server.key", "FIXTURE_ENV_PLACEHOLDER\n");
  await put(root, "certs/server.pem", "FIXTURE_ENV_PLACEHOLDER\n");
  await put(root, "server/license.lua", "SetConvar('sv_licenseKey', 'fixture-license-placeholder')\n");
  await put(root, "html/settings.json", '{ "rcon_password": "fixture-rcon-placeholder" }\n');
  await put(root, "node_modules/left-pad/index.js", "module.exports = (s) => s;\n");
  await put(root, ".git/HEAD", "ref: refs/heads/main\n");
  await put(root, "dist/bundle.js", "console.log('built');\n");
  await put(root, "stream/car.ytd", "binary\n");
  await put(root, "client/latin1.lua", Uint8Array.from([0x2d, 0x2d, 0x20, 0x63, 0x61, 0x66, 0xe9, 0x0a]));
  await put(root, "html/big.js", `// ${"x".repeat(1_100_000)}\n`);
  await symlink(join(root, "server", "main.lua"), join(root, "client", "linked.lua"));
  return root;
}

export async function cleanUp(): Promise<void> {
  await Promise.all(temps.splice(0).map((dir) => rm(dir, { recursive: true, force: true })));
}
