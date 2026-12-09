import type { ReactNode } from 'react';
import Icon from '../components/Icon';
import { useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router';
import { useT } from '../lib/i18n';
import { apiFetch } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useToast } from '../lib/toast';
import AuthModal from '../components/AuthModal';
import Spinner from '../components/Spinner';
import PairedServers from '../components/PairedServers';
import SubscriptionCard from '../components/SubscriptionCard';
import AccountEmails from '../components/AccountEmails';
import CryptoOrdersCard from '../components/CryptoOrdersCard';
import FilesCard from '../components/chat/FilesCard';
import type { UiView } from '../components/chat/DesignMode';
import FixCard from '../components/chat/FixCard';
import { downloadFile, formatContent, formatShortDate, fwClass, safeFilename } from '../lib/format';
import { HANDLING_PATH } from '../lib/handling';
import { fetchAllPages } from '../lib/history';
import { notifyCreditsChanged, trialText, useCredits } from '../lib/credits';
import type { GenerationFeedback } from '../lib/feedback';
import { BONUS_WITHHELD_MESSAGE, showsBonusWithheld } from '../lib/antiFarming';
import type { Generation } from '../types';

const TYPE_ICONS: Record<string, ReactNode> = {
  lore: <Icon name="flag" />, mission: <Icon name="target" />, npc: <Icon name="user" />, business: <Icon name="building" />,
  script: <Icon name="code" />, convert: <Icon name="convert" />, fix: <Icon name="wrench" />, from_prompt: <Icon name="sparkles" />,
  script_prompt: <Icon name="lightbulb" />, chat_plan: <Icon name="lightbulb" />, handling: <Icon name="sliders" />,
};
const TYPE_LABELS: Record<string, string> = {
  lore: 'Gang lore', mission: 'Mission', npc: 'NPC', business: 'Business', script: 'Script', convert: 'Conversion', fix: 'Fix',
  from_prompt: 'AI generated', script_prompt: 'Script prompt', chat_plan: 'Plan', handling: 'Handling tune',
};
// Older generations load a page at a time ("Show more").
const HISTORY_PAGE = 20;

/** Account (2026-10 redesign): balance, Deploy to Server pairing, and every
 * generation — including scripts built before the chat, or in a chat since
 * deleted, which are reachable nowhere else. */
