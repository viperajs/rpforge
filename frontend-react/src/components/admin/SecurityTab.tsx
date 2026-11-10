import { useEffect, useState } from 'react';
import Icon from '../Icon';
import Spinner from '../Spinner';
import Hint from './Hint';
import { adminFetch } from '../../lib/admin';
import { PROBE_IP, spoofProbeFromError, spoofVerdict } from '../../lib/adminFormat';
import type { SpoofProbe } from '../../lib/adminFormat';
import type { AdminAuditRow, AdminSessionRow, TwoFactorStatus } from '../../lib/admin';
import { formatShortDate } from '../../lib/format';
import { useToast } from '../../lib/toast';

const PAGE = 100;

// Audit actions in plain words. `bad` marks failures worth a second look.
const ACTIONS: Record<string, { label: string; bad?: boolean }> = {
  add_credits: { label: 'Changed credits' },
  grant_trial: { label: 'Granted a trial' },
  toggle_admin: { label: 'Changed admin rights' },
  delete_user: { label: 'Deleted a user' },
  send_survey: { label: 'Sent the survey' },
  view: { label: 'Viewed' },
  '2fa_setup_started': { label: 'Started two-factor setup' },
  '2fa_enrolled': { label: 'Turned two-factor on' },
  '2fa_login': { label: 'Unlocked with a code' },
  '2fa_backup_code_used': { label: 'Unlocked with a backup code' },
  '2fa_failed': { label: 'Wrong two-factor code', bad: true },
  '2fa_password_failed': { label: 'Wrong password at two-factor setup', bad: true },
  reauth: { label: 'Confirmed with a code' },
  reauth_backup_code: { label: 'Confirmed with a backup code' },
  reauth_failed: { label: 'Wrong code when confirming', bad: true },
  '2fa_logout': { label: 'Locked the panel' },
  '2fa_sessions_ended': { label: 'Ended other admin sessions' },
  '2fa_reset': { label: 'Reset two-factor' },
  '2fa_reset_cli': { label: 'Reset two-factor on the server' },
};

const KINDS = [
  { key: 'changes', label: 'Changes' },
  { key: 'security', label: 'Sign-ins' },
  { key: 'views', label: 'Page views' },
  { key: '', label: 'Everything' },
];

interface Connection {
  ip: string;
  peer: string | null;
  headers: Record<string, string | null>;
  config: { client_ip_header: string | null; trusted_proxy_hops: number };
}

/** What the server sees of this browser's request: the IP every per-IP limit
 * and the audit log use, and the proxy headers it arrived with. */
