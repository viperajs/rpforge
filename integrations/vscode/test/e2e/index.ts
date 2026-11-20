// Loaded by the editor as extensionTestsPath (test/runInstalled.ts): the
// extension as installed from the .vsix with --install-extension.
import * as assert from 'node:assert/strict';
import * as path from 'node:path';
import * as vscode from 'vscode';
import { EXTENSION_ID, runScenario } from '../smoke/scenario';

export async function run(): Promise<void> {
  console.log('RPForge Script Checker — installed .vsix test');
  const extensionsDir = process.env.RPFORGE_E2E_EXTENSIONS_DIR;
  assert.ok(extensionsDir, 'RPFORGE_E2E_EXTENSIONS_DIR is set');
  const extension = vscode.extensions.getExtension(EXTENSION_ID);
  assert.ok(extension, `${EXTENSION_ID} is installed`);
  const relative = path.relative(path.resolve(extensionsDir), path.resolve(extension.extensionPath));
  assert.ok(relative && !relative.startsWith('..'), `${extension.extensionPath} is the installed copy`);
  console.log(`  ✓ loaded from ${extension.extensionPath}`);
  await runScenario({ noticesReadable: false });
}
