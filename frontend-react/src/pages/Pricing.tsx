import Icon from '../components/Icon';
import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { apiFetch } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useToast } from '../lib/toast';
import { notifyCreditsChanged, useCredits } from '../lib/credits';
import { CREDIT_DISCLOSURE, CONSENT_END, SUBSCRIPTION_CONSENT_END, TERMS_VERSION, REFUND_POLICY_VERSION } from '../lib/legal';
import { SupportContact } from './Legal';
import AuthModal from '../components/AuthModal';
import LeadCapture from '../components/LeadCapture';
import PlanSlider from '../components/PlanSlider';
import { HalloweenCorner, Pumpkin, useHalloween } from '../components/Halloween';
import { ChristmasCorner, GiftBow, Snowflake, useChristmas } from '../components/Christmas';
import { christmasBadge, christmasBonusOn } from '../lib/christmas';
import { buildPricesMayBeStale, riseNotice, switchAt } from '../lib/prices2027';
import { BUILD_CATALOG } from '../lib/buildCatalog';
import { BUILD_LAUNCH_BONUS } from '../lib/buildLaunchBonus';
import { bonusOpen, trialAnswer } from '../lib/launchBonus';
import { promoLastDay, promoLastDayShort, SALE_NAME } from '../lib/halloween';
import {
  blackFridayOn, bonusLine, countdownLine, creditsBreakdown, secondsLeft, serverTime, subscriptionPerkLine, subscriptionPerkOn,
} from '../lib/blackFriday';
import {
  formatPrice, generationsText, parseCatalog, planGetsCheaper, planOption, settleCatalog, PACK_KEYS, TIER_KEYS,
  type PackKey, type Catalog, type PromoStatus,
} from '../lib/catalog';
import { useT } from '../lib/i18n';
import { reportPricingView } from '../lib/leadsApi';
import { trackEvent } from '../lib/presence';
import { creditsText, useTiers } from '../lib/scriptforge';
import { isLive, type SubscriptionInfo } from '../lib/subscription';
import { TIER_STRENGTHS } from '../lib/tierStrengths';
import { getSubscription, startSubscriptionCheckout, subscriptionCheckoutStatus } from '../lib/subscriptionApi';

interface PurchaseStatus {
  granted: boolean;
  credits: number;
  bonus_credits: number;
}

/** What the review box is about: a pack, or the monthly plan at a size. */
type Selection = { kind: 'pack'; pack: PackKey } | { kind: 'plan'; credits: number };

// Prices are not defined here: they come from GET /credits/packs (backend
// pricing.py), which also decides whether launch or regular pricing applies,
// and prices every size of the monthly plan.
const FEATURED_PACK: PackKey = 'builder';
const DEFAULT_PLAN_CREDITS = 50;

const PACKS: Record<PackKey, { name: string; blurb: string }> = {
  starter: { name: 'Starter', blurb: 'Try it on a real project.' },
  builder: { name: 'Builder', blurb: 'For servers that ship new scripts every week.' },
};

