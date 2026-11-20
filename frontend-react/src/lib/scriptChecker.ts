/** The free Script Checker's pure half (pages/ScriptChecker.tsx renders it):
 * the limits the page checks before it sends anything, the result's grouping
 * and summary, the error sentences, and the page's FAQ. The limits mirror
 * backend/script_checker.py (CODE_EXTENSIONS, MAX_*); the server re-checks
 * everything. tests/scriptChecker.test.mjs loads this file straight in node. */

export const CHECKER_PATH = '/fivem-script-checker';

export const MAX_ZIP_BYTES = 2_000_000;
export const MAX_FILES = 50;
export const MAX_FILE_BYTES = 1_000_000;
export const MAX_TOTAL_BYTES = 2_000_000;
export const CODE_EXTENSIONS = ['cfg', 'css', 'html', 'js', 'json', 'lua'] as const;

export type Severity = 'error' | 'warning' | 'note';

export interface CheckFinding {
  rule: string;
  severity: Severity;
  file: string | null;
  line: number | null;
  message: string;
  fix: string;
}

export interface CheckResult {
  framework: string;
  framework_reason: string;
  errors: number;
  warnings: number;
  /** Notes: shown collapsed under "Minor notes", never counted in the summary. */
  minor: number;
  findings: CheckFinding[];
  checked: string[];
  notes: string[];
}

export interface PastedFile {
  name: string;
  content: string;
}

const EXTENSION_LIST = CODE_EXTENSIONS.map((e) => `.${e}`).join(', ');

export function cleanName(name: string): string {
  let out = name.trim().replace(/\\/g, '/');
  while (out.startsWith('./')) out = out.slice(2);
  return out;
}

function extension(name: string): string {
  const i = name.lastIndexOf('.');
  return i === -1 ? '' : name.slice(i + 1).toLowerCase();
}

/** Why a pasted file's name cannot be used, or null when it can. */
export function fileNameProblem(raw: string): string | null {
  const name = cleanName(raw);
  if (!name) return 'Give the file a name, like client.lua.';
  if (name.startsWith('/') || /^[A-Za-z]:/.test(name) || name.endsWith('/')
      || name.split('/').some((part) => part === '' || part === '.' || part === '..')) {
    return `'${name}' must be a path inside the resource folder, like client/main.lua.`;
  }
  if (name.length > 300) return 'That file name is too long.';
  if (!(CODE_EXTENSIONS as readonly string[]).includes(extension(name))) {
    return `'${name}' is not a code file. The checker reads ${EXTENSION_LIST}.`;
  }
  return null;
}

export function byteLength(text: string): number {
  return new TextEncoder().encode(text).length;
}

export function sizeText(bytes: number): string {
  if (bytes >= 1_000_000) return `${(Math.ceil(bytes / 100_000) / 10).toFixed(1)} MB`;
  return `${Math.ceil(bytes / 1000)} KB`;
}

/** Why the pasted files cannot be sent as they are, or null. Empty rows are
 * left out by the caller; this judges what is left. */
export function pasteProblem(files: PastedFile[]): string | null {
  if (files.length === 0) return 'Paste at least one file.';
  if (files.length > MAX_FILES) return `That is ${files.length} files; the checker takes up to ${MAX_FILES}.`;
  const seen = new Set<string>();
  let total = 0;
  for (const f of files) {
    const problem = fileNameProblem(f.name);
    if (problem) return problem;
    const name = cleanName(f.name);
    if (seen.has(name.toLowerCase())) return `'${name}' is listed twice.`;
    seen.add(name.toLowerCase());
    const size = byteLength(f.content);
    if (size > MAX_FILE_BYTES) return `'${name}' is ${sizeText(size)}; the checker reads files up to ${sizeText(MAX_FILE_BYTES)}.`;
    total += size;
    if (total > MAX_TOTAL_BYTES) return `The files add up to more than ${sizeText(MAX_TOTAL_BYTES)} of code.`;
  }
  return null;
}

