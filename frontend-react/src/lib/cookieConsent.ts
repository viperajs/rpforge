/** The cookie choice on the real page (2026-12-18): lib/consent.ts's store,
 * wired to Google Analytics (lib/analytics.ts) and Meta's Pixel
 * (lib/metaTracking.ts). Every change of the choice — at start from storage,
 * from the banner, or from another tab — goes to both gates, so a category
 * loads the moment it is accepted and stops the moment it is withdrawn. */
import { useSyncExternalStore } from 'react';
import { apiFetch } from './api';
import { AnalyticsGate, GA_MEASUREMENT_ID, installGtag } from './analytics';
import { CONSENT_KEY, ConsentStore, MARKETING_WAIT_MS, readConsent, type Category, type ConsentState } from './consent';
import { asConsent } from './metaPixel';
import { deleteCookies, pixelGate, storage } from './metaTracking';

let store: ConsentStore | null = null;
let analytics: AnalyticsGate | null = null;

function analyticsGate(): AnalyticsGate {
  if (!analytics) {
    analytics = new AnalyticsGate(GA_MEASUREMENT_ID, {
      load: (id) => installGtag(window as unknown as Record<string, unknown>, document, id,
        { origin: window.location.origin, pathname: window.location.pathname }),
      disable: (id, off) => { (window as unknown as Record<string, unknown>)[`ga-disable-${id}`] = off; },
      deleteCookies,
    });
  }
  return analytics;
}

function apply(state: ConsentState) {
  analyticsGate().setConsent(state.analytics);
  pixelGate()?.setConsent(asConsent(state.marketing));
}

/** The page's one store; null outside a browser (the prerender). */
export function consentStore(): ConsentStore | null {
  if (typeof window === 'undefined') return null;
  if (!store) {
    const s = new ConsentStore({ storage: storage(), now: () => Date.now() }, {
      analytics: analyticsGate().configured,
      marketingConfigured: Boolean(pixelGate()?.configured),
    });
    store = s;
    s.subscribe(() => apply(s.state));
    apply(s.state);
    // A choice made in another tab of this site.
    window.addEventListener('storage', (e) => {
      if (e.key !== CONSENT_KEY) return;
      s.replace(readConsent(storage(), Date.now()));
    });
  }
  return store;
}

let started = false;

/** Reads the choice and applies it, and — in a build with a Pixel id — asks
 * the server once whether Meta tracking is on. The banner waits for that
 * answer at most MARKETING_WAIT_MS before asking about analytics alone. */
export function startTracking(): void {
  const s = consentStore();
  if (!s || started) return;
  started = true;
  const g = pixelGate();
  if (!g?.configured) return;
  const timer = window.setTimeout(() => s.stopWaiting(), MARKETING_WAIT_MS);
  const answer = (on: boolean) => {
    window.clearTimeout(timer);
    g.setEnabled(on);
    s.setMarketingOffer(on);
  };
  apiFetch<{ enabled?: boolean }>('/meta/config')
    .then((r) => answer(r?.enabled === true))
    .catch(() => answer(false));
}

export interface ConsentView {
  bannerOpen: boolean;
  reopened: boolean;
  hasChoices: boolean;
  offered: Category[];
  state: ConsentState;
}

const CLOSED: ConsentView = { bannerOpen: false, reopened: false, hasChoices: false, offered: [], state: { analytics: null, marketing: null } };
let lastKey = '';
let lastView = CLOSED;

const subscribe = (fn: () => void) => consentStore()?.subscribe(fn) ?? (() => {});
const snapshot = (): ConsentView => {
  const s = consentStore();
  if (!s) return CLOSED;
  const view: ConsentView = { bannerOpen: s.bannerOpen, reopened: s.reopened, hasChoices: s.hasChoices,
    offered: s.offered, state: s.state };
  const key = JSON.stringify(view);
  if (key !== lastKey) { lastKey = key; lastView = view; }
  return lastView;
};

/** Re-renders on every change of the choice or of what is on offer. */
export function useConsent(): ConsentView {
  return useSyncExternalStore(subscribe, snapshot, () => CLOSED);
}

export const acceptAll = () => consentStore()?.acceptAll();
export const rejectAll = () => consentStore()?.rejectAll();
export const saveChoices = (answer: Partial<Record<Category, boolean>>) => consentStore()?.choose(answer);
export const openCookieSettings = () => consentStore()?.reopen();
export const closeCookieSettings = () => consentStore()?.close();
