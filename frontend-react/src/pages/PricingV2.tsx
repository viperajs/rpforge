import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router';
import Icon from '../components/Icon';
import AuthModal from '../components/AuthModal';
import { CryptoSubmit, CryptoTotal, PayWithSelector } from '../components/PayWith';
import LeadCapture from '../components/LeadCapture';
import { SupportContact } from './Legal';
import { apiFetch } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useCredits } from '../lib/credits';
import { formatPrice, generationsText } from '../lib/catalog';
import {
  actionCost, isV2Catalog, legacyPlanNote, parseCatalogV2, perCredit, planName, rolloverLine, sameV2Prices,
  type CatalogV2, type V2Pack, type V2Plan,
} from '../lib/creditsV2';
import { promoLastDay } from '../lib/halloween';
import { CREDIT_DISCLOSURE, CONSENT_END, SUBSCRIPTION_CONSENT_END, TERMS_VERSION_V2, REFUND_POLICY_VERSION } from '../lib/legal';
import { reportPricingView } from '../lib/leadsApi';
import { trackEvent } from '../lib/presence';
import { creditsText } from '../lib/scriptforge';
import { isLive, type SubscriptionInfo } from '../lib/subscription';
import { getSubscription, startSubscriptionCheckout } from '../lib/subscriptionApi';
import { checkoutTracking, metaTrack } from '../lib/metaTracking';
import { useToast } from '../lib/toast';
import { usePayMethod } from '../lib/usePayMethod';

/** Pricing once the server is on credits v2 (backend pricing.py CREDITS_V2_*):
 * the three monthly plans, the Starter pack and what common actions cost in
 * credits. Every number is the server's — the catalog it sent, or the one the
 * build read from it — and nothing can be picked until the server has
 * answered this page load. One price per item: the price it is sold at. */

type Selection = { kind: 'pack'; key: string } | { kind: 'plan'; key: string };

/** Who each plan is for — copy only; names, credits and prices are the server's. */
const BLURBS: Record<string, string> = {
  basic: 'For a server that adds a script now and then.',
  pro: 'For servers that ship new scripts every week.',
  max: 'For teams and script sellers who build all month.',
  starter: 'Try it on a real project. No plan needed.',
};
const FEATURED_PLAN = 'pro';

interface Props {
  initial: CatalogV2;
  /** `initial` is the server's answer to this page load, not the build's. */
  fromServer: boolean;
  /** The server answered with the old catalog after all. */
  onV1: () => void;
  planTick: number;
}

