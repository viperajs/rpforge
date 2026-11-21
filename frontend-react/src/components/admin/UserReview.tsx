import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { motion } from 'framer-motion';
import Icon from '../Icon';
import Spinner from '../Spinner';
import CreditAdjustments from './CreditAdjustments';
import Hint from './Hint';
import { adminFetch } from '../../lib/admin';
import { changesOwnBalance, num } from '../../lib/adminFormat';
import { banCandidates, banConfirmText, bonusText, linkReasonText } from '../../lib/antiFarming';
import { notifyCreditsChanged } from '../../lib/credits';
import { formatShortDate } from '../../lib/format';
import { useToast } from '../../lib/toast';
import { useDialog } from '../../lib/useDialog';
import type { AdminAccount, AdminLinkedAccounts, AdminUser } from '../../types';

type Pending = { kind: 'ban' | 'ban-linked' | 'unban' | 'remove-bonus' } | null;

interface BanResult {
  banned: number[];
  already_banned: number[];
  plans_cancelled: number[];
  plans_not_cancelled: number[];
}

/** Admin → Users → Review: one account, its credit adjustments (Adjust
 * credits and the last 20 — CreditAdjustments), the accounts linked to it (the
 * same canonical email, a network or a device id) and what can be done about
 * them — Ban, Ban + linked (a confirmation listing every account it bans),
 * Unban and Remove bonus. Every action asks for a reason, which goes in the
 * audit log, and a fresh authenticator code (adminFetch asks for one). */
