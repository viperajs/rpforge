import { CheckerLimitError } from "./errors.js";
import type { ResourceFile } from "./types.js";

/** The checker API's limits (1 MB = 1,000,000 bytes of UTF-8 text). */
export const LIMITS = Object.freeze({
  maxFiles: 50,
  maxFileBytes: 1_000_000,
  maxTotalBytes: 2_000_000,
  /** The whole JSON request; the API refuses one a little over 4 MB. */
  maxBodyBytes: 4_000_000,
  /** A file's path as it is sent, the folder's name included. */
  maxPathChars: 300,
});

/** For a folder that is not one resource: several inside it, or none. */
export const ONE_RESOURCE = "Check one resource at a time: the folder that holds its fxmanifest.lua.";
/** For one resource over a cap. "Check one resource at a time" told qb-core (66 code files) nothing. */
export const TOO_LARGE_FOR_ONE_CHECK =
  "It is one resource, but too large for one check: check its files one at a time instead.";
/** For files a caller put together itself. */
export const FEWER_FILES = "Check fewer files at a time.";

export function utf8Bytes(text: string): number {
  return Buffer.byteLength(text, "utf8");
}

/**
 * A size for a message. Rounded up, so a size over a limit never reads as the limit.
 */
export function formatBytes(bytes: number): string {
  if (bytes < 1000) return `${bytes} bytes`;
  if (bytes < 1_000_000) return `${Math.ceil(bytes / 1000)} KB`;
  return `${(Math.ceil(bytes / 100_000) / 10).toFixed(1).replace(/\.0$/, "")} MB`;
}

/**
 * Throws CheckerLimitError when `files` cannot be sent in one check.
 * `advice` ends the message for a cap on the files together: what to do
 * instead depends on where the files came from.
 */
export function checkLimits(files: readonly ResourceFile[], advice: string = FEWER_FILES): void {
  if (files.length === 0) {
    throw new CheckerLimitError(
      "no_files",
      "There are no files to check. The checker reads .lua, .js, .ts, .html, .json and .sql files.",
    );
  }
  if (files.length > LIMITS.maxFiles) {
    throw new CheckerLimitError(
      "too_many_files",
      `That is ${files.length} code files; the checker takes up to ${LIMITS.maxFiles} per check. ${advice}`,
    );
  }
  let total = 0;
  for (const file of files) {
    const size = utf8Bytes(file.content);
    if (size > LIMITS.maxFileBytes) {
      throw new CheckerLimitError(
        "file_too_large",
        `${file.path} is ${formatBytes(size)}; the checker takes files up to ${formatBytes(LIMITS.maxFileBytes)}.`,
      );
    }
    total += size;
  }
  if (total > LIMITS.maxTotalBytes) {
    throw new CheckerLimitError(
      "too_large",
      `These files add up to ${formatBytes(total)} of code; the checker takes up to ${formatBytes(LIMITS.maxTotalBytes)} per check. ${advice}`,
    );
  }
}
