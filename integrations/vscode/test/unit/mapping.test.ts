import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import {
  docsTarget,
  groupByPath,
  levelOf,
  lineRange,
  messageOf,
  placeFindings,
  sentPath,
  type FindingLike,
} from '../../src/mapping';

const LUA = [
  "fx_version 'cerulean'",   // line 1
  '',                         // line 2
  '    local x = io.open()',  // line 3
  '\tprint(x)',               // line 4
].join('\n');

test('a 1-based line is the 0-based line, from its first non-blank character to its end', () => {
  assert.deepEqual(lineRange(LUA, 3, null), { startLine: 2, startCharacter: 4, endLine: 2, endCharacter: 23 });
  assert.deepEqual(lineRange(LUA, 1, null), { startLine: 0, startCharacter: 0, endLine: 0, endCharacter: 21 });
  assert.deepEqual(lineRange(LUA, 4, null), { startLine: 3, startCharacter: 1, endLine: 3, endCharacter: 9 });
});

test('a blank line is covered from its start', () => {
  assert.deepEqual(lineRange(LUA, 2, null), { startLine: 1, startCharacter: 0, endLine: 1, endCharacter: 0 });
});

test('a 1-based column starts the range there, never past the end of the line', () => {
  assert.deepEqual(lineRange(LUA, 3, 11), { startLine: 2, startCharacter: 10, endLine: 2, endCharacter: 23 });
  assert.deepEqual(lineRange(LUA, 3, 500), { startLine: 2, startCharacter: 23, endLine: 2, endCharacter: 23 });
});

test('no line, line 0, a negative or fractional line: the first line', () => {
  for (const line of [null, undefined, 0, -3, 2.5]) {
    assert.equal(lineRange(LUA, line, null).startLine, 0, String(line));
  }
});

test('a line past the end of the text is the last line', () => {
  assert.deepEqual(lineRange(LUA, 99, null), { startLine: 3, startCharacter: 1, endLine: 3, endCharacter: 9 });
});

test('CRLF and a lone CR break lines the way the editor does', () => {
  assert.equal(lineRange('a\r\nb\r\n  c', 3, null).startCharacter, 2);
  assert.equal(lineRange('a\r\nb\r\n  c', 3, null).startLine, 2);
  assert.equal(lineRange('a\rb\r  c', 3, null).startLine, 2);
  assert.equal(lineRange('a\r\nb', 2, null).endCharacter, 1);
});

test('unknown text: the line as given, an empty range at its start', () => {
  assert.deepEqual(lineRange(undefined, 7, null), { startLine: 6, startCharacter: 0, endLine: 6, endCharacter: 0 });
});

test('severities: error, warning, and info (or anything else) as information', () => {
  assert.equal(levelOf('error'), 'error');
  assert.equal(levelOf('warning'), 'warning');
  assert.equal(levelOf('info'), 'info');
  assert.equal(levelOf('note'), 'info');
});

test('only absolute http(s) docs links are kept', () => {
  assert.equal(docsTarget('https://www.rpforge.co/fivem-script-checker#lua-syntax-error'),
    'https://www.rpforge.co/fivem-script-checker#lua-syntax-error');
  assert.equal(docsTarget('command:workbench.action.terminal.new'), undefined);
  assert.equal(docsTarget('file:///etc/passwd'), undefined);
  assert.equal(docsTarget('/fivem-script-checker'), undefined);
  assert.equal(docsTarget(null), undefined);
});

test("a finding's file is matched to the path that was sent", () => {
  const sent = ['fxmanifest.lua', 'client/main.lua', 'Server/Main.lua'];
  assert.equal(sentPath('client/main.lua', sent), 'client/main.lua');
  assert.equal(sentPath('./client/main.lua', sent), 'client/main.lua');
  assert.equal(sentPath('client\\main.lua', sent), 'client/main.lua');
  assert.equal(sentPath('server/main.lua', sent), 'Server/Main.lua');
  assert.equal(sentPath('../outside.lua', sent), undefined);
  assert.equal(sentPath('missing.lua', sent), undefined);
});

test('the hint follows the message on its own line, once', () => {
  assert.equal(messageOf({ message: 'io is not available.', hint: 'Use LoadResourceFile.' }),
    'io is not available.\nUse LoadResourceFile.');
  assert.equal(messageOf({ message: 'Same.', hint: 'Same.' }), 'Same.');
  assert.equal(messageOf({ message: 'No hint.', hint: null }), 'No hint.');
});

function finding(over: Partial<FindingLike>): FindingLike {
  return { ruleId: 'r', severity: 'error', file: null, line: null, column: null, message: 'm', hint: null, docsUrl: null, ...over };
}

test('findings land on the sent files; no file, or a file not sent, goes to the fallback', () => {
  const texts = new Map([
    ['fxmanifest.lua', "fx_version 'cerulean'\ngame 'gta5'"],
    ['client/main.lua', 'a\n  b\nc'],
  ]);
  const placed = placeFindings([
    finding({ ruleId: 'one', file: 'client/main.lua', line: 2, severity: 'warning', docsUrl: 'https://x.test/a' }),
    finding({ ruleId: 'two', file: null, line: null, severity: 'info' }),
    finding({ ruleId: 'three', file: 'html/index.html', line: 4 }),
  ], texts, 'fxmanifest.lua');

  assert.equal(placed[0].path, 'client/main.lua');
  assert.deepEqual(placed[0].range, { startLine: 1, startCharacter: 2, endLine: 1, endCharacter: 3 });
  assert.equal(placed[0].level, 'warning');
  assert.equal(placed[0].docsUrl, 'https://x.test/a');

  assert.equal(placed[1].path, 'fxmanifest.lua');
  assert.equal(placed[1].range.startLine, 0);
  assert.equal(placed[1].level, 'info');

  // Line 4 is the other file's line, so it is not used on the manifest.
  assert.equal(placed[2].path, 'fxmanifest.lua');
  assert.equal(placed[2].range.startLine, 0);
  assert.equal(placed[2].message, 'html/index.html: m');

  const grouped = groupByPath(placed);
  assert.deepEqual([...grouped.keys()], ['client/main.lua', 'fxmanifest.lua']);
  assert.equal(grouped.get('fxmanifest.lua')?.length, 2);
});
