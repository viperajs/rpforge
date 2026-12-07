import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  parseQuote, parseParts, quoteLine, quoteTurn, partLabel, partLine, quoteNoticeFrom, quoteNoticeShown, quoteNoticeText,
  quoteConfirmLabel, quoteAnswer, quotedPrice, NO_QUOTE, QUOTE_DEBOUNCE_MS, QUOTE_LOADING_INLINE, countLine,
} from '../src/lib/quote.ts';

// What the server sends (backend size_quote.Quote.public()).
const wire = { flow: 'convert', tier: 'advanced', files: 142, lines: 2380, credits: 12, min_credits: 4,
  needs_confirm: true, exact: true };
const small = { ...wire, files: 3, lines: 120, credits: 4, needs_confirm: false };

test('parseQuote: the server’s quote, in credits', () => {
  assert.deepEqual(parseQuote(wire), { flow: 'convert', tier: 'advanced', files: 142, lines: 2380, credits: 12,
    minCredits: 4, needsConfirm: true, exact: true });
  assert.equal(parseQuote(small).needsConfirm, false);
  assert.equal(parseQuote({ ...wire, exact: false }).exact, false);
});

test('parseQuote: anything else is no quote — a page never shows a price it could not read', () => {
  for (const bad of [null, undefined, 'x', {}, { ...wire, flow: 'generate' }, { ...wire, credits: 0 },
    { ...wire, credits: '12' }, { ...wire, credits: 12.5 }, { ...wire, credits: 3 }, { ...wire, min_credits: 0 },
    { ...wire, files: -1 }, { ...wire, lines: null }, { ...wire, tier: '' }]) {
    assert.equal(parseQuote(bad), null, JSON.stringify(bad));
  }
});

test('parseQuote: needs a confirmation exactly when the price is above the tier’s own', () => {
  // Read off the numbers, not the server's flag.
  assert.equal(parseQuote({ ...wire, needs_confirm: false }).needsConfirm, true);
  assert.equal(parseQuote({ ...small, needs_confirm: true }).needsConfirm, false);
});

test('quoteLine: files, lines and credits — the owner’s line', () => {
  assert.equal(quoteLine(parseQuote(wire)), '142 files · 2,380 lines · 12 credits');
  assert.equal(quoteLine(parseQuote({ ...wire, files: 1, lines: 1, credits: 1, min_credits: 1, tier: 'standard' })),
    '1 file · 1 line · 1 credit');
  assert.equal(quoteLine(parseQuote({ ...wire, lines: 12345, credits: 40 })), '142 files · 12,345 lines · 40 credits');
});

test("countLine: Fix's own count of what is attached, before (or without) the server's quote", () => {
  assert.equal(countLine(3, 1240, QUOTE_LOADING_INLINE), '3 files · 1,240 lines · working out the price…');
  assert.equal(countLine(3, 1240, '2 credits'), '3 files · 1,240 lines · 2 credits');
  assert.equal(countLine(1, 1, 'up to 1 credit'), '1 file · 1 line · up to 1 credit');
  assert.equal(countLine(1, 0, null), '1 file · 0 lines');
  // The same words as the quote's line once it is in: never two lines that differ but for the numbers.
  const q = parseQuote({ ...wire, flow: 'fix', tier: 'standard', files: 3, lines: 1240, credits: 2, min_credits: 1 });
  assert.equal(quoteLine(q), countLine(3, 1240, '2 credits'));
});

test('quoteLine: a build sent with screenshots has no lines to count', () => {
  assert.equal(quoteLine(parseQuote({ ...wire, flow: 'screenshot', tier: 'standard', files: 2, lines: 0, credits: 2,
    min_credits: 1 })), '2 screenshots · 2 credits');
  assert.equal(quoteLine(parseQuote({ ...wire, flow: 'screenshot', files: 1, lines: 0, credits: 4 })),
    '1 screenshot · 4 credits');
});

