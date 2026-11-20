// npm run test:smoke — downloads the editor (cached in .vscode-test/) and
// runs test/smoke against the development build in dist/.
import * as path from 'node:path';
import { rmSync } from 'node:fs';
import { runTests } from '@vscode/test-electron';
import { PACKAGE_DIR, VSCODE_VERSION, scratch } from './workspace';

async function main(): Promise<void> {
  const { workspace, userData, base } = scratch();
  try {
    await runTests({
      version: VSCODE_VERSION,
      extensionDevelopmentPath: PACKAGE_DIR,
      extensionTestsPath: path.join(__dirname, 'smoke', 'index'),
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
