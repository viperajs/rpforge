import { Fragment, useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import Icon from '../Icon';
import Spinner from '../Spinner';
import Hint from './Hint';
import { BarList, ChartCard, DayTable, Legend, LineChart, StackedColumns } from './charts';
import type { Series } from './charts';
import { adminFetch, TIER_COLORS, TIER_ORDER } from '../../lib/admin';
import type { DownRate, FirstBuildsAdmin, MetaTrackingAdmin, Overview as OverviewData, OverviewPeriod, Prices2027Admin, TierCostRow } from '../../lib/admin';
import { eur, num, pct, planRatesText, priceScheduleLine, priceScheduleNotes, share, tableDate, tierSubParts } from '../../lib/adminFormat';
import type { PriceSchedule } from '../../lib/adminFormat';

type PeriodKey = OverviewPeriod['key'];
const PERIODS: { key: PeriodKey; label: string }[] = [
  { key: 'today', label: 'Today' },
  { key: '7d', label: '7 days' },
  { key: '30d', label: '30 days' },
];
const RANGES = [7, 30, 90];

/** Axis ticks: whole euros once the scale passes €5, cents below it. */
const axisEur = (max: number) => (n: number) => `€${n.toFixed(max >= 5 ? 0 : max >= 1 ? 1 : 2)}`;
const count = (n: number) => num(Math.round(n));

/** Admin → Overview: the cards, the trend charts and the per-tier cost table.
 * Everything below the "Trends" control follows its day range. */
export default function Overview({ onOpenGeneration }: { onOpenGeneration: (id: number) => void }) {
  const [period, setPeriod] = useState<PeriodKey>('7d');
  const [days, setDays] = useState(30);
  const [data, setData] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    adminFetch<OverviewData>(`/admin/overview?days=${days}`)
      .then((d) => { if (!cancelled) { setData(d); setError(null); } })
      .catch((e) => { if (!cancelled) setError(e?.message || 'Could not load the overview.'); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [days]);

  if (!data) {
    return error
      ? <div className="notice notice-error mt-6"><Icon name="warning" /> {error}</div>
      : <div className="flex justify-center py-20"><Spinner size={32} /></div>;
  }

  const p = data.periods.find((x) => x.key === period) ?? data.periods[0];
  return (
    <div className="mt-6 space-y-10">
      <section aria-labelledby="glance-title">
        <div className="section-head">
          <h2 id="glance-title" className="section-title">
            At a glance
            <Hint text="Today starts at midnight UTC. 7 and 30 days count back from now. Amounts are in euros." />
          </h2>
          <div className="mini-seg" role="group" aria-label="Period shown on the cards">
            {PERIODS.map((x) => (
              <button key={x.key} type="button" aria-pressed={period === x.key} onClick={() => setPeriod(x.key)}>{x.label}</button>
            ))}
          </div>
        </div>
        <Cards p={p} fx={data.usd_to_eur} />
        {data.price_schedule && <PriceTables s={data.price_schedule} />}
        <BlackFriday bf={data.black_friday} />
        {data.christmas && <ChristmasPromo xmas={data.christmas} />}
        {data.prices_2027 && <Prices2027 p={data.prices_2027} />}
        {data.first_builds && <FirstBuilds f={data.first_builds} />}
        {data.meta_tracking && <MetaTracking m={data.meta_tracking} />}
      </section>

      <section aria-labelledby="trends-title" style={{ opacity: loading ? 0.55 : 1, transition: 'opacity 0.2s' }}>
        <div className="section-head">
          <h2 id="trends-title" className="section-title">
            Trends
            <Hint text="Charts and the cost table below cover the last N days (UTC calendar days, today included)." />
          </h2>
          <div className="mini-seg" role="group" aria-label="Days shown in the charts and the cost table">
            {RANGES.map((n) => (
              <button key={n} type="button" aria-pressed={days === n} onClick={() => setDays(n)}>{n} days</button>
            ))}
          </div>
        </div>
        {error && <div className="notice notice-error mb-3"><Icon name="warning" /> {error}</div>}
        <Charts data={data} />
        <TierCosts data={data} onOpenGeneration={onOpenGeneration} />
      </section>
    </div>
  );
}

function Kpi({ label, hint, value, sub }: { label: string; hint: string; value: string; sub: ReactNode }) {
  return (
    <div className="kpi">
      <div className="kpi-label">{label} <Hint text={hint} /></div>
      <div className="kpi-value">{value}</div>
      <div className="kpi-sub">{sub}</div>
    </div>
  );
}

const BF_STATUS: Record<OverviewData['black_friday']['status'], { label: string; pill: string }> = {
  off: { label: 'Off', pill: '' },
  scheduled: { label: 'Scheduled', pill: 'is-warn' },
  live: { label: 'Live', pill: 'is-ok' },
  ended: { label: 'Ended', pill: '' },
};

const sofia = (iso: string) => new Date(iso).toLocaleString('en-GB', {
  day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Sofia',
});

/** The Black Friday promo: bonus credits on the packs, same prices. Status
 * on the server's clock; counts over all time, paid checkouts only. */
function BlackFriday({ bf }: { bf: OverviewData['black_friday'] }) {
  const status = BF_STATUS[bf.status];
  const bonus = Object.entries(bf.bonus).map(([pack, n]) => `${pack} +${n}`).join(', ');
  return (
    <div className="panel mt-3" aria-labelledby="bf-title">
      <div className="panel-head">
        <h3 id="bf-title" className="panel-title">
          Black Friday
          <Hint text={`Bonus credits on the one-time packs at the same prices (${bonus}). Off until BLACK_FRIDAY_ENABLED is set on the server; then scheduled before the window, live in it, ended after. Purchases and bonus credits count every paid checkout made under the promo, all time — a checkout opened in the window and paid after it counts too.`} />
        </h3>
        <span className={`status-pill ${status.pill}`}>{status.label}</span>
      </div>
      <div className="grid gap-3 grid-cols-1 xs:grid-cols-2 lg:grid-cols-4 p-4">
        <Kpi label="Window" value={`${sofia(bf.starts_at)} – ${sofia(bf.ends_at)}`}
             hint="The promo's window in Bulgarian time (Europe/Sofia), as the server has it. The end is the first moment without the bonus."
             sub={bf.enabled ? 'Flag on' : 'Flag off (BLACK_FRIDAY_ENABLED)'} />
        <Kpi label="Black Friday purchases" value={num(bf.purchases)}
             hint="Paid pack checkouts made while the promo was live, all time. Pending or unpaid checkouts are not counted."
             sub="Paid packs with a bonus" />
        <Kpi label="Bonus credits granted" value={num(bf.bonus_credits)}
             hint="Black Friday bonus credits granted on those purchases, all time. The new-buyer bonus is not in this number."
             sub={bonus} />
        <Kpi label="Black Friday plans" value={num(bf.subscriptions)}
             hint={`Monthly plans started while the promo was live and paid at least once, all time. Each carries unused credits over at ${bf.rollover_pct}% instead of ${bf.usual_rollover_pct}% for its first renewals; cancelling ends that.`}
             sub={`${bf.rollover_pct}% rollover, first ${bf.rollover_months_total} renewals`} />
      </div>
    </div>
  );
}

/** The Christmas promo: bonus credits on the packs, same prices, all of
 * December. Like Black Friday's block, without plans (it has no plan perk). */
function ChristmasPromo({ xmas }: { xmas: NonNullable<OverviewData['christmas']> }) {
  const status = BF_STATUS[xmas.status];
  const bonus = Object.entries(xmas.bonus).map(([pack, n]) => `${pack} +${n}`).join(', ');
  return (
    <div className="panel mt-3" aria-labelledby="xmas-title">
      <div className="panel-head">
        <h3 id="xmas-title" className="panel-title">
          Christmas
          <Hint text={`Bonus credits on the one-time packs at the same prices (${bonus}). Off until CHRISTMAS_ENABLED is set on the server; then scheduled before the window, live in it, ended after. Purchases and bonus credits count every paid checkout made under the promo, all time.`} />
        </h3>
        <span className={`status-pill ${status.pill}`}>{status.label}</span>
      </div>
      <div className="grid gap-3 grid-cols-1 xs:grid-cols-2 lg:grid-cols-3 p-4">
        <Kpi label="Window" value={`${sofia(xmas.starts_at)} – ${sofia(xmas.ends_at)}`}
             hint="The promo's window in Bulgarian time (Europe/Sofia), as the server has it. The end is the first moment without the bonus."
             sub={xmas.enabled ? 'Flag on' : 'Flag off (CHRISTMAS_ENABLED)'} />
        <Kpi label="Christmas purchases" value={num(xmas.purchases)}
             hint="Paid pack checkouts made while the promo was live, all time. Pending or unpaid checkouts are not counted."
             sub="Paid packs with a bonus" />
        <Kpi label="Bonus credits granted" value={num(xmas.bonus_credits)}
             hint="Christmas bonus credits granted on those purchases, all time. The new-buyer bonus is not in this number."
             sub={bonus} />
      </div>
    </div>
  );
}

/** Meta Pixel + Conversions API: whether it is on, the last server event
 * and its outcome, and the Purchase events sent in the last 7 days. */
function MetaTracking({ m }: { m: MetaTrackingAdmin }) {
  const missing = [!m.flag && 'META_TRACKING_ENABLED', !m.pixel_id_set && 'META_PIXEL_ID',
    !m.token_set && 'META_CAPI_TOKEN'].filter(Boolean).join(', ');
  const pill = m.server_events ? { label: m.test_mode ? 'On · test events' : 'On', pill: m.test_mode ? 'is-warn' : 'is-ok' }
    : m.enabled ? { label: 'Pixel only', pill: 'is-warn' } : { label: 'Off', pill: 'is-muted' };
  const last = m.last_event;
  const lastSub = !last ? 'No server event yet'
    : last.status === 'sent' ? `${last.event_name} · sent${last.test ? ' (test)' : ''}`
      : `${last.event_name} · failed${last.http_status ? ` (HTTP ${last.http_status})` : ''}${last.error ? `: ${last.error}` : ''}`;
  return (
    <div className="panel mt-3" aria-labelledby="meta-title">
      <div className="panel-head">
        <h3 id="meta-title" className="panel-title">
          Meta tracking
          <Hint text="Meta Pixel in the browser after the visitor accepts the cookie banner, and the Conversions API's Purchase from the Stripe webhook for buyers who accepted. The browser and server events share the Stripe Checkout Session id, so Meta counts each purchase once." />
        </h3>
        <span className={`status-pill ${pill.pill}`}>{pill.label}</span>
      </div>
      <div className="grid gap-3 grid-cols-1 xs:grid-cols-2 lg:grid-cols-3 p-4">
        <Kpi label="Enabled" value={m.server_events ? 'Yes' : m.enabled ? 'Pixel only' : 'No'}
             hint="On needs META_TRACKING_ENABLED=1 and META_PIXEL_ID on the server (and VITE_META_PIXEL_ID in the frontend build); server events also need META_CAPI_TOKEN. Test mode: META_TEST_EVENT_CODE is set."
             sub={missing ? `Missing: ${missing}` : `Graph API ${m.graph_version}${m.test_mode ? ' · test code set' : ''}`} />
        <Kpi label="Last server event" value={last ? sofia(last.at) : '—'}
             hint="The last Conversions API call, Bulgarian time, and what Meta answered. A failure never holds up the webhook or the credits."
             sub={lastSub} />
        <Kpi label="Purchases sent · 7 days" value={num(m.purchases_sent_7d)}
             hint="Purchase events Meta accepted in the last 7 days (test events included). Failed: Meta refused or did not answer after one retry. Waiting: consented checkouts whose payment has not arrived."
             sub={`${num(m.purchases_failed_7d)} failed · ${num(m.waiting)} waiting`} />
      </div>
    </div>
  );
}

const cents = (n: number) => `€${(n / 100).toFixed(2)}`;

const TABLE_STATE: Record<PriceSchedule['tables'][number]['state'], { label: string; pill: string }> = {
  past: { label: 'Past', pill: 'is-muted' },
  active: { label: 'Active', pill: 'is-ok' },
  scheduled: { label: 'Scheduled', pill: 'is-warn' },
};

/** The price tables: which one the server charges right now, when the next
 * one takes over by itself, and every table's prices to check before its
 * date. */
function PriceTables({ s }: { s: PriceSchedule }) {
  const packs = Object.keys(s.active.packs);
  const notes = priceScheduleNotes(s);
  return (
    <div className="panel mt-3" aria-labelledby="price-tables-title">
      <div className="panel-head">
        <h3 id="price-tables-title" className="panel-title">
          {priceScheduleLine(s)}
          <Hint text={`Pack and monthly-plan prices come from the price table whose start has passed on the server's clock (backend/pricing.py PRICE_TABLES, times in ${s.timezone}). The switch needs no deploy: the next request after the moment reads the next table — the pricing page, card checkout, the USDC amounts and the emails alike. Checkouts and crypto orders opened before it keep the price they were created with, and a running monthly plan keeps its price.`} />
        </h3>
      </div>
      {notes.length > 0 && (
        <div className="space-y-2 px-4 pt-4">
          {notes.map((note) => (
            <div key={note.text} className={`notice ${note.tone === 'warn' ? 'notice-warn' : 'notice-accent'}`}>
              {note.tone === 'warn' && <Icon name="warning" />} {note.text}
            </div>
          ))}
        </div>
      )}
      <div className="table-scroll">
        <table className="data-table">
          <thead>
            <tr>
              <th><span>Table</span></th>
              <th><span>From <Hint text={`The moment the table takes over, in ${s.timezone} time as pricing.py writes it.`} /></span></th>
              {packs.map((key) => (
                <th key={key} className="num"><span>{key}</span></th>
              ))}
              <th><span>Monthly plan, per credit <Hint text="The plan's rate by size: from that many credits a month, each credit costs this much." /></span></th>
              <th><span>State</span></th>
            </tr>
          </thead>
          <tbody>
            {s.tables.map((table) => (
              <tr key={table.id}>
                <td className="cell-strong">{table.id}</td>
                <td>{tableDate(table.valid_from_local)}</td>
                {packs.map((key) => (
                  <td key={key} className="num">
                    <div className="cell-strong">{cents(table.packs[key].regular_cents)}</div>
                    <div className="sub">sale {cents(table.packs[key].launch_cents)}</div>
                  </td>
                ))}
                <td>{planRatesText(table.subscription_rates)}</td>
                <td><span className={`status-pill ${TABLE_STATE[table.state].pill}`}>{TABLE_STATE[table.state].label}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** The 2027 prices: the switch's state on the server's clock, what the prices
 * are computed from, and the table to approve before PRICES_2027_ENABLED is
 * set — every price at the server's own VAT rate. */
function Prices2027({ p }: { p: Prices2027Admin }) {
  const status = BF_STATUS[p.status];
  const margin = (m: number | null) => (m === null ? '—' : pct(m * 100));
  const pro = p.pro_build;
  return (
    <div className="panel mt-3" aria-labelledby="p27-title">
      <div className="panel-head">
        <h3 id="p27-title" className="panel-title">
          2027 prices
          <Hint text="Pack and plan prices computed from the measured cost of a credit and a target margin per product (backend/pricing.py PRICES_2027). Off until PRICES_2027_ENABLED is set on the server and the cost basis is filled in; then scheduled before the start and live from it. A price is never set below today's. Credits already bought never change." />
        </h3>
        <span className={`status-pill ${status.pill}`}>{status.label}</span>
      </div>
      <div className="grid gap-3 grid-cols-1 xs:grid-cols-2 lg:grid-cols-4 p-4">
        <Kpi label="Starts" value={sofia(p.starts_at)}
             hint="When the server starts charging the 2027 prices, in Bulgarian time (Europe/Sofia). The Christmas bonus ends at the same moment."
             sub={p.enabled ? 'Flag on' : 'Flag off (PRICES_2027_ENABLED)'} />
        <Kpi label="Cost of a credit" value={p.ready ? `${eur(p.cost_p90_eur)} p90` : 'Not measured'}
             hint="What one charged credit costs in API spend, failed runs and free plans included: the figure nine charged runs in ten stay under (p90) and the average. Filled in pricing.py from docs/pricing/2027-cost-basis.md; without it the flag turns nothing on."
             sub={p.ready ? `${eur(p.cost_avg_eur)} average · VAT ${share(p.vat_rate)}` : `VAT ${share(p.vat_rate)}`} />
        <Kpi label="Plans on the 2026 rate" value={num(p.subscriptions_on_2026_rate)}
             hint="Live monthly plans started before the 2027 prices. They keep the 2026 rate, also for a size change, until the date below; after it tools/move_subscribers_2027.py moves them, once the notice email has gone out. Nothing changes a running plan's price by itself."
             sub={`Until ${sofia(p.grace_ends_at)}`} />
        <Kpi label={`RPForge 2.0 at ${pro ? pro.credits : 8} credits`}
             value={!pro ? '—' : pro.profitable_at_p90 ? 'Covers a p90 build' : `Needs ${pro.credits_to_break_even} credits`}
             hint="Whether the credits an RPForge 2.0 build costs still pay for it at the cheapest 2027 price per credit: against the build nine in ten stay under (p90) and the average one. 'Needs N credits' is what a build would have to cost to break even at p90."
             sub={!pro ? 'Not measured' : `Nets ${eur(pro.revenue_eur)} · p90 build ${eur(pro.cost_p90_eur)} · margin ${margin(pro.margin_p90)}`} />
      </div>
      {p.rows.length > 0 && (
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th><span>Product</span></th>
                <th className="num"><span>Today</span></th>
                <th className="num"><span>2027</span></th>
                <th className="num"><span>Net per credit <Hint text="What a credit brings in at the 2027 price after Stripe's 1.4% + €0.25 and VAT at the server's rate." /></span></th>
                <th className="num"><span>Margin at average</span></th>
                <th className="num"><span>Margin at p90 <Hint text={`1 − cost ÷ net per credit, at the p90 cost. Targets: Starter ${share(p.margins.starter)}, Builder ${share(p.margins.builder)}, monthly ${share(p.margins.subscription)}.`} /></span></th>
              </tr>
            </thead>
            <tbody>
              {p.rows.map((r) => (
                <tr key={r.label}>
                  <td>
                    <div className="cell-strong">{r.label}</div>
                    {!r.raised && <div className="sub">Kept: the formula gives {cents(r.formula_cents)}</div>}
                  </td>
                  <td className="num">{cents(r.old_cents)}</td>
                  <td className="num cell-strong">{cents(r.new_cents)}</td>
                  <td className="num">{eur(r.net_per_credit_eur)}</td>
                  <td className="num">{margin(r.margin_avg)}</td>
                  <td className="num">{margin(r.margin_p90)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

const FB_WINDOW: Record<FirstBuildsAdmin['windows'][number]['key'], string> = {
  last_30_days: 'Last 30 days',
  before: '30 days before',
  since: 'Since the change',
};

/** A Down rate with what it is made of: "25.0% · 1 of 4 rated, 9 builds". */
function DownCell({ r }: { r: DownRate }) {
  return (
    <td className="num">
      <div className="cell-strong">{r.down_rate === null ? '—' : pct(r.down_rate * 100)}</div>
      <div className="sub">{num(r.down)} of {num(r.rated)} rated · {num(r.builds)} build{r.builds === 1 ? '' : 's'}</div>
    </td>
  );
}

/** The guided first build: are first builds rated Down more often than the
 * rest, before and after the questions and the mandatory first plan — and
 * what became of the questions. */
function FirstBuilds({ f }: { f: FirstBuildsAdmin }) {
  const q = f.questions;
  const day = (iso: string) => new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
  return (
    <div className="panel mt-3" aria-labelledby="fb-title">
      <div className="panel-head">
        <h3 id="fb-title" className="panel-title">
          First builds
          <Hint text="A first build is a user's earliest delivered build. Down rate = builds rated Down ÷ builds rated at all; unrated builds don't count. Admin accounts are left out. Before and since are measured from the day this server first ran the guided first build (questions before a vague first plan, a plan before the first build)." />
        </h3>
        <span className="status-pill">{f.since ? `Live since ${day(f.since)}` : 'Not live yet'}</span>
      </div>
      <div className="table-scroll">
        <table className="data-table">
          <thead>
            <tr>
              <th><span>Window</span></th>
              <th className="num"><span>First builds, Down</span></th>
              <th className="num"><span>Other builds, Down</span></th>
            </tr>
          </thead>
          <tbody>
            {f.windows.map((w) => (
              <tr key={w.key}>
                <td>
                  <div className="cell-strong">{FB_WINDOW[w.key]}</div>
                  <div className="sub">{day(w.start)} – {day(w.end)}</div>
                </td>
                <DownCell r={w.first} />
                <DownCell r={w.other} />
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="kpi-sub px-4 py-3">
        Questions asked {num(q.asked)} · answered {num(q.answered)} · own words {num(q.composer)} · skipped {num(q.skipped)} · open {num(q.open)}
        {' '}· built {num(q.built)} · rated Down {num(q.down)} of {num(q.rated)}
        <Hint text="Since the change: how often the Plan step asked its questions before a first plan, how the user went on (the card's answers, their own words in the composer, Plan anyway, or not yet), and the first build delivered in that chat afterwards with its rating." />
      </p>
    </div>
  );
}

function Cards({ p, fx }: { p: OverviewPeriod; fx: number }) {
  const loss = p.profit_eur < 0;
  return (
    <div className="grid gap-3 grid-cols-1 xs:grid-cols-2 lg:grid-cols-3">
      <Kpi label="Revenue" value={eur(p.revenue_eur)}
           hint="What customers paid for credit packs, before Stripe's fee. Checkouts that were opened but never paid are not counted."
           sub={`${num(p.purchases)} purchase${p.purchases === 1 ? '' : 's'} · Stripe fees ${eur(p.stripe_fees_eur)}`} />
      <Kpi label="API cost" value={eur(p.api_cost_eur)}
           hint={`What Anthropic billed for every Claude call: paid builds, failed runs and free plans. Converted at $1 = €${fx} (USD_TO_EUR).`}
           sub="Paid, failed and free calls" />
      <Kpi label="Margin" value={pct(p.margin_pct)}
           hint="Profit as a share of revenue. Profit = revenue − Stripe fees (1.4% + €0.25 per purchase, estimated) − API cost."
           sub={p.margin_pct === null
             ? 'No revenue in this period'
             : loss
               ? <span className="status-pill is-bad"><Icon name="warning" /> Loss of {eur(-p.profit_eur)}</span>
               : `Profit ${eur(p.profit_eur)}`} />
      <Kpi label="New users" value={num(p.new_users)}
           hint="Accounts created in this period, verified or not. Admin accounts are left out."
           sub="Sign-ups" />
      <Kpi label="Paying users" value={num(p.paying_users)}
           hint="Different people who paid for at least one pack in this period. Someone who bought twice counts once."
           sub={`${num(p.purchases)} purchase${p.purchases === 1 ? '' : 's'}`} />
      <Kpi label="Credits sold / used" value={`${num(p.credits_sold)} / ${num(p.credits_used)}`}
           hint="Sold: pack credits customers paid for (launch bonus not included). Used: credits charged for generations, whether they came from a pack, the signup bonus or a tester trial."
           sub={`${num(p.generations)} paid generation${p.generations === 1 ? '' : 's'}`} />
    </div>
  );
}

function Charts({ data }: { data: OverviewData }) {
  const days = data.daily.map((d) => d.date);
  const money: Series[] = [
    { key: 'revenue', label: 'Revenue', color: 'var(--viz-revenue)', values: data.daily.map((d) => d.revenue_eur) },
    { key: 'cost', label: 'API cost', color: 'var(--viz-cost)', values: data.daily.map((d) => d.api_cost_eur) },
  ];
  const moneyMax = Math.max(0, ...money.flatMap((s) => s.values));
  const totalRevenue = money[0].values.reduce((a, b) => a + b, 0);
  const totalCost = money[1].values.reduce((a, b) => a + b, 0);
  const tierLabels: Record<string, string> = Object.fromEntries(data.tiers.map((t) => [t.tier, t.label]));
  // A retired tier is in the data only while the window has runs of it.
  const tiers: Series[] = TIER_ORDER.filter((t) => data.daily.some((d) => d.by_tier[t] !== undefined)).map((t) => ({
    key: t, label: tierLabels[t] ?? t, color: TIER_COLORS[t], values: data.daily.map((d) => d.by_tier[t] ?? 0),
  }));
  const outcomes: Series[] = [
    { key: 'first', label: 'First try', color: 'var(--viz-good)', icon: 'check', values: data.daily.map((d) => d.ok_first_try) },
    { key: 'retry', label: 'After retry', color: 'var(--viz-warning)', icon: 'history', values: data.daily.map((d) => d.ok_after_retry) },
    { key: 'failed', label: 'Failed', color: 'var(--viz-critical)', icon: 'close', values: data.daily.map((d) => d.failed) },
  ];
  const r = data.reliability;

  return (
    <div className="chart-grid">
      <div style={{ gridColumn: '1 / -1' }}>
        <ChartCard
          title="Revenue vs API cost"
          hint="Per UTC day. Revenue: packs paid that day. API cost: every Claude call made that day, failed runs and free plans included."
          note={<>Last {data.days} days: revenue {eur(totalRevenue)} · API cost {eur(totalCost)}</>}
          legend={<Legend shape="line" items={money.map((s) => ({ label: s.label, color: s.color }))} />}
          chart={<LineChart days={days} series={money} format={axisEur(moneyMax)} valueFormat={eur}
                            label={`Revenue and API cost per day, last ${data.days} days`} />}
          table={<DayTable days={days} columns={[
            { label: 'Revenue', values: money[0].values.map(eur) },
            { label: 'API cost', values: money[1].values.map(eur) },
            { label: 'Revenue − cost', values: money[0].values.map((v, i) => eur(v - money[1].values[i])) },
          ]} />}
        />
      </div>
      <ChartCard
        title="Generations per day, by tier"
        hint="Paid generations delivered each day — builds, updates, conversions and fixes — by model tier. Failed runs and free plans are not counted here."
        legend={<Legend items={tiers.map((s) => ({ label: s.label, color: s.color }))} />}
        chart={<StackedColumns days={days} series={tiers} format={count} label={`Generations per day by tier, last ${data.days} days`} />}
        table={<DayTable days={days} columns={[
          ...tiers.map((s) => ({ label: s.label, values: s.values.map(count) })),
          { label: 'Total', values: days.map((_, i) => count(tiers.reduce((a, s) => a + s.values[i], 0))) },
        ]} />}
      />
      <ChartCard
        title="Outcomes"
        hint="Every build, conversion and fix attempt. After retry: the first answer had errors and the one automatic correction fixed it. Failed runs were never charged."
        note={<>
          Failed {share(r.failure_rate)} ({num(r.failed)} of {num(r.attempts)}) · needed the retry {share(r.retry_rate)} ({num(r.retried)} of {num(r.delivered)} delivered)
        </>}
        legend={<Legend items={outcomes.map((s) => ({ label: s.label, color: s.color, icon: s.icon }))} />}
        chart={<StackedColumns days={days} series={outcomes} format={count} totalLabel="Attempts" label={`Outcomes per day, last ${data.days} days`} />}
        table={<DayTable days={days} columns={outcomes.map((s) => ({ label: s.label, values: s.values.map(count) }))} />}
      />
      <ChartCard
        title="Framework split"
        hint="Delivered generations by framework. A conversion counts for the framework it converted to."
        chart={data.frameworks.length
          ? <BarList rows={data.frameworks.map((f) => ({ label: f.framework, value: f.generations, note: share(f.share) }))} format={count} />
          : <div className="panel-empty">No delivered generations in this window.</div>}
        table={
          <table className="data-table">
            <thead><tr><th>Framework</th><th className="num">Generations</th><th className="num">Share</th></tr></thead>
            <tbody>
              {data.frameworks.map((f) => (
                <tr key={f.framework}><td>{f.framework}</td><td className="num">{num(f.generations)}</td><td className="num">{share(f.share)}</td></tr>
              ))}
            </tbody>
          </table>
        }
      />
      <ChartCard
        title="Where the API money goes"
        hint="The window's whole API cost, split: delivered runs per tier, failed runs (never charged) and free plans."
        note={<>Last {data.days} days: {eur(totalCost)}</>}
        chart={data.cost_split.length
          ? <BarList color="var(--viz-cost)" format={eur}
                     rows={data.cost_split.map((c) => ({ label: c.label, value: c.cost_eur, note: share(c.share) }))} />
          : <div className="panel-empty">No API calls in this window.</div>}
        table={
          <table className="data-table">
            <thead><tr><th>Source</th><th className="num">API cost</th><th className="num">Share</th></tr></thead>
            <tbody>
              {data.cost_split.map((c) => (
                <tr key={c.key}><td>{c.label}</td><td className="num">{eur(c.cost_eur)}</td><td className="num">{share(c.share)}</td></tr>
              ))}
            </tbody>
          </table>
        }
      />
    </div>
  );
}

function limitText(t: TierCostRow): string {
  if (t.limit_eur === null) return 'No limit';
  return `${eur(t.limit_eur)} ${t.limit_basis === 'per_credit' ? 'per credit' : 'per generation'}`;
}

function TierCosts({ data, onOpenGeneration }: { data: OverviewData; onOpenGeneration: (id: number) => void }) {
  const over = data.tiers.filter((t) => t.over_limit);
  const plans = data.plans;
  const head = (label: string, hint: string, numeric = true) => (
    <th className={numeric ? 'num' : undefined}><span>{label} <Hint text={hint} /></span></th>
  );
  return (
    <section className="panel mt-3" aria-labelledby="tier-cost-title">
      <div className="panel-head">
        <div>
          <h3 id="tier-cost-title" className="panel-title">
            Cost per generation, by tier
            <Hint text="Real Anthropic cost of each paid generation in the last N days, including the free plan calls made for it in the same chat. Failed runs are in the average because they cost money too." />
          </h3>
          <p className="panel-note">Last {data.days} days · $1 = €{data.usd_to_eur}</p>
        </div>
      </div>
      {over.length > 0 && (
        <div className="px-5 pt-4">
          <div className="notice notice-error" role="alert">
            <Icon name="warning" />
            <div className="space-y-1">
              {over.map((t) => (
                <p key={t.tier}>
                  <strong>{t.label}:</strong> the most expensive real generation cost {eur(t.worst_cost_eur)}
                  {t.limit_basis === 'per_credit' ? ` (${eur(t.worst_per_credit_eur)} per credit)` : ''} — over the {limitText(t)} limit.{' '}
                  {t.worst_generation_id !== null && (
                    <button type="button" className="link" onClick={() => onOpenGeneration(t.worst_generation_id as number)}>
                      Open #{t.worst_generation_id}
                    </button>
                  )}
                </p>
              ))}
            </div>
          </div>
        </div>
      )}
      <div className="table-scroll">
        <table className="data-table">
          <thead>
            <tr>
              {head('Tier', 'The model tier the user picked. Older models that used to run a tier are counted with it.', false)}
              {head('Paid', 'Generations delivered and charged on this tier in the window.')}
              {head('Failed', 'Attempts that failed and were not charged. Their API cost is still in the average.')}
              {head('Average', 'Everything this tier cost — paid runs, failed runs and the plan calls before them — divided by the paid generations.')}
              {head('Worst case', 'The most expensive single paid generation: its own cost plus the free plan calls that led to it.')}
              {head('Per credit', 'The worst case divided by the credits it was charged (a fix costs more credits for more code).')}
              {head('Limit', 'The worst case turns red past this. Standard and every fix: €0.30 per credit (what one credit nets at the cheapest pack). Pro builds: €0.60 and RPForge 2.0 builds: €2.40 per generation (their credits at that rate). The retired Advanced has none. Screenshot builds use their tier\'s limit.')}
              {head('Ceiling', "The most one generation can cost in output tokens: the tier's whole output budget (shared by the first try and the correction), plus one plan call. Input tokens come on top.")}
            </tr>
          </thead>
          <tbody>
            {data.tiers.map((t) => (
              <tr key={t.tier} className={t.over_limit ? 'is-alert' : undefined}>
                <td>
                  <div className="cell-strong">{t.label}</div>
                  {/* Each part stays whole; the line wraps between them (a no-break
                      space keeps the dot with the part before it). */}
                  <div className="sub mono-id">
                    {tierSubParts(t).map((part, i) => (
                      <Fragment key={i}>{i > 0 && '\u00a0· '}<span className="whitespace-nowrap">{part}</span></Fragment>
                    ))}
                  </div>
                </td>
                <td className="num">{num(t.generations)}</td>
                <td className="num">{num(t.failed)}</td>
                <td className="num">{eur(t.avg_cost_eur)}</td>
                <td className="num">
                  {t.worst_generation_id !== null
                    ? <button type="button" className="cell-link" onClick={() => onOpenGeneration(t.worst_generation_id as number)}
                              title={`Open generation #${t.worst_generation_id}`}>{eur(t.worst_cost_eur)}</button>
                    : '—'}
                  {t.over_limit && <div className="sub"><span className="status-pill is-bad"><Icon name="warning" /> Over limit</span></div>}
                </td>
                <td className="num">{eur(t.worst_per_credit_eur)}</td>
                <td className="num">{limitText(t)}</td>
                <td className="num">{eur(t.ceiling_eur)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="panel-foot" style={{ justifyContent: 'flex-start' }}>
        <p className="text-sm text-muted">
          <span className="cell-strong">Free plans:</span> {num(plans.calls)} call{plans.calls === 1 ? '' : 's'} cost {eur(plans.cost_eur)}
          {plans.calls > 0 && <> (avg {eur(plans.avg_cost_eur)})</>}. {num(plans.attributed)} are counted with the build they led to;{' '}
          {num(plans.unattributed)} never led to a build ({eur(plans.unattributed_cost_eur)}).{' '}
          <Hint text="A plan is charged to the next delivered build in the same chat. Plans after the last build of a chat stay overhead: they are in the API cost card but in no tier's average." />
        </p>
      </div>
    </section>
  );
}
