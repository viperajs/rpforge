import test from 'node:test';
import assert from 'node:assert/strict';
import { eur, pct, niceScale, dayTicks, shortDay, GENERATION_KIND_FILTERS, changesOwnBalance, tierSubParts, failureParts,
  failedRowTags, ROW_TAG_HINTS, runDetail, flowLabel,
  PROBE_IP, spoofProbeFromError, spoofVerdict, adjustmentInput, adjustResultText, signedCredits, MAX_CREDIT_CHANGE,
  CREDIT_ADJUSTMENTS_SHOWN, MIN_ADJUST_REASON, paymentStatus, PAYMENT_STATUS_FILTERS,
  removedCreditsText } from '../src/lib/adminFormat.ts';
import { readFileSync } from 'node:fs';

test('eur: whole amounts get cents and thousands separators', () => {
  assert.equal(eur(1234.5), '€1,234.50');
  assert.equal(eur(3.49), '€3.49');
});

test('eur: costs under one euro keep a third decimal', () => {
  assert.equal(eur(0.153), '€0.153');
  assert.equal(eur(0.0449), '€0.045');
});

test('eur: negative amounts carry a real minus sign', () => {
  assert.equal(eur(-0.09), '−€0.090');
  assert.equal(eur(-12), '−€12.00');
});

test('eur: no value reads as a dash', () => {
  assert.equal(eur(null), '—');
  assert.equal(eur(undefined), '—');
});

test('pct: one decimal, a dash when there is nothing to divide', () => {
  assert.equal(pct(88.825), '88.8%');
  assert.equal(pct(null), '—');
});

test('niceScale: round tick steps that cover the maximum', () => {
  assert.deepEqual(niceScale(0), { max: 1, ticks: [0, 0.5, 1] });
  assert.deepEqual(niceScale(7), { max: 8, ticks: [0, 2, 4, 6, 8] });
  assert.deepEqual(niceScale(19.48), { max: 20, ticks: [0, 5, 10, 15, 20] });
  assert.deepEqual(niceScale(0.45), { max: 0.5, ticks: [0, 0.1, 0.2, 0.3, 0.4, 0.5] });
});

test('dayTicks: first and last day always, evenly spaced between, at most max', () => {
  const days = Array.from({ length: 30 }, (_, i) => `2026-09-${String(i + 1).padStart(2, '0')}`);
  const ticks = dayTicks(days, 5);
  assert.equal(ticks[0], 0);
  assert.equal(ticks[ticks.length - 1], 29);
  assert.ok(ticks.length <= 5);
  assert.deepEqual(dayTicks(days.slice(0, 3), 5), [0, 1, 2]);
});

test('shortDay: a calendar date without a timezone shift', () => {
  assert.equal(shortDay('2026-10-06'), 'Oct 6');
});

test('GENERATION_KIND_FILTERS: the Generations tab can show only fixes', () => {
  // Every value is a generation type GET /admin/generations?type= filters on;
  // '' lists every kind but free plans, which only their own filter shows.
  assert.deepEqual(GENERATION_KIND_FILTERS.map((k) => k.value), ['', 'script', 'convert', 'fix', 'handling', 'chat_plan']);
  assert.deepEqual(GENERATION_KIND_FILTERS.find((k) => k.value === 'fix'), { value: 'fix', label: 'Fixes' });
  // The Handling Tuner's runs (generation type "handling", 2026-11-26).
  assert.deepEqual(GENERATION_KIND_FILTERS.find((k) => k.value === 'handling'), { value: 'handling', label: 'Handling tunes' });
});

test("changesOwnBalance: a credit change or trial on the admin's own row moves the navbar badge", () => {
  // Admin → Users → Credits. The navbar badge (useCredits) re-reads
  // /user/credits only on mount and on notifyCreditsChanged(); until
  // 2026-10-10 a change to the admin's own balance left it stale until reload.
  assert.equal(changesOwnBalance(7, 7), true);
  assert.equal(changesOwnBalance(8, 7), false);
  // The signed-in user not known yet: nothing to refresh.
  assert.equal(changesOwnBalance(7, undefined), false);
  assert.equal(changesOwnBalance(7, null), false);
});

