import type { ReactNode } from 'react';
import Icon from '../components/Icon';
import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { useT } from '../lib/i18n';
import { apiFetch } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useToast } from '../lib/toast';
import AuthModal from '../components/AuthModal';
import Spinner from '../components/Spinner';
import PairedServers from '../components/PairedServers';
import FilesCard from '../components/chat/FilesCard';
import {
  downloadFile,
  formatContent,
  formatShortDate,
  safeFilename,
} from '../lib/format';
import { notifyCreditsChanged, trialText, useCredits } from '../lib/credits';
import type { GenerationFeedback } from '../lib/feedback';
import type { Generation } from '../types';

const TYPE_ICONS: Record<string, ReactNode> = {
  lore: <Icon name="flag" />, mission: <Icon name="target" />, npc: <Icon name="user" />, business: <Icon name="building" />, script: <Icon name="code" />, convert: <Icon name="convert" />, from_prompt: <Icon name="sparkles" />, script_prompt: <Icon name="lightbulb" />, chat_plan: <Icon name="lightbulb" />,
};
// Older generations load a page at a time ("Show more").
const HISTORY_PAGE = 20;

const TYPE_LABELS: Record<string, string> = {
  lore: 'Gang Lore', mission: 'Mission', npc: 'NPC', business: 'Business', script: 'Script', convert: 'Convert', from_prompt: 'AI Generated', script_prompt: 'Script Prompt', chat_plan: 'Chat plan',
};