function ConnectionCheck() {
  const [c, setC] = useState<Connection | null>(null);
  const [probe, setProbe] = useState<SpoofProbe | null>(null);
  useEffect(() => {
    let gone = false;
    (async () => {
      let report: Connection;
      try { report = await adminFetch<Connection>('/admin/security/connection'); } catch { return; }
      if (gone) return;
      setC(report);
      const header = report.config.client_ip_header;
      if (!header) return;
      // Can a visitor set that header? Send one request with a made-up
      // address in it and see who the server says we are (lib/adminFormat.ts).
      let result: SpoofProbe;
      try {
        const seen = await adminFetch<Connection>('/admin/security/connection', { headers: { [header]: PROBE_IP } });
        result = { result: 'answered', ip: seen.ip };
      } catch (err) {
        result = spoofProbeFromError(err);
      }
      if (!gone) setProbe(result);
    })();
    return () => { gone = true; };
  }, []);
  if (!c) return null;
  const configured = Boolean(c.config.client_ip_header) || c.config.trusted_proxy_hops > 0;
  const cf = c.headers['cf-connecting-ip'];
  const verdict = probe ? spoofVerdict(c.config.client_ip_header ?? '', probe) : null;
  return (
    <section className="panel" aria-labelledby="conn-title">
      <div className="panel-head">
        <div>
          <h2 id="conn-title" className="panel-title">
            Connection check
            <Hint text="Per-IP limits (sign-in, signup, generation, the API ceiling), the free-credit-per-network rule and this audit log all use the IP below. It must be your real IP, not one a visitor could type into a header." />
          </h2>
          <p className="panel-note">Your IP as the server sees it: <span className="mono text-ink">{c.ip}</span></p>
        </div>
      </div>
      <div className="panel-body space-y-3">
        {!configured && cf && (
          <div className="notice notice-warn">
            <Icon name="warning" />
            <span>
              Cloudflare sends your real IP ({cf}). Set <span className="mono">CLIENT_IP_HEADER=cf-connecting-ip</span> on
              the backend so every limit uses it — without it the server takes the first X-Forwarded-For entry,
              which a visitor can fake.
            </span>
          </div>
        )}
        {configured && (
          <div className="notice notice-ok">
            <Icon name="check" />
            <span>
              Using {c.config.client_ip_header
                ? <span className="mono">{c.config.client_ip_header}</span>
                : `${c.config.trusted_proxy_hops} trusted proxy hop(s)`}. If the IP above is not yours, change the setting.
            </span>
          </div>
        )}
        {verdict && (
          <div className={`notice ${verdict.state === 'unsafe' ? 'notice-error' : 'notice-ok'}`} data-spoof-check={verdict.state}>
            <Icon name={verdict.state === 'unsafe' ? 'warning' : 'check'} />
            <span>{verdict.text}</span>
          </div>
        )}
        <div className="table-scroll">
          <table className="data-table">
            <tbody>
              {[['socket peer', c.peer] as const, ...Object.entries(c.headers)].map(([name, value]) => (
                <tr key={name}><td className="mono-id whitespace-nowrap">{name}</td><td className="mono text-xs break-all">{value ?? '—'}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}

/** Admin → Security: this admin's two-factor, open admin sessions, and the
 * audit log of everything admins did — who, what, when, from which IP. */
export default function SecurityTab({ meId, onLock, onReset }: { meId?: number; onLock: () => void; onReset: () => void }) {
  const { show } = useToast();
  const [status, setStatus] = useState<TwoFactorStatus | null>(null);
  const [sessions, setSessions] = useState<AdminSessionRow[]>([]);
  const [kind, setKind] = useState('changes');
  const [rows, setRows] = useState<AdminAuditRow[] | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(false);

  async function loadOverview() {
    try {
      const [s, list] = await Promise.all([
        adminFetch<TwoFactorStatus>('/admin/2fa/status'),
        adminFetch<AdminSessionRow[]>('/admin/2fa/sessions'),
      ]);
      setStatus(s);
      setSessions(list);
    } catch (e: any) {
      show(e?.message || 'Could not load the security settings', 'error');
    }
  }

  async function loadAudit(reset: boolean) {
    setLoading(true);
    try {
      const offset = reset ? 0 : (rows?.length ?? 0);
      const page = await adminFetch<AdminAuditRow[]>(`/admin/actions?limit=${PAGE}&offset=${offset}${kind ? `&kind=${kind}` : ''}`);
      setRows((r) => (reset ? page : [...(r ?? []), ...page]));
      setHasMore(page.length === PAGE);
    } catch (e: any) {
      show(e?.message || 'Could not load the audit log', 'error');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void loadOverview(); }, []);
  useEffect(() => { void loadAudit(true); }, [kind]);

  async function endOthers() {
    try {
      const r = await adminFetch<{ ended: number }>('/admin/2fa/sessions/end-others', { method: 'POST' });
      show(`Ended ${r.ended} other session${r.ended === 1 ? '' : 's'}`, 'success');
      void loadOverview();
    } catch (e: any) {
      show(e?.message || 'Failed', 'error');
    }
  }

  async function replaceAuthenticator() {
    if (!meId || !window.confirm('Turn off two-factor for your account and set it up again with a new phone? This locks the panel now.')) return;
    try {
      await adminFetch('/admin/2fa/reset', { method: 'POST', body: JSON.stringify({ user_id: meId }) });
      onReset();
    } catch (e: any) {
      show(e?.message || 'Failed', 'error');
    }
  }

  return (
    <div className="mt-6 space-y-6">
      <section className="panel" aria-labelledby="tfa-title">
        <div className="panel-head">
          <div>
            <h2 id="tfa-title" className="panel-title">
              Two-factor
              <Hint text="The admin panel needs your password and a code from your authenticator app. Money and access actions ask for a fresh code." />
            </h2>
            {status && (
              <p className="panel-note">
                On since {formatShortDate(status.enrolled_at)} · a session ends after {status.idle_minutes} minutes
                without activity or {status.max_hours} hours at most · a fresh code lasts {status.reauth_minutes} minutes.
              </p>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn-outline btn-sm" onClick={onLock}><Icon name="lock" /> Lock panel now</button>
            <button type="button" className="btn-ghost btn-sm" onClick={() => void replaceAuthenticator()}>Replace authenticator</button>
          </div>
        </div>
        <div className="panel-body">
          {!status ? <Spinner size={24} /> : (
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="kv">
                <span className="text-muted">Backup codes left</span>
                {status.backup_codes_left <= 3
                  ? <span className="status-pill is-warn"><Icon name="warning" /> {status.backup_codes_left} — replace the authenticator soon to get new ones</span>
                  : <span className="cell-strong">{status.backup_codes_left} of 10</span>}
              </div>
              <div className="kv">
                <span className="text-muted">This session ends</span>
                <span className="cell-strong">
                  {status.session ? formatShortDate(status.session.expires_at) : '—'}
                </span>
              </div>
            </div>
          )}
        </div>
      </section>

      <section className="panel" aria-labelledby="sessions-title">
        <div className="panel-head">
          <div>
            <h2 id="sessions-title" className="panel-title">
              Your open admin sessions
              <Hint text="Every browser tab where you unlocked the panel and that hasn't timed out. One you don't recognise? End the others and replace your authenticator." />
            </h2>
          </div>
          {sessions.length > 1 && <button type="button" className="btn-ghost btn-sm" onClick={() => void endOthers()}>End the other sessions</button>}
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead><tr><th>Opened</th><th>Last active</th><th>IP</th><th>Browser</th><th /></tr></thead>
            <tbody>
              {sessions.map((s) => (
                <tr key={s.id}>
                  <td className="whitespace-nowrap">{formatShortDate(s.created_at)}</td>
                  <td className="whitespace-nowrap">{formatShortDate(s.last_seen_at)}</td>
                  <td className="mono-id">{s.ip ?? '—'}</td>
                  <td className="text-xs text-subtle" style={{ maxWidth: 360 }}>{s.user_agent ?? '—'}</td>
                  <td>{s.current && <span className="badge badge-green">This tab</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <ConnectionCheck />

      <section className="panel" aria-labelledby="audit-title">
        <div className="panel-head">
          <div>
            <h2 id="audit-title" className="panel-title">
              Audit log
              <Hint text="Everything admins did, newest first: who, what, when and from which IP. Changes are credits, trials, admin rights, deletions and surveys; sign-ins are two-factor events." />
            </h2>
          </div>
          <div className="mini-seg" role="group" aria-label="Which entries">
            {KINDS.map((k) => (
              <button key={k.key || 'all'} type="button" aria-pressed={kind === k.key} onClick={() => setKind(k.key)}>{k.label}</button>
            ))}
          </div>
        </div>
        {rows === null ? <div className="flex justify-center py-10"><Spinner size={24} /></div>
          : rows.length === 0 ? <div className="panel-empty">Nothing here yet.</div> : (
            <div className="table-scroll" style={{ opacity: loading ? 0.55 : 1 }}>
              <table className="data-table">
                <thead><tr><th>When</th><th>Who</th><th>What</th><th>About</th><th>Details</th><th>IP</th></tr></thead>
                <tbody>
                  {rows.map((a) => {
                    const meta = ACTIONS[a.action] ?? { label: a.action };
                    return (
                      <tr key={a.id}>
                        <td className="whitespace-nowrap">{formatShortDate(a.created_at)}</td>
                        <td>{a.actor_email ?? `user:${a.actor_id}`}</td>
                        <td className="whitespace-nowrap">
                          {meta.bad ? <span className="status-pill is-bad"><Icon name="warning" /> {meta.label}</span> : meta.label}
                        </td>
                        <td>{a.target_user_id !== null ? (a.target_email ?? `user:${a.target_user_id}`) : '—'}</td>
                        <td style={{ maxWidth: 360 }}>
                          {a.amount !== null && a.action === 'add_credits' && <span className="cell-strong">{a.amount > 0 ? '+' : ''}{a.amount} credits </span>}
                          {a.amount !== null && a.action === 'grant_trial' && <span className="cell-strong">{a.amount} trial credits </span>}
                          {a.action === 'toggle_admin' && <span className="cell-strong">{a.amount ? 'made admin ' : 'admin removed '}</span>}
                          <span className="text-muted break-words">{a.reason ?? ''}</span>
                        </td>
                        <td className="mono-id whitespace-nowrap" title={a.user_agent ?? undefined}>{a.ip ?? '—'}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        {hasMore && (
          <div className="panel-foot">
            <button type="button" className="btn-ghost" disabled={loading} onClick={() => void loadAudit(false)}>
              {loading ? 'Loading…' : `Load ${PAGE} more`}
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
