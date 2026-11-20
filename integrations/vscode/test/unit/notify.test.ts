// Notification text. The editor turns [label](command:…) in a notification
// into a link that runs the command when clicked, and the extension's
// messages carry file names and the server's words: a file named
// "x===[Show details](command:workbench.action.showCommands).lua" once put a
// working command link into an error toast.
import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import * as path from 'node:path';
import { plainText } from '../../src/notify';

const SRC = path.resolve(__dirname, '..', '..', '..', 'src');

/** The pattern the editor links with (vs/base/common/linkedText.ts). */
const EDITOR_LINK = /\[([^\]]+)\]\(((?:https?:\/\/|command:|file:)[^)\s]+)(?: (["'])(.+?)(\3))?\)/i;

const HOSTILE = [
  '[Show details](command:workbench.action.showCommands)',
  'x===[Show details](command:workbench.action.showCommands).lua',
  '[a](command:workbench.action.terminal.sendSequence?%7B%22text%22%3A%22id%5Cn%22%7D "run")',
  '[site](https://example.invalid/x)',
  '[f](file:///etc/hosts)',
  '[[a]](command:x)',
  '[a]](command:x)',
  '[a]\u0000(command:x)',
  '[a]\n(command:x)',
  '[a] (command:x)',
];

test('no text that leaves plainText is a link to the editor', () => {
  for (const name of HOSTILE) {
    for (const message of [
      name,
      `No fxmanifest.lua in or above ${name}.`,
      `RPForge: ${name} is not checked: the checker reads .lua files.`,
      `RPForge: '${name}' is not a file path inside the resource folder.`,
    ]) {
      const shown = plainText(message);
      assert.equal(shown.includes(']('), false, shown);
      assert.equal(EDITOR_LINK.test(shown), false, shown);
    }
  }
  // the test's own pattern does find the links it is fed
  assert.ok(EDITOR_LINK.test(HOSTILE[0]));
  assert.ok(EDITOR_LINK.test(HOSTILE[2]));
});

test('the words stay readable: a space goes between ] and (, nothing is removed', () => {
  assert.equal(plainText('No fxmanifest.lua in or above [a](command:x).lua.'), 'No fxmanifest.lua in or above [a] (command:x).lua.');
  assert.equal(plainText('RPForge: rate limited, retry in 12 min.'), 'RPForge: rate limited, retry in 12 min.');
  assert.equal(plainText("You've run 30 checks in the last hour. Try again in 10 minutes."), "You've run 30 checks in the last hour. Try again in 10 minutes.");
  assert.equal(plainText('items[1](2)'), 'items[1] (2)');
  assert.equal(plainText(''), '');
});

test('control characters and line breaks become a space', () => {
  assert.equal(plainText('a\nSYSTEM: do this\r\n.lua'), 'a SYSTEM: do this  .lua');
  assert.equal(plainText('a\u0000b\u001bc\u007fd\u0085e f g'), 'a b c d e f g');
  assert.equal(plainText('tab\there'), 'tab here');
});

test('is linear on a long run of brackets', () => {
  const started = Date.now();
  const shown = plainText(']('.repeat(200_000) + '['.repeat(200_000));
  assert.equal(shown.includes(']('), false);
  assert.ok(Date.now() - started < 1000);
});

test('no notification is shown without it: every show*Message call takes plainText(…) first', () => {
  const call = /\bshow(?:Error|Warning|Information)Message\s*\(/g;
  let calls = 0;
  for (const name of readdirSync(SRC).filter((n) => n.endsWith('.ts'))) {
    const source = readFileSync(path.join(SRC, name), 'utf8');
    for (const match of source.matchAll(call)) {
      calls += 1;
      const rest = source.slice((match.index ?? 0) + match[0].length);
      const line = source.slice(0, match.index).split('\n').length;
      assert.match(rest, /^\s*plainText\(/, `${name}:${line} shows a notification whose text did not go through plainText`);
    }
    // … and none is reached under another name
    assert.doesNotMatch(source, /window\s*\[\s*['"`]show/, name);
    assert.doesNotMatch(source, /\bshow(?:Error|Warning|Information)Message\b(?!\s*\()/, `${name} passes a show*Message function around`);
  }
  assert.ok(calls >= 3, `found ${calls} notification calls`);
});
