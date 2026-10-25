/** The email form's rules (components/LeadCapture.tsx, backend leads.py).
 * Pure apart from the guarded storage helpers, so node's test runner covers it
 * (tests/leads.test.mjs). The API calls are in lib/leadsApi.ts. */

/** The consent box's text, exactly backend leads.CONSENT_TEXT: the server
 * stores this sentence as the consent and refuses a ticked box with any other. */
export const LEAD_CONSENT_TEXT = 'Send me RPForge updates. Unsubscribe anytime.';

/** The key the capture answers with, kept so the pricing page can report a
 * view for this lead. Not a login, not a cookie; dropped on unsubscribe. */
export const LEAD_KEY_STORAGE = 'rpforge_lead';

export const isEmail = (value: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim());

/** What the form says after a successful send. */
export function leadThanks(consent: boolean): string {
  return consent
    ? "Thanks. Unless this address is already confirmed, we'll email it a link to confirm (never more than one email every two days). Until you confirm, we send nothing else."
    : "Thanks, we saved your address. We won't email you: tick the box if you'd like updates.";
}

export function readLeadKey(store: Pick<Storage, 'getItem'> | null): string | null {
  try {
    const key = store?.getItem(LEAD_KEY_STORAGE) ?? null;
    return key && /^\d{1,12}\.[A-Za-z0-9_-]{32}$/.test(key) ? key : null;
  } catch {
    return null;
  }
}

export function saveLeadKey(store: Pick<Storage, 'setItem'> | null, key: unknown): void {
  try {
    if (typeof key === 'string' && /^\d{1,12}\.[A-Za-z0-9_-]{32}$/.test(key)) store?.setItem(LEAD_KEY_STORAGE, key);
  } catch {
    /* private mode or blocked storage: the funnel just misses this view */
  }
}

export function forgetLeadKey(store: Pick<Storage, 'removeItem'> | null): void {
  try {
    store?.removeItem(LEAD_KEY_STORAGE);
  } catch {
    /* nothing to do */
  }
}

/** /email-updates?confirm=…, ?unsubscribe=… (lead emails) or ?stop=… (account emails): which link this is. */
export function emailLink(params: URLSearchParams, state: unknown): { action: 'confirm' | 'unsubscribe' | 'stop'; token: string } | null {
  const fromState = state && typeof state === 'object' ? (state as Record<string, unknown>) : {};
  for (const action of ['confirm', 'unsubscribe', 'stop'] as const) {
    const token = params.get(action) || (typeof fromState[action] === 'string' ? fromState[action] as string : '');
    if (token) return { action, token };
  }
  return null;
}
