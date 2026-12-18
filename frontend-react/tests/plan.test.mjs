import test from 'node:test';
import assert from 'node:assert/strict';
import {
  MAX_PLAN_CHARS, activePlanId, joinPlan, planCardEditing, planControls, planEditOverBy, planEditTooLong, planFrameworkConflict,
  planStatusRecheckMs, planTurn, splitPlan, statedFramework,
} from '../src/lib/plan.ts';

// The Plan step (src/lib/plan.ts): the lines a plan carries for the build,
// not for the user, are hidden and sent back unchanged.

const TAIL = "Output every file with a === filename.ext === delimiter line above it.\n"
  + "fxmanifest.lua must declare game 'gta5' (never 'gtav').\nNo markdown code fences anywhere in the output.";
const BODY = 'Framework: QBCore. A corner shop with a cart and a pay button.\n- Items: water, bread';

test('a plain plan splits into its body and the format tail', () => {
  const plan = `${BODY}\n\n${TAIL}`;
  assert.deepEqual(splitPlan(plan), { head: '', body: BODY, tail: TAIL });
  assert.equal(joinPlan(BODY, TAIL), plan);
  assert.deepEqual(splitPlan(BODY), { head: '', body: BODY, tail: '' });
});

// A plan made from a screenshot opens with the type the planner picked
// (backend prompt_builder_spec.with_type_line); the next revision reads it back.
test('the type line is hidden and kept through an edit', () => {
  const plan = `Resource type: ECONOMIC\n${BODY}\n\n${TAIL}`;
  const { head, body, tail } = splitPlan(plan);
  assert.equal(head, 'Resource type: ECONOMIC');
  assert.equal(body, BODY);
  assert.equal(tail, TAIL);
  assert.equal(joinPlan(body, tail, head), plan);
  assert.equal(joinPlan('Framework: QBCore. A shop.', tail, head),
    `Resource type: ECONOMIC\nFramework: QBCore. A shop.\n\n${TAIL}`);
});

// The planner sometimes runs its framework line onto the type line: only the
// type is hidden, the plan's main paragraph stays in the card and the edit.
test('a framework line run onto the type line stays in the body', () => {
  const first = 'Framework: QBCore. Build a weed selling script with 3 dealers.';
  for (const [line, type] of [
    [`Resource type: ECONOMIC \u2014 ${first}`, 'Resource type: ECONOMIC'],
    [`**Resource type:** economic. ${first}`, '**Resource type:** economic'],
  ]) {
    const plan = `${line}\n- Price: $50\n\n${TAIL}`;
    const { head, body, tail } = splitPlan(plan);
    assert.equal(head, type);
    assert.equal(body, `${first}\n- Price: $50`);
    assert.equal(tail, TAIL);
    assert.equal(joinPlan(body, tail, head), `${type}\n${first}\n- Price: $50\n\n${TAIL}`);
  }
  // What explains the type stays hidden with it.
  assert.equal(splitPlan('Resource type: ECONOMIC (the screenshot has a cart)\nFramework: QBCore. A shop.').body,
    'Framework: QBCore. A shop.');
});

test('the planner\'s own spelling is hidden while it streams', () => {
  assert.equal(splitPlan('**Resource type:** economic\nFramework: QBCore.').body, 'Framework: QBCore.');
  assert.equal(splitPlan('Resource type: DISPLAY-ONLY').body, '');
  // Only a first line: the words inside a plan stay.
  const inside = 'Framework: QBCore.\nResource type: ECONOMIC';
  assert.deepEqual(splitPlan(inside), { head: '', body: inside, tail: '' });
});