test("tierSubParts: the Tier cell's model, price and screenshots come as parts it can wrap between", () => {
  // Admin → Overview → cost per tier. Until 2026-10-10 the line was one
  // unbreakable string: "claude-sonnet-5-5 · 1 credit · 2 screenshots" made the
  // Tier column 349 px wide and pushed Ceiling out of the panel at 1280 px.
  assert.deepEqual(tierSubParts({ model: 'claude-sonnet-5-5', credits: 1, images: 2 }),
    ['claude-sonnet-5-5', '1 credit', '2 screenshots']);
  assert.deepEqual(tierSubParts({ model: 'claude-opus-5-5', credits: 8, images: 1 }),
    ['claude-opus-5-5', '8 credits', '1 screenshot']);
  // A fix row is priced by code size; a row without screenshots has no count.
  assert.deepEqual(tierSubParts({ model: 'claude-sonnet-5-5', credits: 1, credits_label: '1–2 credits', images: 0 }),
    ['claude-sonnet-5-5', '1–2 credits']);
  assert.deepEqual(tierSubParts({ model: 'claude-opus-4-8', credits: 4 }), ['claude-opus-4-8', '4 credits']);
});

test('failureParts: a failed row names its category and keeps the reason', () => {
  // generations.failure is "<category>: <reason>" (main._failure_record).
  assert.deepEqual(failureParts('validation: the generated code failed validation — client.lua: use X.'),
    { label: 'Validation', reason: 'the generated code failed validation — client.lua: use X.' });
  assert.deepEqual(failureParts('cancelled: the client left before the plan was written'),
    { label: 'Cancelled', reason: 'the client left before the plan was written' });
  assert.deepEqual(failureParts('lua_compile: x'), { label: 'Lua error', reason: 'x' });
});

test('failureParts: a crash names its exception class', () => {
  assert.deepEqual(failureParts('error:APIStatusError: Overloaded: try again'),
    { label: 'Crash (APIStatusError)', reason: 'Overloaded: try again' });
});

test('failedRowTags: a failed build sent with "Build anyway" says so', () => {
  assert.deepEqual(failedRowTags({ status: 'failed', confirm_large: true }), ['Build anyway']);
  assert.deepEqual(failedRowTags({ status: 'failed', confirm_large: false }), []);
  assert.deepEqual(failedRowTags({ status: 'ok', confirm_large: true }), []);   // delivered: nothing to explain
  assert.deepEqual(failedRowTags({ status: 'failed' }), []);
});

test('failedRowTags: a failed build in parts or core first version says which', () => {
  assert.deepEqual(failedRowTags({ status: 'failed', parts: true }), ['In parts']);
  assert.deepEqual(failedRowTags({ status: 'failed', core: true }), ['Core version']);
  assert.deepEqual(failedRowTags({ status: 'ok', parts: true, core: true }), []);
  for (const tag of ['In parts', 'Core version', 'Build anyway']) assert.ok(ROW_TAG_HINTS[tag]);
});

test('failureParts: an unknown category reads as itself, rows from before say nothing', () => {
  assert.deepEqual(failureParts('quota: over'), { label: 'quota', reason: 'over' });
  assert.deepEqual(failureParts('no category here'), { label: 'Failed', reason: 'no category here' });
  assert.equal(failureParts(null), null);
  assert.equal(failureParts(''), null);
});

// Admin → Security → Connection check: can a visitor set the client-IP header
// themselves? The page sends one request with a made-up address in it and
// reads back who the server thinks it is (components/admin/SecurityTab.tsx).

test('the made-up address is one no real client can have (TEST-NET-3)', () => {
  assert.match(PROBE_IP, /^203\.0\.113\.\d+$/);
});

test('spoofVerdict: the server took the made-up address — anyone can pick their IP', () => {
  const v = spoofVerdict('cf-connecting-ip', { result: 'answered', ip: PROBE_IP });
  assert.equal(v.state, 'unsafe');
  assert.equal(v.text, `The server accepted a made-up address (${PROBE_IP}) that this browser put in cf-connecting-ip. `
    + 'Requests reach the backend without passing the proxy that should set it, so anyone can choose their IP: '
    + 'per-IP limits, sign-in lockouts and the one-free-credit-per-network rule can all be bypassed.');
});

test('spoofVerdict: the edge wrote its own value over the made-up one', () => {
  const v = spoofVerdict('cf-connecting-ip', { result: 'answered', ip: '198.51.100.4' });
  assert.equal(v.state, 'safe');
  assert.equal(v.text, 'Checked: a made-up address sent in cf-connecting-ip from this browser arrived as 198.51.100.4. '
    + 'The proxy overwrites the header, so a visitor cannot set it.');
});

test('spoofVerdict: the request with a made-up address never got through', () => {
  const v = spoofVerdict('true-client-ip', { result: 'refused' });
  assert.equal(v.state, 'safe');
  assert.equal(v.text, 'Checked: a request carrying a made-up address in true-client-ip was refused before it '
    + 'reached the server, so a visitor cannot set it.');
});

