import {
  useCallback, useEffect, useLayoutEffect, useReducer, useRef, useState, type CSSProperties, type Dispatch, type Ref,
} from 'react';
import { Link, useLocation } from 'react-router';
import { BUDDY_EVENTS, onBuddy, setBuddyHidden } from '../../lib/buddyBus';
import {
  DEPLOY_LINK, DEPLOY_NOTE, INITIAL, INSTALL_STEPS, SAY_MS, STAGE_MS, bubbleOf, buddyReducer, moodOf, placement,
  stageKey, tierNames, tipsFor, type BuddyEvent, type BuddyState, type Bubble, type TierNames, type TipSet,
} from '../../lib/forgeBuddy';
import { ORDER, layerPaths, spriteFor, type LayerId, type Mood } from '../../lib/buddySprite';
import { trackEvent } from '../../lib/presence';
import { apiFetch } from '../../lib/api';
import './buddy.css';

/* Forge, the helper in the corner: a small pixel-art blacksmith-bot that
 * gives the page's tips when clicked (fixed text, no model call) and works
 * while a chat run streams, saying only the stages the server reports
 * (lib/forgeBuddy.ts decides everything; this file draws it and runs the
 * clocks). Loaded on its own after the page (BuddyMount), never prerendered. */

const GREETED_KEY = 'rpforge_buddy_greeted';

function readFlag(key: string): boolean {
  try { return window.localStorage.getItem(key) === '1'; } catch { return true; }
}
function writeFlag(key: string): void {
  try { window.localStorage.setItem(key, '1'); } catch { /* blocked storage */ }
}

function useReducedMotion(): boolean {
  const query = '(prefers-reduced-motion: reduce)';
  const [reduced, setReduced] = useState(() => !!window.matchMedia?.(query).matches);
  useEffect(() => {
    const list = window.matchMedia?.(query);
    if (!list) return undefined;
    const on = () => setReduced(list.matches);
    list.addEventListener?.('change', on);
    return () => list.removeEventListener?.('change', on);
  }, []);
  return reduced;
}

function Layer({ id, className }: { id: LayerId; className?: string }) {
  return <g className={className} data-layer={id}>{layerPaths(id).map((p) => <path key={p.fill} fill={p.fill} d={p.d} />)}</g>;
}

/** The bot in `mood`. With reduced motion every part is drawn still. */
export function Sprite({ mood, reduced }: { mood: Mood; reduced: boolean }) {
  const s = spriteFor(mood, reduced);
  const ids = ORDER.filter((id) => (id === 'lids' ? s.blink : s.still.includes(id) || s.a.includes(id) || s.b.includes(id)));
  const role = (id: LayerId) => (s.a.includes(id) ? 'fb-a' : s.b.includes(id) ? 'fb-b' : id === 'lids' ? 'fb-lids' : undefined);
  return (
    <svg
      className="fb-sprite"
      viewBox="0 0 16 16"
      shapeRendering="crispEdges"
      aria-hidden="true"
      focusable="false"
      data-mood={mood}
      style={{ '--fb-t': `${s.period}ms` } as CSSProperties}
    >
      <defs><clipPath id="fb-screen"><rect x="4" y="9" width="5" height="3" /></clipPath></defs>
      {ids.includes('glow') && <Layer id="glow" />}
      <g className={s.bob ? 'fb-bob' : undefined}>
        {ids.filter((id) => id !== 'glow').map((id) => (id === 'code' ? (
          <g key={id} clipPath="url(#fb-screen)">
            <Layer id="code" className={s.scroll ? 'fb-scroll' : undefined} />
          </g>
        ) : <Layer key={id} id={id} className={role(id)} />))}
      </g>
    </svg>
  );
}

