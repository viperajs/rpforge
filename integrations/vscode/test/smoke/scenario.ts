// What both the development smoke test and the installed-.vsix test check,
// inside a real editor window opened on a copy of test/fixtures/workspace.
import * as assert from 'node:assert/strict';
import * as path from 'node:path';
import * as vscode from 'vscode';
import { DOCS, MockApi } from './mockApi';

export const EXTENSION_ID = 'rpforge.rpforge-script-checker';

/** What the extension's commands resolve to (src/extension.ts `Outcome`). */
interface Outcome {
  status: string;
  sent?: string[];
  skipped?: { path: string; reason: string }[];
  errors?: number;
  warnings?: number;
  diagnostics?: number;
  retryAfterSeconds?: number | null;
}

async function waitFor(what: string, ok: () => boolean, ms = 15_000): Promise<void> {
  const until = Date.now() + ms;
  while (!ok()) {
    if (Date.now() > until) throw new Error(`Timed out waiting for ${what}`);
    await new Promise((r) => setTimeout(r, 100));
  }
}

function only(uri: vscode.Uri): vscode.Diagnostic {
  const list = vscode.languages.getDiagnostics(uri);
  assert.equal(list.length, 1, `${uri.fsPath}: ${JSON.stringify(list.map((d) => d.message))}`);
  return list[0];
}

function codeOf(d: vscode.Diagnostic): { value: string; target?: string } {
  if (typeof d.code === 'object' && d.code !== null) return { value: String(d.code.value), target: d.code.target.toString(true) };
  return { value: String(d.code) };
}

