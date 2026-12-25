import type { ReactNode } from 'react';
import { useEffect, useMemo, useState } from 'react';
import Icon from './Icon';
import Spinner from './Spinner';
import Hint from './admin/Hint';
import { adminFetch } from '../lib/admin';
import { useToast } from '../lib/toast';
import { formatShortDate } from '../lib/format';
import type { Blocker, PurchaseStatus, RanOnServer, SurveyStatus } from '../lib/feedback';
import type { AdminRatings, AdminSurvey, AdminSurveyRow, SurveySendResult } from '../types';

const RATINGS_PAGE = 50;
// Mirrors backend feedback_store.SURVEY_SEND_MAX — the server enforces it either way.
const SURVEY_SEND_MAX = 50;

// by_tier keys → the names the product uses (backend model_tiers.TIERS labels).
const TIER_NAMES: Record<string, string> = { standard: 'Standard', plus: 'Pro', advanced: 'Advanced (retired)', pro: 'RPForge 2.0', other: 'Other' };
const TIER_ORDER = ['standard', 'plus', 'advanced', 'pro'];
const RAN_LABELS: Record<RanOnServer, string> = { yes: 'Yes', no: 'No', not_tried: 'Not tried yet' };
const PURCHASE_LABELS: Record<PurchaseStatus, string> = {
  bought: 'Bought a pack',
  plan_to: 'Not yet, plans to',
  no: "No, doesn't plan to",
};
const BLOCKER_LABELS: Record<Blocker, string> = {
  price: 'The price',
  script_quality: "Scripts don't work well enough",
  not_needed: "Doesn't need more scripts now",
  missing_feature: 'A feature they need is missing',
  other: 'Something else',
};
const STATUS_BADGE: Record<SurveyStatus, string> = {
  open: 'badge badge-blue',
  answered: 'badge badge-green',
  expired: 'badge badge-neutral',
};

const tierName = (tier: string | null) => (tier ? TIER_NAMES[tier] ?? tier : '—');
const tierRank = (tier: string) => (TIER_ORDER.includes(tier) ? TIER_ORDER.indexOf(tier) : tier === 'other' ? 99 : 50);
const pct = (n: number, of: number) => (of ? Math.round((n / of) * 100) : 0);

/** Admin → Feedback: script ratings (left under resources in the chat and the
 * Dashboard) and the one-time product survey — who can still be asked,
 * sending it, and the answers. Loads its own data whenever the tab opens. */
