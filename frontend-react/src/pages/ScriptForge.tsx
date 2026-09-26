import { useCallback, useEffect, useRef, useState } from 'react';
import Icon from '../components/Icon';
import AuthModal from '../components/AuthModal';
import UpgradeModal from '../components/UpgradeModal';
import ChatSidebar from '../components/chat/ChatSidebar';
import MessageList from '../components/chat/MessageList';
import Composer from '../components/chat/Composer';
import { useAuth } from '../lib/auth';
import { useCredits, notifyCreditsChanged } from '../lib/credits';
import { useT } from '../lib/i18n';
import { ApiError, apiFetch } from '../lib/api';
import {
  createConversation, deleteConversation, getConversation, listConversations, localMessage,
  renameConversation, sendMessage,
  type ChatAction, type ChatMessage, type ConversationSummary, type StreamState,
} from '../lib/chat';
import type { ModelTiers } from '../types';

// Shown until /models/tiers answers; the backend (model_tiers.py) is the truth.
const FALLBACK_TIERS: ModelTiers = {
  standard: { credits: 1, label: 'Standard', model: 'claude-sonnet-4-6' },
  advanced: { credits: 4, label: 'Advanced', model: 'claude-opus-4-8' },
  pro: { credits: 8, label: 'RPForge 2.0', model: 'claude-opus-5-5' },
};
const EXAMPLES = ['chat.example.1', 'chat.example.2', 'chat.example.3', 'chat.example.4'];

interface RunInput {
  action: ChatAction;
  text?: string;
  code?: string;
  from_framework?: string;
}

/** ScriptForge chat (2026-09-26): replaces the old form page + Prompt Builder.
 * Typing = free plan; "Build script" / "Convert to X" are the only paid actions. */
