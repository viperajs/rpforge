/** The Meta Pixel, behind the visitor's consent (2026-12-18). Pure: the
 * browser glue (lib/metaTracking.ts) hands PixelGate its storage, clock,
 * location and the two things it may do to the page — load the Pixel, call it
 * — so tests/metaPixel.test.mjs drives every rule with fakes.
 *
 * The rules (EU): nothing of Meta's loads, no cookie is set and no event goes
 * out before the visitor presses Accept in the cookie banner. Before a choice
 * events wait in a short queue (an email verified on the page the banner
 * shows on still counts once they accept); Reject drops them and anything
 * after. The server is the switch (GET /meta/config, META_TRACKING_ENABLED):
 * off there, nothing here runs and no banner shows. Pages that carry a secret
 * in their address (a reset link, the survey, email updates) or the admin
 * panel never send anything, nor does an address with such a parameter. The
 * Pixel's automatic events and its own SPA page views are switched off, so it
 * sends only the events this site names. */

export type Consent = 'granted' | 'denied' | null;

export const CONSENT_KEY = 'rpforge_cookie_consent';
export const CONSENT_VERSION = 1;
/** A choice is asked again after this long (regulators expect a renewal within ~13 months). */
export const CONSENT_MAX_AGE_MS = 365 * 24 * 3600 * 1000;
export const PURCHASES_KEY = 'rpforge_meta_purchases';
export const PIXEL_SCRIPT = 'https://connect.facebook.net/en_US/fbevents.js';
const MAX_QUEUE = 20;
const MAX_PURCHASES = 25;

/** Paths that never send an event: their addresses carry a secret, or they are the admin panel. */
export const BLOCKED_PATHS = ['/admin', '/reset-password', '/feedback', '/email-updates'];
/** Query parameters that hold a secret somewhere on the site (reset, survey, email links). */
export const PRIVATE_PARAMS = ['token', 't', 'stop', 'code'];

export interface KeyValueStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export const isPixelId = (value: string | undefined | null): value is string =>
  typeof value === 'string' && /^\d{5,32}$/.test(value);

/** The stored choice, or null when there is none, it is unreadable, of an
 * older version, or older than CONSENT_MAX_AGE_MS. */
export function readConsent(storage: KeyValueStorage | null, now: number): Consent {
  try {
    const raw = storage?.getItem(CONSENT_KEY);
    if (!raw) return null;
    const rec = JSON.parse(raw) as { v?: unknown; marketing?: unknown; at?: unknown };
    if (rec.v !== CONSENT_VERSION || typeof rec.marketing !== 'boolean' || typeof rec.at !== 'string') return null;
    const at = Date.parse(rec.at);
    if (!Number.isFinite(at) || now - at > CONSENT_MAX_AGE_MS || at - now > 24 * 3600 * 1000) return null;
    return rec.marketing ? 'granted' : 'denied';
  } catch {
    return null;
  }
}

export const consentRecord = (granted: boolean, now: number): string =>
  JSON.stringify({ v: CONSENT_VERSION, marketing: granted, at: new Date(now).toISOString() });

export function pageAllowed(pathname: string, search: string): boolean {
  if (BLOCKED_PATHS.some((p) => pathname === p || pathname.startsWith(`${p}/`))) return false;
  const params = new URLSearchParams(search);
  return !PRIVATE_PARAMS.some((k) => params.has(k));
}

/** True the first time `sessionId` is seen in this browser, and records it:
 * a reload of the success page never sends the purchase again. */
