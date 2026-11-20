import { readFileSync, readdirSync } from "node:fs";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  CheckerApiError,
  CheckerError,
  CheckerLimitError,
  CheckerNetworkError,
  CheckerRateLimitError,
  DEFAULT_BASE_URL,
  check,
  listRules,
  parseRetryAfter,
  resolveBaseUrl,
  tryAgainIn,
  type ResourceFile,
} from "../src/index.js";

const FILES: ResourceFile[] = [
  { path: "fxmanifest.lua", content: "fx_version 'cerulean'\ngame 'gtav'\n" },
  { path: "client/main.lua", content: "print('hi')\n" },
];

export const RESULT = {
  checker_version: "1.0.0",
  rules_version: "0123456789ab",
  framework: "QBCore",
  summary: { errors: 1, warnings: 1, info: 1 },
  findings: [
    {
      rule_id: "manifest-game-invalid",
      severity: "error",
      file: "fxmanifest.lua",
      line: 2,
      column: null,
      message: "game 'gtav' is not a game FXServer knows.",
      hint: "Use game 'gta5' for FiveM.",
      docs_url: "https://www.rpforge.co/fivem-script-checker#checker-rules",
    },
    {
      rule_id: "lua-package-library",
      severity: "warning",
      file: "client/main.lua",
      line: 1,
      column: null,
      message: "package.path is used",
      hint: "Use the module loader of a recent FXServer.",
      docs_url: "https://www.rpforge.co/fivem-script-checker#checker-rules",
    },
    {
      rule_id: "manifest-undeclared-dependency",
      severity: "info",
      file: null,
      line: null,
      column: null,
      message: "ox_lib is used but not listed as a dependency.",
      hint: null,
      docs_url: "https://www.rpforge.co/fivem-script-checker#checker-rules",
    },
  ],
  notes: ["No rule uses the framework hint yet."],
};

interface Call {
  url: string;
  init: RequestInit;
}

function fakeFetch(status: number, body: unknown, headers: Record<string, string> = {}) {
  const calls: Call[] = [];
  const fn = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    calls.push({ url: String(url), init: init ?? {} });
    const text = typeof body === "string" ? body : JSON.stringify(body);
    return new Response(text, { status, headers: { "content-type": "application/json", ...headers } });
  });
  return { fetch: fn as unknown as typeof fetch, calls };
}

async function rejection(promise: Promise<unknown>): Promise<unknown> {
  return promise.then(
    () => {
      throw new Error("expected a rejection");
    },
    (e: unknown) => e,
  );
}

let savedEnv: string | undefined;
beforeEach(() => {
  savedEnv = process.env.RPFORGE_API_URL;
  delete process.env.RPFORGE_API_URL;
});
afterEach(() => {
  if (savedEnv === undefined) delete process.env.RPFORGE_API_URL;
  else process.env.RPFORGE_API_URL = savedEnv;
});

