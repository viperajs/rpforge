// The status bar's words and the Output channel's summary line. Pure.

export interface Counts {
  errors: number;
  warnings: number;
  info?: number;
}

function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** "2 errors, 3 warnings", "1 error", "3 warnings"; "" when both are 0.
 * Information findings are left out, as on the website's summary. */
export function countsText(c: Counts): string {
  const parts: string[] = [];
  if (c.errors > 0) parts.push(plural(c.errors, 'error', 'errors'));
  if (c.warnings > 0) parts.push(plural(c.warnings, 'warning', 'warnings'));
  return parts.join(', ');
}

/** "RPForge: 2 errors, 3 warnings" or "RPForge: clean". */
export function resultStatus(c: Counts): string {
  const text = countsText(c);
  return `RPForge: ${text || 'clean'}`;
}

/** Whole minutes until `seconds` have passed, at least 1. */
export function minutesLeft(seconds: number): number {
  return Math.max(1, Math.ceil(seconds / 60));
}

/** How long to hold back after a 429 or a busy 503 that does not say. */
export const DEFAULT_WAIT_SECONDS = 60;

/** The wait after a refusal: its Retry-After, else a minute. Never no wait
 * at all — without one, every save sent the resource again. */
export function waitSeconds(retryAfterSeconds: number | null): number {
  return retryAfterSeconds === null ? DEFAULT_WAIT_SECONDS : retryAfterSeconds;
}

/** "RPForge: rate limited, retry in 12 min" ("RPForge: checker busy, …" for a
 * 503). Without a time, none is promised. */
export function waitStatus(kind: 'rate_limited' | 'busy', secondsLeft: number | null): string {
  const what = kind === 'busy' ? 'checker busy' : 'rate limited';
  if (secondsLeft === null) return `RPForge: ${what}`;
  return `RPForge: ${what}, retry in ${minutesLeft(secondsLeft)} min`;
}

/** The Output channel's result line, information findings included. */
export function summaryLine(c: Counts): string {
  const info = c.info ?? 0;
  const parts = [plural(c.errors, 'error', 'errors'), plural(c.warnings, 'warning', 'warnings')];
  parts.push(`${info} info`);
  return parts.join(', ');
}
