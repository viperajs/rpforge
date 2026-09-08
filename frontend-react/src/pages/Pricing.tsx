import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { apiFetch } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useToast } from '../lib/toast';
import { notifyCreditsChanged, useCredits } from '../lib/credits';
import AuthModal from '../components/AuthModal';

type PackKey = 'starter' | 'builder' | 'studio';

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
  price: string;
  perCredit: string;
  discount?: string;
  blurb: string;
  cta: string;
  popular?: boolean;
  features: { ok: boolean; text: React.ReactNode }[];
}

// Prices mirror backend CREDIT_PACKS (EUR; Starter €0.50/credit, Builder €0.36 −28%,
// Studio €0.32 −36%).
const PACKS: PackDef[] = [
  {
    key: 'starter',
    name: 'Starter',
    credits: 10,
    price: '€5',
    perCredit: '€0.50 / credit',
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
    price: '€18',
    perCredit: '€0.36 / credit',
    discount: 'Save 28%',
    blurb: 'For servers that ship new scripts every week.',
    cta: 'Get 50 Credits — Most Popular',
    popular: true,
    features: [
      { ok: true, text: <><strong className="text-white">50 credits</strong> — 50 Standard generations</> },
      { ok: true, text: <><strong className="text-white">28% cheaper</strong> per credit</> },
      { ok: true, text: 'All generators unlocked' },
      { ok: true, text: 'ScriptForge with auto-validation' },
      { ok: true, text: 'Credits never expire' },
    ],
  },
  {
    key: 'studio',
    name: 'Studio',
    credits: 150,
    price: '€48',
    perCredit: '€0.32 / credit',
    discount: 'Save 36%',
    blurb: 'For networks and professional RP studios.',
    cta: 'Get 150 Credits',
    features: [
      { ok: true, text: <><strong className="text-white">150 credits</strong> — 150 Standard generations</> },
      { ok: true, text: <><strong className="text-white">36% cheaper</strong> per credit</> },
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
  const [pendingPack, setPendingPack] = useState<PackKey | null>(null);
  const [busy, setBusy] = useState<PackKey | null>(null);
  const [launchBonus, setLaunchBonus] = useState<LaunchBonusStatus | null>(null);

  useEffect(() => {
    if (params.get('success') === '1') {
      show('Payment successful! Credits added to your balance.', 'success');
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

  async function checkout(pack: PackKey) {
    if (!token) {
      setPendingPack(pack);
      setModalMode('register');
      return;
    }
    setBusy(pack);
    try {
      const data = await apiFetch<{ checkout_url: string }>('/credits/purchase', {
        method: 'POST',
        body: JSON.stringify({
          pack,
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

  return (
    <>
      <motion.section
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.45 }}
        className="pt-16 pb-12 px-4 text-center relative overflow-hidden"
      >
        <div className="inline-flex items-center gap-2 bg-orange-500/10 border border-orange-500/20 rounded-full px-4 py-1.5 text-orange-400 text-xs font-semibold mb-6 uppercase tracking-wide font-display">
          Stripe Test Mode · No real charges
        </div>
        <h1 className="text-4xl sm:text-5xl font-black mb-4 tracking-tight font-display">
          Pay As You Build
        </h1>
        <p className="text-[#71717a] text-lg max-w-xl mx-auto">
          No subscription. Credits never expire. ScriptForge costs 1 credit with Standard, 4 with Advanced, or 6 with RPForge 2.0 per generation.
        </p>
        {launchBonus?.active && (
          <div className="mt-6 inline-flex items-center gap-2 bg-amber-500/10 border border-amber-500/30 rounded-full px-4 py-2 text-amber-300 text-sm font-semibold">
            🎉 First {launchBonus.limit} customers get +{launchBonus.bonus_credits} bonus credits
            <span className="text-amber-500">— {launchBonus.remaining} left</span>
          </div>
        )}
        {typeof credits === 'number' && (
          <p className="mt-4 text-sm text-gray-400">
            Your balance: <span className="text-amber-400 font-bold">⚡ {credits}</span>{' '}
            {credits === 1 ? 'credit' : 'credits'}
          </p>
        )}
        <p className="mt-4 text-xs text-gray-600">
          Prices in EUR. You may be charged in your local currency.
        </p>
      </motion.section>

      <section className="py-12 px-4 max-w-5xl mx-auto">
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
                    ⭐ MOST POPULAR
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
                <div className="flex items-end gap-1 mb-1">
                  <span className="text-5xl font-black text-white">{p.price}</span>
                  <span className="text-gray-500 text-sm pb-2">one-time</span>
                </div>
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-gray-400 text-sm">{p.perCredit}</span>
                  {p.discount && (
                    <span className="text-green-400 text-xs font-bold bg-green-500/10 border border-green-500/20 rounded-full px-2 py-0.5">
                      {p.discount}
                    </span>
                  )}
                </div>
                <p className="text-gray-500 text-sm mb-6">{p.blurb}</p>
                <hr className="border-white/[0.07] mb-6" />
                <ul className="space-y-3 mb-6">
                  {p.features.map((f, idx) => (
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
                        {f.ok ? '✓' : '✗'}
                      </span>
                      <span>{f.text}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <button
                onClick={() => checkout(p.key)}
                disabled={busy === p.key}
                className={`${p.popular ? 'btn-primary' : 'btn-outline'} mt-auto w-full justify-center`}
              >
                {busy === p.key ? '…' : p.cta}
              </button>
            </motion.div>
          ))}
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
          if (pendingPack) {
            const p = pendingPack;
            setPendingPack(null);
            setTimeout(() => checkout(p), 250);
          }
        }}
      />
    </>
  );
}
