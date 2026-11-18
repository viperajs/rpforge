import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { actsOnLoad, emailLink, firstView, forgetLeadKey, isEmail, LEAD_CONSENT_TEXT, LEAD_KEY_STORAGE, leadThanks, readLeadKey, saveLeadKey } from '../src/lib/leads.ts';

const LEADS_PY = readFileSync(new URL('../../backend/leads.py', import.meta.url), 'utf8');
const FORM = readFileSync(new URL('../src/components/LeadCapture.tsx', import.meta.url), 'utf8');

test('the consent box says exactly what the server stores as the consent', () => {
  assert.equal(LEAD_CONSENT_TEXT, 'Send me RPForge updates. Unsubscribe anytime.');
  assert.match(LEADS_PY, new RegExp(`^CONSENT_TEXT = "${LEAD_CONSENT_TEXT.replace(/\./g, '\\.')}"$`, 'm'));
});

test('the box starts unticked and shows that text', () => {
  assert.match(FORM, /const \[consent, setConsent\] = useState\(false\);/);
  assert.match(FORM, /\{LEAD_CONSENT_TEXT\}<\/label>/);
  assert.doesNotMatch(FORM, /defaultChecked|checked=\{true\}/);
});

class Store {
  constructor() { this.m = new Map(); }
  getItem(k) { return this.m.has(k) ? this.m.get(k) : null; }
  setItem(k, v) { this.m.set(k, String(v)); }
  removeItem(k) { this.m.delete(k); }
}

test("the browser keeps only a well-formed lead key, and storage that throws doesn't break the page", () => {
  const store = new Store();
  const key = '42.' + 'a'.repeat(31) + '_';
  saveLeadKey(store, key);
  assert.equal(readLeadKey(store), key);
  saveLeadKey(store, 'nonsense');
  assert.equal(store.getItem(LEAD_KEY_STORAGE), key, 'a bad key never replaces a good one');
  store.setItem(LEAD_KEY_STORAGE, '1.short');
  assert.equal(readLeadKey(store), null);
  forgetLeadKey(store);
  assert.equal(store.getItem(LEAD_KEY_STORAGE), null);
  const broken = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); }, removeItem() { throw new Error('blocked'); } };
  assert.equal(readLeadKey(broken), null);
  assert.doesNotThrow(() => saveLeadKey(broken, key));
  assert.doesNotThrow(() => forgetLeadKey(broken));
  assert.equal(readLeadKey(null), null);
});

test('which email link the page was opened with, from the URL or the history entry', () => {
  assert.deepEqual(emailLink(new URLSearchParams('confirm=1.abc'), null), { action: 'confirm', token: '1.abc' });
  assert.deepEqual(emailLink(new URLSearchParams('unsubscribe=2.def'), null), { action: 'unsubscribe', token: '2.def' });
  assert.deepEqual(emailLink(new URLSearchParams(''), { unsubscribe: '3.x' }), { action: 'unsubscribe', token: '3.x' });
  assert.deepEqual(emailLink(new URLSearchParams('stop=4.ghi'), null), { action: 'stop', token: '4.ghi' });
  assert.deepEqual(emailLink(new URLSearchParams(''), { stop: '5.x' }), { action: 'stop', token: '5.x' });
  assert.equal(emailLink(new URLSearchParams(''), null), null);
  assert.equal(emailLink(new URLSearchParams(''), { confirm: 7 }), null);
});

test('the thanks says what happens next, and nothing is emailed without the box', () => {
  assert.match(leadThanks(true), /confirm/);
  assert.match(leadThanks(false), /won't email you/);
  assert.equal(isEmail(' a@b.co '), true);
  assert.equal(isEmail('a@b'), false);
});

test('a confirmation link subscribes on a button press, never by being opened', () => {
  // A mail scanner that opens a link and runs its page had confirmed the
  // subscription for whoever typed the address (2026-11-18). Unsubscribing
  // must stay one step: both of its links act when the page loads.
  assert.equal(actsOnLoad('confirm'), false);
  assert.equal(actsOnLoad('unsubscribe'), true);
  assert.equal(actsOnLoad('stop'), true);
  assert.equal(firstView({ action: 'confirm', token: '1.abc' }), 'ask');
  assert.equal(firstView({ action: 'unsubscribe', token: '1.abc' }), 'working');
  assert.equal(firstView({ action: 'stop', token: '1.abc' }), 'working');
  assert.equal(firstView(null), 'invalid');

  const page = readFileSync(new URL('../src/pages/EmailUpdates.tsx', import.meta.url), 'utf8');
  // The effect that runs on load starts nothing for a confirmation link …
  const onLoad = page.slice(page.indexOf('// on load'), page.indexOf('// on the button'));
  assert.ok(onLoad.includes('actsOnLoad(link.action)'), 'the load effect asks actsOnLoad');
  assert.ok(!onLoad.includes('confirmLead'), 'confirmLead is not called from the load effect');
  // … and the only call of confirmLead is in the button's handler.
  assert.equal(page.split('confirmLead(').length - 1, 1);
  const onButton = page.slice(page.indexOf('// on the button'));
  assert.ok(onButton.includes('confirmLead(link.token)'));
  assert.match(page, /<button[^>]*onClick=\{confirm\}/);
  assert.ok(page.includes("view === 'ask'"));
});
