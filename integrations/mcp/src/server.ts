import { stat } from "node:fs/promises";
import { homedir } from "node:os";
import { basename, dirname, isAbsolute, posix, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import type { CallToolResult } from "@modelcontextprotocol/sdk/types.js";
import { z } from "zod";

import {
  CHECKED_EXTENSIONS,
  CheckerLimitError,
  FRAMEWORKS,
  MANIFEST_NAMES,
  check,
  collectResource,
  listRules,
  secretReason,
  type CheckOptions,
  type Framework,
  type RequestOptions,
} from "#checker-client";

import { errorReport, formatCheck, formatRules, summariseSkipped } from "./format.js";
import { VERSION } from "./version.js";

const STATIC = "Static check only: the code is not executed or stored. A clean result is not a security guarantee.";
const SECRET_CONTENT =
  "names sv_licenseKey or rcon_password anywhere but in a GetConvar read, or holds a cfxk_ license key";
const NEVER_SENT =
  `Never sent: server.cfg, .env files, .key and .pem files, any file that ${SECRET_CONTENT}, and node_modules, .git and stream folders.`;

export const TOOL_DESCRIPTIONS = {
  check_resource:
    "Run the free RPForge Script Checker on one FiveM resource folder (the folder that holds fxmanifest.lua). " +
    "A folder with no fxmanifest.lua at its top is refused and nothing in it is read. " +
    "Reads fxmanifest.lua or __resource.lua and the .lua, .js, .ts, .html, .json and .sql files, sends them to the RPForge checker " +
    "and returns its findings per file and line, each with a hint. " +
    `${NEVER_SENT} The answer says what was not sent. ` +
    `${STATIC} ` +
    "Limits: 50 files and 2 MB of code per check, and a limited number of checks an hour per IP address.",
  check_code:
    "Run the free RPForge Script Checker on the text of one file, for example a fxmanifest.lua or a client/main.lua being written. " +
    "Pass its path inside the resource as filename: the name decides how it is read. " +
    "For checks that look across files, use check_resource on the folder. " +
    `A file named server.cfg, .env, *.key or *.pem, or one that ${SECRET_CONTENT}, is refused and not sent. ` +
    `${STATIC} ` +
    "Limits: 1 MB, and a limited number of checks an hour per IP address.",
  list_rules:
    "List the rules the RPForge Script Checker applies: each rule's id, severity, what it catches and how to fix it. " +
    "The rules are static: the checker reads code and never runs it.",
} as const;

export const INSTRUCTIONS =
  "Tools for the free RPForge Script Checker, a static checker for FiveM resources (QBCore, ESX, Qbox, standalone). " +
  "Use check_resource with the folder of one resource — the folder that holds fxmanifest.lua, not a whole resources/ folder. " +
  "Use check_code for a single file's text. Findings are given as file:line [severity] rule_id — message, with a hint. " +
  "The code is not executed or stored, and a clean result is not a security guarantee.";

const frameworkSchema = z
  .enum(FRAMEWORKS as [Framework, ...Framework[]])
  .optional()
  .describe("Framework hint: auto (the default, detected from the files), qbcore, qbox, esx or standalone.");

export interface ServerOptions extends RequestOptions {
  /** The folder a relative path is resolved against. Default: the process's working folder. */
  cwd?: string;
}

function textResult(text: string, structuredContent: Record<string, unknown>, isError = false): CallToolResult {
  return { content: [{ type: "text", text }], structuredContent, ...(isError ? { isError: true } : {}) };
}

function errorResult(err: unknown): CallToolResult {
  const report = errorReport(err);
  return textResult(report.message, { error: report }, true);
}

/** A folder path as an MCP client may pass it: absolute, relative, ~/… or a file:// URI. */
export function resolveFolder(input: string, cwd: string): string {
  const raw = input.trim();
  if (raw.startsWith("file://")) return fileURLToPath(raw);
  if (raw === "~") return homedir();
  if (raw.startsWith("~/") || raw.startsWith("~\\")) return resolve(homedir(), raw.slice(2));
  return isAbsolute(raw) ? resolve(raw) : resolve(cwd, raw);
}

/**
 * The name a single file is sent under: its path inside the resource. An
 * absolute path or one that climbs out with ".." keeps only its file name.
 */
export function sentName(filename: string): string {
  let name = filename.trim().replace(/\\/g, "/");
  while (name.startsWith("./")) name = name.slice(2);
  const segments = name.split("/");
  if (name.startsWith("/") || /^[A-Za-z]:/.test(name) || segments.includes("..")) {
    name = segments[segments.length - 1] ?? "";
  }
  return posix.normalize(name);
}

function extensionOf(name: string): string {
  const base = name.split("/").pop() ?? "";
  const dot = base.lastIndexOf(".");
  return dot > 0 ? base.slice(dot).toLowerCase() : "";
}

export function createServer(options: ServerOptions = {}): McpServer {
  const { cwd = process.cwd(), ...request } = options;
  const checkOptions = (framework?: Framework): CheckOptions => ({
    ...request,
    framework: framework ?? "auto",
    client: "mcp",
    clientVersion: VERSION,
  });

  const server = new McpServer({ name: "rpforge-mcp", version: VERSION }, { instructions: INSTRUCTIONS });

  server.registerTool(
    "check_resource",
    {
      title: "Check a FiveM resource folder",
      description: TOOL_DESCRIPTIONS.check_resource,
      inputSchema: {
        path: z
          .string()
          .min(1)
          .describe("The folder of one FiveM resource, the one that holds fxmanifest.lua. Absolute, or relative to the working folder."),
        framework: frameworkSchema,
      },
      annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: true },
    },
    async ({ path, framework }) => {
      try {
        let dir = resolveFolder(path, cwd);
        // A manifest passed instead of its folder means its folder.
        if (MANIFEST_NAMES.includes(basename(dir).toLowerCase())) {
          const info = await stat(dir).catch(() => null);
          if (info?.isFile()) dir = dirname(dir);
        }
        const resource = await collectResource(dir);
        const result = await check(resource.files, { ...checkOptions(framework), resourceName: resource.name });
        const sent = resource.files.map((f) => f.path);
        // Capped like the text: at most ten names of each kind, and the counts.
        const skipped = summariseSkipped(resource.skipped);
        return textResult(formatCheck(result, { dir: resource.dir, sent, skipped: resource.skipped }), {
          resource: resource.dir,
          sent,
          skipped: skipped.listed,
          skipped_total: skipped.total,
          skipped_by_reason: skipped.counts,
          result: result.raw,
        });
      } catch (err) {
        return errorResult(err);
      }
    },
  );

  server.registerTool(
    "check_code",
    {
      title: "Check one FiveM script file",
      description: TOOL_DESCRIPTIONS.check_code,
      inputSchema: {
        filename: z
          .string()
          .min(1)
          .describe("The file's path inside its resource, e.g. fxmanifest.lua, client/main.lua or html/app.js."),
        content: z.string().describe("The file's full text."),
        framework: frameworkSchema,
      },
      annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: true },
    },
    async ({ filename, content, framework }) => {
      try {
        const name = sentName(filename);
        if (!name || name === "." || name.endsWith("/")) {
          throw new CheckerLimitError("not_checked_type", `"${filename}" is not a file name.`);
        }
        const secret = secretReason(name, content);
        if (secret) {
          throw new CheckerLimitError(
            "secret",
            `${name} is not sent (${secret}). Server config, environment and key files never are, nor is a file that ${SECRET_CONTENT}.`,
          );
        }
        if (!CHECKED_EXTENSIONS.includes(extensionOf(name))) {
          throw new CheckerLimitError(
            "not_checked_type",
            `${name} is not a type the checker reads. It reads .lua, .js, .ts, .html, .json and .sql files.`,
          );
        }
        const result = await check([{ path: name, content }], checkOptions(framework));
        return textResult(formatCheck(result, { sent: [name] }), { sent: [name], result: result.raw });
      } catch (err) {
        return errorResult(err);
      }
    },
  );

  server.registerTool(
    "list_rules",
    {
      title: "List the checker's rules",
      description: TOOL_DESCRIPTIONS.list_rules,
      annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: true },
    },
    async () => {
      try {
        const { rules, raw } = await listRules(request);
        return textResult(formatRules(rules), { rules: raw });
      } catch (err) {
        return errorResult(err);
      }
    },
  );

  return server;
}
