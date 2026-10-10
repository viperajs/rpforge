import test from 'node:test';
import assert from 'node:assert/strict';
import { fixInputs, opensControls } from '../src/lib/composer.ts';

// The composer's room per mode (src/lib/composer.ts). Below md its controls
// fold behind the summary row so the thread keeps the screen. Until 2026-10-10
// Fix opened them on every entry, and with an empty four-row error box and the
// introduction back under every delivered fix the composer took 522-545 px of
// a 375x812 phone: the fix itself could be read through a 128-151 px strip.

const FIX = { attached: false, pasting: false, errorText: '', threadHasFix: false };

test("only Convert opens its controls on entry: its From has no default, Fix's model has one", () => {
  assert.equal(opensControls('convert'), true);
  assert.equal(opensControls('fix'), false);
  assert.equal(opensControls('build'), false);
});

test('the console-error box is two rows until a resource or an error is in', () => {
  assert.equal(fixInputs(FIX).errorRows, 2);
  assert.equal(fixInputs({ ...FIX, threadHasFix: true }).errorRows, 2);
  assert.equal(fixInputs({ ...FIX, attached: true }).errorRows, 4);
  assert.equal(fixInputs({ ...FIX, pasting: true }).errorRows, 4);
  assert.equal(fixInputs({ ...FIX, errorText: 'SCRIPT ERROR: @shop/server.lua:9' }).errorRows, 4);
});

test("the introduction shows until the thread has a fix, and never once a resource is in", () => {
  assert.equal(fixInputs(FIX).intro, true);
  assert.equal(fixInputs({ ...FIX, threadHasFix: true }).intro, false);
  assert.equal(fixInputs({ ...FIX, attached: true }).intro, false);
  assert.equal(fixInputs({ ...FIX, pasting: true }).intro, false);
  // Typing the error first still leaves room for what Fix sends and its limits.
  assert.equal(fixInputs({ ...FIX, errorText: 'SCRIPT ERROR' }).intro, true);
});
