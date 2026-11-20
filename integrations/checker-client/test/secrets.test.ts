import { describe, expect, it } from "vitest";

import { secretByName, secretReason, serverSecret } from "../src/index.js";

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

describe("serverSecret", () => {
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
    // the review's five: each sets a convar, and each was sent
    `ExecuteCommand('sv_licenseKey "abc"')`,
    "ExecuteCommand(('sv_licenseKey %s'):format(key))",
    "local convars = { ['sv_licenseKey'] = 'abc' }",
    `local convars = { ["rcon_password"] = 'abc' }`,
    '["+set", "sv_licenseKey", "abc"]',
    // any other mention: a comparison, a comment, another case, a longer name
    "if Config.sv_licenseKey == nil then end",
    "-- put sv_licenseKey in server.cfg",
    "SetConvar('SV_LICENSEKEY', key)",
    "local backup = GetConvar('sv_licenseKey_backup', '')",
    "local name = 'rcon_password'",
    "GetConvar(name, 'sv_licenseKey')",
  ])("%s names one", (text) => {
    expect(serverSecret(`-- file\n${text}\n`)).toBe("names sv_licenseKey or rcon_password");
  });

  it.each([
    "local key = GetConvar('sv_licenseKey', '')",
    "if GetConvar('rcon_password', '') ~= '' then end",
    'const key = GetConvar("sv_licenseKey", "");',
    "local n = GetConvarInt( 'rcon_password' , 0)",
    "const key = GetConvar(`sv_licenseKey`, '');",
    "print('no secrets here')",
    "local prefix = 'cfxk_'",
  ])("%s does not", (text) => {
    expect(serverSecret(`-- file\n${text}\n`)).toBeNull();
  });

  it("finds a license key written out, wherever it is", () => {
    // put together here, so no key-shaped text sits in the repository
    const key = ["cfxk", "1AbCdEfGhIjKlMnOpQrSt", "1a2b3c"].join("_");
    expect(serverSecret(`local key = '${key}'\n`)).toBe("holds a cfxk_ license key");
    expect(serverSecret(`{ "args": ["+set", "sv_licenseKey", "${key}"] }`)).toBe("holds a cfxk_ license key");
    expect(serverSecret(`// ${key}\nconst k = GetConvar('sv_licenseKey', '');\n`)).toBe("holds a cfxk_ license key");
  });

  it("one read does not excuse another mention in the same file", () => {
    expect(serverSecret("local k = GetConvar('sv_licenseKey', '')\nExecuteCommand('sv_licenseKey ' .. k)\n")).toBe(
      "names sv_licenseKey or rcon_password",
    );
  });

  it("is linear on a long file of blank lines, near misses and reads", () => {
    const text = `${"\n".repeat(200_000)}${"sv_licenseKe ".repeat(50_000)}${"GetConvar( 'rcon_password', '') ".repeat(50_000)}${"cfxk_ ".repeat(50_000)}`;
    const started = performance.now();
    expect(serverSecret(text)).toBeNull();
    expect(performance.now() - started).toBeLessThan(1000);
  });
});

describe("secretReason", () => {
  it("judges the name, then the content", () => {
    expect(secretReason(".env")).toBe("environment file");
    expect(secretReason("server/main.lua")).toBeNull();
    expect(secretReason("server/main.lua", "SetConvar('rcon_password', 'x')")).toBe("names sv_licenseKey or rcon_password");
    expect(secretReason("server/main.lua", "local k = GetConvar('rcon_password', '')")).toBeNull();
  });
});
