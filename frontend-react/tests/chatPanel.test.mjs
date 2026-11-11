import test from 'node:test';
import assert from 'node:assert/strict';
import { PANEL_MIN_WIDTH, checksLine, isResult, newestResultKey, panelResult, resultFacts, resultKey } from '../src/lib/chatPanel.ts';

// The chat's result panel (src/lib/chatPanel.ts): which messages are results,
// which one the panel shows, and what a result's short card says. The panel
// follows the newest result unless the user picked an older one that is still
// in the thread, and a result is known by its generation: the page's copy of a
// just-finished build (a negative local id) and the server's row for it (a
// positive one) are the same result.

const msg = (id, role, kind, extra = {}) => ({ id, role, kind, content: '', generation_id: null, created_at: '', ...extra });
const files = [{ name: 'fxmanifest.lua', content: "fx_version 'cerulean'" }, { name: 'server.lua', content: '' }];
const build = (id, generation_id, extra = {}) => msg(id, 'assistant', 'build', { generation_id, files, ...extra });

test('only a delivered resource is a result', () => {
  assert.equal(isResult(build(3, 10)), true);
  assert.equal(isResult(msg(4, 'assistant', 'convert', { generation_id: 11, files })), true);
  assert.equal(isResult(msg(5, 'assistant', 'fix', { generation_id: 12, files })), true);
  assert.equal(isResult(msg(1, 'user', 'text')), false);
  assert.equal(isResult(msg(2, 'assistant', 'plan')), false);
  assert.equal(isResult(msg(6, 'assistant', 'error')), false);
  assert.equal(isResult(msg(7, 'assistant', 'pending')), false);
  assert.equal(isResult(msg(8, 'assistant', 'build', { files: [] })), false, 'a build row with no files shows nothing');
  assert.equal(isResult(msg(9, 'user', 'plan', { files })), false);
});

test('the panel shows the newest result until an older one is picked', () => {
  const thread = [msg(1, 'user', 'text'), build(2, 10), msg(3, 'user', 'text'), build(4, 11)];
  assert.equal(panelResult(thread, null).id, 4);
  assert.equal(newestResultKey(thread), 11);
  assert.equal(panelResult(thread, 10).id, 2);
  assert.equal(panelResult(thread, 999).id, 4, 'a pick that left the thread falls back to the newest');
  assert.equal(panelResult([msg(1, 'user', 'text'), msg(2, 'assistant', 'plan')], null), null);
  assert.equal(newestResultKey([]), null);
});

test('a result keeps its key when the server\'s row replaces the page\'s copy', () => {
  const local = build(-1731324000123, 42);
  const saved = build(77, 42);
  assert.equal(resultKey(local), 42);
  assert.equal(resultKey(saved), 42);
  assert.equal(panelResult([saved], resultKey(local)).id, 77);
  assert.equal(resultKey(msg(5, 'assistant', 'build', { files })), 5, 'no generation: the message itself');
});

test('the checks line names the worst findings first', () => {
  const stages = [{ id: 'lint', label: 'Lint', status: 'passed' }];
  const withCounts = (counts) => build(1, 1, { verification: { stages, counts, findings: [] } });
  assert.deepEqual(checksLine(withCounts({ critical: 0, high: 0, medium: 0, low: 0 })), { tone: 'clean', text: 'No issues found' });
  assert.deepEqual(checksLine(withCounts({ critical: 0, high: 0, medium: 2, low: 1 })), { tone: 'low', text: '2 medium · 1 low' });
  assert.deepEqual(checksLine(withCounts({ critical: 1, high: 2, medium: 0, low: 0 })), { tone: 'high', text: '1 critical · 2 high' });
  assert.deepEqual(checksLine(build(1, 1)), { tone: 'none', text: '' }, 'an older generation has no report');
  assert.deepEqual(checksLine(build(1, 1, { verification: { stages: [], counts: {}, findings: [] } })), { tone: 'none', text: '' });
});

test('the facts line counts files, or what a fix changed', () => {
  assert.equal(resultFacts(build(1, 1)), '2 files');
  assert.equal(resultFacts(build(1, 1, { files: [files[0]] })), '1 file');
  const fix = msg(2, 'assistant', 'fix', { generation_id: 3, files, fix: { changes: [{ name: 'client.lua' }] } });
  assert.equal(resultFacts(fix), '1 file changed');
  assert.equal(resultFacts({ ...fix, fix: { changes: [{}, {}, {}] } }), '3 files changed');
});

test('the panel needs a screen wide enough for the composer beside it', () => {
  assert.ok(PANEL_MIN_WIDTH >= 1360 && PANEL_MIN_WIDTH <= 1536, 'on at 1536 and 1920, off at 1366 and 1280');
});