describe("resolveBaseUrl", () => {
  it("defaults to the address that serves /api/v1", () => {
    // decided 2026-11-20: www.rpforge.co answers 404 for /api/v1
    expect(DEFAULT_BASE_URL).toBe("https://rpforge.onrender.com");
    expect(resolveBaseUrl()).toBe(DEFAULT_BASE_URL);
  });

  it("names the default in one place", () => {
    const src = (name: string) => readFileSync(new URL(`../src/${name}`, import.meta.url), "utf8");
    const host = new URL(DEFAULT_BASE_URL).host;
    for (const name of readdirSync(new URL("../src/", import.meta.url))) {
      const mentions = src(name).split(host).length - 1;
      expect(mentions, `${name} names ${host}`).toBe(name === "api.ts" ? 1 : 0);
      expect(src(name), `${name} names the old default`).not.toContain("www.rpforge.co");
    }
    expect(readFileSync(new URL("../README.md", import.meta.url), "utf8")).toContain(`else \`${DEFAULT_BASE_URL}\``);
  });

  it("takes RPFORGE_API_URL, and an explicit URL over it", () => {
    process.env.RPFORGE_API_URL = "http://localhost:8000/";
    expect(resolveBaseUrl()).toBe("http://localhost:8000");
    expect(resolveBaseUrl("https://example.test/prefix/")).toBe("https://example.test/prefix");
  });

  it("refuses what is not an http(s) URL", () => {
    process.env.RPFORGE_API_URL = "ftp://example.test";
    expect(() => resolveBaseUrl()).toThrow(/RPFORGE_API_URL must start with https:\/\//);
    process.env.RPFORGE_API_URL = "not a url";
    expect(() => resolveBaseUrl()).toThrow(CheckerError);
    expect(() => resolveBaseUrl("https://user:pw@example.test")).toThrow(/user name or password/);
  });
});

describe("check", () => {
  it("posts the files, the framework and the client to /api/v1/check", async () => {
    const fake = fakeFetch(200, RESULT);
    await check(FILES, { fetch: fake.fetch, framework: "qbcore", client: "mcp", clientVersion: "0.1.0" });
    expect(fake.calls).toHaveLength(1);
    const call = fake.calls[0]!;
    expect(call.url).toBe("https://rpforge.onrender.com/api/v1/check");
    expect(call.init.method).toBe("POST");
    expect((call.init.headers as Record<string, string>)["content-type"]).toBe("application/json");
    expect(JSON.parse(call.init.body as string)).toEqual({
      files: [
        { path: "fxmanifest.lua", content: "fx_version 'cerulean'\ngame 'gtav'\n" },
        { path: "client/main.lua", content: "print('hi')\n" },
      ],
      framework: "qbcore",
      client: "mcp",
      client_version: "0.1.0",
    });
  });

  it("sends framework auto and no client fields by default", async () => {
    const fake = fakeFetch(200, RESULT);
    await check(FILES, { fetch: fake.fetch });
    expect(Object.keys(JSON.parse(fake.calls[0]!.init.body as string))).toEqual(["files", "framework"]);
    expect(JSON.parse(fake.calls[0]!.init.body as string).framework).toBe("auto");
  });

  it("uses RPFORGE_API_URL", async () => {
    process.env.RPFORGE_API_URL = "http://127.0.0.1:9999";
    const fake = fakeFetch(200, RESULT);
    await check(FILES, { fetch: fake.fetch });
    expect(fake.calls[0]!.url).toBe("http://127.0.0.1:9999/api/v1/check");
  });

  it("returns typed findings and the raw answer", async () => {
    const got = await check(FILES, { fetch: fakeFetch(200, RESULT).fetch });
    expect(got.framework).toBe("QBCore");
    expect(got.checkerVersion).toBe("1.0.0");
    expect(got.rulesVersion).toBe("0123456789ab");
    expect(got.summary).toEqual({ errors: 1, warnings: 1, info: 1 });
    expect(got.findings[0]).toEqual({
      ruleId: "manifest-game-invalid",
      severity: "error",
      file: "fxmanifest.lua",
      line: 2,
      column: null,
      message: "game 'gtav' is not a game FXServer knows.",
      hint: "Use game 'gta5' for FiveM.",
      docsUrl: "https://www.rpforge.co/fivem-script-checker#checker-rules",
    });
    expect(got.findings[2]).toMatchObject({ file: null, line: null, hint: null, severity: "info" });
    expect(got.notes).toEqual(["No rule uses the framework hint yet."]);
    expect(got.raw).toEqual(RESULT);
  });

  it("counts the findings when the answer has no summary", async () => {
    const { summary: _summary, ...rest } = RESULT;
    const got = await check(FILES, { fetch: fakeFetch(200, rest).fetch });
    expect(got.summary).toEqual({ errors: 1, warnings: 1, info: 1 });
  });

  it("checks the limits before sending anything", async () => {
    const fake = fakeFetch(200, RESULT);
    const many = Array.from({ length: 51 }, (_, i) => ({ path: `f${i}.lua`, content: "" }));
    const tooMany = await rejection(check(many, { fetch: fake.fetch }));
    expect(tooMany).toBeInstanceOf(CheckerLimitError);
    expect((tooMany as CheckerLimitError).code).toBe("too_many_files");
    expect((tooMany as Error).message).toBe("That is 51 code files; the checker takes up to 50 per check. Check fewer files at a time.");

    const heavy = [
      { path: "a.lua", content: "x".repeat(999_000) },
      { path: "b.lua", content: "x".repeat(999_000) },
      { path: "c.lua", content: "x".repeat(10_000) },
    ];
    const tooLarge = await rejection(check(heavy, { fetch: fake.fetch }));
    expect((tooLarge as CheckerLimitError).code).toBe("too_large");
    expect((tooLarge as Error).message).toBe(
      "These files add up to 2.1 MB of code; the checker takes up to 2 MB per check. Check fewer files at a time.",
    );

    const big = await rejection(check([{ path: "a.lua", content: "x".repeat(1_000_001) }], { fetch: fake.fetch }));
    expect((big as CheckerLimitError).code).toBe("file_too_large");

    const quotes = await rejection(
      // 700 KB of control characters, each written \u0001 (6 bytes) in JSON
      check([{ path: "a.json", content: "\u0001".repeat(700_000) }], { fetch: fake.fetch }),
    );
    expect((quotes as CheckerLimitError).code).toBe("body_too_large");

    const none = await rejection(check([], { fetch: fake.fetch }));
    expect((none as CheckerLimitError).code).toBe("no_files");
    expect(fake.calls).toHaveLength(0);
  });

  it("turns a 429 into CheckerRateLimitError with the wait", async () => {
    const fake = fakeFetch(
      429,
      { error: { code: "rate_limited", message: "You've run 30 checks in the last hour. Try again in 24 minutes." } },
      { "retry-after": "1401" },
    );
    const err = await rejection(check(FILES, { fetch: fake.fetch }));
    expect(err).toBeInstanceOf(CheckerRateLimitError);
    const limited = err as CheckerRateLimitError;
    expect(limited.code).toBe("rate_limited");
    expect(limited.status).toBe(429);
    expect(limited.retryAfterSeconds).toBe(1401);
    expect(limited.message).toBe("You've run 30 checks in the last hour. Try again in 24 minutes.");
  });

  it("writes its own 429 message when the answer has none", async () => {
    const err = (await rejection(check(FILES, { fetch: fakeFetch(429, "", { "retry-after": "120" }).fetch }))) as CheckerRateLimitError;
    expect(err.message).toBe("Too many checks from this address. Try again in 2 minutes.");
    expect(err.retryAfterSeconds).toBe(120);
  });

  it("turns a busy 503 into CheckerRateLimitError", async () => {
    const fake = fakeFetch(503, { error: { code: "busy", message: "The checker is busy right now — try again in a minute." } }, { "retry-after": "60" });
    const err = (await rejection(check(FILES, { fetch: fake.fetch }))) as CheckerRateLimitError;
    expect(err).toBeInstanceOf(CheckerRateLimitError);
    expect(err.code).toBe("busy");
    expect(err.retryAfterSeconds).toBe(60);
  });

  it("passes the API's own message for a 4xx", async () => {
    const fake = fakeFetch(400, { error: { code: "bad_input", message: "'a.lua' is listed twice." } });
    const err = (await rejection(check(FILES, { fetch: fake.fetch }))) as CheckerApiError;
    expect(err).toBeInstanceOf(CheckerApiError);
    expect(err.status).toBe(400);
    expect(err.code).toBe("bad_input");
    expect(err.message).toBe("'a.lua' is listed twice.");
  });

  it("reads the backend's other error shapes", async () => {
    const detail = (await rejection(check(FILES, { fetch: fakeFetch(400, { detail: { error: "bad_input", message: "Nope." } }).fetch }))) as CheckerApiError;
    expect([detail.code, detail.message]).toEqual(["bad_input", "Nope."]);
    const plain = (await rejection(check(FILES, { fetch: fakeFetch(429, { detail: "Too many requests. Try again in 3s." }).fetch }))) as CheckerRateLimitError;
    expect(plain.message).toBe("Too many requests. Try again in 3s.");
    const schema = (await rejection(check(FILES, { fetch: fakeFetch(422, { detail: [{ msg: "Field required", loc: ["body"] }] }).fetch }))) as CheckerApiError;
    expect([schema.code, schema.message]).toEqual(["bad_input", "Field required"]);
  });

  it("says where it looked when there is no API there", async () => {
    const fake = fakeFetch(404, "<!doctype html><title>Not found</title>", { "content-type": "text/html" });
    const err = (await rejection(check(FILES, { fetch: fake.fetch }))) as CheckerApiError;
    expect(err.code).toBe("not_found");
    expect(err.message).toBe("There is no RPForge checker API at https://rpforge.onrender.com (HTTP 404). Set RPFORGE_API_URL to the API's address.");
  });

  it("says so for another site's own 404 too, whatever code it carries", async () => {
    // www.rpforge.co's answer for /api/v1: a JSON error that is not the API's
    const site = { error: { code: "404", message: "The page could not be found" } };
    for (const body of [site, { error: "NOT_FOUND" }, { detail: "Not Found" }, { message: "no such route" }]) {
      const fake = fakeFetch(404, body);
      const err = (await rejection(listRules({ fetch: fake.fetch, baseUrl: "https://www.example.test" }))) as CheckerApiError;
      expect(err.code).toBe("not_found");
      expect(err.message).toBe("There is no RPForge checker API at https://www.example.test (HTTP 404). Set RPFORGE_API_URL to the API's address.");
    }
  });

  it("passes the API's own not_found: the address is right, the path is not", async () => {
    const own = { error: { code: "not_found", message: "There is no such endpoint. The API has POST /api/v1/check, GET /api/v1/rules and GET /api/v1/check/health." } };
    const err = (await rejection(check(FILES, { fetch: fakeFetch(404, own).fetch }))) as CheckerApiError;
    expect(err.code).toBe("not_found");
    expect(err.message).toBe(own.error.message);
  });

  it("refuses a 200 that is not a result", async () => {
    const html = (await rejection(check(FILES, { fetch: fakeFetch(200, "<html></html>").fetch }))) as CheckerApiError;
    expect(html.code).toBe("bad_response");
    const shape = (await rejection(check(FILES, { fetch: fakeFetch(200, { ok: true }).fetch }))) as CheckerApiError;
    expect(shape.code).toBe("bad_response");
  });

  it("turns a network failure into CheckerNetworkError", async () => {
    const failing = vi.fn(async () => {
      throw new TypeError("fetch failed", { cause: Object.assign(new Error("getaddrinfo ENOTFOUND"), { code: "ENOTFOUND" }) });
    }) as unknown as typeof fetch;
    const err = (await rejection(check(FILES, { fetch: failing }))) as CheckerNetworkError;
    expect(err).toBeInstanceOf(CheckerNetworkError);
    expect(err.code).toBe("network");
    expect(err.message).toBe("Could not reach the RPForge checker at https://rpforge.onrender.com (ENOTFOUND). Check the internet connection.");
  });

  it("gives up after the timeout", async () => {
    const hanging = vi.fn(
      (_url: string, init: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
        }),
    ) as unknown as typeof fetch;
    const err = (await rejection(check(FILES, { fetch: hanging, timeoutMs: 20 }))) as CheckerNetworkError;
    expect(err.code).toBe("timeout");
    expect(err.message).toContain("did not answer within 1 second.");
  });

  it("stops when the caller cancels", async () => {
    const hanging = vi.fn(
      (_url: string, init: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
        }),
    ) as unknown as typeof fetch;
    const controller = new AbortController();
    const pending = rejection(check(FILES, { fetch: hanging, signal: controller.signal }));
    controller.abort();
    expect(((await pending) as CheckerNetworkError).code).toBe("aborted");
  });

  it("refuses a framework the API does not know", async () => {
    const err = await rejection(check(FILES, { fetch: fakeFetch(200, RESULT).fetch, framework: "vrp" as never }));
    expect((err as CheckerError).code).toBe("bad_input");
  });
});

