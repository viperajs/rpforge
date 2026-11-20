import { CheckerApiError, CheckerError, CheckerLimitError, CheckerNetworkError, CheckerRateLimitError } from "./errors.js";
import { FEWER_FILES, LIMITS, checkLimits, formatBytes, utf8Bytes } from "./limits.js";
import { sendableFolderName } from "./names.js";
import {
  FRAMEWORKS,
  MANIFEST_NAMES,
  type CheckOptions,
  type CheckResult,
  type Finding,
  type RequestOptions,
  type ResourceFile,
  type Rule,
  type RulesResult,
  type Severity,
  type Summary,
} from "./types.js";

/**
 * Where the checker API is served: the backend's own address. The one place
 * it is written (the editor extension's rpforge.apiUrl default is tested
 * against it). Decided 2026-11-20: the website's address answers 404 for
 * /api/v1, which made every tool of a freshly installed client fail.
 */
export const DEFAULT_BASE_URL = "https://rpforge.onrender.com";
export const BASE_URL_ENV = "RPFORGE_API_URL";
export const DEFAULT_TIMEOUT_MS = 60_000;
export const CHECK_PATH = "/api/v1/check";
export const RULES_PATH = "/api/v1/rules";

const MAX_ERROR_MESSAGE_CHARS = 500;

type Json = Record<string, unknown>;

function isObject(value: unknown): value is Json {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function str(value: unknown): string | null {
  return typeof value === "string" && value.trim() !== "" ? value : null;
}

function int(value: unknown): number | null {
  return typeof value === "number" && Number.isInteger(value) ? value : null;
}

function count(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 ? Math.floor(value) : null;
}

function severity(value: unknown): Severity {
  if (value === "error" || value === "warning") return value;
  return "info"; // "info", and "note" as the web checker calls it
}

/**
 * The API origin, without a trailing slash: `explicit`, else env
 * RPFORGE_API_URL, else DEFAULT_BASE_URL.
 */
export function resolveBaseUrl(explicit?: string): string {
  const fromEnv = typeof process === "undefined" ? undefined : process.env[BASE_URL_ENV]?.trim();
  const source = explicit?.trim() ? "The base URL" : fromEnv ? BASE_URL_ENV : "The default base URL";
  const raw = explicit?.trim() || fromEnv || DEFAULT_BASE_URL;
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    throw new CheckerError("bad_config", `${source} is not a URL: ${raw}`);
  }
  if (url.protocol !== "https:" && url.protocol !== "http:") {
    throw new CheckerError("bad_config", `${source} must start with https:// or http://: ${raw}`);
  }
  if (url.username || url.password) {
    throw new CheckerError("bad_config", `${source} must not hold a user name or password.`);
  }
  url.search = "";
  url.hash = "";
  return url.toString().replace(/\/+$/, "");
}

/** Seconds from a Retry-After header (seconds or an HTTP date), or null. */
export function parseRetryAfter(header: string | null, now: number = Date.now()): number | null {
  if (!header) return null;
  const value = header.trim();
  if (/^\d+$/.test(value)) return Number(value);
  const when = Date.parse(value);
  return Number.isNaN(when) ? null : Math.max(0, Math.ceil((when - now) / 1000));
}

export function tryAgainIn(seconds: number | null): string {
  if (seconds === null) return "Try again later.";
  if (seconds < 60) return `Try again in ${Math.max(1, seconds)} second${seconds === 1 ? "" : "s"}.`;
  const minutes = Math.ceil(seconds / 60);
  return `Try again in ${minutes} minute${minutes === 1 ? "" : "s"}.`;
}

interface ErrorBody {
  code: string | null;
  message: string | null;
  retryAfter: number | null;
}

/** The API's {"error": {code, message}}, and the shapes the rest of the backend answers with. */
function readErrorBody(json: unknown): ErrorBody {
  const out: ErrorBody = { code: null, message: null, retryAfter: null };
  if (!isObject(json)) return out;
  const error = json.error;
  const detail = json.detail;
  if (isObject(error)) {
    out.code = str(error.code);
    out.message = str(error.message);
    out.retryAfter = count(error.retry_after);
  } else if (typeof error === "string") {
    out.code = str(error);
    out.message = str(json.message);
  } else if (isObject(detail)) {
    out.code = str(detail.error) ?? str(detail.code);
    out.message = str(detail.message);
    out.retryAfter = count(detail.retry_after);
  } else if (typeof detail === "string") {
    out.message = str(detail);
  } else if (Array.isArray(detail) && isObject(detail[0])) {
    out.code = "bad_input";
    out.message = str(detail[0].msg);
  } else {
    out.message = str(json.message);
  }
  if (out.message && out.message.length > MAX_ERROR_MESSAGE_CHARS) {
    out.message = `${out.message.slice(0, MAX_ERROR_MESSAGE_CHARS)}…`;
  }
  return out;
}

