import { useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router';
import { apiFetch } from './api';
import { useAuth } from './auth';
import { notifyCreditsChanged } from './credits';
import { metaPurchase } from './metaTracking';
import { trackEvent } from './presence';
import { subscriptionCheckoutStatus } from './subscriptionApi';
import { useToast } from './toast';

interface PurchaseStatus {
  granted: boolean;
  credits: number;
  bonus_credits: number;
  /** What was charged, in cents, and its currency (the Meta Pixel Purchase event). */
  amount?: number;
  currency?: string;
}

/** What Pricing does when Stripe sends the buyer back (`?success=1` for a
 * pack, `?subscribed=1` for a plan): say so, take the marker out of the URL,
 * and — the webhook usually lands a few seconds later — poll their own
 * purchase until it is granted, then say what it brought. The new-buyer bonus
 * is only mentioned to a buyer who actually got it. `onSubscribed` runs once a
 * plan is active, so the page re-reads it. One hook for the page under either
 * catalog (pages/Pricing.tsx), so a return that lands while the catalog
 * switches is handled once. The answer that says the payment came in also
 * sends the Meta Pixel's Purchase (lib/metaTracking.ts: with consent
 * only, once per session id, event_id = that id — the server's Conversions
 * API event carries the same, so Meta counts it once). */
export function useCheckoutReturn(onSubscribed: () => void): void {
  const { token } = useAuth();
  const { show } = useToast();
  const [params, setParams] = useSearchParams();
  const subscribed = useRef(onSubscribed);
  subscribed.current = onSubscribed;

  useEffect(() => {
    function watchPurchase(sessionId: string) {
      let tries = 0;
      const check = () => {
        apiFetch<PurchaseStatus>(`/credits/purchase-status?session_id=${encodeURIComponent(sessionId)}`)
          .then((p) => {
            if (!p.granted) { if (++tries < 10) window.setTimeout(check, 3000); return; }
            metaPurchase(sessionId, p.amount, p.currency, 'pack');
            notifyCreditsChanged();
            show(p.bonus_credits > 0
              ? `Payment confirmed: +${p.credits} credits, plus +${p.bonus_credits} bonus credits.`
              : `Payment confirmed: +${p.credits} credits.`, 'success');
          })
          .catch(() => { /* the balance badge still refreshes on its own */ });
      };
      window.setTimeout(check, 2000);
    }

    function watchSubscription(sessionId: string) {
      let tries = 0;
      const check = () => {
        subscriptionCheckoutStatus(sessionId)
          .then((s) => {
            if (!s.granted) { if (++tries < 10) window.setTimeout(check, 3000); return; }
            metaPurchase(sessionId, s.amount, s.currency, 'subscription');
            notifyCreditsChanged();
            subscribed.current();
            show(s.bonus_credits > 0
              ? `Monthly plan active: +${s.credits} credits this month, plus +${s.bonus_credits} bonus credits.`
              : `Monthly plan active: +${s.credits} credits this month.`, 'success');
          })
          .catch(() => { /* the balance badge still refreshes on its own */ });
      };
      window.setTimeout(check, 2000);
    }

    const sessionId = params.get('session_id');
    if (params.get('success') === '1') {
      trackEvent('action', 'Returned from checkout');
      show('Returned from checkout. Your balance updates after payment confirmation.', 'info');
      notifyCreditsChanged();
      params.delete('success');
      params.delete('session_id');
      setParams(params, { replace: true });
      if (sessionId && token) watchPurchase(sessionId);
    } else if (params.get('subscribed') === '1') {
      trackEvent('action', 'Returned from subscription checkout');
      show('Returned from checkout. Your plan starts once Stripe confirms the payment.', 'info');
      params.delete('subscribed');
      params.delete('session_id');
      setParams(params, { replace: true });
      if (sessionId && token) watchSubscription(sessionId);
    }
  }, [params, setParams, show, token]);
}
