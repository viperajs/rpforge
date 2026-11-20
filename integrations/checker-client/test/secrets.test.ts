import { describe, expect, it } from "vitest";

import { secretByName, secretReason, setsServerSecret } from "../src/index.js";

describe("secretByName", () => {
  it.each([
    ["server.cfg", "server config"],
    ["config/SERVER.CFG", "server config"],
    [".env", "environment file"],
    [".env.production", "environment file"],
    ["web\\.env.local", "environment file"],
    ["certs/server.key", "private key file"],
    ["certs/cert.pem", "key or certificate file"],
  ])("%s is never sent", (path, why) => {
    expect(secretByName(path)).toBe(why);
  });

  it.each(["fxmanifest.lua", "client/env.lua", "config.lua", "keys.lua", "server.cfg.lua", "html/environment.js"])(
    "%s may be sent",
    (path) => {
      expect(secretByName(path)).toBeNull();
    },
  );
});

describe("setsServerSecret", () => {
  it.each([
    'sv_licenseKey "abc"',
    "set rcon_password hunter",
    "  setr sv_licenseKey abc",
    "ExecuteCommand('set rcon_password ' .. pw)",
    "SetConvar('sv_licenseKey', key)",
    'SetConvarReplicated("rcon_password", x)',
    "Config.sv_licenseKey = 'abc'",
    '{ "rcon_password": "abc" }',
    "const settings = { rcon_password: process.argv[2] };",
  ])("%s sets one", (text) => {
    expect(setsServerSecret(`-- file\n${text}\n`)).toBe(true);
  });

  it.each([
    "local key = GetConvar('sv_licenseKey', '')",
    "if GetConvar('rcon_password', '') ~= '' then end",
    "if Config.sv_licenseKey == nil then end",
    "print('no secrets here')",
  ])("%s does not", (text) => {
    expect(setsServerSecret(`-- file\n${text}\n`)).toBe(false);
  });

  it("is linear on a long file of blank lines and near misses", () => {
    const text = `${"\n".repeat(200_000)}${"sv_licenseKe ".repeat(50_000)}`;
    const started = performance.now();
    expect(setsServerSecret(text)).toBe(false);
    expect(performance.now() - started).toBeLessThan(1000);
  });
});

describe("secretReason", () => {
  it("judges the name, then the content", () => {
    expect(secretReason(".env")).toBe("environment file");
    expect(secretReason("server/main.lua")).toBeNull();
    expect(secretReason("server/main.lua", "SetConvar('rcon_password', 'x')")).toBe("sets sv_licenseKey or rcon_password");
  });
});
