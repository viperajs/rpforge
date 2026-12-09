import { useState } from 'react';
import Icon from '../Icon';
import Spinner from '../Spinner';
import Hint from './Hint';
import { useDebounced, usePagedList } from './usePagedList';
import { listQuery } from '../../lib/admin';
import type { AdminPaymentRow } from '../../lib/admin';
import { eur, num, paymentStatus, PAYMENT_STATUS_FILTERS, removedCreditsText } from '../../lib/adminFormat';
import { formatShortDate } from '../../lib/format';

const PAGE = 50;

/** Admin → Payments: every checkout, newest first — paid, opened but never
 * paid, and paid then refunded or disputed. Searchable by email, account id,
 * purchase id or Stripe id. */

const STATUS_ICON = { paid: 'check', pending: 'warning', refunded: 'history', disputed: 'flag' } as const;
export default function PaymentsTab() {
  const [text, setText] = useState('');
  const [status, setStatus] = useState('');
  const q = useDebounced(text.trim());
  const list = usePagedList<AdminPaymentRow>(
    (offset) => `/admin/payments${listQuery({ q, status, limit: PAGE, offset })}`,
    `${q}|${status}`,
  );

  return (
    <section className="panel mt-6" aria-labelledby="payments-title">
      <div className="panel-head">
        <div>
          <h2 id="payments-title" className="panel-title">
            Payments
            <Hint text="Every Stripe checkout. Paid: the money arrived and the credits were granted. Not paid: the customer opened checkout and left — no money, no credits. Refunded / Disputed: paid, then refunded in full or disputed — no longer revenue, its credits taken back." />
          </h2>
          <p className="panel-note">Search an email, user:ID, a purchase id or a Stripe session / payment id.</p>
        </div>
        <div className="filter-row">
          <label className="search-field">
            <Icon name="search" />
            <input type="search" value={text} onChange={(e) => setText(e.target.value)} maxLength={200}
                   placeholder="Email, user:7, cs_… or pi_…" aria-label="Search payments" />
          </label>
          <select className="input-dark" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
            {PAYMENT_STATUS_FILTERS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
          </select>
        </div>
      </div>

      {list.error && <div className="px-5 pt-4"><div className="notice notice-error"><Icon name="warning" /> {list.error}</div></div>}
      {list.loading && list.items.length === 0 && <div className="flex justify-center py-12"><Spinner size={28} /></div>}
      {!list.loading && list.items.length === 0 && !list.error && <div className="panel-empty">No payments match.</div>}

      {list.items.length > 0 && (
        <div className="table-scroll" style={{ opacity: list.loading ? 0.55 : 1 }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>When</th>
                <th>User</th>
                <th>Pack</th>
                <th className="num"><span>Amount <Hint text="What was charged, in euros. If the customer paid in another currency (Stripe Adaptive Pricing) that amount is shown below." /></span></th>
                <th className="num"><span>Credits <Hint text="Credits granted: the pack plus any launch bonus. 0 until the payment arrives." /></span></th>
                <th>Status</th>
                <th>Reference</th>
              </tr>
            </thead>
            <tbody>
              {list.items.map((p) => (
                <tr key={p.id}>
                  <td className="whitespace-nowrap">
                    {formatShortDate(p.paid_at ?? p.created_at)}
                    {!p.paid_at && <div className="sub">opened</div>}
                  </td>
                  <td>
                    <button type="button" className="cell-link" onClick={() => setText(`user:${p.user_id}`)}
                            title="Show only this account's payments">{p.user_email ?? `user:${p.user_id}`}</button>
                    <div className="sub mono-id">user:{p.user_id}</div>
                  </td>
                  <td>{p.pack_label}</td>
                  <td className="num">
                    {eur(p.amount_eur)}
                    {p.presentment && p.presentment.currency !== p.currency && (
                      <div className="sub">{(p.presentment.amount / 100).toFixed(2)} {p.presentment.currency}</div>
                    )}
                  </td>
                  <td className="num">
                    {num(p.credits_granted)}
                    {p.bonus_credits > 0 && <div className="sub">incl. {p.bonus_credits} bonus</div>}
                  </td>
                  <td>
                    <StatusCell row={p} />
                  </td>
                  <td>
                    <div className="mono-id">{p.id.slice(0, 12)}…</div>
                    {p.stripe_session_id && <div className="sub mono-id" title={p.stripe_session_id}>{p.stripe_session_id.slice(0, 18)}…</div>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {list.hasMore && (
        <div className="panel-foot">
          <button type="button" className="btn-ghost" onClick={() => void list.loadMore()} disabled={list.loading}>
            {list.loading ? 'Loading…' : `Load ${PAGE} more`}
          </button>
        </div>
      )}
    </section>
  );
}

function StatusCell({ row }: { row: AdminPaymentRow }) {
  const s = paymentStatus(row.status);
  const removed = removedCreditsText(row);
  return (
    <>
      <span className={`status-pill is-${s.tone}`} title={s.hint}><Icon name={STATUS_ICON[row.status as keyof typeof STATUS_ICON] ?? 'info'} /> {s.label}</span>
      {removed && <div className="sub">{removed}</div>}
    </>
  );
}
