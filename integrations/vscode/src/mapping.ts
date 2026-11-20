// Where a checker finding goes in the editor: which of the files that were
// sent, which 0-based range, which severity. Pure — no `vscode` import — so
// node --test runs it (test/unit/mapping.test.ts).

/** A finding as @rpforge/checker-client returns it. */
export interface FindingLike {
  ruleId: string;
  severity: string;
  /** Exactly the path that was sent, or null for a finding about the resource. */
  file: string | null;
  /** 1-based, or null. */
  line: number | null;
  /** 1-based, or null (the API sends null for now). */
  column: number | null;
  message: string;
  hint: string | null;
  docsUrl: string | null;
}

export type Level = 'error' | 'warning' | 'info';

export interface Range0 {
  startLine: number;
  startCharacter: number;
  endLine: number;
  endCharacter: number;
}

export interface Placed {
  /** One of the sent paths. */
  path: string;
  range: Range0;
  level: Level;
  message: string;
  ruleId: string;
  /** An http(s) address, or undefined. */
  docsUrl: string | undefined;
}

/** The API's severities onto the Problems panel's. Anything unknown is
 * shown, as information, rather than dropped. */
export function levelOf(severity: string): Level {
  if (severity === 'error') return 'error';
  if (severity === 'warning') return 'warning';
  return 'info';
}

/** The editor's line breaks: \r\n, \n and a lone \r. */
export function splitLines(text: string): string[] {
  return text.split(/\r\n|\r|\n/);
}

function positive(n: number | null | undefined): n is number {
  return typeof n === 'number' && Number.isInteger(n) && n >= 1;
}

/**
 * The 0-based range a 1-based line (and column) covers in `text`.
 * No column: from the line's first non-blank character to its end, so the
 * squiggle sits under the code and not under the indentation. No line, or a
 * line that is not a positive whole number: the first line. A line past the
 * end of the text: the last line (the file changed since it was sent).
 * Unknown text: the line's start, which the editor widens to the word there.
 */
export function lineRange(text: string | undefined, line: number | null | undefined,
  column?: number | null): Range0 {
  let index = positive(line) ? line - 1 : 0;
  if (text === undefined) {
    const start = positive(column) ? column - 1 : 0;
    return { startLine: index, startCharacter: start, endLine: index, endCharacter: start };
  }
  const lines = splitLines(text);
  if (index > lines.length - 1) index = lines.length - 1;
  const lineText = lines[index];
  const end = lineText.length;
  let start: number;
  if (positive(column)) {
    start = Math.min(column - 1, end);
  } else {
    const first = /\S/.exec(lineText);
    start = first ? first.index : 0;
  }
  return { startLine: index, startCharacter: start, endLine: index, endCharacter: end };
}

/** A docs address the editor may open: absolute http(s) only, so an answer
 * can never turn a rule code into a command: or file: link. */
export function docsTarget(url: string | null | undefined): string | undefined {
  if (!url) return undefined;
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'https:' || parsed.protocol === 'http:' ? parsed.toString() : undefined;
  } catch {
    return undefined;
  }
}

function normalise(p: string): string {
  return p.replace(/\\/g, '/').replace(/^(\.\/)+/, '').replace(/^\/+/, '');
}

/** The sent path a finding's `file` names: the same string, else the same
 * path written with backslashes or a leading ./, else the same path in
 * another case. Undefined when it names none of them. */
export function sentPath(file: string, sent: readonly string[]): string | undefined {
  if (sent.includes(file)) return file;
  const want = normalise(file);
  const exact = sent.find((p) => normalise(p) === want);
  if (exact !== undefined) return exact;
  const lower = want.toLowerCase();
  return sent.find((p) => normalise(p).toLowerCase() === lower);
}

/** The text shown in the Problems panel: the message, then the hint on a
 * line of its own when it says something more. */
export function messageOf(f: Pick<FindingLike, 'message' | 'hint'>): string {
  const message = f.message.trim();
  const hint = (f.hint ?? '').trim();
  return hint && hint !== message ? `${message}\n${hint}` : message;
}

/**
 * Every finding placed on one of the sent files.
 * `texts` holds what was sent, by path. `fallback` takes a finding with no
 * file, or with a file that was not sent (its name then opens the message):
 * the manifest for a resource check, the file itself for a file check.
 */
export function placeFindings(findings: readonly FindingLike[], texts: ReadonlyMap<string, string>,
  fallback: string): Placed[] {
  const sent = [...texts.keys()];
  return findings.map((f) => {
    const named = f.file === null ? undefined : sentPath(f.file, sent);
    const path = named ?? fallback;
    const message = messageOf(f);
    const onOther = f.file !== null && named === undefined;
    return {
      path,
      // A finding moved onto the fallback keeps no line: its line is another file's.
      range: onOther ? lineRange(texts.get(path), 1) : lineRange(texts.get(path), f.line, f.column),
      level: levelOf(f.severity),
      message: onOther ? `${f.file}: ${message}` : message,
      ruleId: f.ruleId,
      docsUrl: docsTarget(f.docsUrl),
    };
  });
}

/** `placeFindings` grouped by path, in the order the files were sent. */
export function groupByPath(placed: readonly Placed[]): Map<string, Placed[]> {
  const out = new Map<string, Placed[]>();
  for (const p of placed) {
    const list = out.get(p.path);
    if (list) list.push(p);
    else out.set(p.path, [p]);
  }
  return out;
}
