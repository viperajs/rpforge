import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  CATEGORY_TEXT, CONSENT_KEY, CONSENT_MAX_AGE_MS, ConsentStore, NONE, bannerLead, consentRecord, readConsent,
} from '../src/lib/consent.ts';
import { AnalyticsGate, GA_MEASUREMENT_ID, GTAG_SCRIPT, gaCookies, installGtag, isMeasurementId } from '../src/lib/analytics.ts';
import { PixelGate, asConsent } from '../src/lib/metaPixel.ts';

const NOW = Date.parse('2026-12-18T12:00:00Z');
const PIXEL = '1234567890123456';

class Store {
  constructor(entries = {}) { this.m = new Map(Object.entries(entries)); }
  getItem(k) { return this.m.has(k) ? this.m.get(k) : null; }
  setItem(k, v) { this.m.set(k, String(v)); }
}

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8');

/** One page: the store, Google Analytics and Meta's Pixel wired as lib/cookieConsent.ts wires them. */
function site({ storage = new Store(), pixel = true, analytics = true } = {}) {
  const ga = { loads: [], disabled: [], deleted: [] };
  const meta = { loads: [], calls: [] };
  const gaGate = new AnalyticsGate(analytics ? GA_MEASUREMENT_ID : '', {
    load: (id) => ga.loads.push(id),
    disable: (id, off) => ga.disabled.push(off),
    deleteCookies: (names) => ga.deleted.push(...names),
  });
  const pixelGate = new PixelGate(pixel ? PIXEL : '', {
    location: () => ({ pathname: '/', search: '' }),
    load: (id) => meta.loads.push(id),
    fbq: (...a) => meta.calls.push(a),
    revoke: () => meta.calls.push(['revoked']),
  });
  const store = new ConsentStore({ storage, now: () => NOW }, { analytics: gaGate.configured, marketingConfigured: pixelGate.configured });
  const apply = () => { gaGate.setConsent(store.state.analytics); pixelGate.setConsent(asConsent(store.state.marketing)); };
  store.subscribe(apply);
  apply();
  const serverSays = (on) => { pixelGate.setEnabled(on); store.setMarketingOffer(on); };
  return { store, ga, meta, storage, serverSays, pixelGate };
}

test('nothing loads before a choice, and the banner asks about both once the server says Meta is on', () => {
  const s = site();
  s.pixelGate.pageView();
  assert.equal(s.store.bannerOpen, false, 'waits a moment for the server about Meta');
  s.serverSays(true);
  assert.equal(s.store.bannerOpen, true);
  assert.deepEqual(s.store.offered, ['analytics', 'marketing']);
  assert.deepEqual(s.ga.loads, []);
  assert.deepEqual(s.meta.loads, []);
  assert.deepEqual(s.meta.calls, []);
});

test('Reject all loads nothing, and is kept', () => {
  const s = site();
  s.serverSays(true);
  s.pixelGate.pageView();
  s.store.rejectAll();
  assert.equal(s.store.bannerOpen, false);
  assert.deepEqual(s.ga.loads, []);
  assert.deepEqual(s.meta.loads, []);
  assert.deepEqual(s.meta.calls, []);
  assert.deepEqual(readConsent(s.storage, NOW), { analytics: false, marketing: false });
  // The next visit: still nothing, no banner.
  const again = site({ storage: s.storage });
  again.serverSays(true);
  assert.equal(again.store.bannerOpen, false);
  assert.deepEqual(again.ga.loads, []);
  assert.deepEqual(again.meta.loads, []);
});

test('Accept all loads Google Analytics and the Pixel', () => {
  const s = site();
  s.serverSays(true);
  s.pixelGate.pageView();
  s.store.acceptAll();
  assert.deepEqual(s.ga.loads, [GA_MEASUREMENT_ID]);
  assert.deepEqual(s.meta.loads, [PIXEL]);
  assert.deepEqual(s.meta.calls, [['track', 'PageView']]);
});

test('the categories are separate: analytics without marketing, and marketing without analytics', () => {
  const a = site();
  a.serverSays(true);
  a.store.choose({ analytics: true, marketing: false });
  assert.deepEqual(a.ga.loads, [GA_MEASUREMENT_ID]);
  assert.deepEqual(a.meta.loads, []);

  const m = site();
  m.serverSays(true);
  m.store.choose({ analytics: false, marketing: true });
  assert.deepEqual(m.ga.loads, []);
  assert.deepEqual(m.meta.loads, [PIXEL]);
});

test('with Meta off the banner asks about analytics alone, and Accept all never says yes to Meta', () => {
  const s = site();
  s.serverSays(false);
  assert.equal(s.store.bannerOpen, true);
  assert.deepEqual(s.store.offered, ['analytics']);
  s.store.acceptAll();
  assert.deepEqual(s.store.state, { analytics: true, marketing: null });
  assert.equal(s.store.bannerOpen, false);
  // Meta is switched on later: the banner asks about marketing, analytics kept.
  const next = site({ storage: s.storage });
  next.serverSays(true);
  assert.equal(next.store.bannerOpen, true);
  assert.deepEqual(next.ga.loads, [GA_MEASUREMENT_ID]);
  assert.deepEqual(next.meta.loads, []);
});

test('a build without a Pixel id asks about analytics at once; without either it asks nothing', () => {
  const s = site({ pixel: false });
  assert.equal(s.store.bannerOpen, true);
  assert.deepEqual(s.store.offered, ['analytics']);
  const none = site({ pixel: false, analytics: false });
  assert.equal(none.store.bannerOpen, false);
  assert.equal(none.store.hasChoices, false);
});

test('a cold server: after the wait the banner asks about analytics alone', () => {
  const s = site();
  assert.equal(s.store.bannerOpen, false);
  s.store.stopWaiting();
  assert.equal(s.store.bannerOpen, true);
  assert.deepEqual(s.store.offered, ['analytics']);
});

