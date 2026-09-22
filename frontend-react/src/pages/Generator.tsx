import Icon from '../components/Icon';
import { FormEvent, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { ApiError, apiFetch } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useToast } from '../lib/toast';
import { useGeneration } from '../lib/generation';
import { notifyCreditsChanged, useCredits } from '../lib/credits';
import { copyToClipboard } from '../lib/format';
import AuthModal from '../components/AuthModal';
import UpgradeModal from '../components/UpgradeModal';
import UsageBadge from '../components/UsageBadge';
import { hasCyrillic, useT } from '../lib/i18n';
import Spinner from '../components/Spinner';

type Framework = 'QBCore' | 'ESX' | 'Qbox' | 'Standalone';

interface ExpandResult {
  prompt: string;
  framework: string;
  idea: string;
  /** DISPLAY-ONLY | ECONOMIC | JOB-GATED | UTILITY — decided server-side before
   *  the model runs, so the user can see which template shaped their prompt. */
  resource_type?: string;
}

const EXAMPLE_IDEAS = [
  'a drug script',
  'gang garage',
  'custom hud',
  'police impound lot',
  'street racing crew system',
  'illegal weapon crafting bench',
];

/**
 * AI Generator — ScriptForge Prompt Builder (since 2026-07-09).
 *
 * Turns a vague script idea into a detailed, high-quality ScriptForge prompt
 * via /generate/expand-prompt (Ollama). Replaced the RP-lore prompt-builder
 * flow; the legacy lore endpoints remain in the API for history compatibility.
 */
