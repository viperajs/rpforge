// RPForge Script Checker for VS Code-compatible editors.
//
// Collects a FiveM resource's code files and sends them to the RPForge
// Script Checker through @rpforge/checker-client (the same client the MCP
// server uses — file collection, the files that are never sent and the API
// call live there, not here), then shows the findings as diagnostics.
// Nothing here runs the resource's code, and nothing is reported anywhere
// but to the checker: no telemetry.
import * as path from 'node:path';
import { readFile } from 'node:fs/promises';
import * as vscode from 'vscode';
import {
  CHECKED_EXTENSIONS,
  CheckerError,
  CheckerRateLimitError,
  check,
  collectResource,
  secretReason,
  type CheckResult,
  type ResourceFile,
  type SkippedFile,
} from '@rpforge/checker-client';
import { groupByPath, placeFindings, type Placed } from './mapping';
import { displayHost, noticeNeeded, noticeText } from './notice';
import { plainText } from './notify';
import { MANIFEST, findResourceRoot, isInside, relativePath } from './resource';
import { resultStatus, summaryLine, waitSeconds, waitStatus } from './status';

const FRAMEWORKS = ['auto', 'qbcore', 'qbox', 'esx', 'standalone'] as const;
type Framework = (typeof FRAMEWORKS)[number];

/** The hosts the user has been told about (the notice), in globalState. */
const NOTICE_KEY = 'rpforge.noticeAcknowledged';
const RESOURCE_FOLDERS_KEY = 'rpforge.resourceFolders';
const SAVE_DELAY_MS = 1000;

type Target =
  | { kind: 'resource'; root: string }
  | { kind: 'file'; file: string; root: string | undefined };

type Trigger = 'command' | 'save' | 'status';

/** What a command resolves to; the smoke tests read it. */
export type Outcome =
  | { status: 'checked'; root: string | undefined; sent: string[]; skipped: SkippedFile[];
      errors: number; warnings: number; info: number; diagnostics: number }
  | { status: 'not_sent'; reason: string }
  | { status: 'waiting'; code: string; retryAfterSeconds: number | null; message: string }
  | { status: 'failed'; code: string; message: string };

function keyOf(t: Target): string {
  return t.kind === 'resource' ? `resource:${t.root}` : `file:${t.file}`;
}

function labelOf(t: Target): string {
  return t.kind === 'resource' ? path.basename(t.root) : path.basename(t.file);
}

function time(): string {
  return new Date().toLocaleTimeString();
}

function severityOf(level: Placed['level']): vscode.DiagnosticSeverity {
  if (level === 'error') return vscode.DiagnosticSeverity.Error;
  if (level === 'warning') return vscode.DiagnosticSeverity.Warning;
  return vscode.DiagnosticSeverity.Information;
}

function toDiagnostic(p: Placed): vscode.Diagnostic {
  const range = new vscode.Range(p.range.startLine, p.range.startCharacter, p.range.endLine, p.range.endCharacter);
  const d = new vscode.Diagnostic(range, p.message, severityOf(p.level));
  d.source = 'RPForge';
  d.code = p.docsUrl ? { value: p.ruleId, target: vscode.Uri.parse(p.docsUrl, true) } : p.ruleId;
  return d;
}

class Checker implements vscode.Disposable {
  private readonly diagnostics = vscode.languages.createDiagnosticCollection('rpforge');
  private readonly output = vscode.window.createOutputChannel('RPForge');
  private readonly status = vscode.window.createStatusBarItem('rpforge.status', vscode.StatusBarAlignment.Left, 0);
  private readonly disposables: vscode.Disposable[] = [];
  private readonly running = new Map<string, Promise<Outcome>>();
  private readonly rerunAfter = new Set<string>();
  private readonly saveTimers = new Map<string, NodeJS.Timeout>();
  private readonly controllers = new Set<AbortController>();
  private lastTarget: Target | undefined;
  /** The last file editor that had focus: "the active file" while the
   * Output panel, a terminal or the Problems panel has it. */
  private lastFile: vscode.Uri | undefined;
  /** The status after the last check, put back when a wait is over. */
  private lastText = 'RPForge';
  private lastTooltip = 'Check this FiveM resource with RPForge';
  private wait: { until: number; code: 'rate_limited' | 'busy' } | undefined;
  private waitTimer: NodeJS.Timeout | undefined;
  private resourceTimer: NodeJS.Timeout | undefined;
  private hasResources = false;
  /** Raised by Clear results, so a check still on its way shows nothing. */
  private generation = 0;

