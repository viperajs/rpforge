import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { CHECKER_RULES } from '../src/lib/checkerRules.ts';
import {
  CHECKER_FAQ, CHECKER_PATH, CODE_EXTENSIONS, CTA_LINKS, MAX_FILES, MAX_FILE_BYTES, MAX_TOTAL_BYTES, MAX_ZIP_BYTES,
  BACKDOOR_RULES, backdoorFindings, backdoorVerdict, checkErrorMessage, checkerFaqJsonLd, fileNameProblem, groupFindings, noteFindings, pasteProblem, pastedFiles,
  sizeText, summaryText, zipProblem,
} from '../src/lib/scriptChecker.ts';
import { PUBLIC_PATHS } from '../src/lib/routes.ts';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const BACKEND = read('../../backend/script_checker.py');
const PAGE = read('../src/pages/ScriptChecker.tsx');
const SEO = read('../src/lib/seo.ts');

const backendRules = () => {
  const block = BACKEND.slice(BACKEND.indexOf('RULES: "dict[str, dict]" = {'), BACKEND.indexOf('\n}\n', BACKEND.indexOf('RULES: "dict[str, dict]" = {')));
  return [...block.matchAll(/\n    "([a-z0-9-]+)": \{\n        "severity": "(error|warning|note)"/g)].map((m) => ({ id: m[1], severity: m[2] }));
};

test('the page lists exactly the backend rules, in its order, with the same severities', () => {
  const backend = backendRules();
  assert.ok(backend.length >= 15);
  assert.deepEqual(CHECKER_RULES.map((r) => ({ id: r.id, severity: r.severity })), backend);
  for (const r of CHECKER_RULES) {
    assert.ok(r.title.length > 10 && r.text.length > 60, r.id);
  }
});

test('the limits and extensions mirror the backend', () => {
  assert.match(BACKEND, /^MAX_FILES = 50$/m);
  assert.match(BACKEND, /^MAX_ZIP_BYTES = 2_000_000$/m);
  assert.match(BACKEND, /^MAX_FILE_BYTES = 1_000_000$/m);
  assert.match(BACKEND, /^MAX_TOTAL_BYTES = 2_000_000$/m);
  assert.equal(MAX_FILES, 50);
  assert.equal(MAX_ZIP_BYTES, 2_000_000);
  assert.equal(MAX_FILE_BYTES, 1_000_000);
  assert.equal(MAX_TOTAL_BYTES, 2_000_000);
  const backendExts = /CODE_EXTENSIONS = frozenset\(\{([^}]+)\}\)/.exec(BACKEND)[1].match(/"(\w+)"/g).map((s) => s.replace(/"/g, '')).sort();
  assert.deepEqual([...CODE_EXTENSIONS].sort(), backendExts);
});

test('file names: a relative code path passes, everything else says why', () => {
  assert.equal(fileNameProblem(' ./client/Main.lua '), null);
  assert.equal(fileNameProblem('html\\index.html'), null);
  assert.match(fileNameProblem(''), /Give the file a name/);
  assert.match(fileNameProblem('../x.lua'), /inside the resource folder/);
  assert.match(fileNameProblem('/etc/x.lua'), /inside the resource folder/);
  assert.match(fileNameProblem('C:/x.lua'), /inside the resource folder/);
  assert.match(fileNameProblem('a//b.lua'), /inside the resource folder/);
  assert.match(fileNameProblem('logo.png'), /not a code file/);
  assert.match(fileNameProblem('notes'), /not a code file/);
});

test('pasteProblem: the caps and duplicates, blank rows left out first', () => {
  const ok = [{ name: 'fxmanifest.lua', content: "fx_version 'cerulean'" }];
  assert.equal(pasteProblem(ok), null);
  assert.match(pasteProblem([]), /at least one file/);
  assert.match(pasteProblem(Array.from({ length: 51 }, (_, i) => ({ name: `f${i}.lua`, content: 'x' }))), /51 files/);
  assert.match(pasteProblem([{ name: 'a.lua', content: 'x' }, { name: './A.lua', content: 'y' }]), /listed twice/);
  assert.match(pasteProblem([{ name: 'a.lua', content: 'é'.repeat(500_001) }]), /1\.1 MB; the checker reads files up to 1\.0 MB/);
  assert.match(pasteProblem([{ name: 'a.lua', content: 'x'.repeat(900_000) }, { name: 'b.lua', content: 'x'.repeat(900_000) }, { name: 'c.lua', content: 'x'.repeat(300_000) }]), /more than 2\.0 MB/);
  assert.deepEqual(pastedFiles([{ name: ' ', content: '' }, { name: './a.lua', content: 'x' }, { name: '', content: 'y' }]),
    [{ name: 'a.lua', content: 'x' }, { name: '', content: 'y' }]);
  assert.match(pasteProblem(pastedFiles([{ name: '', content: 'y' }])), /Give the file a name/);
});

test('zipProblem: name, empty, size', () => {
  assert.equal(zipProblem('qb-shop.zip', 1024), null);
  assert.equal(zipProblem('QB-SHOP.ZIP', MAX_ZIP_BYTES), null);
  assert.match(zipProblem('qb-shop.rar', 10), /Upload a \.zip/);
  assert.match(zipProblem('qb-shop.zip', 0), /empty/);
  assert.match(zipProblem('qb-shop.zip', MAX_ZIP_BYTES + 1), /2\.1 MB; the checker takes zips up to 2\.0 MB/);
});

test('sizeText rounds up so a size over a cap never reads as the cap', () => {
  assert.equal(sizeText(2_000_000), '2.0 MB');
  assert.equal(sizeText(2_000_001), '2.1 MB');
  assert.equal(sizeText(999_999), '1000 KB');
  assert.equal(sizeText(1), '1 KB');
});

const finding = (rule, file, line, severity = 'error') => ({ rule, severity, file, line, message: 'm', fix: 'f' });
const result = (findings) => ({
  framework: 'QBCore', framework_reason: 'fxmanifest.lua names qb-core',
  errors: findings.filter((f) => f.severity === 'error').length,
  warnings: findings.filter((f) => f.severity === 'warning').length,
  minor: findings.filter((f) => f.severity === 'note').length,
  findings, checked: ['fxmanifest.lua'], notes: [],
});

test('notes stay out of the groups and the summary: a resource with only notes reads as clean', () => {
  const r = result([finding('manifest-undeclared-dependency', 'client.lua', 4, 'note'), finding('lua-duplicate-framework-local', 'server.lua', 9, 'note')]);
  assert.equal(r.minor, 2);
  assert.deepEqual(groupFindings(r), []);
  assert.equal(noteFindings(r).length, 2);
  assert.equal(summaryText(r), 'No issues found by these checks.');
  const mixed = result([finding('a', 'x.lua', 1), finding('manifest-undeclared-dependency', 'x.lua', 2, 'note')]);
  assert.equal(summaryText(mixed), '1 error');
  assert.deepEqual(groupFindings(mixed).map((g) => g.findings.length), [1]);
});

test('groupFindings: manifest first, then files by name, no-file findings last, each in line order', () => {
  const r = result([
    finding('lua-restricted-library', 'server.lua', 9),
    finding('manifest-game-invalid', 'fxmanifest.lua', 2),
    finding('framework-mixed', 'client.lua', 4, 'warning'),
    finding('manifest-fx-version-missing', 'fxmanifest.lua', null),
    finding('lua-syntax-error', 'client.lua', 1),
    finding('x', null, null),
  ]);
  const groups = groupFindings(r);
  assert.deepEqual(groups.map((g) => g.file), ['fxmanifest.lua', 'client.lua', 'server.lua', 'Resource']);
  assert.deepEqual(groups[0].findings.map((f) => f.line), [2, null]);
  assert.deepEqual(groups[1].findings.map((f) => f.rule), ['lua-syntax-error', 'framework-mixed']);
});

test('the backdoor check: its rules exist in the catalog, and its findings leave the file groups for their own section', () => {
  const ids = CHECKER_RULES.map((r) => r.id);
  for (const rule of BACKDOOR_RULES) assert.ok(ids.includes(rule), rule);
  assert.deepEqual(ids.filter((id) => /backdoor|hidden-script/.test(id)).sort(), [...BACKDOOR_RULES].sort());
  const r = {
    ...result([
      finding('backdoor-remote-code', 'server.lua', 40),
      finding('lua-syntax-error', 'server.lua', 3),
      finding('manifest-hidden-script', 'fxmanifest.lua', 7),
      finding('backdoor-hidden-loader', 'server.lua', 12),
    ]),
    checked: ['fxmanifest.lua', 'server.lua', 'html/app.js', 'html/index.html'],
  };
  assert.deepEqual(backdoorFindings(r).map((f) => [f.file, f.line]), [['fxmanifest.lua', 7], ['server.lua', 12], ['server.lua', 40]]);
  assert.deepEqual(groupFindings(r, false).map((g) => [g.file, g.findings.map((f) => f.rule)]), [['server.lua', ['lua-syntax-error']]]);
  assert.equal(groupFindings(r).length, 2);
  const v = backdoorVerdict(r);
  assert.equal(v.title, '3 backdoor patterns found');
  assert.equal(v.scanned, 3);
  assert.match(v.text, /^Found in 3 Lua and JavaScript files\./);
  assert.equal(summaryText(r), '4 errors');
});

test('the backdoor check on a clean result says what was scanned for and never that the resource is safe', () => {
  const clean = { ...result([finding('lua-syntax-error', 'client.lua', 1)]), checked: ['fxmanifest.lua'] };
  const v = backdoorVerdict(clean);
  assert.equal(v.found, 0);
  assert.equal(v.title, 'No backdoor patterns found');
  assert.match(v.text, /^1 Lua and JavaScript file scanned for /);
  assert.match(v.text, /a backdoor written another way is not found/);
  const one = backdoorVerdict(result([finding('backdoor-remote-code', 'fxmanifest.lua', 2)]));
  assert.equal(one.title, '1 backdoor pattern found');
  const none = backdoorVerdict({ ...clean, findings: [], checked: ['html/index.html', 'style.css'] });
  assert.equal(none.title, 'Nothing to scan');
  for (const text of [v, one, none].map((x) => `${x.title} ${x.text}`)) {
    assert.doesNotMatch(text, /\b(safe|secure|clean)\b|no backdoors? (found|inside|in)\b/i);
  }
});

test('summaryText never claims the script is correct', () => {
  assert.equal(summaryText(result([])), 'No issues found by these checks.');
  assert.equal(summaryText(result([finding('a', 'x.lua', 1)])), '1 error');
  assert.equal(summaryText(result([finding('a', 'x.lua', 1), finding('b', 'x.lua', 2), finding('c', 'x.lua', 3, 'warning')])), '2 errors, 1 warning');
  assert.equal(summaryText(result([finding('c', 'x.lua', 3, 'warning'), finding('d', 'x.lua', 4, 'warning')])), '2 warnings');
});

test('checkErrorMessage: the server sentence for a 400 or 429, our own for the rest', () => {
  assert.equal(checkErrorMessage(429, { detail: { error: 'rate_limited', message: "You've run 30 checks in the last hour. Try again in 12 minutes." } }),
    "You've run 30 checks in the last hour. Try again in 12 minutes.");
  assert.match(checkErrorMessage(429, null), /Too many checks/);
  assert.equal(checkErrorMessage(400, { detail: { error: 'bad_input', message: 'zip has 60 files (over the 50-file limit)' } }), 'zip has 60 files (over the 50-file limit)');
  assert.match(checkErrorMessage(413, { detail: 'Request body too large (over 2100000 bytes).' }), /up to 2\.0 MB/);
  assert.match(checkErrorMessage(422, { detail: [{ msg: 'x' }] }), /refused/);
  assert.match(checkErrorMessage(null, null), /Could not reach/);
  assert.match(checkErrorMessage(500, { detail: 'boom' }), /could not run/);
  // Checks take turns on the server; one that waited too long for its turn is told so, in the server's words.
  assert.equal(checkErrorMessage(503, { detail: { error: 'busy', message: 'The checker is busy right now — try again in a minute.' } }),
    'The checker is busy right now — try again in a minute.');
  assert.match(checkErrorMessage(503, { detail: 'Service Unavailable' }), /could not run/);
  assert.match(checkErrorMessage(503, { detail: { error: 'other', message: 'server.lua exploded' } }), /could not run/);
  // Never the server's raw detail for a 500 (it could name a file).
  assert.ok(!checkErrorMessage(500, { detail: 'server.lua exploded' }).includes('server.lua'));
});

test('the CTA links open the tools without sending anything, and the FAQ is JSON-LD ready', () => {
  assert.deepEqual(CTA_LINKS.map((c) => c.to), ['/scriptforge?mode=fix', '/scriptforge?mode=convert']);
  assert.ok(CHECKER_FAQ.length >= 4);
  const ld = checkerFaqJsonLd();
  assert.equal(ld['@type'], 'FAQPage');
  assert.equal(ld.mainEntity.length, CHECKER_FAQ.length);
  assert.match(PAGE, /recordCta\(c\.target\)/);
  assert.ok(!PAGE.includes('/chat/'), 'the page never posts into the chat');
});

test('the route is public and prerendered, with the brief\'s title', () => {
  assert.equal(CHECKER_PATH, '/fivem-script-checker');
  assert.ok(PUBLIC_PATHS.includes(CHECKER_PATH));
  const entry = SEO.slice(SEO.indexOf(`'${CHECKER_PATH}': {`));
  assert.match(entry, /title: 'Free FiveM Script Checker for QBCore, ESX and Qbox'/);
  const description = /description:\s*\n?\s*'([^']+)'/.exec(entry)[1];
  assert.ok(description.length >= 110 && description.length <= 160, `description is ${description.length} chars`);
});

test('calm copy: no claims the checks cannot back', () => {
  const everything = JSON.stringify(CHECKER_RULES) + JSON.stringify(CHECKER_FAQ) + PAGE;
  for (const re of [/100%/, /guarantee/i, /bug[- ]free/i, /fully (safe|secure)/i, /certif/i, /\bbest\b.*\bchecker\b/i]) {
    assert.doesNotMatch(everything, re, String(re));
  }
  assert.match(PAGE, /No issues found by these checks|summaryText/);
});