export default function Pricing() {
  const t = useT();
  const { token } = useAuth();
  const { credits } = useCredits();
  const { show } = useToast();
  const { tiers } = useTiers();
  const [params, setParams] = useSearchParams();
  const [modalMode, setModalMode] = useState<'login' | 'register' | null>(null);
  const [selected, setSelected] = useState<Selection | null>(null);
  const [planCredits, setPlanCredits] = useState(DEFAULT_PLAN_CREDITS);
  const [accepted, setAccepted] = useState(false);
  // The build-time prices (backend/pricing.py, lib/buildCatalog.ts) from the
  // first paint — the prerendered HTML and the first client render quote the
  // same numbers, so nothing flashes "—". GET /credits/packs replaces them only
  // when it quotes something else (settleCatalog). Until it has answered
  // (`serverPromo`), nothing can be picked: checkout sends the server's amount,
  // and the server refuses a stale one with a 409 regardless.
  const [catalog, setCatalog] = useState<Catalog>(BUILD_CATALOG);
  const [serverPromo, setServerPromo] = useState<PromoStatus | null>(null);
  // The one case the build's prices are not painted first: the API had the
  // 2027 prices scheduled when this bundle was built and that moment has
  // passed, so they are probably no longer what the server charges
  // (lib/prices2027.ts). The page then waits for the server's answer.
  const pricesPending = !serverPromo && buildPricesMayBeStale(BUILD_CATALOG.prices_2027, Date.now());
  // The page's clock when the server's last answer arrived: the Black Friday
  // countdown runs on the server's time from there (lib/blackFriday.ts).
  const [receivedAt, setReceivedAt] = useState(0);
  const [now, setNow] = useState(() => Date.now());
  const [catalogError, setCatalogError] = useState(false);
  const [busy, setBusy] = useState(false);
  // The signed-in account's monthly plan, if it has one: no second checkout.
  const [myPlan, setMyPlan] = useState<SubscriptionInfo | null>(null);
  // The FAQ's bonus sentence: the build's answer first (the prerendered HTML
  // says the same), then the API's own — a failed read hides it.
  const [bonusLeft, setBonusLeft] = useState(BUILD_LAUNCH_BONUS);

  useEffect(() => {
    apiFetch<unknown>('/credits/launch-bonus')
      .then((data) => setBonusLeft(bonusOpen(data)))
      .catch(() => setBonusLeft(false));
  }, []);

  useEffect(() => { reportPricingView(!!token); }, [token]);

  useEffect(() => {
    if (!token) { setMyPlan(null); return; }
    getSubscription().then((s) => setMyPlan(isLive(s.subscription) ? s.subscription : null)).catch(() => setMyPlan(null));
  }, [token]);

  useEffect(() => {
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

  // The webhook usually lands a few seconds after Stripe sends the buyer back:
  // poll their own purchase until it is granted, then say what it brought —
  // the new-buyer bonus is only mentioned to a buyer who actually got it.
  function watchPurchase(sessionId: string) {
    let tries = 0;
    const check = () => {
      apiFetch<PurchaseStatus>(`/credits/purchase-status?session_id=${encodeURIComponent(sessionId)}`)
        .then((p) => {
          if (!p.granted) { if (++tries < 10) window.setTimeout(check, 3000); return; }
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
          notifyCreditsChanged();
          getSubscription().then((st) => setMyPlan(isLive(st.subscription) ? st.subscription : null)).catch(() => {});
          show(s.bonus_credits > 0
            ? `Monthly plan active: +${s.credits} credits this month, plus +${s.bonus_credits} bonus credits.`
            : `Monthly plan active: +${s.credits} credits this month.`, 'success');
        })
        .catch(() => { /* the balance badge still refreshes on its own */ });
    };
    window.setTimeout(check, 2000);
  }

  const loadCatalog = useCallback(() => {
    apiFetch<unknown>('/credits/packs').then((data) => {
      const fresh = parseCatalog(data);
      setCatalog((shown) => settleCatalog(shown, fresh));
      setServerPromo(fresh.promo);
      setReceivedAt(Date.now());
      setCatalogError(false);
    })
      .catch(() => setCatalogError(true));
  }, []);
  useEffect(loadCatalog, [loadCatalog]);

  // When a promo starts or ends while the page is open — the launch prices
  // ending, Black Friday starting or ending, the 2027 prices starting — the server has switched: re-read
  // the catalog at that moment rather than guessing client-side. Timed on the
  // server's own clock from its last answer, never the build's.
  useEffect(() => {
    if (!serverPromo) return;
    const skew = Date.parse(serverPromo.server_now) - Date.now();
    const bf = catalog.black_friday;
    const xmas = catalog.christmas;
    const boundaries = [
      serverPromo.active ? Date.parse(serverPromo.ends_at) : NaN,
      bf.status === 'scheduled' ? Date.parse(bf.starts_at) : NaN,
      bf.status === 'live' ? Date.parse(bf.ends_at) : NaN,
      xmas.status === 'scheduled' ? Date.parse(xmas.starts_at) : NaN,
      xmas.status === 'live' ? Date.parse(xmas.ends_at) : NaN,
      switchAt(catalog.prices_2027),
    ].map((at) => at - (Date.now() + skew)).filter((left) => left > 0 && left <= 2_147_000_000);
    if (!boundaries.length) return;
    const id = window.setTimeout(loadCatalog, Math.min(...boundaries) + 1000);
    return () => window.clearTimeout(id);
  }, [serverPromo, catalog.black_friday, catalog.christmas, catalog.prices_2027, loadCatalog]);

  // The Black Friday countdown: once a second while the promo is live.
  const bfOn = !!serverPromo && blackFridayOn(catalog.black_friday, PACK_KEYS.map((key) => catalog[key]));
  useEffect(() => {
    if (!bfOn) return;
    setNow(Date.now());
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [bfOn]);
  const bfSeconds = bfOn && serverPromo ? secondsLeft(catalog.black_friday.ends_at, serverTime(serverPromo.server_now, receivedAt, now)) : 0;
  // The Christmas bonus badge: only once the server says it is live (never the build's catalog).
  const xmasOn = !!serverPromo && christmasBonusOn(Date.now(), catalog.christmas, PACK_KEYS.map((key) => catalog[key]));
  // "Prices go up on …": only on the server's word that the 2027 prices are scheduled and raise something.
  const riseLine = serverPromo ? riseNotice(catalog.prices_2027) : null;
  // The monthly plan's perk line: only while the server says a plan started now gets it.
  const perkLine = !!serverPromo && subscriptionPerkOn(catalog.black_friday) ? subscriptionPerkLine(catalog.black_friday) : null;

  function select(next: Selection) {
    setSelected(next);
    setAccepted(false);
    requestAnimationFrame(() => document.getElementById('purchase-review')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  }

  async function checkout() {
    if (!selected || !accepted || !serverPromo || busy) return;
    if (!token) {
      trackEvent('action', 'Checkout: asked to sign in');
      setModalMode('register');
      return;
    }
    setBusy(true);
    try {
      let url: string;
      if (selected.kind === 'plan') {
        trackEvent('action', 'Opened checkout · monthly');
        const option = planOption(catalog.subscription, selected.credits);
        url = (await startSubscriptionCheckout(option, catalog.subscription.currency, window.location.origin)).checkout_url;
      } else {
        const pack = selected.pack;
        trackEvent('action', `Opened checkout · ${pack}`);
        url = (await apiFetch<{ checkout_url: string }>('/credits/purchase', {
          method: 'POST',
          body: JSON.stringify({
            pack,
            terms_accepted: accepted,
            terms_version: TERMS_VERSION,
            refund_policy_version: REFUND_POLICY_VERSION,
            amount: catalog[pack].amount_cents,
            credits: catalog[pack].credits,
            bonus_credits: catalog[pack].bonus_credits,
            currency: catalog[pack].currency,
            success_url: `${window.location.origin}/pricing?success=1&session_id={CHECKOUT_SESSION_ID}`,
            cancel_url: `${window.location.origin}/pricing`,
          }),
        })).checkout_url;
      }
      window.location.href = url;
    } catch (err: any) {
      show(err?.message || 'Checkout failed', 'error');
    } finally {
      setBusy(false);
    }
  }

  const plan = catalog.subscription;
  const planChoice = planOption(plan, planCredits);
  const selectedPlan = selected?.kind === 'plan' ? planOption(plan, selected.credits) : null;
  const selectedPack = selected?.kind === 'pack' ? catalog[selected.pack] : null;
  const money = (amount: number, currency: string) => new Intl.NumberFormat('en', {
    style: 'currency', currency, currencyDisplay: 'code',
  }).format(amount / 100);
  // Volume saving vs Starter at whatever prices currently apply, over every
  // credit a pack brings (its Black Friday bonus included).
  const cheaperThanStarter = (key: PackKey) => {
    if (key === 'starter') return 0;
    const per = (k: PackKey) => catalog[k].amount_cents / catalog[k].total_credits;
    return Math.round((1 - per(key) / per('starter')) * 100);
  };
  // The sale's last day, not the first day of the regular prices (lib/halloween.ts).
  const promoEnds = catalog.promo.active ? promoLastDay(catalog.promo.ends_at) : null;
  const promoEndsShort = catalog.promo.active ? promoLastDayShort(catalog.promo.ends_at) : null;
  const halloween = useHalloween();
  const christmas = useChristmas();

  const costRows: { what: string; cost: string }[] = tiers ? [
    ...(['standard', 'advanced', 'pro'] as const).filter((k) => tiers[k]).map((k) => ({
      what: `${tiers[k].label} script`, cost: creditsText(tiers[k].credits),
    })),
    ...(tiers.standard ? [{ what: 'Convert a file', cost: creditsText(tiers.standard.credits) }] : []),
    ...(tiers.advanced ? [{ what: 'Convert a resource', cost: creditsText(tiers.advanced.credits) }] : []),
    { what: 'Script plan', cost: 'Free' },
    { what: 'Failed build', cost: 'Free' },
  ] : [];

  return (
    <>
      <section className="relative">
      <HalloweenCorner />
      <ChristmasCorner />
      <div className="page relative pt-12 sm:pt-16 pb-4">
        <div className="max-w-2xl">
          <div className="eyebrow mb-3">Pricing</div>
          <h1 className="h-page">Buy credits once, or get them every month.</h1>
          <p className="lead mt-4">
            Pack credits never expire. A monthly plan adds credits every month{planGetsCheaper(plan) ? ' and costs less per credit as it grows' : ''}; cancel it any time.
            Every button in ScriptForge shows its price before you click it.
          </p>
        </div>
        <div className="mt-6 flex flex-wrap gap-2">
          {typeof credits === 'number' && (
            <span className="badge badge-neutral !text-xs !normal-case !tracking-normal !py-1.5 !px-3">
              <Icon name="credits" />&nbsp;Your balance: {creditsText(credits)}
            </span>
          )}
          {promoEnds && (
            <span className={`badge !text-xs !normal-case !tracking-normal !py-1.5 !px-3 ${halloween ? 'badge-amber' : 'badge-neutral'}`}>
              {halloween && <Pumpkin size={16} className="mr-1" />}{SALE_NAME} prices for packs until {promoEnds}
            </span>
          )}
          {xmasOn && (
            <span className="badge xm-badge !text-xs !normal-case !tracking-normal !py-1.5 !px-3">
              <Snowflake size={14} className="mr-1.5" />{christmasBadge(catalog.christmas)}
            </span>
          )}
          {bfOn && (
            <span className="badge badge-amber !text-xs !normal-case !tracking-normal !py-1.5 !px-3 tabular-nums" role="timer" aria-live="off">
              {countdownLine(bfSeconds)}
            </span>
          )}
        </div>
        {riseLine && <p className="mt-4 max-w-2xl text-sm text-muted">{riseLine}</p>}
      </div>
      </section>

      <section className="page py-8">
        {pricesPending ? (
          !catalogError && <div className="card-quiet text-center text-sm text-muted" role="status">Loading current prices…</div>
        ) : (
        <div className="grid gap-4 md:grid-cols-3">
          {PACK_KEYS.map((key) => {
            const pack = catalog[key];
            const cheaper = cheaperThanStarter(key);
            const isSelected = selected?.kind === 'pack' && selected.pack === key;
            // Builder is the one pack set apart; the others outline when chosen.
            const featured = key === FEATURED_PACK;
            return (
              <div key={key} className={`card relative flex flex-col ${featured ? 'pack-featured' : isSelected ? 'card-accent' : ''}`}>
                {halloween && featured && <Pumpkin size={44} glow className="pointer-events-none absolute -top-6 right-6 rotate-6" />}
                {christmas && featured && <GiftBow size={76} className="pointer-events-none absolute -top-9 right-4 rotate-6" />}
                <div className={`font-display text-lg font-semibold ${featured ? 'text-accent' : ''}`}>{PACKS[key].name}</div>
                <p className="text-sm text-subtle mt-1 md:min-h-[2.5rem]">{PACKS[key].blurb}</p>
                <div className="mt-6 flex flex-wrap items-end gap-x-2">
                  <span className="font-display text-5xl font-bold tabular-nums tracking-tight">
                    {formatPrice(pack.amount_cents, pack.currency)}
                  </span>
                  <span className="pb-2 text-sm text-subtle">one-time</span>
                </div>
                {pack.launch_cents != null && (
                  <div className="mt-1 text-sm text-subtle">{SALE_NAME} price · {formatPrice(pack.regular_cents, pack.currency)} after {promoEndsShort}</div>
                )}
                {bonusLine(pack) && <div className="mt-1 text-sm font-semibold text-accent">{bonusLine(pack)}</div>}
                <ul className="mt-6 flex flex-col gap-2.5 text-sm text-muted flex-1">
                  <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span>
                    <span><strong className="text-ink">{pack.total_credits} credits</strong> · {formatPrice(pack.amount_cents / pack.total_credits, pack.currency)} per credit</span></li>
                  <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span>
                    <span>{generationsText(pack.total_credits, catalog.tiers)}</span></li>
                  <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span><span>Never expire</span></li>
                  {cheaper > 0 && (
                    <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span><span>{cheaper}% cheaper per credit than Starter</span></li>
                  )}
                </ul>
                <button
                  onClick={() => select({ kind: 'pack', pack: key })}
                  disabled={busy || !serverPromo}
                  className={`${featured || isSelected ? 'btn-primary' : 'btn-outline'} btn-block mt-6`}
                >
                  {isSelected ? <><Icon name="check" /> Selected</> : `Choose ${PACKS[key].name}`}
                </button>
              </div>
            );
          })}

          <div id="monthly" className={`card flex flex-col scroll-mt-24 ${selected?.kind === 'plan' ? 'card-accent' : ''}`}>
            <div className="font-display text-lg font-semibold">Monthly</div>
            <p className="text-sm text-subtle mt-1 md:min-h-[2.5rem]">Credits every month.{planGetsCheaper(plan) ? ' Bigger plans cost less per credit.' : ''}</p>
            {myPlan ? (
              <div className="mt-6 flex flex-1 flex-col">
                <p className="text-sm text-muted">
                  You’re on <strong className="text-ink">{myPlan.credits_per_month} credits a month</strong>.
                  Change its size or cancel it in your account.
                </p>
                <Link to="/dashboard#subscription" className="btn-outline btn-block mt-auto">Manage your plan</Link>
              </div>
            ) : (
              <>
                <div className="mt-5 flex-1">
                  <PlanSlider id="plan-credits" plan={plan} tiers={catalog.tiers} value={planCredits}
                    onChange={(c) => { setPlanCredits(c); if (selected?.kind === 'plan') setSelected({ kind: 'plan', credits: c }); }} />
                  {perkLine && <p className="mt-4 text-sm font-semibold text-accent">{perkLine}</p>}
                  <ul className="mt-4 flex flex-col gap-2 text-sm text-muted">
                    <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span>
                      <span>Unused credits carry over once, up to {plan.carry_over_pct}% of the plan; the rest expire at the end of the month</span></li>
                    <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span><span>Cancel any time in your account</span></li>
                  </ul>
                </div>
                <button
                  onClick={() => select({ kind: 'plan', credits: planChoice.credits })}
                  disabled={busy || !serverPromo}
                  className={`${selected?.kind === 'plan' ? 'btn-primary' : 'btn-outline'} btn-block mt-6`}
                >
                  {selected?.kind === 'plan' ? <><Icon name="check" /> Selected</> : `Choose ${planChoice.credits} a month`}
                </button>
              </>
            )}
          </div>
        </div>
        )}
        {catalogError && <p role="alert" className="mt-6 text-center text-red-400">Could not load current prices. Reload the page before buying credits.</p>}
        <p className="mt-6 text-center text-sm text-muted">Every pack and plan works with every model and the Converter. Subscription credits are spent before pack credits.</p>

        <section aria-labelledby="models-title" className="mt-10">
          <h2 id="models-title" className="h-card">Which model for which script</h2>
          <p className="mt-1 text-sm text-muted">You pick the model per message in ScriptForge; its price is on the button.</p>
          <div className="mt-4 grid gap-3 md:grid-cols-3">
            {TIER_KEYS.map((key) => (
              <div key={key} className="card-quiet !p-5">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="font-display font-semibold">{catalog.tiers[key].label}</span>
                  <span className="text-sm tabular-nums text-muted">{creditsText(catalog.tiers[key].credits)}</span>
                </div>
                <p className="mt-2 text-sm font-semibold text-ink">{TIER_STRENGTHS[key].bestFor}</p>
                <p className="mt-1 text-sm text-muted">{TIER_STRENGTHS[key].examples}</p>
              </div>
            ))}
          </div>
        </section>

        {selected && (selectedPack || selectedPlan) && (
          <div id="purchase-review" className="card scroll-mt-24 mx-auto mt-8 max-w-2xl">
            <h2 className="h-card">Review your purchase</h2>
            {selectedPack && (
              <div aria-live="polite" className="mt-3 space-y-1 text-muted">
                <p className="font-semibold text-ink">{selectedPack.label}</p>
                <p>
                  {selectedPack.total_credits} RPForge Credits{selectedPack.bonus_credits > 0 && ` (${creditsBreakdown(selectedPack)})`} for
                  AI generation within RPForge. They never expire.
                </p>
                <p className="text-lg font-semibold text-accent">Total: {money(selectedPack.amount_cents, selectedPack.currency)} · One-time payment</p>
                <p className="text-sm text-subtle">If you choose a local currency in Stripe, review its converted total before paying.</p>
              </div>
            )}
            {selectedPlan && (
              <div aria-live="polite" className="mt-3 space-y-1 text-muted">
                <p className="font-semibold text-ink">Monthly plan — {selectedPlan.credits} credits a month</p>
                <p>{selectedPlan.credits} RPForge Credits each month for AI generation within RPForge.</p>
                <p className="text-lg font-semibold text-accent">Total: {money(selectedPlan.amount_cents, plan.currency)} a month · Renews every month until you cancel</p>
                <p className="text-sm">
                  A month’s credits expire at the end of that month. When the plan renews, up to {Math.floor(selectedPlan.credits * plan.carry_over_pct / 100)} unused
                  credits carry over for one more month. Cancel in your account at any time: the plan and its credits last until the month you paid for ends.
                </p>
                {perkLine && (
                  <p className="text-sm font-semibold text-accent">
                    {perkLine} Carried credits still carry over only once, and cancelling ends the perk.
                  </p>
                )}
                <p className="text-sm text-subtle">If you choose a local currency in Stripe, review its converted total before paying.</p>
              </div>
            )}
            <p className="mt-4 text-sm text-muted leading-relaxed">{CREDIT_DISCLOSURE}</p>
            <p className="mt-2 text-sm text-muted">Email verification is required to use generation features.</p>
            <form className="mt-6" onSubmit={event => { event.preventDefault(); void checkout(); }}>
              <div className="flex items-start gap-3">
                <input id="purchase-consent" type="checkbox" required checked={accepted}
                  disabled={busy} onChange={event => setAccepted(event.target.checked)}
                  className="mt-1 h-5 w-5 shrink-0 accent-amber-500" />
                <label htmlFor="purchase-consent" className="text-sm text-muted leading-relaxed">
                  I agree to the <Link to="/terms" target="_blank" rel="noopener noreferrer" className="link">Terms of Service</Link> and <Link to="/refund-policy" target="_blank" rel="noopener noreferrer" className="link">Refund Policy</Link>{selectedPlan ? SUBSCRIPTION_CONSENT_END : CONSENT_END}
                </label>
              </div>
              <button type="submit" disabled={!accepted || busy} className="btn-primary btn-block btn-lg mt-5">
                {busy ? 'Opening checkout…' : token ? 'Continue to Stripe Checkout' : 'Sign in to continue to checkout'}
              </button>
            </form>
          </div>
        )}

        {/* What each action costs, in one row instead of a table. */}
        <div className="cost-list mt-10 flex flex-wrap items-center gap-x-6 gap-y-3 border-y border-line py-5">
          <span className="eyebrow">What a credit buys</span>
          {costRows.map((r) => (
            <span key={r.what} className="text-sm">
              <span className="text-muted">{r.what}</span>{' '}
              <strong className="font-semibold tabular-nums text-ink">{r.cost}</strong>
            </span>
          ))}
        </div>
        <p className="mt-4 text-xs text-subtle">
          Prices in EUR; you may be charged in your local currency.{' '}
          <Link to="/terms" target="_blank" rel="noopener noreferrer" className="link">Terms</Link> ·{' '}
          <Link to="/refund-policy" target="_blank" rel="noopener noreferrer" className="link">Refund Policy</Link> ·{' '}
          <Link to="/privacy" target="_blank" rel="noopener noreferrer" className="link">Privacy</Link> · Support: <SupportContact />
        </p>
      </section>

      <section className="page-narrow py-12">
        <h2 className="h-section text-center">Questions</h2>
        <div className="mt-8 flex flex-col gap-3">
          <details className="card !p-5">
            <summary className="cursor-pointer font-semibold">How do credits work?</summary>
            <p className="mt-3 text-sm text-muted">
              Each message that generates or changes a script costs the price of the model you picked; the button shows it
              before you send. Planning a script first is free. Credits from a monthly plan are spent first, then pack credits.
            </p>
          </details>
          <details className="card !p-5">
            <summary className="cursor-pointer font-semibold">Do credits expire?</summary>
            <p className="mt-3 text-sm text-muted">
              Pack credits never expire. A monthly plan’s credits are for that month: when the plan renews, unused credits
              carry over once, up to {plan.carry_over_pct}% of the plan, and the rest expire. The Account page shows when yours expire.
            </p>
          </details>
          <details className="card !p-5">
            <summary className="cursor-pointer font-semibold">How do I change or cancel the monthly plan?</summary>
            <p className="mt-3 text-sm text-muted">
              In your account. Cancelling is one click: the plan stops renewing, and it and its credits last until the end of
              the month you paid for. A new size starts at the next renewal; the month you’re in stays as it is.
            </p>
          </details>
          <details className="card !p-5">
            <summary className="cursor-pointer font-semibold">What if a generation fails?</summary>
            <p className="mt-3 text-sm text-muted">
              It's free. A build that comes back incomplete, whose Lua still won't compile after the automatic retry, or
              that ends in a model error is not delivered, and its credits go back automatically. So does a fix that
              doesn't apply or still fails the checks. A delivered result is charged, so test it on a dev server first.
            </p>
          </details>
          <details className="card !p-5">
            <summary className="cursor-pointer font-semibold">{t('pricing.faq.trial.q')}</summary>
            <p className="mt-3 text-sm text-muted">{trialAnswer(t, bonusLeft)}</p>
          </details>
        </div>
        <LeadCapture className="mt-10" />
        <div className="mt-10 text-center">
          <Link to="/scriptforge" className="btn-outline">Open ScriptForge</Link>
        </div>
      </section>

      <AuthModal
        mode={modalMode}
        onClose={() => setModalMode(null)}
        onSwitchMode={setModalMode}
        onSuccess={() => {
          setModalMode(null);
          // Require a fresh click using the current authenticated render.
          // Avoid an automatic checkout with a stale token/consent closure.
          show('Signed in. Review your purchase and continue to checkout.', 'success');
        }}
      />
    </>
  );
}