  constructor(private readonly context: vscode.ExtensionContext) {
    this.status.name = 'RPForge Script Checker';
    this.status.command = 'rpforge.rerun';
    this.setIdle();
    this.disposables.push(this.diagnostics, this.output, this.status);
  }

  start(): void {
    const watcher = vscode.workspace.createFileSystemWatcher(`**/${MANIFEST}`, false, true, false);
    this.noteEditor(vscode.window.activeTextEditor);
    this.disposables.push(
      vscode.window.onDidChangeActiveTextEditor((e) => this.noteEditor(e)),
      vscode.commands.registerCommand('rpforge.checkResource', (uri?: vscode.Uri) => this.checkResource(uri)),
      vscode.commands.registerCommand('rpforge.checkFile', (uri?: vscode.Uri) => this.checkFile(uri)),
      vscode.commands.registerCommand('rpforge.clearResults', () => this.clear()),
      vscode.commands.registerCommand('rpforge.rerun', () => this.rerun()),
      vscode.workspace.onDidSaveTextDocument((doc) => this.onSave(doc)),
      vscode.workspace.onDidChangeWorkspaceFolders(() => this.refreshResourceFolders()),
      watcher,
      watcher.onDidCreate(() => this.refreshResourceFolders()),
      watcher.onDidDelete(() => this.refreshResourceFolders()),
    );
    this.refreshResourceFolders(0);
  }

  dispose(): void {
    for (const c of this.controllers) c.abort();
    for (const t of this.saveTimers.values()) clearTimeout(t);
    if (this.waitTimer) clearInterval(this.waitTimer);
    if (this.resourceTimer) clearTimeout(this.resourceTimer);
    for (const d of this.disposables) d.dispose();
  }

  private noteEditor(editor: vscode.TextEditor | undefined): void {
    if (editor?.document.uri.scheme === 'file') this.lastFile = editor.document.uri;
  }

  /** The active file: the focused editor's, else the last file editor's
   * while its document is still open. */
  private activeFile(): vscode.Uri | undefined {
    const active = vscode.window.activeTextEditor?.document.uri;
    if (active?.scheme === 'file') return active;
    const last = this.lastFile;
    if (last && vscode.workspace.textDocuments.some((d) => !d.isClosed && d.uri.toString() === last.toString())) return last;
    return undefined;
  }

  // ─── Commands ──────────────────────────────────────────────────────────────

  private async checkResource(uri?: vscode.Uri): Promise<Outcome> {
    let root: string | undefined;
    if (uri instanceof vscode.Uri && uri.scheme === 'file') {
      root = await findResourceRoot(uri.fsPath);
      if (!root) return this.refuse(`No ${MANIFEST} in or above ${path.basename(uri.fsPath)}.`);
    } else {
      const file = this.activeFile();
      if (file) {
        root = await findResourceRoot(file.fsPath);
        if (!root) return this.refuse(`No ${MANIFEST} in or above ${path.basename(file.fsPath)}.`);
      } else {
        root = await this.pickResource();
        if (!root) return { status: 'not_sent', reason: 'no resource picked' };
      }
    }
    return this.run({ kind: 'resource', root }, 'command');
  }

  private async checkFile(uri?: vscode.Uri): Promise<Outcome> {
    const target = uri instanceof vscode.Uri ? uri : this.activeFile();
    if (!target || target.scheme !== 'file') return this.refuse('Open a file of the resource to check it.');
    return this.run({ kind: 'file', file: target.fsPath, root: await findResourceRoot(target.fsPath) }, 'command');
  }

  private clear(): void {
    this.generation += 1;
    for (const c of this.controllers) c.abort();
    this.diagnostics.clear();
    this.lastText = 'RPForge';
    this.lastTooltip = 'Check this FiveM resource with RPForge';
    if (!this.wait) this.setIdle();
    this.output.appendLine(`[${time()}] Results cleared.`);
  }

  private rerun(): Promise<Outcome> | Thenable<unknown> {
    if (this.lastTarget) return this.run(this.lastTarget, 'status');
    return vscode.commands.executeCommand('rpforge.checkResource');
  }