export default function Dashboard() {
  const t = useT();
  const { token, user } = useAuth();
  const { show } = useToast();
  const [params, setParams] = useSearchParams();
  const [modalMode, setModalMode] = useState<'login' | 'register' | null>(null);
  const { credits, trial } = useCredits();
  const [history, setHistory] = useState<Generation[] | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [detail, setDetail] = useState<Generation | null>(null);

  // The whole history, a page at a time — including scripts built before the
  // ScriptForge chat (or in a chat since deleted), which are reachable nowhere else.
  useEffect(() => {
    if (!token) { setLoading(false); return; }
    setLoading(true);
    apiFetch<Generation[]>(`/user/generations?limit=${HISTORY_PAGE}`)
      .then((page) => { setHistory(page); setHasMore(page.length === HISTORY_PAGE); })
      .catch(() => setHistory([]))
      .finally(() => setLoading(false));
  }, [token]);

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

  const successCount = useMemo(
    () => (history || []).filter((g) => g.output).length,
    [history],
  );

  // The detail view seeds its rating bar from the list entry, so a rating
  // saved there must land in the list for a reopen to show it.
  function feedbackSaved(id: number, fb: GenerationFeedback) {
    setHistory((h) => h && h.map((g) => (g.id === id ? { ...g, feedback: fb } : g)));
  }

  if (!token) {
    return (
      <>
        <div className="min-h-[80vh] flex items-center justify-center px-4">
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="text-center max-w-sm"
          >
            <div className="text-5xl mb-4"><Icon name="lock" /></div>
            <h2 className="text-2xl font-bold mb-2 font-display">Sign In Required</h2>
            <p className="text-gray-500 text-sm mb-6">
              Create a free account to access your dashboard and generation history.
            </p>
            <div className="flex gap-3 justify-center">
              <button onClick={() => setModalMode('login')} className="btn-outline">Log In</button>
              <button onClick={() => setModalMode('register')} className="btn-primary">Create Account</button>
            </div>
          </motion.div>
        </div>
        <AuthModal mode={modalMode} onClose={() => setModalMode(null)} onSwitchMode={setModalMode} />
      </>
    );
  }

  function exportAll(format: 'txt' | 'json') {
    const gens = (history || []).filter((g) => g.output);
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
    <div className="max-w-6xl mx-auto px-4 pb-16 pt-8">
      <div className="flex items-center justify-between flex-wrap gap-4 mb-8">
        <div>
          <h1 className="text-2xl font-black mb-0.5 font-display">{t('dash.title')}</h1>
          <p className="text-gray-500 text-sm">{user?.email}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={() => exportAll('txt')} className="btn-ghost text-sm">{t('dash.export.txt')}</button>
          <button onClick={() => exportAll('json')} className="btn-ghost text-sm">{t('dash.export.json')}</button>
          <Link to="/scriptforge" className="btn-primary text-sm">{t('dash.newGeneration')}</Link>
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-8">
        <StatCard label={t('dash.stat.credits')}     value={credits !== null ? <><Icon name="credits" />{` ${credits}`}</> : '—'} color={credits === 0 ? 'text-red-400' : 'text-amber-400'} />
        <StatCard label={t('dash.stat.generated')}   value={history ? String(successCount) : '—'} color="text-white" />
        <StatCard label={t('dash.stat.account')} value={user ? String(user.generations_used ?? '—') : '—'} color="text-gray-300" />
        <StatCard label={t('dash.stat.cost')} value={t('dash.stat.costValue')} color="text-green-400" />
      </div>

      <div className="bg-[#0d0d13] border border-white/[0.07] rounded-xl p-5 mb-8">
        <div className="flex items-center justify-between flex-wrap gap-4">
          <div className="min-w-0">
            <div className="font-semibold text-sm text-white mb-1">{t('dash.balance.title')}</div>
            <p className="text-gray-500 text-xs">{t('dash.balance.note')}</p>
            {trial && (
              <p className="text-sky-400 text-xs mt-1">
                {trialText(t, trial)} · {t('credits.trialStandardOnly')}
              </p>
            )}
          </div>
          <div className="flex items-center gap-4">
            <span className={`text-2xl font-black ${credits === 0 ? 'text-red-400' : 'text-amber-400'}`}>
              <Icon name="credits" /> {credits ?? '—'}
            </span>
            <Link to="/pricing" className="btn-primary text-sm">{t('common.buyCredits')}</Link>
          </div>
        </div>
      </div>

      <PairedServers />

      <div className="bg-[#0d0d13] border border-white/[0.07] rounded-xl overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-[#1e1e1e]">
          <h2 className="font-bold text-white">{t('dash.recent')}</h2>
        </div>

        {loading && (
          <div className="px-5 py-10 text-center">
            <div className="mx-auto mb-3 flex justify-center"><Spinner size={28} /></div>
            <p className="text-gray-600 text-sm">{t('dash.loading')}</p>
          </div>
        )}

        {!loading && history && history.length === 0 && (
          <div className="px-5 py-12 text-center">
            <div className="text-4xl mb-3"><Icon name="inbox" /></div>
            <p className="text-gray-500">{t('dash.empty')}</p>
            <Link to="/scriptforge" className="btn-primary mt-4 inline-flex text-sm">{t('dash.empty.cta')}</Link>
          </div>
        )}

        {!loading && history && history.length > 0 && (
          <div className="divide-y divide-[#1a1a1a]">
            {history.map((gen) => (
              <HistoryRow
                key={gen.id}
                gen={gen}
                onOpen={() => gen.output && setDetail(gen)}
              />
            ))}
            {hasMore && (
              <div className="px-5 py-4 text-center">
                <button type="button" className="btn-ghost text-sm" onClick={loadMore}>{t('common.showMore')}</button>
              </div>
            )}
          </div>
        )}
      </div>

      <DetailModal gen={detail} onClose={() => setDetail(null)} onFeedbackSaved={feedbackSaved} />
    </div>
  );
}

function StatCard({ label, value, color }: { label: string; value: ReactNode; color: string }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      className="bg-[#0d0d13] border border-white/[0.07] rounded-xl p-5"
    >
      <div className="text-gray-500 text-xs font-semibold uppercase tracking-wider mb-1">{label}</div>
      <div className={`text-2xl font-black ${color} capitalize`}>{value}</div>
    </motion.div>
  );
}

