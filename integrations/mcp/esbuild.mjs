// Builds the package: one file, dist/index.js, with no runtime dependency.
//
// The server, @rpforge/checker-client (read from its TypeScript source), the
// MCP SDK and zod are bundled into one ES module, as the editor extension is.
// Until 2026-11-20 the package listed the SDK and zod with caret ranges and
// the tarball carried no lock, so `npx -y rpforge-mcp` ran whatever versions
// were newest that day — code nobody here had tested. What a user runs now is
// exactly what was built and smoke-tested; the versions are the ones in
// integrations/package-lock.json.
//
// The licenses of everything bundled go into dist/THIRD-PARTY-NOTICES.txt,
// which is published with it.
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import * as esbuild from "esbuild";

const here = dirname(fileURLToPath(import.meta.url));
/** Licenses a bundled package may have: each only asks that its notice travels with the code. */
const ALLOWED_LICENSES = new Set(["MIT", "ISC", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "0BSD"]);

const result = await esbuild.build({
  absWorkingDir: here,
  entryPoints: ["src/index.ts"],
  bundle: true,
  outfile: "dist/index.js",
  platform: "node",
  format: "esm",
  target: "node18",
  alias: { "#checker-client": "../checker-client/src/index.ts" },
  // Bundled CommonJS packages reach Node's own modules through require().
  banner: {
    js: 'import { createRequire as rpforgeCreateRequire } from "node:module";\nconst require = rpforgeCreateRequire(import.meta.url);',
  },
  metafile: true,
  legalComments: "none",
  logLevel: "info",
});

/** node_modules/<name> or node_modules/@scope/<name> → the package's folder, for every bundled file. */
function packageDirs(inputs) {
  const dirs = new Set();
  for (const input of inputs) {
    const at = input.lastIndexOf("node_modules/");
    if (at === -1) continue;
    const rest = input.slice(at + "node_modules/".length).split("/");
    const name = rest[0].startsWith("@") ? `${rest[0]}/${rest[1]}` : rest[0];
    dirs.add(join(here, input.slice(0, at), "node_modules", name));
  }
  return [...dirs].sort();
}

const notices = [
  "rpforge-mcp bundles the packages below in dist/index.js. Each is used under its own license, reproduced here.",
];
for (const dir of packageDirs(Object.keys(result.metafile.inputs))) {
  const pkg = JSON.parse(readFileSync(join(dir, "package.json"), "utf8"));
  if (!ALLOWED_LICENSES.has(pkg.license)) {
    throw new Error(`${pkg.name}@${pkg.version} is licensed ${pkg.license}: decide whether it may be bundled, then add it to ALLOWED_LICENSES.`);
  }
  const file = readdirSync(dir).find((name) => /^licen[cs]e(\.(md|txt))?$/i.test(name));
  if (!file || !existsSync(join(dir, file))) throw new Error(`${pkg.name}@${pkg.version} has no LICENSE file to reproduce.`);
  notices.push(
    "",
    "=".repeat(78),
    `${pkg.name} ${pkg.version} (${pkg.license})`,
    "=".repeat(78),
    "",
    readFileSync(join(dir, file), "utf8").trim(),
  );
}
writeFileSync(join(here, "dist", "THIRD-PARTY-NOTICES.txt"), `${notices.join("\n")}\n`);
