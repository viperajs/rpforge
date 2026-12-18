/** Anti-farming and the admin ban, the page's half (spec
 * docs/superpowers/specs/2026-11-16-anti-farming-design.md). Pure: copy and
 * decisions, tested by tests/antiFarming.test.mjs. */

/** What the verify page and the Account page say when the signup credit was
 * withheld — the same sentence as backend main.BONUS_WITHHELD_MESSAGE. */
export const BONUS_WITHHELD_MESSAGE = 'The free credit was already claimed from this network or device. You can still buy credits.';

/** The error code a banned account gets from every signed-in route
 * (backend auth.ACCOUNT_BANNED_DETAIL); the page signs out on it. Not PR
 * #55's `account_banned`, which stops model calls only. */
export const ACCOUNT_BANNED_CODE = 'banned';
export const ACCOUNT_SUSPENDED_TEXT = 'Account suspended';

export function isAccountBanned(status: number, body: any): boolean {
  return status === 403 && body?.detail?.error === ACCOUNT_BANNED_CODE;
}

// Their 403 is about the account in the request body (sign-in, sign-up, an
// email link), not the one signed in on this page.
const CREDENTIAL_PATHS = ['/auth/login', '/auth/google', '/auth/register', '/auth/verify'];

/** Sign the page out on this answer? Only for a ban of the account the
 * request was sent as — with the login token the page still holds. */
export function signsOutOnBan(path: string, status: number, body: any,
                              sentToken: string | null, currentToken: string | null): boolean {
  if (!isAccountBanned(status, body)) return false;
  if (CREDENTIAL_PATHS.some((p) => path === p || path.startsWith(`${p}?`) || path.startsWith(`${p}/`))) return false;
  return Boolean(sentToken) && sentToken === currentToken;
}

/** The Account page explains a missing free credit while there is nothing
 * to spend: once the user has bought credits it has nothing to add. */
export function showsBonusWithheld(user: { signup_bonus_withheld?: boolean } | null | undefined,
                                   balance: number | null | undefined): boolean {
  return Boolean(user?.signup_bonus_withheld) && balance === 0;
}

export interface VerifyResult {
  signup_bonus: number;
  bonus_withheld: boolean;
  message?: string | null;
  /** This request is what verified the account (the Meta Pixel's CompleteRegistration). */
  newly_verified?: boolean;
}

export function verifyResultText(result: VerifyResult): string {
  if (result.signup_bonus > 0) {
    const one = result.signup_bonus === 1;
    return `${result.signup_bonus} free credit${one ? ' was' : 's were'} added to your balance.`;
  }
  return result.bonus_withheld ? BONUS_WITHHELD_MESSAGE : '';
}

// ─── Admin ───────────────────────────────────────────────────────────────────

export type BonusState = 'granted' | 'revoked' | 'withheld' | 'none';

const WITHHELD_REASONS: Record<string, string> = {
  email: 'same email',
  network: 'network',
  device: 'device',
  banned_device: 'banned device',
  banned_email: 'banned email',
  flagged: 'flagged',
};

export function bonusText(state: BonusState | string, reason?: string | null): string {
  if (state === 'granted') return 'Got the free credit';
  if (state === 'revoked') return 'Free credit removed';
  if (state === 'withheld') return `Withheld · ${WITHHELD_REASONS[reason ?? ''] ?? (reason || 'unknown')}`;
  return 'No free credit';
}

const LINK_REASONS: Record<string, string> = { email: 'Same email', network: 'Same network', device: 'Same device' };

export function linkReasonText(reason: string): string {
  return LINK_REASONS[reason] ?? reason;
}

interface Bannable {
  id: number;
  email: string;
  is_admin: boolean;
  banned_at: string | null;
}

/** The linked accounts "Ban + linked" bans: never an admin (the server
 * refuses them) and none already banned. */
export function banCandidates<T extends Bannable>(linked: T[]): T[] {
  return linked.filter((a) => !a.is_admin && !a.banned_at);
}

/** The confirm dialog's text: every account the click will ban. */
export function banConfirmText(user: { email: string }, also: Bannable[]): string {
  if (!also.length) return `Ban ${user.email}? They will be signed out and can't sign in, generate or buy.`;
  const emails = [user.email, ...also.map((a) => a.email)];
  return `Ban ${emails.length} accounts? They will be signed out and can't sign in, generate or buy.\n\n${emails.join('\n')}`;
}
