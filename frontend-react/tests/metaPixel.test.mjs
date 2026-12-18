import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  CONSENT_KEY, CONSENT_MAX_AGE_MS, PIXEL_SCRIPT, PixelGate, consentRecord, cookieValue, firstPurchase,
  installPixel, isPixelId, pageAllowed, readConsent,
} from '../src/lib/metaPixel.ts';
import { buildCsp } from '../csp.ts';

const PIXEL = '1234567890123456';
const NOW = Date.parse('2026-12-18T12:00:00Z');

class Store {
  constructor(entries = {}) { this.m = new Map(Object.entries(entries)); }
  getItem(k) { return this.m.has(k) ? this.m.get(k) : null; }
  setItem(k, v) { this.m.set(k, String(v)); }
}

/** A page: what the gate loaded, every fbq call, and the address it is on. */
function page({ storage = new Store(), path = '/', search = '' } = {}) {
  const env = {
    storage,
    loads: [],
    calls: [],
    revoked: 0,
    path,
    search,
    now: () => NOW,
    location: () => ({ pathname: env.path, search: env.search }),
    load: (id) => env.loads.push(id),
    fbq: (...args) => env.calls.push(args),
    revoke: () => { env.revoked += 1; },
  };
  return env;
}

const tracked = (env) => env.calls.filter((c) => c[0] === 'track').map((c) => c[1]);

test('a build without a Pixel id is off: nothing loads, no banner, whatever the server says', () => {
  for (const id of ['', 'abc', '12', '1234/../x']) {
    const env = page();
    const gate = new PixelGate(id, env);
    gate.setEnabled(true);
    gate.choose(true);
    gate.track('PageView');
    assert.equal(gate.configured, false, id);
    assert.equal(gate.bannerOpen, false);
    assert.deepEqual(env.loads, []);
    assert.deepEqual(env.calls, []);
    assert.equal(env.storage.getItem(CONSENT_KEY), null);
  }
  assert.ok(isPixelId(PIXEL));
});

test('not loaded before consent, loaded after: queued events go out once accepted', () => {
  const env = page({ path: '/pricing' });
  const gate = new PixelGate(PIXEL, env);
  gate.pageView();
  gate.track('ViewContent', { content_name: 'Pricing' });
  assert.equal(gate.bannerOpen, false);              // the server hasn't answered yet
  gate.setEnabled(true);
  assert.equal(gate.bannerOpen, true);
  assert.deepEqual(env.loads, []);                   // the banner is up, nothing of Meta's
  assert.deepEqual(env.calls, []);
  gate.choose(true);
  assert.deepEqual(env.loads, [PIXEL]);
  assert.deepEqual(tracked(env), ['PageView', 'ViewContent']);
  assert.equal(gate.bannerOpen, false);
  gate.track('InitiateCheckout', { value: 4.99, currency: 'EUR' });
  assert.deepEqual(env.calls.at(-1), ['track', 'InitiateCheckout', { value: 4.99, currency: 'EUR' }]);
  assert.deepEqual(env.loads, [PIXEL]);              // loaded once
});

test('rejected: nothing loads and nothing is kept, now or later', () => {
  const env = page();
  const gate = new PixelGate(PIXEL, env);
  gate.setEnabled(true);
  gate.pageView();
  gate.choose(false);
  gate.pageView();
  gate.track('Purchase', { value: 4.99 }, 'cs_x');
  assert.deepEqual(env.loads, []);
  assert.deepEqual(env.calls, []);
  assert.equal(readConsent(env.storage, NOW), 'denied');
});

test('the server is the switch: off there, no banner and nothing loads even with an earlier yes', () => {
  const storage = new Store({ [CONSENT_KEY]: consentRecord(true, NOW - 1000) });
  const env = page({ storage });
  const gate = new PixelGate(PIXEL, env);
  gate.pageView();
  gate.setEnabled(false);
  assert.equal(gate.bannerOpen, false);
  gate.pageView();
  assert.deepEqual(env.loads, []);
  assert.deepEqual(env.calls, []);
});

test('an earlier yes loads the Pixel as soon as the server says on, without asking again', () => {
  const storage = new Store({ [CONSENT_KEY]: consentRecord(true, NOW - 1000) });
  const env = page({ storage });
  const gate = new PixelGate(PIXEL, env);
  gate.pageView();
  gate.setEnabled(true);
  assert.equal(gate.bannerOpen, false);
  assert.deepEqual(env.loads, [PIXEL]);
  assert.deepEqual(tracked(env), ['PageView']);
});

