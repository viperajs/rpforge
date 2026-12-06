import { useEffect, useState } from 'react';
import Icon from '../Icon';
import Spinner from '../Spinner';
import Hint from './Hint';
import { adminFetch } from '../../lib/admin';
import { eur, num, share, v2MarginTone, v2StatusText, type V2AdminAction, type V2AdminStatus } from '../../lib/adminFormat';

interface OnSale { key: string; label: string; amount_cents: number; credits: number; rollover_cap?: number }

interface CreditsAnswer {
  status: V2AdminStatus;
  on_sale: { packs: OnSale[]; plans: OnSale[]; floor_per_credit_eur: number };
  days: number;
  unit: number;
  credit_value_eur: number;
  target_margin: number;
  price_per_credit_eur: number | null;
  price_per_credit_basis: string;
  actions: V2AdminAction[];
}

const TONE = { good: 'is-ok', warn: 'is-warn', bad: 'is-bad', none: '' } as const;

/** Admin → Credits: credits v2 (backend credits_v2.py). Where the switch
 * stands, what is on sale under it, and per action the credits its delivered
 * runs were charged against what its runs really cost — failed runs included —
 * with the margin that leaves. Before the switch the credits are the old
 * ones, so the margin at the credit's nominal value says nothing yet; the
 * realised column (what a credit actually sold for) does. */