export default function Generator() {
  const t = useT();
  const { token, refreshUser } = useAuth();
  const { show } = useToast();
  const { credits } = useCredits();
  const { sendToScriptForge } = useGeneration();
  const navigate = useNavigate();

  const [idea, setIdea] = useState('');
  const [framework, setFramework] = useState<Framework>('QBCore');
  const [busy, setBusy] = useState(false);
  const [prompt, setPrompt] = useState('');
  const [resultFramework, setResultFramework] = useState<Framework>('QBCore');
  const [resourceType, setResourceType] = useState<string | null>(null);

  const [modalMode, setModalMode] = useState<'login' | 'register' | null>(null);
  const [upgradeOpen, setUpgradeOpen] = useState(false);

  const noCredits = credits === 0;

  async function onExpand(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!token) { setModalMode('register'); return; }
    if (idea.trim().length < 3) {
      show('Describe your idea in a few words first', 'error');
      return;
    }
    setBusy(true);
    try {
      const json = await apiFetch<{ result: ExpandResult }>('/generate/expand-prompt', {
        method: 'POST',
        body: JSON.stringify({ idea: idea.trim(), framework }),
      });
      setPrompt(json.result.prompt);
      setResultFramework((json.result.framework as Framework) || framework);
      setResourceType(json.result.resource_type || null);
      refreshUser();
      notifyCreditsChanged();
      show('Prompt built!', 'success');
    } catch (err: any) {
      if (err instanceof ApiError && err.status === 402) {
        notifyCreditsChanged();
        setUpgradeOpen(true);
      } else {
        show(err?.message || 'Prompt build failed', 'error');
      }
    } finally {
      setBusy(false);
    }
  }

  async function onCopy() {
    if (!prompt) return;
    try { await copyToClipboard(prompt); show('Prompt copied!', 'success'); }
    catch { show('Copy failed', 'error'); }
  }

  function onSendToScriptForge() {
    if (!prompt) return;
    sendToScriptForge(prompt, resultFramework);
    navigate('/scriptforge');
  }

  return (
    <>
      <section className="pt-12 pb-8 px-4">
        <div className="max-w-5xl mx-auto flex items-center justify-between flex-wrap gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="text-2xl"><Icon name="lightbulb" /></span>
              <h1 className="text-2xl sm:text-3xl font-black font-display">{t('pb.title')}</h1>
              <span className="badge badge-amber">AI</span>
            </div>
            <p className="text-[#71717a] text-sm">
              Type a rough script idea — get a detailed, ScriptForge-ready prompt with concrete
              keys, items, amounts &amp; edge cases.
            </p>
          </div>
          <UsageBadge />
        </div>
      </section>

      <div className="max-w-5xl mx-auto px-4 pb-16 pt-4">
        <div className="grid lg:grid-cols-[360px_minmax(0,1fr)] gap-6 items-start">
          <div className="bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-6">
            <div className="flex items-center gap-2 mb-5">
              <span className="text-2xl"><Icon name="lightbulb" /></span>
              <div>
                <h2 className="font-bold text-white">Your Idea</h2>
                <p className="text-gray-500 text-xs">{t('pb.sub')}</p>
              </div>
            </div>

            <form onSubmit={onExpand} className="space-y-4">
              <div>
                <label className="field-label">{t('sf.field.framework')}</label>
                <div className="grid grid-cols-2 gap-2">
                  {(['QBCore', 'ESX', 'Qbox', 'Standalone'] as Framework[]).map((fw) => (
                    <label
                      key={fw}
                      className="radio-card min-w-0 flex items-center gap-2 min-h-[44px] bg-[#1a1a1a] border border-[#2a2a2a] rounded-lg px-3 py-2.5 cursor-pointer has-[:checked]:border-amber-500 has-[:checked]:bg-amber-500/5 transition-all"
                    >
                      <input
                        type="radio"
                        name="framework"
                        value={fw}
                        checked={framework === fw}
                        onChange={() => setFramework(fw)}
                        className="accent-amber-500"
                      />
                      <span className="text-sm text-gray-300 truncate">{fw}</span>
                    </label>
                  ))}
                </div>
              </div>

              <div>
                <label className="field-label">{t('pb.field.idea')}</label>
                <textarea
                  value={idea}
                  onChange={(e) => setIdea(e.target.value)}
                  className="input-dark"
                  rows={4}
                  required
                  maxLength={500}
                  placeholder={'e.g. "i want a drug script" or "gang garage"'}
                />
                {hasCyrillic(idea) && (
                  <p className="text-amber-400/90 text-xs mt-1.5"><Icon name="language" /> {t('pb.bg.notice')}</p>
                )}
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {EXAMPLE_IDEAS.map((ex) => (
                    <button
                      key={ex}
                      type="button"
                      onClick={() => setIdea(ex)}
                      className="chip bg-[#1a1a1a] border-[#2a2a2a] hover:border-amber-500/50 hover:text-amber-400"
                    >
                      {ex}
                    </button>
                  ))}
                </div>
              </div>

              <button type="submit" disabled={busy || noCredits} className="btn-primary w-full justify-center mt-2">
                {busy
                  ? t('pb.btn.expanding')
                  : noCredits
                    ? <><Icon name="credits" />{` ${t('sf.btn.insufficient')}`}</>
                    : <><Icon name="lightbulb" />{` ${t('pb.btn.expand')}`}</>}
              </button>
              <p className="text-gray-600 text-xs mt-2 text-center">
                {noCredits
                  ? <>You're out of credits — <Link to="/pricing" className="text-amber-400 hover:underline">buy a pack</Link> to keep generating.</>
                  : t('pb.cost.willUse')}
              </p>
            </form>
          </div>

          <div className="min-h-[400px]">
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
                  <p className="text-amber-400 font-semibold text-sm">Expanding your idea…</p>
                  <p className="text-gray-600 text-xs mt-2">Usually takes 5–20 seconds</p>
                </motion.div>
              )}

              {!busy && !prompt && (
                <motion.div
                  key="empty"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  className="min-h-[400px] flex flex-col items-center justify-center text-center bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-8"
                >
                  <div className="w-16 h-16 bg-amber-500/10 border border-amber-500/20 rounded-xl flex items-center justify-center text-3xl mb-4"><Icon name="lightbulb" /></div>
                  <h3 className="text-white font-bold text-lg mb-2 font-display">{t('pb.empty.title')}</h3>
                  <p className="text-gray-500 text-sm max-w-sm">
                    ScriptForge rewards detail: exact keys, item names, reward amounts, cooldowns and
                    edge cases. The Prompt Builder writes all of that for you — then send it straight
                    to ScriptForge.
                  </p>
                </motion.div>
              )}

              {!busy && prompt && (
                <motion.div
                  key="result"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0 }}
                  className="space-y-4"
                >
                  <div className="bg-[#0d0d13] border border-white/[0.07] rounded-2xl p-5" style={{ borderColor: '#f59e0b44', boxShadow: '0 0 0 1px #f59e0b22, 0 4px 24px #f59e0b11' }}>
                    <div className="flex items-start justify-between flex-wrap gap-3">
                      <div>
                        <div className="flex items-center gap-2 flex-wrap">
                          <h3 className="text-white font-bold text-lg">ScriptForge-ready prompt</h3>
                          {resourceType && (
                            <span
                              className="badge badge-blue"
                              title="Resource type — decides which specification template was used"
                            >
                              {resourceType}
                            </span>
                          )}
                        </div>
                        <p className="text-gray-500 text-xs mt-1">
                          Editable — tweak anything below, then send it to ScriptForge ({resultFramework}).
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <button onClick={onCopy} className="btn-ghost text-xs py-1.5 px-3">{t('common.copy')}</button>
                        <button
                          onClick={onSendToScriptForge}
                          className="btn-primary text-xs py-1.5 px-3"
                        >
                          <Icon name="code" /> {t('pb.btn.sendToForge')}
                        </button>
                      </div>
                    </div>
                  </div>

                  <textarea
                    value={prompt}
                    onChange={(e) => setPrompt(e.target.value)}
                    rows={18}
                    className="input-dark font-mono text-xs w-full"
                    style={{ resize: 'vertical', lineHeight: 1.6 }}
                  />
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>
      </div>

      <AuthModal mode={modalMode} onClose={() => setModalMode(null)} onSwitchMode={setModalMode} />
      <UpgradeModal open={upgradeOpen} onClose={() => setUpgradeOpen(false)} />
    </>
  );
}