export async function runScenario(): Promise<void> {
  const step = (name: string) => console.log(`  ✓ ${name}`);
  const extension = vscode.extensions.getExtension(EXTENSION_ID);
  assert.ok(extension, `${EXTENSION_ID} is installed`);
  // workspaceContains:**/fxmanifest.lua activates it without any command.
  await waitFor('activation on workspaceContains', () => extension.isActive);
  step('activates in a workspace that holds an fxmanifest.lua');

  const api = new MockApi();
  const url = await api.start();
  const rpforge = () => vscode.workspace.getConfiguration('rpforge');
  await rpforge().update('apiUrl', url, vscode.ConfigurationTarget.Global);
  const folder = vscode.workspace.workspaceFolders?.[0];
  assert.ok(folder, 'a workspace folder is open');
  const root = path.join(folder.uri.fsPath, 'rpforge_sample');
  const uri = (rel: string) => vscode.Uri.file(path.join(root, ...rel.split('/')));
  const client = uri('client/main.lua');
  const server = uri('server/main.lua');
  const manifest = uri('fxmanifest.lua');

  try {
    // ── The resource, as the Explorer menu passes it ──────────────────────
    let outcome = await vscode.commands.executeCommand<Outcome>('rpforge.checkResource', vscode.Uri.file(root));
    assert.equal(outcome.status, 'checked', JSON.stringify(outcome));
    assert.equal(api.requests.length, 1);
    const request = api.requests[0];
    assert.equal(request.client, 'vscode');
    assert.equal(request.framework, 'auto');
    assert.equal(request.client_version, extension.packageJSON.version);
    const paths = request.files.map((f) => f.path).sort();
    assert.deepEqual(paths, ['client/main.lua', 'fxmanifest.lua', 'html/index.html', 'server/main.lua']);
    assert.ok(!paths.includes('server.cfg') && !paths.some((p) => p.endsWith('.css')));
    assert.ok(outcome.skipped?.some((s) => s.path === 'server.cfg'), 'server.cfg is listed as not sent');
    assert.equal(outcome.errors, 1);
    assert.equal(outcome.warnings, 1);
    assert.equal(outcome.diagnostics, 3);
    step('sends the code files, never server.cfg, with client "vscode"');

    let d = only(client);
    assert.equal(d.severity, vscode.DiagnosticSeverity.Error);
    assert.equal(d.source, 'RPForge');
    // Line 3 of client/main.lua (1-based) is line 2 here, from its first non-blank character.
    assert.deepEqual([d.range.start.line, d.range.start.character], [2, 4]);
    assert.equal(d.range.end.line, 2);
    assert.equal(d.range.end.character, "    local file = io.open('notes.txt', 'r')".length);
    assert.equal(d.message, 'io is not available in client scripts.\nUse LoadResourceFile instead.');
    assert.deepEqual(codeOf(d), { value: 'lua-restricted-library', target: `${DOCS}#lua-restricted-library` });

    d = only(server);
    assert.equal(d.severity, vscode.DiagnosticSeverity.Warning);
    assert.deepEqual([d.range.start.line, d.range.start.character], [4, 4]);
    assert.deepEqual(codeOf(d), { value: 'fixture-warning', target: `${DOCS}#fixture-warning` });

    d = only(manifest);
    assert.equal(d.severity, vscode.DiagnosticSeverity.Information);
    assert.equal(d.range.start.line, 0);
    // A docs link that is not http(s) is dropped: the code stays, unlinked.
    assert.deepEqual(codeOf(d), { value: 'manifest-undeclared-dependency' });
    step('puts each finding on its file and line, with severity, code, docs link and source');

    // ── The resource of the active file, with no argument ─────────────────
    const editor = await vscode.window.showTextDocument(client);
    outcome = await vscode.commands.executeCommand<Outcome>('rpforge.checkResource');
    assert.equal(outcome.status, 'checked');
    assert.equal(api.requests.length, 2);
    assert.equal(vscode.languages.getDiagnostics(client).length, 1);
    step('finds the nearest fxmanifest.lua above the active file');

    // ── One file, with unsaved changes ────────────────────────────────────
    await editor.edit((e) => e.insert(new vscode.Position(0, 0), '-- one\n-- two\n'));
    assert.ok(editor.document.isDirty);
    outcome = await vscode.commands.executeCommand<Outcome>('rpforge.checkFile');
    assert.equal(outcome.status, 'checked', JSON.stringify(outcome));
    const fileRequest = api.requests[2];
    assert.deepEqual(fileRequest.files.map((f) => f.path), ['client/main.lua']);
    assert.equal(fileRequest.files[0].content, editor.document.getText());
    // The finding follows the unsaved text: two lines further down.
    assert.equal(only(client).range.start.line, 4);
    // Other files keep their results.
    assert.equal(vscode.languages.getDiagnostics(server).length, 1);
    await vscode.commands.executeCommand('workbench.action.files.revert');
    step('checks one file as it is on screen, leaving the others alone');

    // ── Clear results ─────────────────────────────────────────────────────
    await vscode.commands.executeCommand('rpforge.clearResults');
    for (const u of [client, server, manifest]) assert.equal(vscode.languages.getDiagnostics(u).length, 0);
    step('clears every result');

    // ── Check on save ─────────────────────────────────────────────────────
    await rpforge().update('checkOnSave', true, vscode.ConfigurationTarget.Global);
    const serverEditor = await vscode.window.showTextDocument(server);
    await serverEditor.edit((e) => e.insert(new vscode.Position(0, 0), '-- saved\n'));
    const before = api.requests.length;
    await serverEditor.document.save();
    await waitFor('a check after saving', () => api.requests.length === before + 1);
    await waitFor('results after saving', () => vscode.languages.getDiagnostics(server).length === 1);
    await rpforge().update('checkOnSave', undefined, vscode.ConfigurationTarget.Global);
    step('checks the resource again on save when rpforge.checkOnSave is on');

    // ── Rate limited ──────────────────────────────────────────────────────
    api.rateLimitSeconds = 600;
    outcome = await vscode.commands.executeCommand<Outcome>('rpforge.checkResource', vscode.Uri.file(root));
    assert.equal(outcome.status, 'waiting', JSON.stringify(outcome));
    assert.equal(outcome.retryAfterSeconds, 600);
    const sent = api.requests.length;
    outcome = await vscode.commands.executeCommand<Outcome>('rpforge.checkResource', vscode.Uri.file(root));
    assert.equal(outcome.status, 'waiting');
    assert.equal(api.requests.length, sent, 'no request is sent while the wait lasts');
    step('waits out a 429 without sending again');
  } finally {
    await api.stop();
  }
}
