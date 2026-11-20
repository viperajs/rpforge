import { lstat, readdir, readFile, stat } from "node:fs/promises";
import { basename, join, resolve } from "node:path";

import { CheckerLimitError } from "./errors.js";
import { LIMITS, ONE_RESOURCE, TOO_LARGE_FOR_ONE_CHECK, checkLimits, formatBytes, utf8Bytes } from "./limits.js";
import { refusedName } from "./names.js";
import { secretByName, serverSecret } from "./secrets.js";
import { MANIFEST_NAMES, type CollectedResource, type ResourceFile, type SkippedFile } from "./types.js";

/** File types the checker reads. fxmanifest.lua and __resource.lua are .lua files. */
export const CHECKED_EXTENSIONS: readonly string[] = [".lua", ".js", ".ts", ".html", ".json", ".sql"];
/**
 * Folders that are never read, at any depth. Not `dist`: a manifest can run a
 * built script (server_script 'dist/server.js'), and the web checker reads
 * it; the caps on files and size apply to it like to everything else.
 */
export const SKIPPED_FOLDERS: readonly string[] = ["node_modules", ".git", "stream"];
/** Files and folders looked at before the folder is judged too big to be one resource. */
export const MAX_ENTRIES = 20_000;

// fatal: text that is not UTF-8 is never sent with its bytes replaced. A
// leading BOM is dropped (ignoreBOM is false), nothing else changes.
const utf8 = new TextDecoder("utf-8", { fatal: true });

// Windows-1252 is latin1 except for 0x80–0x9F. Decoded by hand: a Node built
// with a small ICU has no TextDecoder for it.
const CP1252_HIGH = "€\u0081‚ƒ„…†‡ˆ‰Š‹Œ\u008dŽ\u008f\u0090‘’“”•–—˜™š›œ\u009džŸ";

function windows1252(bytes: Buffer): string {
  return bytes.toString("latin1").replace(/[\u0080-\u009f]/g, (c) => CP1252_HIGH[c.charCodeAt(0) - 0x80] ?? c);
}

/**
 * A file's text, or null for UTF-16 and binary files. Text that is not UTF-8
 * is read as windows-1252, the encoding an old resource is most often saved
 * in: its code is ASCII either way, and a file left out is a file not checked.
 */
function decode(bytes: Buffer): string | null {
  try {
    return utf8.decode(bytes);
  } catch (err) {
    if (!(err instanceof TypeError)) throw err;
  }
  const utf16 = bytes.length >= 2 && ((bytes[0] === 0xff && bytes[1] === 0xfe) || (bytes[0] === 0xfe && bytes[1] === 0xff));
  if (utf16 || bytes.includes(0)) return null;
  return windows1252(bytes);
}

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
 * .js, .ts, .html, .json and .sql file, except in node_modules, .git and
 * stream folders. Never returns server.cfg, .env files, key or certificate
 * files, or a file that names sv_licenseKey or rcon_password other than in a
 * GetConvar read or holds a license key — those, and everything else left
 * out, are in `skipped` with the reason.
 *
 * Throws CheckerLimitError, before any file is opened, when the folder has no
 * manifest at its top (it is not a resource: nothing in it is anyone's to
 * send) or is over the checker's file count, and after reading when the code
 * is over 2 MB.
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
  // order is the same on every machine. Only names are read here.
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
      const badName = refusedName(entry.name);
      if (badName) {
        skipped.push({ path: entry.isDirectory() ? `${path}/` : path, reason: "name", detail: badName });
        continue;
      }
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
      if (path.length > LIMITS.maxPathChars) {
        skipped.push({ path, reason: "name", detail: `a path over ${LIMITS.maxPathChars} characters` });
        continue;
      }
      candidates.push({ path, abs: join(absDir, entry.name) });
    }
  }

  const inside = [...nestedManifests].sort();
  if (!rootManifest) {
    if (inside.length > 0) {
      const what = inside.length === 1 ? "a folder inside it has one" : `${inside.length} folders inside it have one`;
      throw new CheckerLimitError(
        "several_resources",
        `${root} has no fxmanifest.lua, but ${what} (${listed(inside)}). ${ONE_RESOURCE}`,
      );
    }
    // Until 2026-11-20 any folder was taken: asked to check ~/.docker, the
    // client sent its config.json. A folder with no manifest is not a
    // resource, whatever code files it holds.
    throw new CheckerLimitError(
      "no_manifest",
      `${root} has no fxmanifest.lua, so it is not a FiveM resource folder. Pass the folder that holds the resource's fxmanifest.lua.`,
    );
  }
  // A resource over a cap is told so. Only one that holds other resources is
  // told to check one at a time.
  const advice =
    inside.length === 0
      ? TOO_LARGE_FOR_ONE_CHECK
      : `${inside.length === 1 ? "A folder inside it has a manifest of its own" : `${inside.length} folders inside it have a manifest of their own`} (${listed(inside)}). ${ONE_RESOURCE}`;
  // Counted before anything is read: a folder of code is refused without reading it.
  if (candidates.length > LIMITS.maxFiles) {
    throw new CheckerLimitError(
      "too_many_files",
      `${root} has ${candidates.length} code files; the checker takes up to ${LIMITS.maxFiles} per check. ${advice}`,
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
      content = decode(await readFile(candidate.abs));
    } catch (err) {
      skipped.push({ path: candidate.path, reason: "unreadable", detail: `could not be read (${errorCode(err)})` });
      continue;
    }
    if (content === null) {
      skipped.push({ path: candidate.path, reason: "not-utf8", detail: "UTF-16 or binary, not UTF-8 text" });
      continue;
    }
    const secret = serverSecret(content);
    if (secret) {
      skipped.push({ path: candidate.path, reason: "secret", detail: secret });
      continue;
    }
    // Text read as windows-1252 can grow past the cap once it is UTF-8.
    const sentBytes = utf8Bytes(content);
    if (sentBytes > LIMITS.maxFileBytes) {
      skipped.push({
        path: candidate.path,
        reason: "too-large",
        detail: `${formatBytes(sentBytes)} as UTF-8, over the checker's ${formatBytes(LIMITS.maxFileBytes)} per file`,
      });
      continue;
    }
    files.push({ path: candidate.path, content });
    bytes += sentBytes;
  }

  checkLimits(files, advice);
  return { dir: root, name: basename(root), files, skipped, bytes };
}
