import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import Icon from '../components/Icon';
import Spinner from '../components/Spinner';
import AuthModal from '../components/AuthModal';
import { SupportContact } from './Legal';
import { ApiError } from '../lib/api';
import { useAuth } from '../lib/auth';
import { notifyCreditsChanged } from '../lib/credits';
import { copyToClipboard, formatShortDate } from '../lib/format';
import { CONSENT_END, CREDIT_DISCLOSURE, REFUND_POLICY_VERSION, TERMS_VERSION, TERMS_VERSION_V2 } from '../lib/legal';
import { trackEvent } from '../lib/presence';
import {
  WARNING_TEXT, checkLine, closedOrders, countdownText, createBlocked, creditsText, grantedLine, newlyApproved, openOrders, packName,
  packUsdcText, secondsLeft, shortHash, statusLabel, statusTone, termsVersionToSend, txHashFrom, txHashProblem,
  waitingForReview,
} from '../lib/cryptoPay';
import type { CryptoOrder, CryptoPack, CryptoPage } from '../lib/cryptoPay';
import { createCryptoOrder, cryptoPage, submitTxHash } from '../lib/cryptoPayApi';

const POLL_MS = 30_000;
const TONE_CLASS = { ok: 'is-ok', warn: 'is-warn', bad: 'is-bad', muted: '' } as const;

const eur = (cents: number, currency: string) => new Intl.NumberFormat('en', {
  style: 'currency', currency: currency.toUpperCase(), currencyDisplay: 'code',
}).format(cents / 100);

/** /pay-crypto: pay for a credit pack with USDC on the Base network. Signed-in
 * only. The pack's price, credits and bonus are checkout's own (the server
 * reads them from pricing.py on every request); the order fixes an exact USDC
 * amount for 30 minutes; the user sends it from their own wallet and pastes
 * the transaction hash; an admin approves it by hand. The receiving address
 * arrives inside the user's own open order and is shown nowhere else. */
export default function PayCrypto() {
  const { token } = useAuth();
  const [modalMode, setModalMode] = useState<'login' | 'register' | null>(null);

  if (!token) {
    return (
      <>
        <div className="page-narrow py-24 text-center">
          <span className="icon-tile mx-auto"><Icon name="lock" /></span>
          <h1 className="h-section mt-5">Sign in to pay with USDC</h1>
          <p className="lead mt-3">A crypto order belongs to your account, so that the credits land in the right place.</p>
          <div className="mt-8 flex justify-center gap-3">
            <button type="button" onClick={() => setModalMode('login')} className="btn-outline">Log in</button>
            <button type="button" onClick={() => setModalMode('register')} className="btn-primary">Create account</button>
          </div>
          <p className="mt-6 text-sm text-subtle">Paying by card? <Link to="/pricing" className="link">See the packs</Link></p>
        </div>
        <AuthModal mode={modalMode} onClose={() => setModalMode(null)} onSwitchMode={setModalMode} />
      </>
    );
  }
  return <SignedIn />;
}

