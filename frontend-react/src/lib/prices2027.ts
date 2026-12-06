import type { Prices2027Status } from './catalog';

/** The 2027 prices on the site (backend pricing.py PRICES_2027*). Only the
 * server decides whether they are on — its flag, its cost basis, its clock —
 * and when they are, GET /credits/packs simply quotes them: the catalog then
 * carries one price per pack and plan size, never an earlier one, so no page
 * can show a crossed-out or "was" price. What is left for the page:
 *
 *   - not to show a price it has reason to think is out of date
 *     (buildPricesMayBeStale),
 *   - to ask the server again at the moment it switches (switchAt),
 *   - and to say beforehand that prices go up (riseNotice).
 *
 * Pure — tests/prices2027.test.mjs. */

/** Whether the prices this bundle was built with may no longer be the
 * server's: the API said at build time that the 2027 prices were scheduled,
 * and that moment has passed on the visitor's clock. The page then waits for
 * GET /credits/packs instead of painting the build's prices first. A build
 * the API told `off` or `live`, or that could not ask, paints as always. */
export const buildPricesMayBeStale = (build: Pick<Prices2027Status, 'status' | 'starts_at'>, now: number): boolean =>
  build.status === 'scheduled' && now >= Date.parse(build.starts_at);

/** When the server switches to the 2027 prices (ms since the epoch), for the
 * page's re-read of the catalog; NaN when nothing is scheduled. */
export const switchAt = (p: Pick<Prices2027Status, 'status' | 'starts_at'>): number =>
  (p.status === 'scheduled' ? Date.parse(p.starts_at) : NaN);

/** "January 1" — the day the 2027 prices start, in the visitor's time zone
 * (`timeZone` only for tests): west of Bulgaria that is still 31 December. */
export const riseDay = (startsAt: string, timeZone?: string): string =>
  new Date(Date.parse(startsAt)).toLocaleDateString('en-US', { month: 'long', day: 'numeric', timeZone });

/** Pricing's notice before the switch, only on the server's word that the new
 * prices are scheduled and raise something: "Prices go up on January 1. Pack
 * credits you buy before then keep working and never expire." Names no new
 * price — the page shows those when the server says they are live. */
export function riseNotice(p: Prices2027Status, timeZone?: string): string | null {
  if (p.status !== 'scheduled' || !p.rises) return null;
  return `Prices go up on ${riseDay(p.starts_at, timeZone)}. Pack credits you buy before then keep working and never expire.`;
}