export interface BuddyViewProps {
  state: BuddyState;
  reduced: boolean;
  tips: TipSet;
  pos: { right: number; bottom: number; docked: boolean };
  dispatch: Dispatch<BuddyEvent>;
  onOpen: () => void;
  onNext: () => void;
  onInstall: () => void;
  onHide: () => void;
  buttonRef?: Ref<HTMLButtonElement>;
  rootRef?: Ref<HTMLDivElement>;
}

function BubbleView({ bubble, onClose, onOpen, onInstall, onHide }: {
  bubble: Bubble; onClose: () => void; onOpen: () => void; onInstall: () => void; onHide: () => void;
}) {
  return (
    <div className="fb-bubble" data-kind={bubble.kind}>
      <p className="fb-text">{bubble.text}</p>
      {bubble.sub && <p className="fb-sub">{bubble.sub}</p>}
      {(bubble.kind === 'greet' || bubble.install) && (
        <div className="fb-actions">
          {bubble.kind === 'greet' && <button type="button" className="fb-act" onClick={onOpen}>Show tips</button>}
          {bubble.install && <button type="button" className="fb-act" onClick={onInstall}>How to install</button>}
          {bubble.kind === 'greet' && <button type="button" className="fb-act fb-act-quiet" onClick={onHide}>Hide helper</button>}
        </div>
      )}
      <button type="button" className="fb-x" aria-label="Close the message" onClick={onClose}>×</button>
    </div>
  );
}

function TipLinkView({ link }: { link: { label: string; to: string; external?: boolean } }) {
  return link.external
    ? <a className="link" href={link.to} target="_blank" rel="noopener noreferrer">{link.label}</a>
    : <Link className="link" to={link.to}>{link.label}</Link>;
}

/** Everything Forge draws, from its state: pure, so tests render it. */
export function BuddyView(p: BuddyViewProps) {
  const { state, tips, reduced, pos, dispatch } = p;
  const mood = moodOf(state);
  const bubble = bubbleOf(state);
  const open = state.panel !== 'closed';
  const count = tips.tips.length;
  const tip = tips.tips[Math.min(state.tip, count - 1)];
  const style = { '--fb-right': `${pos.right}px`, '--fb-bottom': `${pos.bottom}px` } as CSSProperties;
  return (
    <div
      ref={p.rootRef}
      className="fb"
      data-mood={mood}
      data-motion={reduced ? 'reduced' : 'full'}
      data-docked={pos.docked ? '' : undefined}
      style={style}
    >
      {open && (
        <section className="fb-panel" role="dialog" aria-label="Forge tips">
          <div className="fb-panel-head">
            <span className="fb-eyebrow">
              {state.panel === 'install' ? 'Forge · install' : `Forge tips · ${Math.min(state.tip, count - 1) + 1} of ${count}`}
            </span>
            <button type="button" className="fb-x" aria-label="Close the tips" onClick={() => dispatch({ type: 'close' })}>×</button>
          </div>
          {state.panel === 'tips' ? (
            <>
              <h2 className="fb-title">{tips.title}</h2>
              <p className="fb-tip">{tip.text}</p>
              {tip.link && <p className="fb-tip-link"><TipLinkView link={tip.link} /></p>}
              <div className="fb-panel-actions">
                {count > 1 && <button type="button" className="btn-outline btn-sm" onClick={p.onNext}>Next tip</button>}
                <button type="button" className="btn-ghost btn-sm" onClick={() => dispatch({ type: 'close' })}>Close</button>
              </div>
              <button type="button" className="fb-install-link" onClick={p.onInstall}>How to install a script →</button>
            </>
          ) : (
            <>
              <h2 className="fb-title">How to install a script</h2>
              <ol className="fb-steps">{INSTALL_STEPS.map((s) => <li key={s}>{s}</li>)}</ol>
              <p className="fb-tip">{DEPLOY_NOTE} <Link className="link" to={DEPLOY_LINK.to}>{DEPLOY_LINK.label}</Link></p>
              <div className="fb-panel-actions">
                <button type="button" className="btn-outline btn-sm" onClick={() => dispatch({ type: 'tips' })}>Back to tips</button>
                <button type="button" className="btn-ghost btn-sm" onClick={() => dispatch({ type: 'close' })}>Close</button>
              </div>
            </>
          )}
          <button type="button" className="fb-hide" onClick={p.onHide}>Hide helper</button>
        </section>
      )}
      {bubble && (
        <BubbleView
          bubble={bubble}
          onClose={() => dispatch({ type: bubble.kind === 'stage' ? 'stageQuiet' : 'quiet' })}
          onOpen={p.onOpen}
          onInstall={p.onInstall}
          onHide={p.onHide}
        />
      )}
      {/* Read out: what it says, not every file of a run (the chat's own row has those). */}
      <p className="sr-only" aria-live="polite">{bubble && bubble.kind !== 'stage' ? bubble.text : ''}</p>
      <button
        ref={p.buttonRef}
        type="button"
        className="fb-button"
        aria-label={open ? 'Close Forge tips' : 'Forge, the helper: open tips'}
        aria-expanded={open}
        aria-haspopup="dialog"
        onClick={() => (open ? dispatch({ type: 'close' }) : p.onOpen())}
        onPointerEnter={(e) => { if (e.pointerType === 'mouse') dispatch({ type: 'hover', on: true }); }}
        onPointerLeave={() => dispatch({ type: 'hover', on: false })}
        onFocus={() => dispatch({ type: 'hover', on: true })}
        onBlur={() => dispatch({ type: 'hover', on: false })}
      >
        <Sprite mood={mood} reduced={reduced} />
      </button>
    </div>
  );
}