function SignedIn() {
  const [page, setPage] = useState<CryptoPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  // The page's clock when the server's answer arrived: countdowns run on the
  // server's `now` from there (lib/cryptoPay.ts secondsLeft).
  const receivedAt = useRef(0);
  const [clock, setClock] = useState(() => Date.now());
  const orders = useRef<CryptoOrder[]>([]);
  const [picking, setPicking] = useState(false);

  const load = useCallback(async () => {
    try {
      const next = await cryptoPage();
      receivedAt.current = Date.now();
      // An order approved since the last read added credits: the navbar re-reads the balance.
      if (newlyApproved(orders.current, next.orders).length > 0) notifyCreditsChanged();
      orders.current = next.orders;
      setPage(next);
      setClock(Date.now());
      setError(null);
    } catch (e: any) {
      setError(e?.message || 'Could not load your crypto orders.');
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const open = page ? openOrders(page.orders) : [];
  const pending = open.filter((o) => o.status === 'pending');
  const reviewing = page ? waitingForReview(page.orders) : false;

  // A second hand only while something counts down.
  useEffect(() => {
    if (pending.length === 0) return undefined;
    const t = window.setInterval(() => setClock(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [pending.length]);

  // An order that ran out is the server's to close: ask it once.
  const expiredNow = page ? pending.some((o) => secondsLeft(o.expires_at, page.now, receivedAt.current, clock) === 0) : false;
  useEffect(() => { if (expiredNow) void load(); }, [expiredNow, load]);

  // While an order waits for an admin, look again now and then (a visible tab only).
  useEffect(() => {
    if (!reviewing) return undefined;
    const t = window.setInterval(() => { if (document.visibilityState === 'visible') void load(); }, POLL_MS);
    return () => window.clearInterval(t);
  }, [reviewing, load]);

  function replace(order: CryptoOrder) {
    setPage((p) => (p ? { ...p, orders: p.orders.map((o) => (o.id === order.id ? order : o)) } : p));
    orders.current = orders.current.map((o) => (o.id === order.id ? order : o));
  }

  if (!page) {
    return (
      <div className="page-narrow py-24 text-center">
        {error
          ? <><div className="notice notice-error text-left" role="alert"><Icon name="warning" /> {error}</div>
              <button type="button" className="btn-outline mt-6" onClick={() => void load()}>Try again</button></>
          : <Spinner size={32} />}
      </div>
    );
  }

  const blocked = createBlocked(page);
  const closed = closedOrders(page.orders);
  const showPicker = open.length === 0 || picking;

  return (
    <div className="page pt-10 sm:pt-14 pb-20">
      <div className="max-w-3xl">
        <div className="eyebrow mb-3">Pay with crypto</div>
        <h1 className="h-page">Pay with USDC on Base</h1>
        <p className="lead mt-4">
          Pick a pack, send the exact amount from your own wallet, then paste the transaction hash.
          An admin confirms each payment by hand, so the credits are added after a review, not instantly.
        </p>
      </div>

      {error && <div className="notice notice-error mt-6" role="alert"><Icon name="warning" /> {error}</div>}
      {!page.available && (
        <div className="notice notice-warn mt-8" role="status">
          <Icon name="warning" />
          <div>
            <p className="font-semibold">{page.unavailable_text}</p>
            <p className="mt-1">New orders cannot be made right now. <Link to="/pricing" className="link">Pay by card instead</Link>{open.length > 0 && ', or finish the order below'}.</p>
          </div>
        </div>
      )}

      {open.map((order) => (
        <OpenOrder key={order.id} order={order} page={page}
                   seconds={secondsLeft(order.expires_at, page.now, receivedAt.current, clock)}
                   onChange={replace} onReload={load} />
      ))}

      {page.available && open.length > 0 && !picking && (
        <div className="mt-8">
          {blocked
            ? <p className="text-sm text-subtle">{blocked}</p>
            : <button type="button" className="btn-outline" onClick={() => setPicking(true)}><Icon name="plus" /> Create another order</button>}
        </div>
      )}

      {page.available && showPicker && (
        <PackPicker page={page} blocked={blocked} first={open.length === 0}
                    onCreated={async () => { setPicking(false); await load(); window.scrollTo({ top: 0, behavior: 'smooth' }); }}
                    onStale={load} />
      )}

      {closed.length > 0 && <History orders={closed} />}

      <p className="mt-12 text-xs text-subtle">
        Prices are set in EUR and converted at the European Central Bank&rsquo;s reference rate, with a small margin for rate changes.{' '}
        <Link to="/terms" target="_blank" rel="noopener noreferrer" className="link">Terms</Link> ·{' '}
        <Link to="/refund-policy" target="_blank" rel="noopener noreferrer" className="link">Refund Policy</Link> ·{' '}
        <Link to="/privacy" target="_blank" rel="noopener noreferrer" className="link">Privacy</Link> · Support: <SupportContact />
      </p>
    </div>
  );
}

function CopyButton({ text, label }: { text: string; label: string }) {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle');
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  async function copy() {
    let next: 'copied' | 'failed' = 'copied';
    try { await copyToClipboard(text); } catch { next = 'failed'; }
    setState(next);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setState('idle'), 2000);
  }

  return (
    <button type="button" className="btn-outline btn-sm shrink-0" onClick={() => void copy()} aria-label={`Copy the ${label}`}>
      <Icon name={state === 'copied' ? 'check' : 'clipboard'} />
      <span aria-live="polite">{state === 'copied' ? 'Copied' : state === 'failed' ? 'Select and copy' : 'Copy'}</span>
    </button>
  );
}

/** An order that still waits for something: the payment, or an admin. */
function OpenOrder({ order, page, seconds, onChange, onReload }: {
  order: CryptoOrder; page: CryptoPage; seconds: number;
  onChange: (order: CryptoOrder) => void; onReload: () => Promise<void>;
}) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const waiting = order.status === 'pending';
  const typed = txHashProblem(text);
  const line = checkLine(order);
  const fieldId = `tx-${order.id}`;

  async function send(hash: string | null) {
    if (!hash || busy) return;
    setBusy(true);
    setProblem(null);
    try {
      trackEvent('action', 'Crypto: entered a transaction hash');
      onChange((await submitTxHash(order.id, hash)).order);
      setText('');
    } catch (e: any) {
      setProblem(e?.message || 'Could not check this transaction. Try again.');
      // The order expired or was closed meanwhile: show what the server has.
      if (e instanceof ApiError && e.status === 409) await onReload();
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card mt-8" aria-labelledby={`order-${order.id}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id={`order-${order.id}`} className="h-card">{packName(order.pack_label)} · {creditsText(order)}</h2>
          <p className="mt-1 text-sm text-subtle">{eur(order.amount, order.currency)} · order {order.id.slice(0, 8)}</p>
        </div>
        <span className={`status-pill ${TONE_CLASS[statusTone(order.status)]}`}>{statusLabel(order)}</span>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_auto]">
        <div className="min-w-0 space-y-5">
          <div>
            <div className="field-label">{order.address ? 'Amount to send, exactly' : 'Amount of this order'}</div>
            <div className="flex flex-wrap items-center gap-3">
              <span className="font-display text-4xl font-bold tabular-nums tracking-tight">{order.usdc_amount}</span>
              <span className="text-lg text-muted">{page.token}</span>
              {order.address && <CopyButton text={order.usdc_amount} label="amount" />}
            </div>
          </div>
          {order.address && (
            <div>
              <div className="field-label">To this address, on the {page.network} network</div>
              <div className="flex flex-wrap items-center gap-3">
                <code className="mono min-w-0 break-all text-sm text-ink select-all">{order.address}</code>
                <CopyButton text={order.address} label="address" />
              </div>
            </div>
          )}
          {waiting && (
            <p className="text-sm text-muted" role="timer" aria-live="off">
              {seconds > 0
                ? <>Send it and enter the transaction hash within <strong className="tabular-nums text-ink">{countdownText(seconds)}</strong>.</>
                : 'This order has run out of time.'}
            </p>
          )}
          {order.address && <div className="notice notice-warn" role="note"><Icon name="warning" /> <span>{WARNING_TEXT}</span></div>}
        </div>
        {order.qr_svg && (
          <figure className="justify-self-start lg:justify-self-end">
            <img src={order.qr_svg} alt="QR code of the payment address" width={184} height={184}
                 className="rounded-xl" style={{ background: '#fff' }} />
            <figcaption className="mt-2 max-w-[184px] text-xs text-subtle">The code holds the address only. Type the amount yourself.</figcaption>
          </figure>
        )}
      </div>

      <div className="divider mt-6 pt-6">
        {order.tx_hash && (
          <div className="mb-5 text-sm">
            <div className="field-label">Your transaction</div>
            {order.explorer_url
              ? <a href={order.explorer_url} target="_blank" rel="noopener noreferrer" className="link mono break-all">{order.tx_hash}</a>
              : <span className="mono break-all">{order.tx_hash}</span>}
            {line && <p className={`mt-2 ${order.auto_check === 'match' ? 'text-emerald-300' : 'text-muted'}`}>{line}</p>}
          </div>
        )}
        {order.can_submit && (
          <form onSubmit={(e) => { e.preventDefault(); void send(txHashFrom(text)); }}>
            <label className="field-label" htmlFor={fieldId}>
              {order.tx_hash ? 'Wrong hash? Enter the right one' : 'Transaction hash, once you have sent it'}
            </label>
            <div className="flex flex-col gap-3 sm:flex-row">
              <input id={fieldId} type="text" inputMode="text" autoComplete="off" autoCapitalize="none" spellCheck={false}
                     value={text} onChange={(e) => { setText(e.target.value); setProblem(null); }} maxLength={200}
                     placeholder="0x…" className="input-dark mono" aria-invalid={!!(typed || problem)}
                     aria-describedby={`${fieldId}-help`} disabled={busy} />
              <button type="submit" className="btn-primary shrink-0" disabled={busy || !txHashFrom(text)}>
                {busy ? 'Checking…' : 'Check transaction'}
              </button>
              {order.tx_hash && (
                <button type="button" className="btn-outline shrink-0" disabled={busy} onClick={() => void send(order.tx_hash)}>
                  Check again
                </button>
              )}
            </div>
            <p id={`${fieldId}-help`} className={`mt-2 text-sm ${typed || problem ? 'text-red-300' : 'text-subtle'}`} role={typed || problem ? 'alert' : undefined}>
              {problem || typed || '0x followed by 64 characters. Your wallet shows it after sending; a basescan.org link works too.'}
            </p>
          </form>
        )}
      </div>
    </section>
  );
}

function PackPicker({ page, blocked, first, onCreated, onStale }: {
  page: CryptoPage; blocked: string | null; first: boolean;
  onCreated: () => Promise<void>; onStale: () => Promise<void>;
}) {
  const [picked, setPicked] = useState<string | null>(null);
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const pack = page.packs.find((p) => p.key === picked) ?? null;

  async function create(chosen: CryptoPack) {
    if (busy || !accepted) return;
    setBusy(true);
    setProblem(null);
    try {
      trackEvent('action', `Crypto: created an order · ${chosen.key}`);
      await createCryptoOrder(chosen, termsVersionToSend(page.terms_version, [TERMS_VERSION, TERMS_VERSION_V2]), REFUND_POLICY_VERSION);
      setPicked(null);
      setAccepted(false);
      await onCreated();
    } catch (e: any) {
      setProblem(e?.message || 'The order could not be created.');
      // A price, bonus or policy that changed since the page loaded: show the current ones.
      if (e instanceof ApiError && e.status === 409) { setAccepted(false); await onStale(); }
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mt-10" aria-labelledby="pick-title">
      <h2 id="pick-title" className="h-section">{first ? 'Pick a pack' : 'Another order'}</h2>
      <p className="mt-2 text-sm text-muted">
        The same packs, credits and prices as card checkout. An order holds its USDC amount for {page.order_minutes} minutes.
      </p>
      <div className="mt-5 grid gap-4 md:grid-cols-2" role="radiogroup" aria-labelledby="pick-title">
        {page.packs.map((p) => {
          const on = p.key === picked;
          return (
            <button key={p.key} type="button" role="radio" aria-checked={on} disabled={busy || !!blocked}
                    onClick={() => { setPicked(p.key); setProblem(null); }}
                    className={`card text-left transition-colors ${on ? 'card-accent' : 'card-link'}`}>
              <div className="flex items-start justify-between gap-3">
                <div className="font-display text-lg font-semibold">{packName(p.label)}</div>
                {on && <span className="status-pill is-ok"><Icon name="check" /> Selected</span>}
              </div>
              <div className="mt-4 flex flex-wrap items-end gap-x-2">
                <span className="font-display text-4xl font-bold tabular-nums tracking-tight">{eur(p.amount, p.currency)}</span>
                <span className="pb-1.5 text-sm text-subtle">one-time</span>
              </div>
              <div className="mt-1 text-sm text-muted tabular-nums">{packUsdcText(p)}</div>
              <div className="mt-4 text-sm text-muted">
                <strong className="text-ink">{creditsText(p)}</strong> · never expire
              </div>
            </button>
          );
        })}
      </div>
      {blocked && <p className="mt-4 text-sm text-subtle">{blocked}</p>}

      {pack && !blocked && (
        <form className="card mt-6 max-w-2xl" onSubmit={(e) => { e.preventDefault(); void create(pack); }}>
          <h3 className="h-card">Review your order</h3>
          <div aria-live="polite" className="mt-3 space-y-1 text-muted">
            <p className="font-semibold text-ink">{pack.label}</p>
            <p>{creditsText(pack)} for AI generation within RPForge. They never expire.</p>
            <p className="text-lg font-semibold text-accent">
              Total: {eur(pack.amount, pack.currency)}, paid as {packUsdcText(pack)} · One-time payment
            </p>
            <p className="text-sm text-subtle">
              The exact USDC amount is fixed when the order is created
              {page.rate?.date ? ` (European Central Bank rate of ${page.rate.date}: 1 EUR = ${page.rate.usd_per_eur} USD)` : ''}.
              The credits are added after an admin has confirmed the payment.
            </p>
          </div>
          <p className="mt-4 text-sm text-muted leading-relaxed">{CREDIT_DISCLOSURE}</p>
          <div className="mt-5 flex items-start gap-3">
            <input id="crypto-consent" type="checkbox" required checked={accepted} disabled={busy}
                   onChange={(e) => setAccepted(e.target.checked)} className="mt-1 h-5 w-5 shrink-0 accent-amber-500" />
            <label htmlFor="crypto-consent" className="text-sm text-muted leading-relaxed">
              I agree to the <Link to="/terms" target="_blank" rel="noopener noreferrer" className="link">Terms of Service</Link> and <Link to="/refund-policy" target="_blank" rel="noopener noreferrer" className="link">Refund Policy</Link>{CONSENT_END}
            </label>
          </div>
          {problem && <p className="mt-4 text-sm text-red-300" role="alert">{problem}</p>}
          <button type="submit" disabled={!accepted || busy} className="btn-primary btn-block btn-lg mt-5">
            {busy ? 'Creating the order…' : 'Create order and show the address'}
          </button>
        </form>
      )}
    </section>
  );
}

/** Orders that are over: approved, rejected with the admin's reason, expired. */
function History({ orders }: { orders: CryptoOrder[] }) {
  return (
    <section className="mt-12" aria-labelledby="history-title">
      <h2 id="history-title" className="h-section">Earlier orders</h2>
      <ul className="mt-5 space-y-3">
        {orders.map((o) => (
          <li key={o.id} className="card-quiet">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <div className="min-w-0">
                <span className="font-semibold text-ink">{packName(o.pack_label)}</span>
                <span className="text-sm text-muted"> · {creditsText(o)} · {o.usdc_amount} USDC</span>
              </div>
              <span className={`status-pill ${TONE_CLASS[statusTone(o.status)]}`}>{statusLabel(o)}</span>
            </div>
            <div className="mt-1 text-xs text-subtle">
              {formatShortDate(o.created_at)}
              {o.tx_hash && o.explorer_url && (
                <> · <a href={o.explorer_url} target="_blank" rel="noopener noreferrer" className="link mono" title={o.tx_hash}>{shortHash(o.tx_hash)}</a></>
              )}
            </div>
            {grantedLine(o) && <p className="mt-3 text-sm text-muted">{grantedLine(o)}</p>}
            {o.status === 'rejected' && o.reject_reason && (
              <p className="mt-3 text-sm text-red-300">Reason: {o.reject_reason}</p>
            )}
            {o.status === 'expired' && (
              <p className="mt-3 text-sm text-muted">
                No transaction hash was entered in time, so this order can no longer be used. Already paid?
                Create a new order for the same pack and enter the hash there: it is reviewed by hand.
              </p>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