function HistoryRow({ gen, onOpen }: { gen: Generation; onOpen: () => void }) {
  const failed = !gen.output;
  const title = (gen.output as any)?.title || 'Failed generation';
  const icon = TYPE_ICONS[gen.type] || <Icon name="credits" />;
  const label = TYPE_LABELS[gen.type] || gen.type;
  const wc = (gen.output as any)?.word_count;
  const tags: string[] = (gen.output as any)?.tags?.slice?.(0, 3) || [];

  return (
    <div
      onClick={failed ? undefined : onOpen}
      className={`flex items-center gap-3 sm:gap-4 px-3 sm:px-5 py-4 transition-colors ${
        failed ? 'opacity-50' : 'hover:bg-[#161616] cursor-pointer'
      }`}
    >
      <div className="w-10 h-10 flex-shrink-0 bg-amber-500/10 border border-amber-500/20 rounded-lg flex items-center justify-center text-lg">
        {icon}
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="font-semibold text-sm text-white truncate">{title}</span>
          {failed && <span className="badge badge-red">Failed</span>}
        </div>
        <div className="flex items-center gap-2 mt-0.5 flex-wrap">
          <span className="badge badge-amber text-xs">{label}</span>
          {tags.map((t, i) => (
            <span key={i} className="text-gray-600 text-xs">{t}</span>
          ))}
        </div>
      </div>
      <div className="text-right flex-shrink-0">
        <div className="text-gray-500 text-xs">{formatShortDate(gen.created_at)}</div>
        {wc ? <div className="text-gray-600 text-xs mt-0.5">{wc} words</div> : null}
      </div>
      {!failed && <span className="text-gray-700 text-sm hidden xs:inline">›</span>}
    </div>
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

function DetailModal({ gen, onClose, onFeedbackSaved }: {
  gen: Generation | null;
  onClose: () => void;
  onFeedbackSaved: (id: number, fb: GenerationFeedback) => void;
}) {
  if (!gen || !gen.output) return null;
  const result: any = gen.output;
  const files = Array.isArray(result.files) ? result.files : [];

  function exportTXT() {
    downloadFile(generationText(result), `${safeFilename(result.title || 'generation')}.txt`, 'text/plain');
  }

  function exportJSON() {
    downloadFile(JSON.stringify(result, null, 2), `${safeFilename(result.title)}.json`, 'application/json');
  }

  const date = new Date(
    gen.created_at.endsWith('Z') || /[+-]\d\d:?\d\d$/.test(gen.created_at)
      ? gen.created_at
      : `${gen.created_at}Z`,
  ).toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      className="modal-overlay"
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <motion.div
        initial={{ opacity: 0, y: 20, scale: 0.96 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ type: 'spring', damping: 24, stiffness: 260 }}
        className="modal-box max-w-2xl w-full max-h-[85vh] overflow-y-auto"
        style={{ maxWidth: 680 }}
      >
        <div className="flex items-start justify-between mb-5">
          <div>
            <h2 className="text-xl font-bold font-display">{result.title || 'Generation'}</h2>
            <div className="flex items-center gap-2 mt-1 flex-wrap">
              <span className="badge badge-amber">{TYPE_LABELS[gen.type] || gen.type}</span>
              <span className="text-gray-600 text-xs">{date}</span>
              {result.word_count ? (
                <span className="text-gray-600 text-xs">{result.word_count} words</span>
              ) : null}
            </div>
          </div>
          <button onClick={onClose} aria-label="Close" className="icon-btn text-xl ml-2 flex-shrink-0"><Icon name="close" /></button>
        </div>

        {files.length > 0 && (
          <FilesCard
            files={files}
            title={result.title || ''}
            generationId={gen.id}
            framework={result.to_framework || result.framework}
            resourceName={gen.resource_name}
            verification={result.verification}
            feedback={gen.feedback}
            onFeedbackSaved={(fb) => onFeedbackSaved(gen.id, fb)}
          />
        )}

        <div className="space-y-3">
          {(result.sections || []).map((s: any, i: number) => (
            <div key={i} className="output-section visible">
              <h3>{s.heading}</h3>
              <div
                className="text-gray-300 text-sm leading-relaxed"
                dangerouslySetInnerHTML={{ __html: formatContent(s.content) }}
              />
            </div>
          ))}
        </div>

        <div className="flex gap-2 mt-5 pt-4 border-t border-[#222] items-center flex-wrap">
          <button onClick={exportTXT} className="btn-ghost text-sm">Export TXT</button>
          <button onClick={exportJSON} className="btn-ghost text-sm">Export JSON</button>
        </div>
      </motion.div>
    </motion.div>
  );
}

function cap(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}
