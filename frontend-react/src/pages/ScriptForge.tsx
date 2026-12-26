import { Link, useLocation, useSearchParams } from 'react-router';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Icon from '../components/Icon';
import AuthModal from '../components/AuthModal';
import ScriptForgeIntro from '../components/chat/ScriptForgeIntro';
import Spinner from '../components/Spinner';
import UpgradeModal from '../components/UpgradeModal';
import ChatSidebar from '../components/chat/ChatSidebar';
import MessageList from '../components/chat/MessageList';
import ResultCard from '../components/chat/ResultCard';
import Composer, { type ComposerHandle, type ComposerMode, type FixTurn } from '../components/chat/Composer';
import { GameIntro, GameMismatch } from '../components/chat/GameSwitch';
import { isFramework, type Framework } from '../components/FrameworkPicker';
import { useAuth } from '../lib/auth';
import { affordableTier, covers, notifyCreditsChanged, trialText, useCredits } from '../lib/credits';
import { useT } from '../lib/i18n';
import { ApiError, type SSEEvent } from '../lib/api';
import { draftFrom } from '../lib/draft';
import { trackEvent } from '../lib/presence';
import {
  CONVERSATIONS_PAGE, createConversation, deleteConversation, getConversation, listConversations,
  localMessage, renameConversation, stopRun,
  type ChatAction, type ChatMessage, type ConversationSummary, type SendBody, type StreamState,
} from '../lib/chat';
import { PANEL_MIN_WIDTH, isResult, newestResultKey, panelResult, resultKey } from '../lib/chatPanel';
import { followTurn, messageFromDone, streamTurn, useLiveStream } from '../lib/liveStream';
import { outcomeOf, reportOutcome, reportRun } from '../lib/buddyBus';
import { useMediaQuery } from '../lib/useMediaQuery';
import { rememberFixSource, type FixSource } from '../lib/fix';
import { shortfallFor, type Shortfall } from '../lib/shortfall';
import { buildPrice, isMetered, threadHasScreenshots, usageLine } from '../lib/creditsV2';
import { usePrices } from '../lib/prices';
import { quoteConfirmLabel, quoteNoticeFrom, quoteNoticeShown, quoteNoticeText as quoteLineOf, type QuoteNotice } from '../lib/quote';
import {
  planSmallerOffered, sizeWarningFrom, sizeWarningFromTurn, sizeWarningShown, smallerPlanText, splitCredits, splitLabel,
  convertConfirmLabel, convertWarningFrom,
  splitTurn,
  type SizeWarning, type SplitKind,
} from '../lib/sizeWarning';
import {
  NO_GUARD, guardFor, guardRefusal, nextGuardEnd, pauseText, withRefusal, type GuardState,
} from '../lib/limits';
import { useLimits } from '../lib/useLimits';
import { planEditTooLong } from '../lib/plan';
import {
  GTA5, SIXM, chatPlatform, gameLocked, gameShown, mismatchFrom, modeFor, turnTarget, type Mismatch, type Platform,
} from '../lib/platform';
import { PLAN_LOCKED_NOTE, freeCreditLine, mergedText, openQuestionsId, planLocked, withFirstBuild } from '../lib/guided';
import { useToast } from '../lib/toast';
import {
  discardRefusedChat, failureLog, lostNotice, settleTurn, turnMessage, turnNotice, withTurnMessage, canStop, runningAction, stopRefusal, withoutPlaceholder,
} from '../lib/turn';
import {
  SCRIPT_TIERS, activePlanId, creditsText, emptyState, errorMessage, planControls, planTurn, readLastFramework,
  saveLastFramework, usePlanStatus, useTiers,
} from '../lib/scriptforge';

type Tier = (typeof SCRIPT_TIERS)[number];

// How often a thread with a build still running elsewhere (another tab, or
// started before the page was left) is re-read until the build lands.
const RUNNING_POLL_MS = 4000;

const asTier = (t: string): Tier => ((SCRIPT_TIERS as readonly string[]).includes(t) ? t as Tier : 'standard');

// Whether the user closed the result panel: remembered per browser, like the framework.
const PANEL_KEY = 'rpforge_panel_hidden';
function readPanelHidden(): boolean {
  try { return window.localStorage.getItem(PANEL_KEY) === '1'; } catch { return false; }
}
function savePanelHidden(hidden: boolean): void {
  try { if (hidden) window.localStorage.setItem(PANEL_KEY, '1'); else window.localStorage.removeItem(PANEL_KEY); } catch { /* blocked storage */ }
}

/** ScriptForge chat (2026-10 redesign): history on the left, the thread, and
 * an input bar whose controls (framework, model, Plan) say what a message will
 * do and cost. Since 2026-11 a delivered resource opens in a panel beside the
 * thread on a wide screen (lib/chatPanel.ts); below that width, or with the
 * panel closed, it stays in the thread as before. Plan off: a message generates (the first) or changes (later)
 * the script. Plan on: a message gets a free plan with Generate / Edit.
 * Convert mode rewrites an attached resource for another framework in the
 * same chat. Every paid turn is priced on its button before it is sent. */
/** What a build's journey label says about the way of the offer it took. */
function splitTag(kind?: SplitKind): string {
  return kind === 'parts' ? ' in parts' : kind === 'core' ? ' (core version)' : '';
}

