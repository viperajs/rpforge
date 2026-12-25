// The home page's prompt box handing its text to ScriptForge (lib/draft.ts).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DRAFT_MAX_CHARS, draftFrom, draftState } from '../src/lib/draft.ts';

const src = (p) => readFileSync(new URL(p, import.meta.url), 'utf8');

test('a draft goes over with its framework, trimmed and capped', () => {
  assert.deepEqual(draftFrom(draftState('  a drug lab  ', 'ESX')), { text: 'a drug lab', framework: 'ESX' });
  assert.equal(draftFrom(draftState('x'.repeat(DRAFT_MAX_CHARS + 50), 'ESX')).text.length, DRAFT_MAX_CHARS);
  assert.deepEqual(draftFrom(draftState('', 'Qbox')), { text: '', framework: 'Qbox' });
});

test('anything else in the history state is no draft', () => {
  for (const state of [null, undefined, 'text', 7, {}, { draft: null }, { draft: 'text' }, { draft: { text: 4 } }]) {
    assert.equal(draftFrom(state), null);
  }
  assert.deepEqual(draftFrom({ draft: { text: 'a', framework: 3 } }), { text: 'a' });
});

test('the text never goes into the URL, and the chat checks the framework it is given', () => {
  const prompt = src('../src/components/home/Prompt.tsx');
  assert.match(prompt, /navigate\('\/scriptforge', \{ state: draftState\(text, framework\) \}\)/);
  assert.doesNotMatch(prompt, /encodeURIComponent|[?&](?:q|text|prompt)=/);
  assert.match(src('../src/pages/ScriptForge.tsx'), /isFramework\(draft\?\.framework\) \? draft\.framework/);
});