describe("listRules", () => {
  it("reads the bare array", async () => {
    const raw = [
      {
        rule_id: "manifest-game-invalid",
        severity: "error",
        title: "game is not gta5, rdr3 or common",
        description: "'gtav' is not a game FXServer knows.",
        hint: "Use game 'gta5' for FiveM.",
        docs_url: "https://www.rpforge.co/fivem-script-checker#checker-rules",
      },
    ];
    const fake = fakeFetch(200, raw);
    const got = await listRules({ fetch: fake.fetch });
    expect(fake.calls[0]!.url).toBe("https://rpforge.onrender.com/api/v1/rules");
    expect(fake.calls[0]!.init.method).toBe("GET");
    expect(fake.calls[0]!.init.body).toBeUndefined();
    expect(got.rules).toEqual([
      {
        ruleId: "manifest-game-invalid",
        severity: "error",
        title: "game is not gta5, rdr3 or common",
        description: "'gtav' is not a game FXServer knows.",
        hint: "Use game 'gta5' for FiveM.",
        docsUrl: "https://www.rpforge.co/fivem-script-checker#checker-rules",
      },
    ]);
    expect(got.raw).toEqual(raw);
  });
});

describe("helpers", () => {
  it("reads Retry-After as seconds or a date", () => {
    expect(parseRetryAfter("90")).toBe(90);
    expect(parseRetryAfter(null)).toBeNull();
    expect(parseRetryAfter("soon")).toBeNull();
    const now = Date.parse("2026-11-20T12:00:00Z");
    expect(parseRetryAfter("Fri, 20 Nov 2026 12:02:00 GMT", now)).toBe(120);
  });

  it("words the wait", () => {
    expect(tryAgainIn(null)).toBe("Try again later.");
    expect(tryAgainIn(1)).toBe("Try again in 1 second.");
    expect(tryAgainIn(45)).toBe("Try again in 45 seconds.");
    expect(tryAgainIn(60)).toBe("Try again in 1 minute.");
    expect(tryAgainIn(61)).toBe("Try again in 2 minutes.");
  });
});
