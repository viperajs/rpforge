import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { TIER_STRENGTHS, tierTitle } from '../src/lib/tierStrengths.ts';

const TIERS_PY = readFileSync(new URL('../../backend/model_tiers.py', import.meta.url), 'utf8');
const src = (p) => readFileSync(new URL(p, import.meta.url), 'utf8');

test('every model the backend sells has a "best for", and nothing else does', () => {
  const block = /^TIERS = \{([\s\S]*?)^\}/m.exec(TIERS_PY)[1];
  const keys = [...block.matchAll(/^\s*"(\w+)":\s*\{/gm)].map((m) => m[1]);
  assert.deepEqual(Object.keys(TIER_STRENGTHS).sort(), keys.sort());
  for (const s of Object.values(TIER_STRENGTHS)) {
    assert.ok(s.bestFor && s.examples);
    assert.doesNotMatch(s.bestFor + s.examples, /\d+\s*credit/i, 'prices come from the server, never this copy');
  }
});

test('the composer and Pricing say it', () => {
  assert.equal(tierTitle('advanced', 'Advanced', '4 credits'),
    'Advanced · 4 credits per message — best for multi-file resources with a UI');
  assert.equal(tierTitle('nope', 'X', '1 credit'), 'X · 1 credit per message');
  assert.match(src('../src/components/chat/Composer.tsx'), /title=\{p\.tiers\?\.\[key\] \? tierTitle\(key,/);
  const pricing = src('../src/pages/Pricing.tsx');
  assert.match(pricing, /Which model for which script/);
  assert.match(pricing, /TIER_KEYS\.map\(\(key\) =>/);
  assert.match(pricing, /\{catalog\.tiers\[key\]\.label\}/, 'labels and prices from the server catalog');
});
