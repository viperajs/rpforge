import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import Icon from '../components/Icon';
import type { IconName } from '../components/Icon';
import Spinner from '../components/Spinner';
import AdminFeedback from '../components/AdminFeedback';
import Overview from '../components/admin/Overview';
import GenerationsTab from '../components/admin/GenerationsTab';
import PaymentsTab from '../components/admin/PaymentsTab';
import UsersTab from '../components/admin/UsersTab';
import VisitorsTab from '../components/admin/VisitorsTab';
import { ApiError } from '../lib/api';
import { adminFetch } from '../lib/admin';
import { useAuth } from '../lib/auth';

type Tab = 'overview' | 'generations' | 'payments' | 'users' | 'visitors' | 'feedback';

const TABS: { key: Tab; label: string; icon: IconName }[] = [
  { key: 'overview', label: 'Overview', icon: 'target' },
  { key: 'generations', label: 'Generations', icon: 'code' },
  { key: 'payments', label: 'Payments', icon: 'credits' },
  { key: 'users', label: 'Users', icon: 'user' },
  { key: 'visitors', label: 'Visitors', icon: 'history' },
  { key: 'feedback', label: 'Feedback', icon: 'thumbUp' },
];

/** Admin panel (2026-10): Overview first — money, usage and cost per tier in
 * euros — then searchable lists. The open tab and the generation search live
 * in the URL (?tab=generations&q=%23123), so a reload or a link keeps them. */
export default function Admin() {
  const { user, token, logout } = useAuth();
  const [params, setParams] = useSearchParams();
  const [access, setAccess] = useState<'loading' | 'granted' | 'denied'>('loading');
  const [deniedMsg, setDeniedMsg] = useState('You need admin rights to see this page.');
  const [refreshKey, setRefreshKey] = useState(0);
  const [updatedAt, setUpdatedAt] = useState(() => new Date());

  const tab = (TABS.some((t) => t.key === params.get('tab')) ? params.get('tab') : 'overview') as Tab;
  const query = params.get('q') ?? '';

  useEffect(() => {
    if (!token) { setAccess('denied'); setDeniedMsg('Log in with an admin account to see this page.'); return; }
    adminFetch('/admin/stats')
      .then(() => setAccess('granted'))
      .catch((err) => {
        setAccess('denied');
        if (err instanceof ApiError && err.status === 401) { setDeniedMsg('Your session expired. Log in again.'); logout(); }
        else if (err instanceof ApiError && err.status === 403) setDeniedMsg('This account has no admin rights.');
        else setDeniedMsg('Could not reach the server.');
      });
  }, [token, logout]);

  function go(next: Tab, q?: string) {
    const p = new URLSearchParams(params);
    p.set('tab', next);
    if (q !== undefined) { if (q) p.set('q', q); else p.delete('q'); }
    if (next !== 'generations') p.delete('q');
    setParams(p, { replace: next === tab });
  }

  if (access === 'loading') {
    return <div className="min-h-[60vh] flex items-center justify-center"><Spinner size={32} /></div>;
  }
  if (access === 'denied') {
    return (
      <div className="page-narrow py-24 text-center">
        <span className="icon-tile mx-auto"><Icon name="lock" /></span>
        <h1 className="h-section mt-5">Admin only</h1>
        <p className="lead mt-3">{deniedMsg}</p>
        <div className="mt-8 flex justify-center"><Link to="/dashboard" className="btn-outline">Back to your account</Link></div>
      </div>
    );
  }

  return (
    <div className="page pt-10 sm:pt-14 pb-16">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <div className="eyebrow mb-3">Admin</div>
          <h1 className="h-page">Admin panel</h1>
          <p className="mt-2 text-sm text-subtle">Money, usage and users. Amounts in euros; days in UTC.</p>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-xs text-subtle">Updated {updatedAt.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}</span>
          <button type="button" className="btn-outline btn-sm" onClick={() => { setRefreshKey((k) => k + 1); setUpdatedAt(new Date()); }}>
            <Icon name="history" /> Refresh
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
        {tab === 'payments' && <PaymentsTab />}
        {tab === 'users' && <UsersTab meId={user?.id} />}
        {tab === 'visitors' && <VisitorsTab />}
        {tab === 'feedback' && <div className="mt-6"><AdminFeedback /></div>}
      </div>
    </div>
  );
}
