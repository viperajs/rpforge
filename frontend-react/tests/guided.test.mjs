import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  FREE_CREDIT_LINE, MAX_ANSWER_CHARS, UI_LINES, answerOf, answersShown, answersToSend, canSubmit, freeCreditLine,
  initialPicks, mergedText, openQuestionsId, pickedFramework, planLocked, withFirstBuild,
} from '../src/lib/guided.ts';

// The guided first build (src/lib/guided.ts, backend/first_build.py): the
// questions a vague first idea gets before its plan, and the first build
// that starts from a plan.

const BACKEND = readFileSync(new URL('../../backend/first_build.py', import.meta.url), 'utf8');

const Q = {
  idea: 'Nay-dobriyat /tur tournament menu pvp',
  language: 'Bulgarian (Latin letters)',
  intro: 'Nyakolko barzi vaprosa.',
  submit: 'Napravi plana',
  skip: 'Planiray bez otgovori',
  free_text: 'Ili napishi svoy otgovor',
  fallback: false,
  questions: [
    { id: 'framework', label: 'Kakav framework?', free_text: false, answer: 'ESX',
      options: ['QBCore', 'ESX', 'Qbox', 'Standalone'].map((f) => ({ value: f, label: f })) },
    { id: 'does', label: 'Kakvo pravi?', free_text: true, answer: null,
      options: [{ value: '/tur otvarya menyu za 1v1 turnir', label: '/tur otvarya menyu za 1v1 turnir' }] },
    { id: 'ui', label: 'Kakav interfeys?', free_text: true, answer: null,
      options: [{ value: 'none', label: 'Bez interfeys' }, { value: 'nui', label: 'NUI menyu' },
        { value: 'ox_lib', label: 'ox_lib' }, { value: 'qb-menu', label: 'qb-menu' }] },
    { id: 'topic', label: '1v1 ili otbori?', free_text: true, answer: null,
      options: [{ value: '1v1', label: '1v1' }, { value: 'Otbori 2v2', label: 'Otbori 2v2' }] },
  ],
};

test('the card starts from the prefills', () => {
  const s = initialPicks(Q);
  assert.deepEqual(s, { picked: { framework: 'ESX' }, typed: {} });
  assert.equal(pickedFramework(s), 'ESX');
  assert.equal(canSubmit(Q, s), false);        // what it does is still open
});

test("the user's own words win over a pick", () => {
  const s = { picked: { framework: 'Qbox', does: '/tur otvarya menyu za 1v1 turnir', ui: 'nui' },
    typed: { does: '  2v2 turnir s nagradi  ', ui: '' } };
  assert.equal(answerOf(s, 'does'), '2v2 turnir s nagradi');
  assert.equal(answerOf(s, 'ui'), 'nui');
  assert.equal(canSubmit(Q, s), true);
  assert.deepEqual(answersToSend(Q, s), { framework: 'Qbox', does: '2v2 turnir s nagradi', ui: 'nui' });
});

test('an answer is cut to what the server takes', () => {
  const s = { picked: {}, typed: { does: 'x'.repeat(MAX_ANSWER_CHARS + 50) } };
  assert.equal(answersToSend(Q, s).does.length, MAX_ANSWER_CHARS);
  assert.match(BACKEND, new RegExp(`MAX_ANSWER_CHARS = ${MAX_ANSWER_CHARS}\\b`));
});

test('the merged text is the server\'s', () => {
  const text = mergedText(Q, { framework: 'ESX', does: 'Players join a 1v1 bracket', ui: 'ox_lib', topic: '1v1' });
  assert.equal(text, `${Q.idea}\n\nFramework: ESX\nWhat it does: Players join a 1v1 bracket\n`
    + `UI: ${UI_LINES.ox_lib}\n1v1 ili otbori? 1v1`);
  for (const line of Object.values(UI_LINES)) assert.ok(BACKEND.includes(`"${line}"`), line);
});

test('the bubble after the questions shows what was added', () => {
  assert.equal(answersShown(Q, `${Q.idea}\n\nFramework: ESX\nWhat it does: x`), 'Framework: ESX\nWhat it does: x');
  assert.equal(answersShown(Q, `${Q.idea}\n\nMore detail: 1v1 in the arena`), '1v1 in the arena');
  assert.equal(answersShown(Q, Q.idea), null);                 // Plan anyway
  assert.equal(answersShown(Q, 'something else'), 'something else');
});

test('the open questions are the last ones nobody answered', () => {
  const asked = { id: 2, role: 'assistant', kind: 'questions', questions: Q };
  assert.equal(openQuestionsId([{ id: 1, role: 'user', kind: 'text' }, asked]), 2);
  assert.equal(openQuestionsId([asked, { id: 3, role: 'assistant', kind: 'error' }]), 2);
  assert.equal(openQuestionsId([asked, { id: 3, role: 'user', kind: 'text' }]), null);
  assert.equal(openQuestionsId([{ id: 1, role: 'user', kind: 'text' }]), null);
});

test('a first build keeps the Plan switch on while a free plan is left', () => {
  assert.equal(planLocked({ first_build: true, left: 3 }, 'build'), true);
  assert.equal(planLocked({ first_build: true, left: 0 }, 'build'), false);
  assert.equal(planLocked({ first_build: true, left: 3 }, 'convert'), false);
  assert.equal(planLocked({ first_build: false, left: 3 }, 'build'), false);
  assert.equal(planLocked(null, 'build'), false);
});

test('the plan card names the free credit only when a first build uses it', () => {
  assert.equal(FREE_CREDIT_LINE, 'This build uses your free credit. Edit the plan if anything is missing.');
  assert.equal(freeCreditLine({ first_build: true, free_credit: true, left: 3 }), FREE_CREDIT_LINE);
  assert.equal(freeCreditLine({ first_build: true, free_credit: false, left: 3 }), null);
  assert.equal(freeCreditLine({ first_build: false, free_credit: true, left: 3 }), null);
});

test('the free first build may run on Pro for the same credit', () => {
  const status = { first_build: true, free_credit: true, first_pro_credits: 1, left: 3 };
  const tiers = { standard: { label: 'Standard', credits: 1 }, plus: { label: 'Pro', credits: 2 }, pro: { label: 'RPForge 2.0', credits: 8 } };
  const mine = withFirstBuild(tiers, status);
  assert.deepEqual(mine.plus, { label: 'Pro', credits: 2, first_build_credits: 1 });
  assert.deepEqual([mine.standard, mine.pro], [tiers.standard, tiers.pro], 'only Pro');
  assert.equal(tiers.plus.first_build_credits, undefined, 'the catalog itself is left alone');
  // No offer, nothing changes: used, a buyer, an older server, not signed in, prices not loaded.
  for (const s of [{ ...status, first_pro_credits: null }, { first_build: true, free_credit: true, left: 3 },
    { ...status, first_pro_credits: 0 }, null]) assert.equal(withFirstBuild(tiers, s), tiers);
  assert.equal(withFirstBuild(null, status), null);

  assert.equal(freeCreditLine(status), `${FREE_CREDIT_LINE} It can also run on Pro for the same credit.`);
  assert.equal(freeCreditLine(status, 'plus'), FREE_CREDIT_LINE, 'Pro is already picked');
  assert.equal(freeCreditLine({ ...status, free_credit: false }), null);
});