export default function CreditsTab() {
  const [days, setDays] = useState(30);
  const [data, setData] = useState<CreditsAnswer | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    setError('');
    adminFetch<CreditsAnswer>(`/admin/credits-v2?days=${days}`).then(setData)
      .catch((e) => setError(e?.message || 'Could not load the credits report.'));
  }, [days]);

  if (error) return <div className="notice notice-error mt-6"><Icon name="warning" /> {error}</div>;
  if (!data) return <div className="flex justify-center py-12"><Spinner size={28} /></div>;

  const s = data.status;
  const state = v2StatusText(s);
  const tiles: [string, string, string][] = [
    ['Switch', state.label, state.hint],
    ['1 credit', eur(data.credit_value_eur), 'CREDIT_VALUE_EUR: what one credit is worth at its nominal value. An action costs ceil(cost_p90 / this / (1 − TARGET_MARGIN)) credits.'],
    ['Target margin', share(data.target_margin), 'TARGET_MARGIN: the share of a credit\'s value that is not API cost, at the p90 cost of each action.'],
    ['Realised per credit', data.price_per_credit_eur === null ? '—' : eur(data.price_per_credit_eur),
      `What a credit actually sold for (${data.price_per_credit_basis}). Bonuses and the conversion dilute it.`],
    ['Cost basis', s.basis_measured ? 'Measured' : 'Provisional', s.basis_measured
      ? `The p90 costs come from production (${s.basis_source}).`
      : `The p90 costs are modelled, not measured (${s.basis_source}). The server refuses to switch on them: run backend/tools/credits_v2_basis.py --write on production first.`],
    ['Old → new', s.factor ? `1 → ${s.factor}` : '—', s.migrated_at
      ? `The balances were converted on ${s.migrated_at.slice(0, 16).replace('T', ' ')} UTC.`
      : 'The balance conversion has not been made. It runs once, at the first request after the start.'],
  ];

  return (
    <div className="mt-6 space-y-6">
      {s.enabled && !s.ready && (
        <div className="notice notice-warn" role="status">
          <Icon name="warning" /> <span>The switch is on but the server will not make it: {s.not_ready_reason}.</span>
        </div>
      )}
      <div className="grid gap-3 grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {tiles.map(([label, value, hint]) => (
          <div key={label} className="kpi">
            <div className="kpi-label">{label} <Hint text={hint} /></div>
            <div className="kpi-value">{value}</div>
          </div>
        ))}
      </div>

      <section className="panel" aria-labelledby="credits-actions-title">
        <div className="panel-head">
          <div>
            <h2 id="credits-actions-title" className="panel-title">
              Credits charged vs real cost, per action
              <Hint text="Delivered runs' credits against the Anthropic spend of every run of that action, failed ones included. Margin = 1 − cost / (credits × the credit's value)." />
            </h2>
            <p className="panel-note">
              Last {data.days} days · credits in {data.unit === 2 ? 'the new unit' : 'the old unit (before the switch)'}.
              {data.unit !== 2 && ' Until the switch the nominal margin compares old credits with the new credit value; read the realised one.'}
            </p>
          </div>
          <div className="mini-seg" role="group" aria-label="Period">
            {[7, 30, 90].map((d) => (
              <button type="button" key={d} aria-pressed={days === d} onClick={() => setDays(d)}>{d}d</button>
            ))}
          </div>
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Action</th>
                <th className="num"><span>Runs <Hint text="Delivered / failed. A failed run is charged nothing and still costs API money." /></span></th>
                <th className="num"><span>Credits charged <Hint text="What the delivered runs were charged, in today's credits. For a metered action: charged of quoted." /></span></th>
                <th className="num"><span>Real cost <Hint text="Anthropic spend of every run, failed included, in EUR." /></span></th>
                <th className="num"><span>Avg · p90 <Hint text="Cost per delivered run with the failed runs' cost spread over them: the average and the 90th percentile." /></span></th>
                <th className="num"><span>Margin <Hint text="At the credit's nominal value (CREDIT_VALUE_EUR)." /></span></th>
                <th className="num"><span>Realised <Hint text="At what a credit actually sold for." /></span></th>
                <th className="num"><span>Price now <Hint text="Credits the action costs under credits v2, from the basis' p90 cost. A metered action's is its smallest quote." /></span></th>
              </tr>
            </thead>
            <tbody>
              {data.actions.map((a) => (
                <tr key={a.key}>
                  <td>
                    <div className="cell-strong">{a.label}</div>
                    <div className="sub mono-id">{a.key}{a.metered ? ' · metered' : ''}{a.basis_source ? ` · basis: ${a.basis_source}` : ''}</div>
                  </td>
                  <td className="num">{num(a.delivered)} / {num(a.failed)}</td>
                  <td className="num">
                    {num(a.credits_charged)}
                    {a.credits_quoted ? <div className="sub">of {num(a.credits_quoted)} quoted</div> : null}
                  </td>
                  <td className="num">
                    {eur(a.cost_eur)}
                    {a.failed_cost_eur > 0 && <div className="sub">{eur(a.failed_cost_eur)} failed</div>}
                  </td>
                  <td className="num">{a.avg_cost_eur === null ? '—' : `${eur(a.avg_cost_eur)} · ${eur(a.p90_cost_eur)}`}</td>
                  <td className="num"><span className={`status-pill ${TONE[v2MarginTone(a.margin, data.target_margin)]}`}>{share(a.margin)}</span></td>
                  <td className="num"><span className={`status-pill ${TONE[v2MarginTone(a.realised_margin, data.target_margin)]}`}>{share(a.realised_margin)}</span></td>
                  <td className="num">
                    {a.credits_now === null ? '—' : num(a.credits_now)}
                    {a.basis_p90_eur !== null && <div className="sub">p90 {eur(a.basis_p90_eur)}</div>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" aria-labelledby="credits-sale-title">
        <div className="panel-head">
          <div>
            <h2 id="credits-sale-title" className="panel-title">
              On sale under credits v2
              <Hint text="Credits are computed from the price, Stripe's fee (1.4% + €0.25), VAT_RATE and each item's margin. No item may net less per credit than a credit pays for in API cost." />
            </h2>
            <p className="panel-note">
              The cheapest credit on sale nets {eur(data.on_sale.floor_per_credit_eur)} after Stripe's fee and VAT; a credit
              pays for {eur(data.credit_value_eur * (1 - data.target_margin))} of API cost.
            </p>
          </div>
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr><th>Item</th><th className="num">Price</th><th className="num">Credits</th><th className="num">Per credit</th><th className="num">Rollover cap</th></tr>
            </thead>
            <tbody>
              {[...data.on_sale.plans, ...data.on_sale.packs].map((p) => (
                <tr key={p.key}>
                  <td className="cell-strong">{p.label}{p.rollover_cap === undefined ? ' (one-time)' : ' (monthly)'}</td>
                  <td className="num">{eur(p.amount_cents / 100)}</td>
                  <td className="num">{num(p.credits)}</td>
                  <td className="num">{eur(p.amount_cents / 100 / p.credits)}</td>
                  <td className="num">{p.rollover_cap === undefined ? '—' : num(p.rollover_cap)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
