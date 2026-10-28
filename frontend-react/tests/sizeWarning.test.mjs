import test from 'node:test';
import assert from 'node:assert/strict';
import { sizeWarningFrom, sizeWarningShown } from '../src/lib/sizeWarning.ts';

const detail = {
  error: 'too_large_to_build',
  message: 'This asks for about 60 separate things — more than one Standard generation can write (about 45). '
    + 'It would most likely be cut off before it finished, and nothing would be built. Describe a smaller first '
    + 'version, then add the rest as changes, or pick Advanced. Nothing was charged.',
  units: 60, capacity: 45, bigger_tier: 'advanced',
};

test('sizeWarningFrom: a too_large_to_build refusal becomes the warning, with the tier that fits', () => {
  assert.deepEqual(sizeWarningFrom(detail, '  A HUD with 60 gauges  ', 'standard'), {
    message: detail.message, biggerTier: 'advanced', text: 'A HUD with 60 gauges', tier: 'standard', source: 'message',
  });
  assert.equal(sizeWarningFrom({ ...detail, bigger_tier: null }, 'x', 'pro').biggerTier, null);
});

test('sizeWarningFrom: any other refusal is not a size warning', () => {
  assert.equal(sizeWarningFrom({ error: 'price_changed', message: 'x' }, 'x', 'standard'), null);
  assert.equal(sizeWarningFrom('Describe your script first', 'x', 'standard'), null);
  assert.equal(sizeWarningFrom(undefined, 'x', 'standard'), null);
});

test('sizeWarningShown: only while the same words go out on the same tier as a Plan-off message', () => {
  const w = sizeWarningFrom(detail, 'A HUD with 60 gauges', 'standard');
  const now = { text: 'A HUD with 60 gauges ', tier: 'standard', mode: 'build', planOn: false };
  assert.equal(sizeWarningShown(w, now), true);
  assert.equal(sizeWarningShown(w, { ...now, text: 'A HUD with 30 gauges' }), false);   // edited: checked again on send
  assert.equal(sizeWarningShown(w, { ...now, tier: 'advanced' }), false);              // "Use Advanced"
  assert.equal(sizeWarningShown(w, { ...now, planOn: true }), false);
  assert.equal(sizeWarningShown(w, { ...now, mode: 'convert' }), false);
  assert.equal(sizeWarningShown(null, now), false);
});

test("sizeWarningShown: a plan card's Generate keeps its warning on the same tier, Plan on or off", () => {
  // No text: the server measured the idea the planner's plan was written from.
  const w = sizeWarningFrom(detail, '', 'pro');
  assert.equal(w.source, 'plan');
  const now = { text: '', tier: 'pro', mode: 'build', planOn: true };
  assert.equal(sizeWarningShown(w, now), true);
  assert.equal(sizeWarningShown(w, { ...now, planOn: false, text: 'something new' }), true);
  assert.equal(sizeWarningShown(w, { ...now, tier: 'advanced' }), false);
  assert.equal(sizeWarningShown(w, { ...now, mode: 'fix' }), false);
});