  private onSave(doc: vscode.TextDocument): void {
    if (doc.uri.scheme !== 'file') return;
    if (!vscode.workspace.getConfiguration('rpforge', doc.uri).get<boolean>('checkOnSave', false)) return;
    void findResourceRoot(doc.uri.fsPath).then((root) => {
      if (!root) return;
      const key = keyOf({ kind: 'resource', root });
      const pending = this.saveTimers.get(key);
      if (pending) clearTimeout(pending);
      this.saveTimers.set(key, setTimeout(() => {
        this.saveTimers.delete(key);
        void this.run({ kind: 'resource', root }, 'save');
      }, SAVE_DELAY_MS));
    });
  }

  private async pickResource(): Promise<string | undefined> {
    const roots = await this.resourceFolders();
    if (roots.length === 1) return roots[0];
    if (roots.length === 0) {
      void vscode.window.showErrorMessage(plainText(`Open a file of a FiveM resource (a folder with ${MANIFEST}) first.`));
      return undefined;
    }
    const picked = await vscode.window.showQuickPick(
      roots.map((r) => ({ label: path.basename(r), description: vscode.workspace.asRelativePath(r), root: r })),
      { placeHolder: 'Which resource?' },
    );
    return picked?.root;
  }

  /** `message` may hold a file's name: it is shown through plainText, like
   * every notification (a name can read as a command link). */
  private refuse(message: string): Outcome {
    void vscode.window.showErrorMessage(plainText(message));
    return { status: 'not_sent', reason: message };
  }

  // ─── Resource folders (the Explorer menu's when clause) ────────────────────

  private async resourceFolders(): Promise<string[]> {
    const manifests = await vscode.workspace.findFiles(`**/${MANIFEST}`, '**/{node_modules,.git}/**', 5000);
    return [...new Set(manifests.map((u) => path.dirname(u.fsPath)))].sort();
  }

  private refreshResourceFolders(delayMs = 500): void {
    if (this.resourceTimer) clearTimeout(this.resourceTimer);
    this.resourceTimer = setTimeout(() => {
      void this.resourceFolders().then((roots) => {
        this.hasResources = roots.length > 0;
        void vscode.commands.executeCommand('setContext', RESOURCE_FOLDERS_KEY, roots);
        this.updateVisibility();
      });
    }, delayMs);
  }

  // ─── Status bar ────────────────────────────────────────────────────────────

  private updateVisibility(): void {
    if (this.hasResources || this.lastTarget) this.status.show();
    else this.status.hide();
  }

  private setIdle(): void {
    this.setStatus(this.lastText, this.lastTooltip);
  }

  private setStatus(text: string, tooltip: string): void {
    this.status.text = text;
    this.status.tooltip = tooltip;
  }

  private startWait(code: 'rate_limited' | 'busy', seconds: number, message: string): void {
    if (this.waitTimer) clearInterval(this.waitTimer);
    this.waitTimer = undefined;
    this.wait = { until: Date.now() + seconds * 1000, code };
    const tick = () => {
      const left = this.wait ? (this.wait.until - Date.now()) / 1000 : 0;
      if (left <= 0) {
        this.wait = undefined;
        if (this.waitTimer) clearInterval(this.waitTimer);
        this.waitTimer = undefined;
        this.setIdle();
        return;
      }
      this.setStatus(waitStatus(code, left), `${message}\nClick to check again once the wait is over.`);
    };
    tick();
    this.waitTimer = setInterval(tick, 15_000);
  }

  // ─── A check ───────────────────────────────────────────────────────────────

  private run(target: Target, trigger: Trigger): Promise<Outcome> {
    const key = keyOf(target);
    const existing = this.running.get(key);
    if (existing) {
      if (trigger === 'save') this.rerunAfter.add(key);
      return existing;
    }
    const p = this.runOnce(target, trigger).finally(() => {
      this.running.delete(key);
      if (this.rerunAfter.delete(key)) void this.run(target, 'save');
    });
    this.running.set(key, p);
    return p;
  }

  private settings(target: Target): { apiUrl: string; framework: Framework } | string {
    const scope = vscode.Uri.file(target.kind === 'resource' ? target.root : target.file);
    const config = vscode.workspace.getConfiguration('rpforge', scope);
    const apiUrl = (config.get<string>('apiUrl') ?? '').trim().replace(/\/+$/, '');
    let ok = false;
    try {
      const u = new URL(apiUrl);
      ok = u.protocol === 'https:' || u.protocol === 'http:';
    } catch {
      ok = false;
    }
    if (!ok) return 'Set rpforge.apiUrl to an http:// or https:// address.';
    const framework = config.get<string>('framework', 'auto');
    return { apiUrl, framework: (FRAMEWORKS as readonly string[]).includes(framework) ? (framework as Framework) : 'auto' };
  }

