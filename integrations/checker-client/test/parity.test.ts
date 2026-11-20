// The request the client sends for fixtures/my_shop.json — a resource the web
// checker's zip upload reports three errors in — is pinned here.
// backend/tests/test_checker_api.py (ClientParityTest) builds the same request
// from the same file and checks it finds what the zip upload finds.
import { afterEach, describe, expect, it, vi } from "vitest";

import { check, collectResource, type ResourceFile } from "../src/index.js";
import { SHOP, cleanUp, makeShop } from "./fixture.js";

afterEach(cleanUp);

/** The answer the API gives for my_shop when its paths are sent under my_shop/. */
const ANSWER = {
  checker_version: "1.0.0",
  rules_version: "0123456789ab",
  framework: "Standalone",
  summary: { errors: 3, warnings: 0, info: 0 },
  findings: [
    { rule_id: "backdoor-remote-code", severity: "error", file: "my_shop/client/legacy.lua", line: 2, column: null, message: "m", hint: "h", docs_url: null },
    { rule_id: "backdoor-remote-code", severity: "error", file: "my_shop/dist/server.js", line: 2, column: null, message: "m", hint: "h", docs_url: null },
    { rule_id: "save-resource-file-other-resource", severity: "error", file: "my_shop/server/main.lua", line: 1, column: null, message: "m", hint: "h", docs_url: null },
  ],
  notes: [],
};

function fakeFetch(body: unknown = ANSWER) {
  const bodies: string[] = [];
  const fetch = vi.fn(async (_url: string | URL | Request, init?: RequestInit) => {
    bodies.push(String(init?.body));
    return new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
  }) as unknown as typeof globalThis.fetch;
  return { fetch, sent: () => (JSON.parse(bodies[bodies.length - 1] ?? "{}") as { files: ResourceFile[] }).files };
}

describe("my_shop", () => {
  it("is sent whole: the dist folder, the windows-1252 file as text, under the folder's name", async () => {
    const resource = await collectResource(await makeShop());
    expect(resource.name).toBe("my_shop");
    expect(resource.skipped).toEqual([]);
    const api = fakeFetch();
    await check(resource.files, { fetch: api.fetch, resourceName: resource.name });
    const expected = ["fxmanifest.lua", "client/legacy.lua", "dist/server.js", "server/main.lua"].map((path) => ({
      path: `my_shop/${path}`,
      content: SHOP.files[path]?.text,
    }));
    expect(api.sent()).toEqual(expected);
    expect(api.sent()[1]?.content).toContain("-- café menu");
  });

  it("gets its findings back on paths inside the resource, in the raw answer too", async () => {
    const resource = await collectResource(await makeShop());
    const result = await check(resource.files, { fetch: fakeFetch().fetch, resourceName: resource.name });
    const files = ["client/legacy.lua", "dist/server.js", "server/main.lua"];
    expect(result.findings.map((f) => f.file)).toEqual(files);
    expect((result.raw as typeof ANSWER).findings.map((f) => f.file)).toEqual(files);
    expect(resource.files.map((f) => f.path)).toEqual(expect.arrayContaining(files));
  });
});

describe("the folder's name", () => {
  const manifest = { path: "fxmanifest.lua", content: "fx_version 'cerulean'\n" };
  const main = { path: "client/main.lua", content: "print('hi')\n" };

  async function sentPaths(files: ResourceFile[], resourceName: string | undefined): Promise<string[]> {
    const api = fakeFetch({ ...ANSWER, findings: [] });
    await check(files, { fetch: api.fetch, resourceName });
    return api.sent().map((f) => f.path);
  }

  it("is sent only with exactly one manifest, at the top", async () => {
    expect(await sentPaths([manifest, main], "shop")).toEqual(["shop/fxmanifest.lua", "shop/client/main.lua"]);
    // no manifest: client/ and server/ say which side a script runs on, and must stay first
    expect(await sentPaths([main], "shop")).toEqual(["client/main.lua"]);
    // a second manifest: the API would no longer find the top one
    const nested = { path: "addons/radio/fxmanifest.lua", content: manifest.content };
    expect(await sentPaths([manifest, nested, main], "shop")).toEqual(["fxmanifest.lua", "addons/radio/fxmanifest.lua", "client/main.lua"]);
    expect(await sentPaths([{ ...manifest, path: "inner/fxmanifest.lua" }, main], "shop")).toEqual(["inner/fxmanifest.lua", "client/main.lua"]);
    expect(await sentPaths([manifest, main], undefined)).toEqual(["fxmanifest.lua", "client/main.lua"]);
  });

  it.each(["", ".", "..", " shop", "a/b", "a\\b", "c:", "x===y", "line\nbreak", "tab\there"])(
    "is left out when it is %j, a name the API refuses",
    async (name) => {
      expect(await sentPaths([manifest, main], name)).toEqual(["fxmanifest.lua", "client/main.lua"]);
    },
  );

  it("is left out when a path would pass the API's 300 characters with it", async () => {
    const deep = { path: `client/${"d".repeat(280)}.lua`, content: "" };
    expect(await sentPaths([manifest, deep], "shop")).toEqual(["shop/fxmanifest.lua", `shop/${deep.path}`]);
    expect(await sentPaths([manifest, deep], "a_longer_folder_name")).toEqual(["fxmanifest.lua", deep.path]);
  });

  it("is taken off the findings only where it was put on", async () => {
    const answer = { ...ANSWER, findings: [{ ...ANSWER.findings[0], file: "shop/client/main.lua" }, { ...ANSWER.findings[0], file: null }, { ...ANSWER.findings[0], file: "other/x.lua" }] };
    const got = await check([manifest, main], { fetch: fakeFetch(answer).fetch, resourceName: "shop" });
    expect(got.findings.map((f) => f.file)).toEqual(["client/main.lua", null, "other/x.lua"]);
    const plain = await check([manifest, main], { fetch: fakeFetch(answer).fetch });
    expect(plain.findings.map((f) => f.file)).toEqual(["shop/client/main.lua", null, "other/x.lua"]);
  });
});