test('spoofVerdict: no verdict when the check itself could not run', () => {
  assert.equal(spoofVerdict('cf-connecting-ip', { result: 'unknown' }), null);
  assert.equal(spoofVerdict('', { result: 'answered', ip: PROBE_IP }), null, 'no header configured, nothing to check');
});

test("spoofProbeFromError: our own API's refusal is not the edge's", () => {
  // The admin session ran out between the two requests: the API answered, in JSON.
  assert.deepEqual(spoofProbeFromError({ status: 401, body: { detail: { error: 'admin_session_expired' } } }), { result: 'unknown' });
  assert.deepEqual(spoofProbeFromError({ status: 429, body: { detail: 'Too many requests' } }), { result: 'unknown' });
  // A network or CORS failure (fetch's TypeError), or a block page that is not our JSON.
  assert.deepEqual(spoofProbeFromError(new TypeError('Failed to fetch')), { result: 'refused' });
  assert.deepEqual(spoofProbeFromError({ status: 403, body: null }), { result: 'refused' });
  assert.deepEqual(spoofProbeFromError({ status: 403, body: '<html>Error 1000</html>' }), { result: 'refused' });
});

test('adjustmentInput: a signed whole number and a trimmed reason', () => {
  assert.deepEqual(adjustmentInput('10', 'goodwill'), { ok: true, delta: 10, reason: 'goodwill' });
  assert.deepEqual(adjustmentInput(' -3 ', '  duplicate grant  '), { ok: true, delta: -3, reason: 'duplicate grant' });
  assert.deepEqual(adjustmentInput('+7', 'bug bounty'), { ok: true, delta: 7, reason: 'bug bounty' });
  assert.deepEqual(adjustmentInput('−4', 'chargeback'), { ok: true, delta: -4, reason: 'chargeback' });
});

test('adjustmentInput: refuses what the server refuses', () => {
  for (const text of ['', '  ', 'abc', '1.5', '1e3', '0x10', '--1', '5 credits']) {
    assert.equal(adjustmentInput(text, 'a reason').ok, false, text);
  }
  assert.equal(adjustmentInput('0', 'a reason').ok, false);
  assert.equal(adjustmentInput('-0', 'a reason').ok, false);
  assert.equal(adjustmentInput(String(MAX_CREDIT_CHANGE + 1), 'a reason').ok, false);
  assert.equal(adjustmentInput(String(-MAX_CREDIT_CHANGE - 1), 'a reason').ok, false);
  assert.equal(adjustmentInput(String(MAX_CREDIT_CHANGE), 'a reason').ok, true);
  assert.equal(adjustmentInput(String(-MAX_CREDIT_CHANGE), 'a reason').ok, true);
  for (const why of ['', '   ', 'ab', ' ab ']) {
    const r = adjustmentInput('5', why);
    assert.equal(r.ok, false, why);
    assert.match(r.error, /Write why/);
  }
});

test('the form limits are the backend\'s', () => {
  const main = readFileSync(new URL('../../backend/main.py', import.meta.url), 'utf8');
  assert.match(main, new RegExp(`^MAX_ADMIN_CREDIT_CHANGE = ${MAX_CREDIT_CHANGE.toLocaleString('en-US').replace(',', '_')}$`, 'm'));
  assert.match(main, new RegExp(`^CREDIT_ADJUSTMENTS_SHOWN = ${CREDIT_ADJUSTMENTS_SHOWN}$`, 'm'));
  assert.match(main, new RegExp(`reason: str = Field\\(min_length=${MIN_ADJUST_REASON}, max_length=500\\)`));
});

test('signedCredits: always a sign, a real minus', () => {
  assert.equal(signedCredits(5), '+5');
  assert.equal(signedCredits(-3), '−3');
  assert.equal(signedCredits(10000), '+10,000');
});

test('adjustResultText: says when the floor at 0 cut a removal', () => {
  assert.equal(adjustResultText({ delta: 10, requested: 10, credits: 15 }), 'Added 10 credits · balance 15');
  assert.equal(adjustResultText({ delta: 1, requested: 1, credits: 1 }), 'Added 1 credit · balance 1');
  assert.equal(adjustResultText({ delta: -2, requested: -2, credits: 3 }), 'Removed 2 credits · balance 3');
  assert.equal(adjustResultText({ delta: -3, requested: -10, credits: 0 }),
    'The balance was 3: removed 3 credits, not 10 · balance 0');
});

