import test from 'node:test';
import assert from 'node:assert/strict';
import {
  builtAsNote, offerFrom, planSmallerOffered, sizeWarningFrom, sizeWarningFromTurn, sizeWarningShown, smallerPlanText, splitCredits,
  splitLabel, splitTurn, CUT_OFF_TURN_ADVICE, SMALLER_PLAN_PROMPT, convertWarningFrom, convertConfirmLabel,
} from '../src/lib/sizeWarning.ts';

const offer = { parts: { credits: 3, lines: 4150 }, core: { credits: 1 } };
const detail = {
  error: 'too_large_to_build',
  message: 'This asks for about 60 separate things — more than one Standard generation can write (about 45). '
    + 'It can be built in parts, file by file, for 3 credits, or as a core first version for 1 credit, with the '
    + 'rest added as changes. Advanced writes it in one generation. Nothing was charged.',
  units: 60, capacity: 45, bigger_tier: 'advanced', can_confirm: true, offer,
};

test('sizeWarningFrom: a too_large_to_build refusal becomes the warning, with its offer and the tier that fits', () => {
  assert.deepEqual(sizeWarningFrom(detail, '  A HUD with 60 gauges  ', 'standard'), {
    message: detail.message, biggerTier: 'advanced', offer, text: 'A HUD with 60 gauges', tier: 'standard',
    source: 'message',
  });
  assert.equal(sizeWarningFrom({ ...detail, bigger_tier: null }, 'x', 'pro').biggerTier, null);
});

test('sizeWarningFrom: a repeat of a cut-off build carries the same offer', () => {
  const repeat = {
    error: 'cut_off_before',
    message: 'A request this size was cut off 12 minutes ago on RPForge 2.0, so it is not run as one generation '
      + 'again. It can be built in parts, file by file, for 9 credits, or as a core first version for 8 credits, '
      + 'with the rest added as changes. Nothing was charged.',
    cut_off_tier: 'pro', bigger_tier: null, can_confirm: true,
    offer: { parts: { credits: 9, lines: 6550 }, core: { credits: 8 } },
  };
  const w = sizeWarningFrom(repeat, '', 'pro');
  assert.equal(w.message, repeat.message);
  assert.deepEqual(w.offer, repeat.offer);
  assert.equal(w.source, 'plan');
});

test('offerFrom: only what the server offers, with whole positive prices', () => {
  assert.deepEqual(offerFrom({ offer }), offer);
  // After a build in parts ran out of room: no parts again. An update: no core.
  assert.deepEqual(offerFrom({ offer: { parts: null, core: { credits: 1 } } }), { parts: null, core: { credits: 1 } });
  assert.deepEqual(offerFrom({ offer: { parts: { credits: 4 }, core: null } }),
    { parts: { credits: 4, lines: null }, core: null });
  // A server that says nothing, or nonsense, offers nothing.
  const none = { parts: null, core: null };
  for (const bad of [undefined, null, 'x', {}, { offer: 'x' }, { offer: { parts: { credits: 0 }, core: { credits: -1 } } },
    { offer: { parts: { credits: '3' }, core: { credits: 1.5 } } }]) {
    assert.deepEqual(offerFrom(bad), none);
  }
});

test('sizeWarningFrom: any other refusal is not a size warning', () => {
  assert.equal(sizeWarningFrom({ error: 'price_changed', message: 'x' }, 'x', 'standard'), null);
  assert.equal(sizeWarningFrom({ error: 'cut_off_before' }, 'x', 'standard'), null);
  assert.equal(sizeWarningFrom('Describe your script first', 'x', 'standard'), null);
  assert.equal(sizeWarningFrom(undefined, 'x', 'standard'), null);
});