export default function ScriptForge() {
  const t = useT();
  const { token } = useAuth();
  const { credits } = useCredits();
  const [tiers, setTiers] = useState<ModelTiers>(FALLBACK_TIERS);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [stream, setStream] = useState<StreamState | null>(null);
  const [framework, setFramework] = useState('QBCore');
  const [tier, setTier] = useState('standard');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [authMode, setAuthMode] = useState<'login' | 'register' | null>(null);
  const [upgradeOpen, setUpgradeOpen] = useState(false);
  const busy = stream !== null;
  // Keeps the conversation id a still-running stream is tied to, so its
  // completion never overwrites a different conversation the user switched to
  // in the meantime. A plain variable (not state) — read only inside run()'s
  // finally, never rendered.
  const activeIdRef = useRef<number | null>(null);
  // Synchronous double-submit guard: `busy` only flips true after `await
  // createConversation`, so a fast double-click before that await resolves
  // isn't caught by `busy` alone.
  const inFlight = useRef(false);

  useEffect(() => {
    apiFetch<ModelTiers>('/models/tiers').then(setTiers).catch(() => { /* keep fallback */ });
  }, []);

  const refreshList = useCallback(() => {
    if (!token) { setConversations([]); return; }
    listConversations().then(setConversations).catch(() => { /* sidebar stays stale */ });
  }, [token]);

  useEffect(() => { refreshList(); }, [refreshList]);

  useEffect(() => {
    if (!token) { setActive(null); setMessages([]); }
  }, [token]);

  function setActive(id: number | null) {
    activeIdRef.current = id;
    setActiveId(id);
  }

  async function openConversation(id: number) {
    if (busy) return;
    setSidebarOpen(false);
    setActive(id);
    try {
      const c = await getConversation(id);
      setMessages(c.messages);
      setFramework(c.framework);
      setTier(c.tier);
    } catch {
      setMessages([]);
    }
  }

  function newChat() {
    if (busy) return;
    setActive(null);
    setMessages([]);
    setSidebarOpen(false);
  }

  async function onDelete(id: number) {
    try { await deleteConversation(id); } catch { /* list refresh shows the truth */ }
    if (id === activeId) newChat();
    refreshList();
  }

  async function onRename(id: number, title: string) {
    try { await renameConversation(id, title); } catch { /* ignore */ }
    refreshList();
  }

  const tierCost = tiers[tier]?.credits ?? 1;
  const creditsText = (n: number) => `${n} ${n === 1 ? t('common.credit') : t('common.credits')}`;
  const hasBuild = messages.some((m) => m.kind === 'build' || m.kind === 'convert');
  const buildLabel = `${hasBuild ? t('chat.rebuild') : t('chat.build')} · ${creditsText(tierCost)}`;

  async function run(input: RunInput, opts: { userText?: string; cost: number }) {
    if (!token) { setAuthMode('register'); return; }
    if (opts.cost > 0 && credits !== null && credits < opts.cost) { setUpgradeOpen(true); return; }
    if (inFlight.current) return;
    inFlight.current = true;

    let id: number;
    let localError: ChatMessage | null = null;
    try {
      id = activeId ?? (await createConversation(framework, tier)).id;
    } catch (e) {
      setMessages((m) => [...m, localMessage('assistant', 'error', e instanceof ApiError ? e.message : t('chat.connectionLost'))]);
      inFlight.current = false;
      return;
    }
    if (activeId === null) setActive(id);

    if (opts.userText) setMessages((m) => [...m, localMessage('user', 'text', opts.userText!)]);
    setStream({ kind: input.action, text: '', files: [] });
    let sawTerminal = false;
    try {
      for await (const evt of sendMessage(id, { ...input, framework, model: tier })) {
        if (evt.type === 'chunk') setStream((s) => s && { ...s, text: s.text + evt.text });
        else if (evt.type === 'file_start') setStream((s) => s && { ...s, files: [...s.files, evt.name] });
        else if (evt.type === 'done' || evt.type === 'error') sawTerminal = true;
      }
      if (!sawTerminal) localError = localMessage('assistant', 'error', t('chat.connectionLost'));
    } catch (e) {
      if (e instanceof ApiError && e.status === 402) setUpgradeOpen(true);
      else localError = localMessage('assistant', 'error', e instanceof ApiError ? e.message : t('chat.connectionLost'));
    } finally {
      setStream(null);
      inFlight.current = false;
      notifyCreditsChanged();
      refreshList();
      try {
        const c = await getConversation(id);
        // Only apply the reload if the user is still on this conversation —
        // otherwise this stream's completion would clobber whatever thread
        // they've since switched to.
        if (activeIdRef.current === id) setMessages(localError ? [...c.messages, localError] : c.messages);
      } catch {
        if (localError && activeIdRef.current === id) setMessages((m) => [...m, localError!]);
      }
    }
  }

  const plan = (text: string) => run({ action: 'plan', text }, { userText: text, cost: 0 });

  return (
    <>
      <div className={`chat-shell ${token ? '' : 'no-sidebar'}`}>
        {token && (
          <ChatSidebar
            conversations={conversations}
            activeId={activeId}
            open={sidebarOpen}
            busy={busy}
            onClose={() => setSidebarOpen(false)}
            onSelect={openConversation}
            onNew={newChat}
            onRename={onRename}
            onDelete={onDelete}
          />
        )}
        <section className="chat-main">
          {token && (
            <div className="chat-topbar md:hidden">
              <button type="button" className="chat-icon-btn" onClick={() => setSidebarOpen(true)}>
                <Icon name="menu" /> {t('chat.sidebar.open')}
              </button>
            </div>
          )}
          <div className="chat-scroll">
            {!token ? (
              <div className="chat-empty">
                <h1 className="chat-empty-title">{t('chat.signIn.title')}</h1>
                <p className="chat-empty-body">{t('chat.signIn.body')}</p>
                <button type="button" className="btn-primary mt-6" onClick={() => setAuthMode('login')}>
                  {t('chat.signIn.cta')}
                </button>
              </div>
            ) : messages.length === 0 && !stream ? (
              <div className="chat-empty">
                <h1 className="chat-empty-title">{t('chat.empty.title')}</h1>
                <p className="chat-empty-body">{t('chat.empty.body')}</p>
                <div className="chat-examples">
                  {EXAMPLES.map((key) => (
                    <button key={key} type="button" className="chat-example" onClick={() => plan(t(key))}>
                      {t(key)}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <MessageList
                messages={messages}
                stream={stream}
                buildLabel={buildLabel}
                canBuild={!busy}
                onBuild={() => run({ action: 'build' }, { cost: tierCost })}
                resourceTitle={conversations.find((c) => c.id === activeId)?.title ?? ''}
              />
            )}
          </div>
          {token && (
            <div className="chat-composer-wrap">
              <Composer
                framework={framework}
                onFramework={setFramework}
                tier={tier}
                onTier={setTier}
                tiers={tiers}
                busy={busy}
                onPlan={plan}
                onConvert={(code, from, note, cost) => run(
                  { action: 'convert', code, from_framework: from, text: note },
                  { userText: note || `${t('chat.convertTo')} ${framework}`, cost },
                )}
              />
            </div>
          )}
        </section>
      </div>
      <AuthModal mode={authMode} onClose={() => setAuthMode(null)} onSwitchMode={setAuthMode} />
      <UpgradeModal open={upgradeOpen} onClose={() => setUpgradeOpen(false)} />
    </>
  );
}
