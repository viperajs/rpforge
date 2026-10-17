import Icon from '../components/Icon';
import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { apiFetch } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useToast } from '../lib/toast';
import { notifyCreditsChanged, useCredits } from '../lib/credits';
import { CREDIT_DISCLOSURE, CONSENT_END, TERMS_VERSION, REFUND_POLICY_VERSION } from '../lib/legal';
import { SupportContact } from './Legal';
import AuthModal from '../components/AuthModal';
import { BUILD_CATALOG } from '../lib/buildCatalog';
import { BUILD_LAUNCH_BONUS } from '../lib/buildLaunchBonus';
import { bonusOpen, trialAnswer } from '../lib/launchBonus';
import { parseCatalog, settleCatalog, PACK_KEYS, type PackKey, type Catalog, type PromoStatus } from '../lib/catalog';
import { useT } from '../lib/i18n';
import { trackEvent } from '../lib/presence';
import { creditsText, useTiers } from '../lib/scriptforge';

interface PurchaseStatus {
  granted: boolean;
  credits: number;
  bonus_credits: number;
}

// Prices are not defined here: they come from GET /credits/packs (backend
// pricing.py), which also decides whether launch or regular pricing applies.
const FEATURED_PACK: PackKey = 'builder';

const PACKS: Record<PackKey, { name: string; blurb: string }> = {
  starter: { name: 'Starter', blurb: 'Try it on a real project.' },
  builder: { name: 'Builder', blurb: 'For servers that ship new scripts every week.' },
  studio: { name: 'Studio', blurb: 'For networks and RP studios.' },
};

