import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";

import { CheckerLimitError, LIMITS, collectResource } from "../src/index.js";
import { NOT_SENT, SAMPLE, SECRET_VALUES, SENT, cleanUp, makeResource, tempDir } from "./fixture.js";

afterEach(cleanUp);

async function limitError(promise: Promise<unknown>): Promise<CheckerLimitError> {
  const err = await promise.then(
    () => null,
    (e: unknown) => e,
  );
  expect(err).toBeInstanceOf(CheckerLimitError);
  return err as CheckerLimitError;
}

describe("collectResource", () => {
  it("sends the code files and nothing else", async () => {
    const root = await makeResource();
    const got = await collectResource(root);
    expect(got.dir).toBe(root);
    expect(got.files.map((f) => f.path)).toEqual(SENT);
  });

  it("lists every file and folder it did not send, with the reason", async () => {
    const got = await collectResource(await makeResource());
    const skipped = Object.fromEntries(got.skipped.map((s) => [s.path, s.reason]));
    expect(skipped).toEqual(NOT_SENT);
    const detail = Object.fromEntries(got.skipped.map((s) => [s.path, s.detail]));
    expect(detail["server.cfg"]).toBe("server config");
    expect(detail[".env"]).toBe("environment file");
    expect(detail["server/license.lua"]).toBe("sets sv_licenseKey or rcon_password");
  });

  it("never returns server.cfg, .env, keys or a value they hold", async () => {
    const got = await collectResource(await makeResource());
    const paths = got.files.map((f) => f.path.toLowerCase());
    for (const p of paths) {
      expect(p.endsWith("server.cfg")).toBe(false);
      expect(p.split("/").pop()?.startsWith(".env")).toBe(false);
      expect(p.endsWith(".key") || p.endsWith(".pem")).toBe(false);
    }
    const everything = JSON.stringify(got.files);
    for (const value of SECRET_VALUES) expect(everything).not.toContain(value);
  });

  it("sends a file that only reads the license key", async () => {
    const got = await collectResource(await makeResource());
    const server = got.files.find((f) => f.path === "server/main.lua");
    expect(server?.content).toContain("GetConvar('sv_licenseKey', '')");
  });

  it("keeps the text as it is, dropping only a BOM", async () => {
    const root = join(await tempDir(), "crlf");
    await mkdir(root);
    await writeFile(join(root, "fxmanifest.lua"), "﻿fx_version 'cerulean'\r\ngame 'gta5'\r\n");
    const got = await collectResource(root);
    expect(got.files).toEqual([{ path: "fxmanifest.lua", content: "fx_version 'cerulean'\r\ngame 'gta5'\r\n" }]);
    expect(got.bytes).toBe(Buffer.byteLength("fx_version 'cerulean'\r\ngame 'gta5'\r\n"));
  });

  it("reads the committed sample as it is", async () => {
    const got = await collectResource(SAMPLE);
    expect(got.files.map((f) => f.path)).toEqual(SENT);
  });

  it("refuses a folder that holds several resources", async () => {
    const root = await tempDir();
    for (const name of ["shop", "garage"]) {
      await mkdir(join(root, name));
      await writeFile(join(root, name, "fxmanifest.lua"), "fx_version 'cerulean'\n");
    }
    const err = await limitError(collectResource(root));
    expect(err.code).toBe("several_resources");
    expect(err.message).toContain("garage/, shop/");
    expect(err.message).toContain("Check one resource at a time");
  });

  it("refuses more than 50 code files before reading them", async () => {
    const root = join(await tempDir(), "big");
    await mkdir(join(root, "client"), { recursive: true });
    await writeFile(join(root, "fxmanifest.lua"), "fx_version 'cerulean'\n");
    for (let i = 0; i < LIMITS.maxFiles; i += 1) await writeFile(join(root, "client", `f${i}.lua`), "-- x\n");
    const err = await limitError(collectResource(root));
    expect(err.code).toBe("too_many_files");
    expect(err.message).toContain("has 51 code files; the checker takes up to 50 per check");
    expect(err.message).toContain("Check one resource at a time");
  });

  it("refuses more than 2 MB of code", async () => {
    const root = join(await tempDir(), "heavy");
    await mkdir(root);
    await writeFile(join(root, "fxmanifest.lua"), "fx_version 'cerulean'\n");
    for (const name of ["a.lua", "b.lua", "c.lua"]) await writeFile(join(root, name), `-- ${"x".repeat(700_000)}\n`);
    const err = await limitError(collectResource(root));
    expect(err.code).toBe("too_large");
    expect(err.message).toContain("add up to 2.2 MB of code; the checker takes up to 2 MB per check");
    expect(err.message).toContain("Check one resource at a time");
  });

  it("refuses a path that is not a folder", async () => {
    const err = await limitError(collectResource(join(SAMPLE, "fxmanifest.lua")));
    expect(err.code).toBe("not_a_folder");
    const missing = await limitError(collectResource(join(SAMPLE, "nope")));
    expect(missing.code).toBe("not_a_folder");
  });

  it("refuses a folder with no code", async () => {
    const root = join(await tempDir(), "empty");
    await mkdir(root);
    await writeFile(join(root, "notes.txt"), "hi\n");
    const err = await limitError(collectResource(root));
    expect(err.code).toBe("no_files");
  });
});
