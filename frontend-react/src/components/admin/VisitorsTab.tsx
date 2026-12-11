import { useEffect, useState } from 'react';
import Icon from '../Icon';
import Spinner from '../Spinner';
import Hint from './Hint';
import { adminFetch } from '../../lib/admin';
import { buddyLine, num, share } from '../../lib/adminFormat';
import { formatShortDate } from '../../lib/format';
import type { AdminEngagement, AdminVisit, PageStat } from '../../types';

const VISITS_PAGE = 30;

const PAGE_NAMES: Record<string, string> = {
  '/': 'Home',
  '/pricing': 'Pricing',
  '/fivem-script-checker': 'Script checker',
  '/fivem-script-checker-editor': 'Script checker in the editor',
  '/fivem-handling-tuner': 'Handling tuner',
  '/qbcore-vs-qbox': 'QBCore vs Qbox guide',
  '/scriptforge': 'ScriptForge',
  '/generator': 'ScriptForge',
  '/dashboard': 'Account',
  '/admin': 'Admin',
  '/reset-password': 'Reset password',
  '/feedback': 'Feedback survey',
  '/terms': 'Terms',
  '/refund-policy': 'Refund policy',
  '/privacy': 'Privacy',
};
const pageName = (path: string) => PAGE_NAMES[path] ?? path;

export function duration(seconds: number): string {
  if (seconds <= 0) return '0s';
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  if (h > 0) return `${h}h ${String(m).padStart(2, '0')}m`;
  if (m > 0) return `${m}m ${String(s).padStart(2, '0')}s`;
  return `${s}s`;
}

/** Admin → Visitors: time on site, which pages people leave from, and recent
 * visits step by step. Admin visits are left out everywhere. */
