import { apiFetch } from './api';
import { REFUND_POLICY_VERSION, TERMS_VERSION } from './legal';
import type { PlanOption } from './catalog';
import type { SubscriptionState } from './subscription';
import { checkoutTracking } from './metaTracking';

/** The monthly plan's endpoints (backend main.py "Monthly subscription"). Every
 * price sent is the one the page showed, from the server's own catalog; the
 * server refuses any other with a 409. */

export const getSubscription = () => apiFetch<SubscriptionState>('/subscription');

export function startSubscriptionCheckout(
  option: Pick<PlanOption, 'credits' | 'amount_cents'>, currency: string, origin: string, termsVersion = TERMS_VERSION,
) {
  return apiFetch<{ checkout_url: string }>('/subscription/checkout', {
    method: 'POST',
    body: JSON.stringify({
      credits: option.credits,
      amount: option.amount_cents,
      currency,
      terms_accepted: true,
      terms_version: termsVersion,
      refund_policy_version: REFUND_POLICY_VERSION,
      success_url: `${origin}/pricing?subscribed=1&session_id={CHECKOUT_SESSION_ID}`,
      cancel_url: `${origin}/pricing`,
      // Meta tracking: the cookie choice, and with consent what the server's Purchase event needs.
      ...checkoutTracking(),
    }),
  });
}

export const changePlan = (option: Pick<PlanOption, 'credits' | 'amount_cents'>, currency: string) =>
  apiFetch<SubscriptionState>('/subscription/change', {
    method: 'POST',
    body: JSON.stringify({ credits: option.credits, amount: option.amount_cents, currency }),
  });

export const cancelPlan = () => apiFetch<SubscriptionState>('/subscription/cancel', { method: 'POST' });
export const resumePlan = () => apiFetch<SubscriptionState>('/subscription/resume', { method: 'POST' });

export interface SubscriptionCheckoutStatus {
  status: string;
  granted: boolean;
  credits: number;
  bonus_credits: number;
  /** The plan's price in cents and its currency (the page's Meta Purchase event). */
  amount?: number;
  currency?: string;
}

export const subscriptionCheckoutStatus = (sessionId: string) =>
  apiFetch<SubscriptionCheckoutStatus>(`/subscription/checkout-status?session_id=${encodeURIComponent(sessionId)}`);
