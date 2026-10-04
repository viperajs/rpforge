import { Link } from 'react-router-dom';
import { useCallback, useEffect, useRef, useState } from 'react';
import Icon from '../components/Icon';
import AuthModal from '../components/AuthModal';
import Spinner from '../components/Spinner';
import UpgradeModal from '../components/UpgradeModal';
import ChatSidebar from '../components/chat/ChatSidebar';
import MessageList from '../components/chat/MessageList';
import Composer from '../components/chat/Composer';
import { useAuth } from '../lib/auth';
import { affordableTier, covers, useCredits, notifyCreditsChanged } from '../lib/credits';
import { useT } from '../lib/i18n';
import { ApiError, apiFetch, type SSEEvent } from '../lib/api';
import { trackEvent } from '../lib/presence';
import {
  CONVERSATIONS_PAGE, convertTier, createConversation, deleteConversation, getConversation, listConversations,
  localMessage, renameConversation, sendMessage,
  type ChatAction, type ChatMessage, type ConversationSummary, type StreamState,
} from '../lib/chat';
import type { ModelTiers } from '../types';

// Shown until /models/tiers answers; the backend (model_tiers.py) is the truth.
const FALLBACK_TIERS: ModelTiers = {
  standard: { credits: 1, label: 'Standard', model: 'claude-sonnet-5-5', trial: true },
  advanced: { credits: 4, label: 'Advanced', model: 'claude-opus-4-8', trial: false },
  pro: { credits: 8, label: 'RPForge 2.0', model: 'claude-opus-5-5', trial: false },
};
const EXAMPLES = ['chat.example.1', 'chat.example.2', 'chat.example.3', 'chat.example.4'];
// How often a thread with a build still running elsewhere (another tab, or
// started before the page was left) is re-read until the build lands.
const RUNNING_POLL_MS = 4000;

interface RunInput {
  action: ChatAction;
  text?: string;
  code?: string;
  from_framework?: string;
  fresh?: boolean;
}

/** `trialOnly`: the user has trial credits, but this tier can't take them. */
interface Shortfall { required: number; balance: number; trialOnly: boolean }

/** A build whose chat message couldn't be saved still reaches the user: the
 * done event then carries the result, and this renders it until a reload. */
function messageFromDone(evt: SSEEvent): ChatMessage | null {
  const files = evt.result?.files;
  if (!Array.isArray(files) || !files.length || typeof evt.generation_id !== 'number') return null;
  return {
    ...localMessage('assistant', 'build', ''),
    generation_id: evt.generation_id,
    files,
    title: evt.result.title ?? null,
    framework: evt.result.to_framework ?? evt.result.framework ?? null,
  };
}

/** ScriptForge chat (2026-09-26): replaces the old form page + Prompt Builder.
 * Typing = free plan; "Build script" / "Convert to X" are the only paid actions. */