test('only the latest page view waits for the choice', () => {
  const env = page();
  const gate = new PixelGate(PIXEL, env);
  gate.setEnabled(true);
  gate.pageView();
  env.path = '/pricing';
  gate.pageView();
  gate.choose(true);
  assert.deepEqual(tracked(env), ['PageView']);
});

test('withdrawing consent revokes it and stops every event after', () => {
  const env = page();
  const gate = new PixelGate(PIXEL, env);
  gate.setEnabled(true);
  gate.choose(true);
  gate.reopen();
  assert.equal(gate.bannerOpen, true);
  gate.choose(false);
  assert.equal(env.revoked, 1);
  const before = env.calls.length;
  gate.pageView();
  assert.equal(env.calls.length, before);
});

test('a choice expires after a year and an unreadable or old-version one asks again', () => {
  assert.equal(readConsent(new Store({ [CONSENT_KEY]: consentRecord(true, NOW - CONSENT_MAX_AGE_MS - 1) }), NOW), null);
  assert.equal(readConsent(new Store({ [CONSENT_KEY]: consentRecord(false, NOW - 1000) }), NOW), 'denied');
  for (const raw of ['{', '"yes"', JSON.stringify({ v: 0, marketing: true, at: new Date(NOW).toISOString() }),
    JSON.stringify({ v: 1, marketing: 'yes', at: new Date(NOW).toISOString() })]) {
    assert.equal(readConsent(new Store({ [CONSENT_KEY]: raw }), NOW), null, raw);
  }
  assert.equal(readConsent(null, NOW), null);
});

test('pages with a secret in their address, and the admin panel, never send anything', () => {
  for (const [path, search] of [['/reset-password', ''], ['/feedback', '?t=abc'], ['/email-updates', ''],
    ['/admin', '?tab=users'], ['/admin/abuse', ''], ['/verify-email', '?token=abc'], ['/', '?stop=x']]) {
    assert.equal(pageAllowed(path, search), false, path + search);
    const env = page({ path, search, storage: new Store({ [CONSENT_KEY]: consentRecord(true, NOW) }) });
    const gate = new PixelGate(PIXEL, env);
    gate.setEnabled(true);
    gate.pageView();
    assert.deepEqual(tracked(env), [], path);
  }
  assert.equal(pageAllowed('/verify-email', ''), true);
  assert.equal(pageAllowed('/pricing', '?success=1&session_id=cs_x'), true);
  assert.equal(pageAllowed('/scriptforge', '?c=12'), true);
});

test('Purchase fires once with the session id as its event id', () => {
  const storage = new Store({ [CONSENT_KEY]: consentRecord(true, NOW) });
  const env = page({ storage, path: '/pricing' });
  const gate = new PixelGate(PIXEL, env);
  gate.setEnabled(true);
  const purchase = () => {
    if (firstPurchase(storage, 'cs_live_abc')) gate.track('Purchase', { value: 4.99, currency: 'EUR' }, 'cs_live_abc');
  };
  purchase();
  purchase();                                        // the status poll answers again
  const again = new PixelGate(PIXEL, page({ storage, path: '/pricing' }));   // a reload
  again.setEnabled(true);
  assert.equal(firstPurchase(storage, 'cs_live_abc'), false);
  const purchases = env.calls.filter((c) => c[1] === 'Purchase');
  assert.deepEqual(purchases, [['track', 'Purchase', { value: 4.99, currency: 'EUR' }, { eventID: 'cs_live_abc' }]]);
  assert.equal(firstPurchase(storage, 'cs_live_other'), true);
  assert.equal(firstPurchase(storage, ''), false);
});

test('cookie values', () => {
  const jar = 'a=1; _fbp=fb.1.1734500000000.1234567890; _fbc=fb.1.1734500000000.IwAR2abc';
  assert.equal(cookieValue(jar, '_fbp'), 'fb.1.1734500000000.1234567890');
  assert.equal(cookieValue(jar, '_fbc'), 'fb.1.1734500000000.IwAR2abc');
  assert.equal(cookieValue(jar, '_fb'), null);
  assert.equal(cookieValue('', '_fbp'), null);
});