function errorFor(status: number, headers: Headers, json: unknown, base: string): CheckerError {
  const body = readErrorBody(json);
  if (status === 429 || (status === 503 && body.code === "busy")) {
    const retry = parseRetryAfter(headers.get("retry-after")) ?? body.retryAfter;
    if (status === 429) {
      return new CheckerRateLimitError(
        "rate_limited",
        status,
        body.message ?? `Too many checks from this address. ${tryAgainIn(retry)}`,
        retry,
      );
    }
    return new CheckerRateLimitError("busy", status, body.message ?? `The checker is busy. ${tryAgainIn(retry)}`, retry);
  }
  // Any 404 that is not the API's own: an HTML page, or another site's JSON
  // ({"error": {"code": "404", "message": "The page could not be found"}},
  // which used to be passed on as the whole explanation).
  if (status === 404 && body.code !== "not_found") {
    return new CheckerApiError(
      status,
      "not_found",
      `There is no RPForge checker API at ${base} (HTTP 404). Set ${BASE_URL_ENV} to the API's address.`,
    );
  }
  if (status === 413) {
    return new CheckerApiError(
      status,
      body.code ?? "payload_too_large",
      body.message ?? `The request is too large for the checker. ${FEWER_FILES}`,
    );
  }
  return new CheckerApiError(status, body.code ?? `http_${status}`, body.message ?? `The RPForge checker answered HTTP ${status}.`);
}

function seconds(ms: number): string {
  const n = Math.max(1, Math.ceil(ms / 1000));
  return `${n} second${n === 1 ? "" : "s"}`;
}

function networkReason(err: unknown): string {
  const cause = (err as { cause?: { code?: unknown } } | null)?.cause;
  return typeof cause?.code === "string" ? ` (${cause.code})` : "";
}

async function request(method: "GET" | "POST", path: string, body: string | undefined, opts: RequestOptions): Promise<unknown> {
  const base = resolveBaseUrl(opts.baseUrl);
  const doFetch = opts.fetch ?? globalThis.fetch;
  if (typeof doFetch !== "function") {
    throw new CheckerNetworkError("network", "This Node.js has no fetch. Use Node.js 18 or newer.");
  }
  const timeoutMs = opts.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const onAbort = () => controller.abort();
  if (opts.signal?.aborted) controller.abort();
  else opts.signal?.addEventListener("abort", onAbort, { once: true });

  const headers: Record<string, string> = { accept: "application/json" };
  if (body !== undefined) headers["content-type"] = "application/json";

  let status: number;
  let responseHeaders: Headers;
  let text: string;
  try {
    const response = await doFetch(`${base}${path}`, { method, headers, body, signal: controller.signal });
    status = response.status;
    responseHeaders = response.headers;
    text = await response.text();
  } catch (err) {
    if (timedOut) {
      throw new CheckerNetworkError(
        "timeout",
        `The RPForge checker at ${base} did not answer within ${seconds(timeoutMs)}. Try again in a minute.`,
        { cause: err },
      );
    }
    if (opts.signal?.aborted) {
      throw new CheckerNetworkError("aborted", "The check was cancelled.", { cause: err });
    }
    throw new CheckerNetworkError(
      "network",
      `Could not reach the RPForge checker at ${base}${networkReason(err)}. Check the internet connection${
        base === DEFAULT_BASE_URL ? "" : ` and ${BASE_URL_ENV}`
      }.`,
      { cause: err },
    );
  } finally {
    clearTimeout(timer);
    opts.signal?.removeEventListener("abort", onAbort);
  }

  let json: unknown;
  try {
    json = text === "" ? undefined : JSON.parse(text);
  } catch {
    json = undefined;
  }
  if (status >= 200 && status < 300) {
    if (json === undefined) {
      throw new CheckerApiError(status, "bad_response", `The RPForge checker at ${base} answered with something that is not JSON.`);
    }
    return json;
  }
  throw errorFor(status, responseHeaders, json, base);
}

function parseFinding(f: Json): Finding {
  return {
    ruleId: str(f.rule_id) ?? str(f.rule) ?? "unknown",
    severity: severity(f.severity),
    file: str(f.file),
    line: int(f.line),
    column: int(f.column),
    message: typeof f.message === "string" ? f.message : "",
    hint: str(f.hint) ?? str(f.fix),
    docsUrl: str(f.docs_url),
  };
}

