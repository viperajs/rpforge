import { FormEvent, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import hljs from 'highlight.js/lib/core';
import lua from 'highlight.js/lib/languages/lua';
import markdown from 'highlight.js/lib/languages/markdown';
import JSZip from 'jszip';
import { apiFetch } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useToast } from '../lib/toast';
import { useGeneration } from '../lib/generation';
import AuthModal from '../components/AuthModal';
import UpgradeModal from '../components/UpgradeModal';
import UsageBadge from '../components/UsageBadge';
import { useCredits } from '../lib/credits';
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
type Framework = 'QBCore' | 'ESX' | 'Qbox' | 'Standalone';

// Fallback tier catalog so the selector renders even before /models/tiers loads
// (or if it fails). The backend is the source of truth once fetched.
const DEFAULT_TIERS: ModelTiers = {
  standard: { credits: 1, label: 'Standard', model: 'claude-sonnet-4-6' },
  advanced: { credits: 4, label: 'Advanced', model: 'claude-opus-4-8' },
};

/** Friendly tier label for a stored Anthropic model id (history/result badges). */
function tierLabelForModel(tiers: ModelTiers, model?: string | null): string | null {
  if (!model) return null;
  for (const t of Object.values(tiers)) if (t.model === model) return t.label;
  return null;
}

const FEATURES: { value: string; label: string; full: boolean }[] = [
  { value: 'progress bar',  label: 'Progress Bar',  full: false },
  { value: 'police alert',  label: 'Police Alert',  full: false },
  { value: 'NUI menu',      label: 'NUI Menu',      full: false },
  { value: 'MySQL database',label: 'MySQL / DB',    full: false },
  { value: 'job check',     label: 'Job Check',     full: false },
  { value: 'item system',   label: 'Item System',   full: false },
];

const ANTI_TAMPER_VALUE =
  'anti-tamper protection with randomised event names and server-side rate limiting';

const SCRIPT_STAGES: { file: string; label: string; until: number }[] = [
  { file: 'fxmanifest.lua', label: 'Writing resource manifest',  until: 8 },
  { file: 'config.lua',     label: 'Drafting configuration',     until: 18 },
  { file: 'server.lua',     label: 'Writing server-side logic',  until: 38 },
  { file: 'client.lua',     label: 'Writing client-side code',   until: 55 },
  { file: 'INSTALLATION',   label: 'Finalising install notes',   until: Number.POSITIVE_INFINITY },
];

const CONVERT_STAGES: { label: string; until: number }[] = [
  { label: 'Parsing source script',        until: 4 },
  { label: 'Translating framework calls',  until: 12 },
  { label: 'Rewriting notifications & DB', until: 20 },
  { label: 'Summarising changes',          until: Number.POSITIVE_INFINITY },
];

/** Seconds since `startedAt`. Anchored to the store's timestamp so the clock
 *  and progress stage survive the page unmounting mid-generation. */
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

function ScriptProgress({ startedAt }: { startedAt: number | null }) {
  const elapsed = useElapsedSeconds(startedAt);
  const stage   = SCRIPT_STAGES.find((s) => elapsed < s.until) ?? SCRIPT_STAGES[SCRIPT_STAGES.length - 1];
  return (
    <>
      <p className="text-amber-400 font-semibold text-sm">{stage.label}…</p>
      <p className="text-xs mt-2 font-mono">
        <span className="text-amber-500">{stage.file}</span>
        <span className="text-gray-600 ml-3">{formatClock(elapsed)}</span>
      </p>
      
    </>
  );
}

function ConvertProgress({ startedAt }: { startedAt: number | null }) {
  const elapsed = useElapsedSeconds(startedAt);
  const stage   = CONVERT_STAGES.find((s) => elapsed < s.until) ?? CONVERT_STAGES[CONVERT_STAGES.length - 1];
  return (
    <>
      <p className="text-amber-400 font-semibold text-sm">{stage.label}…</p>
      <p className="text-xs mt-2 font-mono text-gray-500">{formatClock(elapsed)}</p>
      <p className="text-gray-600 text-xs mt-2">Usually takes 10–30 seconds</p>
    </>
  );
}

