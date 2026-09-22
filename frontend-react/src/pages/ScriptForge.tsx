import Icon from '../components/Icon';
import { FormEvent, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import hljs from 'highlight.js/lib/core';
import lua from 'highlight.js/lib/languages/lua';
import markdown from 'highlight.js/lib/languages/markdown';
import JSZip from 'jszip';
import { apiFetch } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useToast } from '../lib/toast';
import { useGeneration } from '../lib/generation';
import type { LiveFile } from '../lib/generation';
import AuthModal from '../components/AuthModal';
import DeployButton from '../components/DeployButton';
import UpgradeModal from '../components/UpgradeModal';
import UsageBadge from '../components/UsageBadge';
import { useCredits } from '../lib/credits';
import { hasCyrillic, useT } from '../lib/i18n';
import Spinner from '../components/Spinner';
import {
  copyToClipboard,
  formatFullDate,
  fwClass,
  safeFilename,
} from '../lib/format';
import type { ConvertOutput, Generation, ModelTiers, ScriptOutput } from '../types';

hljs.registerLanguage('lua', lua);
hljs.registerLanguage('markdown', markdown);

type Tab = 'generator' | 'converter' | 'history';
const TABS: Tab[] = ['generator', 'converter', 'history'];

/**
 * The tab lives in `?tab=` so a link can point at one.
 *
 * Without this the converter is unreachable from outside the app: every link
 * we publish lands on the generator tab and the reader has to find the
 * converter themselves. `generator` is the default and stays out of the URL,
 * so the clean /scriptforge address keeps working and stays canonical.
 */
function tabFromParam(value: string | null): Tab {
  return TABS.includes(value as Tab) ? (value as Tab) : 'generator';
}
type Framework = 'QBCore' | 'ESX' | 'Qbox' | 'Standalone';

// Fallback tier catalog so the selector renders even before /models/tiers loads
// (or if it fails). The backend is the source of truth once fetched.
const DEFAULT_TIERS: ModelTiers = {
  standard: { credits: 1, label: 'Standard', model: 'claude-sonnet-4-6' },
  advanced: { credits: 4, label: 'Advanced', model: 'claude-opus-4-8' },
  pro: { credits: 6, label: 'RPForge 2.0', model: 'claude-opus-5' },
};

/** Friendly tier label for a stored Anthropic model id (history/result badges). */
function tierLabelForModel(tiers: ModelTiers, model?: string | null): string | null {
  if (!model) return null;
  for (const t of Object.values(tiers)) if (t.model === model) return t.label;
  return null;
}

// `value` is what the model is told to implement, so it stays English no
// matter which UI language is on; `key` is the label the user reads.
const FEATURES: { value: string; key: string; full: boolean }[] = [
  { value: 'progress bar',  key: 'sf.feature.progressBar', full: false },
  { value: 'police alert',  key: 'sf.feature.policeAlert', full: false },
  { value: 'NUI menu',      key: 'sf.feature.nuiMenu',     full: false },
  { value: 'MySQL database',key: 'sf.feature.database',    full: false },
  { value: 'job check',     key: 'sf.feature.jobCheck',    full: false },
  { value: 'item system',   key: 'sf.feature.itemSystem',  full: false },
];

const ANTI_TAMPER_VALUE =
  'anti-tamper protection with randomised event names and server-side rate limiting';

/** Seconds since `startedAt`. Anchored to the store's timestamp so the clock
 *  survives the page unmounting mid-generation. */
