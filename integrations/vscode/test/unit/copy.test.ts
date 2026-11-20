// What the extension says about itself: no claim the checker cannot back,
// no AI, no vendor names (the same list as rpforge-mcp's copy test), and the
// package fields the stores read.
import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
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

test('rpforge.apiUrl defaults to the address the shared client uses', () => {
  // One constant: integrations/checker-client/src/api.ts DEFAULT_BASE_URL.
  const api = readFileSync(path.join(DIR, '..', 'checker-client', 'src', 'api.ts'), 'utf8');
  const constant = /export const DEFAULT_BASE_URL = "([^"]+)";/.exec(api);
  assert.ok(constant, 'checker-client names its default');
  assert.equal(contributes.configuration.properties['rpforge.apiUrl'].default, constant[1]);
  assert.equal(constant[1], 'https://rpforge.onrender.com');
  // The website's address is never the API's.
  for (const name of readdirSync(path.join(DIR, 'src'))) {
    assert.equal(read(path.join('src', name)).includes('www.rpforge.co/api'), false, name);
  }
});

test('the README says what leaves the machine, and nothing the API cannot find', () => {
  const readme = COPY.README;
  // manifest-file-missing needs the whole file list, which is never sent.
  assert.doesNotMatch(readme, /files it lists that are not there/);
  for (const sent of ['the framework setting', "the extension's name (`vscode`)", 'its version']) assert.ok(readme.includes(sent), sent);
  assert.match(readme, /Anything written in them, such as a webhook URL in `config\.lua`, is sent with them/);
  // The folders that are not read: checker-client's own list, dist not in it.
  const collect = readFileSync(path.join(DIR, '..', 'checker-client', 'src', 'collect.ts'), 'utf8');
  const folders = /SKIPPED_FOLDERS: readonly string\[\] = \[([^\]]+)\]/.exec(collect);
  assert.ok(folders, 'collect.ts lists the folders it does not read');
  const names = [...folders[1].matchAll(/"([^"]+)"/g)].map((m) => m[1]);
  assert.deepEqual(names, ['node_modules', '.git', 'stream']);
  for (const name of names) assert.ok(readme.includes(`\`${name}\``), name);
  assert.doesNotMatch(readme, /`dist`,? (and|or) `stream`/);
  assert.doesNotMatch(readme, /\bsets `sv_licenseKey`/);
  assert.match(readme, /names `sv_licenseKey` or `rcon_password` anywhere but in a `GetConvar` read/);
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