  /** The notice, once per server name. True when the check may go ahead. */
  private async noticeAccepted(apiUrl: string): Promise<boolean> {
    const acknowledged = this.context.globalState.get<string[]>(NOTICE_KEY, []);
    if (!noticeNeeded(apiUrl, acknowledged)) return true;
    const choice = await vscode.window.showInformationMessage(plainText(noticeText(apiUrl)), 'OK', 'Settings');
    if (choice === 'OK') {
      await this.context.globalState.update(NOTICE_KEY, [...acknowledged, displayHost(apiUrl)]);
      return true;
    }
    if (choice === 'Settings') {
      void vscode.commands.executeCommand('workbench.action.openSettings', `@ext:${this.context.extension.id}`);
    }
    return false;
  }

  private async runOnce(target: Target, trigger: Trigger): Promise<Outcome> {
    const loud = trigger !== 'save';
    const settings = this.settings(target);
    if (typeof settings === 'string') return loud ? this.refuse(settings) : { status: 'not_sent', reason: settings };
    const { apiUrl, framework } = settings;

    if (this.wait && this.wait.until > Date.now()) {
      const seconds = Math.ceil((this.wait.until - Date.now()) / 1000);
      const message = `${waitStatus(this.wait.code, seconds)}.`;
      if (loud) void vscode.window.showWarningMessage(plainText(message));
      return { status: 'waiting', code: this.wait.code, retryAfterSeconds: seconds, message };
    }
    if (!(await this.noticeAccepted(apiUrl))) return { status: 'not_sent', reason: 'notice not accepted' };

    this.lastTarget = target;
    this.updateVisibility();
    const generation = this.generation;
    const controller = new AbortController();
    this.controllers.add(controller);
    this.setStatus('$(sync~spin) RPForge: checking…', `Checking ${labelOf(target)}`);
    this.output.appendLine(`[${time()}] Checking ${target.kind === 'resource' ? target.root : target.file} at ${apiUrl} (framework: ${framework})`);
    try {
      const { files, skipped, fallback, name } = await this.collect(target);
      const result = await check(files, {
        framework,
        baseUrl: apiUrl,
        client: 'vscode',
        clientVersion: String(this.context.extension.packageJSON.version ?? ''),
        // The folder's name, which the paths are sent under: the checker
        // then knows what the resource is called. One file has no folder.
        resourceName: name,
        signal: controller.signal,
      });
      if (generation !== this.generation) return { status: 'not_sent', reason: 'results cleared' };
      const diagnostics = this.show(target, files, fallback, result);
      this.report(files, skipped, result);
      this.lastText = resultStatus(result.summary);
      this.lastTooltip = `${labelOf(target)}: ${summaryLine(result.summary)} (${time()}). Click to check again.`;
      if (!this.wait) this.setIdle();
      return {
        status: 'checked',
        root: target.root,
        sent: files.map((f) => f.path),
        skipped,
        errors: result.summary.errors,
        warnings: result.summary.warnings,
        info: result.summary.info,
        diagnostics,
      };
    } catch (e) {
      if (generation !== this.generation) return { status: 'not_sent', reason: 'results cleared' };
      return this.failed(e, loud);
    } finally {
      this.controllers.delete(controller);
    }
  }