function useElapsedSeconds(startedAt: number | null): number {
  const calc = () => (startedAt ? Math.max(0, Math.floor((Date.now() - startedAt) / 1000)) : 0);
  const [n, setN] = useState(calc);
  useEffect(() => {
    setN(calc());
    const id = setInterval(() => setN(calc()), 1000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [startedAt]);
  return n;
}

function formatClock(sec: number): string {
  const m = String(Math.floor(sec / 60)).padStart(2, '0');
  const s = String(sec % 60).padStart(2, '0');
  return `${m}:${s}`;
}

// Cosmetic-only filtering of the live stream view: code fences and the
// '=== filename ===' delimiter lines are parser artifacts the header above
// the panel already summarizes ("Writing x.lua (file N)"), so they're noise
// once rendered inline. The underlying `liveText` in the store keeps them —
// this only ever touches what's displayed, never what's parsed.
const LIVE_FENCE_LINE_RE = /^```[a-zA-Z]*\s*$/;
const LIVE_DELIM_LINE_RE = /^(?:--|<!--|\/\*|\/\/)?\s*===\s*[^\n=]+\s*===\s*(?:-->|\*\/)?\s*$/;

function filterLiveDisplay(text: string): string {
  return text
    .split('\n')
    .filter((line) => !LIVE_FENCE_LINE_RE.test(line) && !LIVE_DELIM_LINE_RE.test(line))
    .join('\n');
}

/** Live code panel shown while a script/conversion streams in. Plain
 * monospace, no syntax highlighting (would lag the browser re-lexing on every
 * chunk over a multi-minute Advanced run) — highlighting only ever applies to
 * the finished result once the stream ends. */
function LiveStreamPanel({
  text,
  file,
  startedAt,
  tier,
}: {
  text: string;
  file: LiveFile | null;
  startedAt: number | null;
  tier: string;
}) {
  const t = useT();
  const elapsed = useElapsedSeconds(startedAt);
  const preRef = useRef<HTMLPreElement>(null);
  const displayText = useMemo(() => filterLiveDisplay(text), [text]);

  useEffect(() => {
    if (preRef.current) preRef.current.scrollTop = preRef.current.scrollHeight;
  }, [text]);

  return (
    <div className="min-h-[260px] sm:min-h-[400px] flex flex-col bg-[#0d0d13] border border-white/[0.07] rounded-2xl overflow-hidden">
      <div className="flex items-center justify-between gap-3 px-4 py-3 border-b border-white/[0.07] flex-wrap">
        <div className="flex items-center gap-2 min-w-0">
          <span className="flex-shrink-0"><Spinner size={16} /></span>
          <span className="text-amber-400 font-semibold text-sm truncate">
            {file
              ? `Writing ${file.name} (${file.total ? `${file.index} of ${file.total}` : `file ${file.index}`})`
              : t(tier === 'pro' ? 'sf.model.pro.starting' : 'sf.stream.starting')}
          </span>
        </div>
        <span className="text-gray-500 text-xs font-mono flex-shrink-0">{formatClock(elapsed)}</span>
      </div>
      <pre
        ref={preRef}
        className="flex-1 overflow-auto p-3 sm:p-4 text-[10px] sm:text-xs leading-relaxed font-mono
                   text-amber-300/90 whitespace-pre-wrap break-words
                   max-h-[300px] sm:max-h-[480px] min-h-[180px] sm:min-h-[260px]"
      >
        {displayText || (tier === 'pro' ? t('sf.model.pro.waiting') : ' ')}
      </pre>
      <p className="text-gray-600 text-xs px-4 py-2.5 border-t border-white/[0.07]">
        {t(`sf.model.${tier}.estimate`, t('sf.model.unknown.estimate'))}
      </p>
    </div>
  );
}

export default function ScriptForge() {
  const t = useT();
  const { token } = useAuth();
  const { show } = useToast();
  const {
    script, convert,
    startScript, startConvert, startConvertZip,
    showScriptResult, showConvertResult,
    upgradeNeeded, clearUpgradeNeeded,
    pendingScriptPrompt, clearPendingScriptPrompt,
  } = useGeneration();
  const [params, setParams] = useSearchParams();
  const [tab, setTabState] = useState<Tab>(() => tabFromParam(params.get('tab')));

  // Clicking a tab rewrites the query so the address stays shareable.
  // `replace` — switching tabs should not stack up browser history entries.
  function setTab(next: Tab) {
    setTabState(next);
    const p = new URLSearchParams(params);
    if (next === 'generator') p.delete('tab');
    else p.set('tab', next);
    setParams(p, { replace: true });
  }

  // Back/forward, or a second link clicked while already here.
  useEffect(() => {
    setTabState(tabFromParam(params.get('tab')));
  }, [params]);
  // Prompt handed off by the Prompt Builder — captured once on mount so it
  // survives the store being cleared, and prefills the generator form.
  const prefillRef = useRef(pendingScriptPrompt);
  useEffect(() => {
    if (pendingScriptPrompt) clearPendingScriptPrompt();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const [modalMode, setModalMode] = useState<'login' | 'register' | null>(null);
  const [upgradeOpen, setUpgradeOpen] = useState(false);

  const scriptPanelRef = useRef<HTMLDivElement>(null);
  const convertPanelRef = useRef<HTMLDivElement>(null);

  const [historyLoading, setHistoryLoading] = useState(false);
  const [history, setHistory] = useState<Generation<any>[] | null>(null);
  const [tiers, setTiers] = useState<ModelTiers>(DEFAULT_TIERS);

  useEffect(() => {
    if (tab === 'history' && token) loadHistory();
    if (tab === 'history' && !token) setHistory(null);
  }, [tab, token]);

  // One source of truth for tier labels + credit costs (public endpoint).
  useEffect(() => {
    apiFetch<ModelTiers>('/models/tiers')
      .then((t) => { if (t && Object.keys(t).length) setTiers(t); })
      .catch(() => { /* keep DEFAULT_TIERS */ });
  }, []);

  // A 402 recorded by the store (possibly while this page was unmounted)
  // opens the upgrade modal here.
  useEffect(() => {
    if (upgradeNeeded) {
      setUpgradeOpen(true);
      clearUpgradeNeeded();
    }
  }, [upgradeNeeded, clearUpgradeNeeded]);

  async function loadHistory() {
    setHistoryLoading(true);
    try {
      const data = await apiFetch<Generation[]>(
        '/user/generations?type=script,convert&limit=100',
      );
      setHistory(data);
    } catch (err: any) {
      show(err?.message || 'Failed to load history', 'error');
    } finally {
      setHistoryLoading(false);
    }
  }

  function onGenerateScript(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!token) { setModalMode('register'); return; }

    const form = e.currentTarget;
    const fd = new FormData(form);
    const description = String(fd.get('description') || '');
    const framework = String(fd.get('framework') || '');
    const features = fd.getAll('features').map(String).join(', ');
    const model = String(fd.get('model') || 'standard');
    const antiTamperChecked = fd.getAll('features').map(String).includes(ANTI_TAMPER_VALUE);

    // Runs in the app-level generation store — navigating away won't abort it.
    startScript({ description, framework, features, model }, antiTamperChecked);
  }

  function onConvert(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!token) { setModalMode('register'); return; }

    const form = e.currentTarget;
    const fd = new FormData(form);
    const code = String(fd.get('code') || '');
    const from_framework = String(fd.get('from_framework') || '');
    const to_framework = String(fd.get('to_framework') || '');
    if (from_framework === to_framework) {
      show('Source and target must differ', 'error');
      return;
    }

    // Same multi-file heuristic the submit button's cost preview uses — only
    // for the "usually takes…" display text; the backend re-derives the real
    // tier server-side for billing regardless of what's sent here.
    const estimatedTier = countFileBlocks(code) >= 2 ? 'advanced' : 'standard';
    startConvert({ code, from_framework, to_framework }, estimatedTier);
  }

  function onConvertZip(file: File, from_framework: string, to_framework: string) {
    if (!token) { setModalMode('register'); return; }
    if (from_framework === to_framework) {
      show('Source and target must differ', 'error');
      return;
    }
    startConvertZip(file, from_framework, to_framework);
  }

  function openHistoryItem(gen: Generation<any>) {
    if (!gen.output) {
      show('This generation failed — no output stored', 'error');
      return;
    }
    if (gen.type === 'script') {
      const feats = (gen.input_params?.features || '').toLowerCase();
      showScriptResult(gen.output as ScriptOutput, feats.includes('anti-tamper'), gen.id);
      setTab('generator');
      setTimeout(() => scriptPanelRef.current?.scrollIntoView({ behavior: 'smooth' }), 60);
    } else if (gen.type === 'convert') {
      showConvertResult(gen.output as ConvertOutput);
      setTab('converter');
      setTimeout(() => convertPanelRef.current?.scrollIntoView({ behavior: 'smooth' }), 60);
    }
  }

  return (
    <>
      <section className="pt-8 sm:pt-12 pb-6 sm:pb-8 px-4">
        <div className="max-w-5xl mx-auto flex items-center justify-between flex-wrap gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="text-2xl"><Icon name="code" /></span>
              <h1 className="text-2xl sm:text-3xl font-black font-display">{t('sf.title')}</h1>
              <span className="badge badge-amber">AI</span>
            </div>
            <p className="text-gray-500 text-sm">{t('sf.subtitle')}</p>
          </div>
          <UsageBadge />
        </div>
      </section>

      <div className="max-w-5xl mx-auto px-4 pb-16 pt-4">
        <div className="tab-bar mb-6">
          <button className={`tab-btn ${tab === 'generator' ? 'active' : ''}`} onClick={() => setTab('generator')}>
            <Icon name="code" /> {t('sf.tab.generator')}
          </button>
          <button className={`tab-btn ${tab === 'converter' ? 'active' : ''}`} onClick={() => setTab('converter')}>
            <Icon name="convert" /> {t('sf.tab.converter')}
          </button>
          <button className={`tab-btn ${tab === 'history' ? 'active' : ''}`} onClick={() => setTab('history')}>
            <Icon name="history" /> {t('sf.tab.history')}
          </button>
        </div>

        {tab === 'generator' && (
          <GeneratorTab
            busy={script.busy}
            startedAt={script.startedAt}
            error={script.error}
            result={script.result}
            generationId={script.generationId}
            antiTamper={script.antiTamper}
            liveText={script.liveText}
            liveFile={script.liveFile}
            liveTier={script.tier}
            onSubmit={onGenerateScript}
            panelRef={scriptPanelRef}
            prefill={prefillRef.current}
            tiers={tiers}
          />
        )}

        {tab === 'converter' && (
          <ConverterTab
            busy={convert.busy}
            startedAt={convert.startedAt}
            error={convert.error}
            result={convert.result}
            liveText={convert.liveText}
            liveFile={convert.liveFile}
            liveTier={convert.tier}
            streaming={convert.streaming}
            onSubmit={onConvert}
            onSubmitZip={onConvertZip}
            panelRef={convertPanelRef}
            tiers={tiers}
          />
        )}

        {tab === 'history' && (
          <HistoryTab
            token={token}
            loading={historyLoading}
            items={history}
            onRefresh={loadHistory}
            onOpen={openHistoryItem}
            onLoginClick={() => setModalMode('login')}
            tiers={tiers}
          />
        )}
      </div>

      <AuthModal
        mode={modalMode}
        onClose={() => setModalMode(null)}
        onSwitchMode={setModalMode}
      />
      <UpgradeModal
        open={upgradeOpen}
        onClose={() => setUpgradeOpen(false)}
      />
    </>
  );
}

/* ─────────────────────────────────────── Generator Tab ─────────── */

function GeneratorTab({
  busy,
  startedAt,
  error,
  result,
  generationId,
  antiTamper,
  liveText,
  liveFile,
  liveTier,
  onSubmit,
  panelRef,
  prefill,
  tiers,
}: {
  busy: boolean;
  startedAt: number | null;
  error: string | null;
  result: ScriptOutput | null;
  generationId: number | null;
  antiTamper: boolean;
  liveText: string;
  liveFile: LiveFile | null;
  liveTier: string;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  panelRef: React.RefObject<HTMLDivElement>;
  prefill?: { description: string; framework: string } | null;
  tiers: ModelTiers;
}) {
  const { show } = useToast();
  const t = useT();
  const { credits } = useCredits();
  const creds = credits ?? 0;
  const [tierChoice, setTier] = useState(liveTier);
  const tier = tiers[tierChoice] ? tierChoice : (tiers.standard ? 'standard' : Object.keys(tiers)[0]);
  const cost = tiers[tier]?.credits ?? 1;
  // Each tier needs its full price up front, including RPForge 2.0 (6 credits).
  const insufficient = creds < cost;
  const [activeFileIdx, setActiveFileIdx] = useState(0);
  // Bulgarian in, English out: show the user that their Cyrillic request will
  // be translated before it reaches the model (the code still comes back in
  // English either way).
  const [bgInput, setBgInput] = useState(hasCyrillic(prefill?.description || ''));

  const tierOrder = ['standard', 'advanced', 'pro'];
  const tierEntries = Object.entries(tiers).sort(
    (a, b) => ((tierOrder.indexOf(a[0]) + 1) || 99) - ((tierOrder.indexOf(b[0]) + 1) || 99),
  );
  const resultTierLabel = tierLabelForModel(tiers, result?.model);
  // Show the output panel (and collapse the form to a compact column) only once
  // there's something to show; before that the form goes full-width.
  const showPanel = busy || !!result || !!error;

  useEffect(() => { setActiveFileIdx(0); }, [result]);

  async function copyFile(idx: number) {
    const f = result?.files?.[idx];
    if (!f) return;
    try { await copyToClipboard(f.content); show('Copied!', 'success'); }
    catch { show('Copy failed', 'error'); }
  }

  async function copyAll() {
    if (!result?.files?.length) return;
    const all = result.files.map((f) => `-- === ${f.name} ===\n${f.content}`).join('\n\n');
    try { await copyToClipboard(all); show('All files copied!', 'success'); }
    catch { show('Copy failed', 'error'); }
  }

  function downloadOne(idx: number) {
    const f = result?.files?.[idx];
    if (!f) return;
    const blob = new Blob([f.content], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = f.name; a.click();
    URL.revokeObjectURL(url);
    show(`Downloaded ${f.name}`, 'success');
  }

  async function downloadZip() {
    if (!result?.files?.length) return;
    const folder = safeFilename(result.title || 'rpforge_script');
    const zip = new JSZip();
    const dir = zip.folder(folder)!;
    result.files.forEach((f) => dir.file(f.name, f.content));
    const blob = await zip.generateAsync({ type: 'blob' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = `${folder}.zip`; a.click();
    URL.revokeObjectURL(url);
    show('ZIP downloaded!', 'success');
  }

  return (
    <div className={showPanel ? 'grid lg:grid-cols-[380px_minmax(0,1fr)] gap-6 items-start' : ''}>
      <div className={`min-w-0 bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-4 sm:p-6 ${showPanel ? '' : 'max-w-4xl mx-auto'}`}>
        <div className="flex items-center gap-2 mb-5">
          <span className="text-2xl"><Icon name="code" /></span>
          <div>
            <h2 className="font-bold text-white">{t('sf.generator.heading')}</h2>
            <p className="text-gray-500 text-xs">{t('sf.generator.sub')}</p>
          </div>
        </div>

        <form onSubmit={onSubmit} className="space-y-5">
          {/* Controls sit beside the description while there's no result, then
              stack into the compact left column once the output panel appears. */}
          <div className={showPanel ? 'space-y-5' : 'grid gap-6 sm:grid-cols-2'}>
            <div className="space-y-5">
              <div>
                <label className="field-label">{t('sf.field.framework')}</label>
                <div className="segmented">
                  {(['QBCore', 'ESX', 'Qbox', 'Standalone'] as Framework[]).map((fw, i) => (
                    <label key={fw} className="min-w-0">
                      <input
                        type="radio"
                        name="framework"
                        value={fw}
                        defaultChecked={prefill ? fw === prefill.framework : i === 0}
                        className="peer sr-only"
                        required
                      />
                      <span className="segmented-opt">{fw}</span>
                    </label>
                  ))}
                </div>
              </div>

              <fieldset disabled={busy} aria-describedby="model-description">
                <legend className="field-label">{t('sf.field.model')}</legend>
                <div className="segmented">
                  {tierEntries.map(([key, option]) => (
                    <label
                      key={key}
                      className={`min-w-0 ${key === 'pro' ? 'col-span-2' : ''}`}
                      title={t(`sf.model.${key}.description`, t('sf.model.unknown.description'))}
                    >
                      <input
                        type="radio"
                        name="model"
                        value={key}
                        checked={tier === key}
                        onChange={() => setTier(key)}
                        className="peer sr-only"
                      />
                      <span className="segmented-opt flex-wrap gap-x-1.5 gap-y-1 peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-orange-400 peer-disabled:cursor-wait">
                        <span>{option.label}</span>
                        <span className="font-normal">· {option.credits} {option.credits === 1 ? t('common.credit') : t('common.credits')}</span>
                        {key === 'pro' && <span className="rounded border border-current/30 px-1.5 py-0.5 text-[10px] uppercase tracking-wide">{t('sf.model.new')}</span>}
                      </span>
                    </label>
                  ))}
                </div>
                <p id="model-description" className="text-gray-500 text-xs mt-1.5" aria-live="polite">
                  {t(`sf.model.${tier}.description`, t('sf.model.unknown.description'))}
                </p>
              </fieldset>

              <div>
                <label className="field-label">
                  {t('sf.field.features')} <span className="text-gray-600 font-normal normal-case">{t('common.optional')}</span>
                </label>
                <div className="flex flex-wrap gap-2">
                  {FEATURES.map((f) => (
                    <label key={f.value} className="cursor-pointer">
                      <input type="checkbox" name="features" value={f.value} className="peer sr-only" />
                      <span className="inline-block rounded-full border border-white/[0.14] px-3 py-1.5 text-xs text-gray-400 transition-all hover:border-white/30 peer-checked:bg-orange-500/15 peer-checked:border-orange-500 peer-checked:text-orange-300">
                        {t(f.key)}
                      </span>
                    </label>
                  ))}
                  <label
                    title="Randomised event names + server-side rate limiting to prevent mods from intercepting triggers"
                    className="cursor-pointer"
                  >
                    <input type="checkbox" name="features" value={ANTI_TAMPER_VALUE} className="peer sr-only" />
                    <span className="inline-flex items-center gap-1 rounded-full border border-white/[0.14] px-3 py-1.5 text-xs text-gray-400 transition-all hover:border-white/30 peer-checked:bg-emerald-500/15 peer-checked:border-emerald-500 peer-checked:text-emerald-300">
                      <Icon name="shield" /> {t('sf.feature.antiTamper')}
                    </span>
                  </label>
                </div>
              </div>
            </div>

            <div className="flex flex-col">
              <label className="field-label">{t('sf.field.description')}</label>
              <textarea
                name="description"
                className="input-dark flex-1"
                rows={showPanel ? 6 : 12}
                required
                maxLength={4000}
                defaultValue={prefill?.description || undefined}
                onChange={(e) => setBgInput(hasCyrillic(e.target.value))}
                placeholder={t('sf.placeholder.description')}
              />
              <p className="text-gray-600 text-xs mt-1">{t('sf.hint.moreDetail')}</p>
              {bgInput && (
                <p className="text-amber-400/90 text-xs mt-1"><Icon name="language" /> {t('sf.bg.notice')}</p>
              )}
            </div>
          </div>

          <button type="submit" disabled={busy || insufficient} className="btn-primary w-full justify-center">
            {busy
              ? t('sf.btn.generating')
              : insufficient
                ? <><Icon name="credits" />{` ${t('sf.btn.insufficient')}`}</>
                : <><Icon name="code" />{` ${t('sf.btn.generate')} (${cost} ${cost === 1 ? t('common.credit') : t('common.credits')})`}</>}
          </button>
          <p className="text-gray-600 text-xs text-center">
            {insufficient
              ? <>
                  {t('sf.cost.short')
                    .replace('{n}', String(cost))
                    .replace('{credits}', cost === 1 ? t('common.credit') : t('common.credits'))
                    .replace('{have}', String(creds))}{' '}
                  <Link to="/pricing" className="text-amber-400 hover:underline">{t('sf.cost.buyPack')}</Link>{' '}
                  {tier !== 'standard' && creds >= (tiers.standard?.credits ?? 1) && t('sf.cost.orStandard')}
                </>
              : t('sf.cost.willUse')
                  .replace('{n}', String(cost))
                  .replace('{credits}', cost === 1 ? t('common.credit') : t('common.credits'))}
          </p>
          {!insufficient && (
            <p className="text-gray-500 text-xs text-center">{t('sf.cost.guarantee')}</p>
          )}
        </form>
      </div>

      {showPanel ? (
        <div ref={panelRef} className="min-h-[400px]">
        <AnimatePresence mode="wait">
          {busy && (
            <motion.div
              key="loading"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
            >
              <LiveStreamPanel text={liveText} file={liveFile} startedAt={startedAt} tier={liveTier} />
            </motion.div>
          )}

          {!busy && !result && error && (
            <motion.div
              key="error"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="min-h-[400px] flex flex-col items-center justify-center text-center bg-[#0d0d13] border border-red-500/25 rounded-2xl p-8"
            >
              <div className="w-16 h-16 bg-red-500/10 border border-red-500/25 rounded-xl flex items-center justify-center text-3xl mb-4"><Icon name="warning" /></div>
              <h3 className="text-white font-bold text-lg mb-2 font-display">Generation failed — no RP Forge credits charged</h3>
              <p className="text-gray-500 text-sm max-w-sm break-words">{error}</p>
              <p className="text-emerald-400 text-xs mt-3">
                Your RP Forge credits were not charged. See the failure reason above.
              </p>
              {liveText && (
                <details className="mt-5 w-full text-left">
                  <summary className="cursor-pointer text-amber-300">Incomplete code — review only, not ready to install</summary>
                  <p className="mt-2 text-xs text-gray-400">This draft has not passed validation. Download it before starting another generation or reloading.</p>
                  <button type="button" className="btn-secondary mt-3" onClick={() => {
                    const blob = new Blob(['INCOMPLETE — NOT VALIDATED — DO NOT INSTALL\n\n' + liveText], { type: 'text/plain;charset=utf-8' });
                    const url = URL.createObjectURL(blob);
                    const link = document.createElement('a');
                    link.href = url;
                    link.download = 'scriptforge-incomplete.txt';
                    link.click();
                    setTimeout(() => URL.revokeObjectURL(url), 1000);
                  }}>Download incomplete draft (.txt)</button>
                  <pre className="mt-3 max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-black/30 p-3 text-xs text-gray-300">{liveText}</pre>
                </details>
              )}
            </motion.div>
          )}

          {!busy && result && (
            <motion.div
              key="result"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="space-y-4"
            >
              <div className="bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-5 result-glow" style={{ borderColor: '#f59e0b44', boxShadow: '0 0 0 1px #f59e0b22, 0 4px 24px #f59e0b11' }}>
                <div className="flex items-start justify-between flex-wrap gap-3">
                  <div>
                    <h3 className="text-white font-bold text-lg">{result.title || 'Generated Resource'}</h3>
                    <div className="flex items-center gap-2 mt-1 flex-wrap">
                      {result.framework && (
                        <span className={`fw-badge ${fwClass(result.framework)}`}>{result.framework}</span>
                      )}
                      {resultTierLabel && (
                        <span className="badge badge-amber text-xs" title={result.model || undefined}>
                          {resultTierLabel}
                        </span>
                      )}
                      <span className="text-gray-600 text-xs">
                        {result.files.length} file{result.files.length !== 1 ? 's' : ''}
                      </span>
                      {antiTamper && <span className="badge-antitamper"><Icon name="shield" /> Anti-Tamper</span>}
                      {result.validated && (
                        <span className="badge-validated" title="Passed automated static checks: manifest, natives, framework declarations, file completeness">
                          <Icon name="check" /> Validated
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button onClick={downloadZip} className="btn-ghost text-xs py-1.5 px-3" style={{ color: '#34d399', borderColor: '#10b98133' }}><Icon name="download" /> ZIP</button>
                    <button onClick={copyAll} className="btn-ghost text-xs py-1.5 px-3">Copy All</button>
                    {generationId != null && <DeployButton generationId={generationId} compact />}
                  </div>
                </div>
              </div>

              <div className="bg-[#0d0d0d] border border-[#1e1e1e] rounded-2xl p-4">
                <div className="file-tabs flex gap-1 flex-wrap">
                  {result.files.map((f, i) => (
                    <button
                      key={i}
                      onClick={() => setActiveFileIdx(i)}
                      className={`file-tab ${i === activeFileIdx ? 'active' : ''}`}
                    >
                      {f.name}
                    </button>
                  ))}
                </div>
                <CodeBlock
                  key={activeFileIdx}
                  file={result.files[activeFileIdx]}
                  onCopy={() => copyFile(activeFileIdx)}
                  onDownload={() => downloadOne(activeFileIdx)}
                />
              </div>
            </motion.div>
          )}
        </AnimatePresence>
        </div>
      ) : (
        <div className="max-w-4xl mx-auto mt-4 flex items-center gap-3 rounded-xl border border-white/[0.06] bg-[#0d0d13] px-5 py-3">
          <span className="w-9 h-9 flex-shrink-0 bg-amber-500/10 border border-amber-500/20 rounded-lg flex items-center justify-center text-lg"><Icon name="code" /></span>
          <p className="text-gray-500 text-sm">
            <span className="text-gray-300 font-semibold">{t('sf.banner.filesHere')}</span>{' '}
            {t('sf.banner.filesHereBody')}
          </p>
        </div>
      )}
    </div>
  );
}

function CodeBlock({
  file,
  onCopy,
  onDownload,
}: {
  file?: { name: string; language: string; content: string };
  onCopy: () => void;
  onDownload: () => void;
}) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    if (ref.current && file) {
      ref.current.textContent = file.content;
      ref.current.removeAttribute('data-highlighted');
      try { hljs.highlightElement(ref.current); } catch { /* ignore */ }
    }
  }, [file]);

  if (!file) return null;

  return (
    <div className="code-wrapper" style={{ background: '#111827', border: '1px solid #374151', borderRadius: '0 8px 8px 8px', overflow: 'hidden' }}>
      <div className="code-header" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 14px', background: '#0f172a', borderBottom: '1px solid #1e293b' }}>
        <span style={{ fontSize: '0.7rem', color: '#64748b', fontFamily: 'monospace' }}>{file.name}</span>
        <div style={{ display: 'flex', gap: '6px' }}>
          <button onClick={onDownload} className="btn-download"><Icon name="download" /> Download</button>
          <button onClick={onCopy} className="code-copy-btn">Copy</button>
        </div>
      </div>
      <pre className="hljs-pre">
        <code ref={ref} className={`language-${file.language || 'lua'}`} />
      </pre>
    </div>
  );
}

/* ─────────────────────────────────────── Converter Tab ─────────── */

// Mirrors ai_generator._FILE_BLOCK_RE closely enough for a UI preview count —
// the backend is the source of truth for what actually counts as multi-file.
const FILE_HEADER_RE = /^(?:--|<!--|\/\*|\/\/)?\s*===\s*[^\n=]+\s*===/gm;
function countFileBlocks(text: string): number {
  return (text.match(FILE_HEADER_RE) || []).length;
}

// Same whitelist as zip_extract.ALLOWED_EXTENSIONS — used only for the
// client-side "N files detected" preview before upload; the backend re-checks
// everything server-side regardless.
const ZIP_ALLOWED_EXT = new Set(['lua', 'html', 'css', 'js', 'json', 'md', 'sql', 'cfg']);

async function peekZipFileCount(file: File): Promise<number> {
  const zip = await JSZip.loadAsync(file);
  let n = 0;
  zip.forEach((relPath, entry) => {
    if (entry.dir) return;
    if (relPath.startsWith('__MACOSX/') || relPath.endsWith('.DS_Store')) return;
    const ext = relPath.includes('.') ? relPath.split('.').pop()!.toLowerCase() : '';
    if (ZIP_ALLOWED_EXT.has(ext)) n += 1;
  });
  return n;
}

function ConverterTab({
  busy,
  startedAt,
  error,
  result,
  liveText,
  liveFile,
  liveTier,
  streaming,
  onSubmit,
  onSubmitZip,
  panelRef,
  tiers,
}: {
  busy: boolean;
  startedAt: number | null;
  error: string | null;
  result: ConvertOutput | null;
  liveText: string;
  liveFile: LiveFile | null;
  liveTier: string;
  streaming: boolean;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  onSubmitZip: (file: File, from_framework: string, to_framework: string) => void;
  panelRef: React.RefObject<HTMLDivElement>;
  tiers: ModelTiers;
}) {
  const { show } = useToast();
  const t = useT();
  const { credits } = useCredits();
  const creds = credits ?? 0;
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [mode, setMode] = useState<'paste' | 'zip'>('paste');
  const [code, setCode] = useState('');
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [zipFileCount, setZipFileCount] = useState<number | null>(null);
  const [zipError, setZipError] = useState<string | null>(null);
  const [activeFileIdx, setActiveFileIdx] = useState(0);
  const zipElapsed = useElapsedSeconds(startedAt);

  useEffect(() => { setActiveFileIdx(0); }, [result]);

  const pasteFileCount = countFileBlocks(code);
  const detectedFileCount = mode === 'zip' ? (zipFileCount ?? 0) : pasteFileCount;
  const isMulti = mode === 'zip' ? (zipFileCount ?? 0) >= 2 : pasteFileCount >= 2;
  const tierKey = isMulti ? 'advanced' : 'standard';
  const cost = tiers[tierKey]?.credits ?? (isMulti ? 4 : 1);
  const insufficient = creds < cost;
  const resultTierLabel = tierLabelForModel(tiers, result?.model);

  async function onZipSelected(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0] || null;
    setZipFile(f);
    setZipFileCount(null);
    setZipError(null);
    if (!f) return;
    try {
      const n = await peekZipFileCount(f);
      if (n === 0) {
        setZipError('No .lua/.html/.css/.js/.json/.md/.sql/.cfg files found in this zip.');
        setZipFile(null);
        return;
      }
      setZipFileCount(n);
    } catch {
      setZipError('Could not read this zip file.');
      setZipFile(null);
    }
  }

  function handleFormSubmit(e: FormEvent<HTMLFormElement>) {
    if (mode === 'zip') {
      e.preventDefault();
      if (!zipFile || from === to) return;
      onSubmitZip(zipFile, from, to);
      return;
    }
    onSubmit(e);
  }

  async function copyFile(idx: number) {
    const f = result?.files?.[idx];
    if (!f) return;
    try { await copyToClipboard(f.content); show('Copied!', 'success'); }
    catch { show('Copy failed', 'error'); }
  }

  async function copyAll() {
    if (!result?.files?.length) return;
    const all = result.files.map((f) => `-- === ${f.name} ===\n${f.content}`).join('\n\n');
    try { await copyToClipboard(all); show('All files copied!', 'success'); }
    catch { show('Copy failed', 'error'); }
  }

  function downloadOne(idx: number) {
    const f = result?.files?.[idx];
    if (!f) return;
    const blob = new Blob([f.content], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = f.name; a.click();
    URL.revokeObjectURL(url);
    show(`Downloaded ${f.name}`, 'success');
  }

  async function downloadZip() {
    if (!result?.files?.length) return;
    const folder = safeFilename(result.title || `${result.from_framework}_to_${result.to_framework}`);
    const zip = new JSZip();
    const dir = zip.folder(folder)!;
    result.files.forEach((f) => dir.file(f.name, f.content));
    const blob = await zip.generateAsync({ type: 'blob' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = `${folder}.zip`; a.click();
    URL.revokeObjectURL(url);
    show('ZIP downloaded!', 'success');
  }

  return (
    <div className="grid lg:grid-cols-[380px_minmax(0,1fr)] gap-6 items-start">
      <div className="min-w-0 bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-4 sm:p-6">
        <div className="flex items-center gap-2 mb-5">
          <span className="text-2xl"><Icon name="convert" /></span>
          <div>
            <h2 className="font-bold text-white">{t('sf.converter.heading')}</h2>
            <p className="text-gray-500 text-xs">{t('sf.converter.sub')}</p>
          </div>
        </div>

        <form onSubmit={handleFormSubmit} className="space-y-4">
          <div className="grid grid-cols-1 xs:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-2">
            <div>
              <label className="field-label">{t('sf.converter.from')}</label>
              <select
                name="from_framework"
                value={from}
                onChange={(e) => setFrom(e.target.value)}
                className="input-dark"
                required
              >
                <option value="" disabled>Select…</option>
                <option>ESX</option>
                <option>QBCore</option>
                <option>Qbox</option>
                <option>Standalone</option>
              </select>
            </div>
            <div className="text-gray-500 xs:mt-5 text-lg text-center leading-none">
              <span className="xs:hidden">↓</span>
              <span className="hidden xs:inline">→</span>
            </div>
            <div>
              <label className="field-label">{t('sf.converter.to')}</label>
              <select
                name="to_framework"
                value={to}
                onChange={(e) => setTo(e.target.value)}
                className="input-dark"
                required
              >
                <option value="" disabled>Select…</option>
                <option>ESX</option>
                <option>QBCore</option>
                <option>Qbox</option>
                <option>Standalone</option>
              </select>
            </div>
          </div>
          {from && to && from === to && (
            <p className="text-red-400 text-xs">{t('sf.converter.sameFramework')}</p>
          )}

          <div>
            <label className="field-label">{t('sf.converter.input')}</label>
            <div className="segmented">
              {(['paste', 'zip'] as const).map((m) => (
                <label key={m} className="min-w-0">
                  <input
                    type="radio"
                    name="convert_mode"
                    value={m}
                    checked={mode === m}
                    onChange={() => setMode(m)}
                    className="peer sr-only"
                  />
                  <span className="segmented-opt gap-1.5">{m === 'paste' ? <><Icon name="clipboard" /> Paste</> : <><Icon name="archive" /> Upload .zip</>}</span>
                </label>
              ))}
            </div>
          </div>

          {mode === 'paste' ? (
            <div>
              <label className="field-label">{t('sf.converter.paste')}</label>
              <textarea
                name="code"
                className="input-dark"
                rows={14}
                required
                maxLength={250000}
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder={`Paste a single file…\n\nESX = nil\nTriggerEvent('esx:getSharedObject', function(obj) ESX = obj end)\n\n…or a whole resource — paste a full ScriptForge generation straight back in, delimited files and all:\n\n-- === fxmanifest.lua ===\n...\n\n-- === server.lua ===\n...`}
              />
              {pasteFileCount >= 2 && (
                <p className="text-amber-400 text-xs mt-1.5"><Icon name="files" /> {pasteFileCount} files detected — whole-resource conversion</p>
              )}
            </div>
          ) : (
            <div>
              <label className="field-label">{t('sf.converter.upload')}</label>
              <input
                type="file"
                accept=".zip"
                onChange={onZipSelected}
                className="input-dark file:mr-3 file:py-1.5 file:px-3 file:rounded-md file:border-0 file:bg-orange-500/15 file:text-orange-300 file:text-xs file:font-semibold"
              />
              {zipError && <p className="text-red-400 text-xs mt-1.5">{zipError}</p>}
              {zipFile && zipFileCount != null && !zipError && (
                <p className="text-amber-400 text-xs mt-1.5">
                  <Icon name="files" /> {zipFileCount} file{zipFileCount !== 1 ? 's' : ''} detected in {zipFile.name}
                </p>
              )}
              <p className="text-gray-600 text-xs mt-1">
                .lua .html .css .js .json .md .sql .cfg only — up to 15MB, extracted server-side.
              </p>
            </div>
          )}

          <button
            type="submit"
            disabled={busy || insufficient || (mode === 'zip' && !zipFile) || (!!from && !!to && from === to)}
            className="btn-primary w-full justify-center mt-2"
          >
            {busy
              ? t('sf.btn.converting')
              : insufficient
                ? <><Icon name="credits" />{` ${t('sf.btn.insufficient')}`}</>
                : <><Icon name="convert" />{` ${t('sf.btn.convert')} (${cost} ${cost === 1 ? t('common.credit') : t('common.credits')})`}</>}
          </button>
          <p className="text-gray-600 text-xs mt-2 text-center">
            {insufficient
              ? <>This conversion needs {cost} credit{cost !== 1 ? 's' : ''}; you have {creds} — <Link to="/pricing" className="text-amber-400 hover:underline">buy a pack</Link>.</>
              : isMulti
                ? <>Whole-resource conversion ({detectedFileCount} files) uses the Advanced tier — {cost} credits, one charge.</>
                : <>This conversion will use {cost} credit{cost !== 1 ? 's' : ''}.</>}
          </p>
          {!insufficient && (
            <p className="text-gray-500 text-xs mt-1 text-center">{t('sf.cost.guarantee')}</p>
          )}
        </form>
      </div>

      <div ref={panelRef} className="min-h-[400px]">
        <AnimatePresence mode="wait">
          {busy && streaming && (
            <motion.div
              key="loading-stream"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
            >
              <LiveStreamPanel text={liveText} file={liveFile} startedAt={startedAt} tier={liveTier} />
            </motion.div>
          )}

          {busy && !streaming && (
            <motion.div
              key="loading-zip"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="min-h-[400px] flex flex-col items-center justify-center bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-8 text-center"
            >
              <div className="mb-6"><Spinner /></div>
              <p className="text-amber-400 font-semibold text-sm">Extracting and converting resource…</p>
              <p className="text-xs mt-2 font-mono text-gray-500">{formatClock(zipElapsed)}</p>
              <p className="text-gray-600 text-xs mt-2">Zip uploads convert in one pass — larger resources can take a couple of minutes.</p>
            </motion.div>
          )}

          {!busy && !result && error && (
            <motion.div
              key="error"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="min-h-[400px] flex flex-col items-center justify-center text-center bg-[#0d0d13] border border-red-500/25 rounded-2xl p-8"
            >
              <div className="w-16 h-16 bg-red-500/10 border border-red-500/25 rounded-xl flex items-center justify-center text-3xl mb-4"><Icon name="warning" /></div>
              <h3 className="text-white font-bold text-lg mb-2 font-display">Conversion failed — no credit charged</h3>
              <p className="text-gray-500 text-sm max-w-sm break-words">{error}</p>
              <p className="text-emerald-400 text-xs mt-3">
                Your balance is untouched — adjust the input and try again.
              </p>
            </motion.div>
          )}

          {!busy && !result && !error && (
            <motion.div
              key="empty"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="min-h-[400px] flex flex-col items-center justify-center text-center bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-8"
            >
              <div className="w-16 h-16 bg-amber-500/10 border border-amber-500/20 rounded-xl flex items-center justify-center text-3xl mb-4"><Icon name="convert" /></div>
              <h3 className="text-white font-bold text-lg mb-2 font-display">Converted files will appear here</h3>
              <p className="text-gray-500 text-sm max-w-xs">Paste a script (or a whole resource), or upload a .zip — pick the source and target frameworks, and click Convert.</p>
            </motion.div>
          )}

          {!busy && result && (
            <motion.div
              key="result"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="space-y-4"
            >
              <div className="bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-5 result-glow" style={{ borderColor: '#f59e0b44', boxShadow: '0 0 0 1px #f59e0b22, 0 4px 24px #f59e0b11' }}>
                <div className="flex items-start justify-between flex-wrap gap-3">
                  <div>
                    <h3 className="text-white font-bold text-lg">Converted Resource</h3>
                    <div className="flex items-center gap-2 mt-1 flex-wrap">
                      <span className={`fw-badge ${fwClass(result.from_framework)}`}>{result.from_framework}</span>
                      <span className="text-gray-500 text-xs">→</span>
                      <span className={`fw-badge ${fwClass(result.to_framework)}`}>{result.to_framework}</span>
                      {resultTierLabel && (
                        <span className="badge badge-amber text-xs" title={result.model || undefined}>
                          {resultTierLabel}
                        </span>
                      )}
                      <span className="text-gray-600 text-xs">
                        {result.files.length} file{result.files.length !== 1 ? 's' : ''}
                      </span>
                      {result.validated && (
                        <span className="badge-validated" title="Passed automated static checks: manifest, natives, framework declarations, file completeness">
                          <Icon name="check" /> Validated
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button onClick={downloadZip} className="btn-ghost text-xs py-1.5 px-3" style={{ color: '#34d399', borderColor: '#10b98133' }}><Icon name="download" /> ZIP</button>
                    <button onClick={copyAll} className="btn-ghost text-xs py-1.5 px-3">Copy All</button>
                  </div>
                </div>
              </div>

              <div className="bg-[#0d0d0d] border border-[#1e1e1e] rounded-2xl p-4">
                <div className="file-tabs flex gap-1 flex-wrap">
                  {result.files.map((f, i) => (
                    <button
                      key={i}
                      onClick={() => setActiveFileIdx(i)}
                      className={`file-tab ${i === activeFileIdx ? 'active' : ''}`}
                    >
                      {f.name}
                    </button>
                  ))}
                </div>
                <CodeBlock
                  key={activeFileIdx}
                  file={result.files[activeFileIdx]}
                  onCopy={() => copyFile(activeFileIdx)}
                  onDownload={() => downloadOne(activeFileIdx)}
                />
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}

/* ─────────────────────────────────────── History Tab ─────────── */

function HistoryTab({
  token,
  loading,
  items,
  onRefresh,
  onOpen,
  onLoginClick,
  tiers,
}: {
  token: string | null;
  loading: boolean;
  items: Generation<any>[] | null;
  onRefresh: () => void;
  onOpen: (g: Generation<any>) => void;
  onLoginClick: () => void;
  tiers: ModelTiers;
}) {
  const t = useT();
  return (
    <div className="bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-6">
      <div className="flex items-center justify-between flex-wrap gap-3 mb-5">
        <div className="flex items-center gap-2">
          <span className="text-2xl"><Icon name="history" /></span>
          <div>
            <h2 className="font-bold text-white">Your Script History</h2>
            <p className="text-gray-500 text-xs">
              Every script &amp; conversion you've generated — click to re-open
            </p>
          </div>
        </div>
        {token && (
          <button onClick={onRefresh} className="btn-ghost text-xs py-1.5 px-3">↻ Refresh</button>
        )}
      </div>

      {!token && (
        <div className="text-center py-10">
          <div className="w-14 h-14 mx-auto bg-amber-500/10 border border-amber-500/20 rounded-xl flex items-center justify-center text-2xl mb-3"><Icon name="lock" /></div>
          <p className="text-gray-400 text-sm font-semibold">{t('sf.history.locked')}</p>
          <button onClick={onLoginClick} className="btn-primary mt-4 py-2 px-5 text-sm">{t('nav.login')}</button>
        </div>
      )}

      {token && loading && (
        <div className="flex flex-col items-center py-10">
          <div className="mb-4"><Spinner size={32} /></div>
          <p className="text-gray-500 text-sm">{t('dash.loading')}</p>
        </div>
      )}

      {token && !loading && items && items.length === 0 && (
        <div className="text-center py-10">
          <div className="w-14 h-14 mx-auto bg-amber-500/10 border border-amber-500/20 rounded-xl flex items-center justify-center text-2xl mb-3"><Icon name="inbox" /></div>
          <p className="text-gray-400 text-sm font-semibold">{t('sf.history.empty')}</p>
          <p className="text-gray-600 text-xs mt-1">Generate or convert a script — it'll show up here.</p>
        </div>
      )}

      {token && !loading && items && items.length > 0 && (
        <div className="space-y-2">
          {items.map((g, i) => (
            <HistoryRow key={g.id ?? i} gen={g} onOpen={() => onOpen(g)} tiers={tiers} />
          ))}
        </div>
      )}
    </div>
  );
}

function HistoryRow({ gen, onOpen, tiers }: { gen: Generation<any>; onOpen: () => void; tiers: ModelTiers }) {
  const failed = !gen.output;
  const isScript = gen.type === 'script';
  const out = gen.output || {};
  // Prefer the model recorded on the row; fall back to the one echoed in output.
  const tierLabel =
    (gen.tier && tiers[gen.tier]?.label) ||
    tierLabelForModel(tiers, gen.model || (out as any)?.model);

  let title: string;
  let badges: React.ReactNode = null;

  if (failed) {
    title = isScript ? 'Script (failed)' : 'Conversion (failed)';
  } else if (isScript) {
    title = out.title || 'Untitled Script';
    const fw = out.framework || gen.input_params?.framework;
    if (fw) badges = <span className={`fw-badge ${fwClass(fw)}`}>{fw}</span>;
  } else {
    const f = out.from_framework || gen.input_params?.from_framework || '?';
    const t = out.to_framework || gen.input_params?.to_framework || '?';
    title = `${f} → ${t} conversion`;
    badges = (
      <>
        <span className={`fw-badge ${fwClass(f)}`}>{f}</span>
        <span className="text-gray-600 text-xs">→</span>
        <span className={`fw-badge ${fwClass(t)}`}>{t}</span>
      </>
    );
  }

  const kindClass = failed
    ? 'history-kind-failed'
    : isScript
      ? 'history-kind-script'
      : 'history-kind-convert';
  const kindLabel = failed ? 'Failed' : isScript ? 'Script' : 'Convert';

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="history-item"
      onClick={onOpen}
    >
      <div style={{ minWidth: 0, flex: 1 }}>
        <div className="history-title">{title}</div>
        <div className="history-meta">
          <span className={`history-kind ${kindClass}`}>{kindLabel}</span>
          {badges}
          {tierLabel && (
            <span className="badge badge-amber text-xs" title={gen.model || undefined}>{tierLabel}</span>
          )}
          <span className="history-date">{formatFullDate(gen.created_at)}</span>
        </div>
      </div>
      <button className="history-open">Open →</button>
    </motion.div>
  );
}
