// What the extension says about itself: no claim the checker cannot back,
// no AI, no vendor names (the same list as rpforge-mcp's copy test), and the
// package fields the stores read.
import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as path from 'node:path';
import { noticeText } from '../../src/notice';

const DIR = path.resolve(__dirname, '..', '..', '..');
const read = (name: string) => readFileSync(path.join(DIR, name), 'utf8');
const pkg = JSON.parse(read('package.json'));

interface Contributes {
  commands: { command: string; title: string; category: string }[];
  configuration: { properties: Record<string, { default: unknown; description?: string; markdownDescription?: string; enumDescriptions?: string[] }> };
}
const contributes = pkg.contributes as Contributes;

const COPY: Record<string, string> = {
  README: read('README.md'),
  CHANGELOG: read('CHANGELOG.md'),
  displayName: pkg.displayName,
  description: pkg.description,
  workspaceTrust: pkg.capabilities.untrustedWorkspaces.description,
  commands: contributes.commands.map((c) => `${c.category}: ${c.title}`).join('\n'),
  settings: Object.values(contributes.configuration.properties)
    .map((p) => [p.description, p.markdownDescription, ...(p.enumDescriptions ?? [])].filter(Boolean).join('\n'))
    .join('\n'),
  notice: noticeText('https://rpforge.onrender.com'),
};

const BANNED: [string, RegExp][] = [
  ['AI checker', /\bAI checker\b/i],
  ['AI', /\bAI\b/],
  ['safe', /\bsafe(ly|ty)?\b/i],
  ['verified', /\bverified\b/i],
  ['guaranteed', /\bguaranteed\b/i],
  ['we run your code', /\bwe run your code\b/i],
  ['vendor', /\b(anthropic|claude|openai|gpt|gemini|vercel|onrender|render\.com|cloudflare|cursor|vscodium)\b/i],
];

for (const [where, text] of Object.entries(COPY)) {
  test(`${where} names no AI, vendor or promise the checker cannot keep`, () => {
    for (const [word, pattern] of BANNED) assert.equal(text.match(pattern), null, `${where} says "${word}"`);
  });
}

test('the notice is the owner\'s sentence', () => {
  assert.equal(COPY.notice, 'Code files of this resource are sent to rpforge.co for a static check. Nothing is executed or stored.');
});

test('the commands and settings the brief asks for', () => {
  assert.deepEqual(contributes.commands.map((c) => `${c.category}: ${c.title}`).slice(0, 3),
    ['RPForge: Check this resource', 'RPForge: Check file', 'RPForge: Clear results']);
  const props = contributes.configuration.properties;
  assert.equal(props['rpforge.checkOnSave'].default, false);
  assert.equal(props['rpforge.framework'].default, 'auto');
  assert.ok(String(props['rpforge.apiUrl'].default).startsWith('https://'));
  assert.deepEqual(pkg.activationEvents.filter((e: string) => e.startsWith('workspaceContains')), ['workspaceContains:**/fxmanifest.lua']);
});

test('package fields for the Marketplace and Open VSX', () => {
  assert.equal(pkg.publisher, 'rpforge');
  assert.equal(pkg.license, 'MIT');
  assert.equal(pkg.engines.vscode, '^1.90.0');
  assert.equal(pkg.main, './dist/extension.js');
  assert.equal(pkg.repository.url, 'https://github.com/viperajs/rpforge.git');
  assert.ok(read('LICENSE').startsWith('MIT License'));
  // Everything is bundled: the package carries no runtime dependency.
  assert.equal(pkg.dependencies, undefined);
});
