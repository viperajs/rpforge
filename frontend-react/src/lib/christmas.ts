import type { Catalog, CatalogPack, ChristmasStatus } from './catalog';
import { formatPrice } from './catalog.ts';

/** Christmas 2026: the site's decor and the pack bonus it announces. The bonus
 * is backend/pricing.py's CHRISTMAS_* promo (Starter +1, Builder +5, same
 * prices) and only the server decides whether it is on — CHRISTMAS_ENABLED and
 * the window on its own clock — so every word about the bonus waits for
 * GET /credits/packs to say it is live. The decor runs in the same window, 1–31
 * December in Bulgaria (tests/christmas.test.mjs keeps both ends equal to
 * pricing.py's _DEFAULT_CHRISTMAS_START / _END): it comes up and goes down
 * without a deploy. */
export const CHRISTMAS_STARTS_AT = '2026-11-30T22:00:00Z';
export const CHRISTMAS_ENDS_AT = '2026-12-31T22:00:00Z';

export const CHRISTMAS_NAME = 'Christmas';
/** pricing.py's CHRISTMAS_PROMO_ID: the promo a pack's bonus is under. */
export const CHRISTMAS_PROMO_ID = 'christmas_2026';

/** Whether the decor shows at `now` (ms since the epoch). */
export const christmasOn = (now: number): boolean =>
  now >= Date.parse(CHRISTMAS_STARTS_AT) && now < Date.parse(CHRISTMAS_ENDS_AT);

/** Whether the page may announce the Christmas bonus: the season, and the
 * server's answer saying it is live with a bonus on a pack. The build-time
 * catalog never says so (it never knows the flag). */
export const christmasBonusOn = (
  now: number,
  xmas: Pick<ChristmasStatus, 'active' | 'ends_at'>,
  packs: Pick<CatalogPack, 'bonus_credits' | 'promo'>[],
): boolean =>
  christmasOn(now) && xmas.active && now < Date.parse(xmas.ends_at)
  && packs.some((p) => p.bonus_credits > 0 && p.promo === CHRISTMAS_PROMO_ID);

/** Milliseconds from `now` (the visitor's clock) until the bonus ends on the
 * server's clock: `serverNow` is the catalog's `promo.server_now`, read when
 * the visitor's clock said `readAt`. Zero or less: it is over. The banner
 * quotes a pack's price, so on a page left open it must come down at that
 * moment — the bonus ends with the price table it opened under (pricing.py
 * `_promo_end`), and the price it names ends with it. */
export const christmasBonusEndsIn = (now: number, readAt: number, serverNow: string, endsAt: string): number =>
  Date.parse(endsAt) - (Date.parse(serverNow) + (now - readAt));

/** "December 31" (or "Dec 31") — the bonus's last day in the visitor's time
 * zone: `ends_at` is the first moment after it, so one millisecond earlier
 * (`timeZone` only for tests). */
export const christmasLastDay = (endsAt: string, timeZone?: string, month: 'long' | 'short' = 'long'): string =>
  new Date(Date.parse(endsAt) - 1).toLocaleDateString('en-US', { month, day: 'numeric', timeZone });

/** "55 credits for €19.99" — the Builder pack as the server quotes it now. */
export const christmasOffer = (catalog: Pick<Catalog, 'builder'>): string => {
  const { amount_cents, currency, total_credits } = catalog.builder;
  return `${total_credits} credits for ${formatPrice(amount_cents, currency)}`;
};

/** "Christmas bonus on credit packs until December 31" — Pricing's badge. */
export const christmasBadge = (xmas: Pick<ChristmasStatus, 'ends_at'>, timeZone?: string): string =>
  `${CHRISTMAS_NAME} bonus on credit packs until ${christmasLastDay(xmas.ends_at, timeZone)}`;

/** The banner's dismissal, per visitor, for this promo only. */
export const CHRISTMAS_BANNER_CLOSED_KEY = 'rpforge_christmas_2026_banner';
