// Loaded by the editor as extensionTestsPath (test/runLive.ts): the
// development build against a real checker API on this machine.
import * as assert from 'node:assert/strict';
import * as path from 'node:path';
import * as vscode from 'vscode';
import { EXTENSION_ID } from '../smoke/scenario';

export async function run(): Promise<void> {
  const url = process.env.RPFORGE_LIVE_API_URL ?? '';
  console.log(`RPForge Script Checker — live check against ${url}`);
  const extension = vscode.extensions.getExtension(EXTENSION_ID);
  assert.ok(extension);
  await extension.activate();
  await vscode.workspace.getConfiguration('rpforge').update('apiUrl', url, vscode.ConfigurationTarget.Global);
  const root = path.join(vscode.workspace.workspaceFolders![0].uri.fsPath, 'rpforge_sample');
  const outcome = await vscode.commands.executeCommand<{ status: string }>('rpforge.checkResource', vscode.Uri.file(root));
  console.log(`  outcome: ${JSON.stringify(outcome)}`);
  assert.equal(outcome.status, 'checked');
  for (const [uri, list] of vscode.languages.getDiagnostics()) {
    for (const d of list) {
      const code = typeof d.code === 'object' ? `${d.code.value} → ${d.code.target.toString(true)}` : String(d.code);
      console.log(`  ${path.relative(root, uri.fsPath)}:${d.range.start.line + 1}:${d.range.start.character + 1} `
        + `${vscode.DiagnosticSeverity[d.severity]} [${code}] ${d.source}: ${d.message.replace(/\n/g, ' / ')}`);
      assert.equal(d.source, 'RPForge');
    }
  }
  const client = vscode.languages.getDiagnostics(vscode.Uri.file(path.join(root, 'client', 'main.lua')));
  const io = client.find((d) => typeof d.code === 'object' && d.code.value === 'lua-restricted-library');
  assert.ok(io, 'the real checker flags io.open in a client script');
  assert.equal(io.range.start.line, 2);
  assert.equal(io.severity, vscode.DiagnosticSeverity.Error);
  console.log('  ✓ the real checker\'s findings are on their files and lines');
}