// The planner is told to end with the three format lines verbatim, but it
// sometimes dresses them up; the backend then sees them as present
// (ensure_output_format) and the card showed them as part of the plan.
test('the format tail is hidden in backticks, bold or a list too', () => {
  const variants = [
    // A numbered list left its "1." in the body, and an edit changed the plan.
    "1. Output every file with a === filename.ext === delimiter line above it.\n"
      + "2. fxmanifest.lua must declare game 'gta5' (never 'gtav').\n3. No markdown code fences anywhere in the output.",
    "1) **Output every file with a `=== filename.ext ===` delimiter line above it.**\n"
      + "2) fxmanifest.lua must declare game 'gta5' (never 'gtav').\n3) No markdown code fences anywhere in the output.",
    "Output every file with a `=== filename.ext ===` delimiter line above it.\n"
      + "`fxmanifest.lua` must declare `game 'gta5'` (never `'gtav'`).\nNo markdown code fences anywhere in the output.",
    "**Output every file with a === filename.ext === delimiter line above it.**\n"
      + "**fxmanifest.lua must declare game 'gta5' (never 'gtav').**\n**No markdown code fences anywhere in the output.**",
    "- Output every file with a **=== filename.ext ===** delimiter line above it.\n"
      + "- fxmanifest.lua must declare game 'gta5' (never 'gtav').\n- No markdown code fences anywhere in the output.",
  ];
  for (const tail of variants) {
    const plan = `${BODY}\n\n${tail}`;
    assert.deepEqual(splitPlan(plan), { head: '', body: BODY, tail }, tail);
    assert.equal(joinPlan(BODY, tail), plan);
  }
  // Words about the delimiter inside the plan are not the tail.
  const inside = `${BODY}\n- Each file starts with its === filename.ext === line`;
  assert.deepEqual(splitPlan(inside), { head: '', body: inside, tail: '' });
});

// The server lets a plan's own "Framework:" line (one of its first three
// non-empty lines) decide what it is built for (script_preprocess
// ._stated_framework). The card used the stored plan's verdict alone, so an
// edit that fixed the line still left Generate disabled.
test('the framework a plan states on its head line', () => {
  assert.equal(statedFramework('Resource type: ECONOMIC\nFramework: ESX. A pawn shop.'), 'ESX');
  assert.equal(statedFramework('**Framework:** ESX Legacy (not QBCore).\nA shop.'), 'ESX');
  assert.equal(statedFramework('\n\nFramework: Qbox (qbx_core). A shop.'), 'Qbox');
  assert.equal(statedFramework('- framework: qbx_core'), 'Qbox');
  assert.equal(statedFramework('Framework: qb-core'), 'QBCore');
  assert.equal(statedFramework('Framework: none. A /me command.'), 'Standalone');
  assert.equal(statedFramework('# Pawn Shop\nResource type: ECONOMIC\nGoal: buy and sell.\nFramework: ESX.'), null);
  assert.equal(statedFramework('A shop for ESX with qb-target.'), null);
  assert.equal(statedFramework('Framework: something else'), null);
});

test('an edited plan with the right framework line can be built', () => {
  const plan = '# Pawn Shop\nResource type: ECONOMIC\nGoal: buy and sell.\nFramework: ESX.\n- The counter uses qb-target';
  // The server read this plan as QBCore (its Framework line is the fourth).
  assert.equal(planFrameworkConflict('QBCore', 'ESX'), 'QBCore');
  assert.equal(planFrameworkConflict('QBCore', 'ESX', `Framework: ESX.\n${plan}`), null);
  assert.equal(planFrameworkConflict('QBCore', 'ESX', plan), 'QBCore');           // still no head line
  assert.equal(planFrameworkConflict('ESX', 'ESX', 'Framework: Qbox. A shop.'), 'Qbox');
  assert.equal(planFrameworkConflict(null, 'ESX', 'Framework: QBCore. A shop.'), 'QBCore');
  assert.equal(planFrameworkConflict(null, 'ESX'), null);
  assert.equal(planFrameworkConflict('ESX', 'ESX'), null);
});

// A plan card keeps its state when the thread is re-read (the plan keeps its
// id), so a card left in Edit when it was built from, or when a newer plan
// came, stayed a textarea with no Generate or Cancel, and typing went nowhere.
test('only the plan Generate builds is an editor', () => {
  assert.equal(planCardEditing(true, true), true);
  assert.equal(planCardEditing(false, true), false);
  assert.equal(planCardEditing(true, false), false);    // built from, or superseded
  assert.equal(planCardEditing(false, false), false);
});

