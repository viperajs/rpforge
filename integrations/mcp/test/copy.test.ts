// What the package says about itself: no claim the checker cannot back,
// no AI, no vendor names, and the package fields the owner publishes with.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { DEFAULT_BASE_URL, SKIPPED_FOLDERS } from "#checker-client";

import { INSTRUCTIONS, TOOL_DESCRIPTIONS } from "../src/server.js";
import { NAMED_PER_REASON, STATIC_ONLY } from "../src/format.js";
import { VERSION } from "../src/version.js";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const pkg = JSON.parse(read("../package.json")) as Record<string, unknown>;
const README = read("../README.md");

const COPY: Record<string, string> = {
  README,
  INSTRUCTIONS,
  STATIC_ONLY,
  ...TOOL_DESCRIPTIONS,
  description: String(pkg.description),
};

const BANNED: [string, RegExp][] = [
  ["AI checker", /\bAI checker\b/i],
  ["AI", /\bAI\b/],
  ["safe", /\bsafe(ly|ty)?\b/i],
  ["verified", /\bverified\b/i],
  ["guaranteed", /\bguaranteed\b/i],
  ["vendor", /\b(anthropic|openai|gpt|gemini|vercel|onrender|render\.com|cloudflare)\b/i],
];

describe("copy", () => {
  for (const [where, text] of Object.entries(COPY)) {
    for (const [word, pattern] of BANNED) {
      it(`${where} never says ${word}`, () => {
        // The API's address is where it is; nothing else may name a vendor.
        expect(text.split(DEFAULT_BASE_URL).join("").match(pattern)).toBeNull();
      });
    }
  }

  it("the README names the default address, the client's own, and never the website's for the API", () => {
    expect(README).toContain(`the RPForge checker (\`${DEFAULT_BASE_URL}\`, or \`RPFORGE_API_URL\`)`);
    expect(README).toContain(`(default \`${DEFAULT_BASE_URL}\`)`);
    expect(README.split(DEFAULT_BASE_URL)).toHaveLength(3);
    // www.rpforge.co is the checker's page, never an API address
    for (const [url] of README.matchAll(/https:\/\/www\.rpforge\.co[^\s)`]*/g)) {
      expect(url).toBe("https://www.rpforge.co/fivem-script-checker");
    }
  });

  it("names the folders that are not read, and says a dist folder is", () => {
    expect(SKIPPED_FOLDERS).toEqual(["node_modules", ".git", "stream"]);
    const folders = "node_modules, .git and stream folders";
    expect(TOOL_DESCRIPTIONS.check_resource).toContain(folders);
    expect(README).toContain("the `node_modules`, `.git` and `stream` folders, which are not even read");
    expect(README).toContain("A `dist` folder is read like any other");
    for (const text of Object.values(COPY)) expect(text).not.toMatch(/`?dist`? and `?stream`? folders/);
  });

  it("says a file is kept back for naming either convar outside a GetConvar read, never only for setting it", () => {
    for (const text of [README, TOOL_DESCRIPTIONS.check_resource, TOOL_DESCRIPTIONS.check_code]) {
      expect(text).not.toMatch(/\bsets? (`?sv_licenseKey`?|either value)/);
      expect(text).toMatch(/names `?sv_licenseKey`? or `?rcon_password`? anywhere but in a `?GetConvar`? read/);
      expect(text).toMatch(/holds a `?cfxk_`? license key/);
    }
  });

  it("does not promise a list of every file that was not sent", () => {
    for (const text of Object.values(COPY)) expect(text).not.toMatch(/lists every file/i);
    expect(NAMED_PER_REASON).toBe(10);
    expect(README).toContain("up to ten names of each kind, and how many more there are");
    expect(README).toContain("`skipped_total`");
    expect(README).toContain("`skipped_by_reason`");
  });

  it("says a folder with no manifest is refused unread", () => {
    expect(TOOL_DESCRIPTIONS.check_resource).toContain("A folder with no fxmanifest.lua at its top is refused and nothing in it is read.");
    expect(README).toMatch(/A folder with no `fxmanifest\.lua` \(or `__resource\.lua`\) at its top is refused, and no file in it is read\./);
  });

  it("the README shows both install commands and the Inspector", () => {
    expect(README).toContain("claude mcp add rpforge -- npx -y rpforge-mcp");
    expect(README).toContain('"command": "npx"');
    expect(README).toContain('"args": ["-y", "rpforge-mcp"]');
    expect(README).toContain("npx @modelcontextprotocol/inspector node dist/index.js");
  });
});

describe("package.json", () => {
  it("publishes rpforge-mcp with its bin, a files whitelist and MIT", () => {
    expect(pkg.name).toBe("rpforge-mcp");
    expect(pkg.version).toBe(VERSION);
    expect(pkg.license).toBe("MIT");
    expect(pkg.bin).toEqual({ "rpforge-mcp": "dist/index.js" });
    expect(pkg.files).toEqual(["dist/**/*.js", "README.md", "LICENSE"]);
    expect(pkg.private).toBeUndefined();
    expect(read("../LICENSE")).toContain("MIT License");
  });

  it("has no runtime dependency beyond the MCP SDK and zod", () => {
    expect(Object.keys(pkg.dependencies as object).sort()).toEqual(["@modelcontextprotocol/sdk", "zod"]);
  });
});
