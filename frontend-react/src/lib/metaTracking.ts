/** The Meta Pixel in the browser (2026-12-18): lib/metaPixel.ts's rules on the
 * real page. Off unless the build has VITE_META_PIXEL_ID and the server's
 * GET /meta/config says on (META_TRACKING_ENABLED, the one switch for both
 * sides). Then the cookie banner asks first, under "Marketing"
 * (lib/consent.ts, wired in lib/cookieConsent.ts, shown by
 * components/CookieConsent.tsx).
 *
 * Events: PageView on every route (components/CookieConsent.tsx), ViewContent on
 * /pricing, InitiateCheckout when a card checkout starts, CompleteRegistration
 * when an email is verified (or a Google sign-up), Purchase on the success
 * page with event_id = the Stripe Checkout Session id — the id the server's
 * Conversions API event carries, so Meta counts the purchase once.
 * `checkoutTracking()` goes into every checkout request: the choice, and with
 * consent the Pixel's _fbp / _fbc cookies and the page, for that server event. */
import type { KeyValueStorage } from './consent';
import { cookieValue, firstPurchase, installPixel, PixelGate, type PixelParams } from './metaPixel';

// `?.`: node's test runner imports this file without Vite's env.
export const META_PIXEL_ID = ((import.meta.env?.VITE_META_PIXEL_ID as string | undefined) ?? '').trim();

const PIXEL_COOKIES = ['_fbp', '_fbc'];

export function storage(): KeyValueStorage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

/** Deletes cookies on this host and the domains above it (the Pixel and
 * gtag.js set theirs on the top-level domain they can). */
export function deleteCookies(names: string[]) {
  const parts = window.location.hostname.split('.');
  const domains = [''];
  for (let i = 0; i < parts.length - 1; i += 1) domains.push(`; domain=.${parts.slice(i).join('.')}`);
  for (const name of names) {
    for (const domain of domains) document.cookie = `${name}=; Max-Age=0; path=/${domain}`;
  }
}

let gate: PixelGate | null = null;

/** The page's one gate; null outside a browser (the prerender). */
export function pixelGate(): PixelGate | null {
  if (typeof window === 'undefined') return null;
  if (!gate) {
    gate = new PixelGate(META_PIXEL_ID, {
      location: () => ({ pathname: window.location.pathname, search: window.location.search }),
      load: (id) => installPixel(window as unknown as Record<string, unknown>, document, id),
      fbq: (...args) => (window as unknown as { fbq?: (...a: unknown[]) => void }).fbq?.(...args),
      revoke: () => {
        (window as unknown as { fbq?: (...a: unknown[]) => void }).fbq?.('consent', 'revoke');
        deleteCookies(PIXEL_COOKIES);
      },
    });
  }
  return gate;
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
