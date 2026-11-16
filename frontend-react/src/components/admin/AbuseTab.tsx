import { useEffect, useState } from 'react';
import Icon from '../Icon';
import Spinner from '../Spinner';
import Hint from './Hint';
import { adminFetch } from '../../lib/admin';
import { eur, num } from '../../lib/adminFormat';
import { formatShortDate } from '../../lib/format';
import { useToast } from '../../lib/toast';

interface Strike {
  id: number; user_id: number; email: string | null; ip: string | null; endpoint: string; reason: string;
  field: string | null; size: number | null; limit: number | null; created_at: string | null;
  suspension_id: number | null; cleared_at: string | null;
}
interface Block {
  id: number; user_id: number; email: string | null; status: string; reason: string | null;
  created_at: string | null; ends_at: string | null; automatic: boolean; lifted_at: string | null; active: boolean;
}
interface Flagged {
  user_id: number; email: string; signup_ip: string | null; created_at: string | null; flagged_at: string | null;
  reason: string | null; email_verified: boolean; credits: number; accounts_from_ip: number; blocked: string | null;
}
interface SpendRow {
  user_id: number; email: string | null; has_paid: boolean; free_eur: number; refunded_eur: number; plans: number;
  failed: number; cancels: number; free_over: boolean; refunded_over: boolean; cancels_over: boolean;
  blocked: string | null;
}
interface Alert { id: number; user_id: number; email: string | null; kind: string; detail: string | null; created_at: string | null }
interface Setting { env: string; value: number | string; default: number | string; doc: string }
interface AbuseAnswer {
  summary: { open_strikes: number; blocked: number; flagged: number; over_budget: number };
  strikes: Strike[]; blocks: Block[]; flagged: Flagged[]; spend: SpendRow[]; alerts: Alert[]; settings: Setting[];
}

const STATUS: Record<string, string> = {
  suspended: 'Suspended', banned_pending_review: 'Waiting for review', banned: 'Banned',
};
const ALERT: Record<string, string> = {
  suspended: 'Suspended (24 h)', banned_pending_review: 'Waiting for review', refunded_budget: 'Refunded runs over budget',
};

function strikeText(s: Strike): string {
  if (s.reason === 'oversized_input') {
    return `Input over twice its cap: ${s.field ?? 'input'} ${num(s.size)} / ${num(s.limit)}`;
  }
  return `${num(s.size)} requests refused by the 10-minute limit`;
}

function blockText(b: Block): string {
  if (b.status === 'suspended') return b.ends_at ? `Suspended until ${formatShortDate(b.ends_at)}` : 'Suspended';
  return STATUS[b.status] ?? b.status;
}

/** Admin → Abuse (backend abuse_guard.admin_view): strikes, blocked accounts,
 * signups flagged as one of several from a network, each account's free and
 * refunded spend in the budget window, the emails the guard sent, and every
 * threshold in force. Unsuspend, ban and clear strikes ask for a fresh code. */
