import { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import Icon from '../Icon';
import Spinner from '../Spinner';
import Hint from './Hint';
import { useDebounced } from './usePagedList';
import { eur, num } from '../../lib/adminFormat';
import { formatShortDate } from '../../lib/format';
import { useToast } from '../../lib/toast';
import { useDialog } from '../../lib/useDialog';
import {
  ADMIN_STATUS_FILTERS, REJECT_REASON_MAX, adminStatusLabel, approvalText, canDecide, canReject, checkLabel, checkTone,
  needsConfirmation, packName, rejectReasonProblem, shortHash, statusTone,
} from '../../lib/cryptoPay';
import type { AdminCryptoConfig, AdminCryptoOrder } from '../../lib/cryptoPay';
import { adminCryptoOrders, approveCryptoOrder, recheckCryptoOrder, rejectCryptoOrder } from '../../lib/cryptoPayApi';

const PAGE = 50;
const TONE = { ok: 'is-ok', warn: 'is-warn', bad: 'is-bad', muted: '' } as const;
/** What an error toast leaves in the visit journey: the server's code, never the order or its user. */
const code = (e: any) => e?.body?.detail?.error ?? e?.status ?? 'error';

/** Admin → Crypto payments: every USDC order, the ones waiting for a decision
 * first. The automatic check reads the transaction from the Base network and
 * says match / mismatch / not found / too early; it never grants anything.
 * Approve grants the order's credits the way a card payment does, once;
 * Reject closes it with a reason the user reads on their order. */
export default function CryptoTab() {
  const { show } = useToast();
  const [text, setText] = useState('');
  const [status, setStatus] = useState('');
  const q = useDebounced(text.trim());
  const [items, setItems] = useState<AdminCryptoOrder[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [waiting, setWaiting] = useState(0);
  const [config, setConfig] = useState<AdminCryptoConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [working, setWorking] = useState<string | null>(null);
  const [deciding, setDeciding] = useState<{ order: AdminCryptoOrder; mode: 'approve' | 'reject' } | null>(null);
  const seq = useRef(0);

  async function load(reset: boolean, offset: number) {
    const mine = ++seq.current;
    setLoading(true);
    try {
      const page = await adminCryptoOrders({ q, status, limit: PAGE, offset });
      if (mine !== seq.current) return;
      setItems((prev) => (reset ? page.items : [...prev, ...page.items]));
      setHasMore(page.has_more);
      setWaiting(page.waiting);
      setConfig(page.config);
      setError(null);
    } catch (e: any) {
      if (mine === seq.current) setError(e?.message || 'Could not load this list.');
    } finally {
      if (mine === seq.current) setLoading(false);
    }
  }

  useEffect(() => { void load(true, 0); }, [q, status]);

  const put = (order: AdminCryptoOrder) => setItems((prev) => prev.map((o) => (o.id === order.id ? order : o)));

  async function recheck(order: AdminCryptoOrder) {
    setWorking(order.id);
    try {
      const next = (await recheckCryptoOrder(order.id)).order;
      put(next);
      show(`Checked again: ${checkLabel(next.auto_check).toLowerCase()}.`, next.auto_check === 'match' ? 'success' : 'info');
    } catch (e: any) {
      show(e?.message || 'The check failed', 'error', `Crypto re-check failed: ${code(e)}`);
    } finally {
      setWorking(null);
    }
  }

  return (
    <section className="panel mt-6" aria-labelledby="crypto-title">
      <div className="panel-head">
        <div>
          <h2 id="crypto-title" className="panel-title">
            Crypto payments
            <Hint text="USDC on the Base network. A user creates an order, sends the exact amount and enters the transaction hash. The automatic check reads that transaction from the network; it never grants credits. You approve or reject." />
          </h2>
          <p className="panel-note">
            {waiting > 0 ? `${waiting} waiting for your decision.` : 'Nothing is waiting for a decision.'}
            {' '}Search an email, user:ID, an order id or a transaction hash.
          </p>
        </div>
        <div className="filter-row">
          <label className="search-field">
            <Icon name="search" />
            <input type="search" value={text} onChange={(e) => setText(e.target.value)} maxLength={200}
                   placeholder="Email, user:7, order id or 0x…" aria-label="Search crypto orders" />
          </label>
          <select className="input-dark" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
            {ADMIN_STATUS_FILTERS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
          </select>
        </div>
      </div>

      {config && <ConfigNote config={config} />}
      {error && <div className="px-5 pt-4"><div className="notice notice-error"><Icon name="warning" /> {error}</div></div>}
      {loading && items.length === 0 && <div className="flex justify-center py-12"><Spinner size={28} /></div>}
      {!loading && items.length === 0 && !error && <div className="panel-empty">No crypto orders match.</div>}

      {items.length > 0 && (
        <div className="table-scroll" style={{ opacity: loading ? 0.55 : 1 }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>When</th>
                <th>User</th>
                <th>Pack</th>
                <th className="num"><span>EUR price <Hint text="The pack's price when the order was made: what card checkout charged at that moment. This is the amount the payment is booked at." /></span></th>
                <th className="num"><span>USDC amount <Hint text="What the user was asked to send, exactly: the EUR price at the ECB rate plus the buffer, rounded up to 0.10, with an ending no other open order has." /></span></th>
                <th><span>Auto-check <Hint text="Match: the transaction sent exactly this amount of USDC to our address, in a block after the order was made and at most two hours after it expired. Mismatch: it did not. Not found: the network has no such transaction yet. Too early: it was confirmed before the order existed." /></span></th>
                <th>Transaction</th>
                <th>Status</th>
                <th aria-label="Actions" />
              </tr>
            </thead>
            <tbody>
              {items.map((o) => (
                <tr key={o.id}>
                  <td className="whitespace-nowrap">
                    {formatShortDate(o.submitted_at ?? o.created_at)}
                    <div className="sub">{o.submitted_at ? 'hash entered' : 'created'}</div>
                  </td>
                  <td>
                    <button type="button" className="cell-link" onClick={() => setText(`user:${o.user_id}`)}
                            title="Show only this account's orders">{o.user_email ?? 'account deleted'}</button>
                    <div className="sub mono-id">user:{o.user_id}</div>
                  </td>
                  <td className="whitespace-nowrap">
                    {packName(o.pack_label)}
                    <div className="sub">{num(o.credits + o.bonus_credits)} credits{o.bonus_credits > 0 && ` (incl. ${o.bonus_credits} bonus)`}</div>
                  </td>
                  <td className="num">{eur(o.amount_eur)}</td>
                  <td className="num">
                    {o.usdc_amount}
                    <div className="sub">rate {o.fx_rate}</div>
                  </td>
                  <td style={{ maxWidth: 280, whiteSpace: 'normal' }}>
                    {o.tx_hash
                      ? <span className={`status-pill ${TONE[checkTone(o.auto_check)]}`} data-check={o.auto_check ?? 'none'}>
                          <Icon name={o.auto_check === 'match' ? 'check' : o.auto_check ? 'warning' : 'circle'} /> {checkLabel(o.auto_check)}
                        </span>
                      : <span className="sub">no hash yet</span>}
                    {o.auto_check_detail && <div className="sub">{o.auto_check_detail}</div>}
                    {canDecide(o) && (
                      <button type="button" className="cell-link mt-1 inline-flex items-center gap-1 text-xs" disabled={working === o.id}
                              onClick={() => void recheck(o)} title="Read this transaction from the Base network again">
                        <Icon name="history" /> {working === o.id ? 'Checking…' : 'Re-check'}
                      </button>
                    )}
                  </td>
                  <td className="whitespace-nowrap">
                    {o.tx_hash && o.explorer_url
                      ? <a href={o.explorer_url} target="_blank" rel="noopener noreferrer" className="cell-link mono-id" title={`Open ${o.tx_hash} on basescan.org`}>
                          {o.tx_hash.slice(0, 8)}…{o.tx_hash.slice(-6)} ↗
                        </a>
                      : <span className="sub">—</span>}
                    {o.tx_from && <div className="sub mono-id" title={`Sent from ${o.tx_from}`}>from {o.tx_from.slice(0, 8)}…{o.tx_from.slice(-6)}</div>}
                  </td>
                  <td>
                    <span className={`status-pill ${TONE[statusTone(o.status)]}`}>{adminStatusLabel(o.status)}</span>
                    {o.reject_reason && <div className="sub" style={{ maxWidth: 220, whiteSpace: 'normal' }}>{o.reject_reason}</div>}
                    <div className="sub mono-id">{o.id.slice(0, 8)}</div>
                  </td>
                  <td>
                    <div className="flex flex-col items-stretch gap-2">
                      {canDecide(o) && (
                        <button type="button" className="btn-primary btn-sm" onClick={() => setDeciding({ order: o, mode: 'approve' })}>
                          <Icon name="check" /> Approve
                        </button>
                      )}
                      {canReject(o) && (
                        <button type="button" className="btn-outline btn-sm" onClick={() => setDeciding({ order: o, mode: 'reject' })}>
                          <Icon name="close" /> Reject
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {hasMore && (
        <div className="panel-foot">
          <button type="button" className="btn-ghost" onClick={() => void load(false, items.length)} disabled={loading}>
            {loading ? 'Loading…' : `Load ${PAGE} more`}
          </button>
        </div>
      )}

      <AnimatePresence>
        {deciding && (
          <DecideDialog key={deciding.order.id + deciding.mode} order={deciding.order} mode={deciding.mode}
                        onClose={() => setDeciding(null)}
                        onDone={() => { setDeciding(null); void load(true, 0); }} />
        )}
      </AnimatePresence>
    </section>
  );
}

/** Whether new orders can be made at all, and at what rate. */
function ConfigNote({ config }: { config: AdminCryptoConfig }) {
  if (!config.enabled) {
    return (
      <div className="px-5 pt-4">
        <div className="notice notice-warn">
          <Icon name="warning" />
          <div>
            <p className="font-semibold">Crypto payments are off: /pay-crypto says they are temporarily unavailable.</p>
            {config.problems.length > 0 && <p className="mt-1">{config.problems.join(' · ')}</p>}
          </div>
        </div>
      </div>
    );
  }
  const rate = config.rate;
  return (
    <p className="px-5 pt-4 text-xs text-subtle">
      {rate
        ? <>ECB rate: 1 EUR = {rate.usd_per_eur} USD{rate.date ? ` (${rate.date})` : ''}, read {formatShortDate(rate.fetched_at)}{!rate.usable && ' — too old to use: no new orders until the ECB answers again'}.</>
        : <>No ECB rate has been read yet; it is fetched when the first user opens /pay-crypto.</>}
      {' '}Buffer {config.buffer_pct}%.
    </p>
  );
}

function DecideDialog({ order, mode, onClose, onDone }: {
  order: AdminCryptoOrder; mode: 'approve' | 'reject'; onClose: () => void; onDone: () => void;
}) {
  const { show } = useToast();
  const boxRef = useDialog<HTMLDivElement>(true, onClose);
  const [reason, setReason] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const unmatched = needsConfirmation(order);
  const reasonProblem = rejectReasonProblem(reason);

  async function approve() {
    setBusy(true);
    try {
      const result = await approveCryptoOrder(order, unmatched && confirmed);
      show(approvalText(result), result.email === 'failed' ? 'info' : 'success');
      onDone();
    } catch (e: any) {
      show(e?.message || 'The order could not be approved', 'error', `Crypto approve failed: ${code(e)}`);
      if (e?.status === 409) onDone();
    } finally {
      setBusy(false);
    }
  }

  async function reject() {
    if (reasonProblem) return;
    setBusy(true);
    try {
      await rejectCryptoOrder(order.id, reason.trim());
      show('Rejected. The user sees the reason on their order.', 'success');
      onDone();
    } catch (e: any) {
      show(e?.message || 'The order could not be rejected', 'error', `Crypto reject failed: ${code(e)}`);
      if (e?.status === 409) onDone();
    } finally {
      setBusy(false);
    }
  }

  return (
    <motion.div className="modal-overlay" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
                onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <motion.div ref={boxRef} role="dialog" aria-modal="true" aria-labelledby="crypto-decide-title" className="modal-box"
                  initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 16 }}>
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 id="crypto-decide-title" className="h-card">{mode === 'approve' ? 'Approve this payment' : 'Reject this order'}</h2>
          <button type="button" className="icon-btn" aria-label="Close" onClick={onClose}><Icon name="close" /></button>
        </div>

        <dl className="text-sm">
          <div className="kv"><dt className="text-muted">User</dt><dd className="text-ink">{order.user_email ?? 'account deleted'}</dd></div>
          <div className="kv"><dt className="text-muted">Pack</dt><dd className="text-ink">{packName(order.pack_label)} · {num(order.credits + order.bonus_credits)} credits{order.bonus_credits > 0 && ` (incl. ${order.bonus_credits} bonus)`}</dd></div>
          <div className="kv"><dt className="text-muted">Price</dt><dd className="text-ink tabular-nums">{eur(order.amount_eur)} = {order.usdc_amount} USDC</dd></div>
          {order.tx_hash && (
            <div className="kv">
              <dt className="text-muted">Transaction</dt>
              <dd>{order.explorer_url
                ? <a href={order.explorer_url} target="_blank" rel="noopener noreferrer" className="link mono-id">{shortHash(order.tx_hash)} ↗</a>
                : <span className="mono-id">{shortHash(order.tx_hash)}</span>}</dd>
            </div>
          )}
          {order.tx_hash && (
            <div className="kv">
              <dt className="text-muted">Auto-check</dt>
              <dd><span className={`status-pill ${TONE[checkTone(order.auto_check)]}`}>{checkLabel(order.auto_check)}</span></dd>
            </div>
          )}
        </dl>
        {order.auto_check_detail && <p className="mt-3 text-sm text-muted">{order.auto_check_detail}</p>}

        {mode === 'approve' ? (
          <>
            <p className="mt-4 text-sm text-muted">
              Approving adds the credits to the account, records the payment under Payments and sends the user the confirmation email.
              A customer's first payment may add the new-buyer bonus on top, as at card checkout. It cannot be undone here.
            </p>
            {unmatched && (
              <div className="notice notice-warn mt-4">
                <input id="crypto-confirm" type="checkbox" checked={confirmed} disabled={busy}
                       onChange={(e) => setConfirmed(e.target.checked)} className="mt-0.5 h-5 w-5 shrink-0 accent-amber-500" />
                <label htmlFor="crypto-confirm">
                  The automatic check does not say this payment matches. I opened the transaction on basescan.org and
                  want to approve it anyway.
                </label>
              </div>
            )}
            <button type="button" className="btn-primary btn-block mt-5" disabled={busy || (unmatched && !confirmed)} onClick={() => void approve()}>
              {busy ? 'Approving…' : `Approve and grant ${num(order.credits + order.bonus_credits)} credits`}
            </button>
          </>
        ) : (
          <>
            <label className="field-label mt-5" htmlFor="crypto-reason">Reason (the user reads this on their order)</label>
            <textarea id="crypto-reason" rows={3} maxLength={REJECT_REASON_MAX} value={reason} disabled={busy}
                      onChange={(e) => setReason(e.target.value)} className="input-dark"
                      placeholder="e.g. The transaction sent 5.00 USDC; the order asked for 5.63." />
            <p className="mt-2 text-xs text-subtle">
              Nothing is granted. The transaction hash is released, so it can be entered on another order.
            </p>
            <button type="button" className="btn-primary btn-block mt-4" disabled={busy || !!reasonProblem} onClick={() => void reject()}>
              {busy ? 'Rejecting…' : 'Reject the order'}
            </button>
          </>
        )}
      </motion.div>
    </motion.div>
  );
}