export default function Dashboard() {
  const t = useT();
  const { token, user } = useAuth();
  const { show } = useToast();
  const location = useLocation();
  const { hash } = location;
  const [params, setParams] = useSearchParams();
  const [modalMode, setModalMode] = useState<'login' | 'register' | null>(null);
  const { credits, paid, subscription, trial } = useCredits();
  const [history, setHistory] = useState<Generation[] | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [detail, setDetail] = useState<Generation | null>(null);
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    if (!token) { setLoading(false); return; }
    setLoading(true);
    apiFetch<Generation[]>(`/user/generations?limit=${HISTORY_PAGE}`)
      .then((page) => { setHistory(page); setHasMore(page.length === HISTORY_PAGE); })
      .catch(() => setHistory([]))
      .finally(() => setLoading(false));
  }, [token]);

  // A link inside the detail modal that stays on this page (Deploy to Server's
  // "Pair one →" to #servers) does not remount it: close the modal, or it covers
  // the section the link points at. Keyed on the navigation, not the hash — from
  // /dashboard#servers that link is a replace to the same URL.
  useEffect(() => { setDetail(null); }, [location.key]);

  // "My scripts" in the account menu links to #history. Scrolled two frames
  // later: the phone drawer that link sits in closes on the same navigation
  // and, being in the page's flow, moved the target by its own height mid-scroll.
  useEffect(() => {
    if (!hash || loading) return;
    let frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(() =>
        document.getElementById(hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
    });
    return () => cancelAnimationFrame(frame);
  }, [location.key, hash, loading]);

  async function loadMore() {
    try {
      const page = await apiFetch<Generation[]>(
        `/user/generations?limit=${HISTORY_PAGE}&offset=${(history || []).length}`);
      setHistory((h) => [...(h || []), ...page.filter((g) => !(h || []).some((x) => x.id === g.id))]);
      setHasMore(page.length === HISTORY_PAGE);
    } catch {
      show(t('dash.loadFailed'), 'error');
    }
  }

  useEffect(() => {
    if (params.get('success') === '1') {
      show('Payment successful! Credits added to your balance.', 'success');
      notifyCreditsChanged();
      params.delete('success');
      setParams(params, { replace: true });
    }
  }, [params, setParams, show]);

  const successCount = useMemo(() => (history || []).filter((g) => g.output).length, [history]);

  // The detail view seeds its rating bar from the list entry, so a rating
  // saved there must land in the list for a reopen to show it.
  function feedbackSaved(id: number, fb: GenerationFeedback) {
    setHistory((h) => h && h.map((g) => (g.id === id ? { ...g, feedback: fb } : g)));
  }

  // Reopening the script shows (and downloads) the version Design mode left.
  function designChanged(id: number, view: UiView) {
    setHistory((h) => h && h.map((g) => (g.id === id && g.output
      ? { ...g, output: { ...g.output, files: view.files, ui_version: view.version, verification: view.verification } } : g)));
  }

  if (!token) {
    return (
      <>
        <div className="page-narrow py-24 text-center">
          <span className="icon-tile mx-auto"><Icon name="lock" /></span>
          <h1 className="h-section mt-5">Sign in to see your account</h1>
          <p className="lead mt-3">Your balance, your scripts and your paired servers live here.</p>
          <div className="mt-8 flex justify-center gap-3">
            <button onClick={() => setModalMode('login')} className="btn-outline">Log in</button>
            <button onClick={() => setModalMode('register')} className="btn-primary">Create account</button>
          </div>
        </div>
        <AuthModal mode={modalMode} onClose={() => setModalMode(null)} onSwitchMode={setModalMode} />
      </>
    );
  }

  // Every generation, not just the pages the list has loaded: the files say
  // "all". Read in the list's own page size — each row carries its files.
  async function exportAll(format: 'txt' | 'json') {
    setExporting(true);
    let all: Generation[];
    try {
      all = await fetchAllPages((offset, limit) =>
        apiFetch<Generation[]>(`/user/generations?limit=${limit}&offset=${offset}`), HISTORY_PAGE);
    } catch {
      show("Couldn't read your history, so nothing was exported — try again.", 'error');
      return;
    } finally {
      setExporting(false);
    }
    const gens = all.filter((g) => g.output);
    if (!gens.length) { show('No successful generations to export.', 'info'); return; }
    if (format === 'json') {
      downloadFile(JSON.stringify(gens.map((g) => g.output), null, 2), 'rpforge_all.json', 'application/json');
    } else {
      let text = 'RP FORGE — All Generations\n' + '='.repeat(30) + '\n\n';
      gens.forEach((g) => { text += `${generationText(g.output)}\n\n`; });
      downloadFile(text, 'rpforge_all.txt', 'text/plain');
    }
    show('Downloaded!', 'success');
  }

  return (
    <div className="page pt-10 sm:pt-14 pb-16">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <div className="eyebrow mb-3">Account</div>
          <h1 className="h-page">Your account</h1>
          <p className="mt-2 flex flex-wrap items-center gap-2 text-sm text-subtle">
            <span className="truncate">{user?.email}</span>
            {user?.email_verified === true
              ? <span className="badge badge-green">Verified</span>
              : <span className="badge badge-amber">Not verified</span>}
          </p>
        </div>
        <Link to="/scriptforge" className="btn-primary"><Icon name="sparkles" /> New script</Link>
      </div>

      <div className="mt-8 grid gap-4 md:grid-cols-3">
        <div className="card md:col-span-2 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="field-label">Credit balance</div>
            <div className={`font-display text-4xl font-bold tabular-nums ${credits === 0 && !trial ? 'text-red-400' : 'text-ink'}`}>
              {credits ?? '—'} <span className="text-lg font-medium text-subtle">{credits === 1 ? 'credit' : 'credits'}</span>
            </div>
            {subscription && (
              <p className="mt-1 text-sm text-muted">
                {paid ?? 0} pack {paid === 1 ? 'credit' : 'credits'} + {subscription.credits} from your monthly plan, which expire {formatShortDate(subscription.expiresAt)}
              </p>
            )}
            {trial && <p className="mt-1 text-sm text-sky-400">{trialText(t, trial)} · {t('credits.trialStandardOnly')}</p>}
            <p className="mt-2 text-sm text-subtle">Pack credits never expire. Failed generations are never charged.</p>
            {showsBonusWithheld(user, trial ? null : credits) && (
              <p className="notice notice-warn mt-3 text-sm" role="status">{BONUS_WITHHELD_MESSAGE}</p>
            )}
          </div>
          <Link to="/pricing" className="btn-outline self-start sm:self-center">Buy credits</Link>
        </div>
        <div className="card grid grid-cols-2 gap-4">
          <div>
            <div className="field-label">Scripts</div>
            <div className="font-display text-3xl font-bold tabular-nums">{history ? successCount : '—'}</div>
            <div className="text-xs text-subtle">{hasMore ? 'shown so far' : 'in your history'}</div>
          </div>
          <div>
            <div className="field-label">All time</div>
            <div className="font-display text-3xl font-bold tabular-nums">{user?.generations_used ?? '—'}</div>
            <div className="text-xs text-subtle">generations</div>
          </div>
        </div>
      </div>

      <div className="mt-4">
        <SubscriptionCard />
      </div>

      <CryptoOrdersCard />

      <div className="mt-4">
        <PairedServers />
      </div>

      <div className="mt-4">
        <AccountEmails />
      </div>

      <section id="history" className="mt-4 scroll-mt-24 overflow-hidden rounded-[14px] border border-line bg-surface">
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 border-b border-line">
          <div>
            <h2 className="h-card">My scripts</h2>
            <p className="text-xs text-subtle mt-0.5">Every script and conversion, newest first. Chats keep the full conversation.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button onClick={() => exportAll('txt')} disabled={exporting} className="btn-ghost">Export TXT</button>
            <button onClick={() => exportAll('json')} disabled={exporting} className="btn-ghost">Export JSON</button>
          </div>
        </div>

        {loading && (
          <div className="px-5 py-10 text-center">
            <div className="mx-auto mb-3 flex justify-center"><Spinner size={28} /></div>
            <p className="text-sm text-subtle">Loading your scripts…</p>
          </div>
        )}

        {!loading && history && history.length === 0 && (
          <div className="px-5 py-12 text-center">
            <div className="text-3xl text-subtle"><Icon name="inbox" /></div>
            <p className="mt-3 text-muted">No scripts yet.</p>
            <Link to="/scriptforge" className="btn-primary mt-5">Open ScriptForge</Link>
          </div>
        )}

        {!loading && history && history.length > 0 && (
          <ul className="divide-y divide-white/[0.06]">
            {history.map((gen) => <HistoryRow key={gen.id} gen={gen} onOpen={() => gen.output && setDetail(gen)} />)}
            {hasMore && (
              <li className="px-5 py-4 text-center">
                <button type="button" className="btn-ghost" onClick={loadMore}>Show more</button>
              </li>
            )}
          </ul>
        )}
      </section>

      <DetailModal gen={detail} onClose={() => setDetail(null)} onFeedbackSaved={feedbackSaved} onDesignChanged={designChanged} />
    </div>
  );
}

