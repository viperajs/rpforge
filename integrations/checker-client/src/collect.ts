import { lstat, readdir, readFile, stat } from "node:fs/promises";
import { join, resolve } from "node:path";

import { CheckerLimitError } from "./errors.js";
import { LIMITS, ONE_RESOURCE, checkLimits, formatBytes, utf8Bytes } from "./limits.js";
import { secretByName, setsServerSecret } from "./secrets.js";
import type { CollectedResource, ResourceFile, SkippedFile } from "./types.js";

/** File types the checker reads. fxmanifest.lua and __resource.lua are .lua files. */
export const CHECKED_EXTENSIONS: readonly string[] = [".lua", ".js", ".ts", ".html", ".json", ".sql"];
export const MANIFEST_NAMES: readonly string[] = ["fxmanifest.lua", "__resource.lua"];
/** Folders that are never read, at any depth. */
export const SKIPPED_FOLDERS: readonly string[] = ["node_modules", ".git", "dist", "stream"];
/** Files and folders looked at before the folder is judged too big to be one resource. */
export const MAX_ENTRIES = 20_000;

// fatal: a file that is not UTF-8 is skipped rather than sent with its bytes
// replaced. A leading BOM is dropped (ignoreBOM is false), nothing else changes.
const utf8 = new TextDecoder("utf-8", { fatal: true });

function extension(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot > 0 ? name.slice(dot).toLowerCase() : "";
}

function errorCode(err: unknown): string {
  const code = (err as { code?: unknown } | null)?.code;
  return typeof code === "string" ? code : "error";
}

function listed(dirs: string[]): string {
  const shown = dirs.slice(0, 3).map((d) => `${d}/`);
  return dirs.length > 3 ? `${shown.join(", ")} and ${dirs.length - 3} more` : shown.join(", ");
}

interface Candidate {
  path: string;
  abs: string;
}

/**
 * Reads one resource folder: fxmanifest.lua / __resource.lua and every .lua,
 * .js, .ts, .html, .json and .sql file, except in node_modules, .git, dist
 * and stream folders. Never returns server.cfg, .env files, key or
 * certificate files, or a file that sets sv_licenseKey or rcon_password —
 * those, and everything else left out, are in `skipped` with the reason.
 *
 * Throws CheckerLimitError when the folder is not one resource or is over the
 * checker's limits (50 files, 2 MB of code).
 */
export async function collectResource(dir: string): Promise<CollectedResource> {
  const root = resolve(dir);
  let info;
  try {
    info = await stat(root);
  } catch {
    throw new CheckerLimitError("not_a_folder", `${root} does not exist.`);
  }
  if (!info.isDirectory()) {
    throw new CheckerLimitError(
      "not_a_folder",
      `${root} is a file. Pass the resource folder (the one that holds fxmanifest.lua), or check the file on its own.`,
    );
  }

  const skipped: SkippedFile[] = [];
  const candidates: Candidate[] = [];
  const nestedManifests = new Set<string>();
  let rootManifest = false;
  let entries = 0;

  // Breadth first, names sorted: the files at the top come first and the
  // order is the same on every machine.
  const queue: string[] = [""];
  while (queue.length > 0) {
    const relDir = queue.shift() as string;
    const absDir = relDir ? join(root, ...relDir.split("/")) : root;
    let dirents;
    try {
      dirents = await readdir(absDir, { withFileTypes: true });
    } catch (err) {
      skipped.push({ path: `${relDir}/`, reason: "unreadable", detail: `could not be read (${errorCode(err)})` });
      continue;
    }
    dirents.sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
    for (const entry of dirents) {
      entries += 1;
      if (entries > MAX_ENTRIES) {
        throw new CheckerLimitError(
          "too_many_entries",
          `${root} holds more than ${MAX_ENTRIES.toLocaleString("en-US")} files and folders. ${ONE_RESOURCE}`,
        );
      }
      const path = relDir ? `${relDir}/${entry.name}` : entry.name;
      const lower = entry.name.toLowerCase();
      if (entry.isSymbolicLink()) {
        skipped.push({ path, reason: "symlink", detail: "link, not followed" });
        continue;
      }
      if (entry.isDirectory()) {
        if (SKIPPED_FOLDERS.includes(lower)) {
          skipped.push({ path: `${path}/`, reason: "folder", detail: `${lower} folder, not read` });
        } else {
          queue.push(path);
        }
        continue;
      }
      if (!entry.isFile()) continue;
      if (MANIFEST_NAMES.includes(lower)) {
        if (relDir === "") rootManifest = true;
        else nestedManifests.add(relDir);
      }
      const secret = secretByName(path);
      if (secret) {
        skipped.push({ path, reason: "secret", detail: secret });
        continue;
      }
      if (!CHECKED_EXTENSIONS.includes(extension(lower))) {
        skipped.push({ path, reason: "file-type", detail: "not a type the checker reads" });
        continue;
      }
      candidates.push({ path, abs: join(absDir, entry.name) });
    }
  }

  if (!rootManifest && nestedManifests.size > 0) {
    const dirs = [...nestedManifests].sort();
    const what = dirs.length === 1 ? "a folder inside it has one" : `${dirs.length} folders inside it have one`;
    throw new CheckerLimitError(
      "several_resources",
      `${root} has no fxmanifest.lua, but ${what} (${listed(dirs)}). ${ONE_RESOURCE}`,
    );
  }
  // Counted before anything is read: a resources/ folder of code is refused
  // without reading it.
  if (candidates.length > LIMITS.maxFiles) {
    throw new CheckerLimitError(
      "too_many_files",
      `${root} has ${candidates.length} code files; the checker takes up to ${LIMITS.maxFiles} per check. ${ONE_RESOURCE}`,
    );
  }

  const files: ResourceFile[] = [];
  let bytes = 0;
  for (const candidate of candidates) {
    let size;
    try {
      size = (await lstat(candidate.abs)).size;
    } catch (err) {
      skipped.push({ path: candidate.path, reason: "unreadable", detail: `could not be read (${errorCode(err)})` });
      continue;
    }
    if (size > LIMITS.maxFileBytes) {
      skipped.push({
        path: candidate.path,
        reason: "too-large",
        detail: `${formatBytes(size)}, over the checker's ${formatBytes(LIMITS.maxFileBytes)} per file`,
      });
      continue;
    }
    let content;
    try {
      content = utf8.decode(await readFile(candidate.abs));
    } catch (err) {
      if (err instanceof TypeError) {
        skipped.push({ path: candidate.path, reason: "not-utf8", detail: "not UTF-8 text" });
      } else {
        skipped.push({ path: candidate.path, reason: "unreadable", detail: `could not be read (${errorCode(err)})` });
      }
      continue;
    }
    if (setsServerSecret(content)) {
      skipped.push({ path: candidate.path, reason: "secret", detail: "sets sv_licenseKey or rcon_password" });
      continue;
    }
    files.push({ path: candidate.path, content });
    bytes += utf8Bytes(content);
  }

  checkLimits(files);
  return { dir: root, files, skipped, bytes };
}
