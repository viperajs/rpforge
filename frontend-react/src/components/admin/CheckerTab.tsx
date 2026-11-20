import { useEffect, useState } from 'react';
import Icon from '../Icon';
import Spinner from '../Spinner';
import Hint from './Hint';
import { adminFetch } from '../../lib/admin';
import { num } from '../../lib/adminFormat';

interface CheckerAnswer {
  checks: number;
  by_mode: { paste: number; zip: number };
  rules: { id: string; title: string; severity: 'error' | 'warning' | 'note'; count: number }[];
  cta: { fix: number; convert: number; generate: number; editor: number };
}

/** Admin → Checker: the free Script Checker's counters (backend
 * checker_stats.py). Nothing else is recorded about a check — no code, file
 * names or IPs — so this is all there is to show. */
export default function CheckerTab() {
  const [data, setData] = useState<CheckerAnswer | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    adminFetch<CheckerAnswer>('/admin/checker').then(setData).catch((e) => setError(e?.message || 'Could not load the checker counters.'));
  }, []);

  if (error) return <div className="notice notice-error mt-6"><Icon name="warning" /> {error}</div>;
  if (!data) return <div className="flex justify-center py-12"><Spinner size={28} /></div>;

  const tiles: [string, number, string][] = [
    ['Checks run', data.checks, 'Every check that ran, pasted or zipped, since the page went live.'],
    ['Pasted', data.by_mode.paste, 'Checks of pasted files.'],
    ['Zips', data.by_mode.zip, 'Checks of an uploaded zip.'],
    ['Fix clicks', data.cta.fix, 'Clicks on "Fix it with RPForge" under a result.'],
    ['Convert clicks', data.cta.convert, 'Clicks on "Convert it" under a result.'],
    ['Editor clicks', data.cta.editor ?? 0, 'Clicks on "Run this check from your editor", under the intro and under a result.'],
  ];
  const clicks = data.cta.fix + data.cta.convert + data.cta.generate;

  return (
    <div className="mt-6 space-y-6">
      <div className="grid gap-3 grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {tiles.map(([label, n, hint]) => (
          <div key={label} className="kpi">
            <div className="kpi-label">{label} <Hint text={hint} /></div>
            <div className="kpi-value">{num(n)}</div>
          </div>
        ))}
      </div>

      <section className="panel" aria-labelledby="checker-rules-title">
        <div className="panel-head">
          <div>
            <h2 id="checker-rules-title" className="panel-title">
              Rules fired
              <Hint text="How many checks each rule fired in — once per check, however many lines it hit. The rules live in backend/script_checker.py." />
            </h2>
            <p className="panel-note">
              {data.checks ? `${num(clicks)} of ${num(data.checks)} checks went on to a Fix or Convert link.` : 'No checks yet.'}
            </p>
          </div>
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Rule</th>
                <th>Severity</th>
                <th className="num">Checks</th>
                <th className="num">Share</th>
              </tr>
            </thead>
            <tbody>
              {[...data.rules].sort((a, b) => b.count - a.count || a.id.localeCompare(b.id)).map((r) => (
                <tr key={r.id}>
                  <td><div className="cell-strong">{r.title}</div><div className="sub mono-id">{r.id}</div></td>
                  <td><span className={`status-pill ${r.severity === 'error' ? 'is-bad' : r.severity === 'warning' ? 'is-warn' : ''}`}>{r.severity}</span></td>
                  <td className="num">{num(r.count)}</td>
                  <td className="num">{data.checks ? `${Math.round((100 * r.count) / data.checks)}%` : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