export default function ScriptForge() {
  const t = useT();
  const { token } = useAuth();
  const { credits, trial } = useCredits();
  const [tiers, setTiers] = useState<ModelTiers>(FALLBACK_TIERS);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [loadingThread, setLoadingThread] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [stream, setStream] = useState<StreamState | null>(null);
  const [framework, setFramework] = useState('QBCore');
  const [tier, setTier] = useState('standard');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [authMode, setAuthMode] = useState<'login' | 'register' | null>(null);
  const [shortfall, setShortfall] = useState<Shortfall | null>(null);
  // Remounts the Composer when the user switches threads, so a half-typed
  // message or an attached zip never follows them into another chat.
  const [composerKey, setComposerKey] = useState(0);
  const busy = stream !== null;
  // The conversation on screen, readable inside async callbacks after an
  // await (state in their closure is the value from when they started).
  const activeIdRef = useRef<number | null>(null);
  // Synchronous double-submit guard for the moment before `stream` renders.
  const inFlight = useRef(false);
  // Streamed text is buffered and applied once per frame — one state update
  // per chunk re-rendered the whole page hundreds of times a second.
  const pendingChunk = useRef<{ text: string; files: string[] }>({ text: '', files: [] });
  const frame = useRef<number | null>(null);

  // A paid build/convert still running for this thread outside this page.
  const running = messages.some((m) => m.kind === 'pending');

  useEffect(() => {
    apiFetch<ModelTiers>('/models/tiers').then(setTiers).catch(() => { /* keep fallback */ });
  }, []);

  const refreshList = useCallback(() => {
    if (!token) { setConversations([]); setHasMore(false); return; }
    listConversations().then((page) => {
      setConversations(page);
      setHasMore(page.length === CONVERSATIONS_PAGE);
    }).catch(() => { /* sidebar stays stale */ });
  }, [token]);

  useEffect(() => { refreshList(); }, [refreshList]);

  async function loadMore() {
    try {
      const page = await listConversations(conversations.length);
      setConversations((c) => [...c, ...page.filter((p) => !c.some((x) => x.id === p.id))]);
      setHasMore(page.length === CONVERSATIONS_PAGE);
    } catch { /* keep what is shown */ }
  }

  useEffect(() => {
    if (!token) { setActive(null); setMessages([]); }
  }, [token]);

  // While a build started elsewhere is running here, re-read the thread until
  // it lands (then the balance changed too).
  useEffect(() => {
    if (!running || busy || activeId === null) return;
    const id = activeId;
    const timer = window.setInterval(async () => {
      try {
        const c = await getConversation(id);
        if (activeIdRef.current !== id) return;
        setMessages(c.messages);
        if (!c.messages.some((m) => m.kind === 'pending')) { notifyCreditsChanged(); refreshList(); }
      } catch { /* try again next tick */ }
    }, RUNNING_POLL_MS);
    return () => window.clearInterval(timer);
  }, [running, busy, activeId, refreshList]);

  function setActive(id: number | null) {
    activeIdRef.current = id;
    setActiveId(id);
  }

  async function openConversation(id: number) {
    if (busy || inFlight.current) return;
    setSidebarOpen(false);
    setActive(id);
    setMessages([]);
    setComposerKey((k) => k + 1);
    setLoadingThread(true);
    try {
      const c = await getConversation(id);
      // Clicked another chat (or New chat) while this one loaded: a late
      // answer must not paint this thread — and its framework/tier — under
      // a different selection.
      if (activeIdRef.current !== id) return;
      setMessages(c.messages);
      setFramework(c.framework);
      setTier(c.tier);
    } catch {
      if (activeIdRef.current === id) setMessages([]);
    } finally {
      if (activeIdRef.current === id) setLoadingThread(false);
    }
  }

  function newChat() {
    if (busy || inFlight.current) return;
    setActive(null);
    setMessages([]);
    setLoadingThread(false);
    setComposerKey((k) => k + 1);
    setSidebarOpen(false);
  }

  async function onDelete(id: number) {
    try { await deleteConversation(id); } catch { /* list refresh shows the truth */ }
    if (id === activeIdRef.current) newChat();
    refreshList();
  }

  async function onRename(id: number, title: string) {
    try { await renameConversation(id, title); } catch { /* ignore */ }
    refreshList();
  }

  const tierCost = tiers[tier]?.credits ?? 1;
  const tierTrialOk = !!tiers[tier]?.trial;
  const creditsText = (n: number) => `${n} ${n === 1 ? t('common.credit') : t('common.credits')}`;
  // Only a build is ever edited — a convert is never an "Update script" base.
  const hasBuild = messages.some((m) => m.kind === 'build');
  const buildLabel = `${hasBuild ? t('chat.rebuild') : t('chat.build')} · ${creditsText(tierCost)}`;

  function flushChunks() {
    frame.current = null;
    const { text, files } = pendingChunk.current;
    if (!text && !files.length) return;
    pendingChunk.current = { text: '', files: [] };
    setStream((s) => s && { ...s, text: s.text + text, files: [...s.files, ...files] });
  }

  function queueChunk(text: string, file?: string) {
    pendingChunk.current.text += text;
    if (file) pendingChunk.current.files.push(file);
    if (frame.current === null) frame.current = requestAnimationFrame(flushChunks);
  }

  function errorText(e: unknown): string {
    return e instanceof ApiError ? e.message : t('chat.connectionLost');
  }

  /** Runs one turn. Resolves true once the server accepted it (the stream
   * opened) — false tells the Composer to give the user their input back. */
  async function run(input: RunInput, opts: { userText?: string; cost: number; trialOk?: boolean }): Promise<boolean> {
    // Journey label for the admin panel — fixed words, never the user's text.
    const what = input.action === 'build' ? `Build · ${tiers[tier]?.label ?? tier}`
      : input.action === 'convert' ? 'Convert' : 'Plan';
    if (!token) { trackEvent('action', `${what}: asked to sign up`); setAuthMode('register'); return false; }
    if (opts.cost > 0 && credits !== null && !covers(credits, trial, opts.cost, !!opts.trialOk)) {
      const trialOnly = !opts.trialOk && trial !== null;
      // Not an error: the user is shown the credit packs (and, under the
      // Build button, the tier their balance does cover).
      trackEvent('action', `${what}: showed credit packs — ${trialOnly
        ? 'trial credits only pay for Standard' : 'not enough credits'} (costs ${opts.cost}, has ${credits})`);
      setShortfall({ required: opts.cost, balance: credits, trialOnly });
      return false;
    }
    if (inFlight.current) return false;
    inFlight.current = true;
    trackEvent('action', what);
    // Busy from the first moment: the sidebar and composer lock before the
    // conversation even exists, so a click elsewhere can't race this turn.
    setStream({ kind: input.action, text: '', files: [] });

    let id: number;
    try {
      id = activeIdRef.current ?? (await createConversation(framework, tier)).id;
    } catch (e) {
      setStream(null);
      inFlight.current = false;
      setMessages((m) => [...m, localMessage('assistant', 'error', errorText(e))]);
      return false;
    }
    if (activeIdRef.current === null) setActive(id);

    if (opts.userText) setMessages((m) => [...m, localMessage('user', 'text', opts.userText!)]);
    let accepted = false;
    let sawTerminal = false;
    let done: SSEEvent | null = null;
    let localError: ChatMessage | null = null;
    try {
      const body = { ...input, framework, model: tier, ...(opts.cost > 0 ? { expected_credits: opts.cost } : {}) };
      for await (const evt of sendMessage(id, body)) {
        accepted = true;
        if (evt.type === 'chunk') queueChunk(evt.text);
        else if (evt.type === 'file_start') queueChunk('', evt.name);
        else if (evt.type === 'done') { sawTerminal = true; done = evt; trackEvent('action', `${what} finished`); }
        else if (evt.type === 'error') {
          sawTerminal = true;
          trackEvent('error', `${what} failed: ${typeof evt.message === 'string' ? evt.message : 'error'}`);
        }
      }
      if (!sawTerminal) localError = localMessage('assistant', 'error', t('chat.connectionLost'));
    } catch (e) {
      if (e instanceof ApiError && e.status === 402) {
        const detail = e.body?.detail ?? {};
        const trialOnly = detail.error === 'trial_standard_only';
        trackEvent('action', `${what}: showed credit packs — ${trialOnly
          ? 'trial credits only pay for Standard' : 'not enough credits'}`);
        setShortfall({ required: detail.required ?? opts.cost, balance: detail.credits ?? credits ?? 0, trialOnly });
      } else {
        localError = localMessage('assistant', 'error', errorText(e));
      }
    } finally {
      if (localError) trackEvent('error', `${what} failed: ${localError.content}`);
      if (frame.current !== null) cancelAnimationFrame(frame.current);
      frame.current = null;
      pendingChunk.current = { text: '', files: [] };
      setStream(null);
      inFlight.current = false;
      notifyCreditsChanged();
      refreshList();
      const fallback = done && !done.chat_message ? messageFromDone(done) : null;
      try {
        const c = await getConversation(id);
        // Only apply the reload if the user is still on this conversation —
        // otherwise this stream's completion would clobber whatever thread
        // they've since switched to.
        if (activeIdRef.current === id) {
          let next = c.messages;
          if (fallback && !next.some((m) => m.generation_id === fallback.generation_id)) next = [...next, fallback];
          setMessages(localError ? [...next, localError] : next);
        }
      } catch {
        const extra = [fallback, localError].filter((m): m is ChatMessage => m !== null);
        if (extra.length && activeIdRef.current === id) setMessages((m) => [...m, ...extra]);
      }
    }
    return accepted;
  }

  const plan = (text: string) => run({ action: 'plan', text }, { userText: text, cost: 0 });

  // Stable across renders so memoized message rows don't re-render per chunk.
  const buildRef = useRef<(fresh: boolean) => void>(() => {});
  buildRef.current = (fresh) => { void run({ action: 'build', fresh }, { cost: tierCost, trialOk: tierTrialOk }); };
  const onBuild = useCallback((fresh: boolean) => buildRef.current(fresh), []);

  return (
    <>
      <div className={`chat-shell ${token ? '' : 'no-sidebar'}`}>
        {token && (
          <ChatSidebar
            conversations={conversations}
            activeId={activeId}
            open={sidebarOpen}
            busy={busy}
            hasMore={hasMore}
            onLoadMore={loadMore}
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
            ) : loadingThread ? (
              <div className="chat-empty" aria-live="polite">
                <div className="flex justify-center"><Spinner size={28} /></div>
                <p className="chat-empty-body">{t('common.loading')}</p>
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
                framework={framework}
                onFramework={setFramework}
                buildLabel={buildLabel}
                hasBuild={hasBuild}
                canBuild={!busy && !running}
                shortBy={credits !== null && !covers(credits, trial, tierCost, tierTrialOk)
                  ? { required: tierCost, balance: credits, trialOnly: !tierTrialOk && trial !== null,
                      switchTo: affordableTier(tiers, credits, trial) }
                  : null}
                onTier={setTier}
                onBuild={onBuild}
                resourceTitle={conversations.find((c) => c.id === activeId)?.title ?? ''}
              />
            )}
          </div>
          {token && (
            <div className="chat-composer-wrap">
              <Composer
                key={composerKey}
                framework={framework}
                onFramework={setFramework}
                tier={tier}
                onTier={setTier}
                tiers={tiers}
                busy={busy || loadingThread}
                paidLocked={running}
                credits={credits}
                trial={trial}
                onPlan={plan}
                onConvert={(code, from, note, cost) => run(
                  { action: 'convert', code, from_framework: from, text: note },
                  { userText: `${t('chat.convertTo')} ${framework}${note ? `: ${note}` : ''}`, cost,
                    trialOk: !!tiers[convertTier(code)]?.trial },
                )}
              />
            </div>
          )}
          <nav className="chat-legal" aria-label="Legal">
            <Link to="/terms">Terms</Link>
            <Link to="/privacy">Privacy</Link>
            <Link to="/refund-policy">Refund Policy</Link>
          </nav>
        </section>
      </div>
      <AuthModal mode={authMode} onClose={() => setAuthMode(null)} onSwitchMode={setAuthMode} />
      <UpgradeModal
        open={shortfall !== null}
        required={shortfall?.required}
        balance={shortfall?.balance}
        trialOnly={shortfall?.trialOnly}
        onClose={() => setShortfall(null)}
      />
    </>
  );
}
