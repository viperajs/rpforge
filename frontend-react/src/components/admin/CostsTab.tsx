import { useEffect, useState } from 'react';
import Icon from '../Icon';
import Spinner from '../Spinner';
import Hint from './Hint';
import { adminFetch } from '../../lib/admin';
import type { AdminCosts } from '../../lib/admin';
import { accuracyText, eur, flowLabel, MARGIN_DAYS, marginPct, num, pct, ratioSuggestion } from '../../lib/adminFormat';

const RED = { color: 'var(--bad)' };

/** Admin → Costs (2026-12-07): what every flow × tier brought in and cost over
 * the last 7 or 30 days — runs, margin, the worst run, and how close the size
 * quote's estimate came to the real cost — and, per quoted flow, the
 * OUTPUT_RATIO its last delivered runs suggest. The suggestion is shown only:
 * the ratio is changed in backend/pricing.py, by hand. */
export default function CostsTab({ onOpenGeneration }: { onOpenGeneration: (id: number) => void }) {
  const [days, setDays] = useState<number>(30);
  const [data, setData] = useState<AdminCosts | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let live = true;
    setError('');
    adminFetch<AdminCosts>(`/admin/costs?days=${days}`)
      .then((answer) => { if (live) setData(answer); })
      .catch((e) => { if (live) setError(e?.message || 'Could not load the costs.'); });
    return () => { live = false; };
  }, [days]);

  if (error) return <div className="notice notice-error mt-6"><Icon name="warning" /> {error}</div>;
  if (!data) return <div className="flex justify-center py-12"><Spinner size={28} /></div>;
  const { margins } = data;
  const stale = margins.days !== days;

  return (
    <div className="mt-6 space-y-6">
      <section className="panel" aria-labelledby="costs-margins-title">
        <div className="panel-head">
          <h2 id="costs-margins-title" className="panel-title">
            Margin per flow and tier
            <Hint text={`Revenue is credits charged × what a credit of the buyer's own pack or plan nets (${eur(margins.credit_floor_eur)} when no payment is known for them). Cost is what Anthropic billed. Failed runs bring in nothing and still cost, so they are in every total. Runs from before 7 Dec 2026 are not counted.`} />
          </h2>
          <div className="mini-seg" role="group" aria-label="Period">
            {MARGIN_DAYS.map((d) => (
              <button key={d} type="button" aria-pressed={d === days}
                      onClick={() => setDays(d)}>Last {d} days</button>
            ))}
          </div>
        </div>
        {margins.rows.length === 0 ? (
          <div className="panel-empty">No runs with a recorded margin in the last {margins.days} days.</div>
        ) : (
          <div className="table-scroll" style={{ opacity: stale ? 0.55 : 1 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Flow</th>
                  <th>Tier</th>
                  <th className="num"><span>Runs <Hint text="Every run, delivered or failed. Under it, how many failed." /></span></th>
                  <th className="num">Credits</th>
                  <th className="num">Revenue</th>
                  <th className="num"><span>Cost <Hint text="What the runs cost. Under it, the part failed runs cost: money spent with nothing charged." /></span></th>
                  <th className="num"><span>Avg margin <Hint text={`The average margin of the delivered runs, each counted once. Under it, the margin of the whole row with its failures: (revenue − cost) ÷ revenue. The quote aims at ${pct(margins.target_margin * 100)} at the floor.`} /></span></th>
                  <th className="num"><span>Worst run <Hint text="The run that lost the most (or earned the least). Click to open it in Generations." /></span></th>
                  <th className="num"><span>Estimate accuracy <Hint text="Actual cost ÷ the size quote's estimate, over delivered runs that had a quote: the average, and the 90th percentile under it. 1.00× is exact; over 1 the runs cost more than quoted. The run's budget is 1.5× the estimate." /></span></th>
                </tr>
              </thead>
              <tbody>
                {margins.rows.map((r) => (
                  <tr key={`${r.flow}:${r.tier}`}>
                    <td className="cell-strong whitespace-nowrap">{flowLabel(r.flow)}</td>
                    <td className="whitespace-nowrap">{r.tier_label ?? '—'}</td>
                    <td className="num">{num(r.runs)}{r.failed > 0 && <div className="sub">{num(r.failed)} failed</div>}</td>
                    <td className="num">{num(r.credits_charged)}</td>
                    <td className="num">{eur(r.revenue_eur)}</td>
                    <td className="num">{eur(r.cost_eur)}{r.failed_cost_eur > 0 && <div className="sub">{eur(r.failed_cost_eur)} on failures</div>}</td>
                    <td className="num" style={r.margin_eur < 0 ? RED : undefined}>
                      {marginPct(r.avg_margin_pct)}
                      <div className="sub" style={r.margin_eur < 0 ? RED : undefined}>{eur(r.margin_eur)} · {marginPct(r.net_margin_pct)} in all</div>
                    </td>
                    <td className="num" style={(r.worst_margin_eur ?? 0) < 0 ? RED : undefined}>
                      {r.worst_id === null ? '—' : (
                        <button type="button" className="cell-link" onClick={() => onOpenGeneration(r.worst_id!)}
                                style={(r.worst_margin_eur ?? 0) < 0 ? RED : undefined}>
                          {eur(r.worst_margin_eur)}{r.worst_margin_pct !== null && ` · ${marginPct(r.worst_margin_pct)}`}
                        </button>
                      )}
                      {r.worst_id !== null && <div className="sub mono-id">#{r.worst_id}</div>}
                    </td>
                    <td className="num">
                      {accuracyText(r.accuracy_avg)}
                      {r.quoted_runs > 0 && <div className="sub">p90 {accuracyText(r.accuracy_p90)} · {num(r.quoted_runs)} quoted</div>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel" aria-labelledby="costs-ratio-title">
        <div className="panel-head">
          <h2 id="costs-ratio-title" className="panel-title">
            Output ratio calibration
            <Hint text="A quote estimates output tokens as input tokens × the flow's OUTPUT_RATIO. Suggested = the median of real output ÷ input over the flow's newest delivered runs. Nothing here is applied: change OUTPUT_RATIO in backend/pricing.py when you agree with it." />
          </h2>
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Flow</th>
                <th className="num">Configured</th>
                <th className="num">Suggested</th>
                <th className="num"><span>Runs <Hint text="Delivered runs with a quote that the suggestion is the median of — the newest ones, up to the limit." /></span></th>
              </tr>
            </thead>
            <tbody>
              {data.output_ratios.map((r) => (
                <tr key={r.flow}>
                  <td className="cell-strong">{flowLabel(r.flow)}</td>
                  <td className="num">{r.configured.toFixed(2)}</td>
                  <td className="num">{ratioSuggestion(r)}</td>
                  <td className="num">{num(r.runs)} <span className="sub">of the last {r.last_runs}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="panel-note" style={{ padding: '12px 20px 16px' }}>
          A build sent with screenshots keeps its own estimate (the size of what the words ask for), so it has no ratio.
        </p>
      </section>
    </div>
  );
}
