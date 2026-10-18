import { useCallback, useEffect, useState } from 'react';
import { useAuth } from './auth';
import { apiFetch } from './api';
import { formatShortDate } from './format';
import type { ModelTiers } from '../types';

const CREDITS_EVENT = 'rpforge:credits-changed';

/** An active tester-trial bucket: Standard-only credits that expire. */
export interface TrialBalance {
  credits: number;
  expiresAt: string;
}

/** Call after anything that changes the balance (generation, purchase return)
 *  so every mounted useCredits() refetches. */
export function notifyCreditsChanged() {
  window.dispatchEvent(new Event(CREDITS_EVENT));
}

function expired(iso: string): boolean {
  const s = iso.endsWith('Z') || /[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`;
  return Date.parse(s) <= Date.now();
}

/** Live subscription credits: this month's and the carried ones, until the
 *  billing month ends (backend subscriptions.py). */
export interface SubscriptionBalance {
  credits: number;
  expiresAt: string;
}

/** Live balance. `credits` is what pays for any tier — pack credits plus live
 *  subscription credits (null while loading or logged out) — with `paid` and
 *  `subscription` its two parts; the trial bucket is kept apart. The server
 *  already reports an expired trial or billing month as none; one that runs
 *  out while the page is open is dropped here too. */
export function useCredits(): {
  credits: number | null; paid: number | null; subscription: SubscriptionBalance | null;
  trial: TrialBalance | null; refresh: () => void;
} {
  const { token, user } = useAuth();
  const verified = user?.email_verified;
  const [paid, setPaid] = useState<number | null>(null);
  const [subscription, setSubscription] = useState<SubscriptionBalance | null>(null);
  const [trial, setTrial] = useState<TrialBalance | null>(null);

  const refresh = useCallback(() => {
    if (!token) { setPaid(null); setTrial(null); setSubscription(null); return; }
    apiFetch<{
      credits: number; trial_credits?: number; trial_expires_at?: string | null;
      subscription_credits?: number; subscription_expires_at?: string | null;
    }>('/user/credits')
      .then((d) => {
        setPaid(d.credits);
        setTrial(d.trial_credits && d.trial_expires_at
          ? { credits: d.trial_credits, expiresAt: d.trial_expires_at } : null);
        setSubscription(d.subscription_credits && d.subscription_expires_at
          ? { credits: d.subscription_credits, expiresAt: d.subscription_expires_at } : null);
      })
      .catch(() => { /* silent — badge just stays stale */ });
  }, [token]);

  // Also re-read when the email gets verified: that grants the signup bonus.
  useEffect(() => {
    refresh();
    window.addEventListener(CREDITS_EVENT, refresh);
    return () => window.removeEventListener(CREDITS_EVENT, refresh);
  }, [refresh, verified]);

  const sub = subscription && !expired(subscription.expiresAt) ? subscription : null;
  return {
    credits: paid === null ? null : paid + (sub?.credits ?? 0),
    paid,
    subscription: sub,
    trial: trial && !expired(trial.expiresAt) ? trial : null,
    refresh,
  };
}

/** Whether a `cost`-credit charge would go through — the backend gate's rule
 *  (main._reserve_credits): trial credits pay only on a tier that accepts them
 *  (`trialOk`, from /models/tiers), and pay the whole charge or none of it.
 *  `credits` is useCredits()'s: pack and subscription credits together, which
 *  one hold can split. */
export function covers(credits: number | null, trial: TrialBalance | null, cost: number, trialOk: boolean): boolean {
  return (credits ?? 0) >= cost || (trialOk && (trial?.credits ?? 0) >= cost);
}

/** The most capable tier the balance (trial included) can pay for, or null —
 * offered as a one-click switch when the picked tier is out of reach, so a
 * trial user who picked RPForge 2.0 is pointed at Standard instead of a dead end. */
export function affordableTier(
  tiers: ModelTiers, credits: number | null, trial: TrialBalance | null,
): { tier: string; label: string } | null {
  const ok = Object.entries(tiers)
    .filter(([, t]) => covers(credits, trial, t.credits, !!t.trial))
    .sort(([, a], [, b]) => b.credits - a.credits);
  return ok.length ? { tier: ok[0][0], label: ok[0][1].label } : null;
}

/** "5 trial credits, expire Oct 7, 14:32" (localized). */
export function trialText(t: (key: string) => string, trial: TrialBalance): string {
  return t(trial.credits === 1 ? 'credits.trialOne' : 'credits.trial')
    .replace('{n}', String(trial.credits))
    .replace('{date}', formatShortDate(trial.expiresAt));
}
