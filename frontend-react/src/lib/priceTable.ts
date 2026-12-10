import type { PriceTableStatus } from './catalog';

/** Price tables on the site (backend pricing.py PRICE_TABLES): the server
 * charges the table whose `valid_from` has come on its own clock, and
 * GET /credits/packs says which one that is and when the next one takes over
 * — never the next table's prices. What is left for the page:
 *
 *   - not to paint prices this bundle was built with once the table they are
 *     from has been replaced (buildTableMayBeStale),
 *   - and to ask the server again at the moment of the switch (tableSwitchAt,
 *     msToTableSwitch): Pricing and Home both do, so a page left open across
 *     the switch never keeps the old table's prices on screen.
 *
 * Pure — tests/priceTable.test.mjs. */

/** Whether the prices this bundle was built with may no longer be the
 * server's: a later table was scheduled when the site was built, and its
 * moment has passed on the visitor's clock. The page then waits for
 * GET /credits/packs instead of painting the build's prices first. A build
 * with nothing scheduled paints as always. */
export const buildTableMayBeStale = (build: Pick<PriceTableStatus, 'next_change_at'>, now: number): boolean =>
  build.next_change_at !== null && now >= Date.parse(build.next_change_at);

/** When the server switches to its next price table (ms since the epoch), for
 * the page's re-read of the catalog; NaN when none is scheduled. */
export const tableSwitchAt = (table: Pick<PriceTableStatus, 'next_change_at'>): number =>
  (table.next_change_at === null ? NaN : Date.parse(table.next_change_at));

/** Milliseconds from `now` (the visitor's clock) until the server switches to
 * its next table, on the server's clock: `serverNow` is the catalog's
 * `promo.server_now`, read when the visitor's clock said `readAt`. NaN when
 * none is scheduled, zero or less once the moment has passed. */
export const msToTableSwitch = (
  table: Pick<PriceTableStatus, 'next_change_at'>, serverNow: string, readAt: number, now: number,
): number => tableSwitchAt(table) - (Date.parse(serverNow) + (now - readAt));
