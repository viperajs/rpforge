import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import Icon from '../components/Icon';
import type { IconName } from '../components/Icon';
import Spinner from '../components/Spinner';
import AdminFeedback from '../components/AdminFeedback';
import AdminGate from '../components/admin/AdminGate';
import Overview from '../components/admin/Overview';
import GenerationsTab from '../components/admin/GenerationsTab';
import PaymentsTab from '../components/admin/PaymentsTab';
import CryptoTab from '../components/admin/CryptoTab';
import SecurityTab from '../components/admin/SecurityTab';
import UsersTab from '../components/admin/UsersTab';
import VisitorsTab from '../components/admin/VisitorsTab';
import LeadsTab from '../components/admin/LeadsTab';
import CheckerTab from '../components/admin/CheckerTab';
import CreditsTab from '../components/admin/CreditsTab';
import CostsTab from '../components/admin/CostsTab';
import AbuseTab from '../components/admin/AbuseTab';
import { ApiError } from '../lib/api';
import { adminFetch } from '../lib/admin';
import type { TwoFactorStatus } from '../lib/admin';
import { useAuth } from '../lib/auth';

type Tab = 'overview' | 'generations' | 'costs' | 'payments' | 'crypto' | 'credits' | 'users' | 'abuse' | 'visitors' | 'leads' | 'checker' | 'feedback'
  | 'security';

const TABS: { key: Tab; label: string; icon: IconName }[] = [
  { key: 'overview', label: 'Overview', icon: 'target' },
  { key: 'generations', label: 'Generations', icon: 'code' },
  { key: 'costs', label: 'Costs', icon: 'clipboard' },
  { key: 'payments', label: 'Payments', icon: 'credits' },
  { key: 'crypto', label: 'Crypto payments', icon: 'send' },
  { key: 'credits', label: 'Credits', icon: 'sliders' },
  { key: 'users', label: 'Users', icon: 'user' },
  { key: 'abuse', label: 'Abuse', icon: 'ban' },
  { key: 'visitors', label: 'Visitors', icon: 'history' },
  { key: 'leads', label: 'Leads', icon: 'inbox' },
  { key: 'checker', label: 'Checker', icon: 'check' },
  { key: 'feedback', label: 'Feedback', icon: 'thumbUp' },
  { key: 'security', label: 'Security', icon: 'shield' },
];

/** Admin panel (2026-10): Overview first — money, usage and cost per tier in
 * euros — then searchable lists, and Security (two-factor, sessions, audit
 * log). Behind AdminGate: a code from the admin's authenticator app opens it.
 * The open tab and the generation search live in the URL
 * (?tab=generations&q=%23123), so a reload or a link keeps them. */
export default function Admin() {
  const { user, token, logout } = useAuth();
  const [params, setParams] = useSearchParams();
  const [status, setStatus] = useState<TwoFactorStatus | null>(null);
  const [denied, setDenied] = useState<string | null>(null);
  const [gateKey, setGateKey] = useState(0);
  const [refreshKey, setRefreshKey] = useState(0);
  const [updatedAt, setUpdatedAt] = useState(() => new Date());

  const tab = (TABS.some((t) => t.key === params.get('tab')) ? params.get('tab') : 'overview') as Tab;
  const query = params.get('q') ?? '';

  async function loadStatus() {
    try {
      setStatus(await adminFetch<TwoFactorStatus>('/admin/2fa/status'));
      setGateKey((k) => k + 1);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) { setDenied('Your session expired. Log in again.'); logout(); }
      else if (err instanceof ApiError && err.status === 403) setDenied('This account has no admin rights.');
      else setDenied('Could not reach the server.');
    }
  }

  useEffect(() => {
    if (!token) { setDenied('Log in with an admin account to see this page.'); return; }
    setDenied(null);
    void loadStatus();
  }, [token]);

  function go(next: Tab, q?: string) {
    const p = new URLSearchParams(params);
    p.set('tab', next);
    if (q !== undefined) { if (q) p.set('q', q); else p.delete('q'); }
    if (next !== 'generations') p.delete('q');
    setParams(p, { replace: next === tab });
  }

  if (denied) {
    return (
      <div className="page-narrow py-24 text-center">
        <span className="icon-tile mx-auto"><Icon name="lock" /></span>
        <h1 className="h-section mt-5">Admin only</h1>
        <p className="lead mt-3">{denied}</p>
        <div className="mt-8 flex justify-center"><Link to="/dashboard" className="btn-outline">Back to your account</Link></div>
      </div>
    );
  }
  if (!status || !user) {
    return <div className="min-h-[60vh] flex items-center justify-center"><Spinner size={32} /></div>;
  }

  return (
    <AdminGate key={gateKey} initial={status} email={user.email}>
      {(lock) => (
        <div className="page pt-10 sm:pt-14 pb-16">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div className="min-w-0">
              <div className="eyebrow mb-3">Admin</div>
              <h1 className="h-page">Admin panel</h1>
              <p className="mt-2 text-sm text-subtle">Money, usage and users. Amounts in euros; days in UTC.</p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-xs text-subtle">Updated {updatedAt.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}</span>
              <button type="button" className="btn-outline btn-sm" onClick={() => { setRefreshKey((k) => k + 1); setUpdatedAt(new Date()); }}>
                <Icon name="history" /> Refresh
              </button>
              <button type="button" className="btn-ghost btn-sm" onClick={lock} title="Lock the admin panel">
                <Icon name="lock" /> Lock
              </button>
            </div>
          </div>

          <div className="admin-tabs mt-8" role="tablist" aria-label="Admin sections">
            {TABS.map((t) => (
              <button key={t.key} type="button" role="tab" id={`tab-${t.key}`} aria-selected={tab === t.key}
                      aria-controls="admin-tabpanel" className="admin-tab" onClick={() => go(t.key)}>
                <Icon name={t.icon} /> {t.label}
              </button>
            ))}
          </div>

          <div id="admin-tabpanel" role="tabpanel" aria-labelledby={`tab-${tab}`} key={`${tab}-${refreshKey}`}>
            {tab === 'overview' && <Overview onOpenGeneration={(id) => go('generations', `#${id}`)} />}
            {tab === 'generations' && <GenerationsTab query={query} onQueryChange={(q) => go('generations', q)} />}
            {tab === 'costs' && <CostsTab onOpenGeneration={(id) => go('generations', `#${id}`)} />}
            {tab === 'payments' && <PaymentsTab />}
            {tab === 'crypto' && <CryptoTab />}
            {tab === 'users' && <UsersTab meId={user.id} />}
            {tab === 'abuse' && <AbuseTab />}
            {tab === 'visitors' && <VisitorsTab />}
            {tab === 'leads' && <LeadsTab />}
            {tab === 'checker' && <CheckerTab />}
            {tab === 'credits' && <CreditsTab />}
            {tab === 'feedback' && <div className="mt-6"><AdminFeedback /></div>}
            {tab === 'security' && <SecurityTab meId={user.id} onLock={lock} onReset={() => void loadStatus()} />}
          </div>
        </div>
      )}
    </AdminGate>
  );
}
