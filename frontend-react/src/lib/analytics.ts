/** Google Analytics, behind the visitor's consent (2026-12-18). Until then
 * index.html loaded gtag.js on every page for everyone; now nothing of
 * Google Analytics is on the page — no script, no cookie, no request —
 * before the visitor accepts "Analytics" in the cookie banner (lib/consent.ts).
 * "Reject all" loads nothing. Pure: AnalyticsGate gets the two things it may
 * do to the page, so tests/consent.test.mjs drives it with fakes.
 *
 * What it sends is what index.html sent: gtag.js's `config`, whose page view
 * carries the page address without its query string (the survey's `?t=` and
 * the reset link's `?token=` are credentials). */

export const GA_MEASUREMENT_ID = 'G-4PGB2RM2KB';
export const GTAG_SCRIPT = 'https://www.googletagmanager.com/gtag/js';

export const isMeasurementId = (id: string | undefined | null): id is string =>
  typeof id === 'string' && /^G-[A-Z0-9]{4,20}$/.test(id);

/** The cookies gtag.js sets for this property: `_ga` and `_ga_<id without "G-">`. */
export const gaCookies = (id: string): string[] => ['_ga', `_ga_${id.replace(/^G-/, '')}`];

export interface AnalyticsEnv {
  /** Put gtag.js on the page, once (installGtag). */
  load(id: string): void;
  /** Google's opt-out switch (window['ga-disable-<id>']): true stops every hit. */
  disable(id: string, off: boolean): void;
  /** Delete the cookies gtag.js set (after a withdrawal). */
  deleteCookies(names: string[]): void;
}

export class AnalyticsGate {
  readonly id: string;
  readonly configured: boolean;
  loaded = false;
  private disabled = false;
  private env: AnalyticsEnv;

  constructor(id: string, env: AnalyticsEnv) {
    this.id = id;
    this.env = env;
    this.configured = isMeasurementId(id);
  }

  /** The visitor's analytics choice: true loads (or re-enables) gtag.js,
   * false after a yes stops it and deletes its cookies, null does nothing. */
  setConsent(granted: boolean | null) {
    if (!this.configured || granted === null) return;
    if (granted) {
      if (!this.loaded) {
        this.env.load(this.id);
        this.loaded = true;
      } else if (this.disabled) {
        this.env.disable(this.id, false);
        this.disabled = false;
      }
      return;
    }
    if (this.loaded && !this.disabled) {
      this.env.disable(this.id, true);
      this.disabled = true;
    }
    // A choice saved in another tab, or cookies left by the old always-on
    // tag: a no always clears them.
    this.env.deleteCookies(gaCookies(this.id));
  }
}

/** gtag.js's own snippet, without an inline script (the site's CSP runs none
 * it hasn't hashed). dataLayer takes the `arguments` object itself — gtag.js
 * ignores a plain array. */
export function installGtag(win: Record<string, unknown>, doc: Document, id: string,
  page: { origin: string; pathname: string }): void {
  if (win.gtag) return;
  const layer = (win.dataLayer as unknown[] | undefined) ?? [];
  win.dataLayer = layer;
  const gtag = function gtag() {
    // eslint-disable-next-line prefer-rest-params
    layer.push(arguments);
  } as (...args: unknown[]) => void;
  win.gtag = gtag;
  const script = doc.createElement('script');
  script.async = true;
  script.src = `${GTAG_SCRIPT}?id=${encodeURIComponent(id)}`;
  doc.head.appendChild(script);
  gtag('js', new Date());
  // page_location without the query string: the survey (?t=) and
  // password-reset (?token=) links carry credentials there.
  gtag('config', id, { page_location: page.origin + page.pathname });
}