/** Why a chosen zip cannot be sent, or null. */
export function zipProblem(name: string, size: number): string | null {
  if (!/\.zip$/i.test(name)) return 'Upload a .zip of the resource folder.';
  if (size === 0) return 'That zip is empty.';
  if (size > MAX_ZIP_BYTES) {
    return `That zip is ${sizeText(size)}; the checker takes zips up to ${sizeText(MAX_ZIP_BYTES)}. Zip only the resource's code folders (no images or sounds).`;
  }
  return null;
}

/** The files the page sends: rows with a name or content; a blank row is skipped. */
export function pastedFiles(rows: PastedFile[]): PastedFile[] {
  return rows
    .filter((r) => r.name.trim() || r.content.trim())
    .map((r) => ({ name: cleanName(r.name), content: r.content }));
}

export interface FindingGroup {
  file: string;
  findings: CheckFinding[];
}

const RESOURCE_GROUP = 'Resource';

/** The notes alone: optional dependencies and the like, which official
 * resources have too. The page shows them collapsed, after the real findings. */
export function noteFindings(result: CheckResult): CheckFinding[] {
  return result.findings.filter((f) => f.severity === 'note');
}

/** The backdoor rules (backend backdoor_scan.py). Their findings get a
 * section of their own in the result, shown on every check. */
export const BACKDOOR_RULES = ['manifest-hidden-script', 'backdoor-remote-code', 'backdoor-hidden-loader'] as const;

export const isBackdoorFinding = (f: CheckFinding) => (BACKDOOR_RULES as readonly string[]).includes(f.rule);

/** The backdoor findings, by file and line. */
export function backdoorFindings(result: CheckResult): CheckFinding[] {
  return result.findings.filter(isBackdoorFinding).sort((a, b) =>
    (a.file ?? '').localeCompare(b.file ?? '') || (a.line ?? 0) - (b.line ?? 0));
}

export interface BackdoorVerdict {
  found: number;
  /** Lua and JavaScript files the three scans read (the manifest is one). */
  scanned: number;
  title: string;
  text: string;
}

/** What the result's Backdoor check section says. A clean one names what was
 * looked for and never calls the resource safe: the scans know three shapes. */
export function backdoorVerdict(result: CheckResult): BackdoorVerdict {
  const found = backdoorFindings(result).length;
  const scanned = result.checked.filter((name) => /\.(lua|js)$/i.test(name)).length;
  const files = `${scanned} Lua and JavaScript file${scanned === 1 ? '' : 's'}`;
  if (found) {
    return {
      found, scanned,
      title: `${plural(found, 'backdoor pattern')} found`,
      text: `Found in ${files}. Open each line below before you start this resource on a server: a real backdoor gives whoever placed it control of the server.`,
    };
  }
  if (!scanned) {
    return {
      found, scanned,
      title: 'Nothing to scan',
      text: 'No Lua or JavaScript file was sent, so the backdoor scans had nothing to read.',
    };
  }
  return {
    found, scanned,
    title: 'No backdoor patterns found',
    text: `${files} scanned for a script hidden in the manifest, code downloaded at runtime and run, and loader names or web addresses hidden in encoded text. These are the three shapes the checker knows; a backdoor written another way is not found.`,
  };
}

/** Errors and warnings by file — fxmanifest.lua first, then by name, findings
 * without a file last — each group in line order (errors before warnings on
 * one line). Notes are left out (noteFindings), and so are the backdoor
 * findings when `backdoors` is false (the page lists them in their section). */