test('no quote text ever shows money: credits only in the user UI', () => {
  const source = readFileSync(new URL('../src/lib/quote.ts', import.meta.url), 'utf8');
  assert.doesNotMatch(source, /€|eur|EUR|\$\{?[0-9]|cost_/);
  for (const text of [quoteLine(parseQuote(wire)), quoteNoticeText(quoteNoticeFrom(
    { error: 'quote_confirm', quote: wire }, 'convert', '', 'advanced'))]) {
    assert.doesNotMatch(text, /€|\$|EUR/);
  }
});

test('quoteTurn: the price the button showed, and the confirmation only above the minimum', () => {
  assert.deepEqual(quoteTurn(parseQuote(wire)), { expected_credits: 12, confirm_quote: true });
  assert.deepEqual(quoteTurn(parseQuote(small)), { expected_credits: 4 });
});

test('parseParts: each part with its own quote', () => {
  const parts = parseParts([{ ...wire, part: 'root files', files: 2, lines: 40, credits: 4 },
    { ...wire, part: 'client/', files: 60, lines: 1200, credits: 14 },
    { ...wire, part: 'server/', files: 80, lines: 1140, credits: 13 }]);
  assert.deepEqual(parts.map((p) => [p.part, p.credits, p.needsConfirm]),
    [['root files', 4, false], ['client/', 14, true], ['server/', 13, true]]);
  assert.equal(partLine(parts[1]), 'client/ · 60 files · 1,200 lines · 14 credits');
  assert.equal(partLine(parts[0]), 'Files in the root · 2 files · 40 lines · 4 credits');
  assert.equal(partLabel('server/'), 'server/');
});

test('parseParts: no offer for one part, for none, or for a list it cannot read', () => {
  assert.deepEqual(parseParts(null), []);
  assert.deepEqual(parseParts([]), []);
  assert.deepEqual(parseParts([{ ...wire, part: 'client/' }]), []);
  assert.deepEqual(parseParts([{ ...wire, part: 'client/' }, { ...wire }]), []);
  assert.deepEqual(parseParts([{ ...wire, part: 'client/' }, { ...wire, part: 'server/', credits: 0 }]), []);
});

test('quoteAnswer: POST /chat/quote — a quote, its parts, or none (the server prices it another way)', () => {
  assert.deepEqual(quoteAnswer({ quote: null, parts: null }), { quote: null, parts: [] });
  assert.deepEqual(quoteAnswer(undefined), { quote: null, parts: [] });
  const answer = quoteAnswer({ quote: wire, parts: [{ ...wire, part: 'a/' }, { ...wire, part: 'b/' }] });
  assert.equal(answer.quote.credits, 12);
  assert.equal(answer.parts.length, 2);
  assert.deepEqual(quoteAnswer({ quote: wire, parts: null }).parts, []);
  // Parts with a quote that cannot be read are no offer.
  assert.deepEqual(quoteAnswer({ quote: { ...wire, credits: 0 }, parts: [{ ...wire, part: 'a/' }, { ...wire, part: 'b/' }] }),
    { quote: null, parts: [] });
});

test('quotedPrice: no price — so no send — until the quote is in', () => {
  assert.equal(quotedPrice(NO_QUOTE), null);
  assert.equal(quotedPrice({ ...NO_QUOTE, loading: true }), null);
  assert.equal(quotedPrice({ ...NO_QUOTE, failed: true }), null);
  assert.equal(quotedPrice({ ...NO_QUOTE, quote: parseQuote(wire) }), 12);
  assert.ok(QUOTE_DEBOUNCE_MS >= 300 && QUOTE_DEBOUNCE_MS <= 1000);
});

const refused = { error: 'quote_confirm', message: 'server words', credits: 2,
  quote: { flow: 'screenshot', tier: 'standard', files: 1, lines: 0, credits: 2, min_credits: 1, needs_confirm: true,
    exact: true }, parts: null };

test('quoteNoticeFrom: a 409 quote_confirm becomes the notice above the composer', () => {
  const notice = quoteNoticeFrom(refused, 'build', '  A shop like this  ', 'standard');
  assert.equal(notice.quote.credits, 2);
  assert.deepEqual([notice.action, notice.source, notice.text, notice.tier], ['build', 'message', 'A shop like this', 'standard']);
  assert.equal(quoteConfirmLabel(notice), 'Generate · 2 credits');
  assert.equal(quoteNoticeText(notice),
    'This build is priced by its size: 1 screenshot · 2 credits. Nothing has been charged yet — confirm the price to start.');
  // A plan card's Generate carries no message.
  assert.equal(quoteNoticeFrom(refused, 'build', '', 'standard').source, 'plan');
});

test('quoteNoticeFrom: other refusals, other actions and unreadable quotes are not one', () => {
  assert.equal(quoteNoticeFrom({ ...refused, error: 'price_changed' }, 'build', 'x', 'standard'), null);
  assert.equal(quoteNoticeFrom(refused, 'plan', 'x', 'standard'), null);
  assert.equal(quoteNoticeFrom({ ...refused, quote: null }, 'build', 'x', 'standard'), null);
  assert.equal(quoteNoticeFrom(null, 'build', 'x', 'standard'), null);
  assert.equal(quoteNoticeFrom('quote_confirm', 'build', 'x', 'standard'), null);
});

test('quoteNoticeFrom: a conversion’s and a fix’s, with the parts the server offers', () => {
  const convert = quoteNoticeFrom({ error: 'quote_confirm', quote: { ...wire, credits: 44 },
    parts: [{ ...wire, part: 'client/' }, { ...wire, part: 'server/' }] }, 'convert', 'keep the events', 'advanced');
  assert.equal(convert.parts.length, 2);
  assert.equal(quoteConfirmLabel(convert), 'Convert · 44 credits');
  const fix = quoteNoticeFrom({ error: 'quote_confirm', quote: { ...wire, flow: 'fix', tier: 'pro', credits: 7, min_credits: 6 } },
    'fix', '', 'pro');
  assert.equal(quoteConfirmLabel(fix), 'Fix · 7 credits');
  assert.match(quoteNoticeText(fix), /^This fix is priced by its size: 142 files · 2,380 lines · 7 credits\./);
});

test('quoteNoticeShown: only while it speaks about what would be sent', () => {
  const notice = quoteNoticeFrom(refused, 'build', 'A shop like this', 'standard');
  const now = { text: 'A shop like this ', tier: 'standard', mode: 'build' };
  assert.equal(quoteNoticeShown(notice, now), true);
  assert.equal(quoteNoticeShown(notice, { ...now, text: 'A bigger shop' }), false);
  assert.equal(quoteNoticeShown(notice, { ...now, tier: 'pro' }), false);
  assert.equal(quoteNoticeShown(notice, { ...now, mode: 'convert' }), false);
  assert.equal(quoteNoticeShown(null, now), false);
  // A plan card's Generate has no text to compare.
  const plan = quoteNoticeFrom(refused, 'build', '', 'standard');
  assert.equal(quoteNoticeShown(plan, { ...now, text: 'typing something else' }), true);
  // A conversion's stays while Convert mode is open.
  const convert = quoteNoticeFrom({ error: 'quote_confirm', quote: wire }, 'convert', 'note', 'advanced');
  assert.equal(quoteNoticeShown(convert, { text: 'another note', tier: 'standard', mode: 'convert' }), true);
  assert.equal(quoteNoticeShown(convert, { text: 'note', tier: 'standard', mode: 'build' }), false);
});