export default function AdminFeedback() {
  const { show } = useToast();
  const [ratings, setRatings] = useState<AdminRatings | null>(null);
  const [ratingsHasMore, setRatingsHasMore] = useState(false);
  const [ratingsMoreLoading, setRatingsMoreLoading] = useState(false);
  const [survey, setSurvey] = useState<AdminSurvey | null>(null);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<Set<number>>(() => new Set());
  const [sending, setSending] = useState(false);

  useEffect(() => { void load(); }, []);

  async function load() {
    setLoading(true);
    // Each half is optional — one failing must not hide the other.
    await Promise.all([
      adminFetch<AdminRatings>(`/admin/feedback?limit=${RATINGS_PAGE}&offset=0`)
        .then((r) => { setRatings(r); setRatingsHasMore(r.items.length === RATINGS_PAGE); })
        .catch(() => show('Failed to load script ratings', 'error')),
      adminFetch<AdminSurvey>('/admin/survey')
        .then((s) => {
          setSurvey(s);
          // Whoever has been sent the survey since can't stay selected; a
          // failed send keeps its user selected for another try.
          const still = new Set(s.eligible.map((u) => u.user_id));
          setSelected((sel) => new Set([...sel].filter((id) => still.has(id))));
        })
        .catch(() => show('Failed to load the product survey', 'error')),
    ]);
    setLoading(false);
  }

  async function loadMoreRatings() {
    if (!ratings) return;
    setRatingsMoreLoading(true);
    try {
      const r = await adminFetch<AdminRatings>(`/admin/feedback?limit=${RATINGS_PAGE}&offset=${ratings.items.length}`);
      setRatings((prev) => prev && {
        summary: r.summary,
        items: [...prev.items, ...r.items.filter((i) => !prev.items.some((x) => x.id === i.id))],
      });
      setRatingsHasMore(r.items.length === RATINGS_PAGE);
    } catch {
      show('Failed to load more ratings', 'error');
    } finally {
      setRatingsMoreLoading(false);
    }
  }

  function toggle(id: number) {
    setSelected((sel) => {
      const next = new Set(sel);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleAll() {
    const all = survey?.eligible ?? [];
    setSelected((sel) => (sel.size === all.length ? new Set() : new Set(all.map((u) => u.user_id))));
  }

  async function sendSurvey() {
    const ids = (survey?.eligible ?? []).filter((u) => selected.has(u.user_id)).map((u) => u.user_id);
    if (!ids.length || sending) return;
    if (!confirm(
      `Email the product survey to ${ids.length} user${ids.length === 1 ? '' : 's'}?\n\n`
      + 'Each user can only be asked once — anyone who gets it now can never be sent it again.',
    )) return;
    setSending(true);
    let sent = 0;
    let skipped = 0;
    let failed = 0;
    try {
      // The server takes at most SURVEY_SEND_MAX ids per call.
      for (let i = 0; i < ids.length; i += SURVEY_SEND_MAX) {
        const r = await adminFetch<SurveySendResult>('/admin/survey/send', {
          method: 'POST',
          body: JSON.stringify({ user_ids: ids.slice(i, i + SURVEY_SEND_MAX) }),
        });
        sent += r.sent.length;
        skipped += r.skipped.length;
        failed += r.failed.length;
      }
      show(`Sent ${sent} · skipped ${skipped} · failed ${failed}`, failed ? 'error' : sent ? 'success' : 'info');
    } catch (err: any) {
      show(`${err?.message || 'Sending failed'} — sent ${sent} · skipped ${skipped} · failed ${failed} before that`, 'error');
    } finally {
      setSending(false);
      await load();
    }
  }

  return (
    <div className="space-y-10">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-subtle">
          Script ratings from the chat and the account page, and the one-time product survey sent by email.
        </p>
        <button type="button" onClick={() => void load()} disabled={loading} className="btn-ghost btn-sm">
          <Icon name="history" /> {loading ? 'Loading…' : 'Reload'}
        </button>
      </div>

      {loading && !ratings && !survey && <div className="flex justify-center py-12"><Spinner size={28} /></div>}
      {!loading && !ratings && !survey && <div className="panel panel-empty">Couldn't load feedback — try Reload.</div>}

      {ratings && (
        <RatingsSection ratings={ratings} hasMore={ratingsHasMore} loadingMore={ratingsMoreLoading} onMore={loadMoreRatings} />
      )}

      {survey && (
        <SurveySection survey={survey} selected={selected} sending={sending}
                       onToggle={toggle} onToggleAll={toggleAll} onSend={sendSurvey} />
      )}
    </div>
  );
}

function Tile({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="kpi">
      <div className="kpi-label">{label}{hint && <Hint text={hint} />}</div>
      <div className="kpi-value">{value}</div>
    </div>
  );
}

function RatingsSection({ ratings, hasMore, loadingMore, onMore }: {
  ratings: AdminRatings;
  hasMore: boolean;
  loadingMore: boolean;
  onMore: () => void;
}) {
  const s = ratings.summary;
  const tiers = Object.entries(s.by_tier).sort(([a], [b]) => tierRank(a) - tierRank(b));
  return (
    <section className="space-y-3" aria-labelledby="ratings-title">
      <h2 id="ratings-title" className="section-title">Script ratings</h2>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Tile label="Ratings" value={s.total} />
        <Tile label="Thumbs up" value={<><Icon name="thumbUp" /> {s.up} <span className="text-base text-subtle">· {pct(s.up, s.total)}%</span></>} />
        <Tile label="Thumbs down" value={<><Icon name="thumbDown" /> {s.down}</>} />
        <Tile label="Ran on server" hint="How many said yes / no / not tried yet."
              value={<>{s.ran_yes}<span className="text-subtle"> / </span>{s.ran_no}<span className="text-subtle"> / </span>{s.ran_not_tried}</>} />
      </div>

      {tiers.length > 0 && (
        <div className="panel">
          <div className="panel-head">
            <div>
              <h3 className="panel-title">By tier</h3>
              <p className="panel-note">The tier of the model that built the resource. Other = a model that maps to no tier.</p>
            </div>
          </div>
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr><th>Tier</th><th className="num">Up</th><th className="num">Down</th><th className="num">Up rate</th></tr>
              </thead>
              <tbody>
                {tiers.map(([tier, c]) => (
                  <tr key={tier}>
                    <td className="cell-strong">{tierName(tier)}</td>
                    <td className="num">{c.up}</td>
                    <td className="num">{c.down}</td>
                    <td className="num">{pct(c.up, c.up + c.down)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="panel">
        <div className="panel-head">
          <div>
            <h3 className="panel-title">Latest ratings</h3>
            <p className="panel-note">Most recently changed first. Users can change their rating; only the latest one is kept.</p>
          </div>
        </div>
        {ratings.items.length === 0 ? (
          <div className="panel-empty">No ratings yet.</div>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr><th>Date</th><th>User</th><th>Resource</th><th>Tier</th><th>Rating</th><th>Ran</th><th>Comment</th></tr>
              </thead>
              <tbody>
                {ratings.items.map((r) => (
                  <tr key={r.id}>
                    <td className="whitespace-nowrap">{formatShortDate(r.updated_at)}</td>
                    <td>{r.user_email || `user:${r.user_id}`}</td>
                    <td>
                      <div className="cell-strong">{r.title || 'Untitled'}</div>
                      <div className="sub">{r.type ? `${r.type} · ` : ''}<span className="mono-id">#{r.generation_id}</span></div>
                    </td>
                    <td className="whitespace-nowrap" title={r.model || undefined}>{tierName(r.tier)}</td>
                    <td className="whitespace-nowrap">
                      {r.rating === 'up'
                        ? <span className="status-pill is-ok"><Icon name="thumbUp" /> Up</span>
                        : <span className="status-pill is-bad"><Icon name="thumbDown" /> Down</span>}
                    </td>
                    <td className="whitespace-nowrap">{r.ran_on_server ? RAN_LABELS[r.ran_on_server] ?? r.ran_on_server : '—'}</td>
                    <td>
                      {r.comment
                        ? <div className="min-w-[12rem] max-w-sm whitespace-pre-wrap [overflow-wrap:anywhere]">{r.comment}</div>
                        : <span className="text-subtle">—</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {hasMore && (
          <div className="panel-foot">
            <button type="button" onClick={onMore} disabled={loadingMore} className="btn-ghost">
              {loadingMore ? 'Loading…' : `Load ${RATINGS_PAGE} more`}
            </button>
          </div>
        )}
      </div>
    </section>
  );
}

/** Survey totals, counted here from the rows GET /admin/survey returns. */
function surveySummary(rows: AdminSurveyRow[]) {
  const answered = rows.filter((r) => r.status === 'answered');
  const scores = answered.flatMap((r) => (r.usefulness === null ? [] : [r.usefulness]));
  return {
    sent: rows.length,
    answered: answered.length,
    avgUsefulness: scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : null,
    purchase: (Object.keys(PURCHASE_LABELS) as PurchaseStatus[])
      .map((k): [string, number] => [PURCHASE_LABELS[k], answered.filter((r) => r.purchase_status === k).length]),
    blockers: (Object.keys(BLOCKER_LABELS) as Blocker[])
      .map((k): [string, number] => [BLOCKER_LABELS[k], answered.filter((r) => r.blocker === k).length]),
    // The blocker is optional, and never asked of buyers.
    blockerAnswers: answered.filter((r) => r.blocker !== null).length,
  };
}

function Breakdown({ title, hint, rows, total }: { title: string; hint: string; rows: [string, number][]; total: number }) {
  return (
    <div className="panel">
      <div className="panel-head">
        <div>
          <h3 className="panel-title">{title}</h3>
          <p className="panel-note">{hint}</p>
        </div>
      </div>
      {total === 0 ? (
        <div className="panel-empty">No answers yet.</div>
      ) : (
        <div className="bar-list">
          {rows.map(([label, n]) => (
            <div key={label} className="bar-list-row">
              <span>{label}</span>
              <span className="bar-list-track" aria-hidden="true">
                <span className="bar-list-fill" style={{ width: `${pct(n, total)}%` }} />
              </span>
              <span className="bar-list-value">{n}<span>{pct(n, total)}%</span></span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function SurveySection({ survey, selected, sending, onToggle, onToggleAll, onSend }: {
  survey: AdminSurvey;
  selected: Set<number>;
  sending: boolean;
  onToggle: (id: number) => void;
  onToggleAll: () => void;
  onSend: () => void;
}) {
  const sum = useMemo(() => surveySummary(survey.surveys), [survey.surveys]);
  const eligible = survey.eligible;
  const count = eligible.filter((u) => selected.has(u.user_id)).length;
  const allSelected = eligible.length > 0 && count === eligible.length;

  return (
    <section className="space-y-3" aria-labelledby="survey-title">
      <h2 id="survey-title" className="section-title">Product survey</h2>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Tile label="Sent" value={sum.sent} />
        <Tile label="Answered" value={<>{sum.answered} <span className="text-base text-subtle">· {pct(sum.answered, sum.sent)}%</span></>} />
        <Tile label="Average usefulness" hint="1 to 5, from the answered surveys."
              value={sum.avgUsefulness === null ? '—' : <>{sum.avgUsefulness.toFixed(1)}<span className="text-base text-subtle"> / 5</span></>} />
        <Tile label="Can be asked" value={eligible.length} hint="Verified, not an admin, account emails not turned off, at least one successful generation, never sent the survey." />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <Breakdown title="Bought credits?" hint={`Of ${sum.answered} answered`} rows={sum.purchase} total={sum.answered} />
        <Breakdown title="What holds them back" hint={`Of ${sum.blockerAnswers} who picked one — optional, and not asked of buyers`}
                   rows={sum.blockers} total={sum.blockerAnswers} />
      </div>

      <div className="panel">
        <div className="panel-head">
          <div className="min-w-0">
            <h3 className="panel-title">Who can be asked</h3>
            <p className="panel-note">Each user can be asked only once.</p>
          </div>
          <button type="button" onClick={onSend} disabled={sending || count === 0} className="btn-primary btn-sm">
            {sending ? 'Sending…' : `Send survey to ${count} selected`}
          </button>
        </div>
        {eligible.length === 0 ? (
          <div className="panel-empty">Nobody can be asked right now.</div>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 56 }}>
                    <label className="inline-flex items-center justify-center w-11 h-11 cursor-pointer">
                      <input type="checkbox" className="w-4 h-4 accent-pick" checked={allSelected}
                             ref={(el) => { if (el) el.indeterminate = count > 0 && !allSelected; }}
                             onChange={onToggleAll} aria-label="Select everyone" />
                    </label>
                  </th>
                  <th>User</th><th className="num">Generations</th><th>Last generation</th><th>Bought</th><th>Trial</th><th>Joined</th>
                </tr>
              </thead>
              <tbody>
                {eligible.map((u) => (
                  <tr key={u.user_id}>
                    <td>
                      <label className="inline-flex items-center justify-center w-11 h-11 cursor-pointer">
                        <input type="checkbox" className="w-4 h-4 accent-pick" checked={selected.has(u.user_id)}
                               onChange={() => onToggle(u.user_id)} aria-label={`Select ${u.email}`} />
                      </label>
                    </td>
                    <td><div className="cell-strong">{u.email}</div><div className="sub mono-id">user:{u.user_id}</div></td>
                    <td className="num">{u.generations}</td>
                    <td className="whitespace-nowrap">{formatShortDate(u.last_generation_at)}</td>
                    <td>{u.purchased ? <span className="badge badge-green">Bought</span> : <span className="text-subtle">No</span>}</td>
                    <td className="whitespace-nowrap">{u.trial_granted_at ? `Granted ${formatShortDate(u.trial_granted_at)}` : <span className="text-subtle">—</span>}</td>
                    <td className="whitespace-nowrap">{formatShortDate(u.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="panel">
        <div className="panel-head">
          <div>
            <h3 className="panel-title">Sent surveys</h3>
            <p className="panel-note">Newest first. A link stops working 30 days after it was sent.</p>
          </div>
        </div>
        {survey.surveys.length === 0 ? (
          <div className="panel-empty">No surveys sent yet.</div>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr><th>User</th><th>Sent</th><th>Status</th><th className="num">Useful</th><th>Bought credits?</th><th>Holding back</th><th>Improve</th></tr>
              </thead>
              <tbody>
                {survey.surveys.map((r) => (
                  <tr key={r.user_id}>
                    <td className="cell-strong">{r.email}</td>
                    <td className="whitespace-nowrap">{formatShortDate(r.sent_at)}</td>
                    <td className="whitespace-nowrap">
                      <span className={STATUS_BADGE[r.status] ?? 'badge'}>{r.status}</span>
                      {r.answered_at && <div className="sub">{formatShortDate(r.answered_at)}</div>}
                    </td>
                    <td className="num">{r.usefulness === null ? '—' : <>{r.usefulness}<span className="text-subtle"> / 5</span></>}</td>
                    <td>{r.purchase_status ? PURCHASE_LABELS[r.purchase_status] ?? r.purchase_status : '—'}</td>
                    <td>{r.blocker ? BLOCKER_LABELS[r.blocker] ?? r.blocker : '—'}</td>
                    <td>
                      {r.improve
                        ? <div className="min-w-[12rem] max-w-sm whitespace-pre-wrap [overflow-wrap:anywhere]">{r.improve}</div>
                        : <span className="text-subtle">—</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
