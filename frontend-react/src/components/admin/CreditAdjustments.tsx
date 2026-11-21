import { useEffect, useState } from 'react';
import Spinner from '../Spinner';
import Hint from './Hint';
import { adjustCredits, creditAdjustments } from '../../lib/admin';
import { adjustmentInput, adjustResultText, CREDIT_ADJUSTMENTS_SHOWN, MAX_CREDIT_CHANGE, signedCredits } from '../../lib/adminFormat';
import { formatShortDate } from '../../lib/format';
import { useToast } from '../../lib/toast';
import type { AdminCreditAdjustResult, AdminCreditAdjustments } from '../../types';

/** Admin → Users → Review → Credit adjustments: Adjust credits (a signed
 * whole number and a required reason; the server never takes the balance
 * below 0 and asks for a fresh authenticator code) and the account's last 20
 * adjustments, newest first, with who made each. */
export default function CreditAdjustments({ userId, onAdjusted }: {
  userId: number; onAdjusted: (r: AdminCreditAdjustResult) => void;
}) {
  const { show } = useToast();
  const [data, setData] = useState<AdminCreditAdjustments | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const [delta, setDelta] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      setData(await creditAdjustments(userId));
      setFailed(false);
    } catch (e: any) {
      setFailed(true);
      show(e?.message || 'Failed to load credit adjustments', 'error', 'Credit adjustments: load failed');
    }
  }
  useEffect(() => { void load(); }, [userId]); // eslint-disable-line react-hooks/exhaustive-deps

  function close() {
    setOpen(false);
    setDelta('');
    setReason('');
  }

  async function apply() {
    const input = adjustmentInput(delta, reason);
    if (!input.ok) { show(input.error, 'error'); return; }
    setBusy(true);
    try {
      const r = await adjustCredits(userId, input.delta, input.reason);
      show(adjustResultText(r), 'success');
      close();
      onAdjusted(r);
      await load();
    } catch (e: any) {
      show(e?.message || 'Failed', 'error', `Adjust credits failed: ${e?.body?.detail?.error ?? e?.status ?? 'error'}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mt-6" aria-labelledby="adjustments-title">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h3 id="adjustments-title" className="flex items-center gap-1 text-sm font-semibold text-ink">
          Credit adjustments <span className="text-subtle font-normal">· last {CREDIT_ADJUSTMENTS_SHOWN}</span>
          <Hint text="Paid credits an admin added or removed, with why. Tester trial and monthly-plan credits are separate buckets. The balance never goes below 0: a larger removal takes it to 0, and the row shows what was asked." />
        </h3>
        {!open && (
          <button type="button" className="btn-outline btn-sm ml-auto" onClick={() => setOpen(true)}>Adjust credits</button>
        )}
      </div>

      {open && (
        <form className="card-quiet mb-3" onSubmit={(e) => { e.preventDefault(); void apply(); }}>
          <div className="flex flex-wrap gap-3">
            <div className="w-44">
              <label className="field-label" htmlFor="adjust-delta">Credits (− to remove)</label>
              <input id="adjust-delta" type="number" step={1} min={-MAX_CREDIT_CHANGE} max={MAX_CREDIT_CHANGE} required autoFocus
                     value={delta} onChange={(e) => setDelta(e.target.value)} className="input-dark" placeholder="e.g. 10" />
            </div>
            <div className="min-w-0 flex-1 basis-56">
              <label className="field-label" htmlFor="adjust-reason">Why (required, saved in the audit log)</label>
              <input id="adjust-reason" type="text" maxLength={500} required value={reason}
                     onChange={(e) => setReason(e.target.value)} className="input-dark"
                     placeholder="e.g. refund for a broken build #123" />
            </div>
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="submit" className="btn-primary btn-sm" disabled={busy}>{busy ? 'Please wait…' : 'Apply'}</button>
            <button type="button" className="btn-ghost btn-sm" disabled={busy} onClick={close}>Cancel</button>
          </div>
        </form>
      )}

      {!data && !failed && <div className="flex justify-center py-6"><Spinner size={22} /></div>}
      {failed && !data && (
        <div className="panel-empty">Couldn’t load the adjustments. <button type="button" className="btn-ghost btn-sm" onClick={() => void load()}>Try again</button></div>
      )}
      {data && data.adjustments.length === 0 && <div className="panel-empty">No admin has adjusted this account’s credits.</div>}
      {data && data.adjustments.length > 0 && (
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr><th>When</th><th className="num">Change</th><th>Reason</th><th>By</th></tr>
            </thead>
            <tbody>
              {data.adjustments.map((a) => (
                <tr key={a.id}>
                  <td className="whitespace-nowrap">{formatShortDate(a.created_at)}</td>
                  <td className="num whitespace-nowrap">
                    <span className={`font-semibold ${a.delta < 0 ? 'text-red-400' : 'text-emerald-400'}`}>{signedCredits(a.delta)}</span>
                  </td>
                  <td className="break-words">{a.reason || <span className="text-subtle">—</span>}</td>
                  <td>
                    <div>{a.admin_email ?? <span className="text-subtle">deleted admin</span>}</div>
                    <div className="sub mono-id">user:{a.admin_id}</div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
