import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { CLIENT_VERSION, formatBytes } from "../src/index.js";

describe("formatBytes", () => {
  it("rounds up, so a size over a limit never reads as the limit", () => {
    expect(formatBytes(999)).toBe("999 bytes");
    expect(formatBytes(1_000)).toBe("1 KB");
    expect(formatBytes(1_001)).toBe("2 KB");
    expect(formatBytes(1_000_000)).toBe("1 MB");
    expect(formatBytes(1_000_001)).toBe("1.1 MB");
    expect(formatBytes(2_000_000)).toBe("2 MB");
    expect(formatBytes(2_000_001)).toBe("2.1 MB");
  });
});

describe("CLIENT_VERSION", () => {
  it("is package.json's version", () => {
    const pkg = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8")) as { version: string };
    expect(CLIENT_VERSION).toBe(pkg.version);
  });
});
