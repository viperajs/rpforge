// npm run test:live — RPFORGE_LIVE_API_URL=http://127.0.0.1:<port> (a backend
// started on this machine; the first-time notice is not shown for it). Not
// part of npm test: it needs a running checker API.
import * as path from 'node:path';
import { rmSync } from 'node:fs';
import { runTests } from '@vscode/test-electron';
import { PACKAGE_DIR, VSCODE_VERSION, scratch } from './workspace';

async function main(): Promise<void> {
  const url = process.env.RPFORGE_LIVE_API_URL;
  if (!url) throw new Error('Set RPFORGE_LIVE_API_URL to a checker API on this machine, e.g. http://127.0.0.1:8000');
  const { workspace, userData, base } = scratch();
  try {
    await runTests({
      version: VSCODE_VERSION,
      extensionDevelopmentPath: PACKAGE_DIR,
      extensionTestsPath: path.join(__dirname, 'live', 'index'),
      extensionTestsEnv: { RPFORGE_LIVE_API_URL: url },
      launchArgs: [workspace, '--disable-extensions', `--user-data-dir=${userData}`, '--disable-workspace-trust'],
    });
  } finally {
    rmSync(base, { recursive: true, force: true });
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
