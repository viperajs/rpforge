import type { BlackFridayStatus, CatalogPack } from './catalog';
import { CHRISTMAS_NAME, CHRISTMAS_PROMO_ID } from './christmas.ts';

/** Black Friday 2026: bonus credits on the one-time packs at the same prices
 * (backend/pricing.py BLACK_FRIDAY_*). Everything here is display: the server
 * decides whether the promo is on (BLACK_FRIDAY_ENABLED, the window on its own
 * clock) and sends each pack's bonus in GET /credits/packs. No strikethrough,
 * no "was" price — the price did not change — and one countdown, the same
 * for everyone, to the server's end time. */
export const BLACK_FRIDAY_NAME = 'Black Friday';

/** Whether the page shows the promo: the server says it is live and quotes a
 * bonus on at least one pack. Before the start and after the end nothing of
 * it renders — the page is the everyday one. */
export const blackFridayOn = (bf: Pick<BlackFridayStatus, 'active'>, packs: Pick<CatalogPack, 'bonus_credits'>[]): boolean =>
  bf.active && packs.some((p) => p.bonus_credits > 0);

/** The name a pack promo goes by on the page, from the promo id the server
 * sent with the pack's bonus ("christmas_2026" → "Christmas"); an id the page
 * does not know reads as a plain "bonus". */
const PROMO_NAMES: Record<string, string> = { black_friday_2026: BLACK_FRIDAY_NAME, [CHRISTMAS_PROMO_ID]: CHRISTMAS_NAME };
const bonusWord = (promo: string | null): string => (promo && PROMO_NAMES[promo] ? `${PROMO_NAMES[promo]} bonus` : 'bonus');

/** "includes +2 Black Friday bonus" / "includes +5 Christmas bonus" — the
 * pack's bonus line; null when none. */
export const bonusLine = (pack: Pick<CatalogPack, 'bonus_credits' | 'promo'>): string | null =>
  pack.bonus_credits > 0 ? `includes +${pack.bonus_credits} ${bonusWord(pack.promo)}` : null;

/** Whether the monthly plan's perk shows: the promo live and a plan started
 * now getting perk renewals. */
export const subscriptionPerkOn = (bf: Pick<BlackFridayStatus, 'active' | 'rollover_months'>): boolean =>
  bf.active && bf.rollover_months > 0;

/** "30.11" — the promo's last day as the visitor's calendar has it (`ends_at`
 * is the first moment after the sale, so one millisecond earlier is its own
 * last day in every time zone; `timeZone` only for tests). */
export const lastDayShort = (endsAt: string, timeZone?: string): string => {
  const d = new Date(Date.parse(endsAt) - 1);
  const parts = new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: '2-digit', timeZone }).formatToParts(d);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? '';
  return `${get('day')}.${get('month')}`;
};

/** "Black Friday: subscribe by 30.11 and unused credits roll over 100% for
 * your first 3 months (normally 50%)." — the monthly card's one line. */
export const subscriptionPerkLine = (bf: BlackFridayStatus, timeZone?: string): string =>
  `${BLACK_FRIDAY_NAME}: subscribe by ${lastDayShort(bf.ends_at, timeZone)} and unused credits roll over `
  + `${bf.rollover_pct}% for your first ${bf.rollover_months} month${bf.rollover_months === 1 ? '' : 's'} `
  + `(normally ${bf.usual_rollover_pct}%).`;

/** "10 + 2 Black Friday bonus" — how the review box splits the credits. */
export const creditsBreakdown = (pack: Pick<CatalogPack, 'credits' | 'bonus_credits' | 'promo'>): string =>
  pack.bonus_credits > 0 ? `${pack.credits} + ${pack.bonus_credits} ${bonusWord(pack.promo)}` : `${pack.credits}`;

/** The server's clock as the page sees it: `serverNow` is the server's own
 * time in its last answer and `receivedAt` the page's clock then, so the
 * countdown runs on the server's time whatever the visitor's clock says. */
export const serverTime = (serverNow: string, receivedAt: number, now: number): number =>
  Date.parse(serverNow) + (now - receivedAt);

/** The time left to `endsAt`, in whole seconds, never negative. */
export const secondsLeft = (endsAt: string, serverNowMs: number): number =>
  Math.max(0, Math.floor((Date.parse(endsAt) - serverNowMs) / 1000));

const two = (n: number) => String(n).padStart(2, '0');

/** "2d 13h 05m 09s", "13h 05m 09s" under a day, "05m 09s" under an hour —
 * the same string for every visitor at the same moment. */
export function countdownText(seconds: number): string {
  const d = Math.floor(seconds / 86_400);
  const h = Math.floor((seconds % 86_400) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  if (d > 0) return `${d}d ${two(h)}h ${two(m)}m ${two(s)}s`;
  if (h > 0) return `${h}h ${two(m)}m ${two(s)}s`;
  return `${two(m)}m ${two(s)}s`;
}

/** "Black Friday bonus ends in 2d 13h 05m 09s" — the badge above the packs. */
export const countdownLine = (seconds: number): string =>
  `${BLACK_FRIDAY_NAME} bonus ends in ${countdownText(seconds)}`;
