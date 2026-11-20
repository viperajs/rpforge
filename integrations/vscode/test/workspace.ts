// A throwaway copy of test/fixtures/workspace, so a test that saves a file
// never changes the fixture, and a user-data folder of its own.
import { cpSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import * as path from 'node:path';

export const PACKAGE_DIR = path.resolve(__dirname, '..', '..');

export function scratch(): { workspace: string; userData: string; base: string } {
  const base = mkdtempSync(path.join(tmpdir(), 'rpforge-vscode-'));
  const workspace = path.join(base, 'workspace');
  cpSync(path.join(PACKAGE_DIR, 'test', 'fixtures', 'workspace'), workspace, { recursive: true });
  return { workspace, userData: path.join(base, 'user-data'), base };
}

/** The editor version the tests run: the lowest one the extension supports
 * (engines.vscode), unless VSCODE_TEST_VERSION says otherwise ("stable"…). */
export const VSCODE_VERSION = process.env.VSCODE_TEST_VERSION || '1.90.0';
