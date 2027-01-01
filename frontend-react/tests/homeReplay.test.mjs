import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { COFFEE_SHOP } from '../src/lib/demos/coffeeShop.ts';
import {
  FLAGGING_STAGE, REPLAY_TIMING, findingSummary, finalFrame, fixedLines, flaggedLines, frameAt, planReplay,
} from '../src/lib/homeReplay.ts';

// The home page replays one real build (src/lib/demos/coffeeShop.ts, written by
// backend/tools/render_home_demo.py and held to the pipeline by
// backend/tests/test_home_demo.py). src/lib/homeReplay.ts decides what is on
// screen at each moment; the component only runs the clock. These walk the
// whole loop: the order is the product's own, the finding is on screen before
// the correction and never beside the delivered result, and the last frame —
// the one the prerendered page carries — is the complete build.

const plan = planReplay(COFFEE_SHOP);
const at = (t) => frameAt(COFFEE_SHOP, plan, t);
const read = (rel) => readFileSync(new URL(rel, import.meta.url), 'utf8');

test('the loop runs in the product\'s order', () => {
  const marks = [plan.typeStart, plan.typeEnd, plan.sentAt, plan.files[0].start, plan.files.at(-1).end,
    plan.checkStart, plan.caught.start, plan.caught.end, plan.stages[0].start, plan.stages.at(-1).end, plan.doneAt, plan.total];
  for (let i = 1; i < marks.length; i++) assert.ok(marks[i] >= marks[i - 1], `mark ${i} is before mark ${i - 1}`);
  assert.equal(plan.files.length, COFFEE_SHOP.files.length);
  assert.equal(plan.stages.length, COFFEE_SHOP.checks.stages.length);
  assert.equal(plan.total - plan.doneAt, REPLAY_TIMING.holdMs);
});

test('it opens on an empty composer and types the description', () => {
  const first = at(0);
  assert.deepEqual([first.phase, first.step, first.typed, first.sent, first.filesListed], ['typing', 0, 0, false, 0]);
  assert.ok(first.stages.every((s) => s === 'waiting'));
  let typed = 0;
  for (let t = 0; t < plan.sentAt; t += 40) {
    const f = at(t);
    assert.ok(f.typed >= typed, 'typing never goes backwards');
    typed = f.typed;
  }
  assert.equal(at(plan.typeEnd).typed, COFFEE_SHOP.description.length);
  const sent = at(plan.sentAt);
  assert.deepEqual([sent.sent, sent.typed, sent.phase, sent.step], [true, 0, 'writing', 1]);
});

test('the files are written one after another, each to its last line', () => {
  plan.files.forEach((span, i) => {
    const mid = at((span.start + span.end) / 2);
    assert.equal(mid.writing.index, i);
    assert.equal(mid.filesListed, i + 1);
    assert.equal(mid.filesDone, i);
    assert.ok(mid.writing.lines >= 1 && mid.writing.lines <= span.lines);
    assert.equal(at(span.end - 1).writing.lines, span.lines);
  });
  const written = at(plan.files.at(-1).end);
  assert.equal(written.filesDone, COFFEE_SHOP.files.length);
  assert.equal(written.writing, null);
  assert.equal(written.phase, 'writing', 'still the writing phase until the checks start');
});

test('the first draft is flagged, shown, and sent back once before any stage passes', () => {
  assert.equal(COFFEE_SHOP.checks.retried, true);
  const running = at(plan.checkStart + 10);
  assert.equal(running.phase, 'checking');
  assert.equal(running.stages[FLAGGING_STAGE], 'running');
  assert.equal(running.caught, false);

  const shown = at((plan.caught.start + plan.caught.end) / 2);
  assert.equal(shown.caught, true);
  assert.equal(shown.retried, false);
  assert.equal(shown.stages[FLAGGING_STAGE], 'flagged');
  assert.ok(shown.stages.every((s, i) => i === FLAGGING_STAGE || s === 'waiting'), 'no other stage ran on the first draft');
  assert.ok(plan.caught.end - plan.caught.start >= 4000, 'long enough to read the finding');

  const sentBack = at(plan.caught.end + 10);
  assert.deepEqual([sentBack.caught, sentBack.retried], [false, true]);
  assert.ok(sentBack.stages.every((s) => s === 'waiting'), 'every stage starts over on the corrected draft');
});