export function firstPurchase(storage: KeyValueStorage | null, sessionId: string): boolean {
  if (!sessionId) return false;
  let seen: string[] = [];
  try {
    const raw = storage?.getItem(PURCHASES_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    seen = Array.isArray(parsed) ? parsed.filter((s): s is string => typeof s === 'string') : [];
  } catch { /* unreadable: start over */ }
  if (seen.includes(sessionId)) return false;
  try {
    storage?.setItem(PURCHASES_KEY, JSON.stringify([...seen, sessionId].slice(-MAX_PURCHASES)));
  } catch { /* full or blocked: the event still goes once on this page */ }
  return true;
}

/** A cookie's value from `document.cookie` text. */
export function cookieValue(cookies: string, name: string): string | null {
  for (const part of (cookies || '').split(';')) {
    const at = part.indexOf('=');
    if (at > 0 && part.slice(0, at).trim() === name) {
      try { return decodeURIComponent(part.slice(at + 1).trim()); } catch { return null; }
    }
  }
  return null;
}

export type PixelParams = Record<string, string | number | boolean | string[]>;
type Queued = { name: string; params?: PixelParams; eventId?: string };

export interface PixelEnv {
  storage: KeyValueStorage | null;
  now(): number;
  location(): { pathname: string; search: string };
  /** Put the Pixel on the page, once (installPixel). */
  load(pixelId: string): void;
  /** window.fbq(...) */
  fbq(...args: unknown[]): void;
  /** After a withdrawal: tell the Pixel and delete its cookies. */
  revoke(): void;
}

/** What the page may do with the Pixel, from the switch and the visitor's choice. */
export class PixelGate {
  readonly configured: boolean;
  /** The server's answer: null until it comes, then on or off. */
  enabled: boolean | null = null;
  consent: Consent;
  loaded = false;
  /** The banner was opened again from "Cookie settings". */
  reopened = false;
  /** Consent was withdrawn after the Pixel loaded: a new yes must grant it again. */
  private revoked = false;
  readonly pixelId: string;
  private env: PixelEnv;
  private queue: Queued[] = [];
  private listeners = new Set<() => void>();

  constructor(pixelId: string, env: PixelEnv) {
    this.pixelId = pixelId;
    this.env = env;
    this.configured = isPixelId(pixelId);
    this.consent = this.configured ? readConsent(env.storage, env.now()) : null;
  }

  subscribe(fn: () => void): () => void {
    this.listeners.add(fn);
    return () => { this.listeners.delete(fn); };
  }

  private changed() { for (const fn of this.listeners) fn(); }

  /** The banner is up: the switch is on, and no choice yet (or asked again). */
  get bannerOpen(): boolean {
    return this.configured && this.enabled === true && (this.consent === null || this.reopened);
  }

  /** Events go out (now or once the Pixel is in). */
  get active(): boolean {
    return this.configured && this.enabled === true && this.consent === 'granted';
  }

  /** An event could still go out on this page: on, and not refused. */
  get open(): boolean {
    return this.configured && this.enabled !== false && this.consent !== 'denied';
  }

  setEnabled(on: boolean) {
    if (!this.configured) return;
    this.enabled = on;
    if (!on) this.queue = [];
    else if (this.consent === 'granted') this.start();
    this.changed();
  }

  choose(granted: boolean) {
    if (!this.configured) return;
    try { this.env.storage?.setItem(CONSENT_KEY, consentRecord(granted, this.env.now())); } catch { /* blocked */ }
    const was = this.consent;
    this.consent = granted ? 'granted' : 'denied';
    this.reopened = false;
    if (granted) {
      if (this.enabled) this.start();
    } else {
      this.queue = [];
      if (was === 'granted' && this.loaded) {
        this.env.revoke();
        this.revoked = true;
      }
    }
    this.changed();
  }

  reopen() {
    if (!this.configured || this.enabled !== true) return;
    this.reopened = true;
    this.changed();
  }

  track(name: string, params?: PixelParams, eventId?: string) {
    if (!this.open) return;
    const { pathname, search } = this.env.location();
    if (!pageAllowed(pathname, search)) return;
    if (!this.active) {
      // A page view waits only for the page the visitor is on.
      if (name === 'PageView') this.queue = this.queue.filter((q) => q.name !== 'PageView');
      if (this.queue.length < MAX_QUEUE) this.queue.push({ name, params, eventId });
      return;
    }
    this.ready();
    this.send({ name, params, eventId });
  }

  pageView() { this.track('PageView'); }

  /** Consent and the switch are both there: load the Pixel and send what
   * waited — but only on a page that may send. On the admin panel or a page
   * with a private link the script is not even put on the page; it loads on
   * the next page that may send, and what waited is dropped. */
  private start() {
    const { pathname, search } = this.env.location();
    const waiting = this.queue;
    this.queue = [];
    if (!pageAllowed(pathname, search)) return;
    this.ready();
    for (const q of waiting) this.send(q);
  }

  private ready() {
    if (!this.loaded) {
      this.env.load(this.pixelId);
      this.loaded = true;
    } else if (this.revoked) {
      this.env.fbq('consent', 'grant');
      this.revoked = false;
    }
  }

  private send({ name, params, eventId }: Queued) {
    if (eventId) this.env.fbq('track', name, params ?? {}, { eventID: eventId });
    else if (params) this.env.fbq('track', name, params);
    else this.env.fbq('track', name);
  }
}

type FbqStub = ((...args: unknown[]) => void) & {
  callMethod?: (...args: unknown[]) => void;
  queue: unknown[][];
  push: unknown;
  loaded: boolean;
  version: string;
  disablePushState: boolean;
  allowDuplicatePageViews: boolean;
};

/** Meta's base code, without an inline script (the site's CSP runs none it
 * hasn't hashed): the fbq queue, the script tag, then automatic events and
 * the Pixel's own SPA page views off before init, which sends nothing. */
export function installPixel(win: Record<string, unknown>, doc: Document, pixelId: string): void {
  if (win.fbq) return;
  const fbq = function (...args: unknown[]) {
    if (fbq.callMethod) fbq.callMethod(...args);
    else fbq.queue.push(args);
  } as FbqStub;
  fbq.push = fbq;
  fbq.loaded = true;
  fbq.version = '2.0';
  fbq.queue = [];
  fbq.disablePushState = true;          // this site sends PageView on each route itself
  fbq.allowDuplicatePageViews = true;   // ...also on a route seen before
  win.fbq = fbq;
  if (!win._fbq) win._fbq = fbq;
  const script = doc.createElement('script');
  script.async = true;
  script.src = PIXEL_SCRIPT;
  doc.head.appendChild(script);
  fbq('set', 'autoConfig', false, pixelId);
  fbq('init', pixelId);
}
