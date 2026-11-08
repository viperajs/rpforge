import type { BlackFridayStatus, CatalogPack } from './catalog';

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

/** "includes +2 Black Friday bonus" — the pack's bonus line; null when none. */
export const bonusLine = (pack: Pick<CatalogPack, 'bonus_credits'>): string | null =>
  pack.bonus_credits > 0 ? `includes +${pack.bonus_credits} ${BLACK_FRIDAY_NAME} bonus` : null;

/** "10 + 2 Black Friday bonus" — how the review box splits the credits. */
export const creditsBreakdown = (pack: Pick<CatalogPack, 'credits' | 'bonus_credits'>): string =>
  pack.bonus_credits > 0 ? `${pack.credits} + ${pack.bonus_credits} ${BLACK_FRIDAY_NAME} bonus` : `${pack.credits}`;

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
