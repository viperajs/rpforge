/** The Meta Pixel in the browser (2026-12-18): lib/metaPixel.ts's rules on the
 * real page. Off unless the build has VITE_META_PIXEL_ID and the server's
 * GET /meta/config says on (META_TRACKING_ENABLED, the one switch for both
 * sides). Then the cookie banner (components/ConsentBanner.tsx) asks first.
 *
 * Events: PageView on every route (components/MetaPixel.tsx), ViewContent on
 * /pricing, InitiateCheckout when a card checkout starts, CompleteRegistration
 * when an email is verified (or a Google sign-up), Purchase on the success
 * page with event_id = the Stripe Checkout Session id — the id the server's
 * Conversions API event carries, so Meta counts the purchase once.
 * `checkoutTracking()` goes into every checkout request: the choice, and with
 * consent the Pixel's _fbp / _fbc cookies and the page, for that server event. */
import { useSyncExternalStore } from 'react';
import { apiFetch } from './api';
import { cookieValue, firstPurchase, installPixel, PixelGate, type KeyValueStorage, type PixelParams } from './metaPixel';

// `?.`: node's test runner imports this file without Vite's env.
export const META_PIXEL_ID = ((import.meta.env?.VITE_META_PIXEL_ID as string | undefined) ?? '').trim();

const PIXEL_COOKIES = ['_fbp', '_fbc'];

function storage(): KeyValueStorage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

/** Deletes the Pixel's cookies on this host and the domains above it (the
 * Pixel sets them on the top-level domain it can). */
function deletePixelCookies() {
  const parts = window.location.hostname.split('.');
  const domains = [''];
  for (let i = 0; i < parts.length - 1; i += 1) domains.push(`; domain=.${parts.slice(i).join('.')}`);
  for (const name of PIXEL_COOKIES) {
    for (const domain of domains) document.cookie = `${name}=; Max-Age=0; path=/${domain}`;
  }
}

let gate: PixelGate | null = null;

/** The page's one gate; null outside a browser (the prerender). */
export function pixelGate(): PixelGate | null {
  if (typeof window === 'undefined') return null;
  if (!gate) {
    gate = new PixelGate(META_PIXEL_ID, {
      storage: storage(),
      now: () => Date.now(),
      location: () => ({ pathname: window.location.pathname, search: window.location.search }),
      load: (id) => installPixel(window as unknown as Record<string, unknown>, document, id),
      fbq: (...args) => (window as unknown as { fbq?: (...a: unknown[]) => void }).fbq?.(...args),
      revoke: () => {
        (window as unknown as { fbq?: (...a: unknown[]) => void }).fbq?.('consent', 'revoke');
        deletePixelCookies();
      },
    });
  }
  return gate;
}

let asked = false;

/** Asks the server once whether tracking is on. Without a Pixel id in the
 * build nothing is asked and nothing ever loads. */
export function startMetaTracking(): void {
  const g = pixelGate();
  if (!g?.configured || asked) return;
  asked = true;
  apiFetch<{ enabled?: boolean }>('/meta/config')
    .then((r) => g.setEnabled(r?.enabled === true))
    .catch(() => g.setEnabled(false));
}

export function metaTrack(name: string, params?: PixelParams, eventId?: string): void {
  pixelGate()?.track(name, params, eventId);
}

/** The success page's Purchase, once per checkout session in this browser. */
export function metaPurchase(sessionId: string, amountCents: unknown, currency: unknown,
  kind: 'pack' | 'subscription'): void {
  const g = pixelGate();
  if (!g?.open || typeof amountCents !== 'number' || typeof currency !== 'string') return;
  if (!firstPurchase(storage(), sessionId)) return;
  g.track('Purchase', {
    value: Math.round(amountCents) / 100,
    currency: currency.toUpperCase(),
    content_name: kind === 'subscription' ? 'RPForge monthly plan' : 'RPForge credit pack',
  }, sessionId);
}

export interface CheckoutTracking {
  marketing_consent?: boolean;
  fbp?: string;
  fbc?: string;
  page_url?: string;
}

/** The fields a checkout request carries for the server's Purchase event:
 * nothing while tracking is off; the choice; with consent the cookies and
 * this page's address without its query string. */
export function checkoutTracking(): CheckoutTracking {
  const g = pixelGate();
  if (!g?.configured || g.enabled !== true) return {};
  if (g.consent !== 'granted') return { marketing_consent: false };
  const cookies = document.cookie;
  return {
    marketing_consent: true,
    fbp: cookieValue(cookies, '_fbp') ?? undefined,
    fbc: cookieValue(cookies, '_fbc') ?? undefined,
    page_url: `${window.location.origin}${window.location.pathname}`,
  };
}

const OFF = 'false|false|null';
const subscribeGate = (fn: () => void) => pixelGate()?.subscribe(fn) ?? (() => {});
const gateSnapshot = () => {
  const g = pixelGate();
  return g ? `${g.bannerOpen}|${g.enabled}|${g.consent}` : OFF;
};

/** Re-renders on every change of the gate (the server's answer, a choice). */
export function useMetaGate(): { bannerOpen: boolean; enabled: boolean; consent: PixelGate['consent'] } {
  const key = useSyncExternalStore(subscribeGate, gateSnapshot, () => OFF);
  const [bannerOpen, enabled, consent] = key.split('|');
  return {
    bannerOpen: bannerOpen === 'true',
    enabled: enabled === 'true',
    consent: consent === 'null' ? null : (consent as 'granted' | 'denied'),
  };
}

export const acceptMarketing = () => pixelGate()?.choose(true);
export const rejectMarketing = () => pixelGate()?.choose(false);
export const openCookieSettings = () => pixelGate()?.reopen();
