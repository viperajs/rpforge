import { apiFetch } from './api';
import { LEAD_CONSENT_TEXT, readLeadKey } from './leads';

/** The email form's endpoints (backend main.py "Email leads"). */

export const submitLead = (email: string, consent: boolean, source: string) =>
  apiFetch<{ ok: boolean; key: string; consent: boolean }>('/leads', {
    method: 'POST',
    body: JSON.stringify({ email: email.trim(), consent, consent_text: consent ? LEAD_CONSENT_TEXT : '', source }),
  });

export const confirmLead = (token: string) =>
  apiFetch<{ status: string }>('/leads/confirm', { method: 'POST', body: JSON.stringify({ token }) });

export const unsubscribeLead = (token: string) =>
  apiFetch<{ ok: boolean }>('/leads/unsubscribe', { method: 'POST', body: JSON.stringify({ token }) });

/** The pricing page was opened: this browser's lead (its key), and — when
 * signed in — the account's own lead (apiFetch sends the token). Best effort. */
export function reportPricingView(signedIn: boolean): void {
  let store: Storage | null = null;
  try { store = window.localStorage; } catch { /* blocked storage */ }
  const key = readLeadKey(store);
  if (!key && !signedIn) return;
  void apiFetch('/leads/seen-pricing', { method: 'POST', body: JSON.stringify({ key }) }).catch(() => {});
}