test('sizeWarningFromTurn: a build turn cut off at its output budget, with the offer its event carries', () => {
  const cut = { type: 'error', category: 'truncated', offer, bigger_tier: null,
    message: 'AI generation failed: this script is too big to write in one go. No credit was charged.' };
  // The thread shows the server's message; above the composer, only the ways out.
  assert.deepEqual(sizeWarningFromTurn(cut, 'build', 'standard'), {
    message: CUT_OFF_TURN_ADVICE, biggerTier: null, offer, text: '', tier: 'standard', source: 'turn',
  });
  assert.match(CUT_OFF_TURN_ADVICE, /nothing was charged/);
  assert.equal(sizeWarningFromTurn({ ...cut, category: 'validation' }, 'build', 'standard'), null);
  assert.equal(sizeWarningFromTurn(cut, 'convert', 'standard'), null);
  assert.equal(sizeWarningFromTurn({ ...cut, type: 'done' }, 'build', 'standard'), null);
  assert.equal(sizeWarningFromTurn(null, 'build', 'standard'), null);
  // An event without an offer (an admin's, an older server's) still says what happened.
  assert.deepEqual(sizeWarningFromTurn({ type: 'error', category: 'truncated' }, 'build', 'pro').offer,
    { parts: null, core: null });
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

test("sizeWarningShown: a plan card's Generate and a cut-off turn keep theirs on the same tier, Plan on or off", () => {
  // No text: the server measured the idea the planner's plan was written from.
  const plan = sizeWarningFrom(detail, '', 'pro');
  assert.equal(plan.source, 'plan');
  const turn = sizeWarningFromTurn({ type: 'error', category: 'truncated', offer }, 'build', 'pro');
  for (const w of [plan, turn]) {
    const now = { text: '', tier: 'pro', mode: 'build', planOn: true };
    assert.equal(sizeWarningShown(w, now), true);
    assert.equal(sizeWarningShown(w, { ...now, planOn: false, text: 'something new' }), true);
    assert.equal(sizeWarningShown(w, { ...now, tier: 'advanced' }), false);   // the offer's prices are this tier's
    assert.equal(sizeWarningShown(w, { ...now, mode: 'fix' }), false);
  }
});

test('splitCredits, splitTurn, splitLabel: each way with the price the server named', () => {
  const w = sizeWarningFrom(detail, 'x', 'standard');
  assert.equal(splitCredits(w, 'parts'), 3);
  assert.equal(splitCredits(w, 'core'), 1);
  assert.equal(splitCredits(sizeWarningFrom({ ...detail, offer: { parts: null, core: null } }, 'x', 'standard'), 'parts'), null);
  assert.equal(splitCredits(null, 'core'), null);
  // The server reads the flag and refuses a price that is not the one it would charge.
  assert.deepEqual(splitTurn('parts', 3), { confirm_large: true, expected_credits: 3 });
  assert.deepEqual(splitTurn('core', 1), { core: true, expected_credits: 1 });
  assert.equal(splitLabel('parts', 3), 'Build in parts · 3 credits');
  assert.equal(splitLabel('core', 1), 'Core first version · 1 credit');
  assert.equal(splitLabel('core', 8), 'Core first version · 8 credits');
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

test('builtAsNote: a core first version and a build in parts say what is left for later', () => {
  assert.equal(builtAsNote({ core: true, left_out: 'the boss menu; the delivery missions.' }),
    'This is the core first version. Left for later: the boss menu; the delivery missions. '
    + 'Ask for them as changes, one at a time.');
  assert.equal(builtAsNote({ core: true }), 'This is the core first version. Add the rest as changes, one at a time.');
  assert.equal(builtAsNote({ parts: 7, left_out: 'the admin panel' }),
    'Built in 7 parts. Left for later: the admin panel. Ask for them as changes, one at a time.');
  // An ordinary build, and a build in parts that built everything, say nothing.
  assert.equal(builtAsNote({}), null);
  assert.equal(builtAsNote({ parts: 7, left_out: '' }), null);
  assert.equal(builtAsNote({ parts: 7 }), null);
  assert.equal(builtAsNote({ left_out: 'x' }), null);
});

test('planSmallerOffered: for a first build, never for an update', () => {
  const first = sizeWarningFrom({ error: 'too_large_to_build', message: 'm', offer: { parts: { credits: 3, lines: 3000 }, core: { credits: 1 } } }, 'x', 'standard');
  const afterParts = sizeWarningFrom({ error: 'cut_off_before', message: 'm', offer: { parts: null, core: { credits: 1 } } }, 'x', 'standard');
  // An update is offered no core first version: there is no first version to plan.
  const update = sizeWarningFrom({ error: 'too_large_to_build', message: 'm', offer: { parts: { credits: 3, lines: 3000 }, core: null } }, 'x', 'standard');
  assert.equal(planSmallerOffered(first), true);
  assert.equal(planSmallerOffered(afterParts), true);
  assert.equal(planSmallerOffered(update), false);
  assert.equal(planSmallerOffered(null), false);
});

// A conversion past the lines its tier's price covers (2026-12-06): the
// server quotes it before any hold, and the user confirms the price.
const quote = {
  error: 'too_large_to_convert', lines: 1300, credits: 6, in_parts: true,
  message: 'This resource has 1,300 lines of Lua and JavaScript, more than the 800 one conversion covers. '
    + 'Converting it costs 6 credits. Nothing has been charged yet.',
  offer: { parts: { credits: 6, lines: 1300 }, core: null }, bigger_tier: null, can_confirm: true,
};

test('convertWarningFrom: the quote becomes the warning, with its one way: confirm the price', () => {
  const w = convertWarningFrom(quote, 'advanced');
  assert.equal(w.source, 'convert');
  assert.equal(w.inParts, true);
  assert.equal(w.message, quote.message);
  assert.deepEqual(w.offer, { parts: { credits: 6, lines: 1300 }, core: null });
  assert.equal(splitCredits(w, 'parts'), 6);
  assert.equal(planSmallerOffered(w), false);   // the planner has nothing to do with a conversion
});

test('convertWarningFrom: anything else is not a quote', () => {
  assert.equal(convertWarningFrom(detail, 'advanced'), null);
  assert.equal(convertWarningFrom({ error: 'price_changed', message: 'x' }, 'advanced'), null);
  assert.equal(convertWarningFrom({ ...quote, offer: {} }, 'advanced'), null);
  assert.equal(convertWarningFrom(null, 'advanced'), null);
});

test('sizeWarningShown: a quote shows in Convert mode only, whatever the build tier', () => {
  const w = convertWarningFrom(quote, 'advanced');
  assert.equal(sizeWarningShown(w, { text: '', tier: 'standard', mode: 'convert', planOn: false }), true);
  assert.equal(sizeWarningShown(w, { text: 'note', tier: 'pro', mode: 'convert', planOn: true }), true);
  assert.equal(sizeWarningShown(w, { text: '', tier: 'standard', mode: 'build', planOn: false }), false);
  assert.equal(sizeWarningShown(w, { text: '', tier: 'standard', mode: 'fix', planOn: false }), false);
});

test('convertConfirmLabel: what the button does and what it costs', () => {
  assert.equal(convertConfirmLabel(6, true), 'Convert in parts · 6 credits');
  assert.equal(convertConfirmLabel(3, false), 'Convert · 3 credits');
  assert.equal(convertConfirmLabel(9, true, true), 'Convert in parts · up to 9 credits');
});