test('the corrected draft passes stage by stage and is delivered', () => {
  plan.stages.forEach((span, i) => {
    const f = at(span.start + 10);
    assert.equal(f.stages[i], 'running');
    f.stages.slice(0, i).forEach((s, j) => assert.equal(s, COFFEE_SHOP.checks.stages[j].status));
    f.stages.slice(i + 1).forEach((s) => assert.equal(s, 'waiting'));
  });
  const done = at(plan.doneAt);
  assert.deepEqual([done.phase, done.step, done.progress, done.caught, done.retried], ['done', 3, 1, false, true]);
  assert.deepEqual(done.stages, COFFEE_SHOP.checks.stages.map((s) => s.status));
  assert.deepEqual(finalFrame(COFFEE_SHOP, plan), done);
  assert.deepEqual(at(plan.total), done, 'the result rests unchanged until the loop restarts');
  assert.deepEqual(at(plan.total + 5000), done, 'a time past the loop is the result');
});

test('the finding is never on screen beside the delivered result, and progress only grows', () => {
  let progress = 0;
  for (let t = 0; t <= plan.total; t += 25) {
    const f = at(t);
    assert.ok(!(f.caught && f.phase === 'done'));
    assert.ok(f.filesDone <= f.filesListed);
    assert.ok(f.progress >= progress, `progress went back at ${t}`);
    progress = f.progress;
  }
  assert.equal(progress, 1);
});

test('a build that needed no correction shows no finding', () => {
  const clean = { ...COFFEE_SHOP, checks: { ...COFFEE_SHOP.checks, retried: false } };
  const p = planReplay(clean);
  assert.equal(p.caught, null);
  assert.ok(p.doneAt < plan.doneAt);
  for (let t = 0; t <= p.total; t += 50) {
    const f = frameAt(clean, p, t);
    assert.equal(f.caught, false);
    assert.equal(f.retried, false);
    assert.ok(!f.stages.includes('flagged'));
  }
});

test('the finding shown is the validator\'s own sentence, shortened', () => {
  const full = COFFEE_SHOP.firstDraft.finding;
  const shown = findingSummary(full);
  assert.equal(shown, 'The NUI stylesheet has no @keyframes and no transition properties.');
  assert.ok(full.startsWith(shown.replace(/\.$/, '')));
  assert.equal(findingSummary('client.lua line 3 is broken'), 'client.lua line 3 is broken.');
});

test('the marked lines are the ones the finding names, and the ones the correction wrote', () => {
  const { before, after } = COFFEE_SHOP.firstDraft;
  // This finding is about the whole file, so no line of the first draft is marked.
  assert.deepEqual(flaggedLines(COFFEE_SHOP), []);
  const named = { ...COFFEE_SHOP, firstDraft: { ...COFFEE_SHOP.firstDraft,
    finding: `style.css line ${before.from + 2} repeats line ${before.from}, see line 999` } };
  assert.deepEqual(flaggedLines(named), [before.from, before.from + 2]);
  const fixed = fixedLines(COFFEE_SHOP);
  assert.ok(fixed.length >= 3);
  for (const n of fixed) {
    const line = after.lines[n - after.from];
    assert.ok(line.trim() !== '' && !before.lines.includes(line), `line ${n} was already in the first draft`);
  }
  assert.ok(fixed.some((n) => /animation: panelIn/.test(after.lines[n - after.from])));
  assert.ok(fixed.some((n) => /@keyframes panelOut/.test(after.lines[n - after.from])));
});

test('the excerpts are shown in the language of their own file, and the result opens on the server file', () => {
  const file = COFFEE_SHOP.files.find((f) => f.name === COFFEE_SHOP.firstDraft.file);
  assert.equal(file.language, 'css');
  for (const rel of ['../src/components/home/Checks.tsx', '../src/components/home/BuildReplay.tsx'])
    assert.doesNotMatch(read(rel), /language(="lua"|: 'lua')/, `${rel} calls the excerpt Lua`);
  assert.ok(COFFEE_SHOP.files.some((f) => f.name === 'server.lua'));
  assert.match(read('../src/components/home/BuildReplay.tsx'), /f\.name === 'server\.lua'/);
});

test('the demo is the recorded Standard run, and its files are in the raw output', () => {
  assert.equal(COFFEE_SHOP.tier, 'standard');
  assert.equal(COFFEE_SHOP.framework, 'ESX');
  assert.match(COFFEE_SHOP.source.final, /rpforge-standard\.final\.txt$/);
  const raw = read(`../../${COFFEE_SHOP.source.final}`);
  for (const f of COFFEE_SHOP.files) assert.ok(raw.includes(f.content), `${f.name} is not in ${COFFEE_SHOP.source.final}`);
  const first = read(`../../${COFFEE_SHOP.source.first}`);
  assert.ok(first.includes(COFFEE_SHOP.firstDraft.before.lines.join('\n')));
  assert.ok(raw.includes(COFFEE_SHOP.firstDraft.after.lines.join('\n')));
});
