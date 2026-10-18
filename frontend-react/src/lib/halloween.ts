import type { PromoStatus } from './catalog';

/** Halloween 2026: the site's decor and the name of the sale it announces.
 * The sale itself is backend/pricing.py's promo — the launch prices, back from
 * 2026-10-18 — and the server alone decides what checkout charges. The decor
 * ends at the same moment the prices do, the end of 31 October in Bulgaria
 * (tests/halloween.test.mjs keeps this equal to pricing.py's
 * _DEFAULT_PROMO_END). After it every piece of decor is gone without a
 * deploy; the prerendered pages lose theirs on the next build. */
export const HALLOWEEN_ENDS_AT = '2026-10-31T22:00:00Z';

export const SALE_NAME = 'Halloween';

/** Whether the decor shows at `now` (ms since the epoch). */
export const halloweenOn = (now: number): boolean => now < Date.parse(HALLOWEEN_ENDS_AT);

/** The sale banner: decor time, and a promo the build saw running — a build
 * made with LAUNCH_PROMO_ENDS_AT in the past never announces prices checkout
 * would not charge. */
export const saleBannerOn = (now: number, promo: Pick<PromoStatus, 'active' | 'ends_at'>): boolean =>
  halloweenOn(now) && promo.active && now < Date.parse(promo.ends_at);

/** The promo's last moment. `ends_at` is the first moment of the regular
 * prices — midnight in Sofia, still 31 October in London and New York — so a
 * date printed from it read "November 1" to Bulgarian visitors. One
 * millisecond earlier is the sale's own last day in every time zone. */
export const promoLastMoment = (endsAt: string): Date => new Date(Date.parse(endsAt) - 1);

/** "October 31, 2026" in the visitor's time zone (`timeZone` only for tests). */
export const promoLastDay = (endsAt: string, timeZone?: string): string =>
  promoLastMoment(endsAt).toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric', timeZone });

/** "October 31" (or "Oct 31") — the same day without the year, for the
 * banner and the packs. */
export const promoLastDayShort = (endsAt: string, timeZone?: string, month: 'long' | 'short' = 'long'): string =>
  promoLastMoment(endsAt).toLocaleDateString('en-US', { month, day: 'numeric', timeZone });

/** The banner's dismissal, per visitor, for this sale only. */
export const BANNER_CLOSED_KEY = 'rpforge_halloween_2026_banner';
