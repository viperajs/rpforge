import test from 'node:test';
import assert from 'node:assert/strict';
import { EXAMPLES, emptyState } from '../src/lib/emptyState.ts';

// What an empty chat offers under its heading (src/lib/emptyState.ts, used by
// pages/ScriptForge.tsx). Until 2026-10-10 every mode showed the build ideas
// and both mode cards: under "What's broken?" a chip quietly switched to
// Generate, and "Fix a broken script" pointed at the mode already open.

test('Generate offers the build ideas and both other modes', () => {
  assert.deepEqual(emptyState('build'), { examples: EXAMPLES, cards: ['convert', 'fix'] });
  assert.ok(EXAMPLES.length > 0);
});

test('Fix offers no build ideas and no Fix card', () => {
  assert.deepEqual(emptyState('fix'), { examples: [], cards: ['convert'] });
});

test('Convert offers no build ideas and no Convert card', () => {
  assert.deepEqual(emptyState('convert'), { examples: [], cards: ['fix'] });
});