function HistoryRow({ gen, onOpen }: { gen: Generation; onOpen: () => void }) {
  const failed = !gen.output;
  const out = gen.output as any;
  const title = out?.title || 'Failed — not charged';
  const icon = TYPE_ICONS[gen.type] || <Icon name="credits" />;
  const label = TYPE_LABELS[gen.type] || gen.type;
  const framework: string | undefined = out?.to_framework || out?.framework || gen.input_params?.framework;
  const conversationId = gen.input_params?.conversation_id;
  // A handling tune opens where it was made: the tuner shows its changes and
  // has its file (the list carries neither the file nor a files card).
  const tuneLink = gen.type === 'handling' && !failed ? `${HANDLING_PATH}?tune=${gen.id}` : null;
  const summary = (
    <>
      <span className="block truncate text-sm font-semibold text-ink">{title}</span>
      <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-subtle">
        <span>{label}</span>
        {framework && <span className={`fw-badge ${fwClass(framework)} !text-[0.62rem]`}>{framework}</span>}
        <span className="mono">#{gen.id}</span>
        <span>{formatShortDate(gen.created_at)}</span>
      </span>
    </>
  );

  return (
    <li className={`flex items-center gap-3 px-4 sm:px-5 py-3.5 ${failed ? 'opacity-60' : ''}`}>
      <span className="inline-flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl border border-line bg-surface-2 text-lg text-accent">
        {icon}
      </span>
      {tuneLink ? (
        <Link to={tuneLink} className="min-w-0 flex-1 text-left">{summary}</Link>
      ) : (
        <button
          type="button"
          disabled={failed}
          onClick={onOpen}
          className="min-w-0 flex-1 text-left disabled:cursor-default"
        >
          {summary}
        </button>
      )}
      {typeof conversationId === 'number' && (
        <Link to={`/scriptforge?c=${conversationId}`} className="btn-ghost hidden sm:inline-flex" title="Open the chat this came from">
          Open chat
        </Link>
      )}
      {!failed && (tuneLink ? (
        <Link to={tuneLink} className="icon-btn" aria-label={`Open ${title} in the Handling Tuner`}>
          <span aria-hidden="true">›</span>
        </Link>
      ) : (
        <button type="button" onClick={onOpen} className="icon-btn" aria-label={`Open ${title}`}>
          <span aria-hidden="true">›</span>
        </button>
      ))}
    </li>
  );
}

