import { useCallback, useEffect, useLayoutEffect, useMemo, useReducer, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import Icon from '../Icon';
import DiffView from './DiffView';
import { useToast } from '../../lib/toast';
import { notifyCreditsChanged, useCredits } from '../../lib/credits';
import { usageLine } from '../../lib/creditsV2';
import { usePrices } from '../../lib/prices';
import { trackEvent } from '../../lib/presence';
import { creditsText } from '../../lib/scriptforge';
import type { ChatFile } from '../../lib/chat';
import type { FixChange } from '../../lib/fix';
import type { VerificationReport } from '../../lib/verification';
import {
  PREVIEW_FRAME_SRC, PREVIEW_HEIGHT, PREVIEW_WIDTH, answerFor, assemblePreview, callbackAnswers, elementLabel, eventLabel,
  readPreviewMessage, type PickedElement, type PreviewMessage, type PreviewRect,
} from '../../lib/nuiPreview';
import {
  abortOnClose, anotherLookLabel, anotherLookRequest, anotherLookShown, anotherLookTitle, changedText, designReducer,
  editLabel, editRequest, fitFrame, freeEditsBadge, initialDesign, inputBox, loadPlan, newerOnServer, nextStep, pinChip,
  pinPoint, sendCheck, toCanvas, versionName, viewOptions, type ViewPick,
} from '../../lib/designMode';
import {
  editElement, getUiInfo, readUiJob, redesignUi, restoreUi, undoUi, type UiInfo, type UiJobOutcome, type UiJobResult,
  type UndoResult,
} from '../../lib/uiEdit';
import { BLOCK_CODES, PAUSE_CODES, charCount, counterText, counterVisible } from '../../lib/limits';
import { useLimits } from '../../lib/useLimits';
import { useNuiFonts } from '../../lib/useNuiFonts';

/** What the files card shows after an edit, a new design, an undo or a restore. */
export interface UiView { files: ChatFile[]; version: number; verification?: VerificationReport | null }

interface LogEntry { id: number; kind: 'callback' | 'event' | 'error' | 'blocked'; title: string; detail?: string }

type ChatEntry =
  | { id: number; kind: 'user'; text: string; element: string }
  | { id: number; kind: 'result'; text: string; version: number; changes: FixChange[]; charged: number }
  | { id: number; kind: 'failed'; what: 'edit' | 'redesign'; detail: string; text: string; retry: boolean }
  | { id: number; kind: 'lost'; detail: string }
  | { id: number; kind: 'info'; text: string };
type NewEntry = ChatEntry extends infer E ? (E extends ChatEntry ? Omit<E, 'id'> : never) : never;

const MAX_LOG = 60;
const FLASH_MS = 2000;
const BUSY_POLL_MS = 4000;
/** A message's role as the developer tools name it: state, screen · Settings, close. */
const roleText = (ev: { role?: string; screen?: string | null }) =>
  (ev.role === 'screen' ? `screen${ev.screen ? ` · ${ev.screen}` : ''}` : ev.role ?? '');
let ids = 0;
// Refusals a Retry can't change: too large, or the abuse guard's pause or
// block (a retry inside the pause only counts against it).
const NO_RETRY = new Set<string>(['too_large', 'input_too_large', ...PAUSE_CODES, ...BLOCK_CODES]);

const NARROW = '(max-width: 767px)';
function useNarrow(): boolean {
  const [narrow, setNarrow] = useState(() => typeof window !== 'undefined' && !!window.matchMedia?.(NARROW).matches);
  useEffect(() => {
    const m = window.matchMedia?.(NARROW);
    if (!m) return;
    const on = () => setNarrow(m.matches);
    m.addEventListener('change', on);
    return () => m.removeEventListener('change', on);
  }, []);
  return narrow;
}

/** Design mode (2026-10-26): a resource's NUI page, full screen, in the
 * sandboxed preview frame (lib/nuiPreview.ts), with the history on the left.
 * Two modes, switched at the top left (or with S): Use page — clicks reach
 * the page, as in the game (a phone has to be unlocked before its apps can
 * be changed) — and Edit: click anything, say what to change in the box
 * beside it and press Enter: one element edit (1 credit; the API's
 * edit_credits) that comes back as a new version: the page reloads, the
 * element flashes, the history shows what changed with its diff and Undo. A
 * new design (2 credits) redraws the whole page — or, for a big UI, restyles
 * it with edits; both are charged only when delivered. The versions and the Developer tools (the Lua's events and the
 * page's NUI callbacks) sit in the … menu. Below md it is a preview only.
 * The layout math and the pick are lib/designMode.ts. */
export default function DesignMode({ generationId, files, version, resourceName, title, onApplied, onClose }: {
  generationId: number | null;
  files: ChatFile[];
  version: number;
  resourceName?: string;
  title: string;
  onApplied: (view: UiView) => void;
  onClose: () => void;
}) {
  const { show } = useToast();
  // The server's caps on an edit's words (GET /limits).
  const limits = useLimits();
  const caps = { each: limits.ui_instruction_chars, total: limits.ui_instructions_chars };
  const narrow = useNarrow();
  const [d, dispatch] = useReducer(designReducer, undefined, initialDesign);
  const dRef = useRef(d);
  dRef.current = d;
  const rootRef = useRef<HTMLDivElement>(null);
  const frameRef = useRef<HTMLIFrameElement>(null);
  const canvasRef = useRef<HTMLDivElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const [canvas, setCanvas] = useState({ w: 0, h: 0 });
  const [info, setInfo] = useState<UiInfo | null>(null);
  const [infoFailed, setInfoFailed] = useState(false);
  // Each page load is a frame of its own (key); `loadedKey` is the frame that
  // said it loaded, so a late answer never counts for the next one.
  const [frameKey, setFrameKey] = useState(0);
  const [loadedKey, setLoadedKey] = useState(-1);
  const frameKeyRef = useRef(frameKey);
  frameKeyRef.current = frameKey;
  const openedKey = useRef(-1);
  // What the page shows (the Screen control) and the step of showing it
  // (lib/designMode.ts loadPlan); a check the frame has yet to answer.
  const [view, setView] = useState<ViewPick>('auto');
  const [step, setStep] = useState(0);
  const stepRef = useRef(step);
  stepRef.current = step;
  const pendingCheck = useRef<{ key: number; step: number } | null>(null);
  const [hover, setHover] = useState<{ rect: PreviewRect; tag: string } | null>(null);
  const [log, setLog] = useState<LogEntry[]>([]);
  const [payloadEdit, setPayloadEdit] = useState<{ index: number; text: string; error: string } | null>(null);
  const [entries, setEntries] = useState<ChatEntry[]>([]);
  const [openDiff, setOpenDiff] = useState<number | null>(null);
  const [note, setNote] = useState('');
  const [menuOpen, setMenuOpen] = useState(false);
  const menuOpenRef = useRef(menuOpen);
  menuOpenRef.current = menuOpen;
  // Use page (the default): clicks reach the page — its buttons, its screens,
  // its callbacks — as in the game. Edit: a click picks the element.
  const [interact, setInteract] = useState(true);
  const [job, setJob] = useState<null | { kind: 'edit' | 'redesign'; checking: boolean }>(null);
  const jobRef = useRef(false);
  const jobNow = useRef(job);
  jobNow.current = job;
  const abortRef = useRef<AbortController | null>(null);
  const closedRef = useRef(false);
  const versionRef = useRef(version);
  versionRef.current = version;
  const appliedRef = useRef(onApplied);
  appliedRef.current = onApplied;
  const [flashes, setFlashes] = useState<{ id: string; selector: string }[]>([]);
  const [flashRects, setFlashRects] = useState<Record<string, PreviewRect | null>>({});
  const flashNext = useRef<string[]>([]);
  const [hint, setHint] = useState<string | null>(null);

  const resource = resourceName || info?.resource_name || 'resource';
  // What the page's NUI callbacks get: the Lua's answers (an MDT search gets
  // the server's rows), else {"ok":true}.
  const callbacks = info?.callbacks ?? null;
  const answers = useMemo(() => callbackAnswers(callbacks), [callbacks]);
  const pageOwn = useMemo(() => assemblePreview(files, resource)?.ownPreview ?? false, [files, resource]);
  const plan = useMemo(() => loadPlan(info, pageOwn, view), [info, pageOwn, view]);
  const planRef = useRef(plan);
  planRef.current = plan;
  const mode = plan[Math.min(step, plan.length - 1)]?.mode ?? (pageOwn ? 'own' : 'game');
  const views = viewOptions(info, pageOwn);
  // The page's own fonts (lib/nuiFonts.ts), from this site as data: URLs.
  const fonts = useNuiFonts(files);
  const fontCss = fonts.css;
  const preview = useMemo(() => assemblePreview(files, resource, { callbacks, mode, fontCss }),
    [files, resource, callbacks, mode, fontCss]);
  // The frame waits for the answers and the fonts, so it loads once.
  const frameReady = (info !== null || infoFailed || generationId === null) && fonts.ready;
  const fit = fitFrame(canvas.w, canvas.h, narrow ? 12 : 24);
  const post = (msg: Record<string, unknown>) => frameRef.current?.contentWindow?.postMessage(msg, '*');
  const price = info?.edit_credits ?? 0;
  const freeLeft = info?.free_edits_left ?? 0;
  // Credits v2: what an edit or a new design will use and what can pay for
  // it, said before either is sent. Nothing before the switch.
  const { prices } = usePrices();
  const { credits: balance, trial: trialBalance } = useCredits();
  const usage = (cost: number) => (prices?.credits_v2 && cost > 0
    ? usageLine(cost, balance, { trial: trialBalance?.credits }) : null);
  const busy = job !== null || !!info?.busy;
  const canEdit = generationId !== null && !narrow && !!info;

  // A new page — an edit, a new design, an undo, the page run another way: a
  // fresh frame, its messages again.
  const shownHtml = useRef(preview?.html);
  useEffect(() => {
    if (shownHtml.current === preview?.html) return;
    shownHtml.current = preview?.html;
    setFrameKey((k) => k + 1);
  }, [preview?.html]);
  // New files show from the start of the pick (it survives the edit, Undo and a restore).
  const shownFiles = useRef(files);
  useEffect(() => {
    if (shownFiles.current === files) return;
    shownFiles.current = files;
    stepRef.current = 0;
    setStep(0);
  }, [files]);

  const loadInfo = useCallback(async () => {
    if (generationId === null) return;
    try {
      const fresh = await getUiInfo(generationId);
      setInfo(fresh);
      setInfoFailed(false);
      if (!newerOnServer(fresh.version, versionRef.current, jobRef.current)) return;
      const full = await getUiInfo(generationId, true);
      if (full.files && !jobRef.current) {
        appliedRef.current({ files: full.files, version: full.version, verification: full.verification ?? null });
      }
    } catch {
      setInfoFailed(true);
    }
  }, [generationId]);
  useEffect(() => { void loadInfo(); }, [loadInfo, version]);

  // A job of another tab, or one left running: nothing else says when it ends.
  useEffect(() => {
    if (!info?.busy || job) return undefined;
    const timer = window.setInterval(() => { void loadInfo(); }, BUSY_POLL_MS);
    return () => window.clearInterval(timer);
  }, [info?.busy, job, loadInfo]);

  // Closing keeps the status line's word: a job still being written is cancelled.
  useEffect(() => {
    closedRef.current = false;
    return () => {
      closedRef.current = true;
      if (abortOnClose(jobNow.current)) abortRef.current?.abort();
    };
  }, []);

  // In Edit, clicking the page picks an element — unless an edit runs.
  useEffect(() => {
    dispatch({ type: 'picking', on: canEdit && !job && !interact });
  }, [canEdit, job, interact]);

  // Full screen: the page behind stays still, and the keyboard starts here.
  useEffect(() => {
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    rootRef.current?.focus();
    return () => { document.body.style.overflow = prev; };
  }, []);

  // Fit the 1920 × 1080 page to the canvas, again on every resize.
  useLayoutEffect(() => {
    const el = canvasRef.current;
    if (!el) return;
    const measure = () => setCanvas({ w: el.clientWidth, h: el.clientHeight });
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [narrow]);

  const addEntry = (entry: NewEntry) => setEntries((list) => [...list, { ...entry, id: ++ids } as ChatEntry]);
  const addLog = (kind: LogEntry['kind'], heading: string, detail?: string) =>
    setLog((l) => [{ id: ++ids, kind, title: heading, detail }, ...l].slice(0, MAX_LOG));

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [entries.length, job]);

  function sendEvent(payload: Record<string, unknown>, label: string, auto = false) {
    post({ rpforge: 'event', payload });
    addLog('event', `${auto ? 'Sent on load' : 'Sent'} ${label}`, JSON.stringify(payload).slice(0, 400));
  }

  // The elements the frame keeps reporting: the picked one, and the ones flashing.
  const trackItems = useMemo(() => [
    ...d.pins.map((p) => ({ id: p.id, selector: p.element.selector })),
    ...flashes,
  ], [d.pins, flashes]);
  const trackKey = JSON.stringify(trackItems);
  useEffect(() => {
    if (loadedKey === frameKey) post({ rpforge: 'track', items: trackItems });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [trackKey, loadedKey, frameKey]);
  useEffect(() => {
    if (loadedKey === frameKey) post({ rpforge: 'picker', on: d.picking });
    if (!d.picking) setHover(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [d.picking, loadedKey, frameKey]);

  // The frame's messages, through one listener that always sees this render.
  const onFrameMessage = useRef<(msg: PreviewMessage) => void>(() => {});
  onFrameMessage.current = (msg) => {
    switch (msg.type) {
      case 'ready':
        if (preview) post({ rpforge: 'render', html: preview.html });
        break;
      case 'loaded':
        setLoadedKey(frameKeyRef.current);
        break;
      case 'callback':
        addLog('callback', `POST ${msg.name}`,
          `${msg.body ? `${msg.body} → ` : ''}answered ${answerFor(msg.name, answers)}`.slice(0, 400));
        break;
      case 'blocked':
        addLog('blocked', 'Blocked a network request', msg.url);
        break;
      case 'error':
        addLog('error', msg.message, msg.line ? `line ${msg.line}` : undefined);
        break;
      case 'hover':
        setHover(dRef.current.picking && msg.rect ? { rect: msg.rect, tag: msg.tag } : null);
        break;
      case 'picked':
        pick(msg.element, msg.rect);
        break;
      case 'rects': {
        const pins: Record<string, PreviewRect | null> = {};
        const flashing: Record<string, PreviewRect | null> = {};
        Object.entries(msg.rects).forEach(([id, rect]) => { (id.startsWith('flash-') ? flashing : pins)[id] = rect; });
        if (Object.keys(pins).length) dispatch({ type: 'rects', rects: pins });
        if (Object.keys(flashing).length) setFlashRects((r) => ({ ...r, ...flashing }));
        break;
      }
      case 'visibility': {
        // Nothing shows after this step: the next one (lib/designMode.ts loadPlan).
        const asked = pendingCheck.current;
        pendingCheck.current = null;
        if (!msg.visible && asked && asked.key === frameKeyRef.current && asked.step === stepRef.current) advance();
        break;
      }
      case 'revealed':
        addLog('event', 'Showed the page\'s hidden parts', `${msg.count} top-level element${msg.count === 1 ? '' : 's'}`);
        break;
      case 'key':
        if (msg.key === 'Escape') escape();
        else toggleInteract();
        break;
      default:
        break;
    }
  };
  useEffect(() => {
    const listener = (event: MessageEvent) => {
      const msg = readPreviewMessage(event, frameRef.current?.contentWindow);
      if (msg) onFrameMessage.current(msg);
    };
    window.addEventListener('message', listener);
    return () => window.removeEventListener('message', listener);
  }, []);

  // One step of showing the page: its messages, then (when it asks) whether
  // anything shows — a step that shows nothing hands on to the next.
  function runStep(index: number) {
    const s = planRef.current[index];
    if (!s) return;
    if (s.fresh) setHint(null);
    if (s.mode === 'own' && s.fresh) addLog('event', 'The page opened itself with its own sample data (its browser preview)');
    for (const m of s.send) {
      if (m.rpforge === 'event') {
        const ev = m.index !== undefined ? info?.events[m.index] : undefined;
        sendEvent(m.payload, ev ? `${eventLabel(ev)}${ev.role ? ` (${roleText(ev)})` : ''}` : 'event', true);
      } else {
        post({ rpforge: 'reveal' });
      }
    }
    if (s.hint) setHint(s.hint);
    if (!s.check) return;
    const key = frameKeyRef.current;
    window.setTimeout(() => {
      if (frameKeyRef.current !== key || stepRef.current !== index) return;
      pendingCheck.current = { key, step: index };
      post({ rpforge: 'check' });
    }, 600);
  }

  function advance() {
    const n = nextStep(planRef.current, stepRef.current);
    if (n === null) return;
    const next = planRef.current[n];
    const sameFrame = next.mode === planRef.current[stepRef.current]?.mode;
    stepRef.current = n;
    setStep(n);
    if (!next.fresh) runStep(n);
    else if (sameFrame) setFrameKey((k) => k + 1);       // else the page is run another way: its html changes
  }

  // From the first step again: a pick in the Screen control, Reload the page.
  function restart(pick: ViewPick = view) {
    const first = loadPlan(info, pageOwn, pick)[0];
    stepRef.current = 0;
    setStep(0);
    if (!first || first.mode === mode) setFrameKey((k) => k + 1);
  }

  function pickView(pick: ViewPick) {
    setView(pick);
    setMenuOpen(false);
    trackEvent('action', 'Design mode: screen');
    restart(pick);
  }

  // Once the page has loaded and the events are known: show it the way the
  // pick says (lib/designMode.ts loadPlan), and flash what the last edit changed.
  useEffect(() => {
    if (loadedKey !== frameKey || openedKey.current === frameKey || (!info && !infoFailed && generationId !== null)) return;
    openedKey.current = frameKey;
    pendingCheck.current = null;
    runStep(stepRef.current);
    const selectors = flashNext.current;
    flashNext.current = [];
    if (selectors.length) {
      const now = Date.now();
      setFlashRects({});
      setFlashes(selectors.map((selector, i) => ({ id: `flash-${now}-${i}`, selector })));
      window.setTimeout(() => setFlashes([]), FLASH_MS + 200);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadedKey, frameKey, info, infoFailed]);

  // ─── picking ───────────────────────────────────────────────────────────────

  function setUsing(on: boolean) {
    if (!on && (!canEdit || jobRef.current)) return;
    setInteract(on);
    setMenuOpen(false);
    if (!on) trackEvent('action', 'Design mode: edit mode');
  }
  function toggleInteract() {
    setUsing(!interact);
  }

  function pick(element: PickedElement, rect: PreviewRect | null) {
    if (!dRef.current.picking) return;
    // The page's file only when it is this page; a script built the rest.
    const el = { ...element, file: element.file && element.file === preview?.page ? element.file : null };
    dispatch({ type: 'pick', element: el, rect });
    if (!dRef.current.pins.length) trackEvent('action', 'Design mode: pick');
  }

  function closePin(id: string) {
    const pin = dRef.current.pins.find((p) => p.id === id);
    dispatch(pin && !pin.note.trim() ? { type: 'remove', id } : { type: 'activate', id: null });
  }

  function escape() {
    const s = dRef.current;
    if (menuOpenRef.current) setMenuOpen(false);
    else if (s.redesignOpen) dispatch({ type: 'redesign', open: false });
    else if (s.activePin) closePin(s.activePin);
    else onClose();
  }

  // Esc steps back (and last closes) — Design mode is modal, so Esc never
  // reaches the page behind it. S switches between editing and using the page.
  const keys = useRef({ escape, toggleInteract, closePin });
  keys.current = { escape, toggleInteract, closePin };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      const typing = !!t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        const pinId = t?.closest?.('[data-design-pin]')?.getAttribute('data-design-pin');
        if (pinId) keys.current.closePin(pinId);
        else if (typing) t?.blur();
        else keys.current.escape();
      } else if ((e.key === 's' || e.key === 'S') && !typing && !e.metaKey && !e.ctrlKey && !e.altKey) {
        e.preventDefault();
        keys.current.toggleInteract();
      }
    };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, []);

  // ─── jobs ──────────────────────────────────────────────────────────────────

  function applied(result: UiJobResult | UndoResult) {
    onApplied({ files: result.files, version: result.version, verification: result.verification });
    setInfo((i) => (i ? { ...i, ...result.ui } : i));
  }

  async function refresh() {
    if (generationId === null) return;
    try {
      const fresh = await getUiInfo(generationId, true);
      setInfo(fresh);
      if (fresh.files && fresh.version !== version) {
        onApplied({ files: fresh.files, version: fresh.version, verification: fresh.verification ?? null });
        addEntry({ kind: 'info', text: `Showing version ${fresh.version}, the newest.` });
      } else {
        addEntry({ kind: 'info', text: `Still version ${fresh.version}.` });
      }
    } catch {
      show("Couldn't reach the server — try again in a moment.", 'error', 'Design mode refresh failed');
    }
  }

  async function failed(what: 'edit' | 'redesign', outcome: Exclude<UiJobOutcome, { ok: true }>, text: string) {
    if (outcome.cancelled) return;
    trackEvent('error', `Design mode ${what} failed: ${outcome.code ?? (outcome.status ? `HTTP ${outcome.status}`
      : outcome.lost ? 'connection' : 'run')}`);
    if (closedRef.current) {
      show(outcome.message, 'error', `Design mode ${what} failed after closing`);
      return;
    }
    if (outcome.lost) {
      addEntry({ kind: 'lost', detail: outcome.message });
      return;
    }
    // Too large stays too large: no Retry for that.
    addEntry({ kind: 'failed', what, detail: outcome.message, text, retry: !NO_RETRY.has(outcome.code ?? '') });
    if (outcome.code === 'version_changed' && generationId !== null) {
      // Another tab changed it: show the version the server has now.
      try {
        const fresh = await getUiInfo(generationId, true);
        setInfo(fresh);
        if (fresh.files) onApplied({ files: fresh.files, version: fresh.version, verification: fresh.verification ?? null });
      } catch { /* the next load shows it */ }
    } else {
      void loadInfo();
    }
  }

  async function sendEdit() {
    const s = dRef.current;
    if (generationId === null || jobRef.current || !info) return;
    if (!sendCheck(s.pins, '', caps).ok) return;
    const body = editRequest(s.pins, '', version, price);
    const pin = s.pins[0];
    addEntry({ kind: 'user', text: pin.note.trim(), element: pinChip(pin.element) });
    dispatch({ type: 'sending' });
    jobRef.current = true;
    setJob({ kind: 'edit', checking: false });
    trackEvent('action', `Design mode: edit · ${price ? creditsText(price) : 'free'}`);
    abortRef.current = new AbortController();
    const outcome = await readUiJob(editElement(generationId, body, abortRef.current.signal),
      () => setJob((j) => (j ? { ...j, checking: true } : j)));
    jobRef.current = false;
    setJob(null);
    if (!outcome.ok) {
      dispatch({ type: 'failed' });
      await failed('edit', outcome, pin.note.trim());
      return;
    }
    flashNext.current = [pin.element.selector];
    dispatch({ type: 'sent' });
    applied(outcome.result);
    addEntry({ kind: 'result', text: changedText(outcome.result.summary), version: outcome.result.version,
      changes: outcome.result.changes, charged: outcome.result.credits_charged });
    if (outcome.result.credits_charged) notifyCreditsChanged();
    trackEvent('action', 'Design mode: edit finished');
  }

  async function runRedesign(noteText: string, another = false) {
    if (generationId === null || jobRef.current || !info) return;
    const text = another ? '' : noteText.trim();
    if (charCount(text) > limits.ui_instruction_chars) return;
    dispatch({ type: 'redesign', open: false });
    const what = another ? 'Another look' : 'New design';
    addEntry({ kind: 'user', text: text ? `${what}: ${text}` : what, element: '' });
    if (!another) setNote('');
    jobRef.current = true;
    setJob({ kind: 'redesign', checking: false });
    trackEvent('action', `Design mode: ${what.toLowerCase()} · ${creditsText(info.redesign_credits)}`);
    abortRef.current = new AbortController();
    const body = another ? anotherLookRequest(version, info.redesign_credits)
      : { note: text, base_version: version, expected_credits: info.redesign_credits };
    const outcome = await readUiJob(
      redesignUi(generationId, body, abortRef.current.signal),
      () => setJob((j) => (j ? { ...j, checking: true } : j)),
    );
    jobRef.current = false;
    setJob(null);
    if (!outcome.ok) {
      await failed('redesign', outcome, text);
      return;
    }
    applied(outcome.result);
    const named = another ? outcome.result.ui.versions.find((v) => v.version === outcome.result.version) : undefined;
    addEntry({ kind: 'result', text: `${named ? versionName(named) : what} — version ${outcome.result.version}.`,
      version: outcome.result.version, changes: outcome.result.changes, charged: outcome.result.credits_charged });
    notifyCreditsChanged();
    trackEvent('action', `Design mode: ${what.toLowerCase()} finished`);
  }

  async function undo() {
    if (generationId === null || busy || version <= 1) return;
    try {
      const r = await undoUi(generationId, version);
      applied(r);
      addEntry({ kind: 'info', text: `Undone — back to version ${r.version}. Undo is free.` });
      trackEvent('action', 'Design mode: undo');
    } catch (e: any) {
      show(e?.message || "Couldn't undo.", 'error', `Design mode undo failed: ${e?.body?.detail?.error ?? 'run'}`);
      void refresh();
    }
  }

  async function restore(to: number) {
    setMenuOpen(false);
    if (generationId === null || busy || to === version) return;
    try {
      const r = await restoreUi(generationId, version, to);
      applied(r);
      addEntry({ kind: 'info', text: `Showing version ${r.version}. Switching versions is free.` });
      trackEvent('action', 'Design mode: version');
    } catch (e: any) {
      show(e?.message || "Couldn't switch versions.", 'error', `Design mode version failed: ${e?.body?.detail?.error ?? 'run'}`);
      void refresh();
    }
  }

  function sendEdited() {
    if (!payloadEdit) return;
    try {
      const value = JSON.parse(payloadEdit.text);
      if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('not an object');
      const ev = info?.events[payloadEdit.index];
      sendEvent(value, ev ? eventLabel({ ...ev, payload: value }) : 'event');
      setPayloadEdit(null);
    } catch {
      setPayloadEdit({ ...payloadEdit, error: 'That is not a JSON object.' });
    }
  }

  if (!preview) return null;

  const pin = d.pins[0] ?? null;
  const versions = info?.versions ?? [{ version: 1, kind: 'original' as const }];
  const latestResult = [...entries].reverse().find((e) => e.kind === 'result');
  const statusText = job && (job.checking
    ? `Checking the ${job.kind === 'edit' ? 'change' : 'new design'}… it finishes even if you close Design mode.`
    : job.kind === 'edit'
      ? 'Editing the element… closing now cancels it — nothing is charged.'
      : 'Designing a new look… closing now cancels it — nothing is charged.');

  const pinOverlay = () => {
    if (!pin || !pin.rect || !fit.scale) return null;
    const point = pinPoint(pin.rect, fit);
    const box = toCanvas(pin.rect, fit);
    return (
      <>
        <div className="design-pinned is-active" style={{ left: box.x, top: box.y, width: box.w, height: box.h }} />
        <button type="button" className={`design-pin ${pin.status === 'working' ? 'is-working' : ''} is-active`}
          style={{ left: point.x, top: point.y }} aria-label={`Picked: ${elementLabel(pin.element)}`}
          onClick={() => dispatch({ type: 'activate', id: d.activePin ? null : pin.id })}>
          {pin.status === 'working' ? <span className="design-spinner" /> : <Icon name="pencil" />}
        </button>
      </>
    );
  };

  const pinInput = () => {
    if (!pin || pin.id !== d.activePin || !pin.rect || !fit.scale || pin.status === 'working') return null;
    const box = inputBox(pinPoint(pin.rect, fit), canvas.w, canvas.h);
    const check = sendCheck(d.pins, '', caps);
    const ready = check.ok;
    const noteCount = charCount(pin.note);
    return (
      <div className="design-pin-input" style={box} data-design-pin={pin.id}>
        <p className="design-pin-input-head">{pinChip(pin.element)}</p>
        <div className="design-pin-input-row">
          <textarea
            autoFocus
            rows={2}
            value={pin.note}
            placeholder="Describe the change…"
            aria-label="What to change about the picked element"
            onChange={(e) => dispatch({ type: 'note', id: pin.id, note: e.target.value })}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                void sendEdit();
              }
            }}
          />
          <button type="button" className="design-send-arrow" disabled={!ready || busy}
            aria-label={editLabel(price, freeLeft)} title={editLabel(price, freeLeft)} onClick={() => void sendEdit()}>
            <Icon name="send" />
          </button>
        </div>
        <p className="design-pin-input-hint">
          Enter · {price === 0 ? `free (${freeLeft} left)` : creditsText(price)} · Esc cancels
          {counterVisible(noteCount, caps.each) && (
            <> · <span className={noteCount > caps.each ? 'text-amber-300' : ''}>{counterText(noteCount, caps.each)}</span></>
          )}
        </p>
        {!check.ok && noteCount > caps.each && <p className="design-pin-input-hint text-amber-300">{check.reason}</p>}
      </div>
    );
  };

  const developer = (
    <div className="design-drawer" role="region" aria-label="Developer tools">
      <div className="design-drawer-head">
        <span><Icon name="code" /> Developer tools</span>
        <button type="button" className="chat-icon-btn" aria-label="Close the developer tools"
          onClick={() => dispatch({ type: 'developer', open: false })}><Icon name="close" /></button>
      </div>
      {(preview.blocked.length > 0 || preview.missing.length > 0) && (
        <div className="design-note">
          {preview.blocked.length > 0 && (
            <p>Not loaded here (the preview has no network): {preview.blocked.slice(0, 4).join(', ')}
              {preview.blocked.length > 4 ? ` and ${preview.blocked.length - 4} more` : ''}. In the game they load as usual.</p>
          )}
          {preview.missing.length > 0 && (
            <p>The page loads files this resource doesn't have: {preview.missing.slice(0, 4).join(', ')}.</p>
          )}
        </div>
      )}
      <div className="design-drawer-body">
        <section className="design-panel">
          <h4 className="design-h">Send event</h4>
          {!info && generationId !== null && !infoFailed && <p className="text-xs text-subtle">Reading the Lua…</p>}
          {infoFailed && (
            <p className="text-xs text-subtle">
              Couldn't read the Lua's events. <button type="button" className="link" onClick={() => void loadInfo()}>Try again</button>
            </p>
          )}
          {info && info.events.length === 0 && <p className="text-xs text-subtle">The Lua sends this page no message we could read.</p>}
          <div className="design-events">
            {info?.events.map((ev, i) => (
              <div key={`${ev.file}:${ev.line}:${i}`} className="design-event">
                <button type="button" className="chip" onClick={() => sendEvent(ev.payload, eventLabel(ev))}
                  title={`${ev.file} line ${ev.line}${ev.sample.length ? ` — sample values for: ${ev.sample.join(', ')}` : ''}`}>
                  <Icon name="send" /> {eventLabel(ev)}
                </button>
                {ev.role && <span className={`design-role is-${ev.role}`}>{roleText(ev)}</span>}
                <button type="button" className="chat-icon-btn" aria-label={`Edit the payload of ${eventLabel(ev)}`}
                  onClick={() => setPayloadEdit(payloadEdit?.index === i ? null
                    : { index: i, text: JSON.stringify(ev.payload, null, 2), error: '' })}>
                  <Icon name="pencil" />
                </button>
              </div>
            ))}
          </div>
          {payloadEdit && (
            <div className="design-payload">
              <textarea rows={5} value={payloadEdit.text} spellCheck={false} aria-label="Event payload (JSON)"
                onChange={(e) => setPayloadEdit({ ...payloadEdit, text: e.target.value, error: '' })} />
              {payloadEdit.error && <p className="text-xs text-red-300">{payloadEdit.error}</p>}
              <div className="flex gap-2">
                <button type="button" className="btn-outline btn-sm" onClick={sendEdited}>Send</button>
                <button type="button" className="btn-ghost btn-sm" onClick={() => setPayloadEdit(null)}>Cancel</button>
              </div>
            </div>
          )}
          {preview.ownPreview && (
            <p className="text-xs text-subtle mt-2">The page runs its own browser preview with sample data; these are the messages the Lua sends it in the game.</p>
          )}
          {info?.events.some((e) => e.sample.length) && (
            <p className="text-xs text-subtle mt-2">Values the Lua fills in the game (money, a player's items…) are samples here.</p>
          )}
        </section>
        <section className="design-panel">
          <h4 className="design-h">NUI callbacks <span className="text-subtle font-normal normal-case tracking-normal">— what the page sends the Lua</span></h4>
          {log.length === 0 ? (
            <p className="text-xs text-subtle">Use the page: every call it makes to the Lua shows up here with what the Lua
              answers ({'{"ok":true}'} when the preview can't tell).</p>
          ) : (
            <ul className="design-log">
              {log.map((entry) => (
                <li key={entry.id} className={`is-${entry.kind}`}>
                  <span className="design-log-title">{entry.title}</span>
                  {entry.detail && <span className="design-log-detail">{entry.detail}</span>}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );

  const history = d.chatOpen ? (
    <aside className="design-chat" aria-label="Design history">
      <header className="design-chat-head">
        <div className="min-w-0">
          <p className="design-title"><Icon name="sparkles" /> Design mode</p>
          <p className="design-subtitle truncate">{title}</p>
        </div>
        <button type="button" className="chat-icon-btn" aria-label="Hide the history"
          onClick={() => dispatch({ type: 'chat', open: false })}>
          <Icon name="panelLeft" />
        </button>
      </header>
      <div className="design-chat-log" ref={logRef} aria-live="polite">
        {entries.length === 0 && (
          <div className="design-intro">
            <p>Use the page like in the game. To change something, switch to <strong>Edit</strong> (top left, or S),
              click it and say what to change in the box next to it. Enter sends it.</p>
            <p className="text-subtle">
              {freeLeft > 0 ? `${freeLeft} free edit${freeLeft === 1 ? '' : 's'} left on this script.`
                : `An edit costs ${creditsText(price)}, charged only if it passes the checks.`} Every change is a new
              version — Undo is free.
            </p>
            {freeLeft === 0 && usage(price) && <p className="text-subtle">{usage(price)}</p>}
          </div>
        )}
        {entries.map((e) => {
          if (e.kind === 'user') {
            return (
              <div key={e.id} className="design-msg is-user">
                {e.element && <p className="design-chip-tag">{e.element}</p>}
                {e.text && <p>{e.text}</p>}
              </div>
            );
          }
          if (e.kind === 'result') {
            return (
              <div key={e.id} className="design-msg is-result">
                <p><Icon name="check" className="text-emerald-400" /> {e.text}</p>
                <p className="design-msg-meta">Version {e.version} · {e.charged ? creditsText(e.charged) : 'free'}</p>
                <div className="design-msg-actions">
                  {e.changes.length > 0 && (
                    <button type="button" className="btn-ghost btn-sm" aria-expanded={openDiff === e.id}
                      onClick={() => setOpenDiff(openDiff === e.id ? null : e.id)}>
                      <Icon name="code" /> {openDiff === e.id ? 'Hide diff' : 'View diff'}
                    </button>
                  )}
                  {e.version === version && e === latestResult && (
                    <button type="button" className="btn-ghost btn-sm" disabled={busy || version <= 1} onClick={() => void undo()}>
                      <Icon name="undo" /> Undo
                    </button>
                  )}
                </div>
                {openDiff === e.id && e.changes.map((c) => (
                  <div key={c.name} className="mt-2">
                    <p className="mono text-xs text-subtle">{c.name} · +{c.added} −{c.removed}</p>
                    <DiffView diff={c.diff} />
                  </div>
                ))}
              </div>
            );
          }
          if (e.kind === 'failed') {
            return (
              <div key={e.id} className="design-msg is-failed">
                <p><Icon name="warning" /> Couldn't apply, not charged</p>
                <p className="design-msg-meta">{e.detail}</p>
                {e.retry && (
                  <div className="design-msg-actions">
                    <button type="button" className="btn-outline btn-sm" disabled={busy || (e.what === 'edit' && !pin)}
                      onClick={() => void (e.what === 'edit' ? sendEdit() : runRedesign(e.text))}>
                      <Icon name="history" /> Retry
                    </button>
                  </div>
                )}
              </div>
            );
          }
          if (e.kind === 'lost') {
            return (
              <div key={e.id} className="design-msg is-failed">
                <p><Icon name="warning" /> {e.detail}</p>
                <div className="design-msg-actions">
                  <button type="button" className="btn-outline btn-sm" onClick={() => void refresh()}>
                    <Icon name="history" /> Check for the new version
                  </button>
                </div>
              </div>
            );
          }
          return <p key={e.id} className="design-msg is-info">{e.text}</p>;
        })}
        {statusText && (
          <div className="design-msg is-status"><span className="design-spinner" /> {statusText}</div>
        )}
      </div>
    </aside>
  ) : (
    <aside className="design-chat-rail" aria-label="Design history (hidden)">
      <button type="button" className="chat-icon-btn" aria-label="Show the history" onClick={() => dispatch({ type: 'chat', open: true })}>
        <Icon name="panelLeft" />
      </button>
      {job && <span className="design-spinner" />}
    </aside>
  );

  const menu = menuOpen && (
    <div className="design-popover design-menu" role="menu">
      <p className="design-menu-h">Versions</p>
      {versions.map((v) => (
        <button key={v.version} type="button" role="menuitemradio" aria-checked={v.version === version}
          className={`design-menu-item ${v.version === version ? 'is-current' : ''}`}
          disabled={busy || generationId === null} onClick={() => void restore(v.version)}>
          <span className="mono">v{v.version}</span> {versionName(v)}
          {v.version === version && <Icon name="check" className="ml-auto" />}
        </button>
      ))}
      <div className="design-menu-sep" />
      <button type="button" role="menuitem" className="design-menu-item"
        onClick={() => { restart(); setMenuOpen(false); }}>
        <Icon name="history" /> Reload the page
      </button>
      <button type="button" role="menuitem" className="design-menu-item"
        onClick={() => { dispatch({ type: 'developer' }); setMenuOpen(false); }}>
        <Icon name="code" /> {d.developerOpen ? 'Hide developer tools' : 'Developer tools'}
      </button>
      {info && <p className="design-menu-note">{freeEditsBadge(freeLeft, price)}</p>}
    </div>
  );

  // What the page shows: Auto, In game, each screen the Lua opens, the page's own preview.
  const screenControl = views.length > 1 && (
    <label className="design-view" title="What the page shows: the game's own look, or one of the screens the Lua opens">
      <span className="design-view-label">Screen</span>
      <select className="design-view-select" value={views.some((o) => o.value === view) ? view : 'auto'}
        aria-label="Screen" onChange={(e) => pickView(e.target.value as ViewPick)}>
        {views.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </label>
  );

  const toolbar = narrow ? (
    <div className="design-toolbar is-narrow" role="toolbar" aria-label="Design mode">
      <span className="design-title"><Icon name="eye" /> <span className="truncate">{title}</span></span>
      {screenControl}
      <button type="button" className="design-tool" onClick={() => restart()} aria-label="Reload the page">
        <Icon name="history" />
      </button>
      <button type="button" className="design-tool" onClick={onClose}><Icon name="close" /> Close</button>
    </div>
  ) : (
    <div className="design-toolbar" role="toolbar" aria-label="Design mode">
      <div className="design-modes" role="group" aria-label="What a click does">
        <button type="button" className={interact ? 'is-on' : ''} aria-pressed={interact} onClick={() => setUsing(true)}
          title="Clicks go to the page, as in the game (S)">
          <Icon name="cursor" /> Use page
        </button>
        <button type="button" className={!interact ? 'is-on is-edit' : ''} aria-pressed={!interact}
          disabled={!canEdit || busy} onClick={() => setUsing(false)} title="Click anything to change it (S)">
          <Icon name="pencil" /> Edit
        </button>
      </div>
      <button type="button" className="design-tool" disabled={busy || version <= 1 || generationId === null} onClick={() => void undo()}
        title="Back to the version before (free)">
        <Icon name="undo" /> Undo
      </button>
      <div className="design-popover-anchor">
        <button type="button" className={`design-tool ${d.redesignOpen ? 'is-on' : ''}`} aria-expanded={d.redesignOpen}
          disabled={!canEdit || busy || info?.redesign === null}
          title={info?.redesign === null ? 'This UI is too large for a new design — change it element by element.' : undefined}
          onClick={() => { setMenuOpen(false); dispatch({ type: 'redesign', open: !d.redesignOpen }); }}>
          <Icon name="sparkles" /> New design · {creditsText(info?.redesign_credits ?? 1)}
        </button>
        {d.redesignOpen && info && (
          <form className="design-popover" onSubmit={(e) => { e.preventDefault(); void runRedesign(note); }}>
            <label className="design-popover-label" htmlFor="design-style">Style <span className="text-subtle">(optional)</span></label>
            <input id="design-style" autoFocus value={note} onChange={(e) => setNote(e.target.value)}
              placeholder="dark, neon cyan, rounded" />
            {counterVisible(charCount(note), limits.ui_instruction_chars) && (
              <p className={`design-popover-note ${charCount(note) > limits.ui_instruction_chars ? 'text-amber-300' : ''}`}>
                {counterText(charCount(note), limits.ui_instruction_chars)}
              </p>
            )}
            <p className="design-popover-note">
              {info.redesign === 'restyle'
                ? 'This UI is big, so its layout and code stay: the colours, fonts, shapes and icons change.'
                : 'The whole page (HTML, CSS, JS) is redrawn.'} The Lua stays as it is. Charged only if it passes the checks.
            </p>
            {usage(info.redesign_credits) && <p className="design-popover-note">{usage(info.redesign_credits)}</p>}
            <button type="submit" className="btn-primary btn-sm btn-block"
                    disabled={busy || charCount(note) > limits.ui_instruction_chars}>
              Generate · {creditsText(info.redesign_credits)}
            </button>
          </form>
        )}
      </div>
      {anotherLookShown(info) && info && (
        <button type="button" className="design-tool" disabled={!canEdit || busy}
          title={anotherLookTitle(info.look, info.redesign)}
          onClick={() => { setMenuOpen(false); void runRedesign('', true); }}>
          <Icon name="brush" /> {anotherLookLabel(info.redesign_credits)}
        </button>
      )}
      <span className="flex-1" />
      {screenControl}
      <div className="design-popover-anchor">
        <button type="button" className={`design-tool ${menuOpen ? 'is-on' : ''}`} aria-label="More" aria-haspopup="menu"
          aria-expanded={menuOpen} onClick={() => { dispatch({ type: 'redesign', open: false }); setMenuOpen((o) => !o); }}>
          <span aria-hidden="true" className="design-more">…</span>
        </button>
        {menu}
      </div>
      <button type="button" className="design-tool" title="Close (Esc)" onClick={onClose}>
        <Icon name="close" /> Close
      </button>
    </div>
  );

  return createPortal(
    <div ref={rootRef} className="design-mode" role="dialog" aria-modal="true" aria-label="Design mode" tabIndex={-1}>
      {!narrow && history}
      <div className="design-main">
        {toolbar}
        {narrow && <p className="design-narrow-note"><Icon name="info" /> Use a desktop for editing — this is a preview of the page.</p>}
        <div ref={canvasRef} className={`design-canvas ${d.picking ? 'is-picking' : ''}`}>
          <div className="design-screen" style={{ left: fit.left, top: fit.top, width: fit.width, height: fit.height }}>
            {frameReady && (
              <iframe
                key={frameKey}
                ref={frameRef}
                title="UI preview"
                src={PREVIEW_FRAME_SRC}
                sandbox="allow-scripts"
                referrerPolicy="no-referrer"
                className="design-frame"
                style={{ width: PREVIEW_WIDTH, height: PREVIEW_HEIGHT, transform: `scale(${fit.scale})` }}
              />
            )}
          </div>
          <div className="design-overlay">
            {d.picking && hover && fit.scale > 0 && JSON.stringify(hover.rect) !== JSON.stringify(pin?.rect) && (() => {
              const r = toCanvas(hover.rect, fit);
              return (
                <div className="design-hover" style={{ left: r.x, top: r.y, width: r.w, height: r.h }}>
                  <span className={`design-hover-tag ${r.y - fit.top < 22 ? 'is-inside' : ''}`}>{`<${hover.tag}>`}</span>
                </div>
              );
            })()}
            {flashes.map((f) => {
              const rect = flashRects[f.id];
              if (!rect || !fit.scale) return null;
              const r = toCanvas(rect, fit);
              return <div key={f.id} className="design-flash" style={{ left: r.x, top: r.y, width: r.w, height: r.h }} />;
            })}
            {!narrow && pinOverlay()}
            {!narrow && pinInput()}
          </div>
          {hint && <p className="design-canvas-hint"><Icon name="info" /> {hint}</p>}
          {d.developerOpen && !narrow && developer}
        </div>
        <p className="design-footer">Preview of the page only – game logic runs on your server.</p>
      </div>
    </div>,
    document.body,
  );
}
