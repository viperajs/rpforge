import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router';
import Icon from './Icon';
import PlanSlider from './PlanSlider';
import { apiFetch } from '../lib/api';
import { formatPrice, parseCatalog, planOption, type Catalog } from '../lib/catalog';
import { notifyCreditsChanged } from '../lib/credits';
import { isV2Catalog, legacyPlanNote, parseCatalogV2, planName, type CatalogV2 } from '../lib/creditsV2';
import { promoLastDay } from '../lib/halloween';
import { trackEvent } from '../lib/presence';
import {
  carryLine, creditsLine, isLive, keptPriceLine, planForChange, renewalLine, statusBadge, type SubscriptionState,
} from '../lib/subscription';
import { cancelPlan, changePlan, getSubscription, resumePlan } from '../lib/subscriptionApi';
import { useToast } from '../lib/toast';

// Spelled out: Tailwind keeps only the class names it finds whole in the source.
const BADGE = { green: 'badge-green', amber: 'badge-amber', red: 'badge-red', neutral: 'badge-neutral' } as const;

const dateText = (iso: string) => {
  const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString(undefined, { month: 'long', day: 'numeric', year: 'numeric' });
};

/** The Account page's monthly plan: what it is, when it renews or ends, the
 * subscription credits left and when they expire, and the three things one can
 * do — change its size (from the next renewal), cancel (one click: it lasts
 * until the period ends) and resume. A failed payment links to Stripe's page
 * for paying that invoice. Once the server is on credits v2 the plans are
 * Basic, Pro and Max (picked by name, no slider), and a plan from before says
 * how long it keeps its terms and what happens then. */
