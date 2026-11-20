import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";

import { CheckerLimitError, LIMITS, SKIPPED_FOLDERS, collectResource } from "../src/index.js";
import { INJECTED_NAME, NOT_SENT, SAMPLE, SAMPLE_SENT, SECRET_VALUES, SENT, cleanUp, makeResource, put, tempDir } from "./fixture.js";

afterEach(cleanUp);

const MANIFEST = "fx_version 'cerulean'\ngame 'gta5'\n";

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
    expect(got.name).toBe("sample_resource");
    expect(got.files.map((f) => f.path)).toEqual(SENT);
  });

  it("lists every file and folder it did not send, with the reason", async () => {
    const got = await collectResource(await makeResource());
    const skipped = Object.fromEntries(got.skipped.map((s) => [s.path, s.reason]));
    expect(skipped).toEqual(NOT_SENT);
    const detail = Object.fromEntries(got.skipped.map((s) => [s.path, s.detail]));
    expect(detail["server.cfg"]).toBe("server config");
    expect(detail[".env"]).toBe("environment file");
    expect(detail["server/license.lua"]).toBe("names sv_licenseKey or rcon_password");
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
    expect(got.files.map((f) => f.path)).toEqual(SAMPLE_SENT);
  });

  it("reads a dist folder like any other", async () => {
    expect(SKIPPED_FOLDERS).toEqual(["node_modules", ".git", "stream"]);
    const got = await collectResource(await makeResource());
    expect(got.files.find((f) => f.path === "dist/bundle.js")?.content).toBe("console.log('built');\n");
    expect(got.skipped.some((s) => s.path.startsWith("dist"))).toBe(false);
  });

  it("reads text that is not UTF-8 as windows-1252", async () => {
    const root = join(await tempDir(), "legacy");
    await put(root, "fxmanifest.lua", MANIFEST);
    // every byte windows-1252 writes differently from latin1 is read its way
    await put(root, "client/quotes.lua", Uint8Array.from([0x2d, 0x2d, 0x20, 0x93, 0x63, 0x61, 0x66, 0xe9, 0x94, 0x20, 0x80, 0x35, 0x0d, 0x0a]));
    const got = await collectResource(root);
    expect(got.files.find((f) => f.path === "client/quotes.lua")?.content).toBe("-- “café” €5\r\n");
    expect(got.skipped).toEqual([]);
    expect(got.bytes).toBe(Buffer.byteLength(MANIFEST) + Buffer.byteLength("-- “café” €5\r\n"));
  });

  it("still skips UTF-16 and binary files", async () => {
    const got = await collectResource(await makeResource());
    const detail = Object.fromEntries(got.skipped.map((s) => [s.path, s.detail]));
    expect(detail["client/utf16.lua"]).toBe("UTF-16 or binary, not UTF-8 text");
    expect(detail["client/blob.lua"]).toBe("UTF-16 or binary, not UTF-8 text");
    expect(got.files.some((f) => f.path === "client/utf16.lua" || f.path === "client/blob.lua")).toBe(false);
  });

  it("skips and lists a name the checker would refuse the whole check for", async () => {
    const root = await makeResource();
    await put(root, "odd===folder/inner.lua", "print('x')\n");
    await put(root, "client/drive:name.lua", "print('x')\n");
    await put(root, `client/${"n".repeat(250)}/${"m".repeat(60)}.lua`, "print('x')\n");
    const got = await collectResource(root);
    const detail = Object.fromEntries(got.skipped.map((s) => [s.path, `${s.reason}: ${s.detail}`]));
    expect(detail[`client/${INJECTED_NAME}`]).toBe("name: a control character in its name");
    expect(detail["client/odd===name.lua"]).toBe('name: "===" in its name');
    expect(detail["odd===folder/"]).toBe('name: "===" in its name');
    expect(detail["client/drive:name.lua"]).toBe('name: ":" in its name');
    expect(detail[`client/${"n".repeat(250)}/${"m".repeat(60)}.lua`]).toBe("name: a path over 300 characters");
    expect(got.files.map((f) => f.path)).toEqual(SENT);
  });

  it("refuses a folder with no manifest at all", async () => {
    const root = join(await tempDir(), "dotdocker");
    await put(root, "config.json", '{ "auths": {} }\n');
    await put(root, "contexts/meta/daemon.json", "{}\n");
    await put(root, "scripts/run.lua", "print('x')\n");
    const err = await limitError(collectResource(root));
    expect(err.code).toBe("no_manifest");
    expect(err.message).toBe(
      `${root} has no fxmanifest.lua, so it is not a FiveM resource folder. Pass the folder that holds the resource's fxmanifest.lua.`,
    );
    // a manifest that is only a link is not one: links are not followed
    const { symlink } = await import("node:fs/promises");
    await symlink(join(SAMPLE, "fxmanifest.lua"), join(root, "fxmanifest.lua"));
    expect((await limitError(collectResource(root))).code).toBe("no_manifest");
  });

  it("takes a legacy __resource.lua as the manifest", async () => {
    const root = join(await tempDir(), "legacy_manifest");
    await put(root, "__resource.lua", "resource_manifest_version '44febabe-d386-4d18-afbe-5e627f4af937'\n");
    expect((await collectResource(root)).files.map((f) => f.path)).toEqual(["__resource.lua"]);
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

  it("tells one resource over 50 code files that it is too large, before reading it", async () => {
    const root = join(await tempDir(), "big");
    await mkdir(join(root, "client"), { recursive: true });
    await writeFile(join(root, "fxmanifest.lua"), "fx_version 'cerulean'\n");
    for (let i = 0; i < LIMITS.maxFiles; i += 1) await writeFile(join(root, "client", `f${i}.lua`), "-- x\n");
    const err = await limitError(collectResource(root));
    expect(err.code).toBe("too_many_files");
    expect(err.message).toBe(
      `${root} has 51 code files; the checker takes up to 50 per check. It is one resource, but too large for one check: check its files one at a time instead.`,
    );
    expect(err.message).not.toContain("Check one resource at a time");
  });

  it("names the resources inside a resource that is over 50 code files", async () => {
    const root = join(await tempDir(), "pack");
    await put(root, "fxmanifest.lua", MANIFEST);
    await put(root, "addons/radio/fxmanifest.lua", MANIFEST);
    for (let i = 0; i < LIMITS.maxFiles; i += 1) await put(root, `addons/radio/f${i}.lua`, "-- x\n");
    const err = await limitError(collectResource(root));
    expect(err.code).toBe("too_many_files");
    expect(err.message).toBe(
      `${root} has 52 code files; the checker takes up to 50 per check. A folder inside it has a manifest of its own (addons/radio/). Check one resource at a time: the folder that holds its fxmanifest.lua.`,
    );
  });

  it("refuses more than 2 MB of code", async () => {
    const root = join(await tempDir(), "heavy");
    await mkdir(root);
    await writeFile(join(root, "fxmanifest.lua"), "fx_version 'cerulean'\n");
    for (const name of ["a.lua", "b.lua", "c.lua"]) await writeFile(join(root, name), `-- ${"x".repeat(700_000)}\n`);
    const err = await limitError(collectResource(root));
    expect(err.code).toBe("too_large");
    expect(err.message).toBe(
      "These files add up to 2.2 MB of code; the checker takes up to 2 MB per check. It is one resource, but too large for one check: check its files one at a time instead.",
    );
  });

  it("refuses a path that is not a folder", async () => {
    const err = await limitError(collectResource(join(SAMPLE, "fxmanifest.lua")));
    expect(err.code).toBe("not_a_folder");
    const missing = await limitError(collectResource(join(SAMPLE, "nope")));
    expect(missing.code).toBe("not_a_folder");
  });
});