export default function ScriptForge() {
  const t = useT();
  const { token } = useAuth();
  const { credits, trial } = useCredits();
  const { tiers: listTiers, games, failed: tiersFailed, reload: reloadTiers } = useTiers();
  // Credits v2: whether the server is on it and which actions it charges by
  // real usage (GET /credits/prices). null — and nothing new — until then.
  const { prices, reload: reloadPrices } = usePrices();
  const { status: planStatus, refresh: refreshPlanStatus } = usePlanStatus();
  // This account's prices: its free first build may run on Pro for less.
  const tiers = useMemo(() => withFirstBuild(listTiers, planStatus), [listTiers, planStatus]);
  const { live, queue, reset: resetLive, markWritten } = useLiveStream();
  const [params, setParams] = useSearchParams();
  // What the home page's prompt box handed over (lib/draft.ts).
  const draft = draftFrom(useLocation().state);

  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [listLoading, setListLoading] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const [query, setQuery] = useState('');
  const [activeId, setActiveId] = useState<number | null>(null);
  const [loadingThread, setLoadingThread] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streamKind, setStreamKind] = useState<ChatAction | null>(null);
  const [framework, setFramework] = useState<Framework>(() => (isFramework(draft?.framework) ? draft.framework : readLastFramework() ?? 'QBCore'));
  const [tier, setTier] = useState<Tier>('standard');
  const [planSwitch, setPlanOn] = useState(false);
  // The mode lives in the URL (?mode=convert, ?mode=fix), so the navbar can
  // tell ScriptForge, Convert and Fix apart and a reload keeps it.
  const urlMode = params.get('mode');
  const askedMode: ComposerMode = urlMode === 'convert' || urlMode === 'fix' ? urlMode : 'build';
  // The game this chat builds for (lib/platform.ts): GTA V, unless an account
  // that has the choice picks the other one or opens a chat of it.
  const [platform, setPlatform] = useState<Platform>(GTA5);
  const mode = modeFor(platform, askedMode);
  const locked = gameLocked(activeId, messages);
  // The server read another game in a turn than the picked one (409
  // platform_mismatch), and the words to take along when the button for it
  // has to start a new chat.
  const [mismatch, setMismatch] = useState<(Mismatch & { words: string }) | null>(null);
  // An account's first build starts from a free plan (lib/guided.ts): the
  // switch stays on until a build has been delivered.
  const guidedLock = planLocked(planStatus, mode);
  const planOn = planSwitch || guidedLock;
  const setMode = useCallback((next: ComposerMode) => {
    const q = new URLSearchParams(window.location.search);
    if (next === 'build') q.delete('mode'); else q.set('mode', next);
    setParams(q, { replace: true });
  }, [setParams]);
  const [text, setText] = useState(draft?.text ?? '');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [authMode, setAuthMode] = useState<'login' | 'register' | null>(null);
  const [shortfall, setShortfall] = useState<Shortfall | null>(null);
  // Remounts the Composer when the user switches threads, so an attached zip
  // never follows them into another chat.
  const [composerKey, setComposerKey] = useState(0);

  const busy = streamKind !== null;
  const stream: StreamState | null = streamKind ? { kind: streamKind, ...live } : null;
  // Forge, the helper in the corner, shows the run's stage as the server
  // reports it (lib/buddyBus.ts): which file is being written, then the checks.
  const lastFile = live.files.length ? live.files[live.files.length - 1] : null;
  useEffect(() => {
    reportRun(streamKind ? { kind: streamKind, written: live.written, files: live.files.length, file: lastFile } : null);
  }, [streamKind, live.written, live.files.length, lastFile]);
  useEffect(() => () => reportRun(null), []);
  // The conversation on screen, readable inside async callbacks after an await.
  const activeIdRef = useRef<number | null>(null);
  // Synchronous double-submit guard for the moment before `streamKind` renders.
  const inFlight = useRef(false);
  // A build too big for one generation on its tier — refused for its size or
  // as a repeat of a cut-off one, or just cut off: why, right above the
  // composer, with what it can be built as instead (lib/sizeWarning).
  const [sizeWarning, setSizeWarning] = useState<SizeWarning | null>(null);
  // A turn the server priced by its size and sent back with its quote (409
  // quote_confirm, lib/quote.ts): shown above the composer, to confirm.
  const [quoteNotice, setQuoteNotice] = useState<QuoteNotice | null>(null);
  const composerRef = useRef<ComposerHandle>(null);
  // The abuse guard's pauses (a 429, until its Retry-After) and blocks (a 403),
  // one for plans and one for paid runs (lib/limits.ts): what a refusal stops
  // stays disabled meanwhile, so a person clicking never collects the strikes
  // a script would, and what it doesn't stop stays open.
  const [guard, setGuard] = useState<GuardState>(NO_GUARD);
  const [guardClock, setGuardClock] = useState(() => Date.now());
  useEffect(() => {
    const end = nextGuardEnd(guard, Date.now());
    if (end === null) return;
    const wait = Math.min(Math.max(0, end - Date.now()) + 250, 2 ** 31 - 1);
    const timer = window.setTimeout(() => setGuardClock(Date.now()), wait);
    return () => window.clearTimeout(timer);
  }, [guard, guardClock]);
  const planGuard = guardFor(guard, 'free', guardClock);
  const paidGuard = guardFor(guard, 'paid', guardClock);
  // What the composer's send starts: a plan (Plan on, in Generate mode) or a paid run.
  const sendGuard = mode === 'build' && planOn ? planGuard : paidGuard;
  const limits = useLimits();
  const { show } = useToast();
  // The way of the offer the composer's next send goes as (buildSplit).
  const splitChoice = useRef<{ kind: SplitKind; price: number } | null>(null);
  // The confirmed quote the composer's next send carries, and how a quoted
  // build from the plan card is sent again.
  const quoteChoice = useRef<number | null>(null);
  const quoteResend = useRef<((credits: number) => void) | null>(null);
  // The active plan as the user is editing it, if they changed it: a change
  // typed with Plan on revises it (lib/plan.ts planTurn).
  const planEdit = useRef<string | undefined>(undefined);
  const onPlanEdit = useCallback((edited?: string) => { planEdit.current = edited; }, []);

  // The result panel: on a wide screen the newest result — or the one picked in
  // the thread — is shown beside the conversation.
  const wide = useMediaQuery(`(min-width: ${PANEL_MIN_WIDTH}px)`);
  const [picked, setPicked] = useState<number | null>(null);
  const [panelHidden, setPanelHidden] = useState(readPanelHidden);
  const newest = newestResultKey(messages);
  // A new result (or another thread): the panel follows it.
  useEffect(() => { setPicked(null); }, [newest]);
  const results = messages.filter(isResult);
  const shown = panelResult(messages, picked);
  const panelOn = wide && shown !== null && !panelHidden && !loadingThread;
  const pickResult = useCallback((m: ChatMessage) => setPicked(resultKey(m)), []);
  const patchMessage = useCallback((id: number, patch: Partial<ChatMessage>) => {
    setMessages((all) => all.map((m) => (m.id === id ? { ...m, ...patch } : m)));
  }, []);
  function hidePanel(hidden: boolean) {
    setPanelHidden(hidden);
    savePanelHidden(hidden);
  }

  const running = messages.some((m) => m.kind === 'pending');
  const hasBuild = messages.some((m) => m.kind === 'build');
  const hasFix = messages.some((m) => m.kind === 'fix_request');
  // A build that uses the thread's screenshots (a plan made from one) has its
  // own price once the server sends it (credits v2); else the tier's.
  const threadShots = threadHasScreenshots(messages);
  const cost = buildPrice(tiers?.[tier], threadShots);
  const trialOk = !!tiers?.[tier]?.trial;
  const outOfCredits = !!token && credits === 0 && !trial;
  const short = !!token && credits !== null && cost !== null && !covers(credits, trial, cost, trialOk);
  const switchTo = short && tiers ? affordableTier(
    Object.fromEntries(SCRIPT_TIERS.filter((k) => tiers[k])
      .map((k) => [k, { ...tiers[k], credits: buildPrice(tiers[k], threadShots)! }])), credits, trial) : null;
  const controls = planControls({
    busy, running, priced: cost !== null, short, mode, planOn, planWaiting: activePlanId(messages) !== null,
  });

  useEffect(() => { saveLastFramework(framework); }, [framework]);

  const refreshList = useCallback((q = query) => {
    if (!token) { setConversations([]); setHasMore(false); return; }
    setListLoading(true);
    listConversations(0, q).then((page) => {
      setConversations(page);
      setHasMore(page.length === CONVERSATIONS_PAGE);
    }).catch(() => { /* sidebar stays stale */ }).finally(() => setListLoading(false));
  }, [token, query]);

  // Search as you type, a beat after the last key.
  useEffect(() => {
    const id = window.setTimeout(() => refreshList(query), query ? 250 : 0);
    return () => window.clearTimeout(id);
  }, [query, refreshList]);

  async function loadMore() {
    try {
      const page = await listConversations(conversations.length, query);
      setConversations((c) => [...c, ...page.filter((p) => !c.some((x) => x.id === p.id))]);
      setHasMore(page.length === CONVERSATIONS_PAGE);
    } catch { /* keep what is shown */ }
  }

  function setActive(id: number | null) {
    activeIdRef.current = id;
    setActiveId(id);
    // The open chat lives in the URL, so a reload comes back to it.
    const next = new URLSearchParams(window.location.search);
    if (id === null) next.delete('c'); else next.set('c', String(id));
    setParams(next, { replace: true });
  }

  useEffect(() => {
    if (!token) { activeIdRef.current = null; setActiveId(null); setMessages([]); setPlatform(GTA5); setMismatch(null); return; }
    const c = Number(new URLSearchParams(window.location.search).get('c'));
    if (Number.isInteger(c) && c > 0 && activeIdRef.current === null) void openConversation(c);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  // A run in flight in the chat on screen that this page is not reading —
  // started in another tab, before a reload, or on a connection that dropped:
  // come back to it (a chat run is a job of the server's own, backend
  // generation_jobs). The live row shows what it has written and follows it
  // to its end; leaving again — another chat, a closed tab — ends nothing.
  // Once per placeholder: where nothing runs in the process that answered (it
  // ended, or another instance has it) the poll below brings the outcome.
  const followed = useRef<number | null>(null);
  const following = useRef<AbortController | null>(null);
  useEffect(() => {
    if (!running || busy || inFlight.current || activeId === null) return;
    const placeholder = messages.find((m) => m.kind === 'pending');
    if (!placeholder || followed.current === placeholder.id) return;
    followed.current = placeholder.id;
    const id = activeId;
    const action = runningAction(messages) ?? 'build';
    const leave = new AbortController();
    following.current = leave;
    inFlight.current = true;
    resetLive();
    setStreamKind(action);
    void (async () => {
      let ended: SSEEvent | null = null;
      try {
        ended = await followTurn(id, queue, markWritten, resetLive, leave.signal);
        if (ended?.type === 'error') {
          const cut = sizeWarningFromTurn(ended, action, tier);
          if (cut) setSizeWarning(cut);
        }
      } catch { /* nothing runs here, or this page left it: the thread says the rest */ }
      finally {
        if (following.current === leave) following.current = null;
        resetLive();
        setStreamKind(null);
        inFlight.current = false;
        if (!leave.signal.aborted) reportOutcome(outcomeOf(action, ended, null, platform === SIXM));
        if (!leave.signal.aborted) {
          try {
            const c = await getConversation(id);
            if (activeIdRef.current === id) setMessages(withTurnMessage(c.messages, turnMessage(ended)));
          } catch { /* the poll reads it */ }
          notifyCreditsChanged();
          refreshList();
        }
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running, busy, activeId, messages]);

  // Stop the run on screen: cancelled and refunded while its code is still
  // being written (the server's thread then says so); once it is written it
  // finishes there, and the page says that.
  async function stop() {
    const id = activeIdRef.current;
    if (id === null) return;
    trackEvent('action', 'Stopped a run');
    try {
      await stopRun(id);
    } catch (e) {
      const detail = e instanceof ApiError ? e.body?.detail ?? {} : {};
      show(stopRefusal(typeof detail.error === 'string' ? detail.error : undefined), 'error', 'Stop refused');
    }
  }

  // While a build started elsewhere is running here, re-read the thread until
  // it lands (then the balance changed too).
  useEffect(() => {
    if (!running || busy || activeId === null) return;
    const id = activeId;
    const timer = window.setInterval(async () => {
      try {
        const c = await getConversation(id);
        if (activeIdRef.current !== id) return;
        // Still running and not followed here (the server let its readers
        // go for a restart, or another instance has the run): try to come
        // back to it again with this read.
        followed.current = null;
        setMessages(c.messages);
        if (!c.messages.some((m) => m.kind === 'pending')) { notifyCreditsChanged(); refreshList(); }
      } catch { /* try again next tick */ }
    }, RUNNING_POLL_MS);
    return () => window.clearInterval(timer);
  }, [running, busy, activeId, refreshList]);

  // A run this page only follows can be left for another chat: it goes on.
  function leaveFollowed(): boolean {
    if (!following.current) return !(busy || inFlight.current);
    following.current.abort();
    following.current = null;
    inFlight.current = false;
    resetLive();
    setStreamKind(null);
    return true;
  }

  async function openConversation(id: number) {
    if (!leaveFollowed()) return;
    setSidebarOpen(false);
    setActive(id);
    setMessages([]);
    setText('');
    setSizeWarning(null);
    setMismatch(null);
    setPlatform(chatPlatform(conversations.find((c) => c.id === id)?.platform));
    setComposerKey((k) => k + 1);
    setLoadingThread(true);
    try {
      const c = await getConversation(id);
      // Clicked another chat (or New chat) while this one loaded.
      if (activeIdRef.current !== id) return;
      setMessages(c.messages);
      setPlatform(chatPlatform(c.platform));
      if (chatPlatform(c.platform) === SIXM) setMode('build');
      if (isFramework(c.framework)) setFramework(c.framework);
      setTier(asTier(c.tier));
    } catch {
      if (activeIdRef.current === id) { setActive(null); setMessages([]); setPlatform(GTA5); }
    } finally {
      if (activeIdRef.current === id) setLoadingThread(false);
    }
  }

  /** False while a turn of this page runs: the chat stays. */
  function newChat(nextMode: ComposerMode = 'build'): boolean {
    if (!leaveFollowed()) return false;
    setActive(null);
    setMessages([]);
    setLoadingThread(false);
    setText('');
    setSizeWarning(null);
    setMismatch(null);
    setPlatform(GTA5);
    setMode(nextMode);
    setComposerKey((k) => k + 1);
    setSidebarOpen(false);
    return true;
  }

  /** The switch, or the notice's button: a chat that has started keeps its
   * game, so there the other one gets a new chat, with the message. */
  function pickGame(next: Platform) {
    if (locked) {
      const words = text || mismatch?.words || '';
      if (!newChat()) return;
      setText(words);
    }
    trackEvent('action', 'Switched the game');
    setPlatform(next);
    setMismatch(null);
    setSizeWarning(null);
    setQuoteNotice(null);
    if (next === SIXM) setMode('build');
  }

  // Convert and Fix are GTA V's: picked in the navbar on the other game, they
  // take the page back to it — in a new chat when this one has started, and
  // not at all while a turn of this page runs.
  useEffect(() => {
    if (askedMode === 'build' || platform !== SIXM) return;
    if (locked ? !newChat(askedMode) : busy) setMode('build');
    else if (!locked) setPlatform(GTA5);
    // Only when the mode is asked for: opening a chat of the other game sets it to Generate.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [askedMode]);

  async function onDelete(id: number) {
    try { await deleteConversation(id); } catch { /* list refresh shows the truth */ }
    if (id === activeIdRef.current) newChat();
    refreshList();
  }

  async function onRename(id: number, title: string) {
    try { await renameConversation(id, title); } catch { /* ignore */ }
    refreshList();
  }

  /** Runs one turn. Resolves true once the server accepted it (the stream
   * opened, even if the connection broke after that: the server has the
   * message and its screenshots) — false tells the Composer to give the user
   * their input back. */
  async function run(body: Omit<SendBody, 'framework' | 'platform' | 'model'> & { model?: string },
    opts: { userText?: string; userMessage?: ChatMessage; cost: number; trialOk: boolean; label: string;
      fixSource?: FixSource }): Promise<boolean> {
    const { label } = opts;
    if (!token) { trackEvent('action', `${label}: asked to sign up`); setAuthMode('register'); return false; }
    if (opts.cost > 0 && credits !== null && !covers(credits, trial, opts.cost, opts.trialOk)) {
      trackEvent('action', `${label}: showed credit packs (costs ${opts.cost}, has ${credits})`);
      setShortfall(shortfallFor(opts.cost, credits, trial?.credits ?? 0, opts.trialOk));
      return false;
    }
    if (inFlight.current) return false;
    inFlight.current = true;
    setSizeWarning(null);
    setQuoteNotice(null);
    setMismatch(null);
    trackEvent('action', label);
    resetLive();
    // Busy from the first moment: the sidebar and composer lock before the
    // conversation even exists, so a click elsewhere can't race this turn.
    setStreamKind(body.action);

    let id: number;
    const created = activeIdRef.current === null;
    try {
      id = activeIdRef.current ?? (await createConversation(platform === SIXM ? null : framework, tier)).id;
    } catch (e) {
      setStreamKind(null);
      inFlight.current = false;
      setMessages((m) => [...m, localMessage('assistant', 'error', errorMessage(e))]);
      return false;
    }
    if (activeIdRef.current === null) setActive(id);

    // What the thread held before this turn: anything new the server writes
    // in it is this turn's (see turnNotice).
    const knownIds = new Set(messages.map((m) => m.id));
    const shown = opts.userMessage ?? (opts.userText ? localMessage('user', 'text', opts.userText) : null);
    if (shown) setMessages((m) => [...m, shown]);
    let accepted = false;
    let ended: SSEEvent | null = null;  // the turn's done or error event
    let localError: ChatMessage | null = null;
    let refusal: string | undefined;  // the server's error code when it refused the turn
    let refused = false;  // the server answered before the stream opened (an ApiError)
    let lost = false;  // the stream broke off without its done/error event
    // A paid turn isn't cancelled once its code has been written — the server
    // finishes the checks and saves the outcome in this chat.
    const paid = body.action !== 'plan';
    const lostText = lostNotice(paid);
    try {
      const evt = await streamTurn(id, { model: tier, ...body, ...turnTarget(platform, framework) }, queue,
        () => { accepted = true; }, markWritten, resetLive);
      ended = evt;
      if (evt?.type === 'done') {
        trackEvent('action', `${label} finished`);
        // The fixed resource is rebuilt from the user's zip, which only this tab has.
        if (opts.fixSource && typeof evt.generation_id === 'number') rememberFixSource(evt.generation_id, opts.fixSource);
      }
      else if (evt?.type === 'error') {
        trackEvent('error', failureLog(label, body.action, typeof evt.message === 'string' ? evt.message : 'error'));
        // Cut off at the tier's output budget: the ways out, above the composer too.
        const cut = sizeWarningFromTurn(evt, body.action, tier);
        if (cut) setSizeWarning(cut);
      }
      else {
        lost = true;
        localError = localMessage('assistant', 'error', lostText);
      }
    } catch (e) {
      refused = e instanceof ApiError;
      const detail = e instanceof ApiError ? e.body?.detail ?? {} : {};
      const guardSaid = e instanceof ApiError ? guardRefusal(e.status, detail, Date.now()) : null;
      if (guardSaid) { setGuard((g) => withRefusal(g, guardSaid)); setGuardClock(Date.now()); }
      // Too big for one generation on this tier, by its size or because a
      // build like it was just cut off: said above the composer, which has
      // the message back, rather than in the thread.
      const refusedBuild = e instanceof ApiError && e.status === 409 && body.action === 'build';
      const size = refusedBuild ? sizeWarningFrom(detail, body.text ?? '', tier) : null;
      // A conversion past the lines its price covers: its price, to confirm.
      const quote = e instanceof ApiError && e.status === 409 && body.action === 'convert'
        ? convertWarningFrom(detail, String(body.model ?? '')) : null;
      // Priced by its size, above its tier's own price: the quote, to confirm.
      const sized = e instanceof ApiError && e.status === 409
        ? quoteNoticeFrom(detail, body.action, body.text ?? '', String(body.model ?? tier)) : null;
      const otherGame = e instanceof ApiError ? mismatchFrom(e.status, detail) : null;
      if (otherGame) {
        trackEvent('action', `${label}: refused, written for the other game`);
        setMismatch({ ...otherGame, words: body.text || body.plan || '' });
      } else if (sized) {
        trackEvent('action', `${label}: quoted by its size (${sized.quote.credits} credits)`);
        quoteResend.current = sized.source === 'plan'
          ? (credits) => void run({ ...body, expected_credits: credits, confirm_quote: true }, { ...opts, cost: credits })
          : null;
        setQuoteNotice(sized);
      } else if (size) {
        trackEvent('action', detail.error === 'cut_off_before' ? `${label}: refused, cut off before`
          : `${label}: warned too large (${detail.units ?? '?'} things, fits ${detail.capacity ?? '?'})`);
        setSizeWarning(size);
      } else if (quote) {
        trackEvent('action', `${label}: quoted by its lines (${detail.lines ?? '?'})`);
        setSizeWarning(quote);
      } else if (e instanceof ApiError && e.status === 402) {
        trackEvent('action', `${label}: showed credit packs`);
        // The server's verdict: `trial_standard_only` when the tier can't take the trial.
        setShortfall(shortfallFor(detail.required ?? opts.cost, detail.credits ?? credits ?? 0,
          detail.trial_credits ?? trial?.credits ?? 0, detail.error !== 'trial_standard_only'));
      } else {
        if (detail.error === 'price_changed') { reloadTiers(); reloadPrices(); }
        if (e instanceof ApiError) refusal = typeof detail.error === 'string' ? detail.error : `HTTP ${e.status}`;
        lost = !(e instanceof ApiError);
        localError = localMessage('assistant', 'error', lost ? lostText : errorMessage(e));
      }
    } finally {
      if (localError) trackEvent('error', failureLog(label, body.action, localError.content, refusal));
      resetLive();
      setStreamKind(null);
      inFlight.current = false;
      // How it ended, for Forge: a failed paid turn's hold was given back
      // before its error event was sent.
      reportOutcome(outcomeOf(body.action, ended, opts.cost > 0 ? opts.cost : null, platform === SIXM));
      refreshPlanStatus();
      // The turn's own message from its event (turnMessage) — or, when the
      // server couldn't save one, the result its done event carries.
      const own = turnMessage(ended) ?? (ended?.type === 'done' ? messageFromDone(ended) : null);
      // The balance after the thread: once it shows the turn's outcome, the
      // charge or refund is in (settleTurn).
      await settleTurn(async () => {
        try {
          const c = await getConversation(id);
          // A refused first turn wrote nothing: the empty chat it created goes,
          // and the next send starts a new one (discardRefusedChat).
          const discarded = discardRefusedChat({ created, refused }, c.messages)
            && await deleteConversation(id).then(() => true, () => false);
          // Only if the user is still on this chat — otherwise this stream's
          // completion would clobber whatever thread they've switched to.
          if (activeIdRef.current === id) {
            if (discarded) setActive(null);
            const next = withTurnMessage(c.messages, own);
            // Lost: the server's own message for the turn is the one to show —
            // the "still running" placeholder of code already written (its checks
            // finish there, charged only if delivered; the poll above brings the
            // outcome), the result, or its "cancelled". A note only when it has
            // none, and then one that says what happened.
            const notice = lost ? turnNotice(next, knownIds, { paid }) : null;
            const note = lost ? (notice ? localMessage('assistant', 'error', notice) : null) : localError;
            setMessages(note ? [...next, note] : next);
          }
        } catch {
          if (activeIdRef.current === id) setMessages((m) => withTurnMessage(localError ? [...m, localError] : m, own));
        }
      }, notifyCreditsChanged);
      // After the thread, so a discarded chat is already gone from the list.
      refreshList();
    }
    return accepted;
  }

  /** The open questions card's "Make the plan": the plan is made from the
   * idea with the answers (the server merges them). */
  function answerQuestions(answers: Record<string, string>, fw: string | null) {
    const q = messages.find((m) => m.id === openQuestionsId(messages))?.questions;
    if (!q) return;
    if (fw && isFramework(fw)) setFramework(fw);
    void run({ action: 'plan', answers }, {
      userMessage: localMessage('user', 'text', mergedText(q, answers)), cost: 0, trialOk: true,
      label: 'Plan: answered the questions',
    });
  }

  /** "Plan anyway" (accounts that bought credits): the idea as it was. */
  function skipQuestions() {
    const q = messages.find((m) => m.id === openQuestionsId(messages))?.questions;
    if (!q) return;
    void run({ action: 'plan', skip_questions: true }, {
      userMessage: localMessage('user', 'text', q.idea), cost: 0, trialOk: true, label: 'Plan: planned without answers',
    });
  }

  function send(message: string, imageIds: number[] = []): Promise<boolean> {
    const images = imageIds.length ? { image_ids: imageIds } : {};
    const userMessage = {
      ...localMessage('user', 'text', message),
      ...(imageIds.length ? { images: imageIds.map((id) => ({ id, media_type: '', width: 0, height: 0, available: true, expires_at: null })) } : {}),
    };
    const shots = imageIds.length ? ` + ${imageIds.length} screenshot${imageIds.length === 1 ? '' : 's'}` : '';
    if (planOn) {
      // The turn would carry the card's unsent edit: never one over the cap.
      const tooLong = planEditTooLong(planEdit.current, limits.plan_chars);
      if (tooLong) {
        show(tooLong, 'error');
        return Promise.resolve(false);
      }
      return run({ ...planTurn(message, planEdit.current), ...images },
        { userMessage, cost: 0, trialOk: true, label: `Plan${shots}` });
    }
    // A way of the offer sends through the composer like its own button does.
    const split = splitChoice.current;
    splitChoice.current = null;
    // A confirmed size quote (a build sent with screenshots) goes the same way.
    const quoted = quoteChoice.current;
    quoteChoice.current = null;
    const price = split?.price ?? quoted ?? buildPrice(tiers?.[tier], imageIds.length > 0 || threadShots);
    return run({ action: 'build', text: message, expected_credits: price ?? undefined, ...images,
      ...(split ? splitTurn(split.kind, split.price) : {}), ...(quoted !== null && !split ? { confirm_quote: true } : {}) },
      { userMessage, cost: price ?? 0, trialOk,
        label: `${hasBuild ? 'Update' : 'Build'}${splitTag(split?.kind)} · ${tiers?.[tier]?.label ?? tier}${shots}` });
  }

  // A way of the offer: in parts at its price, or a core first version. A
  // refused Plan-off message goes out again through the composer, which holds
  // it; a plan card's Generate and a turn that was cut off build the thread's
  // latest plan again.
  function buildSplit(kind: SplitKind) {
    const price = splitCredits(sizeWarning, kind);
    if (!sizeWarning || price === null) return;
    if (sizeWarning.source !== 'message') {
      generateFromPlan(undefined, { kind, price });
      return;
    }
    splitChoice.current = { kind, price };
    composerRef.current?.submit();
    splitChoice.current = null;  // the composer had nothing to send
  }

  // "Plan a smaller first version": Plan on, and the composer asks for it
  // (with a refused message, which the composer holds again, under it).
  function planSmaller() {
    trackEvent('action', 'Too large: plan a smaller first version');
    setPlanOn(true);
    setText(smallerPlanText(text));
    setSizeWarning(null);
  }

  function fix(turn: FixTurn): Promise<boolean> {
    const { source } = turn;
    const userMessage: ChatMessage = {
      ...localMessage('user', 'fix_request', turn.errorText),
      fix_request: { source: source.label, error: turn.errorText, note: turn.note, framework,
        files: source.files.length, other_files: source.otherFiles.length, code_bytes: source.codeBytes },
    };
    return run({
      action: 'fix', model: turn.tier, text: turn.note, error_text: turn.errorText, source_name: source.label,
      files: source.files, other_files: source.otherFiles, expected_credits: turn.cost,
      ...(turn.confirmQuote ? { confirm_quote: true } : {}),
    }, { userMessage, cost: turn.cost, trialOk: !!tiers?.[turn.tier]?.trial,
      label: `Fix · ${tiers?.[turn.tier]?.label ?? turn.tier}`, fixSource: source });
  }

  function generateFromPlan(editedPlan?: string, split?: { kind: SplitKind; price: number }) {
    if (cost === null) return;
    const price = split?.price ?? cost;
    void run({ action: 'build', expected_credits: price, ...(editedPlan ? { plan: editedPlan } : {}),
      ...(split ? splitTurn(split.kind, split.price) : {}) },
      { cost: price, trialOk, label: `Build from plan${splitTag(split?.kind)} · ${tiers?.[tier]?.label ?? tier}` });
  }

  // A conversion past the lines its tier's price covers is refused once with
  // its price (too_large_to_convert); "Convert · N credits" above the composer
  // sends it again through the composer, confirmed at that price.
  // Priced by its size (lib/quote.ts) the composer already shows the quote:
  // the turn carries its confirmation, and `part` when one part is converted.
  function convert(code: string, from: Framework, note: string, convertCost: number, tierKey: string,
    quoted?: { confirmQuote?: boolean; part?: string }) {
    const split = splitChoice.current;
    splitChoice.current = null;
    const price = split?.price ?? convertCost;
    const part = quoted?.part ? ` (${quoted.part})` : '';
    return run({ action: 'convert', code, from_framework: from, text: note, model: tierKey, expected_credits: price,
      ...(split ? { confirm_large: true } : {}), ...(quoted?.confirmQuote ? { confirm_quote: true } : {}),
      ...(quoted?.part ? { part: quoted.part } : {}) },
      { userText: `Convert ${from} → ${framework}${part}${note ? `: ${note}` : ''}`, cost: price,
        trialOk: !!tiers?.[tierKey]?.trial,
        label: split ? 'Convert (confirmed)' : quoted?.part ? 'Convert (one part)' : 'Convert' });
  }

  // The quote above the composer, confirmed: a message goes out again through
  // the composer, which holds it (and its screenshots); a plan card's
  // Generate is sent again as it was.
  function confirmQuote() {
    if (!quoteNotice) return;
    const { credits } = quoteNotice.quote;
    trackEvent('action', `Quote: confirmed (${credits} credits)`);
    if (quoteNotice.source === 'plan' && quoteResend.current) {
      quoteResend.current(credits);
      return;
    }
    quoteChoice.current = credits;
    composerRef.current?.submit();
    quoteChoice.current = null;  // the composer had nothing to send
  }

  function confirmConvert() {
    const price = splitCredits(sizeWarning, 'parts');
    if (sizeWarning?.source !== 'convert' || price === null) return;
    trackEvent('action', 'Convert: confirmed the price');
    splitChoice.current = { kind: 'parts', price };
    composerRef.current?.submit();
    splitChoice.current = null;  // the composer had nothing to send
  }

  const tierLabel = tiers?.[tier]?.label ?? tier;
  const empty = messages.length === 0 && !stream;
  // A new chat stands on orange (index.css .chat-main.is-empty).
  const newThread = empty && !loadingThread;
  const tone = newThread ? 'band-hot' : '';
  const biggerTier = sizeWarning?.biggerTier ?? null;
  const partsPrice = splitCredits(sizeWarning, 'parts');
  const corePrice = splitCredits(sizeWarning, 'core');
  // Each way the server offers, with its price on the button; the larger
  // tier when it writes it in one generation; the planner, which is free.
  const sizeNote = sizeWarningShown(sizeWarning, { text, tier, mode, planOn }) ? (
    <div className="notice notice-warn" role="status">
      <Icon name="warning" />
      <div>
        <p>{sizeWarning.message}</p>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          {sizeWarning.source === 'convert' && partsPrice !== null && (
            <button type="button" className="btn-primary btn-sm" onClick={confirmConvert}>
              {convertConfirmLabel(partsPrice, !!sizeWarning.inParts, isMetered(prices, 'convert'))}
            </button>
          )}
          {sizeWarning.source !== 'convert' && partsPrice !== null && (
            <button type="button" className="btn-primary btn-sm" onClick={() => buildSplit('parts')}>
              {splitLabel('parts', partsPrice, isMetered(prices, 'parts'))}
            </button>
          )}
          {corePrice !== null && (
            <button type="button" className="btn-outline btn-sm" onClick={() => buildSplit('core')}>
              {splitLabel('core', corePrice)}
            </button>
          )}
          {biggerTier && tiers?.[biggerTier] && (
            <button type="button" className="btn-ghost btn-sm" onClick={() => setTier(biggerTier as Tier)}>
              Use {tiers[biggerTier].label}
            </button>
          )}
          {planSmallerOffered(sizeWarning) && (
            <button type="button" className="btn-ghost btn-sm" onClick={planSmaller}>Plan a smaller first version</button>
          )}
        </div>
      </div>
    </div>
  ) : null;
  // A build sent with screenshots, priced by its size: the quote, and the
  // button that sends it again at that price.
  const quoteNote = quoteNoticeShown(quoteNotice, { text, tier, mode }) && !(planOn && quoteNotice.source === 'message') ? (
    <div className="notice notice-warn" role="status">
      <Icon name="credits" />
      <div>
        <p>{quoteLineOf(quoteNotice)}</p>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <button type="button" className="btn-primary btn-sm" onClick={confirmQuote}>{quoteConfirmLabel(quoteNotice)}</button>
          <span className="text-xs text-subtle">Not delivered? Not charged.</span>
        </div>
      </div>
    </div>
  ) : null;
  const gameNote = mismatch && (
    <GameMismatch notice={mismatch} current={platform} locked={locked} onSwitch={pickGame} />
  );
  // Why send is off — or, with send open, why a plan card's Generate is.
  const shownGuard = sendGuard ?? paidGuard;
  const guardNote = shownGuard ? (
    <div className={`notice ${shownGuard.kind === 'blocked' ? 'notice-error' : 'notice-warn'}`} role="status">
      <Icon name={shownGuard.kind === 'blocked' ? 'lock' : 'warning'} />
      <span>
        {shownGuard.kind === 'blocked'
          ? <>{shownGuard.message}{shownGuard.contact && <>{' '}<a className="link" href={shownGuard.contact}>Email us</a></>}</>
          : pauseText(shownGuard, Date.now())}
      </span>
    </div>
  ) : null;
  // Build ideas only in Generate mode (the composer's tabs offer the others);
  // they are FiveM scripts.
  const ideas = platform === SIXM ? [] : emptyState(mode).examples;
  const creditNote = !token ? null : outOfCredits ? (
    <div className="notice notice-accent">
      <Icon name="credits" />
      <span>
        You're out of credits.{' '}
        {/* One line on a phone: above Convert's open controls the whole
            sentence left the thread no room and pushed the composer off screen. */}
        <span className="hidden md:inline">
          Plans are still free — turn Plan on to shape an idea.
          To generate or convert, pick a credit pack (pack credits never expire) or a monthly plan.{' '}
        </span>
        <Link to="/pricing" className="link">See pricing</Link>
      </span>
    </div>
  ) : controls.shortNote ? (
    <div className="notice notice-warn">
      <Icon name="credits" />
      <span>
        {tierLabel} costs {creditsText(cost!)} — you have {credits}.{' '}
        {!trialOk && trial ? `${t('credits.trialStandardOnly')} ` : ''}
        {switchTo && switchTo.tier !== tier && (
          <button type="button" className="link" onClick={() => setTier(switchTo.tier as Tier)}>Use {switchTo.label}</button>
        )}{' '}
        <Link to="/pricing" className="link">Buy credits</Link>
      </span>
    </div>
  ) : null;

  return (
    <>
      <div className={`chat-shell ${token ? '' : 'no-sidebar'} ${panelOn ? 'has-panel' : ''}`}>
        {token && (
          <ChatSidebar
            conversations={conversations}
            activeId={activeId}
            open={sidebarOpen}
            busy={busy}
            query={query}
            onQuery={setQuery}
            loading={listLoading}
            hasMore={hasMore}
            onLoadMore={loadMore}
            onClose={() => setSidebarOpen(false)}
            onSelect={openConversation}
            onNew={() => newChat()}
            onRename={onRename}
            onDelete={onDelete}
          />
        )}
        <section className={`chat-main ${newThread ? 'is-empty' : ''}`}>
          {token && (
            <div className="chat-topbar">
              <button type="button" className="chat-icon-btn" onClick={() => setSidebarOpen(true)}>
                <Icon name="menu" /> History
              </button>
              <button type="button" className="chat-icon-btn" disabled={busy} onClick={() => newChat()}>
                <Icon name="plus" /> New chat
              </button>
            </div>
          )}
          {wide && shown !== null && panelHidden && !loadingThread && (
            <button type="button" className="chat-icon-btn chat-panel-open" onClick={() => hidePanel(false)}>
              <Icon name="panelLeft" /> Open the side panel
            </button>
          )}
          <div className={`chat-scroll ${tone}`}>
            {loadingThread ? (
              <div className="chat-empty" aria-live="polite">
                <div className="flex justify-center"><Spinner size={28} /></div>
                <p className="chat-empty-body">Loading the chat…</p>
              </div>
            ) : empty ? (
              <div className="chat-empty">
                {platform === SIXM ? <GameIntro /> : mode === 'fix' ? (
                  <>
                    <h1 className="chat-empty-title">What's broken?</h1>
                    <p className="chat-empty-body">
                      Attach the resource and paste the console error. You get it back fixed — every change shown,
                      everything else exactly as it was. A fix that doesn't pass the checks isn't charged.
                    </p>
                  </>
                ) : mode === 'convert' ? (
                  <>
                    <h1 className="chat-empty-title">What are we converting?</h1>
                    <p className="chat-empty-body">
                      Attach a resource and move it between QBCore, ESX and Qbox. Every file comes back checked — a
                      conversion that fails isn't charged.
                    </p>
                  </>
                ) : (
                  <>
                    <h1 className="chat-empty-title">Build a FiveM script with AI</h1>
                    <p className="chat-empty-body">
                      Describe a FiveM script and get every file, checked, with a README. You can attach a screenshot of a
                      UI to rebuild it.
                    </p>
                  </>
                )}
                {!token && (
                  <p className="mt-2 text-muted">
                    <button type="button" className="link" onClick={() => setAuthMode('register')}>Sign up</button> or{' '}
                    <button type="button" className="link" onClick={() => setAuthMode('login')}>log in</button> to generate. Your chats are saved to your account.
                  </p>
                )}
              </div>
            ) : (
              <MessageList
                messages={withoutPlaceholder(messages, !!stream)}
                stream={stream}
                onStop={canStop(stream) ? stop : undefined}
                resourceTitle={conversations.find((c) => c.id === activeId)?.title ?? ''}
                actions={{
                  framework: platform === SIXM ? null : framework,
                  onUseFramework: (fw) => { if (isFramework(fw)) setFramework(fw); },
                  generateLabel: `Generate · ${cost !== null ? creditsText(cost) : '…'}`,
                  generateNote: prices?.credits_v2 && cost !== null && token
                    ? usageLine(cost, credits, { trial: trialOk ? trial?.credits : 0 }) : undefined,
                  canGenerate: controls.canGenerate && !paidGuard,
                  canEdit: controls.canEdit,
                  onGenerate: generateFromPlan,
                  onEdit: onPlanEdit,
                  note: freeCreditLine(planStatus, tier, tiers?.plus?.label),
                }}
                guided={{
                  canSkip: !!planStatus?.can_skip_questions,
                  busy: busy || loadingThread,
                  onAnswer: answerQuestions,
                  onSkip: skipQuestions,
                }}
                panel={panelOn ? { shown: shown ? resultKey(shown) : null, onPick: pickResult } : null}
                onPatch={patchMessage}
              />
            )}
          </div>
          <div className={`chat-composer-wrap ${tone}`}>
            {tiersFailed && (
              <p className="chat-warning text-center mb-2">
                Couldn't load prices. <button type="button" className="link" onClick={reloadTiers}>Try again</button>
              </p>
            )}
            {/* Why send or a plan's Generate is locked, right above them: at the
                end of the thread or past the empty chat's cards it sat under
                the fold, and only a grey button showed. */}
            {creditNote && !busy && !loadingThread && <div className="mx-auto mb-2 max-w-[920px]">{creditNote}</div>}
            {sizeNote && !busy && !loadingThread && <div className="mx-auto mb-2 max-w-[920px]">{sizeNote}</div>}
            {quoteNote && !busy && !loadingThread && <div className="mx-auto mb-2 max-w-[920px]">{quoteNote}</div>}
            {gameNote && !busy && !loadingThread && <div className="game-mismatch mx-auto mb-2 max-w-[920px]">{gameNote}</div>}
            {guardNote && !busy && <div className="mx-auto mb-2 max-w-[920px]">{guardNote}</div>}
            <Composer
              ref={composerRef}
              key={composerKey}
              mode={mode}
              onMode={setMode}
              framework={framework}
              onFramework={setFramework}
              tier={tier}
              onTier={setTier}
              tiers={tiers}
              planOn={planOn}
              onPlanOn={setPlanOn}
              planLocked={guidedLock ? PLAN_LOCKED_NOTE : null}
              plansLeft={planStatus?.left ?? null}
              text={text}
              onText={setText}
              hasBuild={hasBuild}
              hasFix={hasFix}
              newThread={messages.length === 0}
              busy={busy || loadingThread}
              paidLocked={running}
              blocked={mode === 'build' ? !planOn && short : outOfCredits}
              guardLocked={sendGuard !== null}
              onSend={send}
              onConvert={convert}
              onFix={fix}
              signedIn={!!token}
              prices={prices}
              balance={credits}
              trialCredits={trial?.credits ?? 0}
              threadShots={threadShots}
              game={gameShown(games, platform) ? { value: platform, locked, onPick: pickGame } : null}
            />
            {token && credits !== null && !outOfCredits && (
              <p className="chat-hint mx-auto max-w-[920px]">
                Balance: {creditsText(credits)}{trial ? ` · ${trialText(t, trial)}` : ''} · failed generations are never charged
              </p>
            )}
          </div>
          {empty && !loadingThread && (
            // Under the input: ideas to start from (Generate only), and for a
            // signed-out visitor what ScriptForge is.
            <div className="chat-starters">
              {ideas.length > 0 && (
                <div className="chat-examples" role="group" aria-label="Ideas to start from">
                  {ideas.map((ex) => (
                    <button key={ex} type="button" onClick={() => { setMode('build'); setText(ex); }}>
                      {ex}<Icon name="plus" />
                    </button>
                  ))}
                </div>
              )}
              {!token && mode === 'build' && <ScriptForgeIntro />}
            </div>
          )}
        </section>
        {panelOn && shown && (
          <aside className="chat-panel" aria-label="Result">
            <div className="chat-panel-bar">
              <span className="truncate">
                <b>Result</b>
                {results.length > 1 ? ` ${results.indexOf(shown) + 1} of ${results.length}` : ''}
              </span>
              {results.length > 1 && (
                <span className="flex items-center">
                  <button
                    type="button"
                    className="chat-icon-btn"
                    aria-label="Show the earlier result"
                    disabled={results.indexOf(shown) === 0}
                    onClick={() => setPicked(resultKey(results[results.indexOf(shown) - 1]))}
                  >
                    <span className="inline-flex rotate-180"><Icon name="arrowRight" /></span>
                  </button>
                  <button
                    type="button"
                    className="chat-icon-btn"
                    aria-label="Show the later result"
                    disabled={results.indexOf(shown) === results.length - 1}
                    onClick={() => setPicked(resultKey(results[results.indexOf(shown) + 1]))}
                  >
                    <Icon name="arrowRight" />
                  </button>
                </span>
              )}
              <button type="button" className="chat-icon-btn ml-auto" onClick={() => hidePanel(true)}>
                <Icon name="close" /> Close panel
              </button>
            </div>
            <div className="chat-panel-scroll">
              <ResultCard
                key={resultKey(shown)}
                m={shown}
                resourceTitle={conversations.find((c) => c.id === activeId)?.title ?? ''}
                onPatch={patchMessage}
              />
            </div>
          </aside>
        )}
      </div>
      <AuthModal mode={authMode} onClose={() => setAuthMode(null)} onSwitchMode={setAuthMode} />
      <UpgradeModal
        open={shortfall !== null}
        required={shortfall?.required}
        balance={shortfall?.balance}
        trial={shortfall?.trial}
        trialOnly={shortfall?.trialOnly}
        oneBucket={shortfall?.oneBucket}
        onClose={() => setShortfall(null)}
      />
    </>
  );
}