/** Plain-text export of any generation: prose sections, or a script's files. */
function generationText(result: any): string {
  const title = result?.title || '(untitled)';
  let text = `${title}\n${'='.repeat(title.length)}\n\n`;
  (result?.sections || []).forEach((s: any) => { text += `${s.heading.toUpperCase()}\n${s.content}\n\n`; });
  (result?.files || []).forEach((f: any) => { text += `=== ${f.name} ===\n${f.content}\n\n`; });
  return text;
}

function DetailModal({ gen, onClose, onFeedbackSaved, onDesignChanged }: {
  gen: Generation | null;
  onClose: () => void;
  onFeedbackSaved: (id: number, fb: GenerationFeedback) => void;
  onDesignChanged: (id: number, view: UiView) => void;
}) {
  useEffect(() => {
    if (!gen) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [gen, onClose]);

  if (!gen || !gen.output) return null;
  const result: any = gen.output;
  const files = Array.isArray(result.files) ? result.files : [];
  const conversationId = gen.input_params?.conversation_id;

  return (
    <div className="modal-overlay" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="modal-box w-full max-h-[88vh] overflow-y-auto" style={{ maxWidth: 820 }} role="dialog" aria-modal="true" aria-label={result.title || 'Generation'}>
        <div className="mb-4 flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="h-card truncate">{result.title || 'Generation'}</h2>
            <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-subtle">
              <span>{TYPE_LABELS[gen.type] || gen.type}</span>
              <span>{formatShortDate(gen.created_at)}</span>
              {typeof conversationId === 'number' && <Link to={`/scriptforge?c=${conversationId}`} className="link">Open chat</Link>}
            </div>
          </div>
          <button onClick={onClose} aria-label="Close" className="icon-btn flex-shrink-0"><Icon name="close" /></button>
        </div>

        {files.length > 0 && gen.type === 'fix' && (
          <FixCard
            files={files}
            title={result.title || ''}
            generationId={gen.id}
            framework={result.framework}
            resourceName={gen.resource_name}
            fix={{ summary: result.summary ?? null, changes: result.changes ?? null,
              unchanged_count: result.unchanged_count ?? null, other_files_count: result.other_files_count ?? null,
              source_name: result.source_name ?? null, notes_file: result.notes_file ?? null }}
            verification={result.verification}
            feedback={gen.feedback}
            onFeedbackSaved={(fb) => onFeedbackSaved(gen.id, fb)}
          />
        )}

        {files.length > 0 && gen.type !== 'fix' && (
          <FilesCard
            files={files}
            title={result.title || ''}
            generationId={gen.id}
            framework={result.to_framework || result.framework}
            resourceName={gen.resource_name}
            verification={result.verification}
            feedback={gen.feedback}
            onFeedbackSaved={(fb) => onFeedbackSaved(gen.id, fb)}
            uiVersion={typeof result.ui_version === 'number' ? result.ui_version : 1}
            onDesignChanged={(view) => onDesignChanged(gen.id, view)}
          />
        )}

        {(result.sections || []).length > 0 && (
          <div className="space-y-3">
            {(result.sections || []).map((s: any, i: number) => (
              <div key={i} className="output-section">
                <h3>{s.heading}</h3>
                <div className="text-sm leading-relaxed text-muted" dangerouslySetInnerHTML={{ __html: formatContent(s.content) }} />
              </div>
            ))}
            <div className="flex gap-2 pt-2">
              <button onClick={() => downloadFile(generationText(result), `${safeFilename(result.title || 'generation')}.txt`, 'text/plain')} className="btn-ghost">Export TXT</button>
              <button onClick={() => downloadFile(JSON.stringify(result, null, 2), `${safeFilename(result.title)}.json`, 'application/json')} className="btn-ghost">Export JSON</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
