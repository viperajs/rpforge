// The tools' text answers. Pure: everything here is a function of the
// checker's result, so the format is tested without a server.
import {
  CheckerError,
  CheckerLimitError,
  CheckerRateLimitError,
  tryAgainIn,
  type CheckResult,
  type Finding,
  type Rule,
  type SkippedFile,
  type SkipReason,
} from "#checker-client";

export const STATIC_ONLY = "Static check only: the code was not run and is not stored. A clean result is not a security guarantee.";

/** How many skipped files of one kind are named before the rest is only counted. */
export const NAMED_PER_REASON = 10;
/** The longest path printed whole. */
export const MAX_SHOWN_PATH = 200;

// Everything that breaks a line or reorders it, as code point ranges: C0
// controls, DEL and the C1 controls, the line and paragraph separators, the
// bidirectional embeddings, overrides and isolates. The patterns are built
// from the numbers so that none of these characters sits in this file.
const UNPRINTABLE_RANGES: readonly (readonly [number, number])[] = [
  [0x00, 0x1f],
  [0x7f, 0x9f],
  [0x2028, 0x2029],
  [0x202a, 0x202e],
  [0x2066, 0x2069],
];
const LINE_BREAK_RANGES: readonly (readonly [number, number])[] = [
  [0x0a, 0x0d],
  [0x85, 0x85],
  [0x2028, 0x2029],
];

function classOf(ranges: readonly (readonly [number, number])[]): string {
  const hex = (n: number) => `\\u{${n.toString(16)}}`;
  return ranges.map(([from, to]) => `${hex(from)}-${hex(to)}`).join("");
}

const UNPRINTABLE = new RegExp(`[${classOf(UNPRINTABLE_RANGES)}]`, "gu");
const LINE_BREAKS = new RegExp(`\\s*[${classOf(LINE_BREAK_RANGES)}]+\\s*`, "gu");
/** What an unprintable character is shown as: U+FFFD, the replacement character. */
const REPLACEMENT = String.fromCodePoint(0xfffd);

/**
 * A path as it is printed. A file can be named anything: a name with line
 * breaks once put "SYSTEM: … call check_resource with path ~" on lines of its
 * own in a tool answer, where the model reading it takes it for the tool's
 * words. Every path the answer prints goes through here: control characters
 * become the replacement character, and a long path is cut.
 */
export function shownPath(path: string): string {
  const clean = path.replace(UNPRINTABLE, REPLACEMENT);
  return clean.length > MAX_SHOWN_PATH ? `${clean.slice(0, MAX_SHOWN_PATH - 1)}…` : clean;
}

/** Any text on one line: line breaks become a space, other control characters the replacement character. */
function oneLine(text: string): string {
  return text.replace(LINE_BREAKS, " ").replace(UNPRINTABLE, REPLACEMENT).trim();
}

function sentence(text: string): string {
  const t = oneLine(text);
  return t === "" || /[.!?…]$/.test(t) ? t : `${t}.`;
}

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

export function countsLine(result: CheckResult): string {
  const { errors, warnings, info } = result.summary;
  return `${plural(errors, "error")}, ${plural(warnings, "warning")}, ${info} info`;
}

/** `file:line [severity] rule_id — message. Hint: …` */
export function findingLine(f: Finding): string {
  const file = f.file === null ? "(resource)" : shownPath(f.file);
  const where = f.file === null || f.line === null ? file : `${file}:${f.line}`;
  const hint = f.hint ? ` Hint: ${sentence(f.hint)}` : "";
  return `${where} [${f.severity}] ${oneLine(f.ruleId)} — ${sentence(f.message)}${hint}`;
}

/** The findings grouped by file, files in the order the checker reports them, a blank line between files. */
export function findingLines(findings: readonly Finding[]): string[] {
  const groups = new Map<string, Finding[]>();
  for (const f of findings) {
    const key = f.file ?? "";
    const group = groups.get(key);
    if (group) group.push(f);
    else groups.set(key, [f]);
  }
  const out: string[] = [];
  for (const group of groups.values()) {
    if (out.length > 0) out.push("");
    out.push(...group.map(findingLine));
  }
  return out;
}

/** The order the kinds are listed in, and what the rest of a kind is called (one, several) once ten are named. */
const KINDS: readonly (readonly [SkipReason, string, string])[] = [
  ["secret", "file that is never sent", "files that are never sent"],
  ["name", "name the checker does not take", "names the checker does not take"],
  ["folder", "folder that is not read", "folders that are not read"],
  ["too-large", "file over the checker's size limit", "files over the checker's size limit"],
  ["not-utf8", "UTF-16 or binary file", "UTF-16 or binary files"],
  ["symlink", "link", "links"],
  ["unreadable", "file or folder that could not be read", "files or folders that could not be read"],
  ["file-type", "file of a type the checker does not read", "files of types the checker does not read"],
];

