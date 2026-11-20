// A stand-in for the checker's POST /api/v1/check on 127.0.0.1, answering in
// the API's own shape (snake_case, as the real server sends it) so the
// extension goes through @rpforge/checker-client exactly as in production.
import * as http from 'node:http';
import type { AddressInfo } from 'node:net';

export interface SentFile { path: string; content: string }
export interface Received { files: SentFile[]; framework?: string; client?: string; client_version?: string }

export const DOCS = 'https://www.rpforge.co/fivem-script-checker';

/** The fixture's findings: lines are 1-based, as the API sends them. */
export function answerFor(body: Received): unknown {
  const paths = new Set(body.files.map((f) => f.path));
  const findings: unknown[] = [];
  if (paths.has('client/main.lua')) {
    const text = body.files.find((f) => f.path === 'client/main.lua')!.content;
    const line = text.split(/\r\n|\r|\n/).findIndex((l) => l.includes('io.open')) + 1;
    findings.push({
      rule_id: 'lua-restricted-library', severity: 'error', file: 'client/main.lua', line, column: null,
      message: 'io is not available in client scripts.', hint: 'Use LoadResourceFile instead.',
      docs_url: `${DOCS}#lua-restricted-library`,
    });
  }
  if (paths.has('server/main.lua')) {
    findings.push({
      rule_id: 'fixture-warning', severity: 'warning', file: 'server/main.lua', line: 5, column: null,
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
  /** When set, every check answers 429 with this Retry-After. */
  rateLimitSeconds: number | null = null;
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
      if (this.rateLimitSeconds !== null) {
        send(429, { error: { code: 'rate_limited', message: "You've run 30 checks in the last hour. Try again in 10 minutes." } },
          { 'retry-after': String(this.rateLimitSeconds) });
        return;
      }
      send(200, answerFor(body));
    });
  }
}