test('runDetail: how a failed run went — stage, each call, tokens, calls', () => {
  assert.equal(runDetail({ stop_reason: 'max_tokens', output_tokens: 32768, attempts: 1, last_stage: 'checking' }),
    'Ended while checking · the model call: cut off at the output limit · 32,768 output tokens · 1 model call');
  assert.equal(runDetail({ stop_reason: 'refusal:cyber,refusal:cyber', output_tokens: 1800, attempts: 2, last_stage: 'writing' }),
    'Ended while writing · the model calls: refused (cyber) → refused (cyber) · 1,800 output tokens · 2 model calls');
  assert.equal(runDetail({ stop_reason: 'max_tokens,end_turn', output_tokens: 9900, attempts: 2,
    last_stage: 'writing step 3 of 8 (server/main.lua)' }),
    'Ended while writing step 3 of 8 (server/main.lua) · the model calls: cut off at the output limit → finished · '
    + '9,900 output tokens · 2 model calls');
  assert.equal(runDetail({ stop_reason: 'interrupted', output_tokens: 412, attempts: 1, last_stage: 'writing' }),
    'Ended while writing · the model call: interrupted · 412 output tokens · 1 model call');
  // The model was never reached.
  assert.equal(runDetail({ stop_reason: null, output_tokens: null, attempts: 0, last_stage: 'starting' }),
    'Ended while starting · no model call was made');
  // A stop reason this page does not know is shown as it is.
  assert.equal(runDetail({ stop_reason: 'model_context_window_exceeded' }), 'the model call: model_context_window_exceeded');
});

test('runDetail: the stage in three words and the input tokens beside the output (2026-12-06)', () => {
  assert.equal(runDetail({ stop_reason: 'max_tokens', output_tokens: 64000, input_tokens: 28000, attempts: 1,
    last_stage: 'converting step 2 of 3 (server/main.lua)', stage: 'generate' }),
    'Ended in generate (converting step 2 of 3 (server/main.lua)) · the model call: cut off at the output limit · '
    + '28,000 input and 64,000 output tokens · 1 model call');
  assert.equal(runDetail({ last_stage: 'checking', stage: 'validate' }), 'Ended in validate (checking)');
  assert.equal(runDetail({ last_stage: 'correcting server.lua', stage: 'correct' }), 'Ended in correct (correcting server.lua)');
});

test('flowLabel: which tool ran, a dash for none', () => {
  assert.deepEqual(['generate', 'screenshot', 'convert', 'fix', 'design', 'handling', 'plan'].map(flowLabel),
    ['Generate', 'Screenshot', 'Convert', 'Fix', 'Design mode', 'Handling', 'Plan']);
  assert.equal(flowLabel(null), '—');
  assert.equal(flowLabel('new_tool'), 'new_tool');
});

test('runDetail: a row from before has none of it and says nothing', () => {
  assert.equal(runDetail({}), null);
  assert.equal(runDetail({ stop_reason: null, output_tokens: null, attempts: null, last_stage: null }), null);
  assert.equal(runDetail({ stop_reason: '' }), null);
});


// ── margin per generation (2026-12-07) ────────────────────────────────────────

test('marginCell: the margin in euros and percent, red when the run lost money', async () => {
  const { marginCell } = await import('../src/lib/adminFormat.ts');
  assert.deepEqual(marginCell({ margin_eur: 0.72, margin_pct: 60 }), { text: '€0.720 · 60.0%', negative: false });
  assert.deepEqual(marginCell({ margin_eur: -0.12, margin_pct: -40 }), { text: '\u2212€0.120 · \u221240.0%', negative: true });
  assert.deepEqual(marginCell({ margin_eur: 0, margin_pct: 0 }), { text: '€0.00 · 0.0%', negative: false });
});

test('marginCell: a failed run brought nothing in — its cost is the loss, with no percentage', async () => {
  const { marginCell } = await import('../src/lib/adminFormat.ts');
  const cell = marginCell({ margin_eur: -0.85, margin_pct: null });
  assert.equal(cell.negative, true);
  assert.doesNotMatch(cell.text, /%/);
  assert.match(cell.text, /€0\.850$/);
});

test('marginCell: a row from before margins were recorded shows a dash, never red', async () => {
  const { marginCell } = await import('../src/lib/adminFormat.ts');
  assert.deepEqual(marginCell({}), { text: '—', negative: false });
  assert.deepEqual(marginCell({ margin_eur: null, margin_pct: null }), { text: '—', negative: false });
});

