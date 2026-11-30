import test from 'node:test';
import assert from 'node:assert/strict';
import { controlsOnEntry, controlsSummary, fixInputs } from '../src/lib/composer.ts';

// The composer's room per mode (src/lib/composer.ts). Below md its controls
// fold behind the summary row so the thread keeps the screen. Until 2026-10-10
// Fix opened them on every entry, and with an empty four-row error box and the
// introduction back under every delivered fix the composer took 522-545 px of
// a 375x812 phone: the fix itself could be read through a 128-151 px strip.

const FIX = { attached: false, pasting: false, errorText: '', threadHasFix: false };

test("only Convert opens its controls on entry: its From has no default, Fix's model has one", () => {
  assert.equal(controlsOnEntry('convert'), true);
  assert.equal(controlsOnEntry('fix'), null);
  assert.equal(controlsOnEntry('build'), null);
});

test('a Convert the balance can\'t pay keeps its controls folded on entry', () => {
  // At 0 credits the out-of-credits note sits above the composer: with
  // Convert's controls open too, a 667 px phone had no thread left and the
  // composer ran off the screen. Its From is useless until credits are in.
  assert.equal(controlsOnEntry('convert', true), false);    // folds them, also once the balance loads
  assert.equal(controlsOnEntry('convert', false), true);
  assert.equal(controlsOnEntry('fix', true), null);
  assert.equal(controlsOnEntry('build', true), null);       // Generate's tier picker stays where the user left it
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

// The phone's summary button sits beside the send button (the price), under
// the framework chips and the mode toggle: it says what is folded and nothing
// already on screen, so it fits a 360 px phone uncut.
const SUMMARY = { mode: 'build', from: null, framework: 'QBCore', tierLabel: 'Standard', planOn: false };

test('the folded controls\' summary: the model and the Plan switch in Generate', () => {
  assert.equal(controlsSummary(SUMMARY), 'Standard · Plan off');
  assert.equal(controlsSummary({ ...SUMMARY, tierLabel: 'RPForge 2.0', planOn: true }), 'RPForge 2.0 · Plan on');
});

test('the summary in Convert is From → To, with the pick still to make said', () => {
  assert.equal(controlsSummary({ ...SUMMARY, mode: 'convert' }), 'From ? → QBCore');
  assert.equal(controlsSummary({ ...SUMMARY, mode: 'convert', from: 'ESX', framework: 'Qbox' }), 'ESX → Qbox');
});

test('the summary in Fix is the model alone', () => {
  assert.equal(controlsSummary({ ...SUMMARY, mode: 'fix', planOn: true }), 'Standard');
});

test('the summary never repeats the price, the mode or (outside Convert) the framework', () => {
  for (const mode of ['build', 'fix']) {
    const text = controlsSummary({ ...SUMMARY, mode });
    assert.doesNotMatch(text, /credit/i);
    assert.doesNotMatch(text, /QBCore|Fix|Generate/);
    assert.ok(text.length <= 24, text);                      // what a 360 px phone has room for
  }
  assert.doesNotMatch(controlsSummary({ ...SUMMARY, mode: 'convert' }), /credit/i);
});