export default function AbuseTab() {
  const { show } = useToast();
  const [data, setData] = useState<AbuseAnswer | null>(null);
  const [error, setError] = useState('');
  const [banning, setBanning] = useState<number | null>(null);
  const [reason, setReason] = useState('');
  const [working, setWorking] = useState(false);

  async function load() {
    try {
      setData(await adminFetch<AbuseAnswer>('/admin/abuse'));
      setError('');
    } catch (e: any) {
      setError(e?.message || 'Could not load the abuse page.');
    }
  }
  useEffect(() => { void load(); }, []);

  async function act(userId: number, action: 'unsuspend' | 'ban' | 'clear-strikes', why = '') {
    setWorking(true);
    try {
      await adminFetch(`/admin/abuse/users/${userId}/${action}`, { method: 'POST', body: JSON.stringify({ reason: why }) });
      show(action === 'unsuspend' ? 'Account unsuspended' : action === 'ban' ? 'Account banned' : 'Strikes cleared', 'success');
      setBanning(null);
      setReason('');
      await load();
    } catch (e: any) {
      show(e?.message || 'That did not work.', 'error', `Abuse ${action} failed: ${e?.body?.detail?.error ?? 'request'}`);
    } finally {
      setWorking(false);
    }
  }

  const banForm = (userId: number) => banning === userId && (
    <form className="mt-2 flex flex-wrap items-center gap-2" onSubmit={(e) => { e.preventDefault(); void act(userId, 'ban', reason.trim()); }}>
      <input className="input-dark !py-1 text-sm" maxLength={500} value={reason} autoFocus
             onChange={(e) => setReason(e.target.value)} placeholder="Why (optional)" aria-label="Why ban this account" />
      <button type="submit" className="btn-primary btn-sm" disabled={working}>Ban</button>
      <button type="button" className="btn-ghost btn-sm" onClick={() => setBanning(null)}>Cancel</button>
    </form>
  );

  const actions = (userId: number, blocked: string | null) => (
    <div className="flex flex-wrap gap-1">
      {blocked && <button type="button" className="btn-ghost btn-sm" disabled={working} onClick={() => void act(userId, 'unsuspend')}>Unsuspend</button>}
      {blocked !== 'banned' && (
        <button type="button" className="btn-ghost btn-sm text-red-400" disabled={working}
                onClick={() => { setBanning(userId); setReason(''); }}>Ban</button>
      )}
      <button type="button" className="btn-ghost btn-sm" disabled={working} onClick={() => void act(userId, 'clear-strikes')}>Clear strikes</button>
    </div>
  );

  if (error) return <div className="notice notice-error mt-6"><Icon name="warning" /> {error}</div>;
  if (!data) return <div className="flex justify-center py-12"><Spinner size={28} /></div>;
  const s = data.summary;
  const cards: [string, number, string][] = [
    ['Open strikes', s.open_strikes, 'Strikes in the strike window that have not led to a suspension and were not cleared. Three suspend the account for 24 hours.'],
    ['Blocked', s.blocked, 'Accounts suspended, waiting for review or banned right now. They can sign in and buy credits; model endpoints answer 403.'],
    ['Flagged signups', s.flagged, 'New accounts that were the 3rd or later from one signup IP in 24 hours (last 30 days). They got no signup credit; signup was not blocked.'],
    ['Over a budget', s.over_budget, 'Accounts whose free spend, refunded runs or cancels in the last 24 hours are over their limit right now.'],
  ];
  const blockedNow = (userId: number) => data.blocks.find((b) => b.user_id === userId && b.active)?.status ?? null;

  return (
    <div className="mt-6 grid gap-6">
      <section className="panel" aria-labelledby="abuse-title">
        <div className="panel-head">
          <div>
            <h2 id="abuse-title" className="panel-title">
              Abuse
              <Hint text="The abuse guard (backend abuse_guard.py): input caps, budgets, rate limits, strikes and suspensions. Credits are never removed by it; admins are exempt." />
            </h2>
            <p className="panel-note">Last 30 days. Unsuspend, ban and clear strikes ask for a fresh code.</p>
          </div>
        </div>
        <div className="grid gap-3 px-5 py-4 sm:grid-cols-4">
          {cards.map(([label, n, hint]) => (
            <div key={label} className="card-quiet !p-4">
              <div className="field-label">{label} <Hint text={hint} /></div>
              <div className="font-display text-2xl font-bold tabular-nums">{n}</div>
            </div>
          ))}
        </div>
      </section>

      <section className="panel" aria-labelledby="abuse-blocks">
        <div className="panel-head"><h3 id="abuse-blocks" className="panel-title">Suspensions and bans</h3></div>
        {data.blocks.length === 0 ? <div className="panel-empty">No account has been suspended.</div> : (
          <div className="table-scroll">
            <table className="data-table">
              <thead><tr><th>Since</th><th>Account</th><th>Status</th><th>Why</th><th>By</th><th></th></tr></thead>
              <tbody>
                {data.blocks.map((b) => (
                  <tr key={b.id} className={b.active ? '' : 'opacity-60'}>
                    <td>{formatShortDate(b.created_at)}</td>
                    <td className="break-all">{b.email ?? `#${b.user_id}`} <span className="text-subtle">#{b.user_id}</span></td>
                    <td>{b.active ? blockText(b) : `${STATUS[b.status] ?? b.status} · ${b.lifted_at ? 'lifted' : 'ended'}`}</td>
                    <td className="text-sm">{b.reason || '—'}</td>
                    <td>{b.automatic ? 'Automatic' : 'Admin'}</td>
                    <td>{b.active && actions(b.user_id, b.status)}{banForm(b.user_id)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel" aria-labelledby="abuse-strikes">
        <div className="panel-head">
          <h3 id="abuse-strikes" className="panel-title">
            Strikes
            <Hint text="A request the site's own pages never send: input over twice its cap, or every 20th request refused by the 10-minute limit. Failed builds are never strikes." />
          </h3>
        </div>
        {data.strikes.length === 0 ? <div className="panel-empty">No strikes.</div> : (
          <div className="table-scroll">
            <table className="data-table">
              <thead><tr><th>When</th><th>Account</th><th>IP</th><th>Endpoint</th><th>What</th><th>Status</th><th></th></tr></thead>
              <tbody>
                {data.strikes.map((st) => (
                  <tr key={st.id} className={st.cleared_at ? 'opacity-60' : ''}>
                    <td>{formatShortDate(st.created_at)}</td>
                    <td className="break-all">{st.email ?? `#${st.user_id}`} <span className="text-subtle">#{st.user_id}</span></td>
                    <td className="mono text-xs">{st.ip ?? '—'}</td>
                    <td className="mono text-xs">{st.endpoint}</td>
                    <td className="text-sm">{strikeText(st)}</td>
                    <td>{st.cleared_at ? 'Cleared' : st.suspension_id ? 'Led to a suspension' : 'Open'}</td>
                    {/* A strike spent on a suspension is handled on the suspension's row. */}
                    <td>{!st.cleared_at && !st.suspension_id && actions(st.user_id, blockedNow(st.user_id))}{banForm(st.user_id)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel" aria-labelledby="abuse-flagged">
        <div className="panel-head">
          <h3 id="abuse-flagged" className="panel-title">
            Flagged signups
            <Hint text="The 3rd or later account from one signup IP within 24 hours. It got no signup credit. Review it: one household, a café, or one person farming accounts." />
          </h3>
        </div>
        {data.flagged.length === 0 ? <div className="panel-empty">No flagged signups.</div> : (
          <div className="table-scroll">
            <table className="data-table">
              <thead><tr><th>Signed up</th><th>Account</th><th>Signup IP</th><th className="num">Accounts from it</th><th>Verified</th><th className="num">Credits</th><th></th></tr></thead>
              <tbody>
                {data.flagged.map((f) => (
                  <tr key={f.user_id}>
                    <td>{formatShortDate(f.created_at)}</td>
                    <td className="break-all">{f.email} <span className="text-subtle">#{f.user_id}</span></td>
                    <td className="mono text-xs">{f.signup_ip ?? '—'}</td>
                    <td className="num">{num(f.accounts_from_ip)}</td>
                    <td>{f.email_verified ? 'Yes' : 'No'}</td>
                    <td className="num">{num(f.credits)}</td>
                    <td>
                      {f.blocked ? (STATUS[f.blocked] ?? f.blocked) : (
                        <button type="button" className="btn-ghost btn-sm text-red-400" disabled={working}
                                onClick={() => { setBanning(f.user_id); setReason(''); }}>Ban</button>
                      )}
                      {banForm(f.user_id)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel" aria-labelledby="abuse-spend">
        <div className="panel-head">
          <h3 id="abuse-spend" className="panel-title">
            Free spend, last 24 hours
            <Hint text="Real API spend the free budget counts: for an account that never paid, every run charged 0 credits (plans, failed and cancelled runs); for a paying account, its plans only. Over it, plans stop (for an account that never paid, paid runs too); a paying account's failed and cancelled runs are on its refunded budget (Refunded runs)." />
          </h3>
        </div>
        {data.spend.length === 0 ? <div className="panel-empty">No free spend in the last 24 hours.</div> : (
          <div className="table-scroll">
            <table className="data-table">
              <thead><tr><th>Account</th><th>Paid</th><th className="num">Free spend</th><th className="num">Refunded runs</th><th className="num">Plans</th><th className="num">Failed</th><th className="num">Cancelled</th><th>Over</th></tr></thead>
              <tbody>
                {data.spend.map((r) => (
                  <tr key={r.user_id}>
                    <td className="break-all">{r.email ?? `#${r.user_id}`} <span className="text-subtle">#{r.user_id}</span></td>
                    <td>{r.has_paid ? 'Yes' : 'No'}</td>
                    <td className="num">{eur(r.free_eur)}</td>
                    <td className="num">{eur(r.refunded_eur)}</td>
                    <td className="num">{num(r.plans)}</td>
                    <td className="num">{num(r.failed)}</td>
                    <td className="num">{num(r.cancels)}</td>
                    <td className="text-sm">
                      {[r.free_over && 'free budget', r.refunded_over && 'refunded budget', r.cancels_over && 'cancels']
                        .filter(Boolean).join(', ') || '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel" aria-labelledby="abuse-alerts">
        <div className="panel-head"><h3 id="abuse-alerts" className="panel-title">Emails sent to admins</h3></div>
        {data.alerts.length === 0 ? <div className="panel-empty">None in the last 30 days.</div> : (
          <div className="table-scroll">
            <table className="data-table">
              <thead><tr><th>When</th><th>Account</th><th>Kind</th></tr></thead>
              <tbody>
                {data.alerts.map((a) => (
                  <tr key={a.id}>
                    <td>{formatShortDate(a.created_at)}</td>
                    <td className="break-all">{a.email ?? `#${a.user_id}`} <span className="text-subtle">#{a.user_id}</span></td>
                    <td>{ALERT[a.kind] ?? a.kind}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <details className="panel">
        <summary className="panel-head cursor-pointer"><span className="panel-title">Thresholds in force</span></summary>
        <div className="table-scroll">
          <table className="data-table">
            <thead><tr><th>Env</th><th>What</th><th className="num">Value</th><th className="num">Default</th></tr></thead>
            <tbody>
              {data.settings.map((st) => (
                <tr key={st.env}>
                  <td className="mono text-xs">{st.env}</td>
                  <td className="text-sm">{st.doc}</td>
                  <td className={`num ${st.value !== st.default ? 'text-amber-300' : ''}`}>{String(st.value) || '—'}</td>
                  <td className="num text-subtle">{String(st.default) || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
