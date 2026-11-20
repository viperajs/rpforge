// npm run test:installed — packages the .vsix, installs it with the editor's
// own `code --install-extension` into an empty extensions folder, opens the
// fixture workspace and runs the same scenario against the installed copy.
// RPFORGE_EDITOR (an editor's executable) and RPFORGE_EDITOR_CLI (its
// command-line tool) run it in another VS Code-compatible editor instead.
import { spawnSync } from 'node:child_process';
import { readFileSync, rmSync } from 'node:fs';
import * as path from 'node:path';
import { downloadAndUnzipVSCode, resolveCliArgsFromVSCodeExecutablePath, runTests } from '@vscode/test-electron';
import { PACKAGE_DIR, VSCODE_VERSION, scratch } from './workspace';

async function main(): Promise<void> {
  const pkg = JSON.parse(readFileSync(path.join(PACKAGE_DIR, 'package.json'), 'utf8')) as { name: string; version: string };
  const vsix = path.join(PACKAGE_DIR, `${pkg.name}-${pkg.version}.vsix`);
  const { workspace, userData, base } = scratch();
  const extensionsDir = path.join(base, 'extensions');
  try {
    const executable = process.env.RPFORGE_EDITOR || await downloadAndUnzipVSCode(VSCODE_VERSION);
    const cli = process.env.RPFORGE_EDITOR_CLI || resolveCliArgsFromVSCodeExecutablePath(executable)[0];
    const install = spawnSync(cli, ['--install-extension', vsix, `--extensions-dir=${extensionsDir}`, `--user-data-dir=${userData}`], {
      encoding: 'utf8',
      stdio: 'inherit',
      shell: process.platform === 'win32',
    });
    if (install.status !== 0) throw new Error(`code --install-extension exited with ${install.status}`);
    await runTests({
      vscodeExecutablePath: executable,
      extensionDevelopmentPath: path.join(PACKAGE_DIR, 'test', 'e2e', 'harness'),
      extensionTestsPath: path.join(__dirname, 'e2e', 'index'),
      extensionTestsEnv: { RPFORGE_E2E_EXTENSIONS_DIR: extensionsDir },
      launchArgs: [workspace, `--extensions-dir=${extensionsDir}`, `--user-data-dir=${userData}`, '--disable-workspace-trust'],
    });
  } finally {
    rmSync(base, { recursive: true, force: true });
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
