import { describe, expect, it } from "vitest";

import { CheckerNetworkError, CheckerRateLimitError, type Finding } from "#checker-client";
import { errorReport, findingLine, skippedLines } from "../src/format.js";

const base: Finding = {
  ruleId: "lua-syntax-error",
  severity: "error",
  file: "client/main.lua",
  line: 12,
  column: null,
  message: "'end' expected near <eof>",
  hint: "Close the block",
  docsUrl: null,
};

describe("findingLine", () => {
  it("is file:line [severity] rule_id — message. Hint: …", () => {
    expect(findingLine(base)).toBe("client/main.lua:12 [error] lua-syntax-error — 'end' expected near <eof>. Hint: Close the block.");
  });

  it("never doubles a period and keeps one line", () => {
    expect(findingLine({ ...base, message: "Done.\n  Really done.", hint: "Fix it." })).toBe(
      "client/main.lua:12 [error] lua-syntax-error — Done. Really done. Hint: Fix it.",
    );
    expect(findingLine({ ...base, message: "a long message…", hint: null })).toBe(
      "client/main.lua:12 [error] lua-syntax-error — a long message…",
    );
  });

  it("names the file alone, or the resource, when there is no line", () => {
    expect(findingLine({ ...base, line: null })).toMatch(/^client\/main\.lua \[error\]/);
    expect(findingLine({ ...base, file: null, line: null })).toMatch(/^\(resource\) \[error\]/);
  });
});

describe("skippedLines", () => {
  it("names at most ten other files and counts the rest", () => {
    const others = Array.from({ length: 13 }, (_, i) => ({ path: `img/${i}.png`, reason: "file-type" as const, detail: "" }));
    const lines = skippedLines(others);
    expect(lines[0]).toBe("Not sent (13):");
    expect(lines[1]).toMatch(/^- 13 files of types the checker does not read: img\/0\.png, .*img\/9\.png and 3 more$/);
  });

  it("is empty when everything was sent", () => {
    expect(skippedLines([])).toEqual([]);
  });
});

describe("errorReport", () => {
  it("says the checker is busy and when to try again", () => {
    const busy = new CheckerRateLimitError("busy", 503, "The checker is busy.", 60);
    expect(errorReport(busy)).toEqual({
      code: "busy",
      message: "The RPForge checker did not run this check: The checker is busy. Try again in 1 minute.",
      status: 503,
      retry_after_seconds: 60,
    });
  });

  it("passes a timeout's own words", () => {
    const err = new CheckerNetworkError("timeout", "The RPForge checker at https://x.test did not answer within 60 seconds. Try again in a minute.");
    expect(errorReport(err).message).toBe(
      "Check not run: The RPForge checker at https://x.test did not answer within 60 seconds. Try again in a minute.",
    );
  });

  it("words anything else", () => {
    expect(errorReport(new Error("boom"))).toEqual({ code: "internal", message: "Check not run: boom." });
  });
});