test('revenueNote: what a credit was counted at, and from which payment', async () => {
  const { revenueNote } = await import('../src/lib/adminFormat.ts');
  assert.equal(revenueNote({ net_per_credit_eur: 0.378, revenue_source: 'pack', credits_charged: 4 }),
    '€0.378 a credit (the buyer’s packs)');
  assert.equal(revenueNote({ net_per_credit_eur: 0.312, revenue_source: 'subscription', credits_charged: 4 }),
    '€0.312 a credit (the buyer’s plan)');
  assert.match(revenueNote({ net_per_credit_eur: 0.3, revenue_source: 'floor', credits_charged: 1 }), /the floor/);
  assert.equal(revenueNote({ net_per_credit_eur: 0.3, revenue_source: 'floor', credits_charged: 0 }),
    'Nothing charged: the cost is the loss.');
  assert.equal(revenueNote({ credits_charged: 4 }), '');
});

test('accuracyText and ratioSuggestion: the estimate against the real cost, and a ratio only from enough runs', async () => {
  const { accuracyText, ratioSuggestion, MARGIN_DAYS } = await import('../src/lib/adminFormat.ts');
  assert.equal(accuracyText(1.084), '1.08×');
  assert.equal(accuracyText(null), '—');
  assert.equal(ratioSuggestion({ suggested: 1.2345, runs: 30, min_runs: 10 }), '1.23');
  assert.equal(ratioSuggestion({ suggested: null, runs: 4, min_runs: 10 }), 'needs 10 runs (has 4)');
  assert.deepEqual([...MARGIN_DAYS], [7, 30]);
});

// Audit 2026-12-09 (M4): a refunded or disputed purchase had read "Not paid —
// the customer opened checkout and left".
test('paymentStatus: each status has its own label, tone and one-line hint', () => {
  const paid = paymentStatus('paid');
  const pending = paymentStatus('pending');
  const refunded = paymentStatus('refunded');
  const disputed = paymentStatus('disputed');
  assert.deepEqual([paid.label, paid.tone], ['Paid', 'ok']);
  assert.deepEqual([pending.label, pending.tone], ['Not paid', 'warn']);
  assert.deepEqual([refunded.label, refunded.tone], ['Refunded', 'warn']);
  assert.deepEqual([disputed.label, disputed.tone], ['Disputed', 'bad']);
  assert.match(pending.hint, /opened checkout and left/);
  for (const s of [refunded, disputed]) {
    assert.doesNotMatch(s.hint, /opened checkout|left/);
    assert.match(s.hint, /credits/);
    assert.equal(s.hint.split('. ').length <= 2 && !s.hint.includes('\n'), true);
  }
  assert.match(refunded.hint, /refunded in full/i);
  assert.match(disputed.hint, /dispute/i);
});

test('paymentStatus: a status the panel does not know is shown as it is, never as Not paid', () => {
  const odd = paymentStatus('partially_refunded');
  assert.equal(odd.label, 'partially_refunded');
  assert.equal(odd.tone, 'muted');
});

test('the status filter offers every status the server takes', () => {
  assert.deepEqual(PAYMENT_STATUS_FILTERS.map((f) => f.value), ['', 'paid', 'pending', 'refunded', 'disputed']);
  assert.deepEqual(PAYMENT_STATUS_FILTERS.slice(1).map((f) => f.label),
    ['paid', 'pending', 'refunded', 'disputed'].map((s) => paymentStatus(s).label));
  const server = readFileSync(new URL('../../backend/main.py', import.meta.url), 'utf8');
  const endpoint = server.slice(server.indexOf('async def admin_payments('));
  const pattern = endpoint.match(/alias="status", pattern="\^\(([a-z|]+)\)\$"/);
  assert.ok(pattern, 'the /admin/payments status pattern');
  assert.deepEqual(pattern[1].split('|'), PAYMENT_STATUS_FILTERS.slice(1).map((f) => f.value));
});

test('removedCreditsText: the credits a reversal took back, nothing when none is on record', () => {
  assert.equal(removedCreditsText({ status: 'refunded', credits_removed: 10 }), '10 credits removed');
  assert.equal(removedCreditsText({ status: 'disputed', credits_removed: 1 }), '1 credit removed');
  assert.equal(removedCreditsText({ status: 'disputed', credits_removed: 0 }), 'no credits left to remove');
  assert.equal(removedCreditsText({ status: 'refunded', credits_removed: null }), null);
  assert.equal(removedCreditsText({ status: 'paid', credits_removed: 5 }), null);
});