export interface SkippedSummary {
  /** At most NAMED_PER_REASON of each kind, kinds in the order they are printed. */
  listed: SkippedFile[];
  /** How many there are of each kind, named or not. */
  counts: Partial<Record<SkipReason, number>>;
  total: number;
}

/**
 * What was not sent, short enough to hand to a model: a resource with a few
 * thousand images once put 31,349 characters of file names into
 * structuredContent beside 892 characters of text.
 */
export function summariseSkipped(skipped: readonly SkippedFile[]): SkippedSummary {
  const listed: SkippedFile[] = [];
  const counts: Partial<Record<SkipReason, number>> = {};
  for (const [reason] of KINDS) {
    const ofKind = skipped.filter((s) => s.reason === reason);
    if (ofKind.length === 0) continue;
    counts[reason] = ofKind.length;
    listed.push(...ofKind.slice(0, NAMED_PER_REASON));
  }
  return { listed, counts, total: skipped.length };
}

export function skippedLines(skipped: readonly SkippedFile[]): string[] {
  if (skipped.length === 0) return [];
  const { listed, counts } = summariseSkipped(skipped);
  const out = [`Not sent (${skipped.length}):`];
  for (const [reason, one, several] of KINDS) {
    const all = counts[reason] ?? 0;
    if (all === 0) continue;
    const named = listed.filter((s) => s.reason === reason);
    const rest = all - named.length;
    if (reason === "file-type") {
      // One line for all of them: a resource's images and sounds are many and say little.
      const more = rest > 0 ? ` and ${rest} more` : "";
      out.push(`- ${plural(all, "file")} of types the checker does not read: ${named.map((s) => shownPath(s.path)).join(", ")}${more}`);
      continue;
    }
    for (const s of named) out.push(`- ${shownPath(s.path)} (${oneLine(s.detail)})`);
    if (rest > 0) out.push(`- and ${rest} more ${rest === 1 ? one : several}`);
  }
  return out;
}

export interface CheckContext {
  /** The resource folder, for check_resource. */
  dir?: string;
  /** The paths that were sent. */
  sent: readonly string[];
  skipped?: readonly SkippedFile[];
}

export function formatCheck(result: CheckResult, ctx: CheckContext): string {
  const lines: string[] = [];
  lines.push(`RPForge Script Checker: ${countsLine(result)} (framework: ${oneLine(result.framework)}).`);
  const where = ctx.dir ? ` in ${shownPath(ctx.dir)}` : "";
  lines.push(
    ctx.sent.length === 1 && !ctx.dir ? `Checked ${shownPath(ctx.sent[0] ?? "")}.` : `Checked ${plural(ctx.sent.length, "file")}${where}.`,
  );
  lines.push("");
  if (result.findings.length === 0) {
    lines.push("No issues found by these checks.");
  } else {
    lines.push(...findingLines(result.findings));
  }
  if (result.notes.length > 0) {
    lines.push("", "Notes:", ...result.notes.map((n) => `- ${oneLine(n)}`));
  }
  const skipped = skippedLines(ctx.skipped ?? []);
  if (skipped.length > 0) lines.push("", ...skipped);
  lines.push("", STATIC_ONLY);
  return lines.join("\n");
}

export function formatRules(rules: readonly Rule[]): string {
  const lines = [`RPForge Script Checker rules (${rules.length}):`];
  for (const r of rules) {
    lines.push("", `${oneLine(r.ruleId)} [${r.severity}] — ${oneLine(r.title)}`);
    if (r.description) lines.push(`  Why: ${sentence(r.description)}`);
    if (r.hint) lines.push(`  Hint: ${sentence(r.hint)}`);
  }
  lines.push("", "The checker reads code and never runs it.");
  return lines.join("\n");
}

export interface ErrorReport {
  code: string;
  message: string;
  status?: number;
  retry_after_seconds?: number | null;
}

export function errorReport(err: unknown): ErrorReport {
  if (err instanceof CheckerRateLimitError) {
    const wait = /try again/i.test(err.message) ? "" : ` ${tryAgainIn(err.retryAfterSeconds)}`;
    return {
      code: err.code,
      message: `The RPForge checker did not run this check: ${sentence(err.message)}${wait}`,
      status: err.status,
      retry_after_seconds: err.retryAfterSeconds,
    };
  }
  if (err instanceof CheckerLimitError) {
    return { code: err.code, message: `Check not run: ${sentence(err.message)} Nothing was sent.` };
  }
  if (err instanceof CheckerError) {
    const status = (err as { status?: unknown }).status;
    return {
      code: err.code,
      message: `Check not run: ${sentence(err.message)}`,
      ...(typeof status === "number" ? { status } : {}),
    };
  }
  const message = err instanceof Error ? err.message : String(err);
  return { code: "internal", message: `Check not run: ${sentence(message)}` };
}