// A change typed below while the plan is being edited revises the edit: the
// plan turn carries it (the server records it before the change). It used to
// send the change alone, so the stored plan was revised and the edit dropped.
test('a change typed while editing the plan carries the edit', () => {
  const edited = joinPlan(`${BODY}\n- A drying rack station`, TAIL);
  assert.deepEqual(planTurn('make the alert chance configurable', edited),
    { action: 'plan', text: 'make the alert chance configurable', plan: edited });
  assert.deepEqual(planTurn('make the alert chance configurable'),
    { action: 'plan', text: 'make the alert chance configurable' });   // nothing edited
});

test('the plan Generate builds is the newest one nothing was built from', () => {
  const msg = (id, role, kind) => ({ id, role, kind });
  const plan = [msg(1, 'user', 'text'), msg(2, 'assistant', 'plan')];
  assert.equal(activePlanId(plan), 2);
  assert.equal(activePlanId([...plan, msg(3, 'user', 'text'), msg(4, 'assistant', 'plan')]), 4);
  assert.equal(activePlanId([...plan, msg(3, 'assistant', 'error')]), 2);          // a failed build
  assert.equal(activePlanId([...plan, msg(3, 'user', 'plan'), msg(4, 'assistant', 'pending')]), null);
  assert.equal(activePlanId([...plan, msg(3, 'user', 'plan'), msg(4, 'assistant', 'build')]), null);
  assert.equal(activePlanId([msg(1, 'user', 'plan'), msg(2, 'assistant', 'build')]), null);
  assert.equal(activePlanId([]), null);
});

// With Plan on and a tier the balance can't pay, the plan card's Generate and
// Edit were both disabled and the page hid its short-balance note, the one
// with the "Use <tier>" switch: two grey buttons and no word why.
test('a balance short of the tier locks Generate only, and the note says why', () => {
  const state = { busy: false, running: false, priced: true, short: true, mode: 'build', planOn: true, planWaiting: true };
  assert.deepEqual(planControls(state), { canGenerate: false, canEdit: true, shortNote: true });
  assert.deepEqual(planControls({ ...state, planOn: false }), { canGenerate: false, canEdit: true, shortNote: true });
  // Planning in a thread with no plan waiting is free: no note.
  assert.equal(planControls({ ...state, planWaiting: false }).shortNote, false);
  assert.equal(planControls({ ...state, planOn: false, planWaiting: false }).shortNote, true);  // the next message builds
  // Convert and Fix price their own tiers; the note is about the build's.
  assert.equal(planControls({ ...state, mode: 'fix' }).shortNote, false);
  assert.deepEqual(planControls({ ...state, short: false }), { canGenerate: true, canEdit: true, shortNote: false });
  // Mid-stream, or with a build still running, neither button works.
  for (const busy of [{ busy: true }, { running: true }]) {
    const c = planControls({ ...state, short: false, ...busy });
    assert.equal(c.canGenerate, false);
    assert.equal(c.canEdit, false);
  }
  // Prices not loaded yet: Generate waits for them, editing doesn't.
  assert.deepEqual(planControls({ ...state, short: false, priced: false }), { canGenerate: false, canEdit: true, shortNote: false });
});

// With no free plan left the composer can't send a plan, and a plan turn was
// the only thing that read GET /chat/plan-status again: the Plan switch stayed
// at "0 left" after the rolling hour freed one, until a reload.
test('with no free plan left the page asks again once one is free', () => {
  const full = { hourly_limit: 3, used_this_hour: 3, daily_limit: 20, used_today: 3, left: 0 };
  assert.equal(planStatusRecheckMs({ ...full, next_free_in: 600 }), 600_000);
  assert.equal(planStatusRecheckMs({ ...full, next_free_in: 0 }), 1000);       // never a busy loop
  // A plan is left, or a cap of 0 never frees one: nothing to wait for.
  assert.equal(planStatusRecheckMs({ ...full, used_this_hour: 1, left: 2, next_free_in: null }), null);
  assert.equal(planStatusRecheckMs({ ...full, next_free_in: null }), null);
  assert.equal(planStatusRecheckMs(null), null);
});

