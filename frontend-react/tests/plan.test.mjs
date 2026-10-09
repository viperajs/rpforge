import test from 'node:test';
import assert from 'node:assert/strict';
import { joinPlan, splitPlan } from '../src/lib/plan.ts';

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