export default function ScriptForge() {
  const { token } = useAuth();
  const { show } = useToast();
  const {
    script, convert,
    startScript, startConvert,
    showScriptResult, showConvertResult,
    upgradeNeeded, clearUpgradeNeeded,
    pendingScriptPrompt, clearPendingScriptPrompt,
  } = useGeneration();
  const [tab, setTab] = useState<Tab>('generator');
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

    startConvert({ code, from_framework, to_framework });
  }

  function openHistoryItem(gen: Generation<any>) {
    if (!gen.output) {
      show('This generation failed — no output stored', 'error');
      return;
    }
    if (gen.type === 'script') {
      const feats = (gen.input_params?.features || '').toLowerCase();
      showScriptResult(gen.output as ScriptOutput, feats.includes('anti-tamper'));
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
      <section className="pt-12 pb-8 px-4">
        <div className="max-w-5xl mx-auto flex items-center justify-between flex-wrap gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="text-2xl">⚙️</span>
              <h1 className="text-3xl font-black font-display">ScriptForge</h1>
              <span className="badge badge-amber">AI</span>
            </div>
            <p className="text-gray-500 text-sm">Generate complete FiveM resources or convert between QBCore, ESX, Qbox &amp; Standalone.</p>
          </div>
          <UsageBadge />
        </div>
      </section>

      <div className="max-w-5xl mx-auto px-4 pb-16 pt-4">
        <div className="tab-bar mb-6">
          <button className={`tab-btn ${tab === 'generator' ? 'active' : ''}`} onClick={() => setTab('generator')}>
            🛠 Script Generator
          </button>
          <button className={`tab-btn ${tab === 'converter' ? 'active' : ''}`} onClick={() => setTab('converter')}>
            🔄 Framework Converter
          </button>
          <button className={`tab-btn ${tab === 'history' ? 'active' : ''}`} onClick={() => setTab('history')}>
            📚 History
          </button>
        </div>

        {tab === 'generator' && (
          <GeneratorTab
            busy={script.busy}
            startedAt={script.startedAt}
            error={script.error}
            result={script.result}
            antiTamper={script.antiTamper}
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
            onSubmit={onConvert}
            panelRef={convertPanelRef}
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
  antiTamper,
  onSubmit,
  panelRef,
  prefill,
  tiers,
}: {
  busy: boolean;
  startedAt: number | null;
  error: string | null;
  result: ScriptOutput | null;
  antiTamper: boolean;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  panelRef: React.RefObject<HTMLDivElement>;
  prefill?: { description: string; framework: string } | null;
  tiers: ModelTiers;
}) {
  const { show } = useToast();
  const { credits } = useCredits();
  const creds = credits ?? 0;
  const [tier, setTier] = useState('standard');
  const cost = tiers[tier]?.credits ?? 1;
  // Advanced (4 credits) needs its full price up front, so gate on the tier cost.
  const insufficient = creds < cost;
  const [activeFileIdx, setActiveFileIdx] = useState(0);

  // Standard first, Advanced second, any future tiers after.
  const tierOrder = ['standard', 'advanced'];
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
    <div className={showPanel ? 'grid lg:grid-cols-[380px_1fr] gap-6 items-start' : ''}>
      <div className={`bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-6 ${showPanel ? '' : 'max-w-4xl mx-auto'}`}>
        <div className="flex items-center gap-2 mb-5">
          <span className="text-2xl">🛠</span>
          <div>
            <h2 className="font-bold text-white">Script Generator</h2>
            <p className="text-gray-500 text-xs">Describe your script — get a full resource</p>
          </div>
        </div>

        <form onSubmit={onSubmit} className="space-y-5">
          {/* Controls sit beside the description while there's no result, then
              stack into the compact left column once the output panel appears. */}
          <div className={showPanel ? 'space-y-5' : 'grid gap-6 sm:grid-cols-2'}>
            <div className="space-y-5">
              <div>
                <label className="field-label">Framework</label>
                <div className="flex gap-1 p-1 rounded-lg bg-[#13131a] border border-white/[0.1]">
                  {(['QBCore', 'ESX', 'Qbox', 'Standalone'] as Framework[]).map((fw, i) => (
                    <label key={fw} className="flex-1 min-w-0">
                      <input
                        type="radio"
                        name="framework"
                        value={fw}
                        defaultChecked={prefill ? fw === prefill.framework : i === 0}
                        className="peer sr-only"
                        required
                      />
                      <span className="block text-center whitespace-nowrap rounded-md px-2 py-2 text-xs font-semibold text-gray-400 cursor-pointer transition-all hover:text-gray-200 peer-checked:text-white peer-checked:bg-gradient-to-br peer-checked:from-orange-500 peer-checked:to-orange-600 peer-checked:shadow-[0_2px_10px_rgba(249,115,22,0.25)]">
                        {fw}
                      </span>
                    </label>
                  ))}
                </div>
              </div>

              <div>
                <label className="field-label">Model</label>
                <div className="flex gap-1 p-1 rounded-lg bg-[#13131a] border border-white/[0.1]">
                  {tierEntries.map(([key, t]) => (
                    <label
                      key={key}
                      className="flex-1 min-w-0"
                      title={key === 'advanced'
                        ? 'Opus — worth it for complex multi-file resources & NUI-heavy scripts.'
                        : 'Fast, high-quality default for most scripts.'}
                    >
                      <input
                        type="radio"
                        name="model"
                        value={key}
                        checked={tier === key}
                        onChange={() => setTier(key)}
                        className="peer sr-only"
                      />
                      <span className="block text-center whitespace-nowrap rounded-md px-2 py-2 text-xs font-semibold text-gray-400 cursor-pointer transition-all hover:text-gray-200 peer-checked:text-white peer-checked:bg-gradient-to-br peer-checked:from-orange-500 peer-checked:to-orange-600 peer-checked:shadow-[0_2px_10px_rgba(249,115,22,0.25)]">
                        {t.label} · {t.credits} cr
                      </span>
                    </label>
                  ))}
                </div>
                <p className="text-gray-500 text-xs mt-1.5">
                  {tier === 'advanced'
                    ? 'Advanced (Opus) — worth it for complex multi-file resources & NUI-heavy scripts.'
                    : 'Standard (Sonnet) — fast, high-quality default for most scripts.'}
                </p>
              </div>

              <div>
                <label className="field-label">
                  Features <span className="text-gray-600 font-normal normal-case">(optional)</span>
                </label>
                <div className="flex flex-wrap gap-2">
                  {FEATURES.map((f) => (
                    <label key={f.value} className="cursor-pointer">
                      <input type="checkbox" name="features" value={f.value} className="peer sr-only" />
                      <span className="inline-block rounded-full border border-white/[0.14] px-3 py-1.5 text-xs text-gray-400 transition-all hover:border-white/30 peer-checked:bg-orange-500/15 peer-checked:border-orange-500 peer-checked:text-orange-300">
                        {f.label}
                      </span>
                    </label>
                  ))}
                  <label
                    title="Randomised event names + server-side rate limiting to prevent mods from intercepting triggers"
                    className="cursor-pointer"
                  >
                    <input type="checkbox" name="features" value={ANTI_TAMPER_VALUE} className="peer sr-only" />
                    <span className="inline-flex items-center gap-1 rounded-full border border-white/[0.14] px-3 py-1.5 text-xs text-gray-400 transition-all hover:border-white/30 peer-checked:bg-emerald-500/15 peer-checked:border-emerald-500 peer-checked:text-emerald-300">
                      🔒 Anti-Tamper Events
                    </span>
                  </label>
                </div>
              </div>
            </div>

            <div className="flex flex-col">
              <label className="field-label">Script Description</label>
              <textarea
                name="description"
                className="input-dark flex-1"
                rows={showPanel ? 6 : 12}
                required
                maxLength={4000}
                defaultValue={prefill?.description || undefined}
                placeholder={`Describe what your script should do. Be specific — include job requirements, trigger key, items used, reward amounts, etc.\n\ne.g. A QBCore drug lab where players with the chemist job craft cocaine. 30 second progress bar. Sends police alert when crafting starts.`}
              />
              <p className="text-gray-600 text-xs mt-1">More detail = better output</p>
            </div>
          </div>

          <button type="submit" disabled={busy || insufficient} className="btn-primary w-full justify-center">
            {busy ? 'Generating…' : insufficient ? '⚡ Insufficient credits' : `⚙️ Generate Script (${cost} credit${cost !== 1 ? 's' : ''})`}
          </button>
          <p className="text-gray-600 text-xs text-center">
            {insufficient
              ? <>This tier needs {cost} credit{cost !== 1 ? 's' : ''}; you have {creds} — <Link to="/pricing" className="text-amber-400 hover:underline">buy a pack</Link> or pick Standard.</>
              : <>This generation will use {cost} credit{cost !== 1 ? 's' : ''}.</>}
          </p>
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
              className="min-h-[400px] flex flex-col items-center justify-center bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-8 text-center"
            >
              <div className="mb-6"><Spinner /></div>
              <ScriptProgress startedAt={startedAt} />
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
              <div className="w-16 h-16 bg-red-500/10 border border-red-500/25 rounded-xl flex items-center justify-center text-3xl mb-4">⚠️</div>
              <h3 className="text-white font-bold text-lg mb-2 font-display">Generation failed — no credit charged</h3>
              <p className="text-gray-500 text-sm max-w-sm break-words">{error}</p>
              <p className="text-emerald-400 text-xs mt-3">
                Your balance is untouched — adjust the description and try again.
              </p>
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
                      {antiTamper && <span className="badge-antitamper">🔒 Anti-Tamper</span>}
                      {result.validated && (
                        <span className="badge-validated" title="Passed automated static checks: manifest, natives, framework declarations, file completeness">
                          ✓ Validated
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button onClick={downloadZip} className="btn-ghost text-xs py-1.5 px-3" style={{ color: '#34d399', borderColor: '#10b98133' }}>⬇ ZIP</button>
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
      ) : (
        <div className="max-w-4xl mx-auto mt-4 flex items-center gap-3 rounded-xl border border-white/[0.06] bg-[#0d0d13] px-5 py-3">
          <span className="w-9 h-9 flex-shrink-0 bg-amber-500/10 border border-amber-500/20 rounded-lg flex items-center justify-center text-lg">⚙️</span>
          <p className="text-gray-500 text-sm">
            <span className="text-gray-300 font-semibold">Your resource files will appear here.</span>{' '}
            Describe your script, pick a framework, and click Generate — you'll get a complete, ready-to-install FiveM resource.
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
          <button onClick={onDownload} className="btn-download">⬇ Download</button>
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

function ConverterTab({
  busy,
  startedAt,
  error,
  result,
  onSubmit,
  panelRef,
}: {
  busy: boolean;
  startedAt: number | null;
  error: string | null;
  result: ConvertOutput | null;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  panelRef: React.RefObject<HTMLDivElement>;
}) {
  const { show } = useToast();
  const { credits } = useCredits();
  const noCredits = credits === 0;
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const codeRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (result && codeRef.current) {
      codeRef.current.textContent = result.converted_code || '';
      codeRef.current.removeAttribute('data-highlighted');
      try { hljs.highlightElement(codeRef.current); } catch { /* ignore */ }
    }
  }, [result]);

  async function copyConverted() {
    if (!result) return;
    try { await copyToClipboard(result.converted_code); show('Copied!', 'success'); }
    catch { show('Copy failed', 'error'); }
  }

  const changesLines = (result?.changes_text || '')
    .split('\n')
    .map((l) => l.replace(/^\d+\.\s*/, '').trim())
    .filter((l) => l.length > 0);

  return (
    <div className="grid lg:grid-cols-[360px_1fr] gap-6 items-start">
      <div className="bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-6">
        <div className="flex items-center gap-2 mb-5">
          <span className="text-2xl">🔄</span>
          <div>
            <h2 className="font-bold text-white">Framework Converter</h2>
            <p className="text-gray-500 text-xs">QBCore ↔ ESX ↔ Qbox ↔ Standalone</p>
          </div>
        </div>

        <form onSubmit={onSubmit} className="space-y-4">
          <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2">
            <div>
              <label className="field-label">From</label>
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
            <div className="text-gray-500 mt-5 text-lg">→</div>
            <div>
              <label className="field-label">To</label>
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
            <p className="text-red-400 text-xs">Source and target must be different.</p>
          )}

          <div>
            <label className="field-label">Paste Your Lua Script</label>
            <textarea
              name="code"
              className="input-dark"
              rows={14}
              required
              maxLength={8000}
              placeholder={`-- Paste your Lua server.lua or client.lua here…\n\nESX = nil\nTriggerEvent('esx:getSharedObject', function(obj) ESX = obj end)`}
            />
          </div>

          <button type="submit" disabled={busy || noCredits} className="btn-primary w-full justify-center mt-2">
            {busy ? 'Converting…' : noCredits ? '⚡ Insufficient credits' : '🔄 Convert Script'}
          </button>
          <p className="text-gray-600 text-xs mt-2 text-center">
            {noCredits
              ? <>You're out of credits — <Link to="/pricing" className="text-amber-400 hover:underline">buy a pack</Link> to keep converting.</>
              : 'This conversion will use 1 credit.'}
          </p>
        </form>
      </div>

      <div ref={panelRef} className="min-h-[400px]">
        <AnimatePresence mode="wait">
          {busy && (
            <motion.div
              key="loading"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="min-h-[400px] flex flex-col items-center justify-center bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-8 text-center"
            >
              <div className="mb-6"><Spinner /></div>
              <ConvertProgress startedAt={startedAt} />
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
              <div className="w-16 h-16 bg-red-500/10 border border-red-500/25 rounded-xl flex items-center justify-center text-3xl mb-4">⚠️</div>
              <h3 className="text-white font-bold text-lg mb-2 font-display">Conversion failed — no credit charged</h3>
              <p className="text-gray-500 text-sm max-w-sm break-words">{error}</p>
              <p className="text-emerald-400 text-xs mt-3">
                Your balance is untouched — adjust the code and try again.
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
              <div className="w-16 h-16 bg-amber-500/10 border border-amber-500/20 rounded-xl flex items-center justify-center text-3xl mb-4">🔄</div>
              <h3 className="text-white font-bold text-lg mb-2 font-display">Converted script will appear here</h3>
              <p className="text-gray-500 text-sm max-w-xs">Paste your script, select source and target frameworks, and click Convert.</p>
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
              <div className="bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-5">
                <div className="flex items-start justify-between flex-wrap gap-3">
                  <div>
                    <h3 className="text-white font-bold text-lg">Converted Script</h3>
                    <div className="flex items-center gap-2 mt-1">
                      <span className={`fw-badge ${fwClass(result.from_framework)}`}>{result.from_framework}</span>
                      <span className="text-gray-500 text-xs">→</span>
                      <span className={`fw-badge ${fwClass(result.to_framework)}`}>{result.to_framework}</span>
                      {result.validated && (
                        <span className="badge-validated" title="Passed automated static checks: manifest, natives, framework declarations, file completeness">
                          ✓ Validated
                        </span>
                      )}
                    </div>
                  </div>
                  <button onClick={copyConverted} className="btn-ghost text-xs py-1.5 px-3">Copy Code</button>
                </div>
              </div>

              <div className="bg-[#0d0d0d] border border-[#1e1e1e] rounded-2xl overflow-hidden">
                <div className="code-header" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 14px', background: '#0f172a', borderBottom: '1px solid #1e293b' }}>
                  <span style={{ fontSize: '0.7rem', color: '#64748b', fontFamily: 'monospace' }}>
                    converted_{(result.to_framework || 'output').toLowerCase()}.lua
                  </span>
                  <button onClick={copyConverted} className="code-copy-btn">Copy</button>
                </div>
                <pre className="hljs-pre">
                  <code ref={codeRef} className="language-lua" />
                </pre>
              </div>

              {changesLines.length > 0 && (
                <div className="bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-5">
                  <h4 className="text-white font-semibold text-sm mb-3">Changes Made</h4>
                  <ul className="changes-list">
                    {changesLines.map((l, i) => (
                      <li key={i}>{l}</li>
                    ))}
                  </ul>
                </div>
              )}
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
  return (
    <div className="bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-6">
      <div className="flex items-center justify-between flex-wrap gap-3 mb-5">
        <div className="flex items-center gap-2">
          <span className="text-2xl">📚</span>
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
          <div className="w-14 h-14 mx-auto bg-amber-500/10 border border-amber-500/20 rounded-xl flex items-center justify-center text-2xl mb-3">🔒</div>
          <p className="text-gray-400 text-sm font-semibold">Log in to see your history</p>
          <button onClick={onLoginClick} className="btn-primary mt-4 py-2 px-5 text-sm">Log In</button>
        </div>
      )}

      {token && loading && (
        <div className="flex flex-col items-center py-10">
          <div className="mb-4"><Spinner size={32} /></div>
          <p className="text-gray-500 text-sm">Loading history…</p>
        </div>
      )}

      {token && !loading && items && items.length === 0 && (
        <div className="text-center py-10">
          <div className="w-14 h-14 mx-auto bg-amber-500/10 border border-amber-500/20 rounded-xl flex items-center justify-center text-2xl mb-3">📭</div>
          <p className="text-gray-400 text-sm font-semibold">No scripts yet</p>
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
