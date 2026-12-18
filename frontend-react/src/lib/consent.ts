/** The cookie choice (2026-12-18): two categories, asked in one banner
 * (components/CookieConsent.tsx). Pure — the browser glue
 * (lib/cookieConsent.ts) hands ConsentStore its storage and clock, so
 * tests/consent.test.mjs drives every rule with fakes.
 *
 *  - analytics: Google Analytics (lib/analytics.ts). Offered whenever the
 *    build has a measurement id.
 *  - marketing: Meta's Pixel and the purchase events the server sends Meta
 *    (lib/metaPixel.ts, backend meta_tracking.py). Offered only while the
 *    server's switch is on (GET /meta/config) in a build with a Pixel id.
 *
 * Nothing in a category loads before the visitor says yes to it; "Reject all"
 * is as easy as "Accept all" and loads nothing. A category the banner did not
 * show is never answered for the visitor: it stays unasked (null), and the
 * banner asks again once it is offered. */

export type Category = 'analytics' | 'marketing';
/** null: not asked yet (or the category was not on offer when they chose). */
export type Choice = boolean | null;
export interface ConsentState { analytics: Choice; marketing: Choice }

export const CONSENT_KEY = 'rpforge_cookie_consent';
/** 2: the two categories (1 was marketing alone, before Google Analytics asked). */
export const CONSENT_VERSION = 2;
/** A choice is asked again after this long (regulators expect a renewal within ~13 months). */
export const CONSENT_MAX_AGE_MS = 365 * 24 * 3600 * 1000;
/** How long the banner waits for the server to say whether Meta is on before
 * it asks about analytics alone (a cold API takes 20–30 s to wake). */
export const MARKETING_WAIT_MS = 4000;

export const NONE: ConsentState = { analytics: null, marketing: null };

/** What each category does, in the banner's own words (lib/consent.ts). */
export const CATEGORY_TEXT: Record<Category, { title: string; text: string }> = {
  analytics: {
    title: 'Analytics',
    text: 'Google Analytics: counts visits and how people find this site. It sets Google’s _ga cookies.',
  },
  marketing: {
    title: 'Marketing',
    text: 'Meta’s Pixel: tells Meta which pages you open here and when you buy credits, so we can see which of our ads work. It sets Meta’s _fbp and _fbc cookies.',
  },
};

/** The banner's first sentence for what is on offer. */
export function bannerLead(offered: Category[]): string {
  const what = offered.map((c) => (c === 'analytics' ? 'Google Analytics to count visits' : 'Meta’s Pixel to see which of our ads work'));
  return `With your OK we use ${what.join(', and ')}. Your prompts and scripts are never sent. Reject all and none of it loads.`;
}

export interface KeyValueStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

const choice = (v: unknown): Choice | undefined => (v === true || v === false || v === null ? v : undefined);

/** The stored choice, or NONE when there is none, it is unreadable, of
 * another version, or older than CONSENT_MAX_AGE_MS. */
export function readConsent(storage: KeyValueStorage | null, now: number): ConsentState {
  try {
    const raw = storage?.getItem(CONSENT_KEY);
    if (!raw) return NONE;
    const rec = JSON.parse(raw) as { v?: unknown; analytics?: unknown; marketing?: unknown; at?: unknown };
    const analytics = choice(rec.analytics);
    const marketing = choice(rec.marketing);
    if (rec.v !== CONSENT_VERSION || analytics === undefined || marketing === undefined || typeof rec.at !== 'string') {
      return NONE;
    }
    const at = Date.parse(rec.at);
    if (!Number.isFinite(at) || now - at > CONSENT_MAX_AGE_MS || at - now > 24 * 3600 * 1000) return NONE;
    return { analytics, marketing };
  } catch {
    return NONE;
  }
}

export const consentRecord = (state: ConsentState, now: number): string =>
  JSON.stringify({ v: CONSENT_VERSION, analytics: state.analytics, marketing: state.marketing, at: new Date(now).toISOString() });

export interface ConsentEnv {
  storage: KeyValueStorage | null;
  now(): number;
}

/** Whether marketing is on offer: unknown until the server answers. */
export type Offer = 'unknown' | 'on' | 'off';

export class ConsentStore {
  state: ConsentState;
  /** Google Analytics is in this build. */
  readonly analyticsOffered: boolean;
  marketing: Offer;
  /** The banner stopped waiting for the server's answer about marketing. */
  waitedOut = false;
  /** The banner was opened again from "Cookie settings". */
  reopened = false;
  private env: ConsentEnv;
  private listeners = new Set<() => void>();

  /** `marketingConfigured`: the build has a Pixel id (else marketing is off for good). */
  constructor(env: ConsentEnv, { analytics, marketingConfigured }: { analytics: boolean; marketingConfigured: boolean }) {
    this.env = env;
    this.analyticsOffered = analytics;
    this.marketing = marketingConfigured ? 'unknown' : 'off';
    this.state = readConsent(env.storage, env.now());
  }

  subscribe(fn: () => void): () => void {
    this.listeners.add(fn);
    return () => { this.listeners.delete(fn); };
  }

  private changed() { for (const fn of this.listeners) fn(); }

  /** The categories the banner shows right now. */
  get offered(): Category[] {
    const out: Category[] = [];
    if (this.analyticsOffered) out.push('analytics');
    if (this.marketing === 'on') out.push('marketing');
    return out;
  }

  /** Anything to ask about at all (the footer's "Cookie settings"). */
  get hasChoices(): boolean {
    return this.offered.length > 0;
  }

  get bannerOpen(): boolean {
    if (!this.hasChoices) return false;
    if (this.reopened) return true;
    // Ask once, with everything on offer: wait a moment for the server's answer about Meta.
    if (this.marketing === 'unknown' && !this.waitedOut) return false;
    return this.offered.some((c) => this.state[c] === null);
  }

  setMarketingOffer(on: boolean) {
    if (this.marketing === 'off' && !on) return;
    this.marketing = on ? 'on' : 'off';
    this.changed();
  }

  stopWaiting() {
    if (this.waitedOut) return;
    this.waitedOut = true;
    this.changed();
  }

  /** Save an answer for the categories on offer; one not on offer keeps its value. */
  choose(answer: Partial<Record<Category, boolean>>) {
    const next = { ...this.state };
    for (const c of this.offered) {
      if (typeof answer[c] === 'boolean') next[c] = answer[c] as boolean;
    }
    this.state = next;
    this.reopened = false;
    try { this.env.storage?.setItem(CONSENT_KEY, consentRecord(next, this.env.now())); } catch { /* blocked */ }
    this.changed();
  }

  acceptAll() { this.choose({ analytics: true, marketing: true }); }
  rejectAll() { this.choose({ analytics: false, marketing: false }); }

  reopen() {
    if (!this.hasChoices) return;
    this.reopened = true;
    this.changed();
  }

  /** The choice saved in another tab of this site. */
  replace(state: ConsentState) {
    this.state = state;
    this.reopened = false;
    this.changed();
  }

  /** Close the reopened banner without changing anything. */
  close() {
    if (!this.reopened) return;
    this.reopened = false;
    this.changed();
  }
}
