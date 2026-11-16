import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  DEVICE_COOKIE, DEVICE_COOKIE_MAX_AGE, DEVICE_HEADER, DEVICE_STORAGE_KEY,
  deviceCookie, ensureDeviceId, isDeviceId, readCookie,
} from '../src/lib/device.ts';

const SECURITY_PY = readFileSync(new URL('../../backend/security.py', import.meta.url), 'utf8');

class Store {
  constructor(entries = {}) { this.m = new Map(Object.entries(entries)); }
  getItem(k) { return this.m.has(k) ? this.m.get(k) : null; }
  setItem(k, v) { this.m.set(k, String(v)); }
}

class Jar {
  constructor(value = '') { this.value = value; this.sets = []; }
  get() { return this.value; }
  set(line) { this.sets.push(line); this.value = line.split(';')[0]; }
}

const ID = '3f2b8a6e-1c4d-4e8f-9a7b-0c1d2e3f4a5b';
const OTHER = '9e9e9e9e-1111-4222-8333-444444444444';

test('a new browser gets one random id, kept in storage and in a cookie', () => {
  const storage = new Store();
  const cookie = new Jar();
  let made = 0;
  const id = ensureDeviceId({ storage, cookie, random: () => { made += 1; return ID; }, secure: true });
  assert.equal(id, ID);
  assert.equal(made, 1);
  assert.equal(storage.getItem(DEVICE_STORAGE_KEY), ID);
  assert.equal(readCookie(cookie.get(), DEVICE_COOKIE), ID);
  // The next call reads it back and makes nothing.
  assert.equal(ensureDeviceId({ storage, cookie, random: () => { made += 1; return OTHER; }, secure: true }), ID);
  assert.equal(made, 1);
});

test('either copy restores the other', () => {
  const fromCookie = new Store();
  const jar = new Jar(`theme=dark; ${DEVICE_COOKIE}=${ID}`);
  assert.equal(ensureDeviceId({ storage: fromCookie, cookie: jar, random: () => OTHER }), ID);
  assert.equal(fromCookie.getItem(DEVICE_STORAGE_KEY), ID);

  const emptyJar = new Jar('');
  assert.equal(ensureDeviceId({ storage: new Store({ [DEVICE_STORAGE_KEY]: ID }), cookie: emptyJar, random: () => OTHER }), ID);
  assert.equal(readCookie(emptyJar.get(), DEVICE_COOKIE), ID);
});

test('a damaged stored value is replaced', () => {
  const storage = new Store({ [DEVICE_STORAGE_KEY]: '<script>' });
  assert.equal(ensureDeviceId({ storage, cookie: new Jar(), random: () => OTHER }), OTHER);
  assert.equal(storage.getItem(DEVICE_STORAGE_KEY), OTHER);
});

test('storage or cookies that throw never break the page', () => {
  const throwing = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); } };
  const badJar = { get() { throw new Error('blocked'); }, set() { throw new Error('blocked'); } };
  assert.equal(ensureDeviceId({ storage: throwing, cookie: badJar, random: () => ID }), ID);
  assert.equal(ensureDeviceId({ storage: null, cookie: null, random: () => ID }), ID);
  // No way to make a good id: no header rather than a bad one.
  assert.equal(ensureDeviceId({ storage: null, cookie: null, random: () => 'x' }), null);
});

test('the cookie is first-party, long-lived, Lax, and Secure on https', () => {
  const line = deviceCookie(ID, true);
  assert.match(line, new RegExp(`^${DEVICE_COOKIE}=${ID}; `));
  assert.match(line, /; Path=\//);
  assert.match(line, new RegExp(`; Max-Age=${DEVICE_COOKIE_MAX_AGE}`));
  assert.match(line, /; SameSite=Lax/);
  assert.match(line, /; Secure$/);
  assert.doesNotMatch(deviceCookie(ID, false), /Secure/);
  assert.doesNotMatch(line, /Domain=/i);
  assert.equal(DEVICE_COOKIE_MAX_AGE, 60 * 60 * 24 * 730);
});

test('readCookie finds the exact name only', () => {
  assert.equal(readCookie(`x${DEVICE_COOKIE}=nope; ${DEVICE_COOKIE}=${ID}`, DEVICE_COOKIE), ID);
  assert.equal(readCookie('', DEVICE_COOKIE), null);
  assert.equal(readCookie(`${DEVICE_COOKIE}=`, DEVICE_COOKIE), null);
});

test('the id rule and the header match what the server accepts', () => {
  assert.ok(isDeviceId(ID));
  for (const bad of ['', 'short', 'x'.repeat(65), 'has space 1234567890123', 'éééééééééééééééé']) {
    assert.equal(isDeviceId(bad), false, bad);
  }
  assert.match(SECURITY_PY, /_DEVICE_ID_RE = re\.compile\(r"\[A-Za-z0-9_-\]\{16,64\}"\)/);
  assert.equal(DEVICE_HEADER, 'X-Device-Id');
  assert.match(SECURITY_PY, /DEVICE_HEADER = "x-device-id"/);
});

test('the Privacy Policy names the id, where it is kept and for how long', () => {
  const legal = readFileSync(new URL('../src/pages/Legal.tsx', import.meta.url), 'utf8');
  assert.ok(legal.includes(`random device identifier (${DEVICE_STORAGE_KEY}) in local storage and in a first-party cookie of the same name until you clear your browser data for this site (the cookie is set for two years and renewed from local storage)`));
  assert.equal(DEVICE_COOKIE, DEVICE_STORAGE_KEY);
  assert.equal(DEVICE_COOKIE_MAX_AGE / (60 * 60 * 24 * 365), 2);
  assert.ok(legal.includes('it is sent to our server only when you sign up, sign in or confirm your email'));
});
