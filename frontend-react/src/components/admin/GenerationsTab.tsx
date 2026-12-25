import { Fragment, useEffect, useState } from 'react';
import Icon from '../Icon';
import Spinner from '../Spinner';
import Hint from './Hint';
import { useDebounced, usePagedList } from './usePagedList';
import { listQuery } from '../../lib/admin';
import type { AdminGenerationRow } from '../../lib/admin';
import {
  eur, failedRowTags, failureParts, flowLabel, GENERATION_KIND_FILTERS, marginCell, revenueNote, ROW_TAG_HINTS, runDetail,
} from '../../lib/adminFormat';
import { formatShortDate } from '../../lib/format';

const PAGE = 50;

export function Outcome({ status, retried }: { status: 'ok' | 'failed'; retried: boolean }) {
  if (status === 'failed') return <span className="status-pill is-bad"><Icon name="close" /> Failed</span>;
  if (retried) return <span className="status-pill is-warn"><Icon name="history" /> After retry</span>;
  return <span className="status-pill is-ok"><Icon name="check" /> First try</span>;
}

/** Why a failed generation delivered nothing, on a line of its own under its
 * row (the table has no room for it in a column): the category, then the
 * reason — its start when it is long, the whole of it on hover — how a
 * build too big for one generation was run (failedRowTags), and under it how
 * the run went (runDetail). */
function FailureReason({ failure, tags = [], detail }: { failure: string | null; tags?: string[];
  detail?: string | null }) {
  const parts = failureParts(failure);
  if (!parts) return null;
  const short = parts.reason.length > 300 ? `${parts.reason.slice(0, 299)}…` : parts.reason;
  return (
    <>
      <div className="sub" style={{ overflowWrap: 'anywhere' }} title={parts.reason}>
        <span className="cell-strong">Why it failed: {parts.label}</span>
        {tags.map((tag) => (
          <span key={tag} className="status-pill is-warn" style={{ marginLeft: 8 }}
                title={ROW_TAG_HINTS[tag]}>{tag}</span>
        ))} · {short}
      </div>
      {/* How the run went: the stage it ended in, each model call's stop
          reason, the output tokens and the calls made (runDetail). */}
      {detail && <div className="sub" style={{ overflowWrap: 'anywhere' }}>{detail}</div>}
    </>
  );
}

/** Admin → Generations: the newest first, searchable by email, account id
 * ("user:7") or generation id ("#123"). The search lives in the URL so a link
 * from the cost table opens straight on the generation. */
