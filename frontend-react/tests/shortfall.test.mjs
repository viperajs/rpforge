import test from 'node:test';
import assert from 'node:assert/strict';
import { shortfallFor } from '../src/lib/shortfall.ts';

// What the "Not enough credits" dialog is told (src/lib/shortfall.ts). A hold
// comes whole from one bucket (backend main._reserve_credits), so 1 paid and 1
// trial credit can't pay a 2-credit Standard fix. Until 2026-10-10 the dialog
// heard only the paid count: "you have 1 left" beside a navbar showing a trial
// credit too, and "Out of credits" with 0 paid and 1 trial.

test('1 paid + 1 trial on a 2-credit Standard fix: both counts, and that one bucket pays', () => {
  assert.deepEqual(shortfallFor(2, 1, 1, true),
    { required: 2, balance: 1, trial: 1, trialOnly: false, oneBucket: true });
});

test('0 paid + 1 trial: the trial credit is counted, so the user is not "out of credits"', () => {
  assert.deepEqual(shortfallFor(2, 0, 1, true),
    { required: 2, balance: 0, trial: 1, trialOnly: false, oneBucket: false });
});

test("a tier that can't take trial credits says so and doesn't count them", () => {
  assert.deepEqual(shortfallFor(4, 1, 5, false),
    { required: 4, balance: 1, trial: 0, trialOnly: true, oneBucket: false });
});

test('no trial: the paid balance alone, as before', () => {
  assert.deepEqual(shortfallFor(4, 1, 0, true),
    { required: 4, balance: 1, trial: 0, trialOnly: false, oneBucket: false });
  assert.deepEqual(shortfallFor(8, null, 0, false),
    { required: 8, balance: 0, trial: 0, trialOnly: false, oneBucket: false });
});
