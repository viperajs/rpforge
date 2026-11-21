import test from 'node:test';
import assert from 'node:assert/strict';
import {
  cutOffAdviceFrom, cutOffAdviceFromTurn, cutOffAdviceShown, sizeWarningFrom, sizeWarningShown, smallerPlanText,
  CUT_OFF_TURN_ADVICE, SMALLER_PLAN_PROMPT,
} from '../src/lib/sizeWarning.ts';

const detail = {
  error: 'too_large_to_build',
  message: 'This asks for about 60 separate things — more than one Standard generation can write (about 45). '
    + 'It would most likely be cut off before it finished, and nothing would be built. Describe a smaller first '
    + 'version, then add the rest as changes, or pick Advanced. Nothing was charged.',
  units: 60, capacity: 45, bigger_tier: 'advanced',
};

test('sizeWarningFrom: a too_large_to_build refusal becomes the warning, with the tier that fits', () => {
  assert.deepEqual(sizeWarningFrom({ ...detail, can_confirm: true }, '  A HUD with 60 gauges  ', 'standard'), {
    message: detail.message, biggerTier: 'advanced', canConfirm: true, text: 'A HUD with 60 gauges', tier: 'standard',
    source: 'message',
  });
  assert.equal(sizeWarningFrom({ ...detail, bigger_tier: null }, 'x', 'pro').biggerTier, null);
});

test('sizeWarningFrom: "Build anyway" only where the server takes it', () => {
  // can_confirm is false on the largest tier, when no tier fits, and for a day
  // after a build of the account was cut off (backend main._chat_build).
  assert.equal(sizeWarningFrom({ ...detail, can_confirm: true }, 'x', 'standard').canConfirm, true);
  assert.equal(sizeWarningFrom({ ...detail, can_confirm: false }, 'x', 'standard').canConfirm, false);
  assert.equal(sizeWarningFrom(detail, 'x', 'standard').canConfirm, false);   // a server that does not say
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

const cutOffBefore = {
  error: 'cut_off_before',
  message: 'A request this size was cut off 12 minutes ago on RPForge 2.0, and Standard writes less: it would be cut '
    + 'off again, and nothing would be built. Ask the planner for a smaller first version (free), then add the rest '
    + 'as changes. Nothing was charged.',
  cut_off_tier: 'pro', bigger_tier: null, can_confirm: false,
};

test('cutOffAdviceFrom: a cut_off_before refusal becomes the advice, any other is not', () => {
  assert.deepEqual(cutOffAdviceFrom(cutOffBefore), { message: cutOffBefore.message });
  assert.equal(cutOffAdviceFrom(detail), null);
  assert.equal(cutOffAdviceFrom({ error: 'cut_off_before' }), null);
  assert.equal(cutOffAdviceFrom('Describe your script first'), null);
  assert.equal(cutOffAdviceFrom(undefined), null);
});

test('cutOffAdviceFromTurn: a build turn cut off at its output budget', () => {
  const cut = { type: 'error', category: 'truncated', message: 'AI generation failed: this script is too big. No credit was charged.' };
  // The thread shows the server's message; above the composer, only the way out.
  assert.deepEqual(cutOffAdviceFromTurn(cut, 'build'), { message: CUT_OFF_TURN_ADVICE });
  assert.match(CUT_OFF_TURN_ADVICE, /nothing was charged/);
  assert.equal(cutOffAdviceFromTurn({ ...cut, category: 'validation' }, 'build'), null);
  assert.equal(cutOffAdviceFromTurn(cut, 'convert'), null);
  assert.equal(cutOffAdviceFromTurn({ ...cut, type: 'done' }, 'build'), null);
  assert.equal(cutOffAdviceFromTurn(null, 'build'), null);
});

test('cutOffAdviceShown: in Generate mode, Plan on or off', () => {
  // A plan card's Generate goes with Plan on: its refusal must show too.
  const a = cutOffAdviceFrom(cutOffBefore);
  assert.equal(cutOffAdviceShown(a, { mode: 'build' }), true);
  assert.equal(cutOffAdviceShown(a, { mode: 'fix' }), false);
  assert.equal(cutOffAdviceShown(a, { mode: 'convert' }), false);
  assert.equal(cutOffAdviceShown(null, { mode: 'build' }), false);
});

test('smallerPlanText: the prompt, with a refused message the composer holds under it', () => {
  assert.equal(SMALLER_PLAN_PROMPT,
    'Plan a smaller first version of this: only the core. List what is left for later changes.');
  assert.equal(smallerPlanText(''), SMALLER_PLAN_PROMPT);            // the turn ran: the request is in the thread
  assert.equal(smallerPlanText('  \n '), SMALLER_PLAN_PROMPT);
  assert.equal(smallerPlanText(' A tournament system '), `${SMALLER_PLAN_PROMPT}\n\nA tournament system`);
  const once = smallerPlanText('A tournament system');
  assert.equal(smallerPlanText(once), once);                         // a second click adds nothing
});
