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
} from "#checker-client";

export const STATIC_ONLY = "Static check only: the code was not run and is not stored. A clean result is not a security guarantee.";

/** How many "other type" files are named before the rest is only counted. */
const NAMED_OTHER_FILES = 10;

function oneLine(text: string): string {
  return text.replace(/\s*\n\s*/g, " ").trim();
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
  const where = f.file === null ? "(resource)" : f.line === null ? f.file : `${f.file}:${f.line}`;
  const hint = f.hint ? ` Hint: ${sentence(f.hint)}` : "";
  return `${where} [${f.severity}] ${f.ruleId} — ${sentence(f.message)}${hint}`;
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

export function skippedLines(skipped: readonly SkippedFile[]): string[] {
  if (skipped.length === 0) return [];
  const listed = skipped.filter((s) => s.reason !== "file-type");
  const others = skipped.filter((s) => s.reason === "file-type");
  const order = ["secret", "folder", "too-large", "not-utf8", "symlink", "unreadable"];
  listed.sort((a, b) => order.indexOf(a.reason) - order.indexOf(b.reason));
  const out = [`Not sent (${skipped.length}):`];
  for (const s of listed) out.push(`- ${s.path} (${s.detail})`);
  if (others.length > 0) {
    const named = others.slice(0, NAMED_OTHER_FILES).map((s) => s.path);
    const rest = others.length - named.length;
    out.push(
      `- ${plural(others.length, "file")} of types the checker does not read: ${named.join(", ")}${rest > 0 ? ` and ${rest} more` : ""}`,
    );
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
  lines.push(`RPForge Script Checker: ${countsLine(result)} (framework: ${result.framework}).`);
  const where = ctx.dir ? ` in ${ctx.dir}` : "";
  lines.push(
    ctx.sent.length === 1 && !ctx.dir ? `Checked ${ctx.sent[0]}.` : `Checked ${plural(ctx.sent.length, "file")}${where}.`,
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
    lines.push("", `${r.ruleId} [${r.severity}] — ${oneLine(r.title)}`);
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
