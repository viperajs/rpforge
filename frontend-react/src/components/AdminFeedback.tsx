import type { ReactNode } from 'react';
import { useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import Icon from './Icon';
import Spinner from './Spinner';
import { apiFetch } from '../lib/api';
import { useToast } from '../lib/toast';
import { formatShortDate } from '../lib/format';
import type { Blocker, PurchaseStatus, RanOnServer, SurveyStatus } from '../lib/feedback';
import type { AdminRatings, AdminSurvey, AdminSurveyRow, SurveySendResult } from '../types';

const RATINGS_PAGE = 50;
// Mirrors backend feedback_store.SURVEY_SEND_MAX — the server enforces it either way.
const SURVEY_SEND_MAX = 50;

// by_tier keys → the names the product uses (backend model_tiers.TIERS labels).
const TIER_NAMES: Record<string, string> = { standard: 'Standard', advanced: 'Advanced', pro: 'RPForge 2.0', other: 'Other' };
const TIER_ORDER = ['standard', 'advanced', 'pro'];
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
  expired: 'badge text-gray-400 border border-white/10',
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
      apiFetch<AdminRatings>(`/admin/feedback?limit=${RATINGS_PAGE}&offset=0`)
        .then((r) => { setRatings(r); setRatingsHasMore(r.items.length === RATINGS_PAGE); })
        .catch(() => show('Failed to load script ratings', 'error')),
      apiFetch<AdminSurvey>('/admin/survey')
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
      const r = await apiFetch<AdminRatings>(`/admin/feedback?limit=${RATINGS_PAGE}&offset=${ratings.items.length}`);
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
        const r = await apiFetch<SurveySendResult>('/admin/survey/send', {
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
    <div>
      <div className="flex items-center justify-between flex-wrap gap-3 mb-6">
        <p className="text-gray-500 text-sm">
          Script ratings from the chat and the Dashboard, and the one-time product survey sent by email.
        </p>
        <button onClick={() => void load()} disabled={loading} className="btn-ghost text-sm">
          {loading ? '↻ Loading…' : '↻ Reload'}
        </button>
      </div>

      {loading && !ratings && !survey && (
        <div className="bg-[#0d0d13] border border-white/[0.07] rounded-xl px-5 py-10 text-center">
          <div className="flex justify-center mb-3"><Spinner size={28} /></div>
          <p className="text-gray-600 text-sm">Loading feedback…</p>
        </div>
      )}

      {!loading && !ratings && !survey && (
        <div className="bg-[#0d0d13] border border-white/[0.07] rounded-xl px-5 py-10 text-center text-gray-500 text-sm">
          Couldn't load feedback — try Reload.
        </div>
      )}

      {ratings && (
        <RatingsSection
          ratings={ratings}
          hasMore={ratingsHasMore}
          loadingMore={ratingsMoreLoading}
          onMore={loadMoreRatings}
        />
      )}

      {survey && (
        <SurveySection
          survey={survey}
          selected={selected}
          sending={sending}
          onToggle={toggle}
          onToggleAll={toggleAll}
          onSend={sendSurvey}
        />
      )}
    </div>
  );
}

// Same look as the Admin page's StatTile.
function Tile({ label, value, color, hint }: { label: string; value: ReactNode; color: string; hint?: string }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      className="bg-[#0d0d13] border border-white/[0.07] rounded-xl p-5"
    >
      <div className="text-gray-500 text-xs font-semibold uppercase tracking-wider mb-1">{label}</div>
      <div className={`text-3xl font-black ${color}`}>{value}</div>
      {hint && <div className="text-gray-600 text-xs mt-1">{hint}</div>}
    </motion.div>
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
    <section className="mb-10">
      <h2 className="font-bold text-white mb-4">Script ratings</h2>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-4">
        <Tile label="Ratings" value={s.total} color="text-white" />
        <Tile
          label="Thumbs up"
          value={<><Icon name="thumbUp" /> {s.up}<span className="text-base text-gray-500"> · {pct(s.up, s.total)}%</span></>}
          color="text-emerald-400"
        />
        <Tile label="Thumbs down" value={<><Icon name="thumbDown" /> {s.down}</>} color="text-red-400" />
        <Tile
          label="Ran on server"
          hint="yes / no / not tried yet"
          value={(
            <>
              <span className="text-emerald-400">{s.ran_yes}</span>
              <span className="text-gray-600"> / </span>
              <span className="text-red-400">{s.ran_no}</span>
              <span className="text-gray-600"> / </span>
              <span className="text-gray-400">{s.ran_not_tried}</span>
            </>
          )}
          color="text-white"
        />
      </div>

      {tiers.length > 0 && (
        <div className="bg-[#0d0d13] border border-white/[0.07] rounded-xl overflow-hidden mb-4">
          <div className="px-5 py-4 border-b border-[#1e1e1e]">
            <h3 className="font-bold text-sm text-white">By tier</h3>
            <p className="text-gray-600 text-xs mt-1">
              The tier of the model that built the resource. Other = a model that maps to no tier.
            </p>
          </div>
          <div className="table-scroll">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#1e1e1e] text-gray-500 text-xs uppercase tracking-wider">
                  <th className="text-left px-5 py-3">Tier</th>
                  <th className="text-right px-4 py-3">Up</th>
                  <th className="text-right px-4 py-3">Down</th>
                  <th className="text-right px-5 py-3">Up rate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1a1a1a]">
                {tiers.map(([tier, c]) => (
                  <tr key={tier} className="hover:bg-[#161616] transition-colors">
                    <td className="px-5 py-3 font-semibold text-white">{tierName(tier)}</td>
                    <td className="px-4 py-3 text-right text-emerald-400">{c.up}</td>
                    <td className="px-4 py-3 text-right text-red-400">{c.down}</td>
                    <td className="px-5 py-3 text-right text-gray-300">{pct(c.up, c.up + c.down)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="bg-[#0d0d13] border border-white/[0.07] rounded-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-[#1e1e1e]">
          <h3 className="font-bold text-sm text-white">Latest ratings</h3>
          <p className="text-gray-600 text-xs mt-1">
            Most recently changed first. Users can change their rating; only the latest one is kept.
          </p>
        </div>
        {ratings.items.length === 0 ? (
          <div className="px-5 py-10 text-center text-gray-500 text-sm">No ratings yet.</div>
        ) : (
          <div className="table-scroll">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#1e1e1e] text-gray-500 text-xs uppercase tracking-wider">
                  <th className="text-left px-5 py-3">Date</th>
                  <th className="text-left px-4 py-3">User</th>
                  <th className="text-left px-4 py-3">Resource</th>
                  <th className="text-left px-4 py-3">Tier</th>
                  <th className="text-left px-4 py-3">Rating</th>
                  <th className="text-left px-4 py-3">Ran</th>
                  <th className="text-left px-5 py-3">Comment</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1a1a1a]">
                {ratings.items.map((r) => (
                  <tr key={r.id} className="align-top hover:bg-[#161616] transition-colors">
                    <td className="px-5 py-3 text-gray-500 text-xs whitespace-nowrap">{formatShortDate(r.updated_at)}</td>
                    <td className="px-4 py-3 text-gray-300 text-xs">{r.user_email || `#${r.user_id}`}</td>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-white">{r.title || 'Untitled'}</div>
                      <div className="text-gray-600 text-xs">{r.type ? `${r.type} · ` : ''}#{r.generation_id}</div>
                    </td>
                    <td className="px-4 py-3 text-gray-400 text-xs whitespace-nowrap" title={r.model || undefined}>
                      {tierName(r.tier)}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      {r.rating === 'up'
                        ? <span className="text-emerald-400"><Icon name="thumbUp" /> Up</span>
                        : <span className="text-red-400"><Icon name="thumbDown" /> Down</span>}
                    </td>
                    <td className="px-4 py-3 text-gray-400 text-xs whitespace-nowrap">
                      {r.ran_on_server ? RAN_LABELS[r.ran_on_server] ?? r.ran_on_server : '—'}
                    </td>
                    <td className="px-5 py-3 text-xs">
                      {r.comment
                        ? <div className="min-w-[12rem] max-w-sm text-gray-300 whitespace-pre-wrap [overflow-wrap:anywhere]">{r.comment}</div>
                        : <span className="text-gray-600">—</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {hasMore && (
          <div className="px-5 py-4 border-t border-[#1e1e1e] text-center">
            <button onClick={onMore} disabled={loadingMore} className="btn-ghost text-sm">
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
    <div className="bg-[#0d0d13] border border-white/[0.07] rounded-xl p-5">
      <h3 className="font-bold text-sm text-white">{title}</h3>
      <p className="text-gray-600 text-xs mt-1 mb-4">{hint}</p>
      {total === 0 ? (
        <div className="text-gray-600 text-sm">No answers yet.</div>
      ) : (
        <div className="space-y-3">
          {rows.map(([label, n]) => (
            <div key={label}>
              <div className="flex justify-between gap-3 text-xs mb-1">
                <span className="text-white font-semibold">{label}</span>
                <span className="text-gray-400 whitespace-nowrap">{n} · {pct(n, total)}%</span>
              </div>
              <div className="h-1.5 bg-[#1e1e1e] rounded-full overflow-hidden">
                <div className="h-full rounded-full bg-amber-500" style={{ width: `${pct(n, total)}%` }} />
              </div>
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
    <section>
      <h2 className="font-bold text-white mb-4">Product survey</h2>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-4">
        <Tile label="Sent" value={sum.sent} color="text-white" />
        <Tile
          label="Answered"
          value={<>{sum.answered}<span className="text-base text-gray-500"> · {pct(sum.answered, sum.sent)}%</span></>}
          color="text-emerald-400"
        />
        <Tile
          label="Avg usefulness"
          value={sum.avgUsefulness === null
            ? '—'
            : <>{sum.avgUsefulness.toFixed(1)}<span className="text-base text-gray-500"> / 5</span></>}
          color="text-amber-400"
        />
        <Tile label="Can be asked" value={eligible.length} color="text-white" />
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-4">
        <Breakdown title="Bought credits?" hint={`Of ${sum.answered} answered`} rows={sum.purchase} total={sum.answered} />
        <Breakdown
          title="What holds them back"
          hint={`Of ${sum.blockerAnswers} who picked one — optional, and not asked of buyers`}
          rows={sum.blockers}
          total={sum.blockerAnswers}
        />
      </div>

      <div className="bg-[#0d0d13] border border-white/[0.07] rounded-xl overflow-hidden mb-4">
        <div className="flex items-start justify-between flex-wrap gap-3 px-5 py-4 border-b border-[#1e1e1e]">
          <div className="min-w-0">
            <h3 className="font-bold text-sm text-white">Who can be asked</h3>
            <p className="text-gray-600 text-xs mt-1">
              Verified, not an admin, at least one successful generation, never sent the survey.
              Each user can be asked only once.
            </p>
          </div>
          <button onClick={onSend} disabled={sending || count === 0} className="btn-primary text-sm">
            {sending ? 'Sending…' : `Send survey to ${count} selected`}
          </button>
        </div>
        {eligible.length === 0 ? (
          <div className="px-5 py-10 text-center text-gray-500 text-sm">Nobody can be asked right now.</div>
        ) : (
          <div className="table-scroll">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#1e1e1e] text-gray-500 text-xs uppercase tracking-wider">
                  <th className="pl-3 w-14">
                    <label className="inline-flex items-center justify-center w-11 h-11 cursor-pointer">
                      <input
                        type="checkbox"
                        className="w-4 h-4 accent-orange-500"
                        checked={allSelected}
                        ref={(el) => { if (el) el.indeterminate = count > 0 && !allSelected; }}
                        onChange={onToggleAll}
                        aria-label="Select everyone"
                      />
                    </label>
                  </th>
                  <th className="text-left px-4 py-3">User</th>
                  <th className="text-right px-4 py-3">Generations</th>
                  <th className="text-left px-4 py-3">Last generation</th>
                  <th className="text-left px-4 py-3">Bought</th>
                  <th className="text-left px-4 py-3">Trial</th>
                  <th className="text-left px-5 py-3">Joined</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1a1a1a]">
                {eligible.map((u) => (
                  <tr key={u.user_id} className="hover:bg-[#161616] transition-colors">
                    <td className="pl-3">
                      <label className="inline-flex items-center justify-center w-11 h-11 cursor-pointer">
                        <input
                          type="checkbox"
                          className="w-4 h-4 accent-orange-500"
                          checked={selected.has(u.user_id)}
                          onChange={() => onToggle(u.user_id)}
                          aria-label={`Select ${u.email}`}
                        />
                      </label>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-white">{u.email}</div>
                      <div className="text-gray-600 text-xs">#{u.user_id}</div>
                    </td>
                    <td className="px-4 py-3 text-right text-gray-300">{u.generations}</td>
                    <td className="px-4 py-3 text-gray-500 text-xs whitespace-nowrap">{formatShortDate(u.last_generation_at)}</td>
                    <td className="px-4 py-3">
                      {u.purchased ? <span className="badge badge-green">Bought</span> : <span className="text-gray-600 text-xs">No</span>}
                    </td>
                    <td className="px-4 py-3 text-xs whitespace-nowrap">
                      {u.trial_granted_at
                        ? <span className="text-sky-400">Granted {formatShortDate(u.trial_granted_at)}</span>
                        : <span className="text-gray-600">—</span>}
                    </td>
                    <td className="px-5 py-3 text-gray-500 text-xs whitespace-nowrap">{formatShortDate(u.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="bg-[#0d0d13] border border-white/[0.07] rounded-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-[#1e1e1e]">
          <h3 className="font-bold text-sm text-white">Sent surveys</h3>
          <p className="text-gray-600 text-xs mt-1">Newest first. A link stops working 30 days after it was sent.</p>
        </div>
        {survey.surveys.length === 0 ? (
          <div className="px-5 py-10 text-center text-gray-500 text-sm">No surveys sent yet.</div>
        ) : (
          <div className="table-scroll">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#1e1e1e] text-gray-500 text-xs uppercase tracking-wider">
                  <th className="text-left px-5 py-3">User</th>
                  <th className="text-left px-4 py-3">Sent</th>
                  <th className="text-left px-4 py-3">Status</th>
                  <th className="text-right px-4 py-3">Useful</th>
                  <th className="text-left px-4 py-3">Bought credits?</th>
                  <th className="text-left px-4 py-3">Holding back</th>
                  <th className="text-left px-5 py-3">Improve</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1a1a1a]">
                {survey.surveys.map((r) => (
                  <tr key={r.user_id} className="align-top hover:bg-[#161616] transition-colors">
                    <td className="px-5 py-3 font-semibold text-white">{r.email}</td>
                    <td className="px-4 py-3 text-gray-500 text-xs whitespace-nowrap">{formatShortDate(r.sent_at)}</td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span className={STATUS_BADGE[r.status] ?? 'badge'}>{r.status}</span>
                      {r.answered_at && <div className="text-gray-600 text-xs mt-1">{formatShortDate(r.answered_at)}</div>}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      {r.usefulness === null
                        ? <span className="text-gray-600">—</span>
                        : <span className="text-amber-400 font-semibold">{r.usefulness}<span className="text-gray-600 font-normal text-xs"> / 5</span></span>}
                    </td>
                    <td className="px-4 py-3 text-gray-300 text-xs">
                      {r.purchase_status ? PURCHASE_LABELS[r.purchase_status] ?? r.purchase_status : '—'}
                    </td>
                    <td className="px-4 py-3 text-gray-300 text-xs">
                      {r.blocker ? BLOCKER_LABELS[r.blocker] ?? r.blocker : '—'}
                    </td>
                    <td className="px-5 py-3 text-xs">
                      {r.improve
                        ? <div className="min-w-[12rem] max-w-sm text-gray-300 whitespace-pre-wrap [overflow-wrap:anywhere]">{r.improve}</div>
                        : <span className="text-gray-600">—</span>}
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
