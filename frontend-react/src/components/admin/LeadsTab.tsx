import { useEffect, useState } from 'react';
import Icon from '../Icon';
import Spinner from '../Spinner';
import Hint from './Hint';
import { adminFetch } from '../../lib/admin';
import { formatShortDate } from '../../lib/format';

interface LeadRow {
  id: number; email: string; status: string; source_page: string | null;
  created_at: string | null; consent_at: string | null; confirmed_at: string | null; unsubscribed_at: string | null;
  viewed_pricing_at: string | null; signed_up_at: string | null; paid_at: string | null;
  user_id: number | null; emails_sent: number; last_email_at: string | null;
}

interface LeadsAnswer {
  funnel: { total: number; by_status: Record<string, number>; viewed_pricing: number; signed_up: number; paid: number };
  emails_enabled: boolean;
  items: LeadRow[];
}

const STATUS: Record<string, string> = {
  no_consent: 'No consent', pending: 'Not confirmed', subscribed: 'Subscribed', unsubscribed: 'Unsubscribed',
};

/** Admin → Leads: emails left in the site's form (backend leads.py), the
 * funnel's counts and the newest leads. */
export default function LeadsTab() {
  const [data, setData] = useState<LeadsAnswer | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    adminFetch<LeadsAnswer>('/admin/leads?limit=200').then(setData).catch((e) => setError(e?.message || 'Could not load leads.'));
  }, []);

  if (error) return <div className="notice notice-error mt-6"><Icon name="warning" /> {error}</div>;
  if (!data) return <div className="flex justify-center py-12"><Spinner size={28} /></div>;
  const f = data.funnel;
  const cards: [string, number, string][] = [
    ['Captured', f.total, 'Every address left in the form, with or without the box ticked.'],
    ['Subscribed', f.by_status.subscribed ?? 0, 'Ticked the box and opened the confirmation link: the only leads that get emails.'],
    ['Viewed pricing', f.viewed_pricing, 'Opened /pricing in the browser that sent the form, or signed in.'],
    ['Signed up', f.signed_up, 'An account with the same email exists.'],
    ['Paid', f.paid, 'That account paid for a pack or a monthly plan.'],
  ];
  return (
    <section className="panel mt-6" aria-labelledby="leads-title">
      <div className="panel-head">
        <div>
          <h2 id="leads-title" className="panel-title">
            Leads
            <Hint text="Emails left in the site's form. Follow-up emails (a signup reminder and a pricing email, at most one per 48 h and three in total) only go to subscribed leads, and only while LEAD_EMAILS_ENABLED=1." />
          </h2>
          <p className="panel-note">Follow-up emails are {data.emails_enabled ? 'on' : 'off (LEAD_EMAILS_ENABLED is not set)'}.</p>
        </div>
      </div>
      <div className="grid gap-3 px-5 pt-4 sm:grid-cols-5">
        {cards.map(([label, n, hint]) => (
          <div key={label} className="card-quiet !p-4">
            <div className="field-label">{label} <Hint text={hint} /></div>
            <div className="font-display text-2xl font-bold tabular-nums">{n}</div>
          </div>
        ))}
      </div>
      {data.items.length === 0 ? <div className="panel-empty">No leads yet.</div> : (
        <div className="table-scroll mt-4">
          <table className="data-table">
            <thead>
              <tr><th>Left</th><th>Email</th><th>Status</th><th>From</th><th>Pricing</th><th>Signed up</th><th>Paid</th><th className="num">Emails</th></tr>
            </thead>
            <tbody>
              {data.items.map((r) => (
                <tr key={r.id}>
                  <td>{formatShortDate(r.created_at)}</td>
                  <td className="break-all">{r.email}</td>
                  <td>{STATUS[r.status] ?? r.status}</td>
                  <td className="mono text-xs">{r.source_page || '—'}</td>
                  <td>{r.viewed_pricing_at ? formatShortDate(r.viewed_pricing_at) : '—'}</td>
                  <td>{r.signed_up_at ? formatShortDate(r.signed_up_at) : '—'}</td>
                  <td>{r.paid_at ? formatShortDate(r.paid_at) : '—'}</td>
                  <td className="num">{r.emails_sent}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
