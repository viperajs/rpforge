/** Severity of a finding, as the checker API reports it. */
export type Severity = "error" | "warning" | "info";

/** The framework hint the API accepts. "auto" lets the checker detect it. */
export type Framework = "auto" | "qbcore" | "qbox" | "esx" | "standalone";

export const FRAMEWORKS: readonly Framework[] = ["auto", "qbcore", "qbox", "esx", "standalone"];

/** Which client sent a check (the API's optional `client` field). */
export type ClientName = "mcp" | "vscode" | "web";

/** One file as it is sent: a POSIX path relative to the resource folder and its text. */
export interface ResourceFile {
  path: string;
  content: string;
}

/**
 * Why a file or folder was not sent.
 * - secret: server.cfg, .env files, key/certificate files, or a file that sets
 *   sv_licenseKey or rcon_password. Never sent.
 * - folder: node_modules, .git, dist and stream folders, which are not read at all.
 * - file-type: not a type the checker reads.
 * - too-large: over the checker's per-file limit.
 * - symlink: links are not followed.
 * - not-utf8: the file is not UTF-8 text.
 * - unreadable: the file or folder could not be read.
 */
export type SkipReason = "secret" | "folder" | "file-type" | "too-large" | "symlink" | "not-utf8" | "unreadable";

export interface SkippedFile {
  /** POSIX path relative to the resource folder; folders end with "/". */
  path: string;
  reason: SkipReason;
  /** A few words for people, e.g. "server config". */
  detail: string;
}

export interface CollectedResource {
  /** The resource folder, absolute. */
  dir: string;
  /** What would be sent, in a stable order. Content is the file's text with its line breaks as they are (a UTF-8 BOM is dropped). */
  files: ResourceFile[];
  /** Everything that is not sent, with the reason. */
  skipped: SkippedFile[];
  /** UTF-8 bytes of all file contents together. */
  bytes: number;
}

export interface Finding {
  ruleId: string;
  severity: Severity;
  /** The path as it was sent, or null for a finding about the whole resource. */
  file: string | null;
  /** 1-based line in the content that was sent, or null. */
  line: number | null;
  /** 1-based column, or null (no rule reports columns yet). */
  column: number | null;
  message: string;
  hint: string | null;
  docsUrl: string | null;
}

/** Totals found. Each rule lists a limited number of findings, so a total can exceed what `findings` holds. */
export interface Summary {
  errors: number;
  warnings: number;
  info: number;
}

export interface CheckResult {
  checkerVersion: string | null;
  rulesVersion: string | null;
  /** The framework the checker detected, e.g. "QBCore", "Multi-framework" or "Unknown". */
  framework: string;
  summary: Summary;
  findings: Finding[];
  notes: string[];
  /** The API's JSON answer as it came. */
  raw: unknown;
}

export interface Rule {
  ruleId: string;
  severity: Severity;
  title: string;
  description: string;
  hint: string | null;
  docsUrl: string | null;
}

export interface RulesResult {
  rules: Rule[];
  /** The API's JSON answer as it came. */
  raw: unknown;
}

export interface RequestOptions {
  /** The API's origin. Default: env RPFORGE_API_URL, else https://www.rpforge.co. */
  baseUrl?: string;
  /** Milliseconds before a request is given up. Default 60000. */
  timeoutMs?: number;
  signal?: AbortSignal;
  /** A fetch to use instead of the global one (tests). */
  fetch?: typeof fetch;
}

export interface CheckOptions extends RequestOptions {
  framework?: Framework;
  client?: ClientName;
  /** At most 64 characters are sent. */
  clientVersion?: string;
}