export default function SubscriptionCard() {
  const { show } = useToast();
  const [state, setState] = useState<SubscriptionState | null>(null);
  const [failed, setFailed] = useState(false);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [v2, setV2] = useState<CatalogV2 | null>(null);
  const [pick, setPick] = useState<string | null>(null);
  const [changing, setChanging] = useState(false);
  const [size, setSize] = useState(0);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    getSubscription().then((s) => { setState(s); setFailed(false); }).catch(() => setFailed(true));
  }, []);
  useEffect(load, [load]);
  useEffect(() => {
    apiFetch<unknown>('/credits/packs').then((d) => {
      if (isV2Catalog(d)) { setV2(parseCatalogV2(d)); setCatalog(null); return; }
      setV2(null);
      setCatalog(parseCatalog(d));
    }).catch(() => { setCatalog(null); setV2(null); });
  }, []);

  async function act(what: 'cancel' | 'resume' | 'change') {
    if (busy || !state?.subscription) return;
    setBusy(true);
    try {
      let next: SubscriptionState;
      if (what === 'change') {
        const to = v2?.plans.find((p) => p.key === pick);
        if (v2 ? !to : !catalog) return;
        if (to) {
          next = await changePlan(to, to.currency);
          show(`From your next renewal the plan is ${to.label}: ${to.credits} credits a month.`, 'success');
        } else {
          next = await changePlan(planOption(planForChange(catalog!.subscription, state.options), size), catalog!.subscription.currency);
          show(`From your next renewal the plan is ${next.subscription?.credits_per_month} credits a month.`, 'success');
        }
        setChanging(false);
      } else {
        next = await (what === 'cancel' ? cancelPlan() : resumePlan());
        const end = next.subscription?.ends_at;
        show(what === 'cancel'
          ? `Your plan won’t renew. It and its credits last until ${end ? dateText(end) : 'the end of this month'}.`
          : 'Your plan renews again.', 'success');
      }
      trackEvent('action', `Subscription: ${what}`);
      setState(next);
      notifyCreditsChanged();
    } catch (err: any) {
      show(err?.message || 'That didn’t work. Try again.', 'error', `Subscription ${what} failed: ${err?.status ?? 'network'}`);
      load();
    } finally {
      setBusy(false);
    }
  }

  if (failed) {
    return <div id="subscription" className="card scroll-mt-24 text-sm text-muted">Couldn’t load your monthly plan. Reload the page.</div>;
  }
  if (!state) return null;
  const sub = state.subscription;
  const money = (cents: number) => formatPrice(cents, sub?.currency || 'eur');

  if (!sub) {
    return (
      <div id="subscription" className="card scroll-mt-24 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="field-label">Monthly plan</div>
          <p className="text-sm text-muted">
            No monthly plan. Credits every month{v2?.plans.length
              ? ` from ${formatPrice(v2.plans[0].amount_cents, v2.plans[0].currency)}`
              : catalog ? ` from ${formatPrice(catalog.subscription.options[0].amount_cents, catalog.subscription.currency)}` : ''}; cancel any time.
          </p>
        </div>
        <Link to={v2 ? '/pricing' : '/pricing#monthly'} className="btn-outline self-start sm:self-center">
          {v2 ? 'See the monthly plans' : 'See the monthly plan'}
        </Link>
      </div>
    );
  }

  const badge = statusBadge(sub, dateText);
  const live = isLive(sub);
  const carry = carryLine(state);
  const name = v2 ? planName(v2.plans, sub.plan_key) : null;
  const legacy = legacyPlanNote(sub, promoLastDay, money);
  const target = v2?.plans.find((p) => p.key === pick) ?? null;
  const kept = keptPriceLine(sub, dateText);
  // This plan's own prices for a size change (the catalog quotes a new plan's).
  const ownPlan = catalog ? planForChange(catalog.subscription, state.options) : null;
  return (
    <div id="subscription" className="card scroll-mt-24">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="field-label">Monthly plan</div>
          <div className="font-display text-xl font-semibold">
            {name ? `${name} · ` : ''}{sub.credits_per_month} credits a month · {money(sub.amount_cents)} a month
          </div>
        </div>
        <span className={`badge ${BADGE[badge.tone]}`}>{badge.text}</span>
      </div>

      {sub.payment_failed && (
        <div role="alert" className="notice notice-error mt-4">
          <span>
            Your last payment didn’t go through. Stripe tries again by itself; no credits arrive until it is paid.
            {sub.invoice_url && <> <a className="link" href={sub.invoice_url} target="_blank" rel="noopener noreferrer">Pay the invoice or use another card</a>.</>}
          </span>
        </div>
      )}

      <div className="mt-4 space-y-1 text-sm text-muted">
        <p>{renewalLine(sub, dateText, money)}</p>
        <p>{creditsLine(state.credits, dateText)}</p>
        {carry && <p>{carry}</p>}
        {legacy && <p>{legacy}</p>}
        {kept && <p>{kept}</p>}
        {live && !sub.cancel_at_period_end && (
          <p>Each month’s credits arrive once Stripe confirms that month’s payment, usually within an hour of the renewal.</p>
        )}
        <p className="text-subtle">Subscription credits are spent before pack credits. Pack credits never expire.</p>
      </div>

      {live && (
        <div className="mt-5 flex flex-wrap gap-2">
          {!sub.cancel_at_period_end && (
            <button type="button" className="btn-outline btn-sm" disabled={busy || !(catalog || v2)}
              onClick={() => { setSize(sub.credits_per_month); setPick(sub.plan_key ?? null); setChanging((c) => !c); }}>
              <Icon name="credits" /> {v2 ? 'Change plan' : 'Change size'}
            </button>
          )}
          {sub.cancel_at_period_end
            ? <button type="button" className="btn-primary btn-sm" disabled={busy} onClick={() => act('resume')}>Resume plan</button>
            : <button type="button" className="btn-ghost btn-sm" disabled={busy} onClick={() => act('cancel')}>Cancel plan</button>}
        </div>
      )}

      {changing && v2 && live && (
        <div className="mt-5 border-t border-line pt-5">
          <div className="grid gap-2 sm:grid-cols-3" role="group" aria-label="Monthly plans">
            {v2.plans.map((p) => (
              <button type="button" key={p.key} aria-pressed={pick === p.key} disabled={busy} onClick={() => setPick(p.key)}
                className="fw-chip !h-auto !min-h-[44px] !justify-between !rounded-xl !py-2">
                <span className="font-semibold">{p.label}</span>
                <span className="tabular-nums">{p.credits} credits · {formatPrice(p.amount_cents, p.currency)}</span>
              </button>
            ))}
          </div>
          <p className="mt-3 text-sm text-subtle">
            The new plan starts at your next renewal{sub.renews_at ? `, on ${dateText(sub.renews_at)}` : ''}; this month stays as it is.
          </p>
          <button type="button" className="btn-primary mt-3" disabled={busy || !target || target.key === sub.plan_key}
            onClick={() => act('change')}>
            {busy ? 'Saving…' : target && target.key !== sub.plan_key
              ? `Change to ${target.label}: ${target.credits} credits for ${formatPrice(target.amount_cents, target.currency)} a month`
              : 'Pick a plan'}
          </button>
        </div>
      )}

      {changing && catalog && ownPlan && live && (
        <div className="mt-5 border-t border-line pt-5">
          <PlanSlider id="change-plan" plan={ownPlan} tiers={catalog.tiers} value={size} onChange={setSize} disabled={busy} />
          <p className="mt-3 text-sm text-subtle">
            The new size starts at your next renewal{sub.renews_at ? `, on ${dateText(sub.renews_at)}` : ''}; this month stays as it is.
          </p>
          <button type="button" className="btn-primary mt-3" disabled={busy || planOption(ownPlan, size).credits === sub.credits_per_month}
            onClick={() => act('change')}>
            {busy ? 'Saving…' : `Change to ${planOption(ownPlan, size).credits} credits for ${money(planOption(ownPlan, size).amount_cents)} a month`}
          </button>
        </div>
      )}
    </div>
  );
}