export default function UserReview({ user, meId, onClose, onChanged }: {
  user: AdminUser; meId?: number; onClose: () => void; onChanged: () => void;
}) {
  const { show } = useToast();
  const boxRef = useDialog<HTMLDivElement>(true, onClose);
  const [data, setData] = useState<AdminLinkedAccounts | null>(null);
  const [failed, setFailed] = useState(false);
  const [pending, setPending] = useState<Pending>(null);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      setData(await adminFetch<AdminLinkedAccounts>(`/admin/users/${user.id}/linked`));
      setFailed(false);
    } catch (e: any) {
      setFailed(true);
      show(e?.message || 'Failed to load linked accounts', 'error');
    }
  }
  useEffect(() => { void load(); }, [user.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const also = useMemo(() => (data ? banCandidates(data.linked) : []), [data]);
  const account = data?.user;
  const self = user.id === meId;

  function ask(kind: NonNullable<Pending>['kind']) {
    setReason('');
    setPending({ kind });
  }

  async function run() {
    if (!pending || !account) return;
    const why = reason.trim();
    if ((pending.kind === 'ban' || pending.kind === 'ban-linked') && why.length < 3) {
      show('Write why — it goes in the audit log', 'error');
      return;
    }
    setBusy(true);
    try {
      if (pending.kind === 'ban' || pending.kind === 'ban-linked') {
        const linked_ids = pending.kind === 'ban-linked' ? also.map((a) => a.id) : [];
        const r = await adminFetch<BanResult>(`/admin/users/${account.id}/ban`, {
          method: 'POST', body: JSON.stringify({ reason: why, linked_ids }),
        });
        const n = r.banned.length;
        show(`Banned ${n} account${n === 1 ? '' : 's'}`, 'success');
        if (r.plans_not_cancelled.length) {
          show(`Stripe couldn't be reached for ${r.plans_not_cancelled.length} monthly plan(s): cancel them in Stripe.`, 'error',
            'Ban: plan not cancelled');
        }
      } else if (pending.kind === 'unban') {
        await adminFetch(`/admin/users/${account.id}/unban`, { method: 'POST', body: JSON.stringify({ reason: why }) });
        show('Ban lifted', 'success');
      } else {
        const r = await adminFetch<{ removed: number; credits: number }>(`/admin/users/${account.id}/remove-bonus`, {
          method: 'POST', body: JSON.stringify({ reason: why }),
        });
        show(`Removed ${r.removed} credit${r.removed === 1 ? '' : 's'} · balance ${r.credits}`, 'success');
      }
      setPending(null);
      onChanged();
      await load();
    } catch (e: any) {
      // The message can name an account's email: the visit journey logs the code.
      show(e?.message || 'Failed', 'error', `User review failed: ${e?.body?.detail?.error ?? e?.status ?? 'error'}`);
    } finally {
      setBusy(false);
    }
  }

  const confirmText = !account || !pending ? '' :
    pending.kind === 'ban' ? banConfirmText(account, []) :
    pending.kind === 'ban-linked' ? banConfirmText(account, also) :
    pending.kind === 'unban' ? `Lift the ban on ${account.email}? They can sign in again.` :
    `Take back what is left of ${account.email}'s free credit?`;

  return (
    <motion.div className="modal-overlay" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
                onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <motion.div ref={boxRef} role="dialog" aria-modal="true" aria-labelledby="review-title" className="modal-box modal-box-wide"
                  initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 16 }}>
        <div className="flex items-center justify-between gap-3 mb-4">
          <h2 id="review-title" className="h-card truncate">Review {user.email}</h2>
          <button type="button" className="icon-btn" aria-label="Close" onClick={onClose}><Icon name="close" /></button>
        </div>

        {!data && !failed && <div className="flex justify-center py-10"><Spinner size={28} /></div>}
        {failed && !data && <div className="panel-empty">Couldn’t load this account. <button type="button" className="btn-ghost btn-sm" onClick={() => void load()}>Try again</button></div>}

        {account && (
          <>
            <div className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
              <Fact label="Status">
                <StatusBadges account={account} />
              </Fact>
              <Fact label="Free credit">{bonusText(account.bonus, account.bonus_withheld_reason)}</Fact>
              <Fact label="Joined">{formatShortDate(account.created_at)}</Fact>
              <Fact label="Credits">{num(account.credits)} left · {num(account.credits_used)} used · {account.paid ? 'paid' : 'never paid'}</Fact>
              <Fact label="Signup IP"><span className="mono-id">{account.signup_ip || '—'}</span></Fact>
              <Fact label="Verify IP"><span className="mono-id">{account.verify_ip || '—'}</span></Fact>
              <Fact label="Signup device"><span className="mono-id break-all">{account.signup_device || '—'}</span></Fact>
              <Fact label="Last device"><span className="mono-id break-all">{account.last_device || '—'}</span></Fact>
              {account.banned_at && <Fact label="Ban reason">{account.ban_reason || '—'} · {formatShortDate(account.banned_at)}</Fact>}
            </div>

            <CreditAdjustments userId={account.id} onAdjusted={() => {
              // The admin's own account: the navbar badge shows that balance too.
              if (changesOwnBalance(account.id, meId)) notifyCreditsChanged();
              onChanged();
              void load();
            }} />

            <h3 className="mt-6 mb-2 flex items-center gap-1 text-sm font-semibold text-ink">
              Linked accounts <span className="text-subtle font-normal">· {num(data.linked.length)}</span>
              <Hint text="Accounts with the same email once dots and +tags are ignored, the same network (IPv4 address or IPv6 /64, at signup or verification), or the same device id. A shared network — a dorm, a phone carrier — links strangers too: look before banning." />
            </h3>
            {data.linked.length === 0 ? (
              <div className="panel-empty">No other account shares this email, network or device.</div>
            ) : (
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr><th>Account</th><th>Linked by</th><th>Joined</th><th>Free credit</th><th className="num">Used</th><th>Paid</th><th>Status</th></tr>
                  </thead>
                  <tbody>
                    {data.linked.map((a) => (
                      <tr key={a.id}>
                        <td><div className="cell-strong">{a.email}</div><div className="sub mono-id">user:{a.id}</div></td>
                        <td>{a.reasons.map(linkReasonText).join(' · ')}</td>
                        <td className="whitespace-nowrap">{formatShortDate(a.created_at)}</td>
                        <td>{bonusText(a.bonus, a.bonus_withheld_reason)}</td>
                        <td className="num">{num(a.credits_used)}</td>
                        <td>{a.paid ? <span className="badge badge-green">Paid</span> : <span className="text-subtle">No</span>}</td>
                        <td><StatusBadges account={a} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {data.truncated && <p className="mt-2 text-xs text-subtle">The list was cut at 200 accounts a kind of link.</p>}

            {pending ? (
              <div className="notice notice-warn mt-6 flex-col items-stretch" role="alertdialog" aria-label="Confirm">
                <p className="whitespace-pre-line font-semibold">{confirmText}</p>
                <label className="field-label mt-3" htmlFor="review-reason">Why (saved in the audit log)</label>
                <input id="review-reason" type="text" maxLength={500} value={reason} autoFocus
                       onChange={(e) => setReason(e.target.value)} className="input-dark"
                       placeholder={pending.kind.startsWith('ban') ? 'e.g. farming the free credit with 4 accounts' : 'optional'} />
                <div className="mt-3 flex flex-wrap gap-2">
                  <button type="button" className="btn-primary btn-sm" disabled={busy} onClick={() => void run()}>
                    {busy ? 'Please wait…' : pending.kind === 'ban-linked' ? `Ban ${also.length + 1} accounts`
                      : pending.kind === 'ban' ? 'Ban account' : pending.kind === 'unban' ? 'Lift ban' : 'Remove bonus'}
                  </button>
                  <button type="button" className="btn-ghost btn-sm" disabled={busy} onClick={() => setPending(null)}>Cancel</button>
                </div>
              </div>
            ) : (
              <div className="mt-6 flex flex-wrap gap-2">
                {account.banned_at ? (
                  <button type="button" className="btn-outline btn-sm" onClick={() => ask('unban')}>Unban</button>
                ) : !account.is_admin && !self ? (
                  <>
                    <button type="button" className="btn-outline btn-sm text-red-400" onClick={() => ask('ban')}>Ban</button>
                    <button type="button" className="btn-outline btn-sm text-red-400" disabled={also.length === 0}
                            title={also.length === 0 ? 'No linked account to ban' : undefined} onClick={() => ask('ban-linked')}>
                      Ban + linked ({also.length})
                    </button>
                  </>
                ) : null}
                {account.bonus === 'granted' && !account.paid && (
                  <button type="button" className="btn-ghost btn-sm" disabled={account.credits === 0}
                          title={account.credits === 0 ? 'The free credit was already spent' : undefined}
                          onClick={() => ask('remove-bonus')}>Remove bonus</button>
                )}
              </div>
            )}
          </>
        )}
      </motion.div>
    </motion.div>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <div className="field-label">{label}</div>
      <div className="text-ink">{children}</div>
    </div>
  );
}

export function StatusBadges({ account }: { account: Pick<AdminAccount, 'banned_at' | 'flagged' | 'is_admin' | 'email_verified'> }) {
  return (
    <span className="inline-flex flex-wrap gap-1">
      {account.banned_at && <span className="badge badge-red">Banned</span>}
      {account.flagged && <span className="badge badge-amber" title={`Flagged at signup: ${account.flagged.replace('_', ' ')}`}>Flagged</span>}
      {account.is_admin && <span className="badge badge-amber">Admin</span>}
      {!account.banned_at && !account.flagged && !account.is_admin && (
        <span className="text-subtle">{account.email_verified ? 'Active' : 'Not verified'}</span>
      )}
    </span>
  );
}
