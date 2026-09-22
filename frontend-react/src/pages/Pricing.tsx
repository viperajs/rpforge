import Icon from '../components/Icon';
import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { apiFetch } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useToast } from '../lib/toast';
import { notifyCreditsChanged, useCredits } from '../lib/credits';
import { CREDIT_DISCLOSURE, CONSENT_END, TERMS_VERSION, REFUND_POLICY_VERSION } from '../lib/legal';
import { SupportContact } from './Legal';
import AuthModal from '../components/AuthModal';
import LaunchCountdown from '../components/LaunchCountdown';

import { parseCatalog, type PackKey, type Catalog } from '../lib/catalog';

interface LaunchBonusStatus {
  active: boolean;
  remaining: number;
  bonus_credits: number;
  limit: number;
}

interface PackDef {
  key: PackKey;
  name: string;
  credits: number;
  blurb: string;
  cta: string;
  popular?: boolean;
  features: { ok: boolean; text: React.ReactNode }[];
}

// Prices are not defined here: they come from GET /credits/packs (backend
// pricing.py), which also decides whether launch or regular pricing applies.
const PACKS: PackDef[] = [
  {
    key: 'starter',
    name: 'Starter',
    credits: 10,
    blurb: 'Try the full toolkit on a real project.',
    cta: 'Get 10 Credits',
    features: [
      { ok: true, text: <><strong className="text-white">10 credits</strong> — 10 Standard generations</> },
      { ok: true, text: 'All generators unlocked' },
      { ok: true, text: 'ScriptForge with auto-validation' },
      { ok: true, text: 'Credits never expire' },
    ],
  },
  {
    key: 'builder',
    name: 'Builder',
    credits: 50,
    blurb: 'For servers that ship new scripts every week.',
    cta: 'Get 50 Credits — Most Popular',
    popular: true,
    features: [
      { ok: true, text: <><strong className="text-white">50 credits</strong> — 50 Standard generations</> },
      { ok: true, text: 'All generators unlocked' },
      { ok: true, text: 'ScriptForge with auto-validation' },
      { ok: true, text: 'Credits never expire' },
    ],
  },
  {
    key: 'studio',
    name: 'Studio',
    credits: 150,
    blurb: 'For networks and professional RP studios.',
    cta: 'Get 150 Credits',
    features: [
      { ok: true, text: <><strong className="text-white">150 credits</strong> — 150 Standard generations</> },
      { ok: true, text: 'All generators unlocked' },
      { ok: true, text: 'ScriptForge with auto-validation' },
      { ok: true, text: 'Credits never expire' },
    ],
  },
];

const FAQS = [
  {
    q: 'How do credits work?',
    a: 'ScriptForge costs 1 credit per generation with Standard, 4 with Advanced, or 6 with RPForge 2.0. The Prompt Builder costs 1 credit per generation. Buy a pack once and spend it whenever — there is no subscription and credits never expire.',
  },
  {
    // Всяко публично демо е генерирано на Advanced (4 кредита) — вж.
    // generated/TEST_REPORT.md. Страницата брои пакетите в Standard генерации,
    // така че тирът трябва да се каже ТУК, преди плащането, а не чак в
    // ScriptForge след него.
    q: 'Which tier do I need?',
    a: 'Standard (1 credit) is the default and handles most scripts. Advanced (4 credits) is the one to use for complex multi-file resources with a full NUI — and that is the tier the demo scripts in our videos were generated on, so a resource like those costs 4 credits, not 1. If a generation comes back truncated or incomplete you are not charged for it, on any tier.',
  },
  {
    q: 'What if a generation fails?',
    a: 'Failed generations are free — credits are only spent when you actually receive output.',
  },
  {
    q: 'What happened to the monthly plans?',
    a: 'We replaced subscriptions with prepaid credits. If you had an active plan, your unused monthly generations were automatically converted into credits.',
  },
  {
    q: 'Is there a free trial?',
    a: 'There are no signup credits — you buy a pack to start. While the launch promo lasts, the first customers get bonus credits on their first purchase.',
  },
];

