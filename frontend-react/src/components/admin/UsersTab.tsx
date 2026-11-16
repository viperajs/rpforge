import { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import Icon from '../Icon';
import Spinner from '../Spinner';
import Hint from './Hint';
import UserReview, { StatusBadges } from './UserReview';
import { adminFetch } from '../../lib/admin';
import { changesOwnBalance, num } from '../../lib/adminFormat';
import { bonusText } from '../../lib/antiFarming';
import { notifyCreditsChanged } from '../../lib/credits';
import { formatShortDate } from '../../lib/format';
import { useToast } from '../../lib/toast';
import { useDialog } from '../../lib/useDialog';
import type { AdminUser } from '../../types';

// Mirrors backend main.TRIAL_GRANT_* — the server enforces them either way.
const TRIAL_DEFAULT_CREDITS = '5';
const TRIAL_MAX_CREDITS = 10;
const TRIAL_DEFAULT_DAYS = '7';
const TRIAL_MAX_DAYS = 30;

/** Admin → Users: every account, with credit corrections, tester trials,
 * admin rights, deletion, and a review of the accounts linked to it (ban,
 * ban + linked, unban, remove bonus — UserReview). */
export default function UsersTab({ meId }: { meId?: number }) {
  const { show } = useToast();
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [query, setQuery] = useState('');
  const [editing, setEditing] = useState<AdminUser | null>(null);
  const [reviewing, setReviewing] = useState<AdminUser | null>(null);

  async function load() {
    try {
      setUsers(await adminFetch<AdminUser[]>('/admin/users'));
    } catch (e: any) {
      show(e?.message || 'Failed to load users', 'error');
      setUsers((u) => u ?? []);
    }
  }
  useEffect(() => { void load(); }, []);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase().replace(/^user:/, '');
    if (!users || !q) return users ?? [];
    return users.filter((u) => u.email.toLowerCase().includes(q) || String(u.id) === q.replace(/^#/, ''));
  }, [users, query]);

  async function toggleAdmin(u: AdminUser) {
    const action = u.is_admin ? 'Remove admin rights from' : 'Give admin rights to';
    if (!window.confirm(`${action} ${u.email}?`)) return;
    try {
      await adminFetch('/admin/toggle-admin', { method: 'POST', body: JSON.stringify({ user_id: u.id }) });
      show(u.is_admin ? 'Admin rights removed' : 'Admin rights given', 'success');
      void load();
    } catch (e: any) {
      show(e?.message || 'Failed', 'error');
    }
  }

  async function remove(u: AdminUser) {
    if (!window.confirm(`Delete ${u.email} and everything they made? This cannot be undone.`)) return;
    try {
      await adminFetch(`/admin/users/${u.id}`, { method: 'DELETE' });
      show(`Deleted ${u.email}`, 'success');
      void load();
    } catch (e: any) {
      show(e?.message || 'Failed', 'error');
    }
  }

  return (
    <section className="panel mt-6" aria-labelledby="users-title">
      <div className="panel-head">
        <div>
          <h2 id="users-title" className="panel-title">Users {users && <span className="text-subtle font-normal">· {num(users.length)}</span>}</h2>
          <p className="panel-note">Newest first. Search an email or a user id.</p>
        </div>
        <label className="search-field">
          <Icon name="search" />
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} maxLength={200}
                 placeholder="Email or user:7" aria-label="Search users" />
        </label>
      </div>
      {users === null && <div className="flex justify-center py-12"><Spinner size={28} /></div>}
      {users !== null && shown.length === 0 && <div className="panel-empty">No users match.</div>}
      {shown.length > 0 && (
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>User</th>
                <th className="num"><span>Credits <Hint text="Paid balance (packs, signup bonus, admin grants). A tester trial is a separate bucket: Standard only, and it expires." /></span></th>
                <th className="num"><span>Generations <Hint text="Lifetime count of generations this account started, failed ones included." /></span></th>
                <th>Joined</th>
                <th><span>Free credit <Hint text="The signup credit: given, withheld (another account on this network or device already had it, or the account was flagged), or taken back by an admin." /></span></th>
                <th>Status</th>
                <th className="num">Actions</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((u) => (
                <tr key={u.id}>
                  <td>
                    <div className="cell-strong">{u.email}</div>
                    <div className="sub mono-id">user:{u.id}</div>
                  </td>
                  <td className="num">
                    <span className={u.credits === 0 ? 'text-subtle' : 'cell-strong'}>{num(u.credits)}</span>
                    {u.trial_expires_at
                      ? <div className="sub">+{u.trial_credits} trial · until {formatShortDate(u.trial_expires_at)}</div>
                      : u.trial_granted_at ? <div className="sub">trial used</div> : null}
                  </td>
                  <td className="num">{num(u.generations_used)}</td>
                  <td className="whitespace-nowrap">{formatShortDate(u.created_at)}</td>
                  <td className="whitespace-nowrap">
                    <span className={u.bonus === 'withheld' ? 'text-amber-300' : u.bonus === 'granted' ? 'text-ink' : 'text-subtle'}>
                      {bonusText(u.bonus, u.bonus_withheld_reason)}
                    </span>
                    {u.paid && <div className="sub">paid</div>}
                  </td>
                  <td>
                    <StatusBadges account={{ banned_at: u.banned_at, flagged: u.signup_flagged_at ? (u.signup_flag_reason || 'flagged') : null,
                                             is_admin: u.is_admin, email_verified: u.email_verified }} />
                  </td>
                  <td>
                    <div className="flex flex-wrap justify-end gap-2">
                      <button type="button" className="btn-ghost btn-sm" onClick={() => setReviewing(u)}>Review</button>
                      <button type="button" className="btn-ghost btn-sm" onClick={() => setEditing(u)}>Credits</button>
                      {u.id !== meId && (
                        <>
                          <button type="button" className="btn-ghost btn-sm" onClick={() => void toggleAdmin(u)}>
                            {u.is_admin ? 'Remove admin' : 'Make admin'}
                          </button>
                          <button type="button" className="btn-ghost btn-sm text-red-400" onClick={() => void remove(u)}>
                            <Icon name="trash" /> Delete
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <AnimatePresence>
        {reviewing && <UserReview user={reviewing} meId={meId} onClose={() => setReviewing(null)} onChanged={() => void load()} />}
      </AnimatePresence>
      <AnimatePresence>
        {editing && <CreditsModal user={editing} onClose={() => setEditing(null)} onDone={() => {
          // The admin's own row: the navbar badge shows that balance too.
          if (changesOwnBalance(editing.id, meId)) notifyCreditsChanged();
          setEditing(null);
          void load();
        }} />}
      </AnimatePresence>
    </section>
  );
}

function CreditsModal({ user, onClose, onDone }: { user: AdminUser; onClose: () => void; onDone: () => void }) {
  const { show } = useToast();
  const boxRef = useDialog<HTMLDivElement>(true, onClose);
  const [delta, setDelta] = useState('10');
  const [reason, setReason] = useState('');
  const [trialAmount, setTrialAmount] = useState(TRIAL_DEFAULT_CREDITS);
  const [trialDays, setTrialDays] = useState(TRIAL_DEFAULT_DAYS);
  const [busy, setBusy] = useState(false);

  async function applyCredits() {
    const n = parseInt(delta, 10);
    if (!Number.isFinite(n) || n === 0) { show('Enter a whole number of credits other than 0', 'error'); return; }
    if (reason.trim().length < 3) { show('Write why — it goes in the audit log', 'error'); return; }
    setBusy(true);
    try {
      const r = await adminFetch<{ credits: number }>('/admin/add-credits', {
        method: 'POST', body: JSON.stringify({ user_id: user.id, credits: n, reason: reason.trim() }),
      });
      show(`Balance is now ${r.credits} credits`, 'success');
      onDone();
    } catch (e: any) {
      show(e?.message || 'Failed', 'error');
    } finally {
      setBusy(false);
    }
  }

  async function grantTrial() {
    const credits = parseInt(trialAmount, 10);
    const days = parseInt(trialDays, 10);
    if (!Number.isFinite(credits) || credits < 1 || credits > TRIAL_MAX_CREDITS) { show(`Trial credits must be 1–${TRIAL_MAX_CREDITS}`, 'error'); return; }
    if (!Number.isFinite(days) || days < 1 || days > TRIAL_MAX_DAYS) { show(`Days must be 1–${TRIAL_MAX_DAYS}`, 'error'); return; }
    setBusy(true);
    try {
      const r = await adminFetch<{ trial_credits: number; trial_expires_at: string }>('/admin/grant-trial', {
        method: 'POST', body: JSON.stringify({ email: user.email, credits, days, reason: reason.trim() }),
      });
      show(`Granted ${r.trial_credits} trial credits until ${formatShortDate(r.trial_expires_at)}`, 'success');
      onDone();
    } catch (e: any) {
      // "<email> already had a trial": the visit journey logs the code, not the email.
      show(e?.message || 'Failed', 'error', `Grant trial failed: ${e?.body?.detail?.error ?? e?.status ?? 'error'}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <motion.div className="modal-overlay" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
                onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <motion.div ref={boxRef} role="dialog" aria-modal="true" aria-labelledby="credits-title" className="modal-box"
                  initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 16 }}>
        <div className="flex items-center justify-between gap-3 mb-4">
          <h2 id="credits-title" className="h-card">Credits for {user.email}</h2>
          <button type="button" className="icon-btn" aria-label="Close" onClick={onClose}><Icon name="close" /></button>
        </div>
        <p className="text-sm text-muted mb-5">Paid balance: <span className="cell-strong">{num(user.credits)}</span></p>

        <label className="field-label" htmlFor="credit-delta">Add credits (negative to remove)</label>
        <input id="credit-delta" type="number" step={1} value={delta} onChange={(e) => setDelta(e.target.value)} className="input-dark mb-3" />
        <label className="field-label" htmlFor="credit-reason">Why (saved in the audit log)</label>
        <input id="credit-reason" type="text" maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)}
               placeholder="e.g. refund for a broken build #123" className="input-dark mb-4" />
        <button type="button" className="btn-primary btn-block" disabled={busy} onClick={() => void applyCredits()}>Apply</button>

        <div className="divider mt-6 pt-5">
          <h3 className="font-semibold text-ink text-sm mb-1">Tester trial</h3>
          <p className="text-xs text-subtle mb-4">Separate from paid credits · Standard only · expires · once per user.</p>
          {user.trial_granted_at ? (
            <p className="text-sm text-muted">
              Already granted {formatShortDate(user.trial_granted_at)}
              {user.trial_expires_at ? ` — ${user.trial_credits} left until ${formatShortDate(user.trial_expires_at)}` : ' — expired or used up'}.
            </p>
          ) : (
            <>
              <div className="grid grid-cols-2 gap-3 mb-4">
                <div>
                  <label className="field-label" htmlFor="trial-amount">Credits (max {TRIAL_MAX_CREDITS})</label>
                  <input id="trial-amount" type="number" min={1} max={TRIAL_MAX_CREDITS} value={trialAmount}
                         onChange={(e) => setTrialAmount(e.target.value)} className="input-dark" />
                </div>
                <div>
                  <label className="field-label" htmlFor="trial-days">Days (max {TRIAL_MAX_DAYS})</label>
                  <input id="trial-days" type="number" min={1} max={TRIAL_MAX_DAYS} value={trialDays}
                         onChange={(e) => setTrialDays(e.target.value)} className="input-dark" />
                </div>
              </div>
              <button type="button" className="btn-outline btn-block" disabled={busy} onClick={() => void grantTrial()}>Grant trial</button>
            </>
          )}
        </div>
      </motion.div>
    </motion.div>
  );
}