export default function VisitorsTab() {
  const [engagement, setEngagement] = useState<AdminEngagement | null>(null);
  const [visits, setVisits] = useState<AdminVisit[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function loadVisits(reset: boolean) {
    setLoading(true);
    try {
      const offset = reset ? 0 : visits.length;
      const page = await adminFetch<AdminVisit[]>(`/admin/visits?limit=${VISITS_PAGE}&offset=${offset}`);
      setVisits((v) => (reset ? page : [...v, ...page]));
      setHasMore(page.length === VISITS_PAGE);
    } catch (e: any) {
      setError(e?.message || 'Could not load visits.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    adminFetch<AdminEngagement>('/admin/engagement').then(setEngagement).catch((e) => setError(e?.message || 'Could not load time on site.'));
    void loadVisits(true);
  }, []);

  const week = engagement?.periods.find((p) => p.key === '7d');
  const month = engagement?.periods.find((p) => p.key === '30d');
  return (
    <div className="mt-6 space-y-6">
      {error && <div className="notice notice-error"><Icon name="warning" /> {error}</div>}
      {!engagement && !error && <div className="flex justify-center py-12"><Spinner size={28} /></div>}
      {engagement && (
        <>
          <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
            <Tile label="Online now" value={num(engagement.online_now)} hint="Tabs that sent a heartbeat in the last 90 seconds." />
            <Tile label="Visits · 7 days" value={num(week?.visits ?? 0)} hint="One visit = one browser tab that was open and in use." />
            <Tile label="Average stay · 7 days" value={duration(week?.avg_seconds ?? 0)} hint="Active time only: a tab counts while it is visible and used (5 minutes without input stops the clock)." />
            <Tile label="Total time · 30 days" value={duration(month?.total_seconds ?? 0)} hint="All active time across every visit in the last 30 days." />
          </div>

          <section className="panel" aria-labelledby="time-title">
            <div className="panel-head">
              <div>
                <h2 id="time-title" className="panel-title">Time on site</h2>
                <p className="panel-note">Active time only. One visit = one browser tab.</p>
              </div>
            </div>
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Period</th>
                    <th className="num">Visits</th>
                    <th className="num">Average stay</th>
                    <th className="num">Median</th>
                    <th className="num"><span>Signed in <Hint text="Average stay of signed-in visits; in brackets, how many different accounts." /></span></th>
                    <th className="num">Visitors</th>
                    <th className="num">Total time</th>
                  </tr>
                </thead>
                <tbody>
                  {engagement.periods.map((p) => (
                    <tr key={p.key}>
                      <td className="cell-strong whitespace-nowrap">{p.label}</td>
                      <td className="num">{num(p.visits)}</td>
                      <td className="num">{duration(p.avg_seconds)}</td>
                      <td className="num">{duration(p.median_seconds)}</td>
                      <td className="num">{duration(p.avg_seconds_signed_in)} <span className="text-subtle">({p.unique_signed_in_users})</span></td>
                      <td className="num">{duration(p.avg_seconds_visitors)}</td>
                      <td className="num">{duration(p.total_seconds)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {engagement.pages.length > 0 && <Pages pages={engagement.pages} />}
          {engagement.buddy && (
            <p className="text-sm text-muted">
              {buddyLine(engagement.buddy)}{' '}
              <Hint text="Visits in the last 30 days (admins left out) that opened the tips of Forge, the helper in the corner, at least once. Hidden: how often someone pressed Hide helper." />
            </p>
          )}
        </>
      )}

      <section className="panel" aria-labelledby="visits-title">
        <div className="panel-head">
          <div>
            <h2 id="visits-title" className="panel-title">Recent visits</h2>
            <p className="panel-note">The pages each visit went through and what happened on the way. Open a visit to see every step.</p>
          </div>
        </div>
        {visits.length === 0 && !loading && <div className="panel-empty">No visits yet.</div>}
        <div className="divide-y divide-line">
          {visits.map((v) => <Visit key={v.id} v={v} />)}
        </div>
        {hasMore && (
          <div className="panel-foot">
            <button type="button" className="btn-ghost" disabled={loading} onClick={() => void loadVisits(false)}>
              {loading ? 'Loading…' : `Load ${VISITS_PAGE} more`}
            </button>
          </div>
        )}
      </section>
    </div>
  );
}

function Tile({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <div className="kpi">
      <div className="kpi-label">{label} <Hint text={hint} /></div>
      <div className="kpi-value">{value}</div>
    </div>
  );
}

function Pages({ pages }: { pages: PageStat[] }) {
  return (
    <section className="panel" aria-labelledby="pages-title">
      <div className="panel-head">
        <div>
          <h2 id="pages-title" className="panel-title">Pages and exits · last 30 days</h2>
          <p className="panel-note">A high exit rate is where people give up.</p>
        </div>
      </div>
      <div className="table-scroll">
        <table className="data-table">
          <thead>
            <tr>
              <th>Page</th>
              <th className="num">Views</th>
              <th className="num">Visits</th>
              <th className="num">Average time</th>
              <th className="num"><span>Exits <Hint text="Finished visits whose last page this was." /></span></th>
              <th className="num"><span>Exit rate <Hint text="Exits divided by the visits that saw the page." /></span></th>
            </tr>
          </thead>
          <tbody>
            {pages.map((p) => (
              <tr key={p.path}>
                <td><div className="cell-strong">{pageName(p.path)}</div><div className="sub mono-id">{p.path}</div></td>
                <td className="num">{num(p.views)}</td>
                <td className="num">{num(p.visits)}</td>
                <td className="num">{duration(p.avg_seconds)}</td>
                <td className="num">{num(p.exits)}</td>
                <td className="num">
                  {p.exit_rate >= 0.5
                    ? <span className="status-pill is-bad"><Icon name="warning" /> {share(p.exit_rate)}</span>
                    : share(p.exit_rate)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Visit({ v }: { v: AdminVisit }) {
  const [open, setOpen] = useState(false);
  const pages = v.steps.filter((s) => s.kind === 'page');
  const shown = pages.slice(-6);
  return (
    <div>
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open}
              className="w-full text-left px-5 py-3 hover:bg-white/[0.02] transition-colors">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <span className="cell-strong text-sm">{v.user_email ?? 'Visitor'}</span>
            <span className="text-subtle text-xs ml-2">{formatShortDate(v.started_at)}</span>
          </div>
          <div className="flex items-center gap-3 text-xs">
            {v.online ? <span className="status-pill is-ok"><Icon name="circle" /> Online now</span>
              : v.left_after_error ? <span className="status-pill is-bad"><Icon name="warning" /> Left after an error</span>
              : v.exit_page ? <span className="text-subtle">Left from <span className="text-muted">{pageName(v.exit_page)}</span></span>
              : null}
            <span className="cell-strong whitespace-nowrap">{duration(v.active_seconds)}</span>
            <span className="text-subtle" aria-hidden="true">{open ? '▾' : '▸'}</span>
          </div>
        </div>
        <div className="text-xs text-muted mt-1 break-words">
          {pages.length > shown.length && <span className="text-subtle">… → </span>}
          {shown.map((p, i) => <span key={i}>{i > 0 && <span className="text-subtle"> → </span>}{pageName(p.label)}</span>)}
          {v.last_event && !v.online && (
            <span className={v.last_event.kind === 'error' ? 'text-red-300' : 'text-subtle'}>{'  ·  last: '}{v.last_event.label}</span>
          )}
        </div>
      </button>
      {open && (
        <ol className="px-5 pb-4 pt-1 space-y-1.5 border-l-2 border-line ml-7">
          {v.steps_truncated > 0 && <li className="text-subtle text-xs">{v.steps_truncated} earlier steps not shown</li>}
          {v.steps.map((s, i) => (
            <li key={i} className="text-xs flex items-baseline gap-2">
              <span className="text-subtle w-16 flex-shrink-0 whitespace-nowrap">
                {new Date(s.at.endsWith('Z') ? s.at : `${s.at}Z`).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}
              </span>
              {s.kind === 'page'
                ? <span className="text-ink"><Icon name="flag" /> {pageName(s.label)} <span className="text-subtle">· {duration(s.seconds)}</span></span>
                : s.kind === 'error'
                  ? <span className="text-red-300"><Icon name="close" /> {s.label}</span>
                  : <span className="text-muted"><Icon name="check" /> {s.label}</span>}
            </li>
          ))}
          {!v.online && <li className="text-xs text-subtle pl-[4.5rem]">Left the site</li>}
        </ol>
      )}
    </div>
  );
}