export default function Pricing() {
  const { token } = useAuth();
  const { credits } = useCredits();
  const { show } = useToast();
  const [params, setParams] = useSearchParams();
  const [modalMode, setModalMode] = useState<'login' | 'register' | null>(null);
  const [selectedPack, setSelectedPack] = useState<PackKey | null>(null);
  const [accepted, setAccepted] = useState(false);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [catalogError, setCatalogError] = useState(false);
  const [busy, setBusy] = useState<PackKey | null>(null);
  const [launchBonus, setLaunchBonus] = useState<LaunchBonusStatus | null>(null);

  useEffect(() => {
    if (params.get('success') === '1') {
      show('Returned from checkout. Your balance updates after payment confirmation.', 'info');
      notifyCreditsChanged();
      params.delete('success');
      setParams(params, { replace: true });
    }
  }, [params, setParams, show]);

  // Launch promo: "first N customers get +M bonus credits". Re-fetched when a
  // payment just succeeded so a used-up slot disappears without a manual reload.
  useEffect(() => {
    apiFetch<LaunchBonusStatus>('/credits/launch-bonus')
      .then(setLaunchBonus)
      .catch(() => setLaunchBonus(null));
  }, [params]);

  // Also re-run when the countdown hits zero: the server has switched to regular
  // prices, so the page re-reads them rather than guessing client-side.
  const loadCatalog = useCallback(() => {
    apiFetch<unknown>('/credits/packs').then((data) => { setCatalog(parseCatalog(data)); setCatalogError(false); })
      .catch(() => setCatalogError(true));
  }, []);
  useEffect(loadCatalog, [loadCatalog]);

  function selectPack(pack: PackKey) {
    setSelectedPack(pack);
    setAccepted(false);
    requestAnimationFrame(() => document.getElementById('purchase-review')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  }

  async function checkout() {
    if (!selectedPack || !accepted || !catalog || busy) return;
    if (!token) {
      setModalMode('register');
      return;
    }
    const pack = selectedPack;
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
          success_url: `${window.location.origin}/pricing?success=1`,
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

  const selected = selectedPack && catalog ? catalog[selectedPack] : null;
  const money = (amount: number, currency: string) => new Intl.NumberFormat('en', {
    style: 'currency', currency, currencyDisplay: 'code',
  }).format(amount / 100);
  const euro = (amount: number, currency: string) => new Intl.NumberFormat('en', {
    style: 'currency', currency,
  }).format(amount / 100);
  // Volume saving vs Starter at whatever prices currently apply.
  const cheaperThanStarter = (key: PackKey) => {
    if (!catalog || key === 'starter') return 0;
    const per = (k: PackKey) => catalog[k].amount_cents / catalog[k].credits;
    return Math.round((1 - per(key) / per('starter')) * 100);
  };

  return (
    <>
      <motion.section
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.45 }}
        className="pt-16 pb-12 px-4 text-center relative overflow-hidden"
      >
        <div className="inline-flex items-center gap-2 bg-orange-500/10 border border-orange-500/20 rounded-full px-4 py-1.5 text-orange-400 text-xs font-semibold mb-6 uppercase tracking-wide font-display">
          One-time credit packs · Secure checkout
        </div>
        <h1 className="text-4xl sm:text-5xl font-black mb-4 tracking-tight font-display">
          Pay As You Build
        </h1>
        <p className="text-[#71717a] text-lg max-w-xl mx-auto">
          No subscription. Credits never expire. ScriptForge costs 1 credit with Standard, 4 with Advanced, or 6 with RPForge 2.0 per generation — Standard handles most scripts, Advanced is for NUI-heavy multi-file resources.
        </p>
        {launchBonus?.active && (
          <div className="mt-6 inline-flex items-center gap-2 bg-amber-500/10 border border-amber-500/30 rounded-full px-4 py-2 text-amber-300 text-sm font-semibold">
            <Icon name="gift" /> First {launchBonus.limit} customers get +{launchBonus.bonus_credits} bonus credits
            <span className="text-amber-500">— {launchBonus.remaining} left</span>
          </div>
        )}
        {typeof credits === 'number' && (
          <p className="mt-4 text-sm text-gray-400">
            Your balance: <span className="text-amber-400 font-bold"><Icon name="credits" /> {credits}</span>{' '}
            {credits === 1 ? 'credit' : 'credits'}
          </p>
        )}
        <p className="mt-4 text-xs text-gray-600">
          Prices in EUR. You may be charged in your local currency.
        </p>
      </motion.section>

      <section className="py-12 px-4 max-w-5xl mx-auto">
        {catalog?.promo.active && (
          <LaunchCountdown key={catalog.promo.ends_at} promo={catalog.promo} onExpire={loadCatalog} />
        )}
        <div className="grid sm:grid-cols-3 gap-6">
          {PACKS.map((p, i) => (
            <motion.div
              key={p.key}
              initial={{ opacity: 0, y: 18 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, delay: 0.05 + i * 0.1 }}
              whileHover={{ y: -4 }}
              className={`card-hover bg-[#0d0d13] border rounded-2xl p-7 flex flex-col relative ${
                p.popular ? 'plan-popular' : 'border-white/[0.07]'
              }`}
            >
              {p.popular && (
                <div className="absolute -top-4 left-1/2 -translate-x-1/2 z-10">
                  <span className="bg-amber-500 text-black text-xs font-black px-4 py-1.5 rounded-full shadow-lg">
                    <Icon name="star" /> MOST POPULAR
                  </span>
                </div>
              )}
              <div>
                <div
                  className={`font-bold text-xs tracking-widest uppercase mb-2 ${
                    p.popular ? 'text-amber-400' : 'text-gray-400'
                  }`}
                >
                  {p.name}
                </div>
                {catalog?.[p.key].discount_pct ? (
                  <span className="inline-block mb-2 text-green-400 text-xs font-bold bg-green-500/10 border border-green-500/20 rounded-full px-2 py-0.5">
                    -{catalog[p.key].discount_pct}%
                  </span>
                ) : null}
                <div className="flex flex-wrap items-end gap-1 mb-1">
                  <span className="text-3xl lg:text-4xl font-black text-white">
                    {catalog ? euro(catalog[p.key].amount_cents, catalog[p.key].currency) : '—'}
                  </span>
                  <span className="text-gray-500 text-sm pb-2">one-time</span>
                </div>
                {catalog?.[p.key].launch_cents != null && (
                  <div className="text-gray-500 text-sm mb-1">
                    {euro(catalog[p.key].regular_cents, catalog[p.key].currency)} after launch
                  </div>
                )}
                <div className="text-gray-400 text-sm mb-1">
                  {catalog ? `${money(catalog[p.key].amount_cents / catalog[p.key].credits, catalog[p.key].currency)} / credit` : '\u00a0'}
                </div>
                <p className="text-gray-500 text-sm mb-6">{p.blurb}</p>
                <hr className="border-white/[0.07] mb-6" />
                <ul className="space-y-3 mb-6">
                  {[
                    ...p.features.slice(0, 1),
                    ...(cheaperThanStarter(p.key) > 0
                      ? [{ ok: true, text: <><strong className="text-white">{cheaperThanStarter(p.key)}% cheaper</strong> per credit than Starter</> }]
                      : []),
                    ...p.features.slice(1),
                  ].map((f, idx) => (
                    <li
                      key={idx}
                      className={`flex items-start gap-2.5 text-sm ${
                        f.ok ? 'text-gray-300' : 'text-gray-500'
                      }`}
                    >
                      <span
                        className={`mt-0.5 flex-shrink-0 ${
                          f.ok ? 'text-amber-400' : 'text-gray-700'
                        }`}
                      >
                        {f.ok ? <Icon name="check" /> : <Icon name="close" />}
                      </span>
                      <span>{f.text}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <button
                onClick={() => selectPack(p.key)}
                disabled={busy !== null || !catalog}
                className={`${p.popular ? 'btn-primary' : 'btn-outline'} mt-auto w-full justify-center`}
              >
                {selectedPack === p.key ? 'Selected' : p.cta}
              </button>
            </motion.div>
          ))}
        </div>

        {catalogError && <p role="alert" className="mt-6 text-center text-red-400">Could not load current prices. Reload the page before buying credits.</p>}
        <div id="purchase-review" className="scroll-mt-24 mt-10 max-w-2xl mx-auto bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-5 sm:p-7">
          <h2 className="text-xl font-bold font-display text-white mb-3">{selected ? 'Review your purchase' : 'About your credits'}</h2>
          {selected && (
            <div aria-live="polite" className="mb-5 text-gray-300 space-y-1">
              <p className="font-semibold text-white">{selected.label}</p>
              <p>{selected.credits} RPForge Credits for AI generation within RPForge.</p>
              <p className="text-lg text-amber-400 font-bold">Total: {money(selected.amount_cents, selected.currency)} · One-time payment</p>
              <p className="text-sm text-gray-400">If you choose a local currency in Stripe, review its converted total before paying.</p>
            </div>
          )}
          <p className="text-sm text-gray-300 leading-relaxed">{CREDIT_DISCLOSURE}</p>
          <p className="text-sm text-gray-300 mt-2">Credits never expire. Generation costs vary by tool and model tier. Email verification is required to use generation features.</p>
          <p className="text-sm text-gray-400 mt-3">Read our <Link to="/terms" target="_blank" rel="noopener noreferrer" className="text-amber-400 underline">Terms of Service</Link>, <Link to="/refund-policy" target="_blank" rel="noopener noreferrer" className="text-amber-400 underline">Refund Policy</Link> and <Link to="/privacy" target="_blank" rel="noopener noreferrer" className="text-amber-400 underline">Privacy Policy</Link>. Support: <SupportContact /></p>
          {selected && (
            <form className="mt-6" onSubmit={event => { event.preventDefault(); void checkout(); }}>
              <div className="flex items-start gap-3">
                <input id="purchase-consent" type="checkbox" required checked={accepted}
                  disabled={busy !== null} onChange={event => setAccepted(event.target.checked)}
                  className="mt-1 h-5 w-5 shrink-0 accent-amber-500" />
                <label htmlFor="purchase-consent" className="text-sm text-gray-300 leading-relaxed">
                  I agree to the <Link to="/terms" target="_blank" rel="noopener noreferrer" className="text-amber-400 underline">Terms of Service</Link> and <Link to="/refund-policy" target="_blank" rel="noopener noreferrer" className="text-amber-400 underline">Refund Policy</Link>{CONSENT_END}
                </label>
              </div>
              <button type="submit" disabled={!accepted || busy !== null} className="btn-primary w-full justify-center mt-5">
                {busy ? 'Opening checkout…' : token ? 'Continue to Stripe Checkout' : 'Sign in to continue to checkout'}
              </button>
            </form>
          )}
        </div>

        <div className="mt-20 max-w-2xl mx-auto">
          <h2 className="text-2xl font-black text-center mb-8 tracking-tight font-display">
            Frequently Asked Questions
          </h2>
          <div className="space-y-3">
            {FAQS.map((f, i) => (
              <motion.div
                key={i}
                initial={{ opacity: 0, y: 10 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, margin: '-40px' }}
                transition={{ duration: 0.35, delay: i * 0.05 }}
                className="bg-[#0d0d13] border border-white/[0.07] rounded-xl p-5"
              >
                <div className="font-bold text-[#f0f0f5] mb-1.5 font-display">{f.q}</div>
                <p className="text-[#71717a] text-sm">{f.a}</p>
              </motion.div>
            ))}
          </div>
        </div>

        <div className="mt-16 text-center">
          <Link to="/generator" className="btn-ghost text-sm">
            Explore the generators first →
          </Link>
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