  /** What is sent: the resource as checker-client collects it, with the text
   * of any unsaved editor in place of the file on disk (the lines then match
   * what is on screen); or the one file. */
  private async collect(target: Target): Promise<{ files: ResourceFile[]; skipped: SkippedFile[]; fallback: string; name?: string }> {
    if (target.kind === 'file') {
      const rel = relativePath(target.root, target.file);
      if (!CHECKED_EXTENSIONS.includes(path.extname(rel).toLowerCase())) {
        throw new CheckerError('not_checked_type',
          `${rel} is not checked: the checker reads ${CHECKED_EXTENSIONS.join(', ')} files.`);
      }
      const open = vscode.workspace.textDocuments.find((d) => d.uri.scheme === 'file' && d.uri.fsPath === target.file);
      const content = open ? open.getText() : await readFile(target.file, 'utf8');
      const secret = secretReason(rel, content);
      if (secret) throw new CheckerError('secret', `${rel} is not sent: ${secret}.`);
      return { files: [{ path: rel, content }], skipped: [], fallback: rel };
    }
    const collected = await collectResource(target.root);
    const skipped = [...collected.skipped];
    const files: ResourceFile[] = [];
    for (const f of collected.files) {
      const abs = path.join(target.root, ...f.path.split('/'));
      const open = vscode.workspace.textDocuments.find((d) => d.isDirty && d.uri.scheme === 'file' && d.uri.fsPath === abs);
      if (!open) {
        files.push(f);
        continue;
      }
      const content = open.getText();
      const secret = secretReason(f.path, content);
      if (secret) skipped.push({ path: f.path, reason: 'secret', detail: secret });
      else files.push({ path: f.path, content });
    }
    const manifest = files.find((f) => f.path === MANIFEST);
    return { files, skipped, fallback: manifest ? manifest.path : files[0]?.path ?? MANIFEST, name: collected.name };
  }

  /** Replaces the target's diagnostics with the result's. */
  private show(target: Target, files: ResourceFile[], fallback: string, result: CheckResult): number {
    if (target.kind === 'resource') {
      const stale: vscode.Uri[] = [];
      this.diagnostics.forEach((uri) => {
        if (uri.scheme === 'file' && isInside(target.root, uri.fsPath)) stale.push(uri);
      });
      for (const uri of stale) this.diagnostics.delete(uri);
    } else {
      this.diagnostics.delete(vscode.Uri.file(target.file));
    }
    const texts = new Map(files.map((f) => [f.path, f.content] as const));
    const grouped = groupByPath(placeFindings(result.findings, texts, fallback));
    let count = 0;
    for (const [rel, placed] of grouped) {
      const uri = target.kind === 'resource'
        ? vscode.Uri.file(path.join(target.root, ...rel.split('/')))
        : vscode.Uri.file(target.file);
      this.diagnostics.set(uri, placed.map(toDiagnostic));
      count += placed.length;
    }
    return count;
  }

  private report(files: ResourceFile[], skipped: SkippedFile[], result: CheckResult): void {
    const out = this.output;
    out.appendLine(`  Sent ${files.length} file${files.length === 1 ? '' : 's'}.`);
    if (skipped.length) {
      out.appendLine(`  Not sent (${skipped.length}):`);
      for (const s of skipped) out.appendLine(`    ${s.path} — ${s.detail || s.reason}`);
    }
    out.appendLine(`  Result: ${summaryLine(result.summary)}${result.framework ? ` (framework: ${result.framework})` : ''}.`);
    const total = result.summary.errors + result.summary.warnings + result.summary.info;
    if (result.findings.length < total) {
      out.appendLine(`  Listed ${result.findings.length} of ${total} findings: the checker lists up to 25 a rule.`);
    }
    for (const note of result.notes) out.appendLine(`  Note: ${note}`);
  }

  private failed(e: unknown, loud: boolean): Outcome {
    if (e instanceof CheckerRateLimitError) {
      const code = e.code === 'busy' ? 'busy' : 'rate_limited';
      // A refusal that does not say how long still starts a wait: with none,
      // every save sent the resource again.
      const seconds = waitSeconds(e.retryAfterSeconds);
      this.startWait(code, seconds, e.message);
      this.output.appendLine(`  ${e.message}`);
      if (loud) void vscode.window.showWarningMessage(plainText(e.message));
      return { status: 'waiting', code, retryAfterSeconds: seconds, message: e.message };
    }
    const code = e instanceof CheckerError ? e.code : 'error';
    const message = e instanceof Error ? e.message : String(e);
    this.output.appendLine(`  Not checked: ${message}`);
    this.lastText = 'RPForge: not checked';
    this.lastTooltip = `${message}\nClick to try again.`;
    if (!this.wait) this.setIdle();
    if (loud) void vscode.window.showErrorMessage(plainText(`RPForge: ${message}`));
    return { status: 'failed', code, message };
  }
}

export function activate(context: vscode.ExtensionContext): void {
  const checker = new Checker(context);
  context.subscriptions.push(checker);
  checker.start();
}

export function deactivate(): void {
  // Everything is disposed through context.subscriptions.
}