export default function Pricing() {
  const t = useT();
  const { token } = useAuth();
  const { credits } = useCredits();
  const { show } = useToast();
  const { tiers } = useTiers();
  const [params, setParams] = useSearchParams();
  const [modalMode, setModalMode] = useState<'login' | 'register' | null>(null);
  const [selectedPack, setSelectedPack] = useState<PackKey | null>(null);
  const [accepted, setAccepted] = useState(false);
  // The build-time prices (backend/pricing.py, lib/buildCatalog.ts) from the
  // first paint — the prerendered HTML and the first client render quote the
  // same numbers, so nothing flashes "—". GET /credits/packs replaces them only
  // when it quotes something else (settleCatalog). Until it has answered
  // (`serverPromo`), no pack can be picked: checkout sends the server's amount,
  // and the server refuses a stale one with a 409 regardless.
  const [catalog, setCatalog] = useState<Catalog>(BUILD_CATALOG);
  const [serverPromo, setServerPromo] = useState<PromoStatus | null>(null);
  const [catalogError, setCatalogError] = useState(false);
  const [busy, setBusy] = useState<PackKey | null>(null);
  // The FAQ's bonus sentence: the build's answer first (the prerendered HTML
  // says the same), then the API's own — a failed read hides it.
  const [bonusLeft, setBonusLeft] = useState(BUILD_LAUNCH_BONUS);

  useEffect(() => {
    apiFetch<unknown>('/credits/launch-bonus')
      .then((data) => setBonusLeft(bonusOpen(data)))
      .catch(() => setBonusLeft(false));
  }, []);

  useEffect(() => {
    if (params.get('success') === '1') {
      trackEvent('action', 'Returned from checkout');
      show('Returned from checkout. Your balance updates after payment confirmation.', 'info');
      notifyCreditsChanged();
      const sessionId = params.get('session_id');
      params.delete('success');
      params.delete('session_id');
      setParams(params, { replace: true });
      if (sessionId && token) watchPurchase(sessionId);
    }
  }, [params, setParams, show, token]);

  // The webhook usually lands a few seconds after Stripe sends the buyer back:
  // poll their own purchase until it is granted, then say what it brought —
  // the launch bonus is only mentioned to a buyer who actually got it.
  function watchPurchase(sessionId: string) {
    let tries = 0;
    const check = () => {
      apiFetch<PurchaseStatus>(`/credits/purchase-status?session_id=${encodeURIComponent(sessionId)}`)
        .then((p) => {
          if (!p.granted) { if (++tries < 10) window.setTimeout(check, 3000); return; }
          notifyCreditsChanged();
          show(p.bonus_credits > 0
            ? `Payment confirmed: +${p.credits} credits, plus +${p.bonus_credits} launch bonus credits.`
            : `Payment confirmed: +${p.credits} credits.`, 'success');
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
      setCatalogError(false);
    })
      .catch(() => setCatalogError(true));
  }, []);
  useEffect(loadCatalog, [loadCatalog]);

  // When launch pricing ends while the page is open, the server has switched
  // to regular prices: re-read them rather than guessing client-side. No
  // countdown is shown — just the date. Timed on the server's own clock from
  // its last answer, never the build's.
  useEffect(() => {
    if (!serverPromo?.active) return;
    const skew = Date.parse(serverPromo.server_now) - Date.now();
    const left = Date.parse(serverPromo.ends_at) - (Date.now() + skew);
    if (left <= 0 || left > 2_147_000_000) return;
    const id = window.setTimeout(loadCatalog, left + 1000);
    return () => window.clearTimeout(id);
  }, [serverPromo, loadCatalog]);

  function selectPack(pack: PackKey) {
    setSelectedPack(pack);
    setAccepted(false);
    requestAnimationFrame(() => document.getElementById('purchase-review')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  }

  async function checkout() {
    if (!selectedPack || !accepted || !serverPromo || busy) return;
    if (!token) {
      trackEvent('action', 'Checkout: asked to sign in');
      setModalMode('register');
      return;
    }
    const pack = selectedPack;
    trackEvent('action', `Opened checkout · ${pack}`);
    setBusy(pack);
    try {
      const data = await apiFetch<{ checkout_url: string }>('/credits/purchase', {
        method: 'POST',
        body: JSON.stringify({
          pack,
          terms_accepted: accepted,
          terms_version: TERMS_VERSION,
          refund_policy_version: REFUND_POLICY_VERSION,
          amount: catalog[pack].amount_cents,
          credits: catalog[pack].credits,
          currency: catalog[pack].currency,
          success_url: `${window.location.origin}/pricing?success=1&session_id={CHECKOUT_SESSION_ID}`,
          cancel_url: `${window.location.origin}/pricing`,
        }),
      });
      window.location.href = data.checkout_url;
    } catch (err: any) {
      show(err?.message || 'Checkout failed', 'error');
    } finally {
      setBusy(null);
    }
  }

  const selected = selectedPack ? catalog[selectedPack] : null;
  const money = (amount: number, currency: string) => new Intl.NumberFormat('en', {
    style: 'currency', currency, currencyDisplay: 'code',
  }).format(amount / 100);
  const euro = (amount: number, currency: string) => new Intl.NumberFormat('en', {
    style: 'currency', currency,
  }).format(amount / 100);
  // Volume saving vs Starter at whatever prices currently apply.
  const cheaperThanStarter = (key: PackKey) => {
    if (key === 'starter') return 0;
    const per = (k: PackKey) => catalog[k].amount_cents / catalog[k].credits;
    return Math.round((1 - per(key) / per('starter')) * 100);
  };
  const promoEnds = catalog.promo.active
    ? new Date(catalog.promo.ends_at).toLocaleDateString(undefined, { month: 'long', day: 'numeric', year: 'numeric' })
    : null;

  const costRows: { what: string; cost: string }[] = tiers ? [
    ...(['standard', 'advanced', 'pro'] as const).filter((k) => tiers[k]).map((k) => ({
      what: `${tiers[k].label} script`, cost: creditsText(tiers[k].credits),
    })),
    ...(tiers.standard ? [{ what: 'Convert a file', cost: creditsText(tiers.standard.credits) }] : []),
    ...(tiers.advanced ? [{ what: 'Convert a resource', cost: creditsText(tiers.advanced.credits) }] : []),
    { what: 'Plan', cost: 'Free' },
    { what: 'Failed build', cost: 'Free' },
  ] : [];

  return (
    <>
      <section className="page pt-12 sm:pt-16 pb-4">
        <div className="max-w-2xl">
          <div className="eyebrow mb-3">Pricing</div>
          <h1 className="h-page">Buy credits once. Spend them when you build.</h1>
          <p className="lead mt-4">No subscription and credits never expire. Every button in ScriptForge shows its price before you click it.</p>
        </div>
        <div className="mt-6 flex flex-wrap gap-2">
          {typeof credits === 'number' && (
            <span className="badge badge-neutral !text-xs !normal-case !tracking-normal !py-1.5 !px-3">
              <Icon name="credits" />&nbsp;Your balance: {creditsText(credits)}
            </span>
          )}
          {promoEnds && (
            <span className="badge badge-neutral !text-xs !normal-case !tracking-normal !py-1.5 !px-3">
              Launch prices until {promoEnds}
            </span>
          )}
        </div>
      </section>

      <section className="page py-8">
        <div className="grid gap-4 md:grid-cols-3">
          {PACK_KEYS.map((key) => {
            const pack = catalog[key];
            const cheaper = cheaperThanStarter(key);
            const isSelected = selectedPack === key;
            // Builder is the one pack set apart; the others outline when chosen.
            const featured = key === FEATURED_PACK;
            return (
              <div key={key} className={`card flex flex-col ${featured ? 'pack-featured' : isSelected ? 'card-accent' : ''}`}>
                <div className={`font-display text-lg font-semibold ${featured ? 'text-accent' : ''}`}>{PACKS[key].name}</div>
                <p className="text-sm text-subtle mt-1 md:min-h-[2.5rem]">{PACKS[key].blurb}</p>
                <div className="mt-6 flex flex-wrap items-end gap-x-2">
                  <span className="font-display text-5xl font-bold tabular-nums tracking-tight">
                    {euro(pack.amount_cents, pack.currency)}
                  </span>
                  <span className="pb-2 text-sm text-subtle">one-time</span>
                </div>
                {pack.launch_cents != null && (
                  <div className="mt-1 text-sm text-subtle">Launch price · {euro(pack.regular_cents, pack.currency)} after launch</div>
                )}
                <ul className="mt-6 flex flex-col gap-2.5 text-sm text-muted flex-1">
                  <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span>
                    <span><strong className="text-ink">{pack.credits} credits</strong> · {euro(pack.amount_cents / pack.credits, pack.currency)} per credit</span></li>
                  {cheaper > 0 && (
                    <li className="flex gap-2"><span className="text-accent"><Icon name="check" /></span><span>{cheaper}% cheaper per credit than Starter</span></li>
                  )}
                </ul>
                <button
                  onClick={() => selectPack(key)}
                  disabled={busy !== null || !serverPromo}
                  className={`${featured || isSelected ? 'btn-primary' : 'btn-outline'} btn-block mt-6`}
                >
                  {isSelected ? <><Icon name="check" /> Selected</> : `Choose ${PACKS[key].name}`}
                </button>
              </div>
            );
          })}
        </div>
        {catalogError && <p role="alert" className="mt-6 text-center text-red-400">Could not load current prices. Reload the page before buying credits.</p>}
        <p className="mt-6 text-center text-sm text-muted">Every pack works with every model and the Converter.</p>

        {selected && (
          <div id="purchase-review" className="card scroll-mt-24 mx-auto mt-8 max-w-2xl">
            <h2 className="h-card">Review your purchase</h2>
            <div aria-live="polite" className="mt-3 space-y-1 text-muted">
              <p className="font-semibold text-ink">{selected.label}</p>
              <p>{selected.credits} RPForge Credits for AI generation within RPForge.</p>
              <p className="text-lg font-semibold text-accent">Total: {money(selected.amount_cents, selected.currency)} · One-time payment</p>
              <p className="text-sm text-subtle">If you choose a local currency in Stripe, review its converted total before paying.</p>
            </div>
            <p className="mt-4 text-sm text-muted leading-relaxed">{CREDIT_DISCLOSURE}</p>
            <p className="mt-2 text-sm text-muted">Email verification is required to use generation features.</p>
            <form className="mt-6" onSubmit={event => { event.preventDefault(); void checkout(); }}>
              <div className="flex items-start gap-3">
                <input id="purchase-consent" type="checkbox" required checked={accepted}
                  disabled={busy !== null} onChange={event => setAccepted(event.target.checked)}
                  className="mt-1 h-5 w-5 shrink-0 accent-amber-500" />
                <label htmlFor="purchase-consent" className="text-sm text-muted leading-relaxed">
                  I agree to the <Link to="/terms" target="_blank" rel="noopener noreferrer" className="link">Terms of Service</Link> and <Link to="/refund-policy" target="_blank" rel="noopener noreferrer" className="link">Refund Policy</Link>{CONSENT_END}
                </label>
              </div>
              <button type="submit" disabled={!accepted || busy !== null} className="btn-primary btn-block btn-lg mt-5">
                {busy ? 'Opening checkout…' : token ? 'Continue to Stripe Checkout' : 'Sign in to continue to checkout'}
              </button>
            </form>
          </div>
        )}

        {/* What each action costs, in one row instead of a table. */}
        <div className="mt-10 flex flex-wrap items-center gap-x-6 gap-y-3 border-y border-line py-5">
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
              before you send. Plans are free. Buy a pack once and spend it whenever — no subscription, credits never expire.
            </p>
          </details>
          <details className="card !p-5">
            <summary className="cursor-pointer font-semibold">What if a generation fails?</summary>
            <p className="mt-3 text-sm text-muted">It's free. Credits are only spent when you actually receive a working result.</p>
          </details>
          <details className="card !p-5">
            <summary className="cursor-pointer font-semibold">{t('pricing.faq.trial.q')}</summary>
            <p className="mt-3 text-sm text-muted">{trialAnswer(t, bonusLeft)}</p>
          </details>
          <details className="card !p-5">
            <summary className="cursor-pointer font-semibold">What happened to the monthly plans?</summary>
            <p className="mt-3 text-sm text-muted">We replaced subscriptions with prepaid credits. If you had an active plan, your unused monthly generations were converted into credits.</p>
          </details>
        </div>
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