const view = () => ({ width: window.innerWidth, height: window.innerHeight });

export default function ForgeBuddy() {
  const { pathname, search } = useLocation();
  const [state, dispatch] = useReducer(buddyReducer, INITIAL);
  const reduced = useReducedMotion();
  const [tiers, setTiers] = useState<TierNames | null>(null);
  const [pos, setPos] = useState(() => placement(view(), null));
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const tips = tipsFor(pathname, search, tiers);
  const open = state.panel !== 'closed';

  // What the chat reports: its run, how the run ended, a short description.
  useEffect(() => onBuddy((m) => {
    if (m.type === 'run') dispatch({ type: 'run', run: m.run });
    else if (m.type === 'outcome') dispatch({ type: 'outcome', outcome: m.outcome });
    else dispatch({ type: 'nudge' });
  }), []);

  // Hello, once per browser.
  useEffect(() => {
    if (readFlag(GREETED_KEY)) return undefined;
    const t = window.setTimeout(() => { writeFlag(GREETED_KEY); dispatch({ type: 'greet' }); }, 1200);
    return () => window.clearTimeout(t);
  }, []);

  // A bubble goes quiet on its own; a stage's bubble after STAGE_MS.
  useEffect(() => {
    if (!state.say) return undefined;
    const t = window.setTimeout(() => dispatch({ type: 'quiet' }), SAY_MS[state.say.kind as keyof typeof SAY_MS] ?? 12_000);
    return () => window.clearTimeout(t);
  }, [state.say]);
  const stage = state.run ? stageKey(state.run) : null;
  useEffect(() => {
    if (!stage) return undefined;
    const t = window.setTimeout(() => dispatch({ type: 'stageQuiet' }), STAGE_MS);
    return () => window.clearTimeout(t);
  }, [stage]);

  // Another page, or another mode of the chat: other tips.
  useEffect(() => { dispatch({ type: 'close' }); }, [pathname, search]);

  // The ScriptForge tip names the tiers with their prices, from the server.
  useEffect(() => {
    if (!open || pathname !== '/scriptforge' || tiers) return;
    apiFetch('/models/tiers').then((t) => setTiers(tierNames(t))).catch(() => { /* the tip names them without prices */ });
  }, [open, pathname, tiers]);

  // The panel closes on Escape and on a click elsewhere; focus goes into it
  // and back to Forge.
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      dispatch({ type: 'close' });
      buttonRef.current?.focus();
    };
    const onDown = (e: PointerEvent) => { if (!rootRef.current?.contains(e.target as Node)) dispatch({ type: 'close' }); };
    document.addEventListener('keydown', onKey);
    document.addEventListener('pointerdown', onDown);
    rootRef.current?.querySelector<HTMLElement>('.fb-panel button, .fb-panel a')?.focus({ preventScroll: true });
    return () => { document.removeEventListener('keydown', onKey); document.removeEventListener('pointerdown', onDown); };
  }, [open, state.panel]);

  // Where it stands: the corner, or in the chat just above the input bar —
  // found again whenever the chat renders it anew (a page that was still
  // loading, another chat), so it never stands on the send button.
  useLayoutEffect(() => {
    const chat = pathname === '/scriptforge';
    let composer: Element | null = null;
    let column: Element | null = null;
    let frame = 0;
    const ro = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => later());
    const find = () => {
      const found = chat ? document.querySelector('.chat-composer-wrap') : null;
      if (found === composer) return;
      ro?.disconnect();
      composer = found;
      column = found?.closest('.chat-main') ?? null;
      if (composer) ro?.observe(composer);
      if (column) ro?.observe(column);
    };
    const measure = () => {
      find();
      const next = placement(view(), composer && column
        ? { composer: composer.getBoundingClientRect(), column: column.getBoundingClientRect() } : null);
      setPos((p) => (p.right === next.right && p.bottom === next.bottom && p.docked === next.docked ? p : next));
    };
    function later() { cancelAnimationFrame(frame); frame = requestAnimationFrame(measure); }
    measure();
    const mo = chat && typeof MutationObserver !== 'undefined'
      ? new MutationObserver(() => { if (!composer?.isConnected) later(); }) : null;
    mo?.observe(document.body, { childList: true, subtree: true });
    window.addEventListener('resize', later);
    return () => { cancelAnimationFrame(frame); ro?.disconnect(); mo?.disconnect(); window.removeEventListener('resize', later); };
  }, [pathname]);

  // In the chat the end of the thread keeps clear of it and of its bubble
  // (buddy.css): the thread's padding and scroll padding follow its height.
  // The tips panel is a dialog the visitor opened, and may cover the thread.
  useLayoutEffect(() => {
    const html = document.documentElement;
    html.classList.toggle('fb-docked', pos.docked);
    const root = rootRef.current;
    if (!pos.docked || !root) return () => html.classList.remove('fb-docked');
    const reserve = () => {
      if (root.querySelector('.fb-panel')) return;
      html.style.setProperty('--fb-reserve', `${Math.ceil(root.getBoundingClientRect().height) + 12}px`);
    };
    reserve();
    const ro = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(reserve);
    ro?.observe(root);
    return () => { ro?.disconnect(); html.classList.remove('fb-docked'); html.style.removeProperty('--fb-reserve'); };
  }, [pos.docked]);

  const onOpen = useCallback(() => {
    trackEvent('action', BUDDY_EVENTS.opened);
    trackEvent('action', BUDDY_EVENTS.tip);
    dispatch({ type: 'toggle' });
  }, []);
  const onNext = useCallback(() => {
    trackEvent('action', BUDDY_EVENTS.tip);
    dispatch({ type: 'next', count: tips.tips.length });
  }, [tips.tips.length]);
  const onInstall = useCallback(() => {
    if (!open) trackEvent('action', BUDDY_EVENTS.opened);
    dispatch({ type: 'install' });
  }, [open]);
  const onHide = useCallback(() => setBuddyHidden(true), []);

  return (
    <BuddyView
      state={state}
      reduced={reduced}
      tips={tips}
      pos={pos}
      dispatch={dispatch}
      onOpen={onOpen}
      onNext={onNext}
      onInstall={onInstall}
      onHide={onHide}
      buttonRef={buttonRef}
      rootRef={rootRef}
    />
  );
}