test('installPixel: the script once, automatic events and its own page views off, init sends nothing', () => {
  const appended = [];
  const doc = {
    createElement: (tag) => ({ tag }),
    head: { appendChild: (el) => appended.push(el) },
  };
  const win = {};
  installPixel(win, doc, PIXEL);
  installPixel(win, doc, PIXEL);
  assert.equal(appended.length, 1);
  assert.equal(appended[0].src, PIXEL_SCRIPT);
  assert.equal(appended[0].async, true);
  assert.equal(win.fbq.disablePushState, true);
  assert.deepEqual(win.fbq.queue, [['set', 'autoConfig', false, PIXEL], ['init', PIXEL]]);
});

const directives = (csp) => Object.fromEntries(csp.split(';').map((d) => {
  const [name, ...values] = d.trim().split(/\s+/);
  return [name, values];
}));

test("CSP: Meta's hosts only in a build with a Pixel id", () => {
  const off = buildCsp({ apiOrigin: 'https://api.example.com', inlineScripts: [] });
  assert.ok(!off.includes('facebook'));
  const on = directives(buildCsp({ apiOrigin: 'https://api.example.com', inlineScripts: [], metaPixel: true }));
  assert.ok(on['script-src'].includes('https://connect.facebook.net'));
  assert.ok(on['img-src'].includes('https://www.facebook.com'));
  assert.ok(on['connect-src'].includes('https://www.facebook.com'));
  assert.ok(!on['script-src'].includes("'unsafe-inline'"));
  assert.ok(!on['script-src'].includes("'unsafe-eval'"));
});

test('the checkout requests carry the tracking fields, and the success page sends the Purchase', () => {
  const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8');
  for (const p of ['../src/pages/Pricing.tsx', '../src/pages/PricingV2.tsx']) {
    const src = read(p);
    assert.equal(src.match(/\.\.\.checkoutTracking\(\)/g)?.length, 1, p);
    assert.equal(src.match(/metaTrack\('InitiateCheckout'/g)?.length, 2, p);
  }
  assert.match(read('../src/lib/subscriptionApi.ts'), /\.\.\.checkoutTracking\(\)/);
  const ret = read('../src/lib/checkoutReturn.ts');
  assert.match(ret, /metaPurchase\(sessionId, p\.amount, p\.currency, 'pack'\)/);
  assert.match(ret, /metaPurchase\(sessionId, s\.amount, s\.currency, 'subscription'\)/);
});

test('the Privacy Policy names the consent key, its lifetime and Cookie settings', () => {
  const legal = readFileSync(new URL('../src/pages/Legal.tsx', import.meta.url), 'utf8');
  assert.ok(legal.includes(`Your choice is kept in local storage (${CONSENT_KEY}) for 12 months`));
  assert.equal(CONSENT_MAX_AGE_MS, 365 * 24 * 3600 * 1000);   // the policy's 12 months
  assert.ok(legal.includes('Cookie settings at the bottom of every page'));
  const footer = readFileSync(new URL('../src/components/Footer.tsx', import.meta.url), 'utf8');
  assert.ok(footer.includes('>Cookie settings</button>'));
});

test('a yes after a withdrawal grants consent again, without a second script', () => {
  const env = page();
  const gate = new PixelGate(PIXEL, env);
  gate.setEnabled(true);
  gate.choose(true);
  gate.reopen();
  gate.choose(false);
  gate.reopen();
  gate.choose(true);
  assert.deepEqual(env.loads, [PIXEL]);
  assert.deepEqual(env.calls.filter((c) => c[0] === 'consent'), [['consent', 'grant']]);
  gate.pageView();
  assert.deepEqual(env.calls.at(-1), ['track', 'PageView']);
});

test('on the admin panel or a private link the Pixel is not even loaded; it loads on the next page that may send', () => {
  const storage = new Store({ [CONSENT_KEY]: consentRecord(true, NOW) });
  const env = page({ storage, path: '/admin', search: '?tab=overview' });
  const gate = new PixelGate(PIXEL, env);
  gate.setEnabled(true);
  gate.pageView();
  assert.deepEqual(env.loads, []);
  env.path = '/reset-password'; env.search = '?token=abc';
  gate.pageView();
  assert.deepEqual(env.loads, []);
  env.path = '/pricing'; env.search = '';
  gate.pageView();
  assert.deepEqual(env.loads, [PIXEL]);
  assert.deepEqual(tracked(env), ['PageView']);
});