export function groupFindings(result: CheckResult, backdoors = true): FindingGroup[] {
  const groups = new Map<string, CheckFinding[]>();
  for (const f of result.findings) {
    if (f.severity === 'note') continue;
    if (!backdoors && isBackdoorFinding(f)) continue;
    const key = f.file ?? RESOURCE_GROUP;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(f);
  }
  const rank = (file: string) => (file.toLowerCase() === 'fxmanifest.lua' ? 0 : file === RESOURCE_GROUP ? 2 : 1);
  return [...groups.entries()]
    .sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b))
    .map(([file, findings]) => ({
      file,
      findings: [...findings].sort((x, y) =>
        (x.line ?? Number.MAX_SAFE_INTEGER) - (y.line ?? Number.MAX_SAFE_INTEGER)
        || (x.severity === 'error' ? 0 : 1) - (y.severity === 'error' ? 0 : 1)),
    }));
}

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? '' : 's'}`;
}

/** The result's one-line verdict: errors and warnings only, so a resource with
 * nothing but notes reads as clean. Never a claim that the script is correct:
 * these checks find what they look for and nothing more. */
export function summaryText(result: CheckResult): string {
  if (result.errors === 0 && result.warnings === 0) return 'No issues found by these checks.';
  const parts = [];
  if (result.errors) parts.push(plural(result.errors, 'error'));
  if (result.warnings) parts.push(plural(result.warnings, 'warning'));
  return parts.join(', ');
}

/** What the page says when a check could not run. Our own sentences and the
 * server's (a 400's reason, a 429's wait, a 503 `busy` — checks take turns on
 * the server) — never the files. */
export function checkErrorMessage(status: number | null, body: any): string {
  const server = typeof body?.detail?.message === 'string' ? body.detail.message : null;
  if (status === 429) return server ?? 'Too many checks from this network. Try again in an hour.';
  if (status === 400 && server) return server;
  if (status === 503 && server && body?.detail?.error === 'busy') return server;
  if (status === 413) return `That upload is too large. The checker takes zips up to ${sizeText(MAX_ZIP_BYTES)}.`;
  if (status === 422) return 'The request was refused. Check the file names and try again.';
  if (status === null) return 'Could not reach the checker. Check your connection and try again.';
  return 'The check could not run. Try again in a moment.';
}

/** `editor`: the link to /fivem-script-checker-editor (lib/checkerEditor.ts). */
export type CtaTarget = 'fix' | 'convert' | 'generate' | 'editor';

export const CTA_LINKS: { target: CtaTarget; label: string; to: string; note: string }[] = [
  { target: 'fix', label: 'Fix it with RPForge', to: '/scriptforge?mode=fix', note: 'Upload the zip with the console error and get the edits back as a diff.' },
  { target: 'convert', label: 'Convert it to another framework', to: '/scriptforge?mode=convert', note: 'ESX, QBCore or Qbox, the whole resource at once.' },
];

export const CHECKER_FAQ: { q: string; a: string }[] = [
  {
    q: 'Is my code uploaded or saved?',
    a: 'The files are sent to the checker, checked in memory and discarded with the response. Nothing is written to disk or kept: the only thing stored is a count of how often each rule fired. The links under a result open RPForge tools, and nothing is sent there unless you upload it yourself.',
  },
  {
    q: 'Does the checker use AI?',
    a: 'No. Every rule is a fixed check on the manifest and the code: the real Lua 5.4 compiler, a tokenizer that ignores comments and strings, and the FiveM facts listed above. The same result comes back every time for the same files.',
  },
  {
    q: 'What does "No issues found by these checks" mean?',
    a: 'That none of the rules on this page matched. It does not mean the script is correct or safe: logic bugs, exploitable events and anything a rule does not look for are not covered.',
  },
  {
    q: 'Can it find a backdoor?',
    a: 'It looks for three shapes: a script that downloads code and runs it (PerformHttpRequest with load, https.get with eval), the names load, eval or a web address hidden in escape codes or an encoded string, and a manifest entry pushed out of view or named like a hidden file. Heavier obfuscation and encrypted (Asset Escrow) files are not readable, so a clean result is not proof that a resource has none.',
  },
  {
    q: 'Which frameworks does it know?',
    a: 'QBCore, ESX and Qbox are detected from the manifest first and the code second, and standalone resources work too. The framework is shown with the result, and the framework-specific rules use it.',
  },
  {
    q: 'Why is a file in my manifest reported as missing?',
    a: 'In zip mode every manifest entry is matched against the files in the zip, patterns included. If the entry names a folder you did not zip, zip the whole resource folder; in paste mode the check is skipped.',
  },
];

export function checkerFaqJsonLd(): object {
  return {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    mainEntity: CHECKER_FAQ.map((f) => ({
      '@type': 'Question',
      name: f.q,
      acceptedAnswer: { '@type': 'Answer', text: f.a },
    })),
  };
}
