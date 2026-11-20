// A stand-in for the checker's POST /api/v1/check on 127.0.0.1, answering in
// the API's own shape (snake_case, as the real server sends it) so the
// extension goes through @rpforge/checker-client exactly as in production.
import * as http from 'node:http';
import type { AddressInfo } from 'node:net';

export interface SentFile { path: string; content: string }
export interface Received { files: SentFile[]; framework?: string; client?: string; client_version?: string }

export const DOCS = 'https://www.rpforge.co/fivem-script-checker';

/** The folder the resource was sent under ("rpforge_sample/"), or "": as the
 * API reads it, the folder of the only manifest when every path is inside it. */
export function sentUnder(paths: string[]): string {
  const manifests = paths.filter((p) => /(^|\/)(fxmanifest|__resource)\.lua$/i.test(p));
  if (manifests.length !== 1 || !manifests[0].includes('/')) return '';
  const prefix = manifests[0].slice(0, manifests[0].lastIndexOf('/') + 1);
  return paths.every((p) => p.startsWith(prefix)) ? prefix : '';
}

/** A path the API refuses the whole check for (zip_extract._is_safe_member_name). */
function refusedPath(path: string): boolean {
  return path.includes('===') || path.includes(':') || /[\u0000-\u001f\u007f]/.test(path);
}

/** The fixture's findings: lines are 1-based and every file is named as it
 * was sent, as the API does. */
export function answerFor(body: Received): unknown {
  const under = sentUnder(body.files.map((f) => f.path));
  const paths = new Set(body.files.map((f) => f.path.slice(under.length)));
  const findings: unknown[] = [];
  const client = body.files.find((f) => f.path === `${under}client/main.lua`);
  const line = client ? client.content.split(/\r\n|\r|\n/).findIndex((l) => l.includes('io.open')) + 1 : 0;
  if (line > 0) {
    findings.push({
      rule_id: 'lua-restricted-library', severity: 'error', file: `${under}client/main.lua`, line, column: null,
      message: 'io is not available in client scripts.', hint: 'Use LoadResourceFile instead.',
      docs_url: `${DOCS}#lua-restricted-library`,
    });
  }
  if (paths.has('server/main.lua')) {
    findings.push({
      rule_id: 'fixture-warning', severity: 'warning', file: `${under}server/main.lua`, line: 5, column: null,
      message: 'A warning on line 5.', hint: null, docs_url: `${DOCS}#fixture-warning`,
    });
  }
  if (paths.has('fxmanifest.lua')) {
    findings.push({
      rule_id: 'manifest-undeclared-dependency', severity: 'info', file: null, line: null, column: null,
      message: 'A note about the whole resource.', hint: null, docs_url: 'command:workbench.action.quit',
    });
  }
  const count = (s: string) => findings.filter((f) => (f as { severity: string }).severity === s).length;
  return {
    checker_version: 'test', rules_version: 'test', framework: 'qbcore',
    summary: { errors: count('error'), warnings: count('warning'), info: count('info') },
    findings, notes: ['A note from the mock checker.'],
  };
}

export class MockApi {
  readonly requests: Received[] = [];
  /** When set, every check answers 429: with this Retry-After, or with no
   * such header when `retryAfter` is null. */
  rateLimit: { retryAfter: number | null } | null = null;
  private server = http.createServer((req, res) => this.handle(req, res));

  async start(): Promise<string> {
    await new Promise<void>((resolve) => this.server.listen(0, '127.0.0.1', resolve));
    const { port } = this.server.address() as AddressInfo;
    return `http://127.0.0.1:${port}`;
  }

  stop(): Promise<void> {
    return new Promise((resolve) => this.server.close(() => resolve()));
  }

  private handle(req: http.IncomingMessage, res: http.ServerResponse): void {
    const chunks: Buffer[] = [];
    req.on('data', (c: Buffer) => chunks.push(c));
    req.on('end', () => {
      const send = (status: number, body: unknown, headers: Record<string, string> = {}) => {
        res.writeHead(status, { 'content-type': 'application/json', ...headers });
        res.end(JSON.stringify(body));
      };
      if (req.method !== 'POST' || req.url !== '/api/v1/check') {
        send(404, { error: { code: 'not_found', message: 'Not found.' } });
        return;
      }
      const body = JSON.parse(Buffer.concat(chunks).toString('utf8')) as Received;
      this.requests.push(body);
      if (this.rateLimit !== null) {
        send(429, { error: { code: 'rate_limited', message: "You've run 30 checks in the last hour. Try again in 10 minutes." } },
          this.rateLimit.retryAfter === null ? {} : { 'retry-after': String(this.rateLimit.retryAfter) });
        return;
      }
      const refused = body.files.find((f) => refusedPath(f.path));
      if (refused) {
        send(400, { error: { code: 'bad_input', message: `'${refused.path}' is not a file path inside the resource folder.` } });
        return;
      }
      send(200, answerFor(body));
    });
  }
}
