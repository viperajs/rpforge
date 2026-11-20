// What collectResource refuses, it refuses before it opens a single file.
// A file of its own: node:fs/promises is wrapped for every test in it.
import { join } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";

const reads = vi.hoisted(() => ({ readFile: 0, lstat: 0 }));

vi.mock("node:fs/promises", async (original) => {
  const real = await original<typeof import("node:fs/promises")>();
  return {
    ...real,
    readFile: ((...args: Parameters<typeof real.readFile>) => {
      reads.readFile += 1;
      return real.readFile(...args);
    }) as typeof real.readFile,
    lstat: ((...args: Parameters<typeof real.lstat>) => {
      reads.lstat += 1;
      return real.lstat(...args);
    }) as typeof real.lstat,
  };
});

import { CheckerLimitError, collectResource } from "../src/index.js";
import { cleanUp, put, tempDir } from "./fixture.js";

afterEach(cleanUp);

async function codeOf(promise: Promise<unknown>): Promise<string> {
  const err = await promise.then(
    () => null,
    (e: unknown) => e,
  );
  expect(err).toBeInstanceOf(CheckerLimitError);
  return (err as CheckerLimitError).code;
}

describe("nothing is read from a folder that is refused", () => {
  it("a folder with no manifest", async () => {
    const root = join(await tempDir(), "dotdocker");
    await put(root, "config.json", '{ "auths": {} }\n');
    await put(root, "notes/run.lua", "print('x')\n");
    reads.readFile = reads.lstat = 0;
    expect(await codeOf(collectResource(root))).toBe("no_manifest");
    expect(reads).toEqual({ readFile: 0, lstat: 0 });
  });

  it("a folder of several resources, and one with too many files", async () => {
    const several = await tempDir();
    await put(several, "a/fxmanifest.lua", "fx_version 'cerulean'\n");
    await put(several, "b/fxmanifest.lua", "fx_version 'cerulean'\n");
    const big = join(await tempDir(), "big");
    await put(big, "fxmanifest.lua", "fx_version 'cerulean'\n");
    for (let i = 0; i < 50; i += 1) await put(big, `f${i}.lua`, "-- x\n");
    reads.readFile = reads.lstat = 0;
    expect(await codeOf(collectResource(several))).toBe("several_resources");
    expect(await codeOf(collectResource(big))).toBe("too_many_files");
    expect(reads).toEqual({ readFile: 0, lstat: 0 });
  });

  it("a resource is read", async () => {
    const root = join(await tempDir(), "shop");
    await put(root, "fxmanifest.lua", "fx_version 'cerulean'\n");
    reads.readFile = reads.lstat = 0;
    await collectResource(root);
    expect(reads.readFile).toBe(1);
  });
});