test('withdrawing analytics stops Google Analytics and deletes its cookies; a new yes turns it back on', () => {
  const s = site();
  s.serverSays(false);
  s.store.acceptAll();
  s.store.reopen();
  assert.equal(s.store.bannerOpen, true);
  s.store.choose({ analytics: false });
  assert.deepEqual(s.ga.disabled, [true]);
  assert.deepEqual(s.ga.deleted, gaCookies(GA_MEASUREMENT_ID));
  s.store.choose({ analytics: true });
  assert.deepEqual(s.ga.disabled, [true, false]);
  assert.deepEqual(s.ga.loads, [GA_MEASUREMENT_ID], 'loaded once');
  assert.deepEqual(gaCookies('G-4PGB2RM2KB'), ['_ga', '_ga_4PGB2RM2KB']);
});

test('a no clears cookies the old always-on tag left behind', () => {
  const storage = new Store({ [CONSENT_KEY]: consentRecord({ analytics: false, marketing: false }, NOW - 1000) });
  const s = site({ storage });
  assert.deepEqual(s.ga.loads, []);
  assert.deepEqual(s.ga.deleted, gaCookies(GA_MEASUREMENT_ID));
});

test('the stored choice: two categories, version 2, a year; anything else asks again', () => {
  const rec = consentRecord({ analytics: true, marketing: null }, NOW);
  assert.deepEqual(JSON.parse(rec), { v: 2, analytics: true, marketing: null, at: '2026-12-18T12:00:00.000Z' });
  assert.deepEqual(readConsent(new Store({ [CONSENT_KEY]: rec }), NOW), { analytics: true, marketing: null });
  const old = consentRecord({ analytics: true, marketing: true }, NOW - CONSENT_MAX_AGE_MS - 1);
  assert.deepEqual(readConsent(new Store({ [CONSENT_KEY]: old }), NOW), NONE);
  for (const raw of ['{', '"yes"', JSON.stringify({ v: 1, marketing: true, at: new Date(NOW).toISOString() }),
    JSON.stringify({ v: 2, analytics: 'yes', marketing: true, at: new Date(NOW).toISOString() })]) {
    assert.deepEqual(readConsent(new Store({ [CONSENT_KEY]: raw }), NOW), NONE, raw);
  }
  assert.deepEqual(readConsent(null, NOW), NONE);
});

test('a choice saved in another tab applies here', () => {
  const s = site();
  s.serverSays(true);
  s.store.replace({ analytics: true, marketing: false });
  assert.equal(s.store.bannerOpen, false);
  assert.deepEqual(s.ga.loads, [GA_MEASUREMENT_ID]);
  assert.deepEqual(s.meta.loads, []);
});

test('installGtag: one script, the arguments object in dataLayer, the page address without its query', () => {
  const appended = [];
  const doc = { createElement: (tag) => ({ tag }), head: { appendChild: (el) => appended.push(el) } };
  const win = {};
  installGtag(win, doc, GA_MEASUREMENT_ID, { origin: 'https://www.rpforge.co', pathname: '/feedback' });
  installGtag(win, doc, GA_MEASUREMENT_ID, { origin: 'https://www.rpforge.co', pathname: '/feedback' });
  assert.equal(appended.length, 1);
  assert.equal(appended[0].src, `${GTAG_SCRIPT}?id=${GA_MEASUREMENT_ID}`);
  assert.equal(appended[0].async, true);
  assert.equal(win.dataLayer.length, 2);
  assert.ok(win.dataLayer.every((e) => Object.prototype.toString.call(e) === '[object Arguments]'),
    'gtag.js reads Arguments objects, not arrays');
  assert.deepEqual([...win.dataLayer[1]], ['config', GA_MEASUREMENT_ID, { page_location: 'https://www.rpforge.co/feedback' }]);
  assert.ok(isMeasurementId(GA_MEASUREMENT_ID));
  assert.ok(!isMeasurementId('UA-1-1'));
});

test('index.html no longer loads Google Analytics for everyone', () => {
  const html = read('../index.html');
  assert.ok(!html.includes('googletagmanager.com'));
  assert.ok(!/<script>\s*window\.dataLayer/.test(html));
  assert.ok(!html.includes(GA_MEASUREMENT_ID));
});

test('the banner: Accept all and Reject all side by side, the copy names what is on offer', () => {
  const src = read('../src/components/CookieConsent.tsx');
  assert.match(src, /className="btn-outline btn-sm" onClick=\{\(\) => acceptAll\(\)\}>Accept all</);
  assert.match(src, /className="btn-outline btn-sm" onClick=\{\(\) => rejectAll\(\)\}>Reject all</);
  assert.equal(bannerLead(['analytics']),
    'With your OK we use Google Analytics to count visits. Your prompts and scripts are never sent. Reject all and none of it loads.');
  assert.match(bannerLead(['analytics', 'marketing']), /Google Analytics to count visits, and Meta’s Pixel to see which of our ads work/);
  assert.match(CATEGORY_TEXT.analytics.text, /_ga/);
  assert.match(CATEGORY_TEXT.marketing.text, /_fbp and _fbc/);
});

test('the Privacy Policy says Google Analytics loads only with consent, with its cookies', () => {
  const legal = read('../src/pages/Legal.tsx');
  assert.ok(legal.includes('Google Analytics only if you accept Analytics in the cookie banner'));
  for (const name of gaCookies(GA_MEASUREMENT_ID)) assert.ok(legal.includes(name), name);
  assert.ok(legal.includes(`Your choice is kept in local storage (${CONSENT_KEY}) for 12 months`));
  assert.ok(legal.includes('Reject all'));
});