export default function GenerationsTab({ query, onQueryChange }: { query: string; onQueryChange: (q: string) => void }) {
  const [text, setText] = useState(query);
  const [type, setType] = useState('');
  const [status, setStatus] = useState('');
  const q = useDebounced(text.trim());

  // The URL echoes every search typed here back as `query`; only a change made
  // elsewhere (a link from the cost table) replaces what is being typed.
  useEffect(() => { if (query !== q) setText(query); }, [query]);
  useEffect(() => { if (q !== query) onQueryChange(q); }, [q]);

  const list = usePagedList<AdminGenerationRow>(
    (offset) => `/admin/generations${listQuery({ q, type, status, limit: PAGE, offset })}`,
    `${q}|${type}|${status}`,
  );

  return (
    <section className="panel mt-6" aria-labelledby="gens-title">
      <div className="panel-head">
        <div>
          <h2 id="gens-title" className="panel-title">
            Generations
            <Hint text="Builds, updates, conversions and fixes, newest first. Free chat plans only show with the Free plans filter." />
          </h2>
          <p className="panel-note">Search an email, user:ID for one account, or #ID for one generation.</p>
        </div>
        <div className="filter-row">
          <label className="search-field">
            <Icon name="search" />
            <input type="search" value={text} onChange={(e) => setText(e.target.value)} maxLength={200}
                   placeholder="Email, user:7 or #123" aria-label="Search generations" />
          </label>
          <select className="input-dark" value={type} onChange={(e) => setType(e.target.value)} aria-label="Kind">
            {GENERATION_KIND_FILTERS.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
          </select>
          <select className="input-dark" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Outcome">
            <option value="">Any outcome</option>
            <option value="ok">Delivered</option>
            <option value="failed">Failed</option>
          </select>
        </div>
      </div>

      {list.error && <div className="px-5 pt-4"><div className="notice notice-error"><Icon name="warning" /> {list.error}</div></div>}
      {list.loading && list.items.length === 0 && <div className="flex justify-center py-12"><Spinner size={28} /></div>}
      {!list.loading && list.items.length === 0 && !list.error && <div className="panel-empty">No generations match.</div>}

      {list.items.length > 0 && (
        <div className="table-scroll" style={{ opacity: list.loading ? 0.55 : 1 }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>When</th>
                <th>User</th>
                <th>What</th>
                <th><span>Flow <Hint text="Which tool ran: Generate (a build or an update), Screenshot (a build sent screenshots), Convert, Fix, Design mode, Handling or Plan." /></span></th>
                {/* The framework sits under the tier: ten columns pushed Margin off the page. */}
                <th>Tier</th>
                <th><span>Outcome <Hint text="First try: delivered as written. After retry: the one automatic correction fixed it. Failed: nothing delivered, nothing charged — why is on the line under the row (rows from before 28 Oct 2026 have none)." /></span></th>
                <th className="num"><span>Credits <Hint text="Credits charged. Failed runs and free plans are 0." /></span></th>
                <th className="num"><span>Cost <Hint text="What Anthropic billed for this generation's calls, in euros. Under it, what the size quote estimated before the run (Convert, Fix and builds sent with screenshots)." /></span></th>
                <th className="num"><span>Margin <Hint text="Credits charged × what a credit of the buyer's own pack or plan nets (the €0.30 floor when no payment is known for them), minus the cost. Red when the run lost money; a failed run brings in nothing, so its cost is the loss. Rows from before 7 Dec 2026 have none." /></span></th>
              </tr>
            </thead>
            <tbody>
              {list.items.map((g) => (
                <Fragment key={g.id}>
                <tr className={g.failure ? 'has-note' : undefined}>
                  <td className="whitespace-nowrap">{formatShortDate(g.created_at)}</td>
                  <td>
                    <button type="button" className="cell-link" onClick={() => setText(`user:${g.user_id}`)}
                            title="Show only this account's generations">{g.user_email}</button>
                    <div className="sub mono-id">user:{g.user_id}</div>
                  </td>
                  <td style={{ minWidth: 180 }}>
                    <div className="cell-strong">{g.title}</div>
                    <div className="sub">{g.kind} · <span className="mono-id">#{g.id}</span></div>
                  </td>
                  <td className="whitespace-nowrap">{flowLabel(g.flow)}</td>
                  <td className="whitespace-nowrap">
                    {g.tier_label ?? '—'}
                    {g.framework && <div className="sub">{g.framework}</div>}
                  </td>
                  <td><Outcome status={g.status} retried={g.retried} /></td>
                  <td className="num">{g.credits_charged}</td>
                  <td className="num">
                    {eur(g.api_cost_eur)}
                    {g.est_cost_eur != null && <div className="sub">est. {eur(g.est_cost_eur)}</div>}
                  </td>
                  <td className="num" title={revenueNote(g)} style={marginCell(g).negative ? { color: 'var(--bad)' } : undefined}>
                    {marginCell(g).negative ? <strong>{marginCell(g).text}</strong> : marginCell(g).text}
                  </td>
                </tr>
                {g.failure && (
                  <tr className="row-note">
                    <td />
                    <td colSpan={8}><FailureReason failure={g.failure} tags={failedRowTags(g)} detail={runDetail(g)} /></td>
                  </tr>
                )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {list.hasMore && (
        <div className="panel-foot">
          <button type="button" className="btn-ghost" onClick={() => void list.loadMore()} disabled={list.loading}>
            {list.loading ? 'Loading…' : `Load ${PAGE} more`}
          </button>
        </div>
      )}
    </section>
  );
}