function parseSummary(value: unknown, findings: Finding[]): Summary {
  const tally = (s: Severity) => findings.filter((f) => f.severity === s).length;
  const summary = isObject(value) ? value : {};
  return {
    errors: count(summary.errors) ?? tally("error"),
    warnings: count(summary.warnings) ?? tally("warning"),
    info: count(summary.info) ?? count(summary.notes) ?? tally("info"),
  };
}

function badResponse(what: string): CheckerApiError {
  return new CheckerApiError(200, "bad_response", `The checker's answer did not have the expected shape (${what}).`);
}

export function parseCheckResult(json: unknown): CheckResult {
  if (!isObject(json) || !Array.isArray(json.findings)) throw badResponse("no findings list");
  const findings = json.findings.filter(isObject).map(parseFinding);
  return {
    checkerVersion: str(json.checker_version),
    rulesVersion: str(json.rules_version),
    framework: str(json.framework) ?? "Unknown",
    summary: parseSummary(json.summary, findings),
    findings,
    notes: Array.isArray(json.notes) ? json.notes.filter((n): n is string => typeof n === "string") : [],
    raw: json,
  };
}

function parseRule(r: Json): Rule {
  return {
    ruleId: str(r.rule_id) ?? str(r.id) ?? "unknown",
    severity: severity(r.severity),
    title: str(r.title) ?? "",
    description: str(r.description) ?? str(r.why) ?? "",
    hint: str(r.hint) ?? str(r.fix),
    docsUrl: str(r.docs_url),
  };
}

export function parseRules(json: unknown): Rule[] {
  const list = Array.isArray(json) ? json : isObject(json) && Array.isArray(json.rules) ? json.rules : null;
  if (!list) throw badResponse("no rule list");
  return list.filter(isObject).map(parseRule);
}

/**
 * "my_shop/" when the paths can be sent under the resource folder's name, else
 * "". The API reads a resource from the folder that holds its only manifest
 * and takes that folder as the resource's name; with no manifest, or more
 * than one, a prefix would only move client/ and server/ out of first place.
 */
function folderPrefix(files: readonly ResourceFile[], name: string | undefined): string {
  if (name === undefined || !sendableFolderName(name)) return "";
  const manifests = files.filter((f) => MANIFEST_NAMES.includes((f.path.split("/").pop() ?? "").toLowerCase()));
  if (manifests.length !== 1 || manifests[0]?.path.includes("/")) return "";
  const prefix = `${name}/`;
  return files.some((f) => prefix.length + f.path.length > LIMITS.maxPathChars) ? "" : prefix;
}

/** The answer with the folder's name taken off its findings' paths again. */
function withoutPrefix(json: unknown, prefix: string): unknown {
  if (!prefix || !isObject(json) || !Array.isArray(json.findings)) return json;
  const findings = json.findings.map((f: unknown) =>
    isObject(f) && typeof f.file === "string" && f.file.startsWith(prefix) ? { ...f, file: f.file.slice(prefix.length) } : f,
  );
  return { ...json, findings };
}

/**
 * Runs the checker on `files` (POSIX paths relative to the resource folder).
 * The limits are checked first, so nothing is sent when they are not met.
 * Sends the files — under the resource folder's name when `resourceName` is
 * given — the framework hint and, when given, the client's name and version;
 * nothing else. The findings name the paths as they are in `files`.
 */
export async function check(files: readonly ResourceFile[], opts: CheckOptions = {}): Promise<CheckResult> {
  const framework = opts.framework ?? "auto";
  if (!FRAMEWORKS.includes(framework)) {
    throw new CheckerError("bad_input", `framework must be one of ${FRAMEWORKS.join(", ")}.`);
  }
  checkLimits(files);
  const prefix = folderPrefix(files, opts.resourceName);
  const payload: Json = {
    files: files.map((f) => ({ path: prefix + f.path, content: f.content })),
    framework,
  };
  if (opts.client) payload.client = opts.client;
  if (opts.clientVersion) payload.client_version = opts.clientVersion.slice(0, 64);
  const body = JSON.stringify(payload);
  const size = utf8Bytes(body);
  if (size > LIMITS.maxBodyBytes) {
    throw new CheckerLimitError(
      "body_too_large",
      `These files take ${formatBytes(size)} once packed into a request (quotes, backslashes and control characters take extra room); the checker takes up to ${formatBytes(LIMITS.maxBodyBytes)} per request. Check fewer files at a time.`,
    );
  }
  return parseCheckResult(withoutPrefix(await request("POST", CHECK_PATH, body, opts), prefix));
}

/** The checker's rule catalog. */
export async function listRules(opts: RequestOptions = {}): Promise<RulesResult> {
  const json = await request("GET", RULES_PATH, undefined, opts);
  return { rules: parseRules(json), raw: json };
}