// An edit goes back whole — the hidden type line and format tail too — and the
// server takes at most MAX_PLAN_CHARS of it (backend main.MAX_PLAN_CHARS;
// test_chat checks the two agree). A revision can be longer. The card's
// textarea stopped all typing at 15000 without a word, and an edit over the
// cap came back as a 422 that echoed the whole plan as the turn's error.
test('an edit over the server\'s cap is caught before it is sent', () => {
  assert.equal(MAX_PLAN_CHARS, 16000);
  assert.equal(planEditOverBy(undefined), 0);                  // unchanged: the stored plan is built
  const head = 'Resource type: ECONOMIC';
  const body = `${BODY}\n${'- a drying rack per station\n'.repeat(545)}`;
  assert.ok(body.length > 15000);
  assert.equal(planEditOverBy(joinPlan(body, TAIL, head)), 0);
  const longer = joinPlan(`${body}${'- a second press\n'.repeat(40)}`, TAIL, head);
  assert.equal(planEditOverBy(longer), longer.length - MAX_PLAN_CHARS);
  assert.ok(planEditOverBy(longer) > 0);
  assert.equal(planEditOverBy('x'.repeat(16000)), 0);
  assert.equal(planEditOverBy('x'.repeat(16001)), 1);
  assert.equal(planEditOverBy(`\n ${'x'.repeat(16000)} \n`), 0);    // the server strips it first
  // Counted as the server counts, in code points: an emoji is one there.
  assert.equal(planEditOverBy('\u{1F33F}'.repeat(16000)), 0);
});

test('planEditTooLong: a plan turn never carries an edit over the cap (twice over is a strike on the server)', () => {
  assert.equal(planEditTooLong(undefined, 16000), null);
  assert.equal(planEditTooLong('x'.repeat(16000), 16000), null);
  assert.equal(planEditTooLong(`  ${'x'.repeat(16000)}\n`, 16000), null);  // counted trimmed, as the server does
  const why = planEditTooLong('x'.repeat(33000), 16000);
  assert.match(why, /33,000 characters/);
  assert.match(why, /16,000/);
  assert.equal(planEditTooLong('x'.repeat(5000), 4000) === null, false);   // the cap in force, not the default
});

// Design variety (2026-12-11): a UI plan's Look & feel block has five lines
// (Variant: added); plans written before have four. Both stay in the body,
// byte for byte, through a split and a join, and neither is a framework line.
const LOOK5 = 'Framework: QBCore. A 24/7 shop.\n- Items: water, bread\n\nLook & feel:\n- Base: MENU PANEL\n'
  + '- Style: FROST, CYAN accent — cool glass layers (CLEAN MINIMAL, PAPER also available)\n'
  + '- Variant: CATALOG — category list beside big cards (CARD GRID also available)\n'
  + '- Layout: opens centred.\n- Custom: none';
const LOOK4 = LOOK5.replace(/\n- Variant:[^\n]*/, '');

test('a Look & feel block of five lines or four stays in the body as written', () => {
  for (const body of [LOOK5, LOOK4]) {
    const plan = `Resource type: ECONOMIC\n${body}\n\n${TAIL}`;
    const { head, body: shown, tail } = splitPlan(plan);
    assert.equal(head, 'Resource type: ECONOMIC');
    assert.equal(shown, body);
    assert.equal(tail, TAIL);
    assert.equal(joinPlan(shown, tail, head), plan);
    assert.equal(statedFramework(plan), 'QBCore');
  }
  assert.ok(LOOK5.includes('- Variant:') && !LOOK4.includes('- Variant:'));
});