export default function PricingV2({ initial, fromServer, onV1, planTick }: Props) {
  const { token } = useAuth();
  const { credits } = useCredits();
  const { show } = useToast();
  const [catalog, setCatalog] = useState(initial);
  const [loaded, setLoaded] = useState(fromServer);
  const [catalogError, setCatalogError] = useState(false);
  const [selected, setSelected] = useState<Selection | null>(null);
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [modalMode, setModalMode] = useState<'login' | 'register' | null>(null);
  const [myPlan, setMyPlan] = useState<SubscriptionInfo | null>(null);

  useEffect(() => { reportPricingView(!!token); }, [token]);

  useEffect(() => {
    if (!token) { setMyPlan(null); return; }
    getSubscription().then((s) => setMyPlan(isLive(s.subscription) ? s.subscription : null)).catch(() => setMyPlan(null));
  }, [token, planTick]);

  // The build's catalog is only what the first paint shows: the server's own
  // replaces it when it quotes anything else, and checkout waits for it.
  const loadCatalog = useCallback(() => {
    apiFetch<unknown>('/credits/packs').then((data) => {
      if (!isV2Catalog(data)) { onV1(); return; }
      const fresh = parseCatalogV2(data);
      setCatalog((shown) => (sameV2Prices(shown, fresh) ? shown : fresh));
      setLoaded(true);
      setCatalogError(false);
    }).catch(() => setCatalogError(true));
  }, [onV1]);
  useEffect(() => { if (!fromServer) loadCatalog(); }, [fromServer, loadCatalog]);

  const pack = (key: string): V2Pack | undefined => catalog.packs.find((p) => p.key === key);
  const plan = (key: string): V2Plan | undefined => catalog.plans.find((p) => p.key === key);
  const selectedPack = selected?.kind === 'pack' ? pack(selected.key) ?? null : null;
  const selectedPlan = selected?.kind === 'plan' ? plan(selected.key) ?? null : null;
  const money = (amount: number, currency: string) => new Intl.NumberFormat('en', {
    style: 'currency', currency, currencyDisplay: 'code',
  }).format(amount / 100);

  // "Pay with: Card / Crypto (USDC)" in the review box (lib/usePayMethod.ts).
  // Card is the checkout below, untouched; Crypto makes an order for the pack
  // and opens /pay-crypto in a new tab.
  const pay = usePayMethod(selected?.kind ?? null, selectedPack ? {
    key: selectedPack.key, amount_cents: selectedPack.amount_cents, currency: selectedPack.currency,
    credits: selectedPack.credits, bonus_credits: 0,
  } : null, catalog);
  const byCrypto = pay.method === 'crypto' && !!selectedPack;

  function select(next: Selection) {
    setSelected(next);
    setAccepted(false);
    pay.selected(next.kind);
    requestAnimationFrame(() => document.getElementById('purchase-review')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  }

  async function checkout() {
    if (!accepted || !loaded || busy || (!selectedPack && !selectedPlan)) return;
    if (!token) {
      trackEvent('action', 'Checkout: asked to sign in');
      setModalMode('register');
      return;
    }
    setBusy(true);
    try {
      let url: string;
      if (selectedPlan) {
        trackEvent('action', `Opened checkout · ${selectedPlan.key}`);
        metaTrack('InitiateCheckout', {
          value: selectedPlan.amount_cents / 100, currency: selectedPlan.currency.toUpperCase(),
          content_name: 'RPForge monthly plan', num_items: 1,
        });
        url = (await startSubscriptionCheckout(selectedPlan, selectedPlan.currency, window.location.origin, TERMS_VERSION_V2)).checkout_url;
      } else {
        const item = selectedPack!;
        trackEvent('action', `Opened checkout · ${item.key}`);
        metaTrack('InitiateCheckout', {
          value: item.amount_cents / 100, currency: item.currency.toUpperCase(),
          content_name: 'RPForge credit pack', num_items: 1,
        });
        url = (await apiFetch<{ checkout_url: string }>('/credits/purchase', {
          method: 'POST',
          body: JSON.stringify({
            pack: item.key,
            terms_accepted: accepted,
            terms_version: TERMS_VERSION_V2,
            refund_policy_version: REFUND_POLICY_VERSION,
            amount: item.amount_cents,
            credits: item.credits,
            bonus_credits: 0,
            currency: item.currency,
            success_url: `${window.location.origin}/pricing?success=1&session_id={CHECKOUT_SESSION_ID}`,
            cancel_url: `${window.location.origin}/pricing`,
            // Meta tracking: the cookie choice, and with consent what the server's Purchase event needs.
            ...checkoutTracking(),
          }),
        })).checkout_url;
      }
      window.location.href = url;
    } catch (err: any) {
      show(err?.message || 'Checkout failed', 'error');
      // A price the server no longer quotes (a 409): show what it quotes now.
      loadCatalog();
    } finally {
      setBusy(false);
    }
  }

  async function payWithCrypto() {
    if (!selectedPack || !accepted || !loaded || busy || pay.made) return;
    if (!token) {
      trackEvent('action', 'Checkout: asked to sign in');
      setModalMode('register');
      return;
    }
    setBusy(true);
    trackEvent('action', `Crypto order · ${selectedPack.key}`);
    const result = await pay.create(TERMS_VERSION_V2, REFUND_POLICY_VERSION);
    if (!result.made) trackEvent('error', `Crypto order failed: ${result.code}`);
    // A price the server no longer quotes (a 409): show what it quotes now.
    if (result.stale) loadCatalog();
    setBusy(false);
  }

  const myPlanName = myPlan ? planName(catalog.plans, myPlan.plan_key) : null;
  const legacyNote = legacyPlanNote(myPlan, promoLastDay, (cents) => formatPrice(cents, catalog.currency));
  const standard = catalog.tiers.standard.credits;

  return (
    <>
      <section className="relative">
        <div className="page relative pt-12 sm:pt-16 pb-4">
          <div className="max-w-2xl">
            <div className="eyebrow mb-3">Pricing</div>
            <h1 className="h-page">Credits that follow what each build costs.</h1>
            <p className="lead mt-4">
              Pick a monthly plan, or buy the Starter pack once. Every action shows what it will use before you run it,
              and a build that fails costs nothing.
            </p>
          </div>
          {typeof credits === 'number' && (
            <div className="mt-6 flex flex-wrap gap-2">
              <span className="badge badge-neutral !text-xs !normal-case !tracking-normal !py-1.5 !px-3">
                <Icon name="credits" />&nbsp;Your balance: {creditsText(credits)}
              </span>
            </div>
          )}
        </div>
      </section>

      <section className="page py-8">
        {myPlan && (
          <div className="notice notice-accent mb-6" role="status">
            <Icon name="credits" />
            <div>
              <p>
                You’re on <strong>{myPlanName ?? `${myPlan.credits_per_month} credits a month`}</strong>.{' '}
                <Link to="/dashboard#subscription" className="link">Change or cancel it in your account.</Link>
              </p>
              {legacyNote && <p className="mt-1">{legacyNote}</p>}
            </div>
          </div>
        )}
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {catalog.plans.map((p) => {
            const isSelected = selected?.kind === 'plan' && selected.key === p.key;
            const featured = p.key === FEATURED_PLAN;
            return (
              <div key={p.key} className={`card relative flex flex-col ${featured || isSelected ? 'card-accent' : ''}`}>
                <div className={`font-display text-lg font-semibold ${featured ? 'text-accent' : ''}`}>{p.label}</div>
                <p className="text-sm text-subtle mt-1 md:min-h-[2.5rem]">{BLURBS[p.key] ?? ''}</p>
                <div className="mt-6 flex flex-wrap items-end gap-x-2">
                  <span className="font-display text-5xl font-bold tabular-nums tracking-tight">{formatPrice(p.amount_cents, p.currency)}</span>
                  <span className="pb-2 text-sm text-subtle">a month</span>
                </div>
                <ul className="mt-6 flex flex-col gap-2.5 text-sm text-muted flex-1">
                  <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span>
                    <span><strong className="text-ink">{p.credits} credits</strong> every month · {perCredit(p.amount_cents, p.credits, p.currency)} per credit</span></li>
                  <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span>
                    <span>{generationsText(p.credits, catalog.tiers)}</span></li>
                  <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span><span>{rolloverLine(p)}</span></li>
                  <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span><span>Cancel any time in your account</span></li>
                </ul>
                {myPlan ? (
                  <Link to="/dashboard#subscription" className="btn-outline btn-block mt-6">
                    {myPlan.plan_key === p.key ? 'Your plan · manage' : 'Manage your plan'}
                  </Link>
                ) : (
                  <button onClick={() => select({ kind: 'plan', key: p.key })} disabled={busy || !loaded}
                    className={`${featured || isSelected ? 'btn-primary' : 'btn-outline'} btn-block mt-6`}>
                    {isSelected ? <><Icon name="check" /> Selected</> : `Choose ${p.label}`}
                  </button>
                )}
              </div>
            );
          })}
          {catalog.packs.map((p) => {
            const isSelected = selected?.kind === 'pack' && selected.key === p.key;
            return (
              <div key={p.key} className={`card relative flex flex-col ${isSelected ? 'card-accent' : ''}`}>
                <div className="font-display text-lg font-semibold">{p.label}</div>
                <p className="text-sm text-subtle mt-1 md:min-h-[2.5rem]">{BLURBS[p.key] ?? ''}</p>
                <div className="mt-6 flex flex-wrap items-end gap-x-2">
                  <span className="font-display text-5xl font-bold tabular-nums tracking-tight">{formatPrice(p.amount_cents, p.currency)}</span>
                  <span className="pb-2 text-sm text-subtle">one-time</span>
                </div>
                <ul className="mt-6 flex flex-col gap-2.5 text-sm text-muted flex-1">
                  <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span>
                    <span><strong className="text-ink">{p.credits} credits</strong> · {perCredit(p.amount_cents, p.credits, p.currency)} per credit</span></li>
                  <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span>
                    <span>{generationsText(p.credits, catalog.tiers)}</span></li>
                  <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span><span>Never expire</span></li>
                  <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span><span>No renewal, nothing to cancel</span></li>
                </ul>
                <button onClick={() => select({ kind: 'pack', key: p.key })} disabled={busy || !loaded}
                  className={`${isSelected ? 'btn-primary' : 'btn-outline'} btn-block mt-6`}>
                  {isSelected ? <><Icon name="check" /> Selected</> : `Choose ${p.label}`}
                </button>
              </div>
            );
          })}
        </div>
        {catalogError && <p role="alert" className="mt-6 text-center text-red-400">Could not load current prices. Reload the page before buying credits.</p>}
        <p className="mt-6 text-center text-sm text-muted">
          Every plan and the Starter pack work with every model and tool. Monthly credits are spent first, then pack credits.
        </p>

        {selected && (selectedPack || selectedPlan) && (
          <div id="purchase-review" className="card scroll-mt-24 mx-auto mt-8 max-w-2xl">
            <h2 className="h-card">Review your purchase</h2>
            {selectedPack && (
              <div aria-live="polite" className="mt-3 space-y-1 text-muted">
                <p className="font-semibold text-ink">{selectedPack.label}</p>
                <p>{selectedPack.credits} RPForge Credits for AI generation within RPForge. They never expire.</p>
                {byCrypto ? <CryptoTotal pay={pay} approx={money(selectedPack.amount_cents, selectedPack.currency)} /> : (
                  <>
                    <p className="text-lg font-semibold text-accent">Total: {money(selectedPack.amount_cents, selectedPack.currency)} · One-time payment</p>
                    <p className="text-sm text-subtle">If you choose a local currency in Stripe, review its converted total before paying.</p>
                  </>
                )}
              </div>
            )}
            {selectedPlan && (
              <div aria-live="polite" className="mt-3 space-y-1 text-muted">
                <p className="font-semibold text-ink">{selectedPlan.label} — {selectedPlan.credits} credits a month</p>
                <p>{selectedPlan.credits} RPForge Credits each month for AI generation within RPForge.</p>
                <p className="text-lg font-semibold text-accent">Total: {money(selectedPlan.amount_cents, selectedPlan.currency)} a month · Renews every month until you cancel</p>
                <p className="text-sm">
                  A month’s credits expire at the end of that month. When the plan renews, up to {selectedPlan.rollover_cap} unused
                  credits roll over for one more month; rolled-over credits don’t roll over again. Cancel in your account at any
                  time: the plan and its credits last until the month you paid for ends.
                </p>
                <p className="text-sm text-subtle">If you choose a local currency in Stripe, review its converted total before paying.</p>
              </div>
            )}
            <p className="mt-4 text-sm text-muted leading-relaxed">{CREDIT_DISCLOSURE}</p>
            <p className="mt-2 text-sm text-muted">Email verification is required to use generation features.</p>
            <form className="mt-6" onSubmit={(event) => { event.preventDefault(); void (byCrypto ? payWithCrypto() : checkout()); }}>
              <PayWithSelector pay={pay} disabled={busy} />
              <div className="flex items-start gap-3">
                <input id="purchase-consent" type="checkbox" required checked={accepted}
                  disabled={busy || (byCrypto && !!pay.made)} onChange={(event) => setAccepted(event.target.checked)}
                  className="mt-1 h-5 w-5 shrink-0 accent-amber-500" />
                <label htmlFor="purchase-consent" className="text-sm text-muted leading-relaxed">
                  I agree to the <Link to="/terms" target="_blank" rel="noopener noreferrer" className="link">Terms of Service</Link> and <Link to="/refund-policy" target="_blank" rel="noopener noreferrer" className="link">Refund Policy</Link>{selectedPlan ? SUBSCRIPTION_CONSENT_END : CONSENT_END}
                </label>
              </div>
              {byCrypto ? <CryptoSubmit pay={pay} accepted={accepted} busy={busy} signedIn={!!token} /> : (
                <button type="submit" disabled={!accepted || busy} className="btn-primary btn-block btn-lg mt-5">
                  {busy ? 'Opening checkout…' : token ? 'Continue to Stripe Checkout' : 'Sign in to continue to checkout'}
                </button>
              )}
            </form>
          </div>
        )}

        <section aria-labelledby="actions-title" className="mt-12">
          <h2 id="actions-title" className="h-card">What actions cost</h2>
          <p className="mt-1 max-w-3xl text-sm text-muted">
            A credit pays for what an action costs to run, so a bigger model or a bigger job uses more. You see the price
            before every action. Where it says “up to”, you are charged for what the run really used and never more
            than the price you saw.
          </p>
          <div className="table-scroll mt-4">
            <table className="data-table">
              <thead>
                <tr><th>Action</th><th className="num">Credits</th><th>Notes</th></tr>
              </thead>
              <tbody>
                {catalog.actions.map((a) => (
                  <tr key={a.key}>
                    <td>{a.label}</td>
                    <td className="num tabular-nums"><strong className="font-semibold text-ink">{actionCost(a)}</strong></td>
                    <td className="text-subtle">{a.note ?? ''}</td>
                  </tr>
                ))}
                <tr>
                  <td>A build or fix that fails</td>
                  <td className="num"><strong className="font-semibold text-ink">Free</strong></td>
                  <td className="text-subtle">its credits go back automatically</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <p className="mt-6 text-xs text-subtle">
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
              Each action uses credits for what it costs to run: a Standard build uses {creditsText(standard)}, a bigger model
              or a bigger job more. The price is on the button and in a line under it (“This will use ~{standard} credits”)
              before you send anything. Planning a script first is free.
            </p>
          </details>
          <details className="card !p-5">
            <summary className="cursor-pointer font-semibold">What does “up to” mean?</summary>
            <p className="mt-3 text-sm text-muted">
              Fix my script, the Converter and very large builds are charged by what the run really used. The price you see
              first is the most it can cost; if the run used less, you pay less, and you never pay more.
            </p>
          </details>
          <details className="card !p-5">
            <summary className="cursor-pointer font-semibold">Do credits expire?</summary>
            <p className="mt-3 text-sm text-muted">
              Starter pack credits never expire. A monthly plan’s credits are for that month: when the plan renews, unused credits
              roll over once, up to one month’s credits, and the rest expire. Monthly credits are spent first, so your pack
              credits wait. The Account page shows when yours expire.
            </p>
          </details>
          <details className="card !p-5">
            <summary className="cursor-pointer font-semibold">I had credits before the change. What happened to them?</summary>
            <p className="mt-3 text-sm text-muted">
              They were converted on {promoLastDay(new Date(Date.parse(catalog.credits_v2.starts_at) + 1).toISOString())}: one old credit, which
              bought one Standard build, became {creditsText(standard)}, the price of one Standard build now. Nothing was
              rounded down. A monthly plan from before keeps its price and its terms until {promoLastDay(catalog.legacy_plans_until)}.
            </p>
          </details>
          <details className="card !p-5">
            <summary className="cursor-pointer font-semibold">How do I change or cancel a monthly plan?</summary>
            <p className="mt-3 text-sm text-muted">
              In your account. Cancelling is one click: the plan stops renewing, and it and its credits last until the end of
              the month you paid for. Another plan starts at the next renewal; the month you’re in stays as it is.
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
            <summary className="cursor-pointer font-semibold">Is there a free trial?</summary>
            <p className="mt-3 text-sm text-muted">
              You get {creditsText(catalog.signup_credits)} when you verify your email, enough for one Standard build. After
              that you pick a monthly plan or buy the Starter pack.
            </p>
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
          show('Signed in. Review your purchase and continue to checkout.', 'success');
        }}
      />
    </>
  );
}
