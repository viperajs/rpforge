// What the package says about itself: no claim the checker cannot back,
// no AI, no vendor names, and the package fields the owner publishes with.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { INSTRUCTIONS, TOOL_DESCRIPTIONS } from "../src/server.js";
import { STATIC_ONLY } from "../src/format.js";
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
        expect(text.match(pattern)).toBeNull();
      });
    }
  }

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
